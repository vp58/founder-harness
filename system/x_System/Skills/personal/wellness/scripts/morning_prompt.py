#!/usr/bin/env python3
"""Wellness morning prompt.

Deterministic (no LLM). Posts the daily wellness goal prompt to the Discord
wellness thread. Designed to be run hourly by launchd
(com.harness.wellness-morning-prompt); it gates itself so it posts exactly
once per day, at the configured hour in the configured timezone. This makes
timezone changes a one-line config edit (timezone in morning_prompt_config.json), no
launchctl reload needed.

Logic per run:
  1. Load config (timezone, hour, thread_id) and state (last_posted date).
  2. Compute "now" in the configured timezone. If now.hour != config hour, or
     we already posted for today's date in that timezone, exit silently.
  3. Compose the prompt: greeting + "What are your goals for today? What did
     you do yesterday?" + a recap of yesterday's stated goals (parsed from
     yesterday's wellness log's "## Goals for Today" section) and/or the
     active goals in Goals.md, so Owner reports against them.
  4. Post via the vault send_message.py (token from Keychain, nothing here).
  5. Record today's date in the state file.

Usage:
  python3 morning_prompt.py            # normal launchd path (hour-gated)
  python3 morning_prompt.py --force    # post now regardless of hour/state
  python3 morning_prompt.py --dry-run  # print the message, never send
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import timedelta, datetime
from zoneinfo import ZoneInfo

VAULT = "__HARNESS_HOME__"
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "morning_prompt_config.json")
STATE_PATH = os.path.join(HERE, "morning_prompt_state.json")
GOALS_PATH = f"{VAULT}/Efforts/Personal/Wellness/Goals.md"
LOG_DIR_TMPL = f"{VAULT}/Efforts/Personal/Wellness/{{year}}/wellness-log-{{date}}.md"
SEND = f"{VAULT}/x_System/Scripts/notify.py"

DEFAULT_CONFIG = {
    "timezone": "UTC",
    "hour": 7,
    "thread_id": "YOUR_THREAD_ID",
}


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(default)


def extract_section(text, heading):
    """Return the bullet lines under a markdown '## <heading>' section."""
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)",
                  text, re.M | re.S)
    if not m:
        return []
    bullets = []
    for line in m.group(1).splitlines():
        s = line.strip()
        if s.startswith("- ") and "(pending)" not in s and "(none" not in s:
            bullets.append(s[2:].strip())
    return bullets


def active_goals():
    try:
        with open(GOALS_PATH) as f:
            return extract_section(f.read(), "Active Goals")
    except FileNotFoundError:
        return []


def yesterdays_goals(today):
    y = today - timedelta(days=1)
    path = LOG_DIR_TMPL.format(year=y.year, date=y.isoformat())
    try:
        with open(path) as f:
            return extract_section(f.read(), "Goals for Today")
    except FileNotFoundError:
        return []


DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|~?\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{1,2}\b")


def plain(text):
    """Plain bullet text: no metadata parens, no dates, no file paths."""
    t = re.sub(r"^\[.\]\s*", "", text)
    t = re.sub(r"\s*\([^()]*\)", "", t)
    t = re.sub(r"\s*\[\[.*?\]\]", "", t)
    t = DATE_RE.sub("", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ;,.")
    return t


def bullets(title, items):
    items = [plain(i) for i in items]
    items = [i for i in items if i]
    if not items:
        return []
    return ["", f"**{title}**"] + [f"- {i}" for i in items]


def compose(today, cfg=None):
    """Simple clear language, clean bullets, no dates."""
    lines = ["Good morning. What did you do yesterday, and what's the plan today?"]
    lines += bullets("Yesterday's plan", yesterdays_goals(today))
    lines += bullets("Your goals", active_goals())
    lines += bullets("Reminders", (cfg or {}).get("standing_reminders", []))
    return "\n".join(lines)


def activity_label(item):
    """Short plain label for a calendar or email hit: event or subject only."""
    t = re.sub(r"^(Calendar|Email) \([^)]*\): ", "", item)
    if item.startswith("Calendar"):
        t = t.split(",")[0]
    else:
        t = re.split(r" from ", t)[0]
    t = re.sub(r"^(Re|Fwd|Fw):\s*", "", t, flags=re.I)
    return plain(t)[:80]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="post now, ignore hour gate and state")
    ap.add_argument("--dry-run", action="store_true", help="print message, never send")
    args = ap.parse_args()

    cfg = load_json(CONFIG_PATH, DEFAULT_CONFIG)
    state = load_json(STATE_PATH, {})
    tz = ZoneInfo(cfg.get("timezone", "UTC"))
    now = datetime.now(tz)
    today = now.date()

    if not args.force:
        if now.hour != int(cfg.get("hour", 7)):
            return  # outside the posting window
        if state.get("last_posted") == today.isoformat():
            return  # already posted today

    msg = compose(today, cfg)
    # Prefill yesterday's activity from calendar + confirmation emails.
    try:
        sys.path.insert(0, HERE)
        import activity_prefill
        items, errs = activity_prefill.prefill(today - timedelta(days=1), tz, dry_run=args.dry_run)
        if items:
            seen, labels = set(), []
            for i in items:
                lab = activity_label(i)
                if lab and lab.lower() not in seen:
                    seen.add(lab.lower()); labels.append(lab)
            if labels:
                msg += "\n\n**I saw on your calendar and email**\n" + "\n".join(
                    f"- {l}" for l in labels[:6]) + "\nLogged. Tell me if any of it is wrong."
        if errs:
            srcs = sorted({"calendar" if e.startswith("calendar") else "email" for e in errs})
            msg += "\n\nI couldn't check your " + " or ".join(srcs) + " today."
    except Exception as e:  # never block the prompt
        print(f"activity prefill failed: {e}", file=sys.stderr)
    if args.dry_run:
        print(msg)
        return

    result = subprocess.run(
        [sys.executable, SEND, "--channel-id", str(cfg["thread_id"]), "--message", msg],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"send failed: {result.stderr.strip()}", file=sys.stderr)
        sys.exit(1)

    state["last_posted"] = today.isoformat()
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)
    print(f"posted wellness morning prompt for {today.isoformat()} ({cfg.get('timezone')})")


if __name__ == "__main__":
    main()
