#!/usr/bin/env python3
"""Minimal Zoom Server-to-Server OAuth helper.

Reads credentials from macOS Keychain via get-secret.sh:
  zoom-account-id, zoom-client-id, zoom-client-secret

Fetches a short-lived account_credentials bearer token, then calls the
Zoom REST API (https://api.zoom.us/v2). Subcommands:
  token            print a fresh access token (debug only)
  recordings       GET /users/{userId}/recordings (per-user cloud recordings)
  account-recordings  GET /accounts/me/recordings (org-wide, needs admin scope)
  meetings         GET /users/{userId}/meetings
  users            GET /users (list account users)
  raw              raw GET against an arbitrary path

No secret values are ever written to disk. If credentials are absent the
script exits with a clear message.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System" / "Scripts" / "get-secret.sh"

TOKEN_URL = "https://zoom.us/oauth/token"
API_BASE = "https://api.zoom.us/v2"


def _read_secret(name: str) -> Optional[str]:
    try:
        env = os.environ.copy()
        env["THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK"] = "1"
        result = subprocess.run(
            [str(GET_SECRET), name],
            capture_output=True, text=True, check=True, env=env,
        )
        value = result.stdout.strip()
        return value or None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def load_config() -> Dict[str, str]:
    account_id = os.getenv("ZOOM_ACCOUNT_ID") or _read_secret("zoom-account-id")
    client_id = os.getenv("ZOOM_CLIENT_ID") or _read_secret("zoom-client-id")
    client_secret = os.getenv("ZOOM_CLIENT_SECRET") or _read_secret("zoom-client-secret")

    missing = [
        name for name, val in {
            "zoom-account-id": account_id,
            "zoom-client-id": client_id,
            "zoom-client-secret": client_secret,
        }.items() if not val
    ]
    if missing:
        raise SystemExit(
            "Missing Zoom credentials: " + ", ".join(missing) + ".\n"
            "Create a Server-to-Server OAuth app in the Zoom App Marketplace, then add the "
            "Account ID, Client ID, and Client Secret to macOS Keychain (service "
            "'harness-secret') under those exact names, or set ZOOM_ACCOUNT_ID / "
            "ZOOM_CLIENT_ID / ZOOM_CLIENT_SECRET env vars for local debugging."
        )
    return {
        "account_id": account_id,
        "client_id": client_id,
        "client_secret": client_secret,
    }


def get_token(cfg: Dict[str, str]) -> str:
    params = urllib.parse.urlencode({
        "grant_type": "account_credentials",
        "account_id": cfg["account_id"],
    })
    url = f"{TOKEN_URL}?{params}"
    basic = base64.b64encode(
        f"{cfg['client_id']}:{cfg['client_secret']}".encode("utf-8")
    ).decode("utf-8")
    req = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Token fetch failed: HTTP {e.code} {e.reason}\n{body}") from e
    token = payload.get("access_token")
    if not token:
        raise SystemExit(f"No access_token in Zoom response: {json.dumps(payload)}")
    return token


def api_get(token: str, path: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
    url = f"{API_BASE}{path}"
    if params:
        safe = {k: v for k, v in params.items() if v not in (None, "")}
        if safe:
            url = f"{url}?{urllib.parse.urlencode(safe)}"
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {e.code} {e.reason} on GET {path}\n{body}") from e


def cmd_token(args: argparse.Namespace) -> None:
    cfg = load_config()
    print(get_token(cfg))


def cmd_recordings(args: argparse.Namespace) -> None:
    cfg = load_config()
    token = get_token(cfg)
    data = api_get(
        token,
        f"/users/{urllib.parse.quote(args.user, safe='')}/recordings",
        params={"from": args.from_date, "to": args.to_date, "page_size": args.page_size},
    )
    print(json.dumps(data, indent=2))


def cmd_account_recordings(args: argparse.Namespace) -> None:
    cfg = load_config()
    token = get_token(cfg)
    data = api_get(
        token,
        "/accounts/me/recordings",
        params={"from": args.from_date, "to": args.to_date, "page_size": args.page_size},
    )
    print(json.dumps(data, indent=2))


def cmd_meetings(args: argparse.Namespace) -> None:
    cfg = load_config()
    token = get_token(cfg)
    data = api_get(
        token,
        f"/users/{urllib.parse.quote(args.user, safe='')}/meetings",
        params={"type": args.type, "page_size": args.page_size},
    )
    print(json.dumps(data, indent=2))


def cmd_users(args: argparse.Namespace) -> None:
    cfg = load_config()
    token = get_token(cfg)
    data = api_get(token, "/users", params={"page_size": args.page_size, "status": args.status})
    print(json.dumps(data, indent=2))


def cmd_raw(args: argparse.Namespace) -> None:
    cfg = load_config()
    token = get_token(cfg)
    data = api_get(token, args.path)
    print(json.dumps(data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Zoom S2S OAuth API helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_tok = sub.add_parser("token", help="Print a fresh access token (debug)")
    p_tok.set_defaults(func=cmd_token)

    p_rec = sub.add_parser("recordings", help="GET /users/{user}/recordings")
    p_rec.add_argument("--user", default="me", help="userId or email, default 'me'")
    p_rec.add_argument("--from", dest="from_date", help="YYYY-MM-DD")
    p_rec.add_argument("--to", dest="to_date", help="YYYY-MM-DD")
    p_rec.add_argument("--page-size", type=int, default=30)
    p_rec.set_defaults(func=cmd_recordings)

    p_arec = sub.add_parser("account-recordings", help="GET /accounts/me/recordings (admin scope)")
    p_arec.add_argument("--from", dest="from_date", help="YYYY-MM-DD")
    p_arec.add_argument("--to", dest="to_date", help="YYYY-MM-DD")
    p_arec.add_argument("--page-size", type=int, default=30)
    p_arec.set_defaults(func=cmd_account_recordings)

    p_mtg = sub.add_parser("meetings", help="GET /users/{user}/meetings")
    p_mtg.add_argument("--user", default="me", help="userId or email, default 'me'")
    p_mtg.add_argument("--type", default="scheduled", help="scheduled|live|upcoming|previous_meetings")
    p_mtg.add_argument("--page-size", type=int, default=30)
    p_mtg.set_defaults(func=cmd_meetings)

    p_usr = sub.add_parser("users", help="GET /users")
    p_usr.add_argument("--status", default="active", help="active|inactive|pending")
    p_usr.add_argument("--page-size", type=int, default=300)
    p_usr.set_defaults(func=cmd_users)

    p_raw = sub.add_parser("raw", help="Raw GET against an arbitrary /v2 path")
    p_raw.add_argument("--path", required=True, help="e.g. /users/me")
    p_raw.set_defaults(func=cmd_raw)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
