"""Shared helpers for the task scripts. Standard library only, so they run before `harness setup`.

A task is one note in Efforts/Tasks/Active with a short settings block at the top. These helpers read and change single
lines of that block and never touch the rest of the note. TASK_VAULT_ROOT points the scripts at another folder (tests).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import secrets
import sys
from pathlib import Path

_HOME = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_HOME / "x_System/Scripts"))
try:
    import owner_settings as owner
except ImportError:
    owner = None

ROOT = Path(os.environ.get("TASK_VAULT_ROOT") or _HOME)
TASKS_ROOT = ROOT / "Efforts/Tasks"
ACTIVE, COMPLETED = TASKS_ROOT / "Active", TASKS_ROOT / "Completed"
DAILY = ROOT / "x_System/Assistant/daily"
ID_RE = re.compile(r"^TH-[a-z0-9]{8}$")
DONE_STATUSES = {"completed", "done", "closed", "resolved"}
LOG_DATE = re.compile(r"^[ \t]*[-*][ \t]+[*_\[(]*(\d{4}-\d{2}-\d{2})\b", re.M)


def now() -> dt.datetime:
    """The time where the owner is, with its offset. An offset can always be read back; a label such as CET cannot."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(owner.time_zone()))
    except Exception:  # noqa: BLE001
        return dt.datetime.now().astimezone()


def stamp() -> str:
    return now().isoformat(timespec="minutes")


def split_note(text: str) -> tuple[str, str]:
    """(settings block, rest of the note). The block is empty when the note has none."""
    m = re.match(r"---\n(.*?)\n---[ \t]*(?:\n|\Z)", text, re.S)
    return (m.group(1), text[m.end():]) if m else ("", text)


def field(front: str, key: str) -> str:
    m = re.search(rf"^{re.escape(key)}:[ \t]*(.*)$", front, re.M)
    value = m.group(1).strip().strip("'\"") if m else ""
    return "" if value.lower() in ("null", "none", "~") else value


def quoted(value: str) -> str:
    """Free text on one safe line."""
    return '"' + re.sub(r"\s+", " ", str(value)).strip().replace("\\", "/").replace('"', "'") + '"'


def set_field(text: str, key: str, value: str | None) -> str:
    """Set one setting, or remove it with None. Every other line stays as it was."""
    front, body = split_note(text)
    rx = re.compile(rf"^{re.escape(key)}:.*(?:\n[ \t]+.*)*\n?", re.M)
    line = "" if value is None else f"{key}: {value}\n"
    front += "\n"
    front = rx.sub(lambda _m: line, front, count=1) if rx.search(front) else front + line
    return "---\n" + front.rstrip("\n") + "\n---\n" + body


def add_log(text: str, line: str) -> str:
    """Add one dated line at the end of `## Log`, and make that section when it is missing."""
    entry = f"- {now().date().isoformat()}: {line}\n"
    m = re.search(r"^## Log[ \t]*\n", text, re.M)
    if not m:
        return text.rstrip("\n") + "\n\n## Log\n\n" + entry
    nxt = re.search(r"^## ", text[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    part = text[m.end():end].strip("\n")
    return text[:m.end()] + "\n" + (part + "\n" if part else "") + entry + ("\n" if nxt else "") + text[end:]


def to_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def to_time(value: str) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=now().tzinfo)
    except ValueError:
        return None


def is_completed(front: str) -> bool:
    return field(front, "task_status").lower() in DONE_STATUSES or bool(to_date(field(front, "completed")))


def is_owner(name: str) -> bool:
    """True when the task belongs to the owner: no name, `Owner`, or the name in owner.yaml."""
    mine = {"", "owner", "me"} | ({(owner.get("name") or "").lower()} if owner else set())
    return name.strip().lower() in mine


def last_activity(text: str, today: dt.date) -> dt.date | None:
    front, body = split_note(text)
    found = [to_date(m.group(1)) for m in LOG_DATE.finditer(body)] + [to_date(field(front, "last_touched"))]
    return max((d for d in found if d and d <= today), default=None)


def notes(folder: Path) -> list[tuple[Path, str]]:
    """Every task note in a folder. Job notes and notes without a settings block are left out."""
    out = []
    for p in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if not p.name.startswith("Job - "):
            text = p.read_text(encoding="utf-8", errors="replace")
            front = split_note(text)[0]
            if front and (p.stem.lower() != "readme" or field(front, "task_status") or field(front, "task_id")):
                out.append((p, text))
    return out


def find_task(ref: str, folders=("Active", "Completed", "Someday")) -> Path | None:
    """A task by its id or its exact title."""
    for name in folders:
        for p, text in notes(TASKS_ROOT / name):
            if field(split_note(text)[0], "task_id") == ref or p.stem == ref:
                return p
    return None


def new_id() -> str:
    while True:
        tid = "TH-" + secrets.token_hex(4)
        if not find_task(tid):
            return tid


def guarded_write(path: Path, expected: str, new: str) -> bool:
    """Write only when nobody changed or moved the note since it was read."""
    if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") != expected:
        print(f"skipped {path.name}: it changed while this ran", file=sys.stderr)
        return False
    path.write_text(new, encoding="utf-8")
    return True
