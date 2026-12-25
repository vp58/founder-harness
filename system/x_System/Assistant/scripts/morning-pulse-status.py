#!/usr/bin/env python3
"""Say in plain words how today's morning brief is doing: ready, being written, failed, or not there yet.

The page itself decides. It is ready when it holds the day's one result. Used by widget-data-writer.py and
morning-pulse-catchup.sh. It only reads.

  morning-pulse-status.py [--last-failure]
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(VAULT / "x_System/Scripts"))
import owner_settings  # noqa: E402

BRIEFS_DIR = VAULT / "Inbox/Daily Briefs"
STATE_DIR = Path.home() / ".local/state/harness"
REASONS = {
    "brief_missing": "no brief was written",
    "frontmatter_missing": "the brief has no date header",
    "brief_date": "the brief carries another date",
    "brief_has_problems": "the brief is unfinished",
    "verify_failed": "the run ended without a finished brief",
    "timeout": "the run took too long and was stopped",
    "invalid_output": "the brief was left half-written",
    "auth_unavailable": "a sign-in has ended and needs the owner",
}


def now() -> dt.datetime:
    return dt.datetime.now(ZoneInfo(owner_settings.time_zone()))


def main_result(path: Path) -> str:
    """The day's one result, read the same way as the brief checker reads it. Empty when there is none."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    spec = importlib.util.spec_from_file_location("brief_checker", VAULT / "x_System/Skills/triage/reference/validate_daily_brief.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker.main_result(text)


def due() -> dt.time | None:
    """The time in the morning-pulse schedule."""
    try:
        text = (VAULT / "x_System/Assistant/schedules/morning-pulse.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    hour, minute = re.search(r'"Hour": *(\d+)', text), re.search(r'"Minute": *(\d+)', text)
    return dt.time(int(hour.group(1)), int(minute.group(1)) if minute else 0) if hour else None


def running() -> bool:
    try:
        os.kill(int((STATE_DIR / "morning-pulse.lock.d/pid").read_text()), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False


def last_failure() -> str:
    """Why the last recorded run of today did not finish, or nothing."""
    try:
        a = json.loads((STATE_DIR / "morning-pulse.last-attempt.json").read_text())
    except (OSError, ValueError):
        return ""
    if a.get("occurrence_date") != now().date().isoformat() or not a.get("finished_at"):
        return ""
    reason = ((a.get("checks") or {}).get("brief") or {}).get("reason") or (a.get("failure") or {}).get("cause") or a.get("reason")
    return REASONS.get(reason, str(reason or "no reason was recorded"))


def status() -> dict:
    """{'state', 'headline', 'detail'} for today's brief."""
    today = now()
    if main_result(BRIEFS_DIR / f"Daily Brief {today.date().isoformat()}.md"):
        return dict(state="complete", headline="", detail="")
    if running():
        return dict(state="running", headline="Today's brief is being written", detail="The morning pulse is running now.")
    ask = "Ask your agent for the morning pulse at any time."
    why, at = last_failure(), due()
    if why:
        return dict(state="failed", headline="Today's brief did not finish", detail=f"Last run: {why}. {ask}")
    if at and today.time() < at:
        return dict(state="pending", headline=f"Today's brief is due at {at:%H:%M}", detail="Only if its schedule is on. " + ask)
    return dict(state="missing", headline="No brief yet today", detail=ask)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--last-failure", action="store_true")
    print((last_failure() or "no run is recorded today") if ap.parse_args().last_failure else json.dumps(status()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
