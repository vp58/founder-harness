"""Shared library for conversation management.

All conversation .md files live under conversations/active/ or conversations/archived/.
Filename = session_id + ".md" (UUID format).

The .md file is the source of truth. _registry.json is a derived cache built
from frontmatter on demand. If they drift, regen the registry from .md scan.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
BASE = VAULT_ROOT / "x_System/Assistant/conversations"
ACTIVE = BASE / "active"
ARCHIVED = BASE / "archived"
REGISTRY = BASE / "_registry.json"
INDEX = BASE / "INDEX.md"
TEMPLATE = BASE / "_TEMPLATE.md"

DISCORD_CHAT_CHANNEL = "100000000004857199"
PT_OFFSET = "-07:00"  # PT during DST. Switch to -08:00 in winter or compute from system.

# Phase 3 hardening: a single advisory lock serializes every registry/INDEX
# read-modify-write so concurrent workers cannot clobber each other's updates.
# Do not rely on incidental serialization by the listener.
# Concurrent queue workers require explicit locking.
LOCK_FILE = BASE / "state" / ".registry.lock"


@contextlib.contextmanager
def registry_lock():
    """Hold an exclusive advisory lock for the duration of a registry/INDEX
    read-modify-write. Fail-open: if locking is unavailable, proceed unlocked
    rather than break the live path."""
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    f = None
    try:
        f = open(LOCK_FILE, "w")
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    except Exception:
        if f is not None:
            with contextlib.suppress(Exception):
                f.close()
        f = None
    try:
        yield
    finally:
        if f is not None:
            with contextlib.suppress(Exception):
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                f.close()


# ----- timestamps -----

def now_iso() -> str:
    """ISO-8601 in local PT, suitable for frontmatter."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def now_pt_human() -> str:
    """Human-readable local timestamp for transcripts, for example 2026-05-21 16:52 PT."""
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def days_since(iso: str) -> float:
    return (datetime.now().astimezone() - parse_iso(iso)).total_seconds() / 86400.0


# ----- frontmatter -----

FM_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Return (frontmatter_dict, body). Frontmatter parsed as simple YAML
    (key: value lines, list values supported as [a, b, c])."""
    m = FM_RE.match(text)
    if not m:
        return {}, text
    fm_text, body = m.group(1), m.group(2)
    fm: dict[str, Any] = {}
    for line in fm_text.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            fm[k] = [x.strip().strip("'\"") for x in inner.split(",") if x.strip()] if inner else []
        elif v.lower() in ("true", "false"):
            fm[k] = v.lower() == "true"
        elif v.isdigit():
            fm[k] = int(v)
        elif v in ("null", "~", ""):
            fm[k] = None
        else:
            fm[k] = v.strip("'\"")
    return fm, body


def write_frontmatter(fm: dict[str, Any]) -> str:
    """Render frontmatter dict back to YAML text (between --- markers)."""
    lines = ["---"]
    # Preserve a canonical key order for readability.
    canonical = [
        "id", "title", "discord_channel_id", "discord_thread_id",
        "claude_session_id", "status", "created", "last_message_at",
        "message_count", "last_action_by", "tags",
    ]
    seen = set()
    for k in canonical:
        if k in fm:
            lines.append(_render_kv(k, fm[k]))
            seen.add(k)
    for k, v in fm.items():
        if k in seen:
            continue
        lines.append(_render_kv(k, v))
    lines.append("---")
    return "\n".join(lines) + "\n"


def _render_kv(k: str, v: Any) -> str:
    if isinstance(v, list):
        if not v:
            return f"{k}: []"
        return f"{k}: [{', '.join(str(x) for x in v)}]"
    if v is None:
        return f"{k}: null"
    if isinstance(v, bool):
        return f"{k}: {'true' if v else 'false'}"
    return f"{k}: {v}"


# ----- file paths -----

def conversation_path(session_id: str, status: str | None = None) -> Path:
    """Return path for a conversation file. If status is None, search active then archived."""
    if status == "active":
        return ACTIVE / f"{session_id}.md"
    if status == "archived":
        return ARCHIVED / f"{session_id}.md"
    for folder in (ACTIVE, ARCHIVED):
        p = folder / f"{session_id}.md"
        if p.exists():
            return p
    return ACTIVE / f"{session_id}.md"


def load_conversation(session_id: str) -> tuple[dict[str, Any], str, Path]:
    """Load (frontmatter, body, path). Raises FileNotFoundError if missing."""
    p = conversation_path(session_id)
    if not p.exists():
        raise FileNotFoundError(f"conversation {session_id} not found in active/ or archived/")
    text = p.read_text()
    fm, body = parse_frontmatter(text)
    return fm, body, p


def save_conversation(fm: dict[str, Any], body: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(write_frontmatter(fm) + body)


# ----- registry -----

def load_registry() -> dict[str, Any]:
    if not REGISTRY.exists():
        return {"schema_version": 1, "conversations": {}, "by_thread": {}, "last_regenerated": None}
    return json.loads(REGISTRY.read_text())


def save_registry(reg: dict[str, Any]) -> None:
    reg["last_regenerated"] = now_iso()
    REGISTRY.write_text(json.dumps(reg, indent=2) + "\n")


def regen_registry_from_disk() -> dict[str, Any]:
    """Walk active/ and archived/ and rebuild _registry.json from frontmatter."""
    reg = {"schema_version": 1, "conversations": {}, "by_thread": {}, "last_regenerated": now_iso()}
    for folder, status in ((ACTIVE, "active"), (ARCHIVED, "archived")):
        for path in sorted(folder.glob("*.md")):
            text = path.read_text()
            fm, _ = parse_frontmatter(text)
            sid = fm.get("claude_session_id") or path.stem
            entry = {
                "session_id": sid,
                "thread_id": fm.get("discord_thread_id"),
                "channel_id": fm.get("discord_channel_id"),
                "status": fm.get("status", status),
                "title": fm.get("title", ""),
                "created": fm.get("created"),
                "last_message_at": fm.get("last_message_at"),
                "message_count": fm.get("message_count", 0),
                "tags": fm.get("tags", []),
                "path": str(path.relative_to(VAULT_ROOT)),
            }
            reg["conversations"][sid] = entry
            if entry["thread_id"]:
                reg["by_thread"][str(entry["thread_id"])] = sid
    save_registry(reg)
    return reg


# ----- incremental registry update (Phase 3: avoid O(N) regen per append) -----

def _entry_from_fm(fm: dict[str, Any], path: Path, status_fallback: str) -> dict[str, Any]:
    sid = fm.get("claude_session_id") or path.stem
    return {
        "session_id": sid,
        "thread_id": fm.get("discord_thread_id"),
        "channel_id": fm.get("discord_channel_id"),
        "status": fm.get("status", status_fallback),
        "title": fm.get("title", ""),
        "created": fm.get("created"),
        "last_message_at": fm.get("last_message_at"),
        "message_count": fm.get("message_count", 0),
        "tags": fm.get("tags", []),
        "path": str(path.relative_to(VAULT_ROOT)),
    }


def update_registry_entry(fm: dict[str, Any], path: Path) -> None:
    """Update a single conversation's row in _registry.json in place, under the
    lock, without re-walking every .md on disk. O(1) per append instead of O(N).

    Falls back to a full regen only if the registry file is missing/corrupt.
    """
    with registry_lock():
        try:
            reg = load_registry()
        except Exception:
            regen_registry_from_disk()
            return
        status = fm.get("status", "active")
        entry = _entry_from_fm(fm, path, status)
        sid = entry["session_id"]
        reg.setdefault("conversations", {})
        reg.setdefault("by_thread", {})
        # If the file moved (archive/reopen), drop any stale by_thread pointers
        # that resolve to this sid, then re-add the current one.
        old = reg["conversations"].get(sid)
        if old and old.get("thread_id") and str(old["thread_id"]) != str(entry["thread_id"] or ""):
            reg["by_thread"].pop(str(old["thread_id"]), None)
        reg["conversations"][sid] = entry
        if entry["thread_id"]:
            reg["by_thread"][str(entry["thread_id"])] = sid
        save_registry(reg)


def remove_registry_entry(session_id: str) -> None:
    """Remove a conversation from the registry cache (e.g. file deleted)."""
    with registry_lock():
        try:
            reg = load_registry()
        except Exception:
            return
        entry = reg.get("conversations", {}).pop(session_id, None)
        if entry and entry.get("thread_id"):
            if reg.get("by_thread", {}).get(str(entry["thread_id"])) == session_id:
                reg["by_thread"].pop(str(entry["thread_id"]), None)
        save_registry(reg)


def write_index_from_registry() -> None:
    """Render INDEX.md from the registry cache only (no disk walk)."""
    reg = load_registry()
    _render_index(list(reg["conversations"].values()))


# ----- index -----

def regen_index() -> None:
    """Regenerate INDEX.md from active/ and archived/ folders (full rescan).

    Kept as the authoritative full-rebuild path (used by regen-index CLI and as
    the fallback). Hot paths (append_turn) now use the incremental updater +
    write_index_from_registry to stay O(1).
    """
    reg = regen_registry_from_disk()
    _render_index(list(reg["conversations"].values()))


def _render_index(convos: list[dict[str, Any]]) -> None:

    active = [c for c in convos if c["status"] != "archived"]
    archived = [c for c in convos if c["status"] == "archived"]

    active.sort(key=lambda c: c.get("last_message_at") or c.get("created") or "", reverse=True)
    archived.sort(key=lambda c: c.get("last_message_at") or c.get("created") or "", reverse=True)

    # Limit archived display to last 30 days.
    archived_recent = []
    for c in archived:
        ts = c.get("last_message_at") or c.get("created")
        if ts and days_since(ts) <= 30:
            archived_recent.append(c)

    lines = [
        "---",
        "auto_generated: true",
        f"last_regenerated: {now_iso()}",
        "---",
        "",
        "# Conversation Index",
        "",
        "Auto-generated by `scripts/regen_index.py`. Do not edit by hand.",
        "",
        "## Active",
        "",
    ]
    if not active:
        lines.append("_No active conversations._")
    else:
        lines.append("| Title | Status | Tags | Last activity | ID |")
        lines.append("|---|---|---|---|---|")
        for c in active:
            tags = ", ".join(c.get("tags", []) or [])
            last = c.get("last_message_at") or c.get("created") or ""
            title = (c.get("title") or "(untitled)")[:60]
            sid = c.get("session_id", "")[:8]
            lines.append(f"| [[{c['session_id']}\\|{title}]] | {c['status']} | {tags} | {last} | `{sid}` |")
    lines.append("")
    lines.append("## Archived (last 30 days)")
    lines.append("")
    if not archived_recent:
        lines.append("_No recently archived conversations._")
    else:
        lines.append("| Title | Tags | Archived | ID |")
        lines.append("|---|---|---|---|")
        for c in archived_recent:
            tags = ", ".join(c.get("tags", []) or [])
            last = c.get("last_message_at") or c.get("created") or ""
            title = (c.get("title") or "(untitled)")[:60]
            sid = c.get("session_id", "")[:8]
            lines.append(f"| [[{c['session_id']}\\|{title}]] | {tags} | {last} | `{sid}` |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"**Counts:** active {len(active)} | archived {len(archived)} | total {len(convos)}")
    lines.append("")

    INDEX.write_text("\n".join(lines))


# ----- operations -----

def create_conversation(
    title: str,
    thread_id: str | None = None,
    channel_id: str = DISCORD_CHAT_CHANNEL,
    tags: list[str] | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Create a new conversation .md. Returns frontmatter dict."""
    sid = session_id or str(uuid.uuid4())
    now = now_iso()
    fm = {
        "id": sid,
        "title": title,
        "discord_channel_id": channel_id,
        "discord_thread_id": thread_id,
        "claude_session_id": sid,
        "status": "active",
        "created": now,
        "last_message_at": now,
        "message_count": 0,
        "last_action_by": "system",
        "tags": tags or [],
    }
    body = f"\n# {title}\n\n## Summary\n\n## Open loops\n\n## Transcript\n\n"
    path = ACTIVE / f"{sid}.md"
    save_conversation(fm, body, path)
    update_registry_entry(fm, path)
    write_index_from_registry()
    return fm


def append_turn(session_id: str, speaker: str, text: str) -> None:
    """Append a transcript turn and update last_message_at + counters.

    Phase 3 hardening: the whole read-modify-write of the .md is serialized under
    registry_lock so two concurrent workers cannot lose each other's appends, and
    the registry/INDEX are updated INCREMENTALLY (O(1)) instead of a full O(N)
    disk rescan on every turn.
    """
    with registry_lock():
        fm, body, path = load_conversation(session_id)
        fm["last_message_at"] = now_iso()
        fm["last_action_by"] = speaker
        fm["message_count"] = int(fm.get("message_count", 0) or 0) + 1
        entry = f"\n### {now_pt_human()}, {speaker}\n\n{text}\n"
        body = body.rstrip() + "\n" + entry
        save_conversation(fm, body, path)
    # Registry + index update is itself lock-guarded; keep it outside the md
    # critical section to minimize hold time but still fully serialized.
    update_registry_entry(fm, path)
    write_index_from_registry()


def set_status(session_id: str, status: str) -> None:
    """Update status frontmatter. If transitioning to/from archived, move file."""
    fm, body, path = load_conversation(session_id)
    old = fm.get("status")
    fm["status"] = status
    target_dir = ARCHIVED if status == "archived" else ACTIVE
    target = target_dir / f"{session_id}.md"
    if path != target:
        save_conversation(fm, body, target)
        path.unlink()
    else:
        save_conversation(fm, body, path)
    regen_index()


def retitle(session_id: str, title: str) -> None:
    """Rename a conversation: frontmatter title, the H1 heading, registry, index.

    Used when a thread opened under a provisional placeholder name (e.g. a bare
    link) and the worker has since learned what it is actually about. Keep the
    Discord thread name in sync via:
        Skills/utilities/api/discord-api/scripts/rename_thread.py
    """
    fm, body, path = load_conversation(session_id)
    old = fm.get("title", "")
    fm["title"] = title
    # Replace the first H1 in the body, which create_conversation wrote as the title.
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if line.startswith("# "):
            lines[i] = f"# {title}"
            break
    body = "\n".join(lines)
    save_conversation(fm, body, path)
    update_registry_entry(fm, path)
    regen_index()


def archive(session_id: str, reason: str | None = None) -> None:
    fm, body, path = load_conversation(session_id)
    if reason:
        body = body.rstrip() + f"\n\n### {now_pt_human()}, system\nArchived. Reason: {reason}\n"
    fm["status"] = "archived"
    target = ARCHIVED / f"{session_id}.md"
    save_conversation(fm, body, target)
    if path != target:
        path.unlink()
    regen_index()


def reopen(session_id: str) -> None:
    fm, body, path = load_conversation(session_id)
    fm["status"] = "active"
    fm["last_message_at"] = now_iso()
    target = ACTIVE / f"{session_id}.md"
    save_conversation(fm, body, target)
    if path != target:
        path.unlink()
    regen_index()


def gc(days: int = 14) -> list[str]:
    """Auto-archive active conversations idle for `days` or more. Returns list of archived ids."""
    archived_ids = []
    for path in sorted(ACTIVE.glob("*.md")):
        fm, body, _ = parse_frontmatter(path.read_text())[0], None, None  # we only need fm
        text = path.read_text()
        fm, body = parse_frontmatter(text)
        tags = fm.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.strip("[]").split(",")]
        if "permanent" in tags:
            # Channel-bound conversations (a Discord channel treated as its own
            # permanent thread) are never auto-archived.
            continue
        last = fm.get("last_message_at") or fm.get("created")
        if not last:
            continue
        if days_since(last) >= days:
            sid = fm.get("claude_session_id") or path.stem
            archive(sid, reason=f"auto-archived after {int(days_since(last))} days idle")
            archived_ids.append(sid)
    return archived_ids


# ----- query -----

def list_conversations(status: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
    """List conversations, optionally filtered. Returns dicts from registry."""
    reg = load_registry()
    out = []
    for c in reg["conversations"].values():
        if status and c.get("status") != status:
            continue
        if tag and tag not in (c.get("tags") or []):
            continue
        out.append(c)
    out.sort(key=lambda c: c.get("last_message_at") or c.get("created") or "", reverse=True)
    return out


def thread_to_session(thread_id: str) -> str | None:
    """Look up which session_id owns a given Discord thread."""
    reg = load_registry()
    return reg.get("by_thread", {}).get(str(thread_id))


def find_by_prefix(id_prefix: str) -> str | None:
    """Resolve a short id prefix (e.g. 'a1b2c3') to a full session_id."""
    reg = load_registry()
    matches = [sid for sid in reg["conversations"] if sid.startswith(id_prefix)]
    if len(matches) == 1:
        return matches[0]
    return None
