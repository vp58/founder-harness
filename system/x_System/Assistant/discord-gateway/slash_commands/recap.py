"""/recap [date] - fetch the evening recap for a date.

Backing source: x_System/Skills/personal/evening-recap/SKILL.md. The skill
writes to Inbox/Daily Briefs/Evening Recap YYYY-MM-DD.md (cron at 18:30).
This stub reads the cached note; on-demand regeneration is left to the cron.
"""
from __future__ import annotations

import logging
from typing import Any

from ._common import INBOX, get_option, read_file_safe, response, today_str


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    date_str = get_option(interaction, "date") or today_str()
    candidates = [
        INBOX / "Daily Briefs" / f"Evening Recap {date_str}.md",
        INBOX / f"Evening Recap {date_str}.md",
    ]
    for path in candidates:
        if path.exists():
            logger.info("/recap hit %s", path)
            return response(f"**Evening Recap {date_str}**\n\n{read_file_safe(path)}")
    logger.info("/recap miss for %s", date_str)
    return response(
        f"No Evening Recap for {date_str} yet. "
        f"Cron fires at 18:30 local (com.harness.evening-recap)."
    )
