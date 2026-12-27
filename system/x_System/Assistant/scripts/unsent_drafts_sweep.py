#!/usr/bin/env python3
"""List staged outbound drafts that were never approved or sent (read-only).

Daily checks use this to resurface unsent drafts from previous days
so any forgotten outbound communication from an earlier day is
surfaced again alongside a fresh round of context research
before anything is sent or dismissed.

It reads discord-gateway/pending/*.json send contexts that have no matching
completed/, failed/, cancelled/ or voided/ record and prints one JSON line
per item. It never sends, voids or edits anything.

Usage:
  unsent_drafts_sweep.py [--min-age-hours 12] [--thread 100000000005457592]
                         [--keyword vendor --keyword followup]
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

GW = Path(__file__).resolve().parents[1] / "discord-gateway"
if str(GW) not in sys.path:
    sys.path.insert(0, str(GW))
try:
    import queue_state as _queue_state  # noqa: E402
except Exception:  # noqa: BLE001
    _queue_state = None
CLOSED_DIRS = ("completed", "failed", "cancelled", "voided")


def closed_prefixes():
    out = set()
    for d in CLOSED_DIRS:
        p = GW / d
        if p.is_dir():
            for f in p.glob("*.json"):
                out.add(f.name.split(".")[0])
    return out


def closed_by_owner_prefixes():
    """Sha prefixes Owner closed themselves (said it was already sent, dropped it).

    A voided record whose name carries "owner" (for example
    <sha>.json.voided-YYYYMMDD-owner-says-already-sent) means Owner
    closed that draft. It must never be restaged or resurfaced, even when a
    later worker re-creates a pending file under the same sha; workers must
    respect prior closure context instead of asking the owner to resend
    a message that was already handled.
    """
    out = set()
    p = GW / "voided"
    if p.is_dir():
        for f in p.iterdir():
            if "owner" in f.name.lower():
                out.add(f.name.split(".")[0])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-age-hours", type=float, default=12.0)
    ap.add_argument("--thread", help="Discord thread id the draft was staged in")
    ap.add_argument("--keyword", action="append", default=[],
                    help="case-insensitive match on the staged context text")
    a = ap.parse_args()

    closed = closed_prefixes()
    owner_closed = closed_by_owner_prefixes()
    now = datetime.now(timezone.utc)
    found = 0
    for f in sorted((GW / "pending").glob("*.json")):
        if f.name.endswith((".approval.json", ".gate.json")):
            continue
        prefix = f.name.split(".")[0]
        if prefix in owner_closed:
            print(json.dumps({"sha_prefix": prefix, "closed_by_owner": True,
                              "action": "void this pending file; never restage"}))
            continue
        if prefix in closed:
            continue
        if _queue_state is not None and _queue_state.is_queued(prefix):
            continue  # already approved and queued for next sending window (Gemini P0.8)
        try:
            d = json.loads(f.read_text())
        except Exception as exc:  # report, never hide
            print(json.dumps({"file": f.name, "error": f"unreadable: {exc}"}))
            continue
        raw = json.dumps(d).lower()
        if a.thread and a.thread not in raw:
            continue
        if a.keyword and not any(k.lower() in raw for k in a.keyword):
            continue
        created = d.get("created_at")
        age_h = None
        if created:
            try:
                age_h = (now - datetime.fromisoformat(created)).total_seconds() / 3600
            except ValueError:
                pass
        if age_h is not None and age_h < a.min_age_hours:
            continue
        slack = d.get("slack") or {}
        gmail = d.get("email") or d.get("gmail") or {}
        teams = d.get("teams") or {}
        text = slack.get("text") or gmail.get("subject") or teams.get("text") or ""
        print(json.dumps({
            "sha_prefix": prefix,
            "operation": d.get("operation"),
            "created_at": created,
            "age_hours": round(age_h, 1) if age_h is not None else None,
            "discord_thread": d.get("discord_prompt_channel_id"),
            "slack_channel": slack.get("channel"),
            "slack_thread_ts": slack.get("thread_ts"),
            "gmail_to": gmail.get("to"),
            "task": d.get("task"),
            "next_action": d.get("task_next_action"),
            "preview": " ".join(str(text).split())[:160],
        }))
        found += 1
    print(json.dumps({"summary": {"unsent_staged": found}}), file=sys.stderr)


if __name__ == "__main__":
    main()
