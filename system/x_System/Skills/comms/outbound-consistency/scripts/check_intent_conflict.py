#!/usr/bin/env python3
"""Outbound intent conflict checker for Gmail sent history.

Uses gws CLI for Gmail access instead of Python googleapiclient.

Usage:
  python3 check_intent_conflict.py \
    --account work \
    --recipient person@example.com \
    --topic "Project planning discussion" \
    --new-intent schedule_accept
"""

import argparse
import base64
import datetime as dt
import email.utils
import json
import os
import re
import subprocess
from typing import Dict, List, Set
from urllib.parse import quote

ACCOUNT_CONFIG = {
    "work": os.path.expanduser("~/.config/example-work"),
    "personal": os.path.expanduser("~/.config/example-personal"),
}

ACCOUNT_EMAIL = {
    "work": "you@company.example",
    "personal": "you@personal.example",
}

INTENTS = {
    "schedule_accept",
    "schedule_decline",
    "interest_continue",
    "decline_no_fit",
    "defer_later",
    "info_only",
    "internal_only",
}

CONFLICTS = {
    ("schedule_accept", "schedule_decline"),
    ("schedule_decline", "schedule_accept"),
    ("interest_continue", "decline_no_fit"),
    ("decline_no_fit", "interest_continue"),
    ("defer_later", "decline_no_fit"),
    ("decline_no_fit", "defer_later"),
}


def gws_gmail(account: str, resource: str, params: dict) -> dict:
    """Call gws gmail with the given account and params."""
    config_dir = ACCOUNT_CONFIG.get(account)
    if not config_dir:
        raise SystemExit(f"Unknown account: {account}")

    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = config_dir

    # Use the reviewed wrapper for consistent account selection and authentication.
    acct = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../Scripts/gws-acct")
    cmd = [os.path.normpath(acct), account, "gmail"] + resource.split() + ["--params", json.dumps(params)]
    try:
        # Bounded: an unbounded gws call can hang an approved send forever.
        result = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"gws gmail {resource} timed out after 60s")
    if result.returncode != 0:
        raise RuntimeError(f"gws gmail {resource} failed: {result.stderr}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}


def decode_body(payload: Dict) -> str:
    texts: List[str] = []

    def walk(part: Dict) -> None:
        mime = part.get("mimeType", "")
        body = part.get("body", {})
        data = body.get("data")
        if data and mime in ("text/plain", "text/html"):
            try:
                texts.append(base64.urlsafe_b64decode(data + "===").decode(errors="replace"))
            except Exception:
                pass
        for child in part.get("parts", []) or []:
            walk(child)

    walk(payload)
    return "\n".join(texts)


def classify_intent(subject: str, body: str) -> str:
    text = f"{subject}\n{body}".lower()

    schedule_positive = [
        "happy to connect",
        "happy to chat",
        "find a time",
        "coordinate a call",
        "schedule a call",
        "looping in",
        "available",
    ]
    schedule_negative = [
        "not pursuing",
        "not interested at this time",
        "no thanks for now",
        "decline",
        "pass for now",
    ]
    interest_positive = [
        "taking you up on your offer",
        "interested",
        "let's continue",
        "keen to discuss",
    ]
    defer_later = [
        "circle back",
        "revisit later",
        "not right now",
        "later this year",
    ]

    if any(p in text for p in schedule_negative):
        return "schedule_decline"
    if any(p in text for p in schedule_positive):
        return "schedule_accept"
    if any(p in text for p in interest_positive):
        return "interest_continue"
    if any(p in text for p in defer_later):
        return "defer_later"

    return "info_only"


def get_headers(msg: Dict) -> Dict[str, str]:
    return {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}


def parse_addresses(value: str) -> Set[str]:
    if not value:
        return set()
    out: Set[str] = set()
    for _, addr in email.utils.getaddresses([value]):
        if addr:
            out.add(addr.strip().lower())
    return out


def to_iso(internal_date_ms: str) -> str:
    ts = int(internal_date_ms) / 1000
    return dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).isoformat()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--account", required=True, choices=["work", "personal"],
                        help="Which account to check: 'work' or 'personal'")
    # Legacy --token still accepted but ignored
    parser.add_argument("--token", default="")
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--topic", default="")
    parser.add_argument("--new-intent", required=True, choices=sorted(INTENTS))
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--max-results", type=int, default=25)
    args = parser.parse_args()

    # Derive account from legacy --token if --account not explicitly provided
    account = args.account
    email_addr = ACCOUNT_EMAIL[account]

    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=args.days)).strftime("%Y/%m/%d")
    recipient_tokens = [r.strip().lower() for r in re.split(r"[,\n;]+", args.recipient) if r.strip()]
    target_recipients = set()
    for token in recipient_tokens:
        if "@" in token:
            target_recipients.add(token)
    if not target_recipients:
        target_recipients.add(args.recipient.strip().lower())

    recipient_query = " OR ".join(
        [f"to:{r}" for r in target_recipients]
        + [f"cc:{r}" for r in target_recipients]
        + [f"bcc:{r}" for r in target_recipients]
    )
    q_parts = ["in:sent", f"({recipient_query})", f"after:{after}"]
    if args.topic:
        q_parts.append(f'subject:"{args.topic}"')
    query = " ".join(q_parts)

    res = gws_gmail(account, "users messages list", {
        "userId": "me", "q": query, "maxResults": args.max_results
    })
    messages = res.get("messages", []) or []

    prior = []
    for m in messages:
        msg = gws_gmail(account, "users messages get", {
            "userId": "me", "id": m["id"], "format": "full"
        })
        headers = get_headers(msg)
        msg_recipients: Set[str] = set()
        msg_recipients |= parse_addresses(headers.get("to", ""))
        msg_recipients |= parse_addresses(headers.get("cc", ""))
        msg_recipients |= parse_addresses(headers.get("bcc", ""))
        if not (msg_recipients & target_recipients):
            continue

        subject = headers.get("subject", "")
        body = decode_body(msg.get("payload", {}))
        intent = classify_intent(subject, body)
        prior.append(
            {
                "id": m["id"],
                "date": to_iso(msg.get("internalDate", "0")),
                "subject": subject,
                "intent": intent,
                "link": f"https://mail.google.com/mail/?authuser={quote(email_addr, safe='')}#all/{m['id']}",
            }
        )

    prior.sort(key=lambda x: x["date"], reverse=True)
    latest = prior[0] if prior else None
    conflict = False
    if latest:
        conflict = (latest["intent"], args.new_intent) in CONFLICTS

    output = {
        "contact": ",".join(sorted(target_recipients)),
        "topic": args.topic,
        "new_intent": args.new_intent,
        "latest_prior": latest,
        "contradiction": "FAIL" if conflict else "PASS",
        "scan_count": len(prior),
        "query": query,
    }

    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
