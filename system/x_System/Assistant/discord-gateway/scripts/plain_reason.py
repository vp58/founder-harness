#!/usr/bin/env python3
"""One plain sentence for every send refusal Owner sees (keeping refusals
simple and readable at a glance).

Every place that tells Owner's thread a draft did not send or is not ready
routes its raw reason through `sentence()`. The raw text (check names, script
names, hashes, exit codes) goes to #errors only. This changes wording only: it
never decides whether anything blocks or passes.

Usage from code:  from plain_reason import sentence, short_reason
CLI check:        python3 plain_reason.py "<raw reason>" [--op gmail_send]
"""
from __future__ import annotations

import re
import sys

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _noun(op: str) -> str:
    if op.startswith("slack"):
        return "Slack message"
    if op.startswith("teams"):
        return "Teams message"
    if op.startswith("whatsapp"):
        return "WhatsApp message"
    return "email"


def _who(raw: str) -> str:
    m = _EMAIL.search(raw or "")
    return m.group(0) if m else "this person"


def _quote(raw: str) -> str:
    """First short quoted phrase from the draft, for 'which line conflicts'."""
    m = re.search(r'[:]\s*["“]+([^"”]{6,})["”]', raw or "")
    if not m:
        return ""
    q = m.group(1).strip().strip("“”\"'.")
    return (q[:70].rsplit(" ", 1)[0] + "...") if len(q) > 70 else q


# (kind, pattern, reason writer). First match wins; order matters.
_RULES: list[tuple[str, re.Pattern, object]] = [
    # WhatsApp gate refusals. First, so "could not read the chat
    # to check" is not mistaken for an unknown delivery: the gate refused, nothing went out.
    ("wa_moved_on", re.compile(r"conversation moved on", re.I),
     lambda r: "the chat moved on after the draft was written, so it may no longer fit"),
    ("wa_in_chat", re.compile(r"already in the chat|already went to this chat", re.I),
     lambda r: "that exact text is already in the chat"),
    ("wa_chat_unread", re.compile(r"could not read the chat to check it is still current", re.I),
     lambda r: "I could not read the chat to check it was still current, so nothing went out"),
    ("wa_queue", re.compile(r"pacing queue full|under \d+s ago \(human pacing\)", re.I),
     lambda r: "too many WhatsApp messages were queued at once, so nothing went out"),
    ("wa_daily_cap", re.compile(r"WhatsApp sends in the last 24 hours", re.I),
     lambda r: "it would pass the 15 a day WhatsApp safety limit"),
    ("wa_unlinked", re.compile(r"WhatsApp is not linked", re.I),
     lambda r: "WhatsApp is not linked on the server right now"),
    ("unknown_delivery", re.compile(r"NOT CONFIRMED|could not read .* to check|readback did not verify", re.I),
     None),
    ("already_sent", re.compile(r"already (?:sent|went out|delivered)|duplicate of a sent|(?<!no )matching message in Sent", re.I),
     lambda r: "the draft already went out"),
    ("recent_email", re.compile(r"recent email\(s\) to|allow-duplicate-send", re.I),
     lambda r: f"we already emailed {_who(r)} in the last 7 days, and this looked like a repeat"),
    # Previously, a do-not-contact screen that timed out or errored was shown
    # to Owner as "is on our do-not-contact list". An unfinished screen is not a
    # listing: say it did not finish. It still holds the send (wording only).
    ("dnc_unfinished", re.compile(r"do-not-contact screen (?:error|did not finish|timed out|unavailable)"
                                  r"|screen (?:timeout|error)\b", re.I),
     lambda r: f"the do-not-contact check for {_who(r)} did not finish, so it is held until that check runs clean"),
    ("opted_out", re.compile(r"opt(?:ed)?[- ]?out|unsubscrib", re.I),
     lambda r: f"{_who(r)} opted out of our emails"),
    ("candidate", re.compile(r"hiring context|job candidate|candidate", re.I),
     lambda r: f"{_who(r)} is a job candidate, so no YourProduct outreach goes to them"),
    ("left_company", re.compile(r"left company|no longer at|wrong person or inbox|ownership is confirmed", re.I),
     lambda r: f"{_who(r)} may have left that company or the address may be wrong"),
    ("investor_excluded", re.compile(r"do-not-contact screen suppress for [^:]+: [^:]*(investor|board member)", re.I),
     lambda r: f"{_who(r)} is an investor and this kind of email is off limits for them"),
    ("dnc", re.compile(r"do-not-contact|suppress for|exclusion", re.I),
     lambda r: f"{_who(r)} is on our do-not-contact list for this kind of email"),
    ("context_unavailable", re.compile(r"prior-context check unavailable|core source .* unreadable", re.I),
     lambda r: f"I could not read our past messages with {_who(r)} to check it, so I held it"),
    ("prior_context", re.compile(r"prior[-_ ]context|repeats what this person already has", re.I),
     lambda r: (f"the line \"{_quote(r)}\" repeats or conflicts with what {_who(r)} already has from us"
                if _quote(r) else f"it repeats or conflicts with what {_who(r)} already has from us")),
    ("unsupported_claim", re.compile(r"provenance", re.I),
     lambda r: (f"the line \"{_quote(r) or _after(r, 'fail:')}\" is not backed by anything in our records")),
    ("employment_unchecked", re.compile(r"employment check missing|no fresh employment|employment verification", re.I),
     lambda r: f"nobody had yet confirmed that {_who(r)} still works there"),
    ("relationship_unchecked", re.compile(r"relationship check missing|existing relationship check", re.I),
     lambda r: f"nobody had yet checked our past ties with {_who(r)}'s company"),
    ("relative_date", re.compile(r"relative temporal language|--temporal-fact", re.I),
     lambda r: "it says \"today\" or \"yesterday\" without a checked date"),
    ("deferred", re.compile(r"deferred[-_ ]action|promises to (?:check|follow)", re.I),
     lambda r: "it promises to do something later that we can do now"),
    ("task_closed", re.compile(r"task note not found|task_status|--task is required", re.I),
     lambda r: "the to-do it was filed under was closed or removed"),
    ("hold", re.compile(r"\bhold\b|held_reason", re.I),
     lambda r: "it is on hold until the hold is released"),
    ("unanswered_ask", re.compile(r"does not answer everything|ask_not_answered", re.I),
     lambda r: (f"it skips something they asked: \"{_missed(r)}\""
                if _missed(r) else "it skips something they asked")),
    ("changed", re.compile(r"sha mismatch|bytes (?:differ|changed)|draft changed", re.I),
     lambda r: "the draft changed after you saw the card"),
    ("missing_detail", re.compile(r"is required|missing .*flag|--[a-z-]+ ", re.I),
     lambda r: "the draft was missing a technical detail, so a fixed copy will come as a new card"),
    ("timeout", re.compile(r"timed out|did not finish|timeout", re.I),
     lambda r: "the final checks took too long, so nothing went out"),
    ("service_busy", re.compile(r"rate ?limit|ratelimited|network|connection|5\d\d ", re.I),
     lambda r: "the service was busy for a moment, so nothing went out"),
]


def _missed(raw: str) -> str:
    """First missed ask named by the answer-every-ask check."""
    m = re.search(r'Missed:\s*\\?["“]+((?:[^"”\\]|\\.){6,}?)\\?["”]', raw or "")
    if not m:
        return ""
    q = m.group(1).replace('\\"', '"').strip().rstrip(".")
    return (q[:90].rsplit(" ", 1)[0] + "...") if len(q) > 90 else q


def _after(raw: str, marker: str) -> str:
    i = (raw or "").find(marker)
    if i < 0:
        return "one line"
    t = raw[i + len(marker):].strip().split("||")[0].strip()
    t = re.sub(r"\s*Nothing sent\.?$", "", t)
    return (t[:70].rsplit(" ", 1)[0] + "...") if len(t) > 70 else t


_LABELS = {"prior_context": ("context_unavailable", "prior_context"), "provenance": ("unsupported_claim",),
           "dnc": ("dnc_unfinished", "opted_out", "candidate", "left_company", "investor_excluded", "dnc")}


def _focus(raw: str) -> tuple[str, tuple[str, ...]]:
    """A multi-check refusal names the first failing check after 'send time:'.
    Classify that one segment, restricted to that check's kinds."""
    raw = raw or ""
    m = re.search(r"send time:\s*(.*)", raw, re.S)
    if not m:
        return raw, ()
    seg = m.group(1).split(" || ")[0]
    lab = re.match(r"([a-z_]+):", seg)
    return seg, _LABELS.get(lab.group(1), ()) if lab else ()


def _match(raw: str):
    seg, allowed = _focus(raw)
    for k, pat, fn in _RULES:
        if allowed and k not in allowed:
            continue
        if pat.search(seg):
            return k, fn, seg
    return "unmapped", None, seg


def kind(raw: str) -> str:
    return _match(raw)[0]


def _unused_kind(raw: str) -> str:
    for k, pat, _ in _RULES:
        if pat.search(raw or ""):
            return k
    return "unmapped"


def short_reason(raw: str) -> str:
    """Just the 'because ...' clause, for lists (NOT READY banner)."""
    k, fn, seg = _match(raw)
    return fn(seg) if fn is not None else "a final check did not pass"


def sentence(raw: str, op: str = "gmail_send", delivery: str = "not_sent") -> str:
    noun = _noun(op or "")
    if delivery == "unknown" or kind(raw) == "unknown_delivery":
        return f"I could not confirm this {noun} went out, so please check Sent before I try again."
    reason = short_reason(raw)
    if reason == "a final check did not pass":
        return f"I could not send this {noun} because a final check did not pass. The detail is in #errors."
    return f"I could not send this {noun} because {reason}."


if __name__ == "__main__":
    args = sys.argv[1:]
    op = "gmail_send"
    if "--op" in args:
        i = args.index("--op")
        op = args[i + 1]
        del args[i:i + 2]
    print(sentence(" ".join(args), op))
