#!/usr/bin/env python3
"""Is the production lane (pick, write, submit) skipped for a given week?

Reads ../state/skip-weeks.json. Entries are keyed on ISO week, so each one
expires by itself: once the calendar moves on, the week no longer matches and
the lanes run again with no action from anyone. Nothing here can disable the
Monday LaunchAgent, which always runs and always posts.

Usage:
  check_skip.py             check today
  check_skip.py 2026-09-21  check a specific date

Prints "SKIP <iso_week> <reason>" or "RUN <iso_week>". Exit 0 either way.
"""
import datetime
import json
import pathlib
import sys

STATE = pathlib.Path(__file__).resolve().parent.parent / "state" / "skip-weeks.json"


def main() -> int:
    day = (
        datetime.date.fromisoformat(sys.argv[1])
        if len(sys.argv) > 1
        else datetime.date.today()
    )
    cal = day.isocalendar()
    week = f"{cal[0]}-W{cal[1]:02d}"
    try:
        data = json.loads(STATE.read_text())
    except FileNotFoundError:
        data = {"skips": []}
    for entry in data.get("skips", []):
        if entry.get("iso_week") == week:
            print(f"SKIP {week} {entry.get('reason', '')}".rstrip())
            return 0
    print(f"RUN {week}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
