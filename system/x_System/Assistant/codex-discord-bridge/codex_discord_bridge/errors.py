from __future__ import annotations

"""Loud failure reporting for the Codex Discord bridge.

Every failure mode in this bridge must become visible to Owner without them
having to notice that nothing arrived. This module is the single escape hatch:
anything that prevents a Codex answer from reaching Discord gets announced in
#errors. It is deliberately best-effort and never raises, so a reporting
failure can never mask or replace the original failure.
"""

import asyncio
import json
import logging
import os
import socket
import time
from pathlib import Path

log = logging.getLogger("codex_discord_bridge.errors")

ERRORS_CHANNEL_ID = "YOUR_ERRORS_CHANNEL_ID"
_MAX_DETAIL = 1200
_DEDUPE_WINDOW_SECONDS = 300
_recent: dict[str, float] = {}

# In-process suppression is not enough for a startup failure. launchd restarts
# this job on every non-zero exit with a 10 second throttle, so a refusal to
# start is a NEW process each time and the in-memory table is empty every time.
# Without a file the whole crash loop reports, once every 10 seconds, forever.
DEDUPE_STATE_FILE = (
    Path.home()
    / "Library/Application Support/Harness/codex-discord/error-dedupe.json"
)
_PERSISTENT_WINDOW_SECONDS = 3600


def _load_persistent() -> dict[str, float]:
    try:
        return {
            str(key): float(value)
            for key, value in json.loads(DEDUPE_STATE_FILE.read_text()).items()
        }
    except Exception:
        return {}


def _should_emit_persistent(key: str, window: int = _PERSISTENT_WINDOW_SECONDS) -> bool:
    """Suppress a repeat across process restarts. Never raises.

    If the state file cannot be read or written we fall through to emitting,
    because a lost alert is worse than a duplicate one.
    """
    now = time.time()
    try:
        seen = _load_persistent()
        last = seen.get(key)
        if last is not None and now - last < window:
            return False
        seen = {k: v for k, v in seen.items() if now - v < window}
        seen[key] = now
        DEDUPE_STATE_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = DEDUPE_STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(seen))
        tmp.replace(DEDUPE_STATE_FILE)
        return True
    except Exception:
        log.exception("persistent_dedupe_failed key=%s", key)
        return True


def _should_emit(key: str) -> bool:
    """Collapse identical repeats so a crash loop cannot flood #errors."""
    now = time.time()
    for stale, seen_at in list(_recent.items()):
        if now - seen_at > _DEDUPE_WINDOW_SECONDS:
            _recent.pop(stale, None)
    if key in _recent:
        return False
    _recent[key] = now
    return True


def _format(title: str, detail: str, context: dict[str, str] | None) -> str:
    lines = [f"**codex-discord-bridge: {title}**"]
    host = socket.gethostname()
    lines.append(f"host `{host}` pid `{os.getpid()}`")
    if context:
        for key, value in context.items():
            lines.append(f"{key}: `{value}`")
    if detail:
        body = detail.strip()[:_MAX_DETAIL]
        lines.append("```\n" + body + "\n```")
    return "\n".join(lines)


async def report_error(
    token: str | None,
    title: str,
    detail: str = "",
    context: dict[str, str] | None = None,
    dedupe_key: str | None = None,
    persistent: bool = False,
) -> None:
    """Announce a bridge failure in #errors. Never raises.

    ``persistent`` also suppresses across process restarts. Use it for any
    failure that launchd will retry, so a crash loop cannot flood #errors once
    every ThrottleInterval seconds forever.
    """
    try:
        if not _should_emit(dedupe_key or title):
            return
        if persistent and not _should_emit_persistent(dedupe_key or title):
            log.info("error_report_suppressed title=%s", title)
            return
        if not token:
            from .discord_io import dedicated_token

            token = dedicated_token()
        from .discord_io import discord_request

        await discord_request(
            token,
            "POST",
            f"/channels/{ERRORS_CHANNEL_ID}/messages",
            {
                "content": _format(title, detail, context)[:1990],
                "allowed_mentions": {"parse": []},
            },
        )
        log.info("error_reported title=%s", title)
    except Exception:
        log.exception("error_report_failed title=%s", title)


def report_error_sync(
    title: str,
    detail: str = "",
    context: dict[str, str] | None = None,
    dedupe_key: str | None = None,
) -> None:
    """Blocking variant for startup paths that die before the event loop runs.

    Startup failures repeat under launchd, so this path suppresses across
    processes as well as within one.
    """
    try:
        if not _should_emit_persistent(dedupe_key or title):
            log.info("error_report_suppressed title=%s", title)
            return
        asyncio.run(report_error(None, title, detail, context))
    except Exception:
        log.exception("error_report_sync_failed title=%s", title)
