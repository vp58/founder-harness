#!/usr/bin/env python3
"""Weekly check-in for the YourProduct AIO + SEO / topical-authority plan.

Posts a short status nudge into the cx-chat Discord thread that owns the plan.
Deterministic: reads the plan note, pulls the Next actions and cadence, checks
git for when the plan and related YourProduct marketing docs were last touched, and
posts a concise weekly prompt. No LLM in the path.

Wired via launchd: com.harness.yourproduct-aio-weekly-checkin (Mondays 09:00 ET).
"""
import subprocess
import datetime
import os
import re

VAULT = "__HARNESS_HOME__"
THREAD_ID = "100000000009140624"
SEND = f"{VAULT}/x_System/Scripts/notify.py"

PLAN = f"{VAULT}/Efforts/YourProduct/Marketing/YourProduct AIO and SEO Plan.md"
RELATED = [
    PLAN,
    f"{VAULT}/Efforts/YourProduct/Marketing/YourProduct Topical-Authority Plan.md",
    f"{VAULT}/Efforts/Tasks/Active/AIO for YourProduct.md",
]


def last_commit_date(path):
    try:
        out = subprocess.run(
            ["git", "-C", VAULT, "log", "-1", "--format=%cd", "--date=short", "--", path],
            capture_output=True, text=True, timeout=30,
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def extract_next_actions(text):
    m = re.search(r"##\s*Next actions\s*\n(.+?)(?:\n##\s|\Z)", text, re.S)
    if not m:
        return []
    lines = []
    for ln in m.group(1).splitlines():
        ln = ln.strip()
        mm = re.match(r"^\d+\.\s+(.*)", ln)
        if mm:
            item = re.sub(r"\*\*|`", "", mm.group(1)).strip()
            item = re.split(r"[.(]", item)[0].strip()
            lines.append(item)
    return lines[:5]


def main():
    if not os.path.exists(PLAN):
        msg = ("Weekly YourProduct AIO/SEO check-in: plan note not found at expected path. "
               "Someone moved or renamed it. Path checked: " + PLAN)
        subprocess.run(["python3", SEND, "--channel-id", THREAD_ID, "--message", msg], timeout=60)
        return

    with open(PLAN) as f:
        text = f.read()

    actions = extract_next_actions(text)
    plan_touched = last_commit_date(PLAN)
    freshness = " · ".join(
        f"{os.path.basename(p).replace('.md','')}: {last_commit_date(p)}"
        for p in RELATED
    )

    today = datetime.date.today().strftime("%b %d")
    lines = [
        f"Weekly check-in on the YourProduct AIO + SEO plan ({today}).",
        "",
        f"Plan last edited: {plan_touched}. Flag term locked: <your target term>.",
    ]
    if actions:
        lines.append("")
        lines.append("Open next actions still on the plan:")
        for a in actions:
            lines.append(f"- {a}")
    lines.append("")
    lines.append("What moved this week, and which of these do you want to push next? "
                 "Reply here and I will run it.")
    lines.append("")
    lines.append(f"Docs freshness: {freshness}")

    msg = "\n".join(lines)
    subprocess.run(["python3", SEND, "--channel-id", THREAD_ID, "--message", msg], timeout=60)


if __name__ == "__main__":
    main()
