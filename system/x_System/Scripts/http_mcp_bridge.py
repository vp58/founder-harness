#!/usr/bin/env python3
"""Generic stdio bridge to a hosted HTTP MCP server, with its bearer token read from Keychain at startup.

Design rationale: avoid exporting MCP credentials
from shell startup to avoid Keychain reads during initialization. HTTP MCP entries that
use "Authorization: Bearer ${VAR}" headers can send empty tokens when the variable is unset.
This bridge follows the gamma_mcp_bridge.py pattern instead: the launcher resolves its own credential through
get-secret.sh (noninteractive, System-only, no prompt, never printed or written to disk) and forwards stdio
JSON-RPC to the hosted endpoint.

usage: http_mcp_bridge.py <server>   (server is a key in SERVERS)
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import base64
import json
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

GET_SECRET = (_HARNESS + "/x_System/Scripts/get-secret.sh")
SERVERS = {
    "yourproduct": ("https://product.example/mcp/platform", "yourproduct-mcp-key"),
    "n8n": ("https://your-github-user.app.n8n.cloud/mcp-server/http", "n8n-mcp-bearer-token"),  # personal instance only
    # Keep company workflows on the company n8n instance and personal workflows on the personal instance.
    "n8n-ps": ("https://yourcompany.app.n8n.cloud/mcp-server/http", "n8n-yourcompany-mcp-bearer-token"),
    "yourco-illustrations": ("https://your-service.onrender.com/mcp", "yourco-illustrations-mcp-token"),
    # The WordPress MCP uses application-password headers instead of bearer authentication.
    # Avoid storing duplicate passwords in configuration files. Use the same Keychain
    # entry across authorized clients and limit the MCP to content tools.
    "yourco-wordpress": ("https://your-service.onrender.com/mcp", "yourco-wp-app-password",
                     {"X-WP-Username": "owner", "X-WP-App-Password": "{key}"}),
    # Resolve the second site's application password from its own Keychain entry.
    "site-b-wordpress": ("https://wordpress-mcp.site-b.example/mcp", "site-b-wp-app-password",
                     {"X-WP-Username": "owner", "X-WP-App-Password": "{key}"}),
}
NAME = sys.argv[1] if len(sys.argv) > 1 else ""
_ENTRY = SERVERS.get(NAME, ("", ""))
URL, SECRET_NAME = _ENTRY[0], _ENTRY[1]
AUTH_HEADERS = _ENTRY[2] if len(_ENTRY) > 2 else {"Authorization": "Bearer {key}"}
UA = f"harness-{NAME}-mcp-bridge/1.0"

# Content-only scope guard: restrict WordPress operations independently of the underlying
# credential's permissions. Allow only explicitly granted content edits. Only content tools pass;
# any other tool (site-level: themes, plugins, settings, redirects, users, help centre, or anything new the
# hosted MCP adds) is hidden from tools/list and refused on tools/call. Deletes stay behind the live-page hook.
CONTENT_ONLY = {"yourco-wordpress", "site-b-wordpress"}
LOCAL_CONTENT_TOOLS = {
    "yourco-wordpress": [
        {
            "name": "update_ai_post_metadata",
            "description": (
                "Update only the author and/or publication timestamps on a YourCompany "
                "WordPress post. This content-only bridge tool never changes status, slug, "
                "visibility, users, roles, settings, themes, plugins, or redirects."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "minimum": 1},
                    "author": {"type": "integer", "minimum": 1},
                    "date": {"type": "string", "minLength": 19},
                    "date_gmt": {"type": "string", "minLength": 19},
                },
                "required": ["id"],
                "additionalProperties": False,
                "anyOf": [
                    {"required": ["author"]},
                    {"required": ["date"]},
                    {"required": ["date_gmt"]},
                ],
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
        },
        {
            "name": "update_ai_media_description",
            "description": (
                "Update only the WordPress description field on a YourCompany media "
                "attachment, for embedded image provenance sidecars."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "minimum": 1},
                    "description": {"type": "string"},
                },
                "required": ["id", "description"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True},
        },
        {
            "name": "trash_ai_post_draft",
            "description": (
                "Move a YourCompany WordPress post to trash only when its current status "
                "is draft. Refuses published, pending, private, future, or already-trashed posts."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {"id": {"type": "integer", "minimum": 1}},
                "required": ["id"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
        },
        {
            "name": "delete_ai_orphan_media",
            "description": (
                "Permanently delete a YourCompany media upload only when it is unattached "
                "and its filename begins with the caller-supplied expected prefix."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "minimum": 1},
                    "expected_filename_prefix": {"type": "string", "minLength": 4},
                },
                "required": ["id", "expected_filename_prefix"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
        },
    ]
}
# Read-only fallback: when the hosted server is unavailable, use the site's authorized
# content API for supported look-ups. The bridge answers these requests from the
# site's own content endpoints instead. LOOK-UPS ONLY: saving keeps its reviewed route (site-b/SKILL.md).
_ID = {"id": {"type": "integer", "minimum": 1}}
DIRECT_READS = {
    "search_ai_content": ("ai-search", "Search site-b posts and pages by title.",
                          {"query": {"type": "string"}, "type": {"type": "string", "description": "post, page or both"},
                           "status": {"type": "string"}, "per_page": {"type": "integer"}, "page": {"type": "integer"}}, ["query"]),
    "get_ai_post_draft": ("ai-posts/{id}", "Read one site-b post, live or draft.", _ID, ["id"]),
    "get_ai_page_draft": ("ai-pages/{id}", "Read one site-b page, live or draft.", _ID, ["id"]),
    "get_ai_post_schema": ("ai-posts/schema", "The fields a site-b post accepts.", {}, []),
    "get_ai_page_schema": ("ai-pages/schema", "The fields a site-b page accepts.", {}, []),
    "list_categories": ("ai-categories", "List site-b categories.", {}, []),
    "list_tags": ("ai-tags", "List site-b tags.", {}, []),
}
_direct = False


def direct_reply(msg, key):
    """Answer one message from the site-b site itself. Only GET requests ever leave this function."""
    msg_id, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if msg_id is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "site-b-wordpress-direct", "version": "1.0"},
                  "instructions": "Read-only access through the site's content API while the hosted server is unavailable. "
                                  "To save, follow site-b/SKILL.md (save_site_b_post.py)."}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d, "annotations": {"readOnlyHint": True},
                             "inputSchema": {"type": "object", "properties": p, "required": r}}
                            for n, (_, d, p, r) in DIRECT_READS.items()]}
    elif method == "ping":
        result = {}
    elif method == "tools/call" and params.get("name") in DIRECT_READS:
        path, _, props, required = DIRECT_READS[params["name"]]
        args = {k: v for k, v in (params.get("arguments") or {}).items() if k in props}
        if any(k not in args for k in required):
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32602, "message": f"needs {required}"}}
        if "id" in args:
            path = path.format(id=int(args.pop("id")))
        if "query" in args:
            args["q"] = args.pop("query")
        url = f"https://site-b.example/wp-json/site/v1/{path}" + ("?" + urllib.parse.urlencode(args) if args else "")
        login = base64.b64encode(f"owner:{key}".encode()).decode()
        req = urllib.request.Request(url, headers={"Authorization": f"Basic {login}", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            result = {"content": [{"type": "text", "text": r.read().decode("utf-8", "replace")}]}
    else:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": "site-b-wordpress: only look-ups work "
                "while the hosted server is down. To save, follow site-b/SKILL.md (save_site_b_post.py)."}}
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


CONTENT_TOOL_RE = re.compile(
    r"^((get|list|search|validate|create|update|publish|delete)_ai_[a-z_]+"
    r"|get_ai_[a-z_]+_schema|list_ai_bofu_(children|hubs)"
    r"|list_categories|list_tags|list_pages|upload_media_image)$")


def tool_allowed(name):
    local_names = {t["name"] for t in LOCAL_CONTENT_TOOLS.get(NAME, [])}
    return NAME not in CONTENT_ONLY or name in local_names or bool(CONTENT_TOOL_RE.match(name or ""))


def filter_reply(obj):
    """Drop non-content tools from a tools/list result for content-only servers."""
    if NAME in CONTENT_ONLY and isinstance(obj, dict):
        res = obj.get("result")
        if isinstance(res, dict) and isinstance(res.get("tools"), list):
            kept = [t for t in res["tools"] if tool_allowed(t.get("name"))]
            dropped = len(res["tools"]) - len(kept)
            if dropped:
                log(f"content-only guard hid {dropped} non-content tool(s)")
            existing = {t.get("name") for t in kept}
            kept.extend(t for t in LOCAL_CONTENT_TOOLS.get(NAME, []) if t["name"] not in existing)
            res["tools"] = kept
    return obj

_out_lock = threading.Lock()
_sid_lock = threading.Lock()
_session_id = None


def log(msg):
    sys.stderr.write(f"[{NAME}-mcp-bridge] {msg}\n")
    sys.stderr.flush()


def read_key():
    try:
        r = subprocess.run(["/bin/bash", GET_SECRET, SECRET_NAME], capture_output=True, text=True,
                           timeout=20, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None
    key = r.stdout.strip()
    return key if r.returncode == 0 and key else None


def emit(obj):
    obj = filter_reply(obj)
    with _out_lock:
        sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
        sys.stdout.flush()


def error_reply(msg_id, text):
    if msg_id is not None:
        emit({"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": text}})


def result_reply(msg_id, payload):
    emit({
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {
            "content": [{"type": "text", "text": json.dumps(payload, separators=(",", ":"))}],
            "structuredContent": payload,
            "isError": False,
        },
    })


def local_content_call(tool, arguments, key):
    """Execute narrow content operations absent from the hosted MCP."""
    if NAME != "yourco-wordpress":
        raise ValueError(f"local tool {tool!r} is unavailable for {NAME}")
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    item_id = arguments.get("id")
    if not isinstance(item_id, int) or item_id < 1:
        raise ValueError("id must be a positive integer")

    username = AUTH_HEADERS.get("X-WP-Username", "")
    basic = base64.b64encode(f"{username}:{key}".encode()).decode()
    headers = {
        "Authorization": f"Basic {basic}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": UA,
    }
    method = "POST"

    if tool == "update_ai_post_metadata":
        allowed = {"author", "date", "date_gmt"}
        extras = set(arguments) - allowed - {"id"}
        payload = {k: arguments[k] for k in allowed if k in arguments}
        if extras or not payload:
            raise ValueError("only author, date, and date_gmt may be updated")
        if "author" in payload and (not isinstance(payload["author"], int) or payload["author"] < 1):
            raise ValueError("author must be a positive integer")
        for field in ("date", "date_gmt"):
            if field in payload and not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", payload[field]):
                raise ValueError(f"{field} must be an ISO local timestamp without a timezone suffix")
        url = f"https://company.example/wp-json/wp/v2/posts/{item_id}"
    elif tool == "update_ai_media_description":
        extras = set(arguments) - {"id", "description"}
        if extras or not isinstance(arguments.get("description"), str):
            raise ValueError("only a string description may be updated")
        payload = {"description": arguments["description"]}
        url = f"https://company.example/wp-json/wp/v2/media/{item_id}"
    elif tool == "trash_ai_post_draft":
        if set(arguments) != {"id"}:
            raise ValueError("only id may be supplied")
        url = f"https://company.example/wp-json/wp/v2/posts/{item_id}"
        check_req = urllib.request.Request(url + "?context=edit", headers=headers)
        with urllib.request.urlopen(check_req, timeout=120) as response:
            current = json.loads(response.read().decode("utf-8", "replace"))
        if current.get("status") != "draft":
            raise ValueError(
                f"refusing to trash post {item_id}: current status is {current.get('status')!r}, not 'draft'"
            )
        payload = None
        method = "DELETE"
    elif tool == "delete_ai_orphan_media":
        if set(arguments) != {"id", "expected_filename_prefix"}:
            raise ValueError("only id and expected_filename_prefix may be supplied")
        prefix = arguments.get("expected_filename_prefix")
        if not isinstance(prefix, str) or len(prefix) < 4 or "/" in prefix:
            raise ValueError("expected_filename_prefix must be a filename prefix")
        media_url = f"https://company.example/wp-json/wp/v2/media/{item_id}"
        check_req = urllib.request.Request(media_url + "?context=edit", headers=headers)
        with urllib.request.urlopen(check_req, timeout=120) as response:
            current = json.loads(response.read().decode("utf-8", "replace"))
        filename = (current.get("source_url") or "").rsplit("/", 1)[-1]
        if current.get("post") not in (0, None):
            raise ValueError(f"refusing to delete media {item_id}: attached to post {current.get('post')}")
        if not filename.startswith(prefix):
            raise ValueError(
                f"refusing to delete media {item_id}: filename {filename!r} does not start with {prefix!r}"
            )
        delete_req = urllib.request.Request(media_url + "?force=true", method="DELETE", headers=headers)
        with urllib.request.urlopen(delete_req, timeout=120) as response:
            deleted = json.loads(response.read().decode("utf-8", "replace"))
        return {"success": True, "data": {"id": item_id, "deleted": bool(deleted.get("deleted")), "filename": filename}}
    else:
        raise ValueError(f"unknown local content tool {tool!r}")

    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        body = json.loads(response.read().decode("utf-8", "replace"))
    return {
        "success": True,
        "data": {
            "id": body.get("id"),
            "author": body.get("author"),
            "date": body.get("date"),
            "date_gmt": body.get("date_gmt"),
            "status": body.get("status"),
            "description": body.get("description"),
        },
    }


BLOG_GATE = (_HARNESS + "/x_System/Skills/marketing/websites/yourcompany/scripts/yourco_blog_skill_gate.py")
GATE_PY = "/opt/homebrew/bin/python3" if __import__("os").path.exists("/opt/homebrew/bin/python3") else sys.executable


def yourco_blog_gate(tool, args):
    """Apply the full blog-skill gate to the shared post-writing path.
    Require every applicable step for each post. Returns a refusal or None.
    Fails closed: a gate crash or timeout refuses the write."""
    if NAME != "yourco-wordpress" or not isinstance(args, dict):
        return None
    lead = "YourCompany BLOG SKILL GATE (blog/SKILL.md): "
    if tool == "upload_media_image":
        data = args.get("image_base64") or args.get("data") or args.get("base64") or ""
        if isinstance(data, str) and len(data) * 3 // 4 > 500_000:
            return lead + "images over 500KB (and every hero) upload through the WordPress REST API, never upload_media_image (it truncates them)."
        return None
    if tool not in {"create_ai_post_draft", "update_ai_post_draft", "publish_ai_post"}:
        return None
    if "<iframe" in str(args.get("content_html") or "").lower():
        return lead + "the AI post endpoint strips <iframe>; this skill routes posts with iframes through the WordPress REST API (Hard Rules)."
    if tool == "update_ai_post_draft" and "content_html" in args:
        missing = [f for f in ("categories", "featured_media", "seo") if f not in args]
        if missing:
            return lead + "an update must carry forward " + ", ".join(missing) + " or WordPress wipes them (Hard Rules)."
    # Require exactly 2 categories on every new post and every write that sets them.
    # Check before the network request so every write path enforces the rule.
    if tool in {"create_ai_post_draft", "update_ai_post_draft"} and (tool == "create_ai_post_draft" or "categories" in args):
        cats = args.get("categories")
        cats = cats if isinstance(cats, list) else []
        if len(cats) != 2 or len(set(map(str, cats))) != 2 or any(str(c) in ("1", "uncategorized") for c in cats):
            return lead + f"a post needs exactly 2 categories, picked from its topic (Step 2); this write has {len(cats)}: {cats}."
    try:
        if tool == "publish_ai_post":
            cmd = [GATE_PY, BLOG_GATE, "post", "--id", str(int(args.get("id"))), "--stage", "publish"]
        elif tool == "update_ai_post_draft":
            import os, tempfile
            fd, path = tempfile.mkstemp(prefix="yourco-blog-gate-", suffix=".json")
            with os.fdopen(fd, "w") as f:
                json.dump(args, f)
            cmd = [GATE_PY, BLOG_GATE, "ratchet", "--id", str(int(args.get("id"))), "--payload", path]
        else:
            return None  # new drafts are checked at publish, the gate that matters
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except Exception as e:
        return lead + f"gate could not run ({type(e).__name__}: {e}); write refused (fail closed)."
    if r.returncode != 0:
        return lead + "refused. Unmet steps:\n" + (r.stdout or r.stderr)[-3500:]
    return None


def forward(line, key):
    global _session_id, _direct
    try:
        msg = json.loads(line)
    except json.JSONDecodeError:
        return
    msg_id = msg.get("id") if isinstance(msg, dict) else None
    if _direct and isinstance(msg, dict):
        try:
            reply = direct_reply(msg, key)
        except Exception as e:
            code = f" HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else ""
            reply = {"jsonrpc": "2.0", "id": msg_id, "error": {
                "code": -32603, "message": f"site-b-wordpress direct look-up failed: {type(e).__name__}{code}"}}
        if reply:
            emit(reply)
        return
    if isinstance(msg, dict) and msg.get("method") == "tools/call":
        tool = (msg.get("params") or {}).get("name", "")
        if not tool_allowed(tool):
            log(f"content-only guard refused {tool!r}")
            error_reply(msg_id, f"{NAME}: tool {tool!r} is outside the content-only scope. "
                        "Request site-level changes from the person who manages the website (YourCompany WordPress Access Boundary).")
            return
        refusal = yourco_blog_gate(tool, (msg.get("params") or {}).get("arguments") or {})
        if refusal:
            log(f"blog gate refused {tool!r}")
            error_reply(msg_id, refusal)
            return
        if tool in {t["name"] for t in LOCAL_CONTENT_TOOLS.get(NAME, [])}:
            try:
                payload = local_content_call(tool, (msg.get("params") or {}).get("arguments") or {}, key)
                result_reply(msg_id, payload)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:300]
                log(f"local content tool HTTP {e.code}: {detail}")
                error_reply(msg_id, f"{NAME} local content tool HTTP {e.code}: {detail}")
            except Exception as e:
                log(f"local content tool failed: {type(e).__name__}: {e}")
                error_reply(msg_id, f"{NAME} local content tool failed: {type(e).__name__}: {e}")
            return
    headers = {k: v.replace("{key}", key) for k, v in AUTH_HEADERS.items()}
    headers.update({"Content-Type": "application/json",
                    "Accept": "application/json, text/event-stream", "User-Agent": UA})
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
        if NAME == "site-b-wordpress" and isinstance(msg, dict) and msg.get("method") == "initialize":
            _direct = True
            log("hosted server refused, answering look-ups from the site itself")
            emit(direct_reply(msg, key))
            return
        error_reply(msg_id, f"{NAME} MCP HTTP {e.code}: {detail}")
    except Exception as e:  # network errors must not kill the bridge
        log(f"request failed: {type(e).__name__}: {e}")
        error_reply(msg_id, f"{NAME} MCP request failed: {type(e).__name__}")


def main():
    if not URL:
        log(f"unknown server {NAME!r}; expected one of {sorted(SERVERS)}")
        return 64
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
