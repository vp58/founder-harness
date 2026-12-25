#!/usr/bin/env python3
"""Read-only QuickBooks Online client and shared CLI launcher.

One launcher for Claude Code and Codex CLI alike (both call it through their
shell tool). GET requests only: there is no code path that writes to the books.

Usage:
  python3 qbo_read.py status                    # value-free token metadata
  python3 qbo_read.py company                   # CompanyInfo (name, realm)
  python3 qbo_read.py report ProfitAndLoss --start 2026-09-01 --end 2026-09-30
  python3 qbo_read.py query "SELECT * FROM Vendor"   # SELECT only
  python3 qbo_read.py get preferences           # any GET endpoint

Credentials: client id/secret from a secrets-store entry (e.g. `qbo-creds`), token bundle from the
login keychain slot for the token, both through a secrets helper script (no UI). Refreshed
tokens are written back through keychain_login_write.py and verified by
readback. Nothing secret is printed, logged or passed in argv.
"""
from __future__ import annotations

import argparse
import base64
import fcntl
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from qbo_keychain_token import load_creds, load_token, save_token  # noqa: E402

BASE_URL = "https://quickbooks.api.intuit.com/v3/company"
TOKEN_URL = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
MINOR_VERSION = "75"
LOCK = Path.home() / "Library" / "Caches" / "harness-qbo-refresh.lock"


class QBOError(RuntimeError):
    pass


def token_request(form: dict) -> dict:
    creds = load_creds()
    auth = base64.b64encode(f"{creds['client_id']}:{creds['client_secret']}".encode()).decode()
    req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(form).encode(), headers={
        "Authorization": f"Basic {auth}", "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        try:
            err = json.loads(body).get("error", "")
        except ValueError:
            err = ""
        raise QBOError(f"Intuit token endpoint HTTP {e.code} {err}".strip()
                       + (f" (intuit_tid {e.headers.get('intuit_tid')})" if e.headers.get("intuit_tid") else "")) from None


def bundle_from_response(result: dict, realm_id: str) -> dict:
    now = int(time.time())
    return {
        "access_token": result["access_token"],
        "refresh_token": result["refresh_token"],
        "realm_id": str(realm_id),
        "expires_at": now + int(result.get("expires_in", 3600)),
        "refresh_expires_at": now + int(result.get("x_refresh_token_expires_in", 0)),
        "obtained_at": now,
    }


def refresh() -> dict:
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        token = load_token()  # re-read under the lock: another process may have refreshed
        if token.get("expires_at", 0) > time.time() + 120:
            return token
        result = token_request({"grant_type": "refresh_token", "refresh_token": token["refresh_token"]})
        new = bundle_from_response(result, token["realm_id"])
        try:
            save_token(new)
        except Exception:
            raise QBOError("QuickBooks refreshed but the rotated token was NOT persisted; "
                           "report it to your errors channel before the old refresh token lapses") from None
        return new


def access() -> tuple[str, str]:
    token = load_token()
    if not token.get("refresh_token") or not token.get("realm_id"):
        raise QBOError("QuickBooks not connected: run qbo_connect.py (attended, by the account owner)")
    if token.get("expires_at", 0) < time.time() + 120:
        token = refresh()
    return token["access_token"], token["realm_id"]


def qbo_get(endpoint: str, params: dict | None = None) -> dict:
    access_token, realm = access()
    p = {"minorversion": MINOR_VERSION, **(params or {})}
    url = f"{BASE_URL}/{realm}/{endpoint.lstrip('/')}?{urllib.parse.urlencode(p)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise QBOError(f"QBO GET {endpoint} HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def qbo_query(sql: str) -> dict:
    if not sql.lstrip().upper().startswith("SELECT"):
        raise QBOError("read-only: only SELECT queries are allowed")
    return qbo_get("query", {"query": sql})


def company() -> dict:
    _, realm = access()
    return qbo_get(f"companyinfo/{realm}")["CompanyInfo"]


def status() -> dict:
    t = load_token()
    fmt = lambda v: time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(v)) if v else None  # noqa: E731
    return {"connected": bool(t.get("refresh_token") and t.get("realm_id")), "realm_id": t.get("realm_id"), "access_expires": fmt(t.get("expires_at")),
            "refresh_expires": fmt(t.get("refresh_expires_at")), "obtained": fmt(t.get("obtained_at")),
            "has_refresh_token": bool(t.get("refresh_token"))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("company")
    r = sub.add_parser("report")
    r.add_argument("name")
    r.add_argument("--start")
    r.add_argument("--end")
    r.add_argument("--param", action="append", default=[], help="extra key=value")
    q = sub.add_parser("query")
    q.add_argument("sql")
    g = sub.add_parser("get")
    g.add_argument("endpoint")
    g.add_argument("--param", action="append", default=[])
    a = ap.parse_args()
    try:
        if a.cmd == "status":
            out = status()
        elif a.cmd == "company":
            c = company()
            out = {k: c.get(k) for k in ("CompanyName", "LegalName", "Country", "FiscalYearStartMonth", "Id")}
        elif a.cmd == "report":
            params = dict(p.split("=", 1) for p in a.param)
            if a.start:
                params["start_date"] = a.start
            if a.end:
                params["end_date"] = a.end
            out = qbo_get(f"reports/{a.name}", params)
        elif a.cmd == "query":
            out = qbo_query(a.sql)
        else:
            out = qbo_get(a.endpoint, dict(p.split("=", 1) for p in a.param))
    except (QBOError, RuntimeError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
