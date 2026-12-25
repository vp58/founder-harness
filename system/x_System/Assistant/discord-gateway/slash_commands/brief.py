"""/brief [date] - fetch today's Daily Brief from the canonical Inbox file.

Backing source: Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md (produced by
the morning-pulse schedule, at 6:45 when it is on). If the file does not exist for
the requested date, returns a message saying so. Does NOT regenerate the brief
synchronously (the morning-pulse skill is multi-step and can take minutes; a
slash command should not block on it). To force regen, the cron-trigger pattern
is the right one.
"""
from __future__ import annotations

import logging
from typing import Any

from ._common import INBOX, get_option, read_file_safe, response, today_str


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    date_str = get_option(interaction, "date") or today_str()
    brief_path = INBOX / "Daily Briefs" / f"Daily Brief {date_str}.md"
    logger.info("/brief date=%s path=%s exists=%s", date_str, brief_path, brief_path.exists())
    if not brief_path.exists():
        return response(
            f"No Daily Brief found for {date_str}. "
            f"The morning pulse writes it at 6:45 when its schedule is on: `{brief_path.relative_to(INBOX.parent)}`."
        )
    body = read_file_safe(brief_path, max_chars=1700)
    return response(f"**Daily Brief {date_str}**\n\n{body}")
