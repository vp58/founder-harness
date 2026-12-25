#!/usr/bin/env python3
"""Shared pre-publish trace-marker gate for Google Docs, Sheets, and Slides.

Every skill that writes a document meant for someone other than the author
(Google Docs, Google Sheets, Google Slides, or any other shareable document)
must call `assert_no_trace_markers()` on the fully rendered content BEFORE
the write/insert call that makes it live. This is the single enforcement
point referenced by:
  - x_System/Skills/marketing/create/google-docs/SKILL.md (Reader Contract)
  - x_System/Skills/marketing/create/google-sheets/SKILL.md
  - x_System/Skills/utilities/api/google-drive-api/scripts/create_google_doc.py
  - x_System/Skills/marketing/press-release/SKILL.md
  - x_System/Skills/comms/event-intel/SKILL.md
  - x_System/Skills/automations/product-work-summary/SKILL.md

Memory: feedback_clean_artifacts_no_audit_trail (covers Google Docs/Sheets/Slides
explicitly, not just video/image deliverables).

A document handed to someone else carries no audit trail, provenance note,
conversational reference, or working-draft language. That belongs in the
vault note, the conversation transcript, or the log, never in the artifact.
"""
from __future__ import annotations

import re

# Each entry: (regex, human label). Case-insensitive. Keep additions narrow
# enough to avoid false-positiving on legitimate business prose (e.g. "draft"
# alone is fine; "this is a working draft" is not).
_PATTERNS: list[tuple[str, str]] = [
    (r"\bper (the )?slack\b", "Slack citation"),
    # "a Slack thread" is generic product prose (YourProduct copy); a trace names a specific one.
    (r"(?<!\ba )(?<!\bany )\bslack (dm|thread|message|channel)\b", "Slack reference"),
    (r"\bper (the )?(call|transcript|recording|gong)\b", "call/transcript citation"),
    (r"\bowner (said|replied|agreed|resolved|told|wrote|asked)\b", "named-person trace"),
    (r"\bper owner'?s? (message|instruction|note|ruling)\b", "named-person trace"),
    (r"\bthis is a working draft\b", "working-draft disclaimer"),
    (r"\bnot yet a published policy\b", "working-draft disclaimer"),
    (r"\bopen items? not resolved (here|in this doc)\b", "meta/audit-trail note"),
    (r"\bnotes? for owner\b", "author-facing note"),
    (r"\bdraft for [a-z]+ and [a-z]+\b", "audience-trace subtitle"),
    (r"\[from the .*?\]", "bracketed provenance"),
    (r"\(id [0-9a-f\-]{6,}\)", "bracketed id"),
    (r"\bsession[_ ]id\b", "session id leak"),
    (r"\bthread[_ ]id\b", "thread id leak"),
    (r"\bas of (today|now)\b", "stamped-timestamp trace"),
    (r"\bper the (ruling|ledger|dispatch)\b", "process vocabulary"),
    (r"\bverified end to end\b", "process vocabulary"),
    (r"\btranscript (blocked|says|shows)\b", "transcript citation"),
    (r"\bTBD\b", "placeholder"),
    (r"\bTODO\b", "placeholder"),
    (r"\bplaceholder\b", "placeholder"),
    (r"\[insert[^\]]*\]", "bracketed placeholder"),
    (r"\bopen questions? for owner\b", "author-facing note"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), label) for p, label in _PATTERNS]


def find_trace_markers(text: str) -> list[str]:
    """Return a list of 'label: matched snippet' strings for every hit."""
    hits: list[str] = []
    for pattern, label in _COMPILED:
        for m in pattern.finditer(text):
            snippet = text[max(0, m.start() - 20):m.end() + 20].strip().replace("\n", " ")
            hits.append(f"{label}: ...{snippet}...")
    return hits


def assert_no_trace_markers(text: str, *, context: str = "document") -> None:
    """Raise RuntimeError if the rendered content still contains trace markers.

    Call this on the final rendered text immediately before the publish/insert
    call. Never silently strip and continue: a document that fails this check
    means the content still needs rewriting as a reader-facing artifact, not a
    laundering pass.
    """
    hits = find_trace_markers(text)
    if hits:
        joined = "\n  - ".join(hits)
        raise RuntimeError(
            f"Pre-publish trace-marker check failed for {context}. "
            f"Rewrite as a final, reader-facing document before publishing. "
            f"Found:\n  - {joined}"
        )


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else None
    if not path:
        sys.exit("usage: trace_marker_check.py <file>")
    content = open(path, encoding="utf-8").read()
    hits = find_trace_markers(content)
    if hits:
        print("TRACE MARKERS FOUND:")
        for h in hits:
            print(" -", h)
        sys.exit(1)
    print("clean")
