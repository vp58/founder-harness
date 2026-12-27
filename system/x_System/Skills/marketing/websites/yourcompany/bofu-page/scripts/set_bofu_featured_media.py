#!/usr/bin/env python3
"""Set featured_media on a BOFU child via the YourCompany WordPress MCP server.

Calls https://your-service.onrender.com/mcp directly via HTTPS (JSON-RPC + SSE),
the same transport pattern used by generate_hero_bofu.py. The MCP server
performs a wp_update_post() under the hood, which fires save_post and
triggers WP Rocket and Cloudflare cache invalidation. The thinner
/wp-json/yourco/v1/ai-bofus/<id> REST endpoint does NOT fire save_post and
must not be used for image updates.

Usage:
    set_bofu_featured_media.py --post-id 12345 --featured-media-url <url>
    set_bofu_featured_media.py --post-id 12345 --featured-media-id 12345

The featured_media argument accepts either a remote URL (the MCP sideloads
it into the WP media library) or a numeric attachment id.

Exit:
    0 = update applied; cache purge fired by save_post
    2 = MCP call failed
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import requests

SERVICE_URL = "https://your-service.onrender.com/mcp"
SECRET_SCRIPT = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")
WP_USERNAME_SECRET = "yourco-wp-username"
WP_APP_PASSWORD_SECRET = "yourco-wp-app-password"


def get_secret(name: str) -> str:
    env = dict(os.environ)
    env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "0"
    try:
        result = subprocess.run(
            [str(SECRET_SCRIPT), name],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        value = result.stdout.strip()
        if value:
            return value
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    raise RuntimeError(f"Secret {name} not available")


def call_update_ai_bofu_draft(
    post_id: int,
    featured_media: object,
    hub_slug: str,
    headers: dict[str, str],
) -> dict[str, Any]:
    args: dict[str, Any] = {
        "id": post_id,
        "featured_media": featured_media,
    }
    if hub_slug:
        args["hub_slug"] = hub_slug
    resp = requests.post(
        SERVICE_URL,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "update_ai_bofu_draft",
                "arguments": args,
            },
        },
        timeout=120,
    )
    resp.raise_for_status()

    for line in resp.text.split("\n"):
        if line.startswith("data: "):
            data = json.loads(line[6:])
            if "result" in data:
                content = data["result"].get("content", [])
                for item in content:
                    if item.get("type") == "text":
                        text = item["text"]
                        # Server wraps the JSON in a human-readable preamble
                        # like "BOFU updated successfully.\n\n{...}". Extract
                        # the JSON object starting at the first '{'.
                        start = text.find("{")
                        if start < 0:
                            return {"raw": text}
                        return json.loads(text[start:])
            if "error" in data:
                raise RuntimeError(f"MCP error: {data['error']}")

    raise RuntimeError("No payload in MCP response")


def main() -> int:
    parser = argparse.ArgumentParser(description="Set BOFU featured_media via YourCompany WP MCP")
    parser.add_argument("--post-id", type=int, required=True)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--featured-media-url", help="Remote URL to sideload into WP")
    g.add_argument("--featured-media-id", type=int, help="Existing WP attachment id")
    parser.add_argument(
        "--hub-slug",
        default=None,
        help=(
            "Optional hub slug. Only pass this when you intend to (re)assign the "
            "child's parent hub. If omitted, the child's existing hub assignment "
            "is preserved. Do NOT default this to any value; defaulting silently "
            "re-parents every child the script touches, which has happened in "
            "the past (children mis-parented under sop-software when they were "
            "supposed to live under their own auto-created hub)."
        ),
    )
    args = parser.parse_args()

    try:
        username = get_secret(WP_USERNAME_SECRET)
        app_password = get_secret(WP_APP_PASSWORD_SECRET)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "X-WP-Username": username,
        "X-WP-App-Password": app_password,
    }

    featured_media: object = (
        args.featured_media_url
        if args.featured_media_url
        else args.featured_media_id
    )

    try:
        result = call_update_ai_bofu_draft(
            post_id=args.post_id,
            featured_media=featured_media,
            hub_slug=args.hub_slug,
            headers=headers,
        )
    except Exception as exc:
        print(f"ERROR: MCP call failed: {exc}", file=sys.stderr)
        return 2

    summary = result.get("normalized_summary") or result.get("result") or {}
    print(
        json.dumps(
            {
                "ok": True,
                "post_id": summary.get("id") or args.post_id,
                "featured_media": summary.get("featured_media"),
                "permalink": summary.get("permalink"),
                "edit_link": summary.get("edit_link"),
                "note": "MCP call fires save_post; WP Rocket and Cloudflare purge hooks should run",
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
