"""#local lane health check (local model on the host machine). Checks only: never generates tokens, never loads a model.

Run by the com.harness.local-lane-health LaunchAgent through run-cron.sh,
which posts any non-zero exit to #errors. Exit 0 means healthy or deliberately
switched off.

Checks:
1. Kill switch: if the lane is switched off on purpose, report and exit 0.
2. LM Studio answers on loopback and local-qwen3.6-35b-a3b is loaded (v0 listing).
3. The bridge LaunchAgent is running.
4. No #local job has waited in the queue more than 20 minutes, and no running
   #local job has an expired lease.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

STATE = Path.home() / "Library/Application Support/Harness/codex-discord"
DB = STATE / "jobs.sqlite3"
KILL_SWITCH = STATE / "local-lane.disabled"
MODEL_ID = "local-qwen3.6-35b-a3b"
MAX_QUEUE_WAIT = 20 * 60


def model_state() -> str:
    try:
        with urllib.request.urlopen("http://127.0.0.1:1234/api/v0/models", timeout=5) as response:
            data = json.loads(response.read())
    except Exception as exc:
        return f"LM Studio is not answering on 127.0.0.1:1234 ({type(exc).__name__})"
    for item in data.get("data", []):
        if item.get("id") == MODEL_ID:
            return "" if item.get("state") == "loaded" else f"{MODEL_ID} is {item.get('state')}"
    return f"{MODEL_ID} is not in LM Studio's model list"


def bridge_running() -> str:
    uid = subprocess.run(["/usr/bin/id", "-u"], capture_output=True, text=True).stdout.strip()
    result = subprocess.run(
        ["/bin/launchctl", "print", f"gui/{uid}/com.harness.codex-discord-bridge"],
        capture_output=True, text=True, timeout=10,
    )
    if result.returncode != 0 or "state = running" not in result.stdout:
        return "the Codex bridge LaunchAgent is not running"
    return ""


def queue_problems() -> list[str]:
    if not DB.exists():
        return ["the bridge job database is missing"]
    now = int(time.time())
    problems = []
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=15) as db:
        db.execute("PRAGMA busy_timeout=15000")
        columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)")}
        if "lane" not in columns:
            return ["the job database has no lane column; the bridge has not loaded the #local code"]
        oldest = db.execute(
            "SELECT MIN(created_at) FROM jobs WHERE lane='local' AND state='queued' AND ready=1"
        ).fetchone()[0]
        if oldest and now - int(oldest) > MAX_QUEUE_WAIT:
            problems.append(f"a #local job has waited {(now - int(oldest)) // 60} minutes")
        expired = db.execute(
            "SELECT COUNT(*) FROM jobs WHERE lane='local' AND state='running' AND lease_until < ?",
            (now,),
        ).fetchone()[0]
        if expired:
            problems.append(f"{expired} running #local job(s) have an expired lease")
    return problems


def main() -> int:
    if KILL_SWITCH.exists():
        print("local lane is switched off on purpose (kill switch present); nothing to check")
        return 0
    problems = [p for p in (model_state(), bridge_running()) if p] + queue_problems()
    if problems:
        print("#local lane unhealthy: " + "; ".join(problems) + ". Messages in #local get the offline reply or wait.")
        return 1
    print("#local lane healthy: model loaded, bridge running, queue moving")
    return 0


if __name__ == "__main__":
    sys.exit(main())
