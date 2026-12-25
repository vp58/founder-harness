#!/usr/bin/env python3
"""Waiting-claim guard: re-read the source before saying someone has not replied.

Failure mode: a job generated a waiting claim
from a stale note, and subsequent jobs
repeated it even after a reply appeared in the linked Slack thread.
No job re-read the thread before repeating the claim.

This guard is the shared floor every job runs on finished text (brief, pulse,
nudge, coach, task helper, house manager, EA check-ins) before posting it:

  1. Find each line that claims a person still owes a reply or is still
     waiting ("no reply yet", "has not replied", "waiting on", "awaiting").
     The phrase screen only picks lines to verify. It never closes a task
     and never decides anything by itself.
  2. For every Slack link on that line, read the whole thread fresh. If anyone
     other than Owner posted after the linked ask, the claim is STALE.
  3. A claim line with no readable source is UNVERIFIED (fail closed: the job
     must drop it or say plainly it could not confirm).

Exit codes: 0 all claims verified or none found, 2 a stale claim, 3 an
unverified claim only. Read only. Never sends, edits or closes anything.

Usage:
  waiting_claim_guard.py check --file <path>   [--json]
  waiting_claim_guard.py check --text "<line>" [--json]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_settings as _owner  # noqa: E402

# The owner's own Slack user id: `slack_user_id: U...` in owner.yaml. Until it is there, the owner's own follow-up
# in a thread counts as a reply, so a true "no reply yet" can be held back. It never lets a false one through.
OWNER_SLACK_IDS = {_owner.get("slack_user_id") or "U0000000000"}
CLAIM = re.compile(
    r"\b(no reply( from [^.;]{1,40})?( yet)?|not (yet )?replied|has(n't| not) (yet )?(replied|responded|answered|done|confirmed)"
    r"|no response( yet)?|still waiting|waiting on|awaiting (their|his|her|a) (reply|response|answer)|ball (is )?with)\b",
    re.I,
)
# Lines about Owner owing a reply are a different claim (inbox triage owns those).
OWNER_OWES = re.compile(r"\b(awaiting you|waiting on your reply|reply is owed|replies awaiting you)\b", re.I)
SLACK_LINK = re.compile(
    r"https://[a-z0-9-]+\.slack\.com/archives/([A-Z0-9]+)/p(\d{10})(\d{6})(?:\?[^\s)>\]]*thread_ts=(\d+\.\d+))?"
)


def _slack():
    p = Path(__file__).resolve().parents[1] / "Skills/utilities/api/slack-api/scripts/slack_read.py"
    spec = importlib.util.spec_from_file_location("_slack_read_guard", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def live_fetch() -> Callable[[str, str], list[dict]]:
    """Return fetch(channel, ts) -> every message in the thread holding ts."""
    mod = _slack()
    token = mod.load_user_token()

    def fetch(channel: str, ts: str) -> list[dict]:
        first = mod.slack_get(token, "conversations.replies", {"channel": channel, "ts": ts, "limit": 1})
        msgs = first.get("messages") or []
        root = (msgs[0].get("thread_ts") if msgs else None) or ts
        out, cursor = [], None
        while True:
            params = {"channel": channel, "ts": root, "limit": 200}
            if cursor:
                params["cursor"] = cursor
            page = mod.slack_get(token, "conversations.replies", params)
            out += page.get("messages") or []
            cursor = (page.get("response_metadata") or {}).get("next_cursor")
            if not cursor:
                return out

    return fetch


def claim_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if CLAIM.search(ln) and not OWNER_OWES.search(ln)]


def verify_line(line: str, fetch: Callable[[str, str], list[dict]]) -> dict:
    links = SLACK_LINK.findall(line)
    if not links:
        return {"line": line.strip(), "status": "unverified", "why": "no source link on the claim line"}
    errors = []
    for channel, sec, frac, _thread in links:
        ask_ts = f"{sec}.{frac}"
        try:
            msgs = fetch(channel, ask_ts)
        except Exception as exc:  # noqa: BLE001  unreadable source: fail closed
            errors.append(f"{channel}: {type(exc).__name__}")
            continue
        later = [m for m in msgs if float(m.get("ts", 0)) > float(ask_ts)
                 and m.get("user") and m.get("user") not in OWNER_SLACK_IDS and not m.get("bot_id")]
        if later:
            m = later[0]
            return {"line": line.strip(), "status": "stale", "channel": channel, "ask_ts": ask_ts,
                    "reply_ts": m["ts"], "reply_user": m.get("user"),
                    "reply_text": (m.get("text") or "")[:200],
                    "why": "someone replied in the linked thread after the ask"}
    if errors and len(errors) == len(links):
        return {"line": line.strip(), "status": "unverified", "why": "could not read: " + ", ".join(errors)}
    return {"line": line.strip(), "status": "verified", "why": "no reply from anyone but Owner after the ask"}


def check(text: str, fetch: Callable[[str, str], list[dict]] | None = None) -> dict:
    lines = claim_lines(text)
    if lines and fetch is None:
        fetch = live_fetch()
    results = [verify_line(ln, fetch) for ln in lines]
    stale = [r for r in results if r["status"] == "stale"]
    unver = [r for r in results if r["status"] == "unverified"]
    return {"claims": len(results), "stale": len(stale), "unverified": len(unver), "results": results,
            "exit": 2 if stale else (3 if unver else 0)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--text")
    c.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text = Path(a.file).read_text() if a.file else a.text
    res = check(text)
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        for r in res["results"]:
            if r["status"] != "verified":
                print(f"{r['status'].upper()}: {r['line'][:160]}\n  why: {r['why']}")
        print(f"claims={res['claims']} stale={res['stale']} unverified={res['unverified']}")
    return res["exit"]


if __name__ == "__main__":
    sys.exit(main())
