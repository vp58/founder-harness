#!/usr/bin/env python3
"""Minimal WRITE helper: create a Note on an Attio record via POST /v2/notes.

This is the ONLY write this script performs. It creates a note (NOT a comment,
NOT a field edit, NOT a record). Bearer token lives in macOS Keychain
(service `harness-secret`, account `attio-api-key`) read via
x_System/Scripts/get-secret.sh. The token is never passed on the shell command
line, so the vault security-validator hook does not trip.

Content is ALWAYS read from a file (--content-file) to avoid shell escaping and
to preserve exact bytes (em-dash hygiene is the caller's responsibility).

Attio v2 notes payload:
  POST /v2/notes
  { "data": {
      "parent_object": "people",
      "parent_record_id": "<uuid>",
      "title": "<title>",
      "format": "plaintext" | "markdown",
      "content": "<content>"
  }}

Subcommands:
  create --parent-record-id <uuid> --title <t> --content-file <path>
         [--parent-object people] [--format plaintext|markdown]
      Creates the note and prints {"ok":true,"note_id":...,"web_url":...}.
  read   --note-id <uuid>
      GET /v2/notes/{note_id} for verification (re-read after write).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib import error, request

API_BASE = "https://api.attio.com/v2"


def xsystem_dir() -> Path:
    return Path(__file__).resolve().parents[4]


def load_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), "attio-api-key"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"Could not read Keychain 'attio-api-key' (rc={result.returncode}): {result.stderr.strip()}")
    token = result.stdout.strip()
    if not token:
        raise SystemExit("Keychain secret 'attio-api-key' was empty.")
    return token


def attio_request(token: str, method: str, path: str, body: dict | None = None) -> dict:
    url = f"{API_BASE}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            return {"ok": True, "status": resp.status, "data": json.loads(resp.read())}
    except error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": e.read().decode(errors="replace")}
    except error.URLError as e:
        return {"ok": False, "status": None, "error": str(e)}


def cmd_create(token: str, args) -> None:
    content = Path(args.content_file).read_text()
    if "\u2014" in content or "–" in content:
        print(json.dumps({"ok": False, "error": "Content contains an em/en dash (U+2014/U+2013); refusing to write."}))
        sys.exit(2)
    body = {"data": {
        "parent_object": args.parent_object,
        "parent_record_id": args.parent_record_id,
        "title": args.title,
        "format": args.format,
        "content": content,
    }}
    res = attio_request(token, "POST", "/notes", body)
    if res["ok"]:
        d = res["data"].get("data", {})
        print(json.dumps({
            "ok": True,
            "note_id": (d.get("id") or {}).get("note_id"),
            "parent_record_id": d.get("parent_record_id"),
            "title": d.get("title"),
            "created_at": d.get("created_at"),
        }))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:400]}))
        sys.exit(1)


def cmd_read(token: str, args) -> None:
    res = attio_request(token, "GET", f"/notes/{args.note_id}")
    if res["ok"]:
        d = res["data"].get("data", {})
        print(json.dumps({
            "ok": True,
            "note_id": (d.get("id") or {}).get("note_id"),
            "parent_object": d.get("parent_object"),
            "parent_record_id": d.get("parent_record_id"),
            "title": d.get("title"),
            "created_at": d.get("created_at"),
            "content_plaintext": d.get("content_plaintext"),
        }))
    else:
        print(json.dumps({"ok": False, "status": res["status"], "error": res["error"][:400]}))
        sys.exit(1)


def main() -> None:
    p = argparse.ArgumentParser(description="Create/read Attio notes (write helper).")
    sub = p.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("create")
    pc.add_argument("--parent-record-id", dest="parent_record_id", required=True)
    pc.add_argument("--title", required=True)
    pc.add_argument("--content-file", dest="content_file", required=True)
    pc.add_argument("--parent-object", dest="parent_object", default="people")
    pc.add_argument("--format", default="plaintext", choices=["plaintext", "markdown"])

    pr = sub.add_parser("read")
    pr.add_argument("--note-id", dest="note_id", required=True)

    args = p.parse_args()
    token = load_token()
    if args.cmd == "create":
        cmd_create(token, args)
    elif args.cmd == "read":
        cmd_read(token, args)


if __name__ == "__main__":
    main()
