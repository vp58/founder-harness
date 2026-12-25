#!/usr/bin/env python3
"""Hold back repeats of an identical job alert.

agent-sessions-publish runs every 60 seconds. If Cloudflare repeatedly
returns 429, run-cron.sh can post the same Cron Failure to #errors
284 times, each with a ping. That was 63% of everything in the channel that day,
and it buried the alerts that needed a person.

Rule: the first alert of a kind posts at once. An alert whose text is the same
once numbers are removed (same job, same headline, same error lines) is held for
REPEAT_SEC after the last post, and counted. The first post after that window
says how many were held. An alert with different text posts at once.

Every doubt resolves to posting. Unreadable state, a clock that went backwards,
an empty message or any error prints "post". This tool can only ever remove an
exact repeat; it can never hide a new failure.

  printf '%s' "$message" | alert_throttle.py check  --job JOB
      line 1: "post" or "hold"; line 2 (only with "post"): a note to append
  printf '%s' "$message" | alert_throttle.py posted --job JOB
      stamp the alert after it was sent successfully

State: ~/.local/state/harness/alert-throttle/<job>.json, local to each host.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

REPEAT_SEC = int(os.environ.get("ALERT_REPEAT_SEC", "3600"))
FORGET_SEC = 7 * 24 * 3600
STATE_DIR = Path(os.environ.get("ALERT_THROTTLE_DIR")
                 or Path.home() / ".local/state/harness/alert-throttle")


def alert_key(message):
    """Same key for the same alert at a different time, count or process id."""
    text = re.sub(r"\d+", "#", message or "")
    text = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:20]


def state_path(job):
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", job or "unknown")[:120]
    return STATE_DIR / f"{safe}.json"


def load(job):
    try:
        data = json.loads(state_path(job).read_text())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save(job, data, now):
    data = {k: v for k, v in data.items()
            if isinstance(v, dict) and abs(now - float(v.get("seen", 0))) < FORGET_SEC}
    path = state_path(job)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=1) + "\n")
    tmp.replace(path)


def clock(ts):
    try:
        from zoneinfo import ZoneInfo
        when = dt.datetime.fromtimestamp(ts, ZoneInfo(_owner_settings.time_zone()))
    except Exception:
        when = dt.datetime.fromtimestamp(ts)
    return when.strftime("%b %-d, %-I:%M %p ET")


def check(job, message, now=None):
    """Return ("post" | "hold", note)."""
    now = time.time() if now is None else now
    if not (message or "").strip():
        return "post", ""
    data = load(job)
    rec = data.get(alert_key(message))
    if not isinstance(rec, dict):
        return "post", ""
    last = float(rec.get("last_post", 0))
    held = int(rec.get("held", 0))
    if last <= 0 or now < last or now - last >= REPEAT_SEC:
        note = ""
        if held > 0:
            note = (f"Repeat alert: the same failure happened {held} more time"
                    f"{'s' if held != 1 else ''} since {clock(last)}. Those were not posted.")
        return "post", note
    rec["held"] = held + 1
    rec["seen"] = now
    data[alert_key(message)] = rec
    save(job, data, now)
    return "hold", ""


def posted(job, message, now=None):
    now = time.time() if now is None else now
    if not (message or "").strip():
        return
    data = load(job)
    data[alert_key(message)] = {"last_post": now, "held": 0, "seen": now}
    save(job, data, now)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "posted"])
    parser.add_argument("--job", required=True)
    args = parser.parse_args()
    message = sys.stdin.read()
    if args.command == "check":
        try:
            verdict, note = check(args.job, message)
        except Exception as exc:  # fail open: an alert is never lost to this tool
            print("post")
            print(f"alert_throttle check failed open: {exc}", file=sys.stderr)
            return 0
        print(verdict)
        if note:
            print(note)
        return 0
    try:
        posted(args.job, message)
    except Exception as exc:
        print(f"alert_throttle stamp failed: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
