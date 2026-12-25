"""/nightly - last nightly helper output (assets built overnight).

Backing source: Inbox/Nightly Helper/Nightly Helper YYYY-MM-DD.md (produced
by com.harness.nightly-helper at 03:00 daily). Returns the most recent file.
"""
from __future__ import annotations

import logging
from typing import Any

from ._common import INBOX, latest_in_dir, read_file_safe, response


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    root = INBOX / "Nightly Helper"
    latest = latest_in_dir(root, "Nightly Helper *.md")
    if not latest:
        return response(
            f"No Nightly Helper notes found under `{root.relative_to(INBOX.parent)}`."
        )
    logger.info("/nightly latest=%s", latest)
    body = read_file_safe(latest, max_chars=1700)
    return response(f"**{latest.stem}**\n\n{body}")
