#!/usr/bin/env python3
"""Wellness activity prefill (read-only on Google, writes only the vault log).

Pulls a given day's calendar events (personal + work, primary calendar) and
confirmation emails (personal + work) that match wellness activities
(sports, therapy, gym, massage and similar), then writes
them into that day's wellness log under "## Detected Activity (auto)".

Called by morning_prompt.py for yesterday before the prompt posts, so the
prompt can say "I saw X, Y, confirm?" instead of asking cold. Never blocks
the prompt: any Google failure is recorded in the output as unverified.

Usage:
  python3 activity_prefill.py                  # yesterday, in the configured timezone
  python3 activity_prefill.py --date YYYY-MM-DD
  python3 activity_prefill.py --dry-run
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import json
import os
import re
import subprocess
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

VAULT = "__HARNESS_HOME__"
GWS = f"{VAULT}/x_System/Scripts/gws-acct"
LOG_TMPL = f"{VAULT}/Efforts/Personal/Wellness/{{year}}/wellness-log-{{date}}.md"
SECTION = "## Detected Activity (auto)"

KEYWORDS = [
    "pickleball", "pickle", "open play", "courtreserve", "physio", "physical therapy",
    "rehab", "mobility", "gym", "workout", "training", "massage",
    "golf", "surf", "yoga", "pilates", "swim", "tennis", "padel", "run", "ride",
]
GMAIL_QUERY = (
    "(pickleball OR courtreserve OR \"open play\" OR physio OR \"physical therapy\" "
    "OR gym OR massage OR golf OR surf OR yoga OR pilates OR tennis OR padel OR booking "
    "OR \"registration confirmation\")"
)
ACCOUNTS = ["personal", "work"]


def gws(account, *args):
    try:
        out = subprocess.run([GWS, account, *args], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    if out.returncode != 0:
        return None, (out.stderr or out.stdout).strip()[:200]
    try:
        return json.loads(out.stdout), None
    except json.JSONDecodeError:
        return None, "unparseable gws output"


def matches(text):
    t = (text or "").lower()
    return any(re.search(rf"\b{re.escape(k)}\b", t) for k in KEYWORDS)


def calendar_items(day, tz):
    start = datetime.combine(day, datetime.min.time(), tz)
    end = start + timedelta(days=1)
    found, errors = [], []
    for acct in ACCOUNTS:
        data, err = gws(acct, "calendar", "events", "list", "--params", json.dumps({
            "calendarId": "primary", "timeMin": start.isoformat(), "timeMax": end.isoformat(),
            "singleEvents": True, "orderBy": "startTime"}))
        if err:
            errors.append(f"calendar {acct}: {err}")
            continue
        for ev in data.get("items", []):
            summ = ev.get("summary", "")
            if not matches(summ + " " + (ev.get("location") or "")):
                continue
            s = ev.get("start", {})
            when = s.get("dateTime")
            if when:
                when = datetime.fromisoformat(when).astimezone(tz).strftime("%-I:%M %p")
            else:
                when = "all day"
            loc = f", {ev['location']}" if ev.get("location") else ""
            found.append(f"Calendar ({acct}): {summ}, {when} ET{loc}")
    return found, errors


def email_items(day):
    q = f"{GMAIL_QUERY} after:{day:%Y/%m/%d} before:{day + timedelta(days=1):%Y/%m/%d}"
    found, errors = [], []
    for acct in ACCOUNTS:
        data, err = gws(acct, "gmail", "users", "messages", "list", "--params",
                        json.dumps({"userId": "me", "q": q, "maxResults": 15}))
        if err:
            errors.append(f"gmail {acct}: {err}")
            continue
        for m in data.get("messages", []) or []:
            msg, err = gws(acct, "gmail", "users", "messages", "get", "--params", json.dumps({
                "userId": "me", "id": m["id"], "format": "metadata",
                "metadataHeaders": ["Subject", "From"]}))
            if err:
                continue
            hdr = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            snippet = (msg.get("snippet") or "")[:160]
            found.append(f"Email ({acct}): {hdr.get('Subject', '')} from {hdr.get('From', '')}: {snippet}")
    return found, errors


def write_log(day, lines):
    path = LOG_TMPL.format(year=day.year, date=day.isoformat())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    block = SECTION + "\n\n" + "\n".join(f"- {l}" for l in lines) + "\n"
    if os.path.exists(path):
        text = open(path).read()
        if SECTION in text:
            text = re.sub(rf"{re.escape(SECTION)}.*?(?=^## |\[\[Wellness\]\]|\Z)",
                          block + "\n", text, flags=re.S | re.M)
        elif "[[Wellness]]" in text:
            text = text.replace("[[Wellness]]", block + "\n[[Wellness]]", 1)
        else:
            text += "\n" + block
    else:
        text = (f"---\ndate: {day.isoformat()}\ntags: [Personal/Wellness]\n---\n\n"
                f"# Wellness Log {day.isoformat()}\n\n{block}\n## Context\n\n"
                "- Prefilled from calendar and email; other fields not captured.\n\n[[Wellness]]\n")
    with open(path, "w") as f:
        f.write(text)
    return path


def prefill(day, tz, dry_run=False):
    cal, cerr = calendar_items(day, tz)
    mail, merr = email_items(day)
    lines = cal + mail
    if not lines:
        lines = ["No matching calendar events or confirmation emails found."]
    for e in cerr + merr:
        lines.append(f"Unverified, source failed: {e}")
    if not dry_run and (cal or mail):
        write_log(day, lines)
    return cal + mail, cerr + merr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--tz", default=_owner_settings.time_zone())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    tz = ZoneInfo(a.tz)
    day = date.fromisoformat(a.date) if a.date else datetime.now(tz).date() - timedelta(days=1)
    items, errs = prefill(day, tz, a.dry_run)
    print(json.dumps({"date": day.isoformat(), "items": items, "errors": errs}, indent=2))


if __name__ == "__main__":
    main()
