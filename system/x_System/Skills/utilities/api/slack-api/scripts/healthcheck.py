#!/usr/bin/env python3
"""Daily Slack token health check.

Calls auth.test on every Keychain-backed Slack token in the system. If any
returns non-ok or errors, posts a single alert to a Discord alerts channel with
the failing token names and Slack error code.

Tokens checked (Keychain service: harness-secret):
- slack-user-token         (xoxp, posts as Owner)
- slack-bot-token (xoxb, content cron only)

Exit code:
    0 = all ok
    1 = one or more failures (alert was sent)
    2 = setup error (e.g. Discord send failed; alert may not have been sent)

Designed to run from a daily LaunchAgent. Silent on success, loud on failure.
"""

from __future__ import annotations

import json
import http.client
import os
import pwd
import re
import signal
import threading
import subprocess
import sys
from pathlib import Path

VAULT_ROOT = Path("__HARNESS_HOME__")
GET_SECRET = VAULT_ROOT / "x_System/Scripts/get-secret.sh"
DISCORD_SEND = VAULT_ROOT / "x_System/Scripts/notify.py"

TOKENS = [
    "slack-user-token",
    "slack-product-bot-token",
]


class CredentialUnavailable(RuntimeError):
    """Fixed categories only: never relay credential helper output."""


def get_secret(name: str) -> str:
    if name not in TOKENS:
        raise CredentialUnavailable("credential_name_rejected")
    # UID-derived HOME keeps every launch context on the canonical mutex and
    # breaker; inherited overrides, shell startup and proxies are excluded.
    env = {"HOME": pwd.getpwuid(os.getuid()).pw_dir,
           "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
           "THE_SYSTEM_SECRET_SYSTEM_ONLY": "1",
           "THE_SYSTEM_SECRET_FORCE_NONINTERACTIVE": "1",
           "THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK": "1",
           "THE_SYSTEM_SECRET_ALLOW_OP_FALLBACK": "0",
           "THE_SYSTEM_KEYCHAIN_TIMEOUT_SECONDS": "3",
           "THE_SYSTEM_KEYCHAIN_MAX_ATTEMPTS": "1",
           "THE_SYSTEM_KEYCHAIN_LOCK_WAIT_SECONDS": "1"}
    try:
        proc = subprocess.run(["/bin/bash", str(GET_SECRET), name],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=8, env=env)
    except subprocess.TimeoutExpired:
        raise CredentialUnavailable("credential_timeout") from None
    except OSError:
        raise CredentialUnavailable("credential_reader_failed") from None
    if proc.returncode != 0:
        raise CredentialUnavailable("credential_unavailable")
    if len(proc.stdout) > 16384:
        raise CredentialUnavailable("credential_invalid")
    try:
        val = proc.stdout.decode("ascii").strip()
    except UnicodeError:
        raise CredentialUnavailable("credential_invalid") from None
    if not val or not re.fullmatch(r"[A-Za-z0-9._-]+", val):
        raise CredentialUnavailable("credential_invalid")
    return val


SLACK_ERRORS = frozenset({"invalid_auth", "not_authed", "token_revoked",
    "token_expired", "account_inactive", "missing_scope", "org_login_required",
    "team_access_not_granted", "ratelimited", "internal_error", "fatal_error",
    "request_timeout", "service_unavailable"})


def auth_test(token: str) -> dict:
    # Direct fixed-host TLS: no urllib proxy inheritance, redirects or retries.
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", token):
        return {"ok": False, "error": "invalid_token_format"}
    if (threading.current_thread() is not threading.main_thread()
            or signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0)):
        return {"ok": False, "error": "deadline_context_unavailable"}
    previous = signal.getsignal(signal.SIGALRM)
    def expired(_signum, _frame):
        raise TimeoutError()
    conn = http.client.HTTPSConnection("slack.com", timeout=5)
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 10)
    try:
        conn.request("POST", "/api/auth.test", body=b"",
                     headers={"Authorization": "Bearer " + token,
                              "Accept": "application/json"})
        resp = conn.getresponse()
        body = resp.read(65537)
        if resp.status != 200:
            return {"ok": False, "error": "http_rejected"}
        if len(body) > 65536:
            return {"ok": False, "error": "response_too_large"}
        result = json.loads(body)
        if not isinstance(result, dict) or type(result.get("ok")) is not bool:
            return {"ok": False, "error": "invalid_response"}
        if not result["ok"]:
            code = result.get("error")
            return {"ok": False, "error": code if isinstance(code, str) and code in SLACK_ERRORS else "slack_error"}
        return result
    except TimeoutError:
        return {"ok": False, "error": "request_timeout"}
    except (OSError, http.client.HTTPException):
        return {"ok": False, "error": "transport_failed"}
    except (ValueError, UnicodeError):
        return {"ok": False, "error": "invalid_response"}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        conn.close()


def alert_discord(failures: list[dict]) -> int:
    lines = ["Slack token health check FAILED."]
    for f in failures:
        lines.append(f"- `{f['name']}`: {f.get('error', 'unknown error')}")
    lines.append("")
    lines.append("Action: regenerate the affected token, update Keychain on every machine, then re-run `python3 x_System/Skills/utilities/api/slack-api/scripts/healthcheck.py` to confirm.")
    message = "\n".join(lines)

    proc = subprocess.run(
        [sys.executable, str(DISCORD_SEND),
         "--channel-id", "review",
         "--mention-owner",
         "--message", message],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        sys.stderr.write(f"Discord alert send failed: {proc.stderr}\n")
        return 2
    return 1


def main() -> int:
    failures = []
    for name in TOKENS:
        try:
            token = get_secret(name)
        except Exception as e:
            failures.append({"name": name, "error": f"keychain: {e}"})
            continue
        result = auth_test(token)
        if not result.get("ok"):
            failures.append({
                "name": name,
                "error": result.get("error", "unknown"),
            })

    if not failures:
        print("OK: all Slack tokens passed auth.test")
        return 0

    for f in failures:
        print(f"FAIL: {f['name']} -> {f['error']}", file=sys.stderr)

    return alert_discord(failures)


if __name__ == "__main__":
    raise SystemExit(main())
