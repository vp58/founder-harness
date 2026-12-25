#!/usr/bin/env python3
"""Harness Higgsfield bridge: one vault-owned connection for every agent.

Why this exists: we want a single shared connection that is
accessible across all agents, whether Claude, Codex, Grok, Gemini, or
a local model, so every runtime works uniformly. Per-client vendor OAuth (one sign-in per
Claude profile, one for Codex, none for Grok, Gemini or local models) is not used
for Higgsfield. This bridge holds ONE Higgsfield sign-in in Keychain and exposes
it three ways, all on this computer:

  serve-stdio   standard MCP over stdio. Any MCP client launches
                `mcp-stdio-server.sh higgsfield` (Claude Code, Codex, Grok,
                Antigravity/Gemini, Cursor agent, LM Studio local models).
  serve-http    standard MCP streamable HTTP on 127.0.0.1 only, for clients that
                speak HTTP but cannot spawn a process. Loopback only because the
                worker host must never reach this computer (machine administration boundary).
  status/tools/call
                plain CLI with JSON output for any agent or script that has a
                shell but no MCP support (cron scripts, Discord workers, YourProduct
                jobs, a bare local model with a shell tool).

Upstream is Higgsfield's official hosted MCP (https://mcp.higgsfield.ai/mcp), so
every official tool (models, cost, generate, jobs, Soul ID, Marketing Studio,
account and credits) is available with no re-implementation, billed to the
signed-in Higgsfield plan (you@company.example), not a separate API balance.

Credentials:
- One Keychain item, harness-secret / higgsfield-oauth-bundle (login keychain,
  named exception in keychain_login_write.py, keychain_read_login.py and
  get-secret.sh). JSON: client_id, redirect_uri, access_token, refresh_token,
  expires_at. Higgsfield rotates the refresh token, so refresh writes back
  under a file lock. Values never go to argv, env, stdout, logs or disk.
- Missing or unreadable credential: bounded failure (exit 75), no prompt.
- `login` is the ONLY interactive step. It is attended setup started at
  Owner's request: it prints one sign-in URL (and writes it to --url-file),
  the attending agent opens it in ONE new Chrome tab on this computer, and the
  redirect lands on 127.0.0.1 on this computer only. Never run it from a cron,
  worker loop or retry.

Paid work: every generate call spends Higgsfield credits. Agents follow
marketing/create/video/_contracts/paid-generation-preflight.md (cost first,
under the cap, Owner's explicit OK) before calling a generate tool.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import argparse
import base64
import fcntl
import hashlib
import http.server
import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

VAULT = os.environ.get("THE_SYSTEM_VAULT_ROOT", _HARNESS)
GET_SECRET = f"{VAULT}/x_System/Scripts/get-secret.sh"
LOGIN_WRITER = f"{VAULT}/x_System/Scripts/keychain_login_write.py"
SECRET_NAME = "higgsfield-oauth-bundle"
UPSTREAM = "https://mcp.higgsfield.ai/mcp"
AUTH_BASE = "https://mcp.higgsfield.ai/oauth2"
SCOPE = "openid email offline_access"
UA = "harness-higgsfield-bridge/1.0"
PROTOCOL = "2025-06-18"
LOGIN_HOST = "127.0.0.1"  # loopback only: the sign-in is finished in a local browser
LOGIN_PORT = 8765
HTTP_PORT = 8766
STATE_DIR = os.path.expanduser("~/.local/state/harness")
LOCK_PATH = os.path.join(STATE_DIR, "higgsfield-bridge.lock")
REFRESH_MARGIN = 120


def log(msg):
    sys.stderr.write(f"[{SECRET_NAME.split('-')[0]}-bridge] {msg}\n")
    sys.stderr.flush()


class Unavailable(Exception):
    """Fixed reason text only; never carries credential values."""


# ---------------------------------------------------------------- credentials

def _keychain_env():
    return {"HOME": os.path.expanduser("~"), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "THE_SYSTEM_SECRET_FORCE_NONINTERACTIVE": "1",
            "THE_SYSTEM_SECRET_ALLOW_OP_FALLBACK": "0",
            "THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK": "1"}


def read_bundle():
    try:
        r = subprocess.run(["/bin/bash", GET_SECRET, SECRET_NAME], capture_output=True,
                           timeout=20, stdin=subprocess.DEVNULL, env=_keychain_env())
    except subprocess.TimeoutExpired:
        raise Unavailable("keychain read timed out")
    if r.returncode != 0 or not r.stdout.strip():
        raise Unavailable(f"not signed in ({SECRET_NAME} unavailable)")
    try:
        bundle = json.loads(r.stdout.decode())
    except ValueError:
        raise Unavailable("stored bundle unreadable")
    if not bundle.get("refresh_token") or not bundle.get("client_id"):
        raise Unavailable("stored bundle incomplete")
    return bundle


def write_bundle(bundle):
    raw = json.dumps(bundle, separators=(",", ":")).encode()
    # /usr/bin/python3 -I -S: the same binary get-secret.sh reads with, so the item ACL matches.
    r = subprocess.run(["/usr/bin/python3", "-I", "-S", LOGIN_WRITER, SECRET_NAME], input=raw,
                       capture_output=True, timeout=20, env=_keychain_env())
    if r.returncode != 0:
        raise Unavailable("keychain write failed: " + r.stderr.decode(errors="replace").strip()[:200])
    if read_bundle().get("refresh_token") != bundle["refresh_token"]:
        raise Unavailable("keychain readback mismatch")


def _post_form(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded",
                                          "Accept": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            err = json.loads(body).get("error", "")
        except ValueError:
            err = ""
        raise Unavailable(f"token endpoint HTTP {e.code} {err}".strip())


def _apply_tokens(bundle, tok):
    bundle["access_token"] = tok["access_token"]
    if tok.get("refresh_token"):
        bundle["refresh_token"] = tok["refresh_token"]
    bundle["expires_at"] = int(time.time()) + int(tok.get("expires_in", 3600))
    bundle["refreshed_at"] = int(time.time())
    return bundle


def access_token(force=False):
    """Return a fresh access token, refreshing under a lock (rotation-safe)."""
    bundle = read_bundle()
    if not force and bundle.get("access_token") and bundle.get("expires_at", 0) > time.time() + REFRESH_MARGIN:
        return bundle["access_token"]
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOCK_PATH, "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        bundle = read_bundle()  # another process may have refreshed meanwhile
        if not force and bundle.get("access_token") and bundle.get("expires_at", 0) > time.time() + REFRESH_MARGIN:
            return bundle["access_token"]
        if force and bundle.get("refreshed_at", 0) > time.time() - 30 and bundle.get("access_token"):
            return bundle["access_token"]
        tok = _post_form(f"{AUTH_BASE}/token", {"grant_type": "refresh_token",
                                                "refresh_token": bundle["refresh_token"],
                                                "client_id": bundle["client_id"]})
        write_bundle(_apply_tokens(bundle, tok))
        return bundle["access_token"]


# ---------------------------------------------------------------- upstream MCP

class Upstream:
    """One upstream MCP session. Thread-safe; retries once on 401 after refresh."""

    def __init__(self):
        self.session_id = None
        self.lock = threading.Lock()

    def post(self, payload_bytes, is_initialize, _retry=True):
        token = access_token()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream", "User-Agent": UA}
        with self.lock:
            if self.session_id:
                headers["Mcp-Session-Id"] = self.session_id
        if not is_initialize:
            headers["MCP-Protocol-Version"] = PROTOCOL
        req = urllib.request.Request(UPSTREAM, data=payload_bytes, method="POST", headers=headers)
        try:
            r = urllib.request.urlopen(req, timeout=900)
        except urllib.error.HTTPError as e:
            if e.code == 401 and _retry:
                access_token(force=True)
                return self.post(payload_bytes, is_initialize, _retry=False)
            raise
        sid = r.headers.get("Mcp-Session-Id")
        if sid:
            with self.lock:
                self.session_id = sid
        return r

    def messages(self, payload_bytes, is_initialize):
        """Yield JSON-RPC messages from a JSON or SSE response."""
        r = self.post(payload_bytes, is_initialize)
        with r:
            if r.status == 202:
                return
            ctype = r.headers.get("Content-Type", "")
            if "text/event-stream" in ctype:
                data = []
                for raw in r:
                    s = raw.decode("utf-8", "replace").rstrip("\r\n")
                    if s.startswith("data:"):
                        data.append(s[5:].lstrip())
                    elif s == "" and data:
                        yield json.loads("\n".join(data))
                        data = []
                if data:
                    yield json.loads("\n".join(data))
            else:
                body = r.read().decode("utf-8", "replace").strip()
                if body:
                    yield json.loads(body)


def _err(msg_id, text):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": text}}


def _describe(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"Higgsfield MCP HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}"
    if isinstance(exc, Unavailable):
        return f"Higgsfield bridge: {exc}. Sign-in: python3 {VAULT}/x_System/Scripts/higgsfield_bridge.py login (attended, Owner)"
    return f"Higgsfield bridge request failed: {type(exc).__name__}"


# ---------------------------------------------------------------- stdio server

def serve_stdio():
    up = Upstream()
    out_lock = threading.Lock()

    def emit(obj):
        with out_lock:
            sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    def handle(line):
        try:
            msg = json.loads(line)
        except ValueError:
            return
        msg_id = msg.get("id") if isinstance(msg, dict) else None
        is_init = isinstance(msg, dict) and msg.get("method") == "initialize"
        try:
            for m in up.messages(line.encode(), is_init):
                emit(m)
        except Exception as e:  # never kill the bridge on one failed call
            log(_describe(e))
            if msg_id is not None:
                emit(_err(msg_id, _describe(e)))

    threads = []
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        t = threading.Thread(target=handle, args=(line,), daemon=True)
        t.start()
        threads.append(t)
        if '"initialize"' in line:
            t.join()  # later calls must carry the session id
    for t in threads:
        t.join(timeout=900)
    return 0


# ---------------------------------------------------------------- HTTP server

class _Threaded(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def serve_http(port):
    sessions = {}
    sessions_lock = threading.Lock()
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            log("http " + fmt % args)

        def _reply(self, code, obj=None, sid=None):
            body = json.dumps(obj).encode() if obj is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if sid:
                self.send_header("Mcp-Session-Id", sid)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            # Loopback only, and refuse browser-originated requests (DNS
            # rebinding and cross-site requests could otherwise spend credits).
            if self.headers.get("Host") not in allowed_hosts or self.headers.get("Origin"):
                return self._reply(403, {"error": "forbidden"})
            if self.path.rstrip("/") != "/mcp":
                return self._reply(404, {"error": "not found"})
            raw = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
            try:
                msg = json.loads(raw)
            except ValueError:
                return self._reply(400, {"error": "invalid json"})
            is_init = isinstance(msg, dict) and msg.get("method") == "initialize"
            sid = self.headers.get("Mcp-Session-Id")
            with sessions_lock:
                if is_init:
                    sid = secrets.token_hex(16)
                    sessions[sid] = Upstream()
                up = sessions.get(sid)
            if up is None:
                return self._reply(404, {"error": "unknown session; send initialize first"})
            msg_id = msg.get("id") if isinstance(msg, dict) else None
            try:
                out = list(up.messages(raw, is_init))
            except Exception as e:
                log(_describe(e))
                return self._reply(200, _err(msg_id, _describe(e)), sid)
            if not out:
                return self._reply(202, None, sid)
            return self._reply(200, out[0] if len(out) == 1 else out, sid)

        def do_DELETE(self):
            with sessions_lock:
                sessions.pop(self.headers.get("Mcp-Session-Id"), None)
            self._reply(200, {})

    srv = _Threaded(("127.0.0.1", port), H)
    log(f"MCP streamable HTTP on http://127.0.0.1:{port}/mcp (loopback only)")
    srv.serve_forever()


# ---------------------------------------------------------------- CLI client

def _rpc(up, method, params=None, msg_id=1):
    body = json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}}).encode()
    for m in up.messages(body, method == "initialize"):
        if m.get("id") == msg_id:
            if "error" in m:
                raise RuntimeError(json.dumps(m["error"]))
            return m.get("result")
    return None


def _session():
    up = Upstream()
    _rpc(up, "initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                            "clientInfo": {"name": "harness-higgsfield-cli", "version": "1.0"}})
    note = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode()
    list(up.messages(note, False))
    return up


def cmd_tools(_args):
    up = _session()
    res = _rpc(up, "tools/list", {}, 2) or {}
    print(json.dumps([{"name": t["name"], "description": (t.get("description") or "")[:200]}
                      for t in res.get("tools", [])], indent=2))
    return 0


def cmd_call(args):
    up = _session()
    params = json.loads(args.json) if args.json else {}
    res = _rpc(up, "tools/call", {"name": args.tool, "arguments": params}, 2)
    print(json.dumps(res, indent=2))
    return 0


def cmd_status(_args):
    try:
        bundle = read_bundle()
    except Unavailable as e:
        print(json.dumps({"signed_in": False, "reason": str(e)}))
        return 75
    up = _session()
    tools = [t["name"] for t in ((_rpc(up, "tools/list", {}, 2) or {}).get("tools", []))]
    out = {"signed_in": True, "tool_count": len(tools),
           "token_expires_in_s": int(bundle.get("expires_at", 0) - time.time())}
    # Free read only: Higgsfield's read-only `balance` tool (credits and plan). Never a generate,
    # purchase or widget tool.
    acct = "balance" if "balance" in tools else None
    if acct:
        out["free_read_tool"] = acct
        out["free_read"] = _rpc(up, "tools/call", {"name": acct, "arguments": {}}, 3)
    print(json.dumps(out, indent=2))
    return 0


# ---------------------------------------------------------------- attended login

def cmd_login(args):
    redirect_uri = f"http://{LOGIN_HOST}:{LOGIN_PORT}/callback"
    reg = json.dumps({"client_name": "Harness Higgsfield Bridge", "redirect_uris": [redirect_uri],
                      "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                      "token_endpoint_auth_method": "none", "scope": SCOPE}).encode()
    req = urllib.request.Request(f"{AUTH_BASE}/register", data=reg, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        client_id = json.loads(r.read().decode())["client_id"]
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    url = f"{AUTH_BASE}/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "scope": SCOPE,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "resource": UPSTREAM})
    if args.url_file:
        with open(args.url_file, "w") as f:
            f.write(url + "\n")
    print(f"Open this in Chrome and sign in to Higgsfield as you@company.example:\n{url}", flush=True)

    result = {}
    done = threading.Event()

    class CB(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            ok = q.get("state", [""])[0] == state and "code" in q
            if ok:
                result["code"] = q["code"][0]
            else:
                result["error"] = q.get("error", ["state mismatch"])[0]
            msg = ("Higgsfield is connected for every Harness agent. You can close this tab."
                   if ok else "Higgsfield sign-in failed. Ask the agent for a new link.")
            body = f"<html><body style='font-family:sans-serif;padding:40px'><h2>{msg}</h2></body></html>".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            done.set()

    srv = http.server.HTTPServer((LOGIN_HOST, LOGIN_PORT), CB)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if not done.wait(args.timeout):
        srv.shutdown()
        log("sign-in window expired; no credential stored")
        return 2
    srv.shutdown()
    if "code" not in result:
        log(f"sign-in failed: {result.get('error')}")
        return 1
    tok = _post_form(f"{AUTH_BASE}/token", {"grant_type": "authorization_code", "code": result["code"],
                                            "redirect_uri": redirect_uri, "client_id": client_id,
                                            "code_verifier": verifier})
    if not tok.get("refresh_token"):
        log("token response had no refresh token; not stored")
        return 1
    bundle = _apply_tokens({"client_id": client_id, "redirect_uri": redirect_uri,
                            "created_at": int(time.time())}, tok)
    write_bundle(bundle)
    log("signed in; credential stored in Keychain (higgsfield-oauth-bundle)")
    return 0


def main():
    p = argparse.ArgumentParser(description="Harness Higgsfield bridge (MCP stdio, MCP HTTP, CLI)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve-stdio")
    h = sub.add_parser("serve-http")
    h.add_argument("--port", type=int, default=HTTP_PORT)
    sub.add_parser("status")
    sub.add_parser("tools")
    c = sub.add_parser("call")
    c.add_argument("tool")
    c.add_argument("--json", help="tool arguments as a JSON object")
    lg = sub.add_parser("login")
    lg.add_argument("--timeout", type=int, default=1800)
    lg.add_argument("--url-file")
    a = p.parse_args()
    try:
        if a.cmd == "serve-stdio":
            return serve_stdio()
        if a.cmd == "serve-http":
            return serve_http(a.port)
        return {"status": cmd_status, "tools": cmd_tools, "call": cmd_call, "login": cmd_login}[a.cmd](a)
    except Unavailable as e:
        log(_describe(e))
        return 75


if __name__ == "__main__":
    sys.exit(main())
