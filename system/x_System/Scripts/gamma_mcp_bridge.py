#!/usr/bin/env python3
"""Stdio MCP bridge to Gamma's official hosted MCP server (https://mcp.gamma.app/mcp).

Shared launcher for Claude Code and Codex CLI (cross-agent integration parity).
Both clients run `mcp-stdio-server.sh gamma`, which execs this file.

- The Gamma API key is read at startup from Keychain via get-secret.sh
  (harness-secret / gamma-api-key-person_glr).
  It is never written to config, env files, logs or stdout.
- A missing or unreadable key fails fast (exit 75) with no prompt.
- Gamma's Cloudflare front blocks default library user agents (error 1010),
  so an explicit User-Agent is sent.
- Gamma's MCP OAuth (Dynamic Client Registration) rejects localhost redirect
  URIs, so CLI clients cannot use OAuth directly; the X-API-KEY header is the
  supported CLI path. API keys require a Gamma Pro, Ultra, Teams or Business plan.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request

GET_SECRET = (_HARNESS + "/x_System/Scripts/get-secret.sh")
SECRET_NAME = "gamma-api-key-person_glr"
URL = "https://mcp.gamma.app/mcp"
UA = "harness-gamma-mcp-bridge/1.0"

_out_lock = threading.Lock()
_sid_lock = threading.Lock()
_session_id = None


def log(msg):
    sys.stderr.write(f"[gamma-mcp-bridge] {msg}\n")
    sys.stderr.flush()


def read_key():
    try:
        r = subprocess.run(["/bin/bash", GET_SECRET, SECRET_NAME], capture_output=True, text=True,
                           timeout=20, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None
    key = r.stdout.strip()
    return key if r.returncode == 0 and key.startswith("sk-gamma-") else None


def emit(obj):
    with _out_lock:
        sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
        sys.stdout.flush()


def error_reply(msg_id, text):
    if msg_id is not None:
        emit({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": text}})


def forward(line, key):
    global _session_id
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        return
    msg_id = msg.get("id") if isinstance(msg, dict) else None
    headers = {"X-API-KEY": key, "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream", "User-Agent": UA}
    with _sid_lock:
        if _session_id:
            headers["Mcp-Session-Id"] = _session_id
    if isinstance(msg, dict) and msg.get("method") != "initialize":
        headers["MCP-Protocol-Version"] = "2025-06-18"
    req = urllib.request.Request(URL, data=line.encode(), method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            sid = r.headers.get("Mcp-Session-Id")
            if sid:
                with _sid_lock:
                    _session_id = sid
            ctype = r.headers.get("Content-Type", "")
            if r.status == 202:
                return
            if "text/event-stream" in ctype:
                data = []
                for raw in r:
                    s = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if s.startswith("data:"):
                        data.append(s[5:].lstrip())
                    elif s == "" and data:
                        emit(json.loads("\n".join(data)))
                        data = []
                if data:
                    emit(json.loads("\n".join(data)))
            else:
                body = r.read().decode("utf-8", "replace").strip()
                if body:
                    emit(json.loads(body))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        log(f"HTTP {e.code}: {detail}")
        error_reply(msg_id, f"Gamma MCP HTTP {e.code}: {detail}")
    except Exception as e:  # network errors must not kill the bridge
        log(f"request failed: {type(e).__name__}: {e}")
        error_reply(msg_id, f"Gamma MCP request failed: {type(e).__name__}")


def main():
    key = read_key()
    if not key:
        log(f"credential {SECRET_NAME} unavailable; refusing to start (no prompt attempted)")
        return 75
    threads = []
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        t = threading.Thread(target=forward, args=(line, key), daemon=True)
        t.start()
        threads.append(t)
        # initialize must finish first so later calls carry the session id
        if '"initialize"' in line:
            t.join()
    for t in threads:
        t.join(timeout=600)
    return 0


if __name__ == "__main__":
    sys.exit(main())
