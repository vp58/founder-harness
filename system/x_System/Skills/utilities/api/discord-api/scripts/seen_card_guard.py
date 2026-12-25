#!/usr/bin/env python3
"""Seen-card guard: a recurring job never re-shows Owner a card they already saw.

Rule seen-once-then-parked: recurring jobs should surface new work instead of
repeatedly presenting an unchanged draft for the same destination.

Stakes: every repeat card spends their attention on a decision they already made by not
tapping, and crowds out new work. Not approving is neither a yes nor a no.

Rule, for cards staged by a recurring job (JOB_NAME or HARNESS_JOB set):
  1. A live card already exists for the same destination: leave it, stage nothing.
  2. Owner was already shown a card for that destination (posted, never sent) and the
     job wants to show it again: refuse and PARK it. The Gmail draft stays where it is,
     nothing is deleted, nothing is sent.
  3. Exception: --facts-changed "<what changed>" (a new inbound from the recipient, a
     reply in the thread, Owner asked for it). The reason is written to the ledger.
Workers answering Owner in a conversation (no job env) are never blocked: they asked.
Bring a parked card back: Owner says so in the thread, a worker restages it.

Destination key: email = sorted lowercase To addresses. Slack/Teams = channel plus
thread (only when a thread is set, so unrelated posts in one channel never collide).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
GW = VAULT / "x_System/Assistant/discord-gateway"
LEDGER = GW / "state/parked-cards.jsonl"


def job_name() -> str:
    return (os.environ.get("HARNESS_JOB") or os.environ.get("JOB_NAME") or "").strip()


def dest_key(rec: dict) -> str:
    e = rec.get("email") if isinstance(rec.get("email"), dict) else None
    if e and e.get("to"):
        to = sorted(a.strip().lower() for a in str(e["to"]).replace(";", ",").split(",") if a.strip())
        # strip display names
        to = [a.split("<")[-1].rstrip(">") for a in to]
        return "email:" + ",".join(sorted(to))
    for k in ("slack", "teams"):
        s = rec.get(k) if isinstance(rec.get(k), dict) else None
        if s:
            ch = s.get("channel") or s.get("channel_id") or ""
            th = s.get("thread_ts") or s.get("reply_to") or s.get("message_ts") or ""
            if ch and th:
                return f"{k}:{ch}:{th}"
    return ""


def _load(d: Path):
    for f in sorted(d.glob("*.json")):
        try:
            yield f, json.loads(f.read_text())
        except Exception:
            continue


def was_shown(rec: dict) -> bool:
    return bool(rec.get("discord_prompt_message_id") or rec.get("discord_prompt_message_ids"))


def check(new_rec: dict, gw: Path = GW, facts_changed: str = "", job: str | None = None) -> dict:
    """Return {"ok": bool, "why": str, "prior": [...]} for a card about to be staged."""
    job = job_name() if job is None else job
    key = dest_key(new_rec)
    if not job or not key:
        return {"ok": True, "why": "not a job card or no destination key", "prior": []}
    sent = {dest_key(r) for _, r in _load(gw / "completed")}
    live, shown = [], []
    for f, r in _load(gw / "pending"):
        if dest_key(r) == key and r.get("sha_prefix") != new_rec.get("sha_prefix"):
            live.append(r.get("sha_prefix") or f.stem)
    for f, r in _load(gw / "voided"):
        if dest_key(r) == key and was_shown(r):
            shown.append({"sha": r.get("sha_prefix") or f.stem, "created_at": r.get("created_at", "")})
    if key in sent and not shown and not live:
        return {"ok": True, "why": "earlier send completed; a new message is a follow-up", "prior": []}
    if facts_changed.strip():
        return {"ok": True, "why": f"facts changed: {facts_changed.strip()}", "prior": shown + live}
    if live:
        return {"ok": False, "why": "a live card for this destination is already in front of Owner; leaving it",
                "prior": live, "key": key}
    if shown:
        return {"ok": False, "why": f"Owner already saw {len(shown)} card(s) for this destination and did not approve; parked",
                "prior": shown, "key": key}
    return {"ok": True, "why": "first showing", "prior": []}


def park(new_rec: dict, verdict: dict, ledger: Path = LEDGER) -> None:
    e = new_rec.get("email") if isinstance(new_rec.get("email"), dict) else {}
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "job": job_name(), "key": verdict.get("key"),
           "subject": e.get("subject", ""), "why": verdict.get("why"), "prior": verdict.get("prior"),
           "bring_back": "Owner asks in the thread; a worker restages it (no job env)."}
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email-to", required=True)
    ap.add_argument("--job", default="")
    a = ap.parse_args()
    print(json.dumps(check({"email": {"to": a.email_to}}, job=a.job or None), indent=2))
