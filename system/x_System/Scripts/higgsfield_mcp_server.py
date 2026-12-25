#!/usr/bin/env python3
"""Our own Higgsfield MCP server (stdio), one launcher for every agent.

Registered as `higgsfield-api` in Claude Code (user scope) and
Codex CLI, all running `mcp-stdio-server.sh higgsfield-api`, which execs this file.
No per-client OAuth: the key comes from Keychain (harness-secret / higgsfield-api-key)
inside the helper at call time. Startup never reads the key, so the server always
lists its tools, and a missing key returns a bounded error with setup steps.

Tools wrap x_System/Skills/utilities/api/higgsfield-api/scripts/higgsfield_api.py.
`higgsfield_generate` is paid and enforces the estimate, the $10 cap and a named approval.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Skills/utilities/api/higgsfield-api/scripts"))
import higgsfield_api as hf  # noqa: E402

PROTOCOL = "2025-06-18"
OBJ = {"type": "object"}
TOOLS = [
    {"name": "higgsfield_verify", "description": "Free. Confirm the Higgsfield API key works (runs a cost estimate, no generation).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "higgsfield_list_models", "description": "Free. List Higgsfield model API pages from the official docs. Each page gives the model id (endpoint path) and arguments.",
     "inputSchema": {"type": "object", "properties": {"category": {"type": "string", "description": "video-generation (default), image-generation, or all"}}}},
    {"name": "higgsfield_estimate", "description": "Free. USD cost estimate for a model and arguments, e.g. model 'kling-video/v2.5-turbo/pro/text-to-video'.",
     "inputSchema": {"type": "object", "required": ["model", "arguments"],
                     "properties": {"model": {"type": "string"}, "arguments": OBJ}}},
    {"name": "higgsfield_status", "description": "Free. Status and output URLs of a request.",
     "inputSchema": {"type": "object", "required": ["request_id"], "properties": {"request_id": {"type": "string"}}}},
    {"name": "higgsfield_cancel", "description": "Cancel a queued request (refunded if it has not started).",
     "inputSchema": {"type": "object", "required": ["request_id"], "properties": {"request_id": {"type": "string"}}}},
    {"name": "higgsfield_generate", "description": (
        "PAID. Submit a generation. Run the video paid-generation preflight first and get Owner's explicit OK. "
        "Refuses unless the live estimate is at or under max_usd, max_usd is at most $10, and 'approved' names that OK. This tool cannot check that the owner really said yes: ask them first, every time, for this exact price."),
     "inputSchema": {"type": "object", "required": ["model", "arguments", "max_usd", "approved"],
                     "properties": {"model": {"type": "string"}, "arguments": OBJ,
                                    "max_usd": {"type": "number"}, "approved": {"type": "string"}}}},
    {"name": "higgsfield_download", "description": "Download a completed request's files to x_System/Attachments/higgsfield (never git).",
     "inputSchema": {"type": "object", "required": ["request_id"], "properties": {"request_id": {"type": "string"}}}},
]


READ_ONLY = {"higgsfield_verify", "higgsfield_list_models", "higgsfield_estimate", "higgsfield_status"}
for _t in TOOLS:
    ro = _t["name"] in READ_ONLY
    _t["annotations"] = {"readOnlyHint": ro, "destructiveHint": _t["name"] == "higgsfield_generate",
                         "idempotentHint": ro, "openWorldHint": True}


def call(name, a):
    if name == "higgsfield_verify":
        return hf.verify()
    if name == "higgsfield_list_models":
        cat = a.get("category") or "video-generation"
        return hf.models(None if cat == "all" else cat)
    if name == "higgsfield_estimate":
        return hf.estimate(a["model"], a.get("arguments") or {})
    if name == "higgsfield_status":
        return hf.status(a["request_id"])
    if name == "higgsfield_cancel":
        return hf.cancel(a["request_id"])
    if name == "higgsfield_generate":
        return hf.generate(a["model"], a.get("arguments") or {}, float(a["max_usd"]), a.get("approved", ""))
    if name == "higgsfield_download":
        return hf.download(a["request_id"])
    raise hf.HiggsfieldError("unknown_tool", f"Unknown tool {name}")


def emit(obj):
    sys.stdout.write(json.dumps(obj, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def handle(msg):
    mid, method = msg.get("id"), msg.get("method")
    if method == "initialize":
        ver = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL
        return {"protocolVersion": ver, "capabilities": {"tools": {}},
                "serverInfo": {"name": "higgsfield-api", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        p = msg.get("params") or {}
        try:
            out, err = call(p.get("name"), p.get("arguments") or {}), False
        except hf.HiggsfieldError as e:
            out, err = e.as_dict(), True
        except Exception as e:  # bounded, never a traceback with secrets
            out, err = {"ok": False, "error": type(e).__name__, "message": str(e)[:500]}, True
        return {"content": [{"type": "text", "text": json.dumps(out, indent=2)}], "isError": err}
    if mid is None:
        return None
    raise KeyError(method)


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        mid = msg.get("id")
        try:
            res = handle(msg)
            if mid is not None and res is not None:
                emit({"jsonrpc": "2.0", "id": mid, "result": res})
        except KeyError:
            if mid is not None:
                emit({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}})


if __name__ == "__main__":
    main()
