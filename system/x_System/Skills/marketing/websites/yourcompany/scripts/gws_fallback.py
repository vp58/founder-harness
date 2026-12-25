"""gws_fallback.py - reviewed headless Google Workspace access for the content pipeline.

Every content pipeline script that touches the master Google Sheet calls
``gws_run()``. It routes through the account wrapper
``x_System/Scripts/gws-acct`` (explicit ``work`` or ``personal`` profile) and
the headless guard ``gws-headless.py``, which mints an in-memory access token
from the System keychain bundle. It never executes the native ``gws`` binary,
never reads a ``~/.config/gws-*`` directory and can never raise a Keychain
dialog: a missing credential fails closed with exit 78.

Unattended jobs must avoid native commands that can start a
keyring process and trigger a macOS Keychain dialog. The wrapper
uses the guard, so the legacy ``sheets +read`` helper (a native gws convenience
command, not an API route) must be translated before
execution. The ``+read`` argument form is still accepted and is
translated to the reviewed ``sheets spreadsheets values get`` route.

Account order is work first, then personal, and the first profile that
succeeds is reused for the rest of the process, exactly as before. Set
``YOURCO_GWS_PROFILE=work`` (or ``personal``) to pin one profile and skip the other.
"""

from __future__ import annotations

import json
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path

VAULT_ROOT = Path(__file__).resolve().parents[6]
GWS_ACCT = VAULT_ROOT / "x_System" / "Scripts" / "gws-acct"
PROFILES = ("work", "personal")
BLOCKED = 78

# --- Transient-failure retry ----------------------------------
# A content job can publish its page successfully and then
# encounter ``google_operation_timed_out`` on the post-publish
# sheet writeback. One transient Google timeout must never cost a run that
# already did its real work, so every reviewed route now gets a small bounded
# retry. Bounded on purpose: attempts and sleeps are both capped, so the worst
# case is GWS_RETRY_ATTEMPTS * timeout + the fixed backoff, never an open hang.
GWS_RETRY_ATTEMPTS = max(1, int(os.environ.get("GWS_RETRY_ATTEMPTS", "3")))
GWS_RETRY_BACKOFF = (2, 6)  # seconds before attempt 2 and attempt 3+

# Only these are retried. A rejected route, a bad parameter or a missing
# credential fails the same way every time; retrying it just burns the clock.
TRANSIENT_MARKERS = (
    "timed_out", "timeout", "deadline", "temporarily", "try again",
    "connection reset", "connection aborted", "broken pipe", "eof occurred",
    "ssl", "429", "500", "502", "503", "504", "backenderror", "internal error",
    "rate_limit", "rateLimitExceeded", "unavailable",
)

PERMANENT_MARKERS = (
    "route_not_reviewed", "parameters_rejected",
    "json_body_rejected", "options_not_reviewed",
)


def _is_transient(result: subprocess.CompletedProcess) -> bool:
    """True when a failure is worth one more attempt."""
    if result is None or result.returncode == 0:
        return False
    blob = ((result.stderr or "") + (result.stdout or "")).lower()
    if any(marker.lower() in blob for marker in PERMANENT_MARKERS):
        return False
    if result.returncode == BLOCKED:
        # The guard refused. Credential/route problems do not heal on a retry.
        return False
    return any(marker.lower() in blob for marker in TRANSIENT_MARKERS)


def _timed_out(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args, 124, "", "google_operation_timed_out: no response within %ds" % timeout)

_active_profile: str | None = None


def _profiles() -> tuple[str, ...]:
    pinned = os.environ.get("YOURCO_GWS_PROFILE", "").strip()
    if pinned in PROFILES:
        return (pinned,)
    return PROFILES


def _clean_env() -> dict[str, str]:
    # The guard rejects inherited tokens and ignores config-dir selection;
    # hand it nothing but a home and a fixed PATH.
    return {
        "HOME": pwd.getpwuid(os.getuid()).pw_dir,
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
    }


def translate(args: list[str]) -> list[str]:
    """Map the native ``sheets +read`` helper onto the reviewed route."""
    if len(args) >= 2 and args[0] == "sheets" and args[1] == "+read":
        spreadsheet = rng = None
        i = 2
        while i < len(args):
            if args[i] == "--spreadsheet" and i + 1 < len(args):
                spreadsheet = args[i + 1]
                i += 2
            elif args[i] == "--range" and i + 1 < len(args):
                rng = args[i + 1]
                i += 2
            else:
                raise ValueError("unsupported +read option: %s" % args[i])
        if not spreadsheet or not rng:
            raise ValueError("+read needs --spreadsheet and --range")
        params = {"spreadsheetId": spreadsheet, "range": rng, "majorDimension": "ROWS"}
        return ["sheets", "spreadsheets", "values", "get",
                "--params", json.dumps(params, separators=(",", ":"))]
    if any(a.startswith("+") for a in args[:4]):
        raise ValueError("native gws helper commands are not reviewed routes")
    return list(args)


def _gws_run_once(
    args: list[str],
    timeout: int = 60,
) -> subprocess.CompletedProcess:
    """Run one reviewed Google Workspace route with work -> personal fallback.

    ``args`` is the route and its options, without a leading binary name.
    Example: ``gws_run(["sheets", "spreadsheets", "values", "get", "--params", p])``
    Legacy: ``gws_run(["sheets", "+read", "--spreadsheet", SHEET_ID, "--range", r])``

    Returns the CompletedProcess of the first profile that succeeded, or the
    last failure. Exit 78 means the guard refused (credential unavailable on
    this host, route not reviewed, or parameters rejected); the fixed reason
    is on stderr and never contains a credential.
    """
    global _active_profile

    try:
        route = translate(args)
    except ValueError as error:
        return subprocess.CompletedProcess(args, BLOCKED, "", "gws unavailable: %s" % error)

    def run(profile: str) -> subprocess.CompletedProcess:
        # A hard timeout used to raise TimeoutExpired straight out of the
        # picker, which the wrappers could only read as "the job crashed".
        # Return it as an ordinary failed result so it can be retried and,
        # if it still fails, classified honestly by the caller.
        try:
            return subprocess.run(
                ["/bin/bash", str(GWS_ACCT), profile, *route],
                capture_output=True,
                text=True,
                env=_clean_env(),
                stdin=subprocess.DEVNULL,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return _timed_out(args, timeout)

    if _active_profile:
        return run(_active_profile)

    last_result = None
    for profile in _profiles():
        result = run(profile)
        if result.returncode == 0:
            print(f"[gws-fallback] using {profile} profile via headless guard", file=sys.stderr)
            _active_profile = profile
            return result
        reason = result.stderr.strip().splitlines()[-1] if result.stderr.strip() else "exit %d" % result.returncode
        print(f"[gws-fallback] {profile} profile failed ({reason}), trying next...", file=sys.stderr)
        last_result = result
        # A rejected route or parameter set fails the same way on every
        # profile; do not burn a second token mint on it.
        if result.returncode == BLOCKED and any(
            key in result.stderr for key in ("route_not_reviewed", "parameters_rejected",
                                             "json_body_rejected", "options_not_reviewed")):
            break

    return last_result


def gws_run(
    args: list[str],
    timeout: int = 60,
    attempts: int | None = None,
) -> subprocess.CompletedProcess:
    """Run one reviewed route, retrying a transient failure a bounded number of times.

    Public entry point for every caller. Identical contract to the single
    attempt below it: returns a CompletedProcess, never raises on timeout.
    Only failures that look transient (timeout, 5xx, rate limit, reset
    connection) are retried; a refused route or a missing credential returns
    immediately. Total wall clock is bounded by attempts * timeout + backoff.
    """
    tries = GWS_RETRY_ATTEMPTS if attempts is None else max(1, attempts)
    result = None
    for attempt in range(1, tries + 1):
        result = _gws_run_once(args, timeout=timeout)
        if result is not None and result.returncode == 0:
            return result
        if attempt == tries or not _is_transient(result):
            return result
        pause = GWS_RETRY_BACKOFF[min(attempt - 1, len(GWS_RETRY_BACKOFF) - 1)]
        reason = (result.stderr or "").strip().splitlines()[-1:] or ["exit %d" % result.returncode]
        print(
            f"[gws-fallback] transient failure ({reason[0][:120]}); "
            f"retry {attempt + 1}/{tries} in {pause}s",
            file=sys.stderr,
        )
        time.sleep(pause)
    return result
