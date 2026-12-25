#!/usr/bin/env python3
"""QuickBooks OAuth token storage backed by macOS Keychain.

Token bundle: LOGIN keychain account `qbo-token-login`.
Intuit rotates the refresh token, and the root-owned System
`qbo-token` slot returns errSecWrPerm to user-context writeback, which is how
the previous token was lost. The login slot is written only through the
reviewed UI-suppressed keychain_login_write.py (stdin, never argv). The static
client credentials stay in the System `qbo-creds` slot.
"""

from __future__ import annotations

import argparse
import json
import os
import pwd
import importlib.util
import subprocess
import sys
from pathlib import Path

VAULT_ROOT = Path(__file__).resolve().parents[6]
GET_SECRET = VAULT_ROOT / "x_System" / "Scripts" / "get-secret.sh"
SERVICE = "harness-secret"
TOKEN_ACCOUNT = "qbo-token-login"
LEGACY_SYSTEM_TOKEN_ACCOUNT = "qbo-token"  # legacy slot, root-locked, unused
LOGIN_WRITER = VAULT_ROOT / "x_System" / "Scripts" / "keychain_login_write.py"
CREDS_ACCOUNT = "qbo-creds"


def _get_secret(account: str) -> str:
    if account not in (TOKEN_ACCOUNT, CREDS_ACCOUNT):
        raise RuntimeError("QuickBooks credential account rejected")
    env = {"HOME": pwd.getpwuid(os.getuid()).pw_dir, "PATH": "/usr/bin:/bin",
           "THE_SYSTEM_SECRET_SYSTEM_ONLY": "1", "THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK": "1"}
    try:
        result = subprocess.run(["/bin/bash", str(GET_SECRET), account],
            capture_output=True, text=True, check=False, env=env, timeout=42,
            stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        raise RuntimeError("QuickBooks credential unavailable; no fallback") from None
    if result.returncode or not result.stdout or len(result.stdout.encode()) > 1024 * 1024:
        raise RuntimeError("QuickBooks credential unavailable; no fallback")
    return result.stdout


def _validate_json(value: str, account: str) -> dict:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        raise RuntimeError("QuickBooks credential JSON invalid") from None
    if not isinstance(parsed, dict):
        raise RuntimeError(f"{account} must be a JSON object")
    return parsed


def load_token() -> dict:
    return _validate_json(_get_secret(TOKEN_ACCOUNT), TOKEN_ACCOUNT)


def load_creds() -> dict:
    return _validate_json(_get_secret(CREDS_ACCOUNT), CREDS_ACCOUNT)


def _write_login(value: str) -> None:
    """Write the bundle to the named login slot via the reviewed writer."""
    env = {"HOME": pwd.getpwuid(os.getuid()).pw_dir, "PATH": "/usr/bin:/bin"}
    result = subprocess.run(["/usr/bin/python3", "-I", "-S", str(LOGIN_WRITER), TOKEN_ACCOUNT],
        input=value.encode(), capture_output=True, check=False, env=env, timeout=30)
    if result.returncode:
        raise OSError("QuickBooks login credential write unavailable")


def save_token(token: dict) -> None:
    if not isinstance(token, dict) or any(not isinstance(token.get(k), str) or not token[k]
            for k in ("access_token", "refresh_token", "realm_id")):
        raise RuntimeError("QuickBooks token payload invalid; no write attempted")
    try:
        value = json.dumps(token, separators=(",", ":"), sort_keys=True, allow_nan=False)
    except (ValueError, TypeError):
        raise RuntimeError("QuickBooks token payload invalid; no write attempted") from None
    if len(value.encode()) > 1024 * 1024:
        raise RuntimeError("QuickBooks token payload invalid; no write attempted")
    try:
        _write_login(value)
        readback = load_token()
    except Exception:
        raise RuntimeError("QuickBooks token write outcome unverified; no fallback or ACL change") from None
    if readback != token:
        raise RuntimeError("QuickBooks token write readback mismatch; outcome unverified")


def _import_json_file(path: Path, *, account: str, write: bool, required: set[str]) -> int:
    # Exit before stat/open. Keep source/recovery untouched.
    print("QuickBooks plaintext import is disabled. Approved noninteractive provisioning is required.", file=sys.stderr)
    return 78


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="check System credential readability; does not validate API access")
    parser.add_argument("--print-status", action="store_true", help="print non-secret token metadata")
    parser.add_argument("--import-token-file", type=Path, help="disabled: exits unavailable without opening the file")
    parser.add_argument("--import-creds-file", type=Path, help="disabled: exits unavailable without opening the file")
    parser.add_argument("--write", action="store_true", help="disabled: exits unavailable without a write")
    args = parser.parse_args()

    if args.import_token_file or args.import_creds_file or args.write:
        return _import_json_file(Path("."), account=TOKEN_ACCOUNT, write=False, required=set())

    if args.check:
        load_creds()
        load_token()
        print("PASS: qbo-creds and qbo-token-login are readable JSON objects; API access unverified.")
        return 0

    if args.print_status:
        token = load_token()
        safe = {
            "realm_id": token.get("realm_id"),
            "expires_at": token.get("expires_at"),
            "has_access_token": bool(token.get("access_token")),
            "has_refresh_token": bool(token.get("refresh_token")),
        }
        print(json.dumps(safe, indent=2, sort_keys=True))
        return 0

    parser.print_help()
    return 64


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        print("ERROR: QuickBooks credential operation unavailable; no fallback; any update outcome unverified.", file=sys.stderr)
        raise SystemExit(1)
