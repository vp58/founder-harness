#!/usr/bin/env python3
"""Is this computer's copy of the system up to date with the shared Git repository?

Run it on every computer that runs jobs. A computer that falls behind keeps running old versions of your
skills. It fetches origin/main and alerts when this copy is more than DRIFT_THRESHOLD commits behind, or
when something has waited longer than DRIFT_AGE_HOURS. With no Git remote there is nothing to compare.

Exit codes: 0 up to date (or no remote), 1 behind and alerted, 2 the check or the alert failed.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(VAULT / "x_System/Scripts"))
import network  # noqa: E402

THRESHOLD = int(os.environ.get("DRIFT_THRESHOLD", "5"))
AGE_HOURS = int(os.environ.get("DRIFT_AGE_HOURS", "12"))


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=VAULT, timeout=120,
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))


def alert(message: str) -> bool:
    print(message, file=sys.stderr)
    r = subprocess.run([sys.executable, str(VAULT / "x_System/Scripts/notify.py"), "--channel-id", "errors", "--message", message],
                       capture_output=True, text=True, timeout=120)
    if r.returncode:
        print(f"alert not sent: {r.stderr.strip()[-300:]}", file=sys.stderr)
    return r.returncode == 0


def main() -> int:
    if git("remote", "get-url", "origin").returncode:
        print("OK: this copy has no shared repository, so there is nothing to compare")
        return 0
    r = git("fetch", "--quiet", "origin", "main")
    if r.returncode:
        alert(f"{network.this()} could not check for updates: git fetch failed: {r.stderr.strip()[-300:]}")
        return 2
    # Oldest first: the age that matters is how long the first missing change has waited.
    waiting = git("log", "--reverse", "--format=%ct", "HEAD..origin/main").stdout.split()
    if not waiting:
        print("OK: up to date with origin/main")
        return 0
    age = (time.time() - int(waiting[0])) / 3600
    if len(waiting) <= THRESHOLD and age <= AGE_HOURS:
        print(f"OK: {len(waiting)} commits behind, oldest {age:.1f}h, within limits")
        return 0
    sent = alert(f"{network.this()} is {len(waiting)} commits behind the shared repository; the oldest has waited {age:.1f} hours. "
                 f"Jobs there run old versions. On {network.this()}, run: {VAULT}/x_System/Scripts/safe-pull.sh")
    return 1 if sent else 2


if __name__ == "__main__":
    raise SystemExit(main())
