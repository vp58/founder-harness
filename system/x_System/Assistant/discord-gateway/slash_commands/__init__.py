"""Slash command handler registry.

Each handler is a callable: handler(interaction: dict, logger) -> dict.
Returns a dict like {"content": str, "embeds": [...] | None, "flags": int | None}
which the router PATCHes into the deferred interaction response.

Long-running commands rely on the type 5 DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE
ACK that the router sends BEFORE invoking the handler, so handlers can take
up to ~15 minutes (Discord's followup window) without hitting the 3-second
initial ACK deadline.
"""
from __future__ import annotations

from typing import Callable, Dict

from . import brief, midday, recap, nudge, tasks, nightly, health

HandlerResult = Dict
Handler = Callable[[dict, object], HandlerResult]

# Registry: command name -> handler module's `handle` function.
REGISTRY: Dict[str, Handler] = {
    "brief": brief.handle,
    "midday": midday.handle,
    "recap": recap.handle,
    "nudge": nudge.handle,
    "tasks": tasks.handle,
    "nightly": nightly.handle,
    "health": health.handle,
}


def get_handler(name: str) -> Handler | None:
    return REGISTRY.get(name)


def known_commands() -> list[str]:
    return sorted(REGISTRY.keys())
