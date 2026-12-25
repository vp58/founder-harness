#!/usr/bin/env python3
"""
Widget data writer.

Gathers small slices of vault state (daily brief headline, open task count,
next N task titles, brief body preview) and writes a single JSON snapshot to
~/.cache/harness/widget-data.json for Ubersicht widgets to consume.

Atomic write via temp + os.replace so partial reads never happen.

V2 scope: daily brief + tasks + brief body preview. Calendar, inbox, portfolio
are stub keys for later phases.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Scripts"))
import owner_settings  # noqa: E402

try:
    import markdown as _md
except ImportError:
    _md = None

VAULT = Path("__HARNESS_HOME__")
BRIEFS_DIR = VAULT / "Inbox" / "Daily Briefs"
TASKS_DIR = VAULT / "Efforts" / "Tasks" / "Active"
CACHE_DIR = Path.home() / ".cache" / "harness"
OUT_FILE = CACHE_DIR / "widget-data.json"
# Mirror copy in the widget bundle dir as a fallback the widget can read even
# if the ~/.cache path is denied by TCC.
WIDGET_MIRROR = (
    Path.home()
    / "Library"
    / "Application Support"
    / "Übersicht"
    / "widgets"
    / "brain-brief.widget"
    / "data.json"
)

TASK_LIMIT = 30  # widget caps display, writer pulls plenty


def now_local_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now(ZoneInfo(owner_settings.time_zone())).strftime("%Y-%m-%d")


def strip_wikilinks(s: str) -> str:
    """Convert [[Note Name|Alias]] or [[Note Name]] to plain text."""
    return re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda m: m.group(2) or m.group(1), s)


def read_brief_headline() -> dict:
    """The day's one result, what needs the owner, the section names and the full page."""
    out = {
        "date": today_str(),
        "headline": "",
        "top3": [],
        "sections": [],
        "full_body": "",
        "full_body_html": "",
        "path": "",
        "obsidian_uri": "",
    }
    path = BRIEFS_DIR / f"Daily Brief {today_str()}.md"
    # The headline is the day's one result. How the run is doing goes in status_line, which the
    # widget shows small under it. Without a result yet, the headline is the title of the page.
    pulse = _pulse_status()
    out["status"] = pulse.get("state", "unknown")
    out["status_detail"] = pulse.get("detail", "")
    out["status_line"] = _status_line(pulse)
    text = ""
    if path.exists():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            out["status_line"] = f"Today's brief unreadable: {e}"

    if not text:
        out["headline"] = "Daily Brief"
        return out
    out["headline"] = strip_wikilinks(_status_module().main_result(path)) or f"Daily Brief {today_str()}"
    needs = re.search(r"^## +Needs you[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    items = re.findall(r"^(?:[-*]|\d+\.)\s+(.+)$", needs.group(1), re.M) if needs else []
    out["top3"] = [re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", strip_wikilinks(x)).replace("**", "") for x in items[:3]]

    # Pull section headers (H2) for nav preview
    headers = re.findall(r"^##\s+(.+)$", text, re.MULTILINE)
    out["sections"] = [strip_wikilinks(h.strip()) for h in headers[:12]]

    # Full body for in-widget drill-down (strip YAML frontmatter, plain text)
    body = text
    if body.startswith("---"):
        end = body.find("\n---", 3)
        if end != -1:
            body = body[end + 4 :].lstrip("\n")
    plain_body = strip_wikilinks(body)
    out["full_body"] = plain_body
    if _md is not None:
        try:
            out["full_body_html"] = _md.markdown(
                plain_body,
                extensions=["extra", "sane_lists", "nl2br"],
                output_format="html5",
            )
        except Exception as e:
            out["full_body_html"] = f"<pre>markdown render error: {e}</pre>"
    else:
        # Fallback: wrap raw text in <pre> if markdown lib missing
        out["full_body_html"] = f"<pre>{plain_body}</pre>"
    out["path"] = str(path)
    # Obsidian URI for "Open in Obsidian" link from the widget
    from urllib.parse import quote
    out["obsidian_uri"] = f"obsidian://open?path={quote(str(path))}"

    return out


def _status_line(pulse: dict) -> str:
    """Secondary status text for the widget. Empty when today's brief is complete."""
    state = pulse.get("state", "unknown")
    if state in ("complete", "unknown"):
        return ""
    return (pulse.get("headline") or "").strip()


def _status_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("morning_pulse_status", Path(__file__).with_name("morning-pulse-status.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pulse_status() -> dict:
    try:
        return _status_module().status()
    except Exception as e:  # never let a status failure break the widget feed
        return {"state": "unknown", "headline": "", "detail": f"status unavailable: {e}"}


def read_tasks() -> dict:
    """Open task count + next N task titles, in the order rank-tasks.py gave them."""
    out = {"open_count": 0, "next": []}
    if not TASKS_DIR.exists():
        return out
    files = [p for p in TASKS_DIR.iterdir() if p.suffix == ".md" and not p.name.startswith("_")]
    out["open_count"] = len(files)
    rank = lambda p: re.search(r"^priority_rank: *(\d+)", p.read_text(encoding="utf-8", errors="replace"), re.M)
    files.sort(key=lambda p: (int(m.group(1)) if (m := rank(p)) else 10**6, -p.stat().st_mtime))
    for p in files[:TASK_LIMIT]:
        out["next"].append({"title": p.stem})
    # Keep next3 for backward-compat
    out["next3"] = out["next"][:3]
    return out


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": now_local_iso(),
        "brief": read_brief_headline(),
        "tasks": read_tasks(),
        "calendar": {"next": None},
        "inbox": {"gmail_unread": None, "discord_unread": None, "slack_unread": None},
        "portfolio": {"nlv": None, "day_change": None, "day_pct": None},
        "service": {"drift_status": None, "last_check": None},
        "crons": [],
    }
    blob = json.dumps(payload, indent=2)
    tmp = OUT_FILE.with_suffix(".json.tmp")
    tmp.write_text(blob, encoding="utf-8")
    os.replace(tmp, OUT_FILE)
    # Also mirror into the widget bundle so the widget shell command's fallback
    # `cat brain-brief.widget/data.json` always has fresh data.
    try:
        WIDGET_MIRROR.parent.mkdir(parents=True, exist_ok=True)
        mirror_tmp = WIDGET_MIRROR.with_suffix(".json.tmp")
        mirror_tmp.write_text(blob, encoding="utf-8")
        os.replace(mirror_tmp, WIDGET_MIRROR)
    except Exception as e:
        print(f"warn: widget mirror failed: {e}", file=sys.stderr)
    print(f"wrote {OUT_FILE} at {payload['generated_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
