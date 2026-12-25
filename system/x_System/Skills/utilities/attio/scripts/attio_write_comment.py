#!/usr/bin/env python3
"""Write a chronological Attio comment on a record via the direct REST API.

Why this exists: the Attio MCP `create-comment` tool is not mounted in headless
cron runs, so any unattended workflow that owes Attio an activity comment could
not complete. The REST fallback is `POST /v2/comments`, and the payload shape is
easy to get wrong: every wrong shape returns the same generic

    400 validation_type  "Body payload validation error"  path ["data"]

with no hint about which key is bad. The shape that actually works is:

    {"data": {"format": "plaintext",
              "content": "...",
              "author": {"type": "workspace-member", "id": "<member uuid>"},
              "created_at": "<ISO8601 Z>",
              "record": {"object": "companies", "record_id": "<uuid>"}}}

Note the `record` key: it takes the object SLUG under `object`, not the
`object_id` UUID that GET responses echo back. Passing `object_id` (the shape a
read returns) or `target_object`/`target_record_id` (the shape the rest of the
Attio API uses for record references) both fail with that same opaque 400.

Comments are for ongoing chronology: activity logs, outreach attempts, replies.
Notes stay for initial record context. See the attio SKILL.md.

Usage:
  python3 attio_write_comment.py --object companies --record-id <uuid> --content "..."
  python3 attio_write_comment.py --object people --record-id <uuid> --content-file body.txt

Prints the created comment_id. Reads the comment back and fails loudly if the
stored content does not match what was sent, so a caller can only mark its own
state "synced" after a verified write.
"""
import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path
from urllib import error, request

API = "https://api.attio.com/v2"
VAULT = Path(__file__).resolve().parents[5]


def get_secret(name: str) -> str:
    out = subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), name],
                         capture_output=True, text=True, check=True)
    return out.stdout.strip()


def call(token, method, path, body=None):
    req = request.Request(API + path, method=method,
                          data=json.dumps(body).encode() if body else None,
                          headers={"Authorization": f"Bearer {token}",
                                   "Content-Type": "application/json"})
    try:
        with request.urlopen(req) as r:
            return json.load(r)
    except error.HTTPError as e:
        raise SystemExit(f"attio {method} {path} failed {e.code}: {e.read().decode()[:400]}")


def resolve_author(token, email):
    members = call(token, "GET", "/workspace_members")["data"]
    for m in members:
        if (m.get("email_address") or "").lower() == email.lower():
            return m["id"]["workspace_member_id"]
    raise SystemExit(f"no workspace member matches {email}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--object", required=True, help="object slug, e.g. companies or people")
    ap.add_argument("--record-id", required=True)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--content")
    group.add_argument("--content-file")
    ap.add_argument("--author-email", default="you@company.example")
    args = ap.parse_args()

    content = args.content if args.content else Path(args.content_file).read_text()
    if not content.strip():
        raise SystemExit("refusing to write an empty comment")

    token = get_secret("attio-api-key")
    author = resolve_author(token, args.author_email)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    res = call(token, "POST", "/comments", {"data": {
        "format": "plaintext",
        "content": content,
        "author": {"type": "workspace-member", "id": author},
        "created_at": now,
        "record": {"object": args.object, "record_id": args.record_id},
    }})
    comment_id = res["data"]["id"]["comment_id"]

    back = call(token, "GET", f"/comments/{comment_id}")["data"]
    if (back.get("content_plaintext") or "").strip() != content.strip():
        raise SystemExit(f"read-back mismatch on comment {comment_id}; do not mark this synced")
    print(comment_id)


if __name__ == "__main__":
    main()
