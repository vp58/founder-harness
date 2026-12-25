#!/usr/bin/env python3
"""Build a normalized proposal payload for MCP/API proposal creation."""

import argparse
import json
from datetime import date, timedelta


def main() -> int:
    parser = argparse.ArgumentParser(description="Build proposal payload JSON")
    parser.add_argument("--client-name", required=True)
    parser.add_argument("--proposal-title", required=True)
    parser.add_argument("--template-key", required=True)
    parser.add_argument("--monthly-fee", required=True)
    parser.add_argument("--term-months", required=True)
    parser.add_argument("--valid-until")
    parser.add_argument("--workflow", action="append", default=[])
    parser.add_argument("--account-lead", default="the owner")
    parser.add_argument("--governing-law", required=True, help="the country or state the owner chose for this contract")
    parser.add_argument("--out")
    args = parser.parse_args()

    today = date.today()
    valid_until = args.valid_until or (today + timedelta(days=30)).isoformat()

    payload = {
        "template_key": args.template_key,
        "proposal": {
            "title": args.proposal_title,
            "client_name": args.client_name,
            "proposal_date": today.isoformat(),
            "valid_until": valid_until,
            "monthly_fee": args.monthly_fee,
            "term_months": args.term_months,
            "workflows": args.workflow,
            "account_lead": args.account_lead,
            "governing_law": args.governing_law,
        },
    }

    encoded = json.dumps(payload, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(encoded + "\n")
        print(args.out)
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
