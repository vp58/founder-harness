#!/usr/bin/env python3
"""Generic direct-HTTPS caller for the YourCompany WordPress BOFU MCP server.

Calls https://wp-mcp.company.example/mcp via JSON-RPC + SSE, the same transport
as set_bofu_featured_media.py. WP creds come from Keychain (yourco-wp-username,
yourco-wp-app-password). This is the canonical path for BOFU hub/child create,
read, list, validate, and publish operations. Never use Claude mcp__ wrappers
or the thin /wp-json/yourco/v1/ REST endpoint for these.

Usage:
    bofu_mcp_call.py <tool_name> '<json-args>'
    echo '<json-args>' | bofu_mcp_call.py <tool_name> -

Examples:
    bofu_mcp_call.py get_ai_bofu_schema '{}'
    bofu_mcp_call.py list_ai_bofu_hubs '{"slug":"compliance-software","status":"publish","per_page":5}'
    bofu_mcp_call.py list_ai_bofu_children '{"id":12345,"status":"publish","per_page":100}'
    bofu_mcp_call.py get_ai_bofu '{"id":12345}'

Prints the parsed JSON payload returned by the tool (or {"raw": "..."} when the
server returns a non-JSON preamble) to stdout.

Exit:
    0 = call succeeded
    2 = call failed
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import requests

SERVICE_URL = "https://wp-mcp.company.example/mcp"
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
        )
        value = result.stdout.strip()
        if value:
            return value
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    raise RuntimeError(f"Secret {name} not available")


def call_tool(tool_name: str, arguments: dict[str, Any], headers: dict[str, str]) -> Any:
    resp = requests.post(
        SERVICE_URL,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        },
        timeout=180,
    )
    resp.raise_for_status()

    for line in resp.text.split("\n"):
        line = line.strip()
        if line.startswith("data: "):
            data = json.loads(line[6:])
            if "result" in data:
                content = data["result"].get("content", [])
                for item in content:
                    if item.get("type") == "text":
                        text = item["text"]
                        start = text.find("{")
                        start_arr = text.find("[")
                        # Prefer whichever JSON delimiter appears first
                        if start_arr != -1 and (start == -1 or start_arr < start):
                            start = start_arr
                        if start < 0:
                            return {"raw": text}
                        try:
                            return json.loads(text[start:])
                        except json.JSONDecodeError:
                            return {"raw": text}
                # No text content; return the raw result
                return data["result"]
            if "error" in data:
                raise RuntimeError(f"MCP error: {data['error']}")
    raise RuntimeError(f"No payload in MCP response. Raw: {resp.text[:500]}")


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: bofu_mcp_call.py <tool_name> '<json-args>'", file=sys.stderr)
        return 2
    tool_name = sys.argv[1]
    args_raw = sys.argv[2]
    if args_raw == "-":
        args_raw = sys.stdin.read()
    try:
        arguments = json.loads(args_raw) if args_raw.strip() else {}
    except json.JSONDecodeError as exc:
        print(f"ERROR: bad json args: {exc}", file=sys.stderr)
        return 2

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

    try:
        payload = call_tool(tool_name, arguments, headers)
    except Exception as exc:
        print(f"ERROR: MCP call failed: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
