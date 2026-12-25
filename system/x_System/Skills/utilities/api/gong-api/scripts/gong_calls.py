#!/usr/bin/env python3
"""Minimal Gong API helper for call list and extensive call fetch."""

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
DEFAULT_BASE_URL = "https://your-tenant.api.gong.io"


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
    api_token = os.getenv("GONG_API_TOKEN") or _read_secret("gong-api-token")
    base_url = os.getenv("GONG_BASE_URL") or _read_secret("gong-base-url") or DEFAULT_BASE_URL
    access_key = os.getenv("GONG_ACCESS_KEY") or _read_secret("gong-access-key")
    access_key_secret = os.getenv("GONG_ACCESS_KEY_SECRET") or _read_secret("gong-access-key-secret")

    # Prefer bearer token if provided, fallback to access key + secret.
    if api_token:
        return {
            "base_url": base_url.rstrip("/"),
            "auth_mode": "bearer",
            "api_token": api_token,
        }

    missing = [k for k, v in {"GONG_ACCESS_KEY": access_key, "GONG_ACCESS_KEY_SECRET": access_key_secret}.items() if not v]
    if missing:
        raise SystemExit(
            "Missing Gong credentials: "
            + ", ".join(missing)
            + ". Set GONG_API_TOKEN or access key/secret env vars, or store them with x_System/Scripts/keychain_login_write.py --prompt --allow-agents <name>."
        )
    return {
        "base_url": base_url.rstrip("/"),
        "auth_mode": "basic",
        "access_key": access_key,
        "access_key_secret": access_key_secret,
    }


def _headers(cfg: Dict[str, str]) -> Dict[str, str]:
    if cfg.get("auth_mode") == "bearer":
        auth_header = f"Bearer {cfg['api_token']}"
    else:
        token = base64.b64encode(
            f"{cfg['access_key']}:{cfg['access_key_secret']}".encode("utf-8")
        ).decode("utf-8")
        auth_header = f"Basic {token}"
    return {
        "Authorization": auth_header,
        "Content-Type": "application/json",
    }


def request_json(cfg: Dict[str, str], method: str, path: str, params: Dict[str, Any] = None, body: Dict[str, Any] = None) -> Dict[str, Any]:
    url = f"{cfg['base_url']}{path}"
    if params:
        safe_params = {k: v for k, v in params.items() if v not in (None, "")}
        if safe_params:
            url = f"{url}?{urllib.parse.urlencode(safe_params)}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method.upper(), headers=_headers(cfg))
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        payload = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {e.code} {e.reason}\n{payload}") from e


def matches_company(call_obj: Dict[str, Any], company: str) -> bool:
    if not company:
        return True
    blob = json.dumps(call_obj).lower()
    return company.lower() in blob


def cmd_calls(args: argparse.Namespace) -> None:
    cfg = load_config()
    data = request_json(
        cfg,
        "GET",
        "/v2/calls",
        params={
            "fromDateTime": args.from_dt,
            "toDateTime": args.to_dt,
            "cursor": args.cursor,
        },
    )
    if args.company:
        calls = data.get("calls", [])
        data["calls"] = [c for c in calls if matches_company(c, args.company)]
    print(json.dumps(data, indent=2))


def cmd_extensive(args: argparse.Namespace) -> None:
    cfg = load_config()
    payload: Dict[str, Any] = {
        "filter": {
            "fromDateTime": args.from_dt,
            "toDateTime": args.to_dt,
        },
        "contentSelector": {
            "context": "Extended",
            "contextTiming": ["Now", "TimeOfCall"],
            "exposedFields": {
                "parties": True,
                "media": True,
                "interaction": {
                    "speakers": True,
                    "questions": True,
                    "video": True,
                    "personInteractionStats": True,
                },
                "content": {
                    "structure": True,
                    "topics": True,
                    "trackers": True,
                    "brief": True,
                    "outline": True,
                    "highlights": True,
                    "keyPoints": True,
                    "callOutcome": True,
                },
                "collaboration": {"publicComments": True},
            },
        },
    }
    if args.cursor:
        payload["cursor"] = args.cursor
    data = request_json(cfg, "POST", "/v2/calls/extensive", body=payload)
    if args.company:
        calls = data.get("calls", [])
        data["calls"] = [c for c in calls if matches_company(c, args.company)]
    print(json.dumps(data, indent=2))


def cmd_raw(args: argparse.Namespace) -> None:
    cfg = load_config()
    body = None
    if args.body:
        body = json.loads(args.body)
    data = request_json(cfg, args.method, args.path, body=body)
    print(json.dumps(data, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Gong API helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_calls = sub.add_parser("calls", help="GET /v2/calls")
    p_calls.add_argument("--from", dest="from_dt", required=True, help="ISO timestamp, e.g. 2026-03-01T00:00:00Z")
    p_calls.add_argument("--to", dest="to_dt", required=True, help="ISO timestamp, e.g. 2026-03-03T23:59:59Z")
    p_calls.add_argument("--cursor", help="Pagination cursor from previous response")
    p_calls.add_argument("--company", help="Local post-filter for company keyword")
    p_calls.set_defaults(func=cmd_calls)

    p_ext = sub.add_parser("extensive", help="POST /v2/calls/extensive")
    p_ext.add_argument("--from", dest="from_dt", required=True, help="ISO timestamp")
    p_ext.add_argument("--to", dest="to_dt", required=True, help="ISO timestamp")
    p_ext.add_argument("--cursor", help="Pagination cursor from previous response")
    p_ext.add_argument("--company", help="Local post-filter for company keyword")
    p_ext.set_defaults(func=cmd_extensive)

    p_raw = sub.add_parser("raw", help="Raw request")
    p_raw.add_argument("--method", default="GET", help="HTTP method")
    p_raw.add_argument("--path", required=True, help="Path like /v2/calls")
    p_raw.add_argument("--body", help="JSON request body string")
    p_raw.set_defaults(func=cmd_raw)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
