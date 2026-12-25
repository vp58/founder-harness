"""/nudge - fire the daily-nudge engine right now.

Backing source: x_System/Skills/automations/daily-nudge/send_nudge.py. That
script is the same entry point the cron uses, so calling it directly keeps
the data path identical to the scheduled run. The script posts to Discord
itself; this handler just confirms the dispatch and returns its tail output.
"""
from __future__ import annotations

import logging
import sys
from typing import Any

from ._common import VAULT, response, run_script

SCRIPT = VAULT / "x_System/Skills/automations/daily-nudge/send_nudge.py"


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    if not SCRIPT.exists():
        return response(f"send_nudge.py not found at {SCRIPT}")
    rc, out = run_script([sys.executable, str(SCRIPT)], timeout=180)
    logger.info("/nudge rc=%s out_chars=%s", rc, len(out))
    if rc != 0:
        return response(f"Nudge failed (rc={rc}):\n```\n{out[:1400]}\n```")
    tail = out[-1400:] if len(out) > 1400 else out
    return response(f"Nudge dispatched.\n```\n{tail}\n```")
