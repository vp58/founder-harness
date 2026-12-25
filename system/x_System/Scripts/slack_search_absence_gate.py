#!/usr/bin/env python3
"""Refuse a Discord post that claims Slack cannot be searched.

Called by send_message.py before every Discord send, like deploy_blocker_gate.

Why: an automated job once wrote "Slack keyword search
unreadable (no scope)" and another worker said it
"could not search Slack, because the Slack token is missing the search
permission". Both were false. The search scope is left out by
design, and slack_search.py covers it with the sweep. A tool error on one
path became an absence claim. A prose rule did not stop it, so this gate does.

A post that says Slack search is impossible, unreadable, skipped or blocked by
a missing scope is refused with the fix. Real failures still get reported: run
slack_search.py and quote its coverage line ("PARTIAL: N conversations not
scanned" or "ERROR ..."), which this gate lets through.

Fails OPEN on its own errors (a broken gate must never silence Discord).
For discussion of the gate itself, set SLACK_SEARCH_GATE_META=1.

CLI test: slack_search_absence_gate.py --text "..."   (exit 0 allow, 3 refuse)
"""
import os
import re
import sys

SLACK = r"slack"
CLAIMS = [
    r"(could ?n[o']t|can ?n[o']t|cannot|unable to|did ?n[o']t|was ?n[o']t able to)\s+(do a\s+)?(keyword\s+)?search(ed)?\s+(in\s+)?slack",
    r"slack[^.\n]{0,40}(keyword\s+)?search[^.\n]{0,30}(unreadable|unavailable|not available|skipped|blocked|failed|not possible)",
    r"slack[^.\n]{0,60}(missing|lacks?|without|no)\s+(the\s+)?(search\s+(scope|permission)|search:read)",
    r"(no|missing|lacks?)\s+(the\s+)?(search\s+(scope|permission)|search:read)[^.\n]{0,60}slack",
    r"unread(able)?:[^\n]{0,80}slack keyword search",
]
ALLOW = re.compile(r"(PARTIAL: \d+ conversations not scanned|slack_search\.py|ERROR (sweep|token))", re.I)
FIX = ("slack-search gate: refused. This post says Slack cannot be searched. That is false: "
       "run x_System/Skills/utilities/api/slack-api/scripts/slack_search.py --terms ... --hours N "
       "(it falls back to the sweep when the search scope is missing). Report its hits, or quote its "
       "exact PARTIAL or ERROR line. Never write 'unreadable' or 'no search scope'.")


def check(message: str):
    try:
        if os.environ.get("SLACK_SEARCH_GATE_META") == "1":
            return True, ""
        text = message or ""
        if not re.search(SLACK, text, re.I):
            return True, ""
        if ALLOW.search(text):
            return True, ""
        for pat in CLAIMS:
            if re.search(pat, text, re.I):
                return False, FIX
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return True, f"slack-search gate skipped ({type(exc).__name__}: {exc})"


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--text":
        ok, why = check(sys.argv[2])
        if why:
            print(why)
        sys.exit(0 if ok else 3)
    print(__doc__)
    sys.exit(0)
