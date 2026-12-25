#!/usr/bin/env python3
"""Semantic QA gate for outbound email.

Focuses on meaning-level safety checks that static QA cannot catch:
- recipient alignment cues
- intent-language consistency
- confidentiality/internal-metadata leakage
"""

import argparse
import json
import re
from typing import Dict, List, Set


INTENT_HINTS = {
    "schedule_accept": [r"\b(find|pick|coordinate|book)\s+(a\s+)?time\b", r"\bavailable\b", r"\bcall\b"],
    "schedule_decline": [r"\b(can't|cannot|unable|won't)\b", r"\bdecline\b", r"\bpass\b"],
    "interest_continue": [r"\binterested\b", r"\bkeen\b", r"\bcontinue\b", r"\blet'?s\b"],
    "decline_no_fit": [r"\bnot\s+(a\s+)?fit\b", r"\bnot\s+pursuing\b", r"\bno\s+thanks\b"],
    "defer_later": [r"\bcircle back\b", r"\brevisit\b", r"\blater\b", r"\bnext quarter\b"],
    "info_only": [],
    "internal_only": [],
}

INTERNAL_LEAK_PATTERNS = [
    r"https://app\.attio\.com/",
    r"\bsource_id\b",
    r"\btriage-\d{4}-\d{2}-\d{2}\b",
    r"\bP[123]\b",
    r"\boverdue\b",
    r"/Users/",
    r"\bTask Index\b",
]


def parse_recipients(to: str) -> Set[str]:
    recipients = set()
    for raw in re.split(r"[,\n;]+", to):
        addr = raw.strip().lower()
        if addr and "@" in addr:
            recipients.add(addr)
    return recipients


def first_name_from_email(email_addr: str) -> str:
    local = email_addr.split("@", 1)[0]
    token = re.split(r"[._+\-0-9]+", local)[0].strip()
    return token.title() if token else ""


def check_recipient_alignment(to: str, body: str) -> List[Dict]:
    findings: List[Dict] = []
    recipients = parse_recipients(to)
    body_l = body.lower()
    missing = []
    for r in recipients:
        fn = first_name_from_email(r)
        # Soft semantic check: expected name cue should appear in greeting/body for human intros.
        if fn and fn.lower() not in body_l:
            missing.append(f"{fn}<{r}>")
    if missing and len(recipients) <= 3:
        findings.append(
            {
                "id": "recipient_name_cue_missing",
                "severity": "warn",
                "msg": "Recipient first-name cue missing in body for: " + ", ".join(missing),
            }
        )
    return findings


def check_intent_alignment(new_intent: str, body: str) -> List[Dict]:
    findings: List[Dict] = []
    patterns = INTENT_HINTS.get(new_intent, [])
    if not patterns:
        return findings
    body_l = body.lower()
    if not any(re.search(p, body_l) for p in patterns):
        findings.append(
            {
                "id": "intent_language_weak",
                "severity": "warn",
                "msg": f"Body does not strongly express intent '{new_intent}'.",
            }
        )
    return findings


def check_confidentiality(body: str, subject: str) -> List[Dict]:
    findings: List[Dict] = []
    text = f"{subject}\n{body}"
    for pat in INTERNAL_LEAK_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE):
            findings.append(
                {
                    "id": "internal_metadata_leak",
                    "severity": "block",
                    "msg": f"Potential internal metadata leak matched: {pat}",
                }
            )
    return findings


def check_from_account_context(from_account: str, subject: str, body: str) -> List[Dict]:
    findings: List[Dict] = []
    text = f"{subject}\n{body}".lower()
    investing_terms = [r"\binvest(or|ment|ing)\b", r"\bm&a\b", r"\bacquisition\b", r"\bdeal\b"]
    mentions_investing = any(re.search(p, text) for p in investing_terms)
    if from_account.endswith("@company.example") and mentions_investing:
        findings.append(
            {
                "id": "from_account_context_mismatch",
                "severity": "warn",
                "msg": "Work account with investment/deal language detected; verify sender routing.",
            }
        )
    return findings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--to", required=True)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--topic", default="")
    parser.add_argument("--new-intent", required=True)
    parser.add_argument("--from-account", required=True)
    args = parser.parse_args()

    systems = []
    all_findings: List[Dict] = []

    rec_findings = check_recipient_alignment(args.to, args.body)
    systems.append({"name": "recipient_alignment", "findings": rec_findings})
    all_findings.extend(rec_findings)

    intent_findings = check_intent_alignment(args.new_intent, args.body)
    systems.append({"name": "intent_alignment", "findings": intent_findings})
    all_findings.extend(intent_findings)

    conf_findings = check_confidentiality(args.body, args.subject)
    systems.append({"name": "confidentiality", "findings": conf_findings})
    all_findings.extend(conf_findings)

    from_findings = check_from_account_context(args.from_account, args.subject, args.body)
    systems.append({"name": "from_account_context", "findings": from_findings})
    all_findings.extend(from_findings)

    blocking = [f for f in all_findings if f.get("severity") == "block"]
    warnings = [f for f in all_findings if f.get("severity") == "warn"]

    print(
        json.dumps(
            {
                "pass": len(blocking) == 0,
                "systems_checked": [s["name"] for s in systems],
                "blocking_findings": blocking,
                "warnings": warnings,
                "preview": {
                    "to": args.to,
                    "topic": args.topic,
                    "new_intent": args.new_intent,
                    "from_account": args.from_account,
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
