#!/usr/bin/env python3
"""A call recording or transcript could not be read. Make that impossible to miss, and never guess what was said.

  recording_access_alert.py --source <name> --reason "<error>" [--endpoint "<address and status>"] [--dry-run]

Writes one urgent task and one line in today's log. The same source on the same day updates that task instead of adding
another. It sends nothing. Add your own alert channel in notify().
"""
import argparse
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]


def notify(text: str) -> None:
    print(text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--reason", required=True)
    ap.add_argument("--endpoint", default="not given")
    ap.add_argument("--dry-run", action="store_true")
    a, _extra = ap.parse_known_args()
    now = dt.datetime.now()
    source = re.sub(r"[^A-Za-z0-9 -]+", " ", a.source).strip() or "unknown"
    text = f"CRITICAL: cannot read {source} recordings. {a.reason} (tried: {a.endpoint})"
    notify(text)
    if a.dry_run:
        return 0
    note = ROOT / "Efforts/Tasks/Active" / f"Fix {source} recording access.md"
    line = f"- {now:%Y-%m-%d %H:%M} {a.reason} (tried: {a.endpoint})\n"
    note.parent.mkdir(parents=True, exist_ok=True)
    if note.exists():
        note.write_text(note.read_text() + line)
    else:
        note.write_text(f"---\ntask_status: active\npriority: P0\ndamage: blocking\ndue: {now:%Y-%m-%d}\nnext_action: Reconnect {source}, then read one recent call to prove it\n---\n\n"
                        f"# Fix {source} recording access\n\nNo agent may describe a call from this source until it reads again.\n\n{line}")
    log = ROOT / f"x_System/Assistant/daily/{now:%Y-%m-%d}.md"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(f"\n## [recording-alert] {now:%I:%M %p} - {source} unreadable\n\n{line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
