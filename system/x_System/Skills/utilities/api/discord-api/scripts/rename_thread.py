#!/usr/bin/env python3
"""Rename an existing Discord thread (or channel).

Usage:
    rename_thread.py --thread-id <thread> --name "<new thread name>"

Returns JSON: {"id": "...", "name": "...", "parent_id": "...", "type": 11}

Discord docs: PATCH /channels/{channel.id}

Primary use: a placeholder thread title (e.g. "Slack DM Permalink Shared")
is replaced with a descriptive one once the worker knows what the thread is
actually about. Pair with:
    conversations/scripts/cli.py retitle <session-id> "<same name>"
so the conversation record matches the Discord channel name.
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


def rename_thread(thread_id: str, name: str, token: str) -> dict:
    url = f"https://discord.com/api/v10/channels/{thread_id}"
    payload = json.dumps({"name": name[:100]})  # Discord caps at 100 chars
    cmd = [
        "curl", "-s", "--retry", "3", "--retry-delay", "5",
        "--retry-connrefused", "--connect-timeout", "10",
        "-X", "PATCH",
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


def fetch_channel(thread_id: str, token: str) -> dict:
    """Read the channel back so a rename can be verified at the real asset."""
    url = f"https://discord.com/api/v10/channels/{thread_id}"
    cmd = [
        "curl", "-s", "--retry", "3", "--retry-delay", "5",
        "--retry-connrefused", "--connect-timeout", "10",
        "--config", "-",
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


def main() -> int:
    p = argparse.ArgumentParser(description="Rename an existing Discord thread")
    p.add_argument("--thread-id", required=True, help="Thread (channel) id to rename")
    p.add_argument("--name", required=False, help="New thread name (max 100 chars)")
    p.add_argument("--show", action="store_true",
                   help="Read the thread back without renaming (verification only)")
    args = p.parse_args()

    token = load_token()
    if args.show:
        result = fetch_channel(args.thread_id, token)
    else:
        if not args.name:
            p.error("--name is required unless --show is passed")
        rename_thread(args.thread_id, args.name, token)
        # Verify at the real asset: read the channel back, do not trust the write response.
        result = fetch_channel(args.thread_id, token)
    print(json.dumps({
        "id": result["id"],
        "name": result["name"],
        "parent_id": result.get("parent_id"),
        "type": result.get("type"),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
