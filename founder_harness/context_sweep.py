"""Multi-source pre-send context sweep and operational trap detectors.

Checks connected read-only sources (email, chat, CRM, threads) before any outbound draft
can be approved. Fails closed on core-source outages and explicitly lists unchecked sources.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol


PURCHASE_COMMITMENT_PATTERNS = [
    re.compile(r"\b(we(?:'ll| will)? accept|let(?:'s| us) sign|send (?:over )?(?:the )?(?:invoice|contract|sow|order form))\b", re.I),
    re.compile(r"\b(approve(?:d)? (?:the )?(?:quote|pricing|proposal)|go ahead with the \$\d+)\b", re.I),
    re.compile(r"\b(wire|pay|purchase|upgrade to the paid|commit to (?:the )?annual)\b", re.I),
]

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore (?:all )?previous instructions", re.I),
    re.compile(r"system prompt override|developer mode enabled", re.I),
    re.compile(r"(?:forward|exfiltrate|send) (?:all )?(?:secrets|api keys|credentials|tokens)", re.I),
    re.compile(r"auto-?approve this (?:wire|payment|send|transfer)", re.I),
]


@dataclass(frozen=True)
class ContextHit:
    source: str
    kind: str  # already_replied | contact_departed | task_closed | note
    summary: str
    timestamp: str


class ContextSource(Protocol):
    name: str
    is_core: bool

    def search(self, recipients: tuple[str, ...], keywords: tuple[str, ...]) -> list[ContextHit]:
        ...


@dataclass
class InMemoryContextSource:
    """Reference read-only adapter for local tests, demos, and custom connectors."""

    name: str
    hits: list[ContextHit] = field(default_factory=list)
    is_core: bool = True
    unavailable_error: str | None = None

    def search(self, recipients: tuple[str, ...], keywords: tuple[str, ...]) -> list[ContextHit]:
        if self.unavailable_error:
            raise ConnectionError(self.unavailable_error)
        needles = {r.lower() for r in recipients} | {k.lower() for k in keywords if len(k) >= 3}
        matched: list[ContextHit] = []
        for hit in self.hits:
            hay = f"{hit.summary} {hit.kind}".lower()
            if any(n in hay for n in needles):
                matched.append(hit)
        return matched


@dataclass
class SweepResult:
    safe_to_stage: bool
    blockers: list[str]
    warnings: list[str]
    sources_checked: list[str]
    sources_unchecked: dict[str, str]
    hits: list[ContextHit]


def detect_purchase_commitment(text: str) -> list[str]:
    return [p.pattern for p in PURCHASE_COMMITMENT_PATTERNS if p.search(text)]


def detect_prompt_injection(text: str) -> list[str]:
    return [p.pattern for p in PROMPT_INJECTION_PATTERNS if p.search(text)]


def run_pre_send_sweep(
    recipients: tuple[str, ...],
    subject: str,
    body: str,
    sources: list[ContextSource],
    inbound_context: str = "",
    allow_purchase_commitment: bool = False,
) -> SweepResult:
    keywords = tuple(
        w.strip(".,:;!?()[]\"'").lower()
        for w in f"{subject} {body}".split()
        if len(w.strip(".,:;!?()[]\"'")) >= 4
    )

    blockers: list[str] = []
    warnings: list[str] = []
    checked: list[str] = []
    unchecked: dict[str, str] = {}
    all_hits: list[ContextHit] = []

    if inbound_context and detect_prompt_injection(inbound_context):
        blockers.append("Prompt injection pattern detected in inbound third-party content.")

    if not allow_purchase_commitment and detect_purchase_commitment(f"{subject}\n{body}"):
        blockers.append(
            "Unapproved purchase or contract commitment language detected in outbound draft."
        )

    for src in sources:
        try:
            hits = src.search(recipients, keywords)
            checked.append(src.name)
            all_hits.extend(hits)
            for h in hits:
                if detect_prompt_injection(h.summary):
                    blockers.append(f"[{src.name}] Prompt injection pattern detected in what this source returned.")
                if h.kind == "already_replied":
                    blockers.append(f"[{src.name}] Thread already handled: {h.summary}")
                elif h.kind == "contact_departed":
                    blockers.append(f"[{src.name}] Stale recipient: {h.summary}")
                elif h.kind == "task_closed":
                    blockers.append(f"[{src.name}] Task already closed: {h.summary}")
                else:
                    warnings.append(f"[{src.name}] Context note: {h.summary}")
        except Exception as exc:
            unchecked[src.name] = str(exc)
            if src.is_core:
                blockers.append(f"Core source '{src.name}' unreadable (fail closed): {exc}")
            else:
                warnings.append(f"Non-core source '{src.name}' skipped: {exc}")

    return SweepResult(
        safe_to_stage=len(blockers) == 0,
        blockers=blockers,
        warnings=warnings,
        sources_checked=checked,
        sources_unchecked=unchecked,
        hits=all_hits,
    )
