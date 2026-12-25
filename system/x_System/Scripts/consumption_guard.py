#!/usr/bin/env python3
"""Fail-closed guard against automatic switches to pay-per-use APIs.

Rule `subscription-only-no-consumption-fallback`:
Automations must never automatically fall back to a pay-per-use API
across any workflow or background job.

Any automation, fallback chain or retry path that is about to move from a
subscription or credit-grant path onto a consumption (pay-per-use) API key
calls `block()` instead. It posts one alert to Discord #errors (rate limited
per key, once an hour) and raises ConsumptionSwitchBlocked. Nothing is
retried on the paid path.

A deliberate, Owner-approved consumption use is not a switch: it is the first
and only provider the caller chose. Those uses are listed in
`Atlas/Reference/Consumption API Uses and Approvals.md`; this guard does
not gate them.

CLI (for shell wrappers):
    python3 consumption_guard.py block --tool codex --from subscription \
        --to openai-api --reason "allowance at 100%"
Exit code 3 means blocked.
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path(_HARNESS))      # this folder, wherever it is
SEND = VAULT / "x_System/Scripts/notify.py"
ERRORS_CHANNEL = "100000000007366903"
STATE_DIR = Path.home() / ".cache" / "consumption-guard"
ALERT_EVERY_SEC = 3600

# Environment variables that turn a CLI or SDK onto metered API billing.
CONSUMPTION_ENV = (
    "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
    "XAI_API_KEY",
)


class ConsumptionSwitchBlocked(RuntimeError):
    """Raised instead of falling onto a pay-per-use API."""


def _alert(key: str, message: str) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = STATE_DIR / (key.replace("/", "_")[:80] + ".last")
        now = time.time()
        if stamp.exists() and now - stamp.stat().st_mtime < ALERT_EVERY_SEC:
            return
        stamp.write_text(str(now))
        subprocess.run(
            ["python3", str(SEND), "--channel-id", ERRORS_CHANNEL,
             "--message", message],
            capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
        )
    except Exception:  # noqa: BLE001 - the block must hold even if the alert fails
        pass


def block(tool: str, from_path: str, to_path: str, reason: str,
          caller: str = "") -> None:
    """Refuse an automatic switch to a consumption API. Always raises."""
    caller = caller or Path(sys.argv[0]).name
    host = os.uname().nodename.split(".")[0]
    msg = (
        f"Blocked a paid API switch on {host}.\n\n"
        f"**What:** {tool} tried to move from {from_path} to {to_path}, "
        f"a pay-per-use API.\n"
        f"**Why:** {reason}\n"
        f"**Job:** {caller}\n"
        f"**Rule:** subscription only. Automations must never auto-switch to a "
        f"consumption API.\n"
        f"**Result:** the job stopped on this step. Nothing was billed.\n"
        f"**For Owner:** nothing unless you want this job to use the paid API. "
        f"That needs your explicit approval for this exact use."
    )
    _alert(f"{tool}-{to_path}-{caller}", msg)
    raise ConsumptionSwitchBlocked(
        f"consumption switch blocked: {tool} {from_path} -> {to_path} ({reason})"
    )


def scrub_env(env: dict | None = None) -> dict:
    """Copy of env with every metered-billing API key removed."""
    env = dict(os.environ if env is None else env)
    for k in CONSUMPTION_ENV:
        env.pop(k, None)
    return env


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("block")
    b.add_argument("--tool", required=True)
    b.add_argument("--from", dest="from_path", required=True)
    b.add_argument("--to", dest="to_path", required=True)
    b.add_argument("--reason", required=True)
    b.add_argument("--caller", default="")
    a = ap.parse_args()
    try:
        block(a.tool, a.from_path, a.to_path, a.reason, a.caller)
    except ConsumptionSwitchBlocked as e:
        print(str(e), file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
