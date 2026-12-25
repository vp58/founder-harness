#!/usr/bin/env python3
"""calendar-watch.py

Watches the next N days on Owner's work and personal calendars and alerts on:
  1. NEW bookings that appeared since the last run (e.g. a Calendly interview)
  2. Events whose start/end MOVED since the last run
  3. OVERLAPS (double bookings) inside the window

New bookings can appear on either calendar well before the meeting date.
A daily briefing limited to today's events can miss future changes.
Check upcoming days for new bookings, moved events and conflicts.

Read only. It never creates, moves, or declines an event. It posts to Discord.

Usage:
  python3 calendar-watch.py            # normal run, posts if anything found
  python3 calendar-watch.py --dry-run  # print findings, post nothing, no state write
  python3 calendar-watch.py --days 14
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

VAULT = "__HARNESS_HOME__"
SEND = f"{VAULT}/x_System/Scripts/notify.py"
ALERT_CHANNEL = "100000000003674300"  # #daily-brief
ERRORS_CHANNEL = "100000000007366903"
STATE_DIR = os.path.expanduser("~/.local/state/harness")
STATE_FILE = os.path.join(STATE_DIR, "calendar-watch.json")

ACCOUNTS = [("work", "work"), ("personal", "personal")]
# Event types that are not real commitments on their time.
SKIP_TYPES = {"workingLocation", "outOfOffice", "focusTime"}
# Public holidays and birthdays are context, not commitments, so they never conflict.
HOLIDAY_RE = re.compile(r"(holiday|birthday|labor day|labour day|thanksgiving|christmas|new year)", re.I)


def fetch(binary, time_min, time_max):
    params = json.dumps({
        "calendarId": "primary",
        "timeMin": time_min,
        "timeMax": time_max,
        "singleEvents": True,
        "orderBy": "startTime",
        "maxResults": 250,
    })
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws-acct", binary, "calendar", "events", "list", "--params", params],
        capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{binary} exited {proc.returncode}: {proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout).get("items", [])


def parse(ts):
    if not ts:
        return None
    return dt.datetime.fromisoformat(ts)


def normalise(acct, ev):
    start = ev.get("start", {})
    end = ev.get("end", {})
    allday = "date" in start
    return {
        "key": f"{acct}:{ev.get('id')}",
        "acct": acct,
        "summary": ev.get("summary") or "(no title)",
        "start": start.get("dateTime") or start.get("date"),
        "end": end.get("dateTime") or end.get("date"),
        "allday": allday,
        "status": ev.get("status"),
        "type": ev.get("eventType"),
        "created": ev.get("created"),
        "link": ev.get("htmlLink"),
        "self_response": next(
            (a.get("responseStatus") for a in ev.get("attendees", []) if a.get("self")),
            None,
        ),
    }


def fmt(e):
    s = parse(e["start"]) if not e["allday"] else None
    when = s.strftime("%a %d %b %H:%M") if s else e["start"]
    return f"{when} {e['summary']} ({e['acct']})"


def find_overlaps(events):
    timed = [
        e for e in events
        if not e["allday"]
        and e["type"] not in SKIP_TYPES
        and e["status"] != "cancelled"
        and e["self_response"] != "declined"
    ]
    timed.sort(key=lambda e: e["start"])
    def norm(t):
        return re.sub(r"[^a-z0-9]", "", (t or "").lower())

    out = []
    for i in range(len(timed)):
        for j in range(i + 1, len(timed)):
            a, b = timed[i], timed[j]
            if parse(b["start"]) >= parse(a["end"]):
                break
            # The same meeting mirrored onto both calendars is not a conflict.
            if norm(a["summary"]) == norm(b["summary"]):
                continue
            if HOLIDAY_RE.search(a["summary"]) or HOLIDAY_RE.search(b["summary"]):
                continue
            if parse(a["start"]) < parse(b["end"]) and parse(b["start"]) < parse(a["end"]):
                out.append((a, b))
    return out


def post(channel, message):
    subprocess.run(
        ["python3", SEND, "--channel-id", channel, "--message", message],
        check=False, timeout=120,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    now = dt.datetime.now().astimezone()
    time_min = now.isoformat()
    time_max = (now + dt.timedelta(days=args.days)).isoformat()

    events = []
    failures = []
    for acct, binary in ACCOUNTS:
        try:
            events += [normalise(acct, e) for e in fetch(binary, time_min, time_max)]
        except Exception as exc:  # fail loud, never silently
            failures.append(f"{acct}: {exc}")

    if failures and not args.dry_run:
        post(ERRORS_CHANNEL, "calendar-watch could not read: " + "; ".join(failures))
    if not events:
        print("no events read", failures)
        return 1 if failures else 0

    try:
        state = json.load(open(STATE_FILE))
    except Exception:
        state = {}
    first_run = not state

    live = [
        e for e in events
        if e["type"] not in SKIP_TYPES
        and e["status"] != "cancelled"
        and e["self_response"] != "declined"
    ]

    new, moved = [], []
    for e in live:
        prev = state.get(e["key"])
        if prev is None:
            new.append(e)
        elif prev.get("start") != e["start"] or prev.get("end") != e["end"]:
            moved.append((prev, e))

    overlaps = find_overlaps(events)

    lines = []
    if new and not first_run:
        lines.append(f"NEW on the calendar (next {args.days} days):")
        lines += [f"- {fmt(e)}" for e in new[:15]]
    if moved:
        lines.append("MOVED:")
        lines += [f"- {e['summary']} now {fmt(e)} (was {p.get('start')})" for p, e in moved[:10]]
    if overlaps:
        lines.append("DOUBLE BOOKED:")
        lines += [f"- {fmt(a)} overlaps {fmt(b)}" for a, b in overlaps[:10]]

    if lines:
        header = "Calendar watch (first run, baseline seeded)" if first_run else "Calendar watch"
        msg = header + "\n" + "\n".join(lines)
        print(msg)
        if not args.dry_run:
            post(ALERT_CHANNEL, msg[:1900])
    else:
        print("calendar-watch: nothing new, nothing moved, no overlaps")

    if not args.dry_run:
        os.makedirs(STATE_DIR, exist_ok=True)
        newstate = {e["key"]: {"start": e["start"], "end": e["end"], "summary": e["summary"]} for e in live}
        json.dump(newstate, open(STATE_FILE, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
