"""Inline calendar research for calendar-shaped inbox mail.

WHY THIS IS NOT A CRON. A booking confirmation is itself the trigger: the email is
the notification that something changed. Polling the calendar five times a day to
rediscover what an email already told us, spending tokens with no event behind it. So
the check runs at the moment triage processes such an email, and only then, which
is a handful of times a week rather than 1,825 times a year.

It ANSWERS the question the email raises: is the event actually on a calendar, and
does it really overlap anything. Read only. It never writes to a calendar, never
replies, never touches the event.

The overlap logic is REUSED from x_System/Assistant/scripts/calendar-watch.py rather
than rewritten, because that file already handles the two traps that matter:
  - the self-referential case, where the booking notice appears to conflict with the
    very event the booking system created (identical summaries are not a conflict)
  - cross-calendar mirrors of the same meeting on work and personal
  - holidays, birthdays, out-of-office and declined events, which are not commitments
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import re
from pathlib import Path

_WATCH = Path.home() / "Harness/x_System/Assistant/scripts/calendar-watch.py"


def _watch():
    spec = importlib.util.spec_from_file_location("calendar_watch", str(_WATCH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_DATE_HINT = re.compile(
    r"(\d{1,2}:\d{2}\s*(?:am|pm)?)|"
    r"((?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+\d{1,2})|"
    r"(\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))",
    re.I,
)


def _title_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower())}


def calendar_answer(subject: str, body: str, days: int = 21) -> str:
    """One plain sentence answering: is it on the calendar, does it conflict.

    Never raises. Returns "" when it cannot tell, so the caller can fall back to the
    email's own wording rather than asserting anything unverified.
    """
    try:
        w = _watch()
        now = dt.datetime.now(dt.timezone.utc)
        lo = (now - dt.timedelta(days=1)).isoformat().replace("+00:00", "Z")
        hi = (now + dt.timedelta(days=days)).isoformat().replace("+00:00", "Z")
        events = []
        for acct, binary in w.ACCOUNTS:
            try:
                events += [w.normalise(acct, e) for e in w.fetch(binary, lo, hi)]
            except Exception:
                continue
        if not events:
            return ""

        # Match the email to a real event by title overlap. Deliberately simple:
        # a wrong match must not produce a confident claim, so a weak match returns "".
        want = _title_words(subject) | _title_words((body or "")[:1200])
        best, best_score = None, 0
        for e in events:
            if e["allday"] or e["status"] == "cancelled":
                continue
            score = len(_title_words(e["summary"]) & want)
            if score > best_score:
                best, best_score = e, score
        if not best or best_score < 2:
            return ""

        overlaps = [
            (a, b) for a, b in w.find_overlaps(events)
            if best["key"] in (a["key"], b["key"])
        ]
        when = w.fmt(best).replace(f" ({best['acct']})", "")
        if not overlaps:
            return f"On the calendar: {when}. No conflict."
        other = [b if a["key"] == best["key"] else a for a, b in overlaps][0]
        return f"On the calendar: {when}. CONFLICTS with {w.fmt(other)}."
    except Exception:
        return ""
