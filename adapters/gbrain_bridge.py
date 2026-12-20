"""Read-only bridge connecting a cited Markdown/MCP memory store (such as GBrain)
into Founder Harness pre-send context sweeps.

Write access stays strictly outside this adapter so memory lookups never trigger
unapproved external actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from founder_harness.context_sweep import ContextHit


@dataclass
class MemoryBridgeSource:
    """Wraps any read-only memory query callback as a Founder Harness ContextSource."""

    name: str = "gbrain-memory"
    query_fn: Callable[[str], list[dict[str, str]]] | None = None
    is_core: bool = False

    def search(self, recipients: tuple[str, ...], keywords: tuple[str, ...]) -> list[ContextHit]:
        if self.query_fn is None:
            raise ConnectionError("Memory bridge query_fn is not configured.")
        query = " ".join(list(recipients) + list(keywords[:5])).strip()
        rows = self.query_fn(query)
        hits: list[ContextHit] = []
        for row in rows:
            hits.append(
                ContextHit(
                    source=self.name,
                    kind=row.get("kind", "note"),
                    summary=row.get("summary", ""),
                    timestamp=row.get("timestamp", ""),
                )
            )
        return hits
