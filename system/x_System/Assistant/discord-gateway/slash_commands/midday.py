"""/midday - run the midday ping skill now.

Backing source: x_System/Skills/personal/midday-ping/SKILL.md. The skill is
prose-only (no script entry yet), so this stub reads the cached midday-ping
note for today if present and otherwise returns a clear "not yet run today"
message with the manifest-known cron time (13:00 local).
"""
from __future__ import annotations

import logging
from typing import Any

from ._common import INBOX, read_file_safe, response, today_str


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    date_str = today_str()
    # Midday-ping writes to Inbox/Daily Briefs/Midday Ping YYYY-MM-DD.md if present;
    # fall back to a probe of common locations.
    candidates = [
        INBOX / "Daily Briefs" / f"Midday Ping {date_str}.md",
        INBOX / f"Midday Ping {date_str}.md",
    ]
    for path in candidates:
        if path.exists():
            logger.info("/midday hit %s", path)
            return response(f"**Midday Ping {date_str}**\n\n{read_file_safe(path)}")
    logger.info("/midday no cached note for %s", date_str)
    return response(
        f"No Midday Ping note for {date_str} yet. "
        f"Cron fires at 13:00 local (com.harness.midday-ping)."
    )
