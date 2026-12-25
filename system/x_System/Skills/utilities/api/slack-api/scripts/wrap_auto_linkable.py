#!/usr/bin/env python3
"""Wrap bare emails and scheme URLs into Slack mrkdwn so approved sends clear the gate.

WHY THIS EXISTS
---------------
post_with_gate.py FAILS CLOSED on "bare auto-linkable tokens" (bare emails,
bare http/https/mailto URLs, bare domains). Slack silently auto-links those on
insert, which mutates the stored text and would trip the gate's post-send
integrity check (sent bytes must equal approved bytes). The gate is correct: it
prevents a flash-post-then-delete-then-resend that the recipient can see. But it
means a perfectly good, Owner-APPROVED send dies at the last step whenever the
draft contains a plain email like `person@example.com`.
Normalize such addresses before requesting approval.

The gate's OWN remediation is "wrap each token in mrkdwn
(<mailto:person@example.com|person@example.com>)". This helper does exactly that,
deterministically, so the wrapped form:
  * renders identically in Slack (a mailto/url link shows the same visible text), and
  * is already-wrapped, so the gate's find_unwrapped_link_risks() returns [].

WHERE TO CALL IT (IMPORTANT, read before wiring)
------------------------------------------------
Normalize the Slack draft through wrap_auto_linkable_tokens() BEFORE you compute
the approval sha. The approval sha authority is the caller/worker (it writes the
approval JSON the gate checks and computes the `send sha:` token Owner taps), so
the wrap MUST happen upstream of the hash. Wrapping downstream (in
request_approval.py or in the gate) would make the sent bytes diverge from the
approved sha, or force the gate to trust a hash it derived itself, which would
weaken the integrity guarantee. So: wrap -> hash the wrapped text -> use the same
wrapped text for the draft preview, the approval JSON, and --slack-text.

SCOPE (deliberately conservative)
---------------------------------
Only wraps what is UNAMBIGUOUSLY a link: bare emails and explicit-scheme URLs
(http://, https://, mailto:). Bare domains (e.g. "company.example", "cost.io") are
NOT wrapped, because a domain-shaped token in prose is often not a link; those
still block for a human to review, matching the gate's cautious posture. Code
spans, fenced blocks, and already-wrapped <...> mrkdwn are left untouched, so the
transform is idempotent.
"""
from __future__ import annotations

import re

# Reuse the gate's EXACT regexes so this helper targets precisely what the gate
# flags (minus bare domains, intentionally left to block). Importing keeps the
# two files in lockstep: if the gate tightens its patterns, this follows.
try:  # normal path: run from this directory or with it on sys.path
    from post_with_gate import (  # type: ignore
        _BARE_EMAIL_RE,
        _BARE_URL_RE,
        _FENCED_CODE_RE,
        _INLINE_CODE_RE,
    )
except Exception:  # pragma: no cover - fallback if import context differs
    _BARE_URL_RE = re.compile(r"(?<![<|@])\b((?:https?://|mailto:)[^\s<>|]+)")
    _BARE_EMAIL_RE = re.compile(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}\b"
    )
    _FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
    _INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

_ALREADY_WRAPPED_RE = re.compile(r"<[^<>\n]+>")


def _wrap_email(m: "re.Match[str]") -> str:
    addr = m.group(0)
    return f"<mailto:{addr}|{addr}>"


# Trailing prose punctuation the greedy [^\s<>|]+ URL body would otherwise swallow
# INTO the link (e.g. "[https://ex.st/x]." -> "<https://ex.st/x].>"). Slack then
# normalizes that malformed link on store, so the echoed text no longer byte-matches
# what was sent and post_with_gate.py deletes the message with
# integrity_mismatch_after_correction. Peel it back out of the link body, but keep a
# closing paren that BALANCES an opening paren inside the URL (e.g. /Saab_(car)).
# Same proven fix as run-blog-refresh.sh's wrap_bare_urls.
_TRAIL_PUNCT = "].,;:!?)" + '"' + "'"


def _wrap_url(m: "re.Match[str]") -> str:
    url = m.group(1)
    trail = ""
    while url and url[-1] in _TRAIL_PUNCT:
        # keep a closing paren that balances an opening paren inside the URL
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        trail = url[-1] + trail
        url = url[:-1]
    # mailto: scheme gets a readable label (the address); http(s) is wrapped bare
    # so Slack shows the URL itself as the link text, identical to the auto-link.
    if url.lower().startswith("mailto:"):
        addr = url[len("mailto:"):]
        return f"<mailto:{addr}|{addr}>{trail}"
    return f"<{url}>{trail}"


def wrap_auto_linkable_tokens(text: str) -> str:
    """Return text with bare emails and scheme URLs wrapped in Slack mrkdwn.

    Idempotent: already-wrapped links, inline code, and fenced code are stashed
    and restored untouched, so running twice yields the same result. Bare domains
    are intentionally left as-is (see module docstring).
    """
    placeholders: list[str] = []

    def _stash(m: "re.Match[str]") -> str:
        placeholders.append(m.group(0))
        return "\x00%d\x00" % (len(placeholders) - 1)

    # Protect regions Slack does not auto-link (and thus must not be rewrapped).
    scan = _FENCED_CODE_RE.sub(_stash, text)
    scan = _INLINE_CODE_RE.sub(_stash, scan)
    scan = _ALREADY_WRAPPED_RE.sub(_stash, scan)

    # Wrap URLs first (an email can appear inside a mailto: URL; doing URLs first
    # avoids double-processing the address).
    scan = _BARE_URL_RE.sub(_wrap_url, scan)
    scan = _BARE_EMAIL_RE.sub(_wrap_email, scan)

    # Restore in REVERSE stash order so a later placeholder that contains an
    # earlier one restores correctly (same reasoning as the gate's
    # neutralize_bare_angles).
    for i in range(len(placeholders) - 1, -1, -1):
        scan = scan.replace("\x00%d\x00" % i, placeholders[i])
    return scan


if __name__ == "__main__":
    import sys

    src = sys.stdin.read() if not sys.argv[1:] else " ".join(sys.argv[1:])
    sys.stdout.write(wrap_auto_linkable_tokens(src))
