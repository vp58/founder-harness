#!/usr/bin/env python3
"""Save a large draft. A command line holds about 1 MB, so an email with a big attachment has to be uploaded instead.

create_html_draft.py uses this by itself when the draft is too big. It can create or change a draft and nothing else: it cannot
send. A write is tried once, because a lost answer may still have landed.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[5] / "Scripts"
HOST = "gmail.googleapis.com"
BASE = "/upload/gmail/v1/users/me/"
SCOPES = {"create": "https://www.googleapis.com/auth/gmail.compose",
          "update": "https://www.googleapis.com/auth/gmail.compose"}
# One gws argument: leaves room under the 1 MB cap for the environment.
GWS_ARG_LIMIT = 700_000
# Gmail refuses messages over 25 MB once encoded; files grow by about 37%.
MAX_ATTACHMENT_BYTES = 18_000_000
TIMEOUT_SEC = 120
BLOCKED = 78
UNKNOWN = 124   # the request went out and no answer came back


def too_big_for_gws(raw_b64: str) -> bool:
    return len(raw_b64) > GWS_ARG_LIMIT


def attachments_too_big(paths) -> str:
    """Plain reason when the files cannot go by Gmail at all, else ''."""
    files = [os.path.expanduser(p) for p in (paths or [])]
    total = sum(os.path.getsize(p) for p in files if os.path.exists(p))
    if total <= MAX_ATTACHMENT_BYTES:
        return ""
    return (f"attachments total {total / 1e6:.1f} MB and Gmail takes at most about "
            f"{MAX_ATTACHMENT_BYTES / 1e6:.0f} MB. Shrink the file or share a Drive link instead.")


def _token(account: str, scope: str) -> str:
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from google_token_supplier import PROFILES, supply
    return supply(PROFILES[account], scope).value


def _connect():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    from google_token_supplier import FastHTTPSConnection
    return FastHTTPSConnection(HOST, timeout=TIMEOUT_SEC)


def upload(op: str, account: str, mime: bytes, thread_id: str = "", draft_id: str = "",
           token=_token, connect=_connect) -> subprocess.CompletedProcess:
    """op: create | update. Returns a CompletedProcess like the gws call:
    0 with Gmail's JSON in stdout, 78 when Gmail did not take it, 124 when unknown."""
    def done(code, out="", err=""):
        return subprocess.CompletedProcess(["gmail-upload", op], code, out, err)

    if op not in SCOPES or account not in ("work", "personal"):
        raise ValueError(f"unknown operation or account: {op} {account}")
    if (thread_id and not re.fullmatch(r"[A-Za-z0-9]+", thread_id)) or \
            (op == "update" and not re.fullmatch(r"[A-Za-z0-9_-]+", draft_id or "")):
        raise ValueError("bad thread or draft id")
    message = {"threadId": thread_id} if thread_id else {}
    if op == "create":
        method, path, meta = "POST", BASE + "drafts", {"message": message}
    else:
        method, path, meta = "PUT", BASE + "drafts/" + draft_id, {"id": draft_id, "message": message}

    try:
        bearer = token(account, SCOPES[op])
    except Exception as exc:  # noqa: BLE001  supplier errors are fixed reason codes
        return done(BLOCKED, err=f"gws unavailable: {exc}")

    edge = "gmail_" + secrets.token_hex(16)
    body = (f"--{edge}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
            f"--{edge}\r\nContent-Type: message/rfc822\r\n\r\n").encode() + mime + f"\r\n--{edge}--\r\n".encode()
    conn = connect()
    try:
        conn.connect()   # nothing is sent before this succeeds
    except OSError:
        return done(BLOCKED, err="gws unavailable: google connection failed before anything was written")
    try:
        conn.request(method, path + "?uploadType=multipart", body, {
            "Authorization": "Bearer " + bearer, "Accept": "application/json",
            "Content-Type": f"multipart/related; boundary={edge}"})
        resp = conn.getresponse()
        out = resp.read().decode("utf-8", "replace")
    except (OSError, http.client.HTTPException):
        return done(UNKNOWN, err="gmail upload timed out or lost its connection; the result is unknown")
    finally:
        conn.close()
    if resp.status == 200:
        return done(0, out)
    if resp.status >= 500:
        return done(UNKNOWN, err=f"gmail upload got HTTP {resp.status}; the result is unknown")
    return done(BLOCKED, err=f"gmail upload refused: HTTP {resp.status}")
