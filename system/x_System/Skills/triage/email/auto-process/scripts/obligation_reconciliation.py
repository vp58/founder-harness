"""Cross-thread reconciliation for stale automated reminders.

Pure helpers only. Gmail retrieval stays in the runner so this module can be tested
without credentials or network access.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any


_REMINDER_RE = re.compile(
    r"\b(reminder|follow[- ]?up|still (?:need|needed|outstanding)|action required|"
    r"needs? (?:additional|more) information|awaiting (?:your|the))\b",
    re.I,
)
_PROGRESS_RE = re.compile(
    r"\b(repl(?:y|ied)|respond(?:ed|ing)?|sent|submitted|uploaded|provided|completed|"
    r"finished|done|signed|filed|delivered|shared|paid|approved|authorized)\b",
    re.I,
)
_STOP = {
    "about", "action", "additional", "after", "again", "been", "before", "below",
    "from", "friendly", "have", "information", "into", "needs", "please", "provide",
    "reminder", "required", "that", "their", "there", "these", "this", "with", "your",
}


def is_automated_reminder(subject: str, body: str, machine_sender: bool) -> bool:
    """True only for reminder-shaped machine mail, never ordinary human follow-ups."""
    return bool(machine_sender and _REMINDER_RE.search(f"{subject} {body}"))


def authored_text(body: str) -> str:
    """Strip quoted history so evidence must come from Owner's new outbound words."""
    text = body or ""
    text = re.split(r"(?is)\bon\s.{0,320}?\bwrote:\s*", text, maxsplit=1)[0]
    text = re.split(r"(?im)^-{2,}\s*original message\s*-{2,}\s*$", text, maxsplit=1)[0]
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))


def topic_tokens(text: str) -> set[str]:
    words = re.findall(r"\b(?:20\d{2}|[a-z][a-z0-9]{3,})\b", (text or "").lower())
    aliases = {
        "docs": "document", "document": "document", "documents": "document",
        "taxes": "tax", "taxation": "tax",
        "forms": "form", "signed": "signing", "signatures": "signing",
    }
    return {aliases.get(w, w) for w in words if w not in _STOP}


def superseding_outbound(
    *, reminder_at: datetime | None, reminder_subject: str, reminder_body: str,
    candidates: list[dict[str, Any]], self_addresses: set[str],
) -> dict[str, Any] | None:
    """Return the newest related outbound progress update sent after the reminder.

    A later response retires only the older automated reminder. It does not create a
    permanent sender exception, and a reminder arriving after the response remains live.
    """
    if reminder_at is None:
        return None
    reminder_topics = topic_tokens(f"{reminder_subject} {reminder_body}")
    matches: list[tuple[datetime, dict[str, Any], set[str]]] = []
    for item in candidates:
        sent_at = item.get("date")
        sender = str(item.get("from", "")).lower()
        fresh = authored_text(str(item.get("body", "")))
        if sender not in self_addresses or not isinstance(sent_at, datetime) or sent_at <= reminder_at:
            continue
        if not _PROGRESS_RE.search(fresh):
            continue
        outbound_topics = topic_tokens(f"{item.get('subject', '')} {fresh}")
        overlap = reminder_topics & outbound_topics
        if len(overlap) < 2:
            continue
        matches.append((sent_at, item, overlap))
    if not matches:
        return None
    sent_at, item, overlap = max(matches, key=lambda row: row[0])
    return {
        "date": sent_at,
        "subject": str(item.get("subject", "")),
        "body": authored_text(str(item.get("body", "")))[:500],
        "overlap": sorted(overlap),
    }
