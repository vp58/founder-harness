#!/usr/bin/env python3
"""Search every Gmail account the owner set up, in one command, so nobody says "not found" after looking in only one.

    python3 search_both_accounts.py "from:person@example.com"
    python3 search_both_accounts.py "invoice OR rechnung" --max 25

The accounts are work_email and personal_email in x_System/Assistant/owner.yaml: one, two or none. The query uses
Gmail's own search words (from:, to:, subject:, after:, OR). For each account it prints the matching conversations
with date, sender, subject and a link.

How it ends:  0  every account was searched
              1  an account could not be searched, so the result is INCOMPLETE and nothing counts as "not found"
              3  no Gmail account is set up, so nothing was searched

Read only. It never sends, drafts, labels or changes anything.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

GWS_WRAPPER = Path(__file__).resolve().parents[5] / "Scripts" / "gws-acct"

sys.path.insert(0, str(GWS_WRAPPER.parent))
import owner_settings as owner  # noqa: E402


def accounts():
    """(label, address) for each Gmail account in owner.yaml. An empty line there means "not set up", never "failed"."""
    found = ((label, str(owner.get(key) or "").strip()) for label, key in (("work", "work_email"), ("personal", "personal_email")))
    return [(label, address) for label, address in found if address]


def _read_gws(label, operation, params):
    env = dict(os.environ)
    cmd = [
        str(GWS_WRAPPER), label, "gmail", "users", "messages", operation,
        "--params", json.dumps(params),
    ]
    try:
        out = subprocess.run(
            cmd, env=env, capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"gws invocation failed: {e}"
    if out.returncode != 0:
        return None, (out.stderr or out.stdout or "unknown gws error").strip()
    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError:
        # gws prints a keyring backend line before JSON on some hosts; strip it
        text = out.stdout
        brace = text.find("{")
        if brace >= 0:
            try:
                data = json.loads(text[brace:])
            except json.JSONDecodeError:
                return None, "could not parse gws JSON output"
        else:
            return None, "could not parse gws JSON output"
    if not isinstance(data, dict):
        return None, "malformed gws response: expected a JSON object"
    if "error" in data:
        return None, "gws returned an error response: " + json.dumps(data["error"])
    return data, None


def run_gws(label, params):
    return _read_gws(label, "list", params)


def get_metadata(label, msg_id):
    data, err = _read_gws(label, "get", {
        "userId": "me", "id": msg_id, "format": "metadata",
    })
    if err:
        return None, err
    if data.get("id") != msg_id or not isinstance(data.get("threadId"), str) or not data["threadId"]:
        return None, "malformed metadata response: missing or mismatched message/thread identity"
    payload = data.get("payload")
    raw_headers = payload.get("headers") if isinstance(payload, dict) else None
    if not isinstance(raw_headers, list) or not raw_headers:
        return None, "malformed metadata response: missing message headers"
    headers = {}
    for h in raw_headers:
        if not isinstance(h, dict) or not isinstance(h.get("name"), str) or not isinstance(h.get("value"), str):
            return None, "malformed metadata response: invalid message header"
        headers[h["name"].lower()] = h["value"]
    return {
        "from": headers.get("from", "(unknown sender)"),
        "subject": headers.get("subject", "(no subject)"),
        "date": headers.get("date", ""),
        "threadId": data.get("threadId", ""),
    }, None


def gmail_link(email, msg_id):
    from urllib.parse import quote
    return f"https://mail.google.com/mail/?authuser={quote(email)}#all/{msg_id}"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Search every Gmail account the owner set up.")
    ap.add_argument("query", help="Gmail search query (from:, subject:, OR, etc.)")
    ap.add_argument("--max", type=int, default=15,
                    help="Max threads to detail per account (default 15)")
    args = ap.parse_args(argv)
    if args.max < 1:
        ap.error("--max must be at least 1")

    searched = accounts()
    if not searched:
        print("No Gmail account is set up, so nothing was searched. This is not a \"not found\".")
        print("To add one: x_System/Scripts/harness owner work_email=<address>, then x_System/Skills/_setup_guides/google-workspace.md")
        return 3
    names = " and ".join(address for _, address in searched)
    total_hits = 0
    incomplete_accounts = []
    for label, email in searched:
        print(f"\n===== {label} ({email}) =====")
        data, err = run_gws(label, {"userId": "me", "q": args.query,
                                         "maxResults": max(args.max * 2, 20)})
        if err:
            print(f"  ERROR searching {label}: {err}")
            if "profile_not_system_provisioned" in str(err) or "system_credential_unavailable" in str(err):
                print("  Google is not connected for this address on this computer: x_System/Skills/_setup_guides/google-workspace.md")
                print("  If it is a Microsoft address, search it with x_System/Skills/utilities/api/microsoft-365/SKILL.md instead.")
            incomplete_accounts.append(label)
            continue
        messages = data.get("messages", [])
        estimate = data.get("resultSizeEstimate")
        if (
            not isinstance(messages, list)
            or ("resultSizeEstimate" in data and (type(estimate) is not int or estimate < 0))
            or ("messages" not in data and estimate != 0)
            or (not messages and (estimate not in (None, 0) or data.get("nextPageToken")))
        ):
            print(f"  ERROR searching {label}: malformed message-list response; search outcome is unknown.")
            incomplete_accounts.append(label)
            continue
        if not messages:
            print("  0 hits")
            continue
        # dedupe by threadId, keep first (newest-ish) message id per thread
        seen = {}
        order = []
        account_incomplete = False
        for m in messages:
            if (
                not isinstance(m, dict)
                or not isinstance(m.get("id"), str) or not m["id"]
                or not isinstance(m.get("threadId"), str) or not m["threadId"]
            ):
                print(f"  ERROR searching {label}: malformed message-list entry; preserving other matches.")
                account_incomplete = True
                continue
            tid = m["threadId"]
            if tid not in seen:
                seen[tid] = m["id"]
                order.append(tid)
        print(f"  {len(order)} thread(s) matched. Showing up to {args.max}:")
        total_hits += len(order)
        for tid in order[: args.max]:
            meta, err = get_metadata(label, seen[tid])
            if not err and meta["threadId"] != tid:
                err = "metadata thread identity does not match the search result"
            if err:
                print(f"  - ERROR reading metadata for message {seen[tid]}: {err}")
                print(f"    threadId: {tid}  | link: {gmail_link(email, seen[tid])}")
                account_incomplete = True
                continue
            print(f"  - [{meta.get('date','')}] {meta.get('from','')}")
            print(f"    subject: {meta.get('subject','')}")
            print(f"    threadId: {tid}  | link: {gmail_link(email, seen[tid])}")
        if account_incomplete:
            incomplete_accounts.append(label)

    print("\n----------------------------------------")
    if incomplete_accounts:
        print(f"INCOMPLETE: could not finish checking {', '.join(incomplete_accounts)}.")
        print(f"{total_hits} matching thread(s) retained from successful search results.")
        print("Do not conclude not-found. Fix the errors above and run this again.")
        return 1
    if total_hits == 0:
        print(f"0 hits in {names}. Try a wider query, such as only the domain or one word, before you say it is not there.")
    else:
        print(f"{total_hits} matching thread(s) in {names}.")
        print("Next: open the whole thread with x_System/Scripts/gws-acct <work or personal> gmail users threads get.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
