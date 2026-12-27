"""Only the 9 AM reminder is calendar-gated. Missing evidence runs the full skill."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())


def calendar(month):
    following = (month + dt.timedelta(days=32)).replace(day=1)
    params = dict(calendarId="primary", singleEvents=True, q="All-Hands",
                  timeMin=month.isoformat(), timeMax=following.isoformat(),
                  fields="nextPageToken,items(summary,status,start,end)")
    result = subprocess.run(["/opt/homebrew/bin/gws-example", "calendar", "events", "list",
                             "--params", json.dumps(params)], capture_output=True, text=True,
                            check=True, timeout=25,
                            env=dict(os.environ, GOOGLE_WORKSPACE_CLI_CONFIG_DIR=str(Path.home()/".config/gws-work")))
    return json.loads(result.stdout)


def check(now, fetch=calendar):
    if now.hour != 9:
        return 0, "builder or unscheduled run"
    month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    try:
        data = fetch(month)
        if data.get("nextPageToken") or data.get("error"):
            return 0, "calendar incomplete"
        meetings = [m for m in data["items"] if m.get("summary") == "Monthly All-Hands Meeting"]
        if len(meetings) != 1:
            return 0, "meeting not uniquely identified"
        event = meetings[0]
        if event.get("status") == "cancelled":
            return 10, "meeting cancelled"
        if event.get("status") != "confirmed":
            return 0, "status uncertain"
        start, end = [dt.datetime.fromisoformat(event[k]["dateTime"].replace("Z","+00:00"))
                      for k in ("start","end")]
        if start >= end or start < month or start.astimezone(ET).month != month.month:
            return 0, "timing uncertain"
        if end <= now:
            return 10, "meeting finished"
        if (start.astimezone(ET).date() - now.date()).days > 7:
            return 10, "outside seven-day reminder window"
        return 0, "reminder due"
    except (OSError, subprocess.SubprocessError, KeyError, AttributeError, TypeError, ValueError):
        return 0, "calendar unverified; use full skill"


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        code, reason = check(dt.datetime.now(ET))
        print(reason)
        sys.exit(code)
