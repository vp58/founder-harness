"""/health - aggregate healthcheck status across cx-chat, slack, deploy-drift.

Backing source: x_System/Assistant/scripts/healthcheck/*.log plus the parallel
run-slack-healthcheck and run-deploy-drift-check logs under Assistant/scripts/.
For each known healthcheck, read the last non-empty line of its log and surface
the timestamp + status indicator.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ._common import VAULT, response

SCRIPTS = VAULT / "x_System/Assistant/scripts"

# (display name, log path)
CHECKS: list[tuple[str, Path]] = [
    ("cx-chat", SCRIPTS / "healthcheck/cx-chat-healthcheck.log"),
    ("cx-chat-stderr", SCRIPTS / "healthcheck/cx-chat-healthcheck.stderr.log"),
    ("slack", SCRIPTS / "slack-healthcheck.log"),
    ("deploy-drift", SCRIPTS / "deploy-drift-check.log"),
]


def _tail(path: Path) -> str:
    if not path.exists():
        return "(no log)"
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except Exception as exc:  # noqa: BLE001
        return f"(read error: {exc})"
    if not lines:
        return "(empty)"
    return lines[-1][:200]


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    rows: list[str] = []
    for name, path in CHECKS:
        tail = _tail(path)
        rows.append(f"- **{name}**: {tail}")
    logger.info("/health rows=%s", len(rows))
    return response("**Healthchecks**\n" + "\n".join(rows))
