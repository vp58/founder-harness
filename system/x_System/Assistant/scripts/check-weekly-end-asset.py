#!/usr/bin/env python3
"""check-weekly-end-asset.py: did this week's run of a weekly job actually land?

Shared end-asset verifier for weekly run-cron.sh jobs, called from their
job-verify.d/<job> entries. It is used twice:
  - by run-cron.sh verify_outcome() right after a run (legacy_verification), and
  - by weekly-catchup.py verifier_passes() before it re-fires a job.

Under the job_outcome contract ledger,
<job>.last-success.json is only stamped for enforced contracts, and every weekly
job is still rollout=shadow, so no heartbeat has been written since then.
weekly-catchup.py falls back to a last attempt that passed its own end-asset
gate, but EXEC jobs with no registered gate never pass one. Result: jobs that had
already delivered can be

repeated unnecessarily and then reported as "gave up".

The check is on the artifact, never on an exit code:
  --discord CHANNEL --marker TEXT  a message by the bot, containing TEXT
                                   (case-insensitive), posted at or after the slot
  --json-file PATH --json-ts KEY   a JSON report whose KEY timestamp is at or
                                   after the slot; --json-min KEY=N requires an
                                   integer field >= N; --json-empty KEY requires
                                   a list/dict field (dotted path allowed) to be empty or absent
  --file-glob GLOB                 a non-empty file whose stem is an ISO date at
                                   or after the slot date
All given checks must pass. The slot is the most recent past
StartCalendarInterval of the job's LaunchAgent plist. Read-only.
Exit 0 = landed, 1 = missing or unreadable (reason on stdout).
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import plistlib
import subprocess
import sys
from pathlib import Path

VAULT = Path("__HARNESS_HOME__")
FETCH = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/fetch_messages.py"
AGENTS = Path.home() / "Library/LaunchAgents"
BOT = "Harness"


def weekly_slot(job: str, now: dt.datetime) -> dt.datetime:
    for p in sorted(AGENTS.glob("com.harness.*.plist")):
        try:
            d = plistlib.loads(p.read_bytes())
        except Exception:
            continue
        args = d.get("ProgramArguments") or []
        sci = d.get("StartCalendarInterval")
        if len(args) >= 2 and args[0].endswith("run-cron.sh") and args[1] == job and isinstance(sci, dict) and "Weekday" in sci:
            py_wd = (int(sci["Weekday"]) - 1) % 7  # launchd 0/7 = Sunday, Python 0 = Monday
            cand = now.replace(hour=int(sci.get("Hour", 0)), minute=int(sci.get("Minute", 0)), second=0, microsecond=0)
            cand -= dt.timedelta(days=(now.weekday() - py_wd) % 7)
            if cand > now:
                cand -= dt.timedelta(days=7)
            return cand
    raise SystemExit(f"FAILED: no weekly run-cron.sh plist found for job {job}")


def parse_ts(s: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.astimezone()


def check_discord(channel: str, marker: str, slot: dt.datetime, limit: int) -> str:
    r = subprocess.run(["/usr/bin/python3", str(FETCH), "--channel-id", channel, "--limit", str(limit)],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"could not read Discord channel {channel}: {(r.stderr or r.stdout)[:200]}")
    for m in json.loads(r.stdout):
        if (m.get("author") or {}).get("username") != BOT:
            continue
        if marker.lower() not in (m.get("content") or "").lower():
            continue
        ts = parse_ts(m["timestamp"])
        if ts >= slot:
            return f"Discord {channel} post {m['id']} at {ts.isoformat()} carries {marker!r}"
        break  # newest matching post predates the slot
    raise RuntimeError(f"no bot post carrying {marker!r} in channel {channel} since {slot.isoformat()}")


def check_json(path: str, ts_key: str, mins: list[str], empties: list[str], slot: dt.datetime) -> str:
    data = json.loads(Path(path).read_text())
    ts = parse_ts(data[ts_key])
    if ts < slot:
        raise RuntimeError(f"{Path(path).name} {ts_key}={ts.isoformat()} predates slot {slot.isoformat()}")
    for spec in mins:
        k, n = spec.split("=", 1)
        if int(data.get(k) or 0) < int(n):
            raise RuntimeError(f"{Path(path).name} {k}={data.get(k)} below {n}")
    for k in empties:
        v = data
        for part in k.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v:
            raise RuntimeError(f"{Path(path).name} {k} is not empty: {str(v)[:160]}")
    return f"{Path(path).name} {ts_key}={ts.isoformat()}"


def check_glob(pattern: str, slot: dt.datetime) -> str:
    for f in sorted(glob.glob(pattern), reverse=True):
        p = Path(f)
        try:
            day = dt.date.fromisoformat(p.stem[:10])
        except ValueError:
            continue
        if day >= slot.date() and p.stat().st_size > 0:
            return f"{p.name} ({p.stat().st_size} bytes)"
    raise RuntimeError(f"no non-empty dated file matching {pattern} on or after {slot.date()}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--discord")
    ap.add_argument("--marker")
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--json-file")
    ap.add_argument("--json-ts")
    ap.add_argument("--json-min", action="append", default=[])
    ap.add_argument("--json-empty", action="append", default=[])
    ap.add_argument("--file-glob")
    a = ap.parse_args()

    now = dt.datetime.now().astimezone()
    slot = weekly_slot(a.job, now)
    found = []
    try:
        if a.discord:
            found.append(check_discord(a.discord, a.marker or "", slot, a.limit))
        if a.json_file:
            found.append(check_json(a.json_file, a.json_ts or "swept_at", a.json_min, a.json_empty, slot))
        if a.file_glob:
            found.append(check_glob(a.file_glob, slot))
    except Exception as exc:  # noqa: BLE001 - every failure is a failed check
        print(f"FAILED: {a.job}: {exc}")
        return 1
    if not found:
        print(f"FAILED: {a.job}: no end-asset check configured")
        return 1
    print(f"HEALTHY: {a.job} slot {slot.isoformat()}: " + "; ".join(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
