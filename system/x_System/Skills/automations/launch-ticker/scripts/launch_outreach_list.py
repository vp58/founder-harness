#!/usr/bin/env python3
"""Launch outreach list in Attio: set up, add people, summarize.

Owned by the launch-ticker skill. Writes only to the configured Attio workspace
and only with the owner's approval.
NEVER sends anything. Drafts stored here are unsent text for Owner to review.

Auth: reuses load_token()/attio_request() from utilities/attio/scripts/
attio_update_record.py (Keychain `attio-api-key` via get-secret.sh, never
printed, never in argv or env).

Commands:
  ensure                      create the "Launch Outreach" people list and its
                              attributes if missing (idempotent)
  add --record-id ID --launch L [--channel C] [--hook TEXT] [--draft-file F]
      [--status S] [--source TEXT]
                              add or update one person on the list
  summary                     counts by launch x status, JSON
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
VAULT = HERE.parents[5]
sys.path.insert(0, str(VAULT / "x_System" / "Skills" / "utilities" / "attio" / "scripts"))
from attio_update_record import load_token, attio_request as _raw  # noqa: E402


def attio_request(token, method, path, body=None):
    """Return the Attio JSON body; exit with the API error on failure."""
    res = _raw(token, method, path, body)
    if not res.get("ok"):
        print(json.dumps({"ok": False, "status": res.get("status"), "path": path,
                          "error": str(res.get("error"))[:600]}))
        sys.exit(1)
    return res.get("data") or {}

LIST_NAME = "Launch Outreach"
LIST_SLUG = "launch_outreach"
STATE = HERE.parents[1] / "state" / "attio-list.json"

LAUNCHES = [
    "YourProduct public soft launch",
    "YourProduct Teams Marketplace",
    "YourProduct Slack Marketplace",
    "YourProduct feature launch",
    "YourCompany launch",
]
CHANNELS = ["Text", "Email", "LinkedIn DM (Owner by hand)", "Slack", "Teams", "X DM", "Call"]
STATUSES = [
    "Candidate", "Researched", "Draft ready", "Approved by Owner",
    "Sent", "Replied", "Supported launch", "Skip",
]
ATTRS = [
    # slug, title, type, options
    ("launch", "Launch", "select", LAUNCHES),
    ("channel", "Channel", "select", CHANNELS),
    ("launch_status", "Launch status", "status", STATUSES),
    ("personal_hook", "Personal hook", "text", None),
    ("draft_message", "Draft message (unsent)", "text", None),
    ("source_note", "Why this person", "text", None),
]


def find_list(token):
    res = attio_request(token, "GET", "/lists")
    for lst in res.get("data", []):
        if lst.get("api_slug") == LIST_SLUG:
            return lst["id"]["list_id"]
    return None


def cmd_ensure(token, _args):
    list_id = find_list(token)
    created = False
    if not list_id:
        res = attio_request(token, "POST", "/lists", {"data": {
            "name": LIST_NAME, "api_slug": LIST_SLUG, "parent_object": "people",
            "workspace_access": "full-access", "workspace_member_access": [],
        }})
        list_id = res["data"]["id"]["list_id"]
        created = True
    existing = {a["api_slug"]: a for a in attio_request(
        token, "GET", f"/lists/{list_id}/attributes").get("data", [])}
    added = []
    for slug, title, typ, options in ATTRS:
        if slug not in existing:
            attio_request(token, "POST", f"/lists/{list_id}/attributes", {"data": {
                "title": title, "description": "", "api_slug": slug, "type": typ,
                "is_required": False, "is_unique": False, "is_multiselect": False,
                "config": {},
            }})
            added.append(slug)
        if options:
            kind = "statuses" if typ == "status" else "options"
            have = {o.get("title") for o in attio_request(
                token, "GET", f"/lists/{list_id}/attributes/{slug}/{kind}").get("data", [])}
            for opt in options:
                if opt not in have:
                    attio_request(token, "POST", f"/lists/{list_id}/attributes/{slug}/{kind}",
                                  {"data": {"title": opt}})
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"list_id": list_id, "name": LIST_NAME}, indent=2) + "\n")
    print(json.dumps({"ok": True, "list_id": list_id, "created": created, "attributes_added": added}))


def list_id_or_die(token):
    if STATE.exists():
        return json.loads(STATE.read_text())["list_id"]
    lid = find_list(token)
    if not lid:
        raise SystemExit("Launch Outreach list missing; run `ensure` first")
    return lid


BLOCKED_GROUP_STATUSES = {"Skip", "Sent", "Replied", "Supported launch"}


def peer_group_tags(token, record_id):
    """Return the person's do-not-market tags (owner rule: no YourProduct marketing to
    a protected community group). Fails closed if unreadable."""
    res = attio_request(token, "GET", f"/objects/people/records/{record_id}")
    values = (res.get("data") or {}).get("values") or {}
    tags = [t.get("option", {}).get("title", "") for t in values.get("tag_1", [])]
    # Also blocks signed-up YourProduct customers (owner rule:
    # "has signed up and should not be on outreach anymore").
    return [t for t in tags if t.startswith("PeerGroup") or t == "No YourProduct marketing (PeerGroup)"
            or t == "No YourProduct outreach (signed up)" or t == "Do not contact (YourProduct)"]


def cmd_add(token, args):
    list_id = list_id_or_die(token)
    status = args.status or "Candidate"
    if status not in BLOCKED_GROUP_STATUSES:
        blocked = peer_group_tags(token, args.record_id)
        if blocked:
            print(json.dumps({"ok": False, "refused": "peer_group_exclusion",
                              "record_id": args.record_id, "tags": blocked,
                              "rule": "No YourProduct marketing to the protected community group "
                                      "(owner rule). Use --status Skip if recording only."}))
            sys.exit(3)
    values = {"launch": args.launch}
    if args.channel:
        values["channel"] = args.channel
    if args.hook:
        values["personal_hook"] = args.hook
    if args.source:
        values["source_note"] = args.source
    if args.draft_file:
        values["draft_message"] = Path(args.draft_file).read_text().strip()
    values["launch_status"] = status
    res = attio_request(token, "PUT", f"/lists/{list_id}/entries", {"data": {
        "parent_record_id": args.record_id, "parent_object": "people",
        "entry_values": values,
    }})
    print(json.dumps({"ok": True, "entry_id": res["data"]["id"]["entry_id"]}))


def cmd_summary(token, _args):
    list_id = list_id_or_die(token)
    counts = collections.Counter()
    offset, total = 0, 0
    while True:
        res = attio_request(token, "POST", f"/lists/{list_id}/entries/query",
                            {"limit": 500, "offset": offset})
        rows = res.get("data", [])
        for e in rows:
            v = e.get("entry_values", {})
            launch = (v.get("launch") or [{}])[0].get("option", {}).get("title", "none")
            status = (v.get("launch_status") or [{}])[0].get("status", {}).get("title", "none")
            counts[f"{launch} | {status}"] += 1
        total += len(rows)
        if len(rows) < 500:
            break
        offset += 500
    print(json.dumps({"ok": True, "list_id": list_id, "total": total, "by_launch_status": dict(counts)}, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ensure")
    a = sub.add_parser("add")
    a.add_argument("--record-id", required=True)
    a.add_argument("--launch", required=True, choices=LAUNCHES)
    a.add_argument("--channel", choices=CHANNELS)
    a.add_argument("--hook")
    a.add_argument("--draft-file")
    a.add_argument("--status", choices=STATUSES)
    a.add_argument("--source")
    sub.add_parser("summary")
    args = p.parse_args()
    token = load_token()
    {"ensure": cmd_ensure, "add": cmd_add, "summary": cmd_summary}[args.cmd](token, args)


if __name__ == "__main__":
    main()
