#!/usr/bin/env python3
"""One-token Gmail reads for the context sweep (read-only).

Why: the sweep read Gmail by starting the `gws-acct` command
once per message, about 50 times per recipient. Every start reads the Keychain again (3 second
limit, one try) and renews the access token again. On a loaded machine some of those Keychain reads
timed out, which showed up as "Gmail access kept dropping"
(`system_credential_unavailable`). Nothing was wrong with the sign-in.

This module takes ONE access token per account for the whole run, through the same reviewed
supplier the guard uses (x_System/Scripts/google_token_supplier.py via google_scan.py: System
Keychain, no dialog, account proved by userinfo), keeps it in memory only, and reads Gmail over
one kept-alive connection per thread. Only GET requests: Gmail messages.list and
messages.get, and calendar calendarList and events.
It never sends, labels or writes, never prints a token and never writes one to disk.

Callers fall back to `gws-acct` when this path is unavailable, so a failure here can only
make a read slower, never skip it. Set PRIOR_CONTEXT_GMAIL_FAST=0 to turn it off.

The supplier bounds its network calls with a signal timer, which only works on the main
thread. So `prefetch()` is called once on the main thread; worker threads then reuse the
cached token.
"""
from __future__ import annotations

import http.client
import json
import os
import sys
import threading
import time
import urllib.parse
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
SCRIPTS = VAULT / "x_System/Scripts"
ENABLED = os.environ.get("PRIOR_CONTEXT_GMAIL_FAST", "1") != "0"
ATTEMPTS = 3
BACKOFF = (1, 3)
TOKEN_ATTEMPTS = 3
TOKEN_BACKOFF = (2, 5)
TRANSIENT = {408, 429, 500, 502, 503, 504}
_local = threading.local()
_state: dict = {"scan": None, "errors": {}}
_sleep = time.sleep  # patched in tests


class FastUnavailable(RuntimeError):
    """The fast path cannot answer; the caller uses gws-acct instead. Never holds a credential."""


def _scan():
    if _state["scan"] is None:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import google_scan  # noqa: E402  reviewed read-only reader, tokens in memory only
        _state["scan"] = google_scan
    return _state["scan"]


def _cached(account: str) -> bool:
    gs = _scan()
    tok = gs._tokens.get((account, gs.GMAIL_SCOPE))
    return tok is not None and tok.expires_at - time.monotonic() > 120


def _token(account: str) -> str:
    gs = _scan()
    if threading.current_thread() is not threading.main_thread() and not _cached(account):
        # The supplier can only renew on the main thread. Do not even read the Keychain here.
        raise FastUnavailable("no cached token on this thread")
    try:
        return gs.token(account, gs.GMAIL_SCOPE)
    except gs.Unavailable as e:
        raise FastUnavailable(str(e)) from None
    except Exception as e:  # noqa: BLE001  supplier refused (for example off the main thread)
        raise FastUnavailable(f"{type(e).__name__}: {e}") from None


def prefetch(accounts=("personal", "work")) -> dict:
    """Main thread only. Take one token per account, retrying a busy Keychain a few times.
    Returns {account: error text} for accounts the fast path cannot serve."""
    errors: dict = {}
    if not ENABLED:
        return {a: "fast path turned off" for a in accounts}
    if threading.current_thread() is not threading.main_thread():
        return {a: "prefetch needs the main thread" for a in accounts}
    for a in accounts:
        last = ""
        for attempt in range(TOKEN_ATTEMPTS):
            try:
                _token(a)
                last = ""
                break
            except FastUnavailable as e:
                last = str(e)
                if attempt < TOKEN_ATTEMPTS - 1:
                    _sleep(TOKEN_BACKOFF[attempt])
        if last:
            errors[a] = last
    _state["errors"] = errors
    return errors


def _conn(host: str, timeout: float):
    conns = getattr(_local, "conns", None)
    if conns is None:
        conns = _local.conns = {}
    c = conns.get(host)
    if c is None:
        c = conns[host] = _scan().FastHTTPSConnection(host, timeout=timeout)
    return c


def _drop(host: str) -> None:
    c = getattr(_local, "conns", {}).pop(host, None)
    if c is not None:
        try:
            c.close()
        except Exception:  # noqa: BLE001
            pass


def get(account: str, resource: str, query: dict | None = None, timeout: float = 25) -> dict:
    """GET https://gmail.googleapis.com/gmail/v1/users/me/<resource>. Raises FastUnavailable."""
    if not ENABLED:
        raise FastUnavailable("fast path turned off")
    gs = _scan()
    parts = urllib.parse.urlsplit(gs.GMAIL_API + resource)
    host, path = parts.hostname, parts.path
    if query:
        path += "?" + urllib.parse.urlencode(query, doseq=True)
    last = "unknown"
    for attempt in range(ATTEMPTS):
        headers = {"Authorization": "Bearer " + _token(account), "Accept": "application/json"}
        try:
            conn = _conn(host, timeout)
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200:
                return json.loads(body)
            if resp.status not in TRANSIENT:
                raise FastUnavailable(f"HTTP {resp.status}")
            last = f"HTTP {resp.status}"
            _drop(host)
        except FastUnavailable:
            raise
        except ValueError:
            raise FastUnavailable("non-JSON answer") from None
        except (http.client.HTTPException, TimeoutError, OSError) as e:
            last = f"{type(e).__name__}: {e}"
            _drop(host)
        if attempt < ATTEMPTS - 1:
            _sleep(BACKOFF[attempt])
    raise FastUnavailable(f"failed after {ATTEMPTS} attempts: {last}")


def messages_list(account: str, q: str, max_results: int, timeout: float = 25) -> dict:
    return get(account, "messages", {"q": q, "maxResults": max_results}, timeout)


def messages_get(account: str, mid: str, fmt: str = "full", timeout: float = 25) -> dict:
    return get(account, "messages/" + urllib.parse.quote(str(mid), safe=""), {"format": fmt}, timeout)


# Calendar twin. The do-not-contact screen asked many calendars two questions per
# person, and each question started `gws` and read the Keychain again: about 52 reads a person.
# On a loaded machine that tripped the Keychain breaker for every job. Same queries, one token.
_cal: dict = {}


def prefetch_calendar(accounts=("personal", "work")) -> dict:
    """Main thread only. One read-only calendar token per account. Returns {account: error}."""
    errors: dict = {}
    if not ENABLED:
        return {a: "fast path turned off" for a in accounts}
    if threading.current_thread() is not threading.main_thread():
        return {a: "prefetch needs the main thread" for a in accounts}
    gs = _scan()
    for a in accounts:
        for attempt in range(TOKEN_ATTEMPTS):
            try:
                gs.token(a, gs.CAL_SCOPE)
                _cal[a] = gs._tokens[(a, gs.CAL_SCOPE)]
                errors.pop(a, None)
                break
            except Exception as e:  # noqa: BLE001  supplier refused or the Keychain was busy
                errors[a] = f"{type(e).__name__}: {e}"
                if attempt < TOKEN_ATTEMPTS - 1:
                    _sleep(TOKEN_BACKOFF[attempt])
    return errors


def calendar_get(account: str, resource: str, query: dict | None = None, timeout: float = 25) -> dict:
    """GET https://www.googleapis.com/calendar/v3/<resource>. Raises FastUnavailable."""
    tok = _cal.get(account)
    if not ENABLED or tok is None or tok.expires_at - time.monotonic() <= 60:
        raise FastUnavailable("no calendar token for this run")
    host, path = "www.googleapis.com", "/calendar/v3/" + resource
    if query:
        path += "?" + urllib.parse.urlencode(
            {k: str(v).lower() if isinstance(v, bool) else v for k, v in query.items()}, doseq=True)
    last = "unknown"
    for attempt in range(ATTEMPTS):
        try:
            conn = _conn(host, timeout)
            conn.request("GET", path, headers={"Authorization": "Bearer " + tok.value, "Accept": "application/json"})
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200:
                return json.loads(body)
            if resp.status not in TRANSIENT and not (resp.status == 403 and b"ateLimitExceeded" in body):
                raise FastUnavailable(f"HTTP {resp.status}")
            last = f"HTTP {resp.status}"
            _drop(host)
        except FastUnavailable:
            raise
        except ValueError:
            raise FastUnavailable("non-JSON answer") from None
        except (http.client.HTTPException, TimeoutError, OSError) as e:
            last = f"{type(e).__name__}: {e}"
            _drop(host)
        if attempt < ATTEMPTS - 1:
            _sleep(BACKOFF[attempt])
    raise FastUnavailable(f"failed after {ATTEMPTS} attempts: {last}")


def main() -> int:
    """Health probe: value-free. Prints which accounts the fast path can read."""
    errs = prefetch()
    out = {}
    for a in ("personal", "work"):
        if a in errs:
            out[a] = f"unavailable: {errs[a]}"
            continue
        t0 = time.time()
        try:
            r = messages_list(a, "newer_than:1d", 1)
            out[a] = f"ok in {time.time() - t0:.1f}s ({len(r.get('messages') or [])} message listed)"
        except FastUnavailable as e:
            out[a] = f"unavailable: {e}"
    print(json.dumps(out, indent=2))
    return 0 if all(v.startswith("ok") for v in out.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
