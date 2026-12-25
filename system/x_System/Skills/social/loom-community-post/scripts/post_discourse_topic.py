#!/usr/bin/env python3
"""Legacy dry-run or API fallback for a YourCompany Community topic.

The loom-community-post skill publishes through Codex computer/browser use by
default. This script is only for API payload validation or explicit API fallback.
Dry run never reads credentials. Publish reads credentials from Keychain through
x_System/Scripts/get-secret.sh and should only be used after explicit fallback
approval.
"""

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path


BASE_URL = "https://community.company.example"
GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"

CATEGORY_ALIASES = {
    "advanced-uses": 27,
    "advanced_uses": 27,
    "27": 27,
    "use-cases": 22,
    "use_cases": 22,
    "22": 22,
    "how-to": 23,
    "how_to": 23,
    "23": 23,
    "templates-shared-workflows": 24,
    "templates_shared_workflows": 24,
    "24": 24,
    "introductions": 25,
    "introductions-chit-chat": 25,
    "25": 25,
    "feedback-feature-requests": 26,
    "feedback_feature_requests": 26,
    "26": 26,
    "announcements": 10,
    "10": 10,
}


def load_secret(name: str) -> str:
    result = subprocess.run(
        [GET_SECRET, name],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise RuntimeError(f"Missing Keychain secret: {name}")
    return result.stdout.strip()


def resolve_category(value: str) -> int:
    normalized = value.strip().lower()
    if normalized in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[normalized]
    try:
        return int(value)
    except ValueError as exc:
        raise SystemExit(
            "Unknown category. Use an integer category id or advanced-uses."
        ) from exc


def build_payload(args: argparse.Namespace) -> dict:
    raw = Path(args.body_file).read_text(encoding="utf-8")
    payload = {
        "title": args.title,
        "raw": raw,
        "category": resolve_category(args.category),
        "auto_track": True,
    }
    if args.tag:
        payload["tags"] = args.tag
    return payload


def post_topic(payload: dict, api_key: str, api_username: str) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(f"{BASE_URL}/posts.json", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("Api-Key", api_key)
    req.add_header("Api-Username", api_username)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"Discourse API error {exc.code}: {detail}", file=sys.stderr)
        raise SystemExit(1) from exc


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--publish", action="store_true")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--category", required=True)
    parser.add_argument("--tag", action="append", default=[])
    args = parser.parse_args()

    if len(args.title) > 90:
        raise SystemExit("Title must be 90 characters or fewer.")

    payload = build_payload(args)

    if args.dry_run:
        print(json.dumps({"url": f"{BASE_URL}/posts.json", "payload": payload}, indent=2))
        return 0

    api_key = load_secret("yourcompany-community-api-key")
    api_username = load_secret("yourcompany-community-api-username")
    result = post_topic(payload, api_key, api_username)
    print(json.dumps(result, indent=2))

    topic_id = result.get("topic_id")
    topic_slug = result.get("topic_slug")
    if topic_id and topic_slug:
        print(f"{BASE_URL}/t/{topic_slug}/{topic_id}")
    elif topic_id:
        print(f"{BASE_URL}/t/{topic_id}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
