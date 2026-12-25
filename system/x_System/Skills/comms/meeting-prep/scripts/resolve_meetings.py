#!/usr/bin/env python3
"""resolve_meetings.py: scan both Google calendars for a window, classify each
event as internal/external and by sub-type, and emit a JSON list of meetings
that meeting-prep OWNS (internal + relationship). External sales-shaped events
are flagged for hand-off to call-prep, not owned here.

Manual-run only. No cron, no scheduling, no writes.

Usage:
  resolve_meetings.py today
  resolve_meetings.py "2026-06-05"
  resolve_meetings.py "2026-06-05..2026-06-09"
  resolve_meetings.py "Weekly Leadership Sync"   # name search, next 30 days
  resolve_meetings.py                            # = today

Reads calendars via the `gws` CLI (google-calendar-api skill), dual config dirs.
Never uses raw googleapiclient. Output: JSON to stdout.
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

INTERNAL_DOMAINS = {"company.example"}
INTERNAL_PERSONAL = {"you@personal.example", "you@personal.example"}

# Titles that are holding blocks / not real meetings: skip entirely.
SKIP_TITLE_PATTERNS = [
    "focus time", "ooo", "out of office", "travel", "gym", "lunch",
    "block", "hold", "do not book", "dnb", "personal", "commute",
    "transit", "flight", "drive", "workout", "meditation", "break",
    "buffer", "prep time", "no meetings", "deep work", "busy",
]

# Sub-type detection. First match wins (ordered by specificity).
SUBTYPE_PATTERNS = [
    ("board", ["board meeting", "board call", "board sync"]),
    ("exec", ["exec", "executive", "leadership", "e-team", "eteam", "elt"]),
    ("all-hands", ["all hands", "all-hands", "town hall", "company meeting", "company-wide"]),
    ("project-review", ["product", "eng sync", "engineering", "sprint", "standup",
                        "stand-up", "retro", "planning", "project review",
                        "product review", "design review", "demo day"]),
    ("partner", ["partner", "alliance", "advisor", "advisory", "investor",
                 "check-in", "checkin", "catch up", "catch-up"]),
    ("1:1", ["1:1", "1-on-1", "one on one", "1 on 1", "/ ", " // ", " <> "]),
    ("team-sync", ["sync", "weekly", "team", "standup", "stand-up", "huddle"]),
]


def _gws_calendar(config_dir, time_min, time_max, q=None):
    params = {
        "calendarId": "primary",
        "timeMin": time_min,
        "timeMax": time_max,
        "singleEvents": True,
        "orderBy": "startTime",
        "maxResults": 50,
    }
    if q:
        params["q"] = q
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = os.path.expanduser(config_dir)
    try:
        out = subprocess.run(
            ["__HARNESS_HOME__/x_System/Scripts/gws", "calendar", "events", "list", "--params", json.dumps(params)],
            capture_output=True, text=True, env=env, timeout=90,
        )
        if out.returncode != 0:
            return [], (out.stderr or "non-zero exit").strip()[:300]
        data = json.loads(out.stdout or "{}")
        return data.get("items", data if isinstance(data, list) else []), None
    except subprocess.TimeoutExpired:
        return [], "timeout"
    except (json.JSONDecodeError, FileNotFoundError) as e:
        return [], f"{type(e).__name__}: {e}"[:300]


def _attendee_domains(event):
    domains = []
    for a in event.get("attendees", []) or []:
        email = (a.get("email") or "").lower()
        if "@" in email:
            domains.append(email.split("@", 1)[1])
    return domains


def _is_external(event):
    """External if at least one attendee is outside internal domains/personal."""
    for a in event.get("attendees", []) or []:
        email = (a.get("email") or "").lower()
        if not email or "@" not in email:
            continue
        if email in INTERNAL_PERSONAL:
            continue
        dom = email.split("@", 1)[1]
        if dom not in INTERNAL_DOMAINS:
            return True
    return False


def _subtype(title):
    t = (title or "").lower()
    for name, kws in SUBTYPE_PATTERNS:
        for kw in kws:
            if kw in t:
                return name
    return "team-sync"


def _should_skip(event):
    title = (event.get("summary") or "").lower()
    for p in SKIP_TITLE_PATTERNS:
        if p in title:
            return True
    # all-day events have only "date", no "dateTime"
    start = event.get("start", {})
    if "dateTime" not in start and "date" in start:
        return True
    # declined by Owner
    for a in event.get("attendees", []) or []:
        if a.get("self") and a.get("responseStatus") == "declined":
            return True
    return False


def _parse_window(arg):
    """Return (time_min_iso, time_max_iso, name_query)."""
    now = datetime.now(timezone.utc)
    if not arg or arg.lower() == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)
        return start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ"), None
    # date range YYYY-MM-DD..YYYY-MM-DD
    m = re.match(r"^(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$", arg)
    if m:
        return f"{m.group(1)}T00:00:00Z", f"{m.group(2)}T23:59:59Z", None
    # single date
    m = re.match(r"^(\d{4}-\d{2}-\d{2})$", arg)
    if m:
        d = m.group(1)
        nxt = (datetime.strptime(d, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        return f"{d}T00:00:00Z", f"{nxt}T00:00:00Z", None
    # otherwise treat as an event-name search over the next 30 days
    end = now + timedelta(days=30)
    return now.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ"), arg


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "today"
    time_min, time_max, name_q = _parse_window(arg)

    blocked = []
    events = []
    for cfg, label in (("~/.config/gws-work", "work"), ("~/.config/gws-personal", "personal")):
        items, err = _gws_calendar(cfg, time_min, time_max, q=name_q)
        if err:
            blocked.append(f"calendar({label}): {err}")
        for ev in items:
            ev["_calendar"] = label
            events.append(ev)

    # de-dup by event id across calendars
    seen = set()
    uniq = []
    for ev in events:
        eid = ev.get("id") or ev.get("iCalUID") or ev.get("summary", "") + str(ev.get("start"))
        if eid in seen:
            continue
        seen.add(eid)
        uniq.append(ev)

    owned, deferred, skipped = [], [], 0
    for ev in uniq:
        if _should_skip(ev):
            skipped += 1
            continue
        title = ev.get("summary") or "(no title)"
        external = _is_external(ev)
        attendees = [
            {"email": a.get("email"), "name": a.get("displayName"),
             "response": a.get("responseStatus")}
            for a in (ev.get("attendees") or [])
        ]
        rec = {
            "id": ev.get("id"),
            "title": title,
            "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
            "end": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
            "calendar": ev.get("_calendar"),
            "organizer": (ev.get("organizer") or {}).get("email"),
            "location": ev.get("location"),
            "hangout": ev.get("hangoutLink"),
            "description": (ev.get("description") or "")[:2000],
            "attendees": attendees,
            "attendee_domains": sorted(set(_attendee_domains(ev))),
            "external": external,
            "subtype": _subtype(title),
        }
        # External + sales-shaped -> defer to call-prep. meeting-prep still owns
        # external relationship meetings that are NOT sales-shaped (partner,
        # advisor, investor check-in) per the plan.
        sales_shaped = any(
            kw in title.lower()
            for kw in ["demo", "discovery", "pitch", "qbr", "prospect", "trial",
                       "walkthrough", "intro call", "sales"]
        )
        if external and sales_shaped:
            rec["defer_to"] = "call-prep"
            deferred.append(rec)
        else:
            owned.append(rec)

    print(json.dumps({
        "window": {"time_min": time_min, "time_max": time_max, "arg": arg,
                   "name_query": name_q},
        "owned": owned,
        "deferred_to_call_prep": deferred,
        "skipped_count": skipped,
        "blocked": blocked,
    }, indent=2))


if __name__ == "__main__":
    main()
