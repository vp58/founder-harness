#!/usr/bin/env python3
"""Restore a site-b blog post from a backup bundle.

Reads the JSON restore payload, sends an update_ai_post_draft via the MCP HTTP
endpoint, then re-publishes. Retries publish up to 3 times. Never leaves the
post in an inconsistent draft state silently.

Usage:
  python3 restore_live_post.py --backup-json /path/to/<date>_<slug>.restore.json
  python3 restore_live_post.py --post-id <post_id>  # auto-find latest backup
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from site_b_auth import get_secret

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
MCP_URL = "https://wp-mcp.site-b.example/mcp"
BACKUP_DIR = VAULT / "Efforts/site-b/Marketing/Blog Refresh Backups"


def mcp_session(user: str, password: str) -> tuple[str, dict]:
    """Initialize MCP session, return session id and shared headers."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "X-WP-Username": user,
        "X-WP-App-Password": password,
    }
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                   "clientInfo": {"name": "site-b-restore", "version": "1.0"}}
    }).encode()
    req = urllib.request.Request(MCP_URL, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=90) as r:
        sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id") or str(uuid.uuid4())
        _ = r.read()
    headers["Mcp-Session-Id"] = sid
    return sid, headers


def mcp_call(headers: dict, tool: str, arguments: dict, req_id: int = 99) -> dict:
    body = json.dumps({
        "jsonrpc": "2.0", "id": req_id, "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }).encode()
    req = urllib.request.Request(MCP_URL, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=90) as r:
        raw = r.read().decode()
    # SSE format: "event: message\ndata: <json>\n\n"
    for line in raw.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    return json.loads(raw)


def find_latest_backup(post_id: int) -> Path:
    candidates = sorted(BACKUP_DIR.glob("*.restore.json"))
    matches = [p for p in candidates if json.loads(p.read_text()).get("id") == post_id]
    if not matches:
        raise SystemExit(f"No backup found for post {post_id} under {BACKUP_DIR}")
    return matches[-1]  # latest by name (ISO date prefix)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-json", type=Path)
    ap.add_argument("--post-id", type=int)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not args.backup_json and not args.post_id:
        raise SystemExit("--backup-json or --post-id required")

    backup_path = args.backup_json or find_latest_backup(args.post_id)
    print(f"restoring from: {backup_path}")
    payload = json.loads(backup_path.read_text())
    post_id = payload.get("id") or args.post_id
    if not post_id:
        raise SystemExit("backup missing post id")
    payload["id"] = post_id  # ensure present for update

    if args.dry_run:
        print("DRY RUN. Would send:")
        print(json.dumps(payload, indent=2)[:1000])
        return 0

    user = get_secret("site-b-wp-username")
    password = get_secret("site-b-wp-app-password")
    sid, headers = mcp_session(user, password)
    print(f"session: {sid[:24]}...")

    # 1. Validate
    val = mcp_call(headers, "validate_ai_post_payload",
                   {"operation": "update", "payload": payload}, req_id=10)
    sc = val.get("result", {}).get("structuredContent", {})
    if not sc.get("success"):
        print("VALIDATE FAILED:", json.dumps(val, indent=2)[:600])
        return 1

    # 2. Update draft (this sets the content back to the backup)
    upd = mcp_call(headers, "update_ai_post_draft", payload, req_id=11)
    sc = upd.get("result", {}).get("structuredContent", {})
    if not sc.get("success"):
        print("UPDATE FAILED:", json.dumps(upd, indent=2)[:600])
        return 1
    print(f"draft updated for post {post_id}")

    # 3. Publish, retry up to 3 times
    last_err = None
    for attempt in range(3):
        try:
            pub = mcp_call(headers, "publish_ai_post",
                           {"id": post_id, "requested_by": "site-b-blog-refresh-restore",
                            "source": "site-b-blog-refresh-tripwire"}, req_id=12 + attempt)
            sc = pub.get("result", {}).get("structuredContent", {})
            if sc.get("success"):
                print(f"published on attempt {attempt + 1}")
                break
            last_err = sc
        except Exception as e:
            last_err = str(e)
        time.sleep(2 ** attempt)
    else:
        print("PUBLISH FAILED after 3 attempts:", last_err)
        print("Post is in DRAFT state. Manual intervention required.")
        return 2

    print(f"RESTORE_COMPLETE: post {post_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
