#!/usr/bin/env python3
"""Put saved email notes back up as send cards, never before the day Owner named.

When the owner postpones sending, remove any live approval cards immediately.
A live card can be tapped by accident on the wrong day, so
the cards come down and the exact bytes wait in a pack file until the day.

  stage_saved_notes.py <pack.json> [--only a,b] [--skip a,b] [--check]

Sends nothing. Each note goes through request_approval.py with all its checks, and Owner taps it.
Safe to run again: a note with a live card, or already sent, is left alone. Three run at a time.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse, datetime as dt, json, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = Path(__file__).resolve().parents[5]
GATE = VAULT / "x_System/Assistant/discord-gateway"
STAGE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/request_approval.py"


def state(n, since):
    """live / sent / '' for this recipient and subject, from the approval records."""
    for where, word in (("inflight", "sent"), ("completed", "sent"), ("pending", "live")):
        for f in (GATE / where).glob("*.json"):
            if f.stat().st_mtime < since:
                continue
            try:
                r = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            e = r.get("email") or (r.get("pending") or {}).get("email") or {}
            if e.get("to", "").lower() == n["to"].lower() and e.get("subject") == n["subject"]:
                return word
    return ""


def stage(pack, n, folder):
    body = Path(folder) / f"{n['name']}.txt"
    body.write_text(n["body"])
    cmd = [sys.executable, str(STAGE), "--channel-id", pack["thread"], "--no-wait", "--send-operation", "gmail_send",
           "--draft-file", str(body), "--action", "email send", "--target", n["to"], "--task", pack["task"],
           "--email-account", n["account"], "--email-to", n["to"], "--email-subject", n["subject"],
           "--email-body-file", str(body), "--email-topic", n["topic"], "--email-new-intent", n["new_intent"]]
    for flag, k in (("--email-cc", "cc"), ("--email-thread-id", "thread_id"), ("--email-message-id", "message_id")):
        if n.get(k):
            cmd += [flag, n[k]]
    try:
        r = subprocess.run(cmd, cwd=VAULT, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return "FAILED: no answer in 15 minutes"
    return "staged" if r.returncode == 0 else f"FAILED: {(r.stderr or r.stdout).strip()[-700:]}"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("pack"), a.add_argument("--only", default=""), a.add_argument("--skip", default="")
    a.add_argument("--check", action="store_true", help="say what would happen; stage nothing")
    a = a.parse_args()
    pack = json.loads(Path(a.pack).read_text())
    today, day = dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date(), dt.date.fromisoformat(pack["not_before"])
    if today < day and not a.check:
        sys.exit(f"Refused: these notes wait until {day:%A, %B %-d, %Y}. Nothing staged.")
    since = dt.datetime.fromisoformat(pack["saved_at"]).timestamp()
    only, skip = ({x for x in s.split(",") if x} for s in (a.only, a.skip))
    todo, bad = [], 0
    for n in pack["notes"]:
        s = "skipped" if n["name"] in skip or (only and n["name"] not in only) else state(n, since)
        if s or a.check:
            print(f"{n['name']}: {s or 'ready to stage'}")
        else:
            todo.append(n)
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(3) as pool:
        for n, out in zip(todo, pool.map(lambda n: stage(pack, n, folder), todo)):
            bad += out != "staged"
            print(f"{n['name']}: {out}", flush=True)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
