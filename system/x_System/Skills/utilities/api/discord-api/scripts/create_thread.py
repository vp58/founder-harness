#!/usr/bin/env python3
"""Create a Discord thread off a parent message and add Owner as a member.

Usage:
    create_thread.py --channel-id <channel> --message-id <msg> --name "<thread name>" [--auto-archive 1440]

Returns JSON: {"id": "...", "name": "...", "parent_id": "...", "type": 11, "member_added": true}

Discord docs:
    POST /channels/{channel.id}/messages/{message.id}/threads
    PUT  /channels/{channel.id}/thread-members/{user.id}

Note: When the bot authors the starter message, Discord does not
automatically add the owner as a thread member, so the thread never appears in their Discord sidebar
unless we explicitly PUT them into thread-members.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

# Re-use the token loader from send_message.py to avoid divergence.
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
from send_message import auth_config, load_token  # noqa: E402

DEFAULT_OWNER_USER_ID = os.environ.get("DISCORD_OWNER_USER_ID", "")


def create_thread(channel_id: str, message_id: str, name: str, auto_archive_minutes: int, token: str) -> dict:
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}/threads"
    payload = json.dumps({
        "name": name[:100],  # Discord caps at 100 chars
        "auto_archive_duration": auto_archive_minutes,
    })
    cmd = [
        "curl", "-s", "--retry", "3", "--retry-delay", "5",
        "--retry-connrefused", "--connect-timeout", "10",
        "-X", "POST",
        "--config", "-",
        "-H", "Content-Type: application/json",
        "-d", payload,
        url,
    ]
    result = subprocess.run(cmd, input=auth_config(token), capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"curl failed: {result.stderr}")
    try:
        resp = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"Non-JSON response: {result.stdout[:300]}")
    if "id" not in resp:
        raise RuntimeError(f"Discord API error: {result.stdout[:300]}")
    return resp


def add_thread_member(thread_id: str, user_id: str, token: str) -> bool:
    """Add user_id to the thread so Discord displays it in their sidebar."""
    url = f"https://discord.com/api/v10/channels/{thread_id}/thread-members/{user_id}"
    cmd = [
        "curl", "-s", "--retry", "3", "--retry-delay", "2",
        "--retry-connrefused", "--connect-timeout", "10",
        "-X", "PUT",
        "--config", "-",
        "-H", "Content-Length: 0",
        "-w", "\n%{http_code}",
        url,
    ]
    result = subprocess.run(cmd, input=auth_config(token), capture_output=True, text=True)
    if result.returncode != 0:
        print(f"warning: add_thread_member curl failed: {result.stderr}", file=sys.stderr)
        return False
    lines = result.stdout.strip().splitlines()
    code = lines[-1].strip() if lines else ""
    if code in {"200", "204"}:
        return True
    print(f"warning: add_thread_member HTTP {code}: {result.stdout[:200]}", file=sys.stderr)
    return False


def main() -> int:
    p = argparse.ArgumentParser(description="Create a Discord thread off a parent message")
    p.add_argument("--channel-id", required=True, help="Parent channel id")
    p.add_argument("--message-id", required=True, help="Parent message id (thread anchors here)")
    p.add_argument("--name", required=True, help="Thread name (max 100 chars)")
    p.add_argument("--auto-archive", type=int, default=1440,
                   help="Minutes of inactivity before Discord auto-archives the thread (60, 1440, 4320, 10080)")
    p.add_argument("--add-member", default=DEFAULT_OWNER_USER_ID,
                   help="Discord user id to add to the thread so it appears in their sidebar (default: Owner)")
    p.add_argument("--no-add-member", action="store_true",
                   help="Skip adding any user to thread-members after creation")
    args = p.parse_args()

    token = load_token()
    result = create_thread(args.channel_id, args.message_id, args.name, args.auto_archive, token)
    member_added = False
    if not args.no_add_member and args.add_member:
        member_added = add_thread_member(result["id"], args.add_member, token)
    print(json.dumps({
        "id": result["id"],
        "name": result["name"],
        "parent_id": result.get("parent_id"),
        "type": result.get("type"),
        "member_added": member_added,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
