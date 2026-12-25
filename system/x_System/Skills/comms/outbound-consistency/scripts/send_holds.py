#!/usr/bin/env python3
"""Recipient and topic send holds (set by the Owner).

Owner, in a chat thread:
  "person@example.com for a named contact and a document update, this only can go
  into effect after the document has been updated after we've signed
  everything. Don't send any of these until we've got the updated version
  that includes the agreed changes"

A hold puts a HOLD banner at the top of any Gmail card where a held address is
in To or Cc AND the draft is on the held topic (topic terms in subject or body, or the card
replies in a held thread). Always create the approval card and update
the corresponding Gmail draft, even when a hold applies. Accordingly,
a hold never stops the card or the Gmail mirror; it labels them. A keyword here
never approves anything.
Holds stay active until released with an evidence link that meets the stated
release condition. Releasing a hold never sends anything: the next draft still
goes through the normal Approve card.

State: ../state/send_holds.json

CLI:
  send_holds.py list
  send_holds.py check --to person@example.com [--cc ...] [--subject ...] [--body-file f] [--thread-id t]
  send_holds.py release --id HOLD_ID --evidence URL --note "why the condition is met"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

STATE = Path(__file__).resolve().parents[1] / "state" / "send_holds.json"


def _load() -> list[dict]:
    if not STATE.exists():
        return []
    return json.loads(STATE.read_text()).get("holds", [])


def _save(holds: list[dict]) -> None:
    STATE.write_text(json.dumps({"holds": holds}, indent=2) + "\n")


def _addrs(values) -> list[str]:
    out: list[str] = []
    for v in values or []:
        if not v:
            continue
        for part in re.split(r"[,;]", str(v)):
            m = re.search(r"[\w.+-]+@[\w.-]+", part)
            if m:
                out.append(m.group(0).lower())
    return out


def check(to, cc=None, subject: str = "", body: str = "", thread_id: str = "") -> dict:
    recipients = set(_addrs(to if isinstance(to, list) else [to]) + _addrs(cc if isinstance(cc, list) else [cc]))
    text = f"{subject or ''}\n{body or ''}".lower()
    hits = []
    for h in _load():
        if h.get("status") != "active":
            continue
        held = {a.lower() for a in h.get("addresses", [])}
        who = sorted(recipients & held)
        if not who:
            continue
        in_thread = bool(thread_id) and thread_id in h.get("thread_ids", [])
        terms = [t for t in h.get("topic_terms", []) if re.search(t, text, re.I)]
        if in_thread or terms:
            hits.append({"id": h["id"], "recipients": who, "terms": terms,
                         "in_thread": in_thread, "condition": h.get("release_condition", ""),
                         "quote": h.get("owner_quote", ""), "source": h.get("source", ""),
                         "banner": h.get("banner", "")})
    return {"ok": not hits, "hits": hits}


def failure_message(res: dict) -> str:
    lines = ["SEND HOLD: this draft is on hold by Owner's instruction and was not staged."]
    for h in res["hits"]:
        why = "held thread" if h["in_thread"] else "topic: " + ", ".join(h["terms"][:4])
        lines.append(f"- hold {h['id']} for {', '.join(h['recipients'])} ({why})")
        lines.append(f"  Release condition: {h['condition']}")
        lines.append(f"  Owner: \"{h['quote']}\" ({h['source']})")
    lines.append("Release only with evidence the condition is met: send_holds.py release --id ID --evidence URL --note ...")
    return "\n".join(lines)


def banner_lines(res: dict) -> list[str]:
    """Card banner lines for every active hold hit (empty when none)."""
    out: list[str] = []
    for h in res.get("hits", []):
        out.append(f"**HOLD: {h.get('banner') or 'send only after: ' + h['condition']}**")
        out.append(f"Hold set by Owner ({h['source']}). The send refuses until the hold is released "
                   "with evidence the condition is met, so a tap before then sends nothing.")
        out.append("")
    return out


def release(hold_id: str, evidence: str, note: str) -> dict:
    if not evidence.startswith("http"):
        raise SystemExit("release needs an evidence link (http...)")
    holds = _load()
    for h in holds:
        if h["id"] == hold_id:
            h["status"] = "released"
            h["released_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            h["release_evidence"] = evidence
            h["release_note"] = note
            _save(holds)
            return h
    raise SystemExit(f"no hold {hold_id}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    c = sub.add_parser("check")
    c.add_argument("--to", action="append", default=[])
    c.add_argument("--cc", action="append", default=[])
    c.add_argument("--subject", default="")
    c.add_argument("--body-file")
    c.add_argument("--thread-id", default="")
    r = sub.add_parser("release")
    r.add_argument("--id", required=True)
    r.add_argument("--evidence", required=True)
    r.add_argument("--note", required=True)
    a = ap.parse_args()
    if a.cmd == "list":
        print(json.dumps(_load(), indent=2))
        return 0
    if a.cmd == "check":
        body = Path(a.body_file).read_text() if a.body_file else ""
        res = check(a.to, a.cc, a.subject, body, a.thread_id)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1
    if a.cmd == "release":
        print(json.dumps(release(a.id, a.evidence, a.note), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
