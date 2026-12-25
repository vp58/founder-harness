#!/usr/bin/env python3
"""Full Slack mrkdwn canonicalizer for wrapper-built change-log posts.

VERBATIM port of the blog-refresh runner's proven wrap_bare_urls()
shell function, extracted so the sibling content runners (page refresh, blog refresh, video runners) apply the SAME treatment
instead of posting raw text that Slack mutates (auto-linked bare domains like
company.example, escaped angle brackets), which trips post_with_gate.py's
bare-token preflight and its post-send byte-integrity check.

Difference vs wrap_auto_linkable.py (which stays as-is for approval-gated human
sends): this ALSO backtick-wraps bare domains and emails, encodes every
non-entity angle bracket, and normalizes bare & exactly like post_with_gate.py's
canonical form. That is correct for these automated cron change-logs where a
blocked bare domain means the post silently never lands (no human to review).

Usage: pipe text through stdin (`python3 wrap_bare_urls.py < draft.txt`), or
import wrap_bare_urls(text) from python. Apply ONCE per post, right before
--text.
"""
import re
import sys

# Trailing prose punctuation the greedy [^\s<>|]+ URL body would otherwise
# swallow INTO the link (e.g. "[https://ex.st/x]" -> "<https://ex.st/x]>").
# Slack then normalizes that malformed link on store, so the echoed text no
# longer byte-matches what was sent and post_with_gate deletes the message with
# integrity_mismatch_after_correction.
_TRAIL = "].,;:!?)>}" + chr(34) + chr(39)

_BARE_SCHEME_URL = re.compile(r"(?<![<|@])\b((?:https?://|mailto:)[^\s<>|]+)")

# Only the angle-bracket forms Slack preserves verbatim (real link/mention
# entities). Everything else with literal <,> gets encoded, because Slack
# escapes raw angles to &lt;/&gt; even inside code spans.
_REAL_ENTITY = re.compile(
    r"<(?:https?://|mailto:)[^<>|]+(?:\|[^<>]+)?>"
    r"|<@[UW][A-Z0-9]+(?:\|[^<>]+)?>"
    r"|<#[CG][A-Z0-9]+(?:\|[^<>]+)?>"
    r"|<!(?:here|channel|everyone)>"
    r"|<!subteam\^[A-Z0-9]+(?:\|[^<>]+)?>"
    r"|<!date\^[^<>]+>"
)

_BARE_EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}\b"
)

# Bare domains (word.tld). Same TLD set the gate flags.
_BARE_DOMAIN = re.compile(
    r"(?<![<|@./\w-])((?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"(?:com|org|net|io|co|ai|app|dev|st|me|xyz|biz|info|gov|edu|us|uk|de|fr|jp|cn|ru|tv|so))"
    r"(?:[/?#][^\s<>|]*)?\b(?![|>])"
)


def _wrap_url(m):
    url = m.group(1)
    trail = ""
    while url and url[-1] in _TRAIL:
        # keep a closing paren that balances an opening paren inside the URL
        if url[-1] == ")" and url.count("(") >= url.count(")"):
            break
        trail = url[-1] + trail
        url = url[:-1]
    return "<%s>%s" % (url, trail)


def wrap_bare_urls(text: str) -> str:
    # 1) Bare http(s)/mailto URLs -> mrkdwn angle brackets FIRST, so the
    # resulting <url> is protected as a real entity below.
    scan = _BARE_SCHEME_URL.sub(_wrap_url, text)
    # 2) Stash real Slack entities so they survive the angle encoding.
    placeholders = []

    def _stash(m):
        placeholders.append(m.group(0))
        return "\x00%d\x00" % (len(placeholders) - 1)

    scan = _REAL_ENTITY.sub(_stash, scan)
    # 3) Encode every remaining literal angle bracket (plain text AND inside code).
    scan = scan.replace("<", "&lt;").replace(">", "&gt;")
    # 4) Bare emails -> inline code. Angles are already encoded, so code spans
    # here carry no raw <,> and round-trip verbatim.
    scan = _BARE_EMAIL.sub(lambda m: "`%s`" % m.group(0), scan)
    # 5) Bare domains -> inline code.
    scan = _BARE_DOMAIN.sub(lambda m: "`%s`" % m.group(0), scan)
    for i, original in enumerate(placeholders):
        scan = scan.replace("\x00%d\x00" % i, original)
    # 6) Encode bare & exactly like post_with_gate.py line 587, so the emitted
    # text is byte-identical to that script's internal canonical form (zero
    # further mutation).
    scan = re.sub(r"&(?!amp;|lt;|gt;)", "&amp;", scan)
    return scan


if __name__ == "__main__":
    sys.stdout.write(wrap_bare_urls(sys.stdin.read()))
