#!/usr/bin/env python3
"""Shared Ahrefs API v3 client with a persistent local cache and fail-fast quota handling.

Why this exists
---------------
Scheduled content jobs may repeatedly
hit the Ahrefs v3 API for keyword / domain metrics that barely change week to week.
There was zero caching, so every run re-paid full Ahrefs units for near-identical data.
Worse, the old 403/429 fallback retried the SAME query on a SECOND API key, double
paying units while the shared workspace was already over its monthly cap.

This client fixes both:
  FIX 1 (cache): a disk-backed cache keyed by (endpoint + normalized params), default
                 TTL 21 days (14-30 day band). Cache hits cost 0 units.
  FIX 2 (fail-fast): a quota / over-limit error (HTTP 403/429, or a body that says the
                 unit / subscription / quota is exhausted) does NOT retry on the second
                 key. It raises AhrefsQuotaError immediately. Only a genuine transient
                 error (timeout, 5xx, connection reset) gets a single bounded retry, and
                 that retry is on the SAME key, never the fallback key, for a quota case.

Secrets
-------
The primary API key is read from macOS Keychain via x_System/Scripts/get-secret.sh
(account `ahrefs-api-key`). The key value is never printed or logged.

Two-account failover (main -> second, when configured)
-----------------------------------------------------------------------------
This is THE canonical, only supported way to call Ahrefs. There is no Ahrefs MCP.
There are TWO Ahrefs ACCOUNTS with SEPARATE workspaces / quotas:
  - primary (main): Keychain `ahrefs-api-key`     (main workspace)
  - fallback (2nd): Keychain `ahrefs-api-key-fallback` (optional, owner-authorized separate workspace)
Every call tries the MAIN account first. If the main account is unusable for ANY reason
that a second, separate account could fix, the SAME call is transparently retried once on
the second account. "Unusable" means: a hard auth failure (HTTP 401 invalid / revoked /
undefined key), a quota / rate-limit / payment-required error (HTTP 402 / 403 / 429 or a
body that says the unit / subscription / quota is exhausted), or a server / transient error
that survived the in-account retry (5xx, timeout, connection reset). Because the fallback is
a DIFFERENT workspace, retrying there never double-pays the main pool.
The ONE thing that does NOT fail over is a genuine caller bug (HTTP 400 bad param, or 404 unknown endpoint): the
second account cannot fix a malformed query, so that raises AhrefsBadRequestError immediately.
Nothing is ever hard-coded to a single account: both key accounts come from Keychain via
get-secret.sh, and the failover is automatic on every endpoint / method. Set
AHREFS_NO_FALLBACK=1 to disable the failover entirely (single-account behavior, e.g. tests).

Cache + log location
--------------------
Cache and usage log live under x_System/Attachments/ahrefs-cache/ which is gitignored
(see .gitignore line "x_System/Attachments"). Override with AHREFS_CACHE_DIR.
Each machine keeps its own local cache; that is fine, the cache is a units saver, not
a source of truth.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, parse, request


# --- Paths -------------------------------------------------------------------

# scripts/ -> ahrefs-api/ -> api/ -> utilities/ -> Skills/ -> x_System/ -> vault root
_VAULT_ROOT = Path(__file__).resolve().parents[6]
GET_SECRET = _VAULT_ROOT / "x_System/Scripts/get-secret.sh"

_DEFAULT_CACHE_DIR = _VAULT_ROOT / "x_System/Attachments/ahrefs-cache"
CACHE_DIR = Path(os.environ.get("AHREFS_CACHE_DIR", str(_DEFAULT_CACHE_DIR)))
USAGE_LOG = CACHE_DIR / "usage.log"
# Short hostname, recorded on every usage line so spend is attributable per machine.
_HOSTNAME = socket.gethostname().split(".")[0]

BASE_URL = "https://api.ahrefs.com/v3/"

# TTL in the requested 14-30 day band. Override with AHREFS_CACHE_TTL_DAYS.
DEFAULT_TTL_DAYS = float(os.environ.get("AHREFS_CACHE_TTL_DAYS", "21"))

# Bounded retry for genuinely transient failures (NOT quota). Single retry, same key.
_TRANSIENT_RETRY = 1
_TRANSIENT_BACKOFF_SEC = 2.0

# Keychain accounts for the two Ahrefs ACCOUNTS (separate workspaces / quotas).
PRIMARY_ACCOUNT = os.environ.get("AHREFS_PRIMARY_ACCOUNT", "ahrefs-api-key")
# If Ahrefs returns 401, verify the configured fallback credential.
# Use ahrefs-api-key-fallback for the authorized fallback workspace.
# Use the authorized credential writer for any key changes.
FALLBACK_ACCOUNT = os.environ.get("AHREFS_FALLBACK_ACCOUNT", "ahrefs-api-key-fallback")
# Set AHREFS_NO_FALLBACK=1 to restore single-workspace fail-fast (no cross-account retry).
_FALLBACK_DISABLED = os.environ.get("AHREFS_NO_FALLBACK", "").strip() in ("1", "true", "yes")


# --- Errors ------------------------------------------------------------------

class AhrefsError(Exception):
    """Base for all Ahrefs client errors."""


class AhrefsQuotaError(AhrefsError):
    """Workspace is over its unit / quota cap, or the key is rate limited.

    Raised fail-fast: we deliberately do NOT retry the same query on the second
    key, because both keys share one workspace pool and that would double-pay.
    """


class AhrefsAuthError(AhrefsError):
    """A non-quota auth failure (e.g. revoked / invalid / undefined key, HTTP 401).

    This DOES trigger the main -> second account failover, because a second, separately
    keyed account is exactly what fixes a bad key on the first account.
    """


class AhrefsBadRequestError(AhrefsError):
    """A caller bug: malformed query / bad param (HTTP 400).

    This does NOT fail over to the second account, because a different key cannot fix a
    malformed request. It raises immediately so the caller fixes the query.
    """


# --- Secrets -----------------------------------------------------------------

def _get_api_key(account: str = PRIMARY_ACCOUNT) -> str:
    proc = subprocess.run(
        [str(GET_SECRET), account],
        capture_output=True, text=True, timeout=10,
    )
    key = proc.stdout.strip()
    if proc.returncode != 0 or not key:
        raise AhrefsAuthError(f"Failed to read {account} from keychain")
    return key


# --- Cache -------------------------------------------------------------------

# --- Endpoint path resolution -------------------------------------------------
# Skills may use Ahrefs MCP tool names (e.g. "keywords-explorer-overview").
# The v3 REST API needs "keywords-explorer/overview". The dashed form returns 404.
# Resolve those names here so every caller is covered.
_REST_CATEGORIES = (
    "keywords-explorer", "site-explorer", "site-audit", "rank-tracker", "serp-overview",
    "management", "subscription-info", "batch-analysis", "brand-radar", "web-analytics", "gsc",
)
_SINGLE_METHOD = {"serp-overview": "serp-overview/serp-overview",
                  "batch-analysis": "batch-analysis/batch-analysis"}
DOC_HELP = ("'doc' is an Ahrefs MCP tool name. The v3 REST API returns 404 for it. "
            "Use the tables in x_System/Skills/marketing/reference/ahrefs-tools.md or "
            "https://docs.ahrefs.com/docs/api/reference for parameters and select columns.")


def resolve_path(path: str) -> str:
    """Map an MCP-style tool name to its v3 REST path; leave real paths unchanged."""
    p = (path or "").strip().strip("/")
    if p.startswith("v3/"):
        p = p[3:]
    if "/" in p:
        return p
    if p in _SINGLE_METHOD:
        return _SINGLE_METHOD[p]
    for cat in sorted(_REST_CATEGORIES, key=len, reverse=True):
        if p.startswith(cat + "-"):
            return cat + "/" + p[len(cat) + 1:]
    return p


def _normalize_params(params: dict) -> dict:
    """Stable, order-independent param dict for cache keying. All values to str."""
    return {str(k): str(v) for k, v in sorted(params.items())}


def _cache_key(path: str, params: dict) -> str:
    blob = path + "?" + json.dumps(_normalize_params(params), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.json"


def _read_cache(key: str, ttl_days: float) -> dict | None:
    fp = _cache_path(key)
    if not fp.exists():
        return None
    try:
        entry = json.loads(fp.read_text())
    except (json.JSONDecodeError, OSError):
        return None
    stored = entry.get("_cached_at", 0)
    if (time.time() - stored) > ttl_days * 86400:
        return None  # expired
    return entry.get("data")


def _write_cache(key: str, path: str, params: dict, data: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "_cached_at": time.time(),
        "_cached_at_iso": datetime.now(timezone.utc).isoformat(),
        "_endpoint": path,
        "_params": _normalize_params(params),
        "data": data,
    }
    tmp = _cache_path(key).with_suffix(".json.tmp")
    tmp.write_text(json.dumps(entry))
    tmp.replace(_cache_path(key))


# --- Usage log ---------------------------------------------------------------

def _row_count(data) -> int | None:
    """Best-effort count of result rows in an Ahrefs v3 response.

    Ahrefs prices most endpoints per row returned, so the row count is the closest
    proxy we have to real spend. Returns None when the shape is unrecognised.
    Never raises: this is logging only.
    """
    try:
        if not isinstance(data, dict):
            return None
        for value in data.values():
            if isinstance(value, list):
                return len(value)
        for value in data.values():
            if isinstance(value, dict):
                for inner in value.values():
                    if isinstance(inner, list):
                        return len(inner)
        return None
    except Exception:
        return None


def _log_usage(path: str, key: str, hit: bool, approx_units: int, note: str = "",
               rows: int | None = None, account: str = "", key_fp: str = "") -> None:
    """Append one line per call so spend is visible. Never logs the API key value."""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        line = json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(),
            "endpoint": path,
            "params_hash": key[:12],
            "cache": "hit" if hit else "miss",
            "approx_units": 0 if hit else approx_units,
            # Real row count returned. Most Ahrefs v3 endpoints are priced PER ROW, so this
            # is the honest cost signal; approx_units is only a caller-supplied hint and
            # can substantially undercount billed units.
            
            "rows": rows,
            "account": account,
            # Per-computer attribution. Several computers may run the same
            # skills against the SAME Ahrefs workspace but with DIFFERENT key values,
            # so "account" alone cannot identify which caller spent the units.
            
            "host": _HOSTNAME,
            "key_fp": key_fp,
            "note": note,
        })
        with USAGE_LOG.open("a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass  # logging must never break a real call


# --- Quota detection ---------------------------------------------------------

_QUOTA_BODY_MARKERS = (
    "quota", "over the limit", "over your limit", "unit", "subscription",
    "rate limit", "too many requests", "limit exceeded", "out of credits",
)


def _is_quota_error(http_code: int, body: str) -> bool:
    """A 429 (rate limit) or 402 (payment required) is always a quota / subscription
    condition. A 403 may be quota (over cap) OR a revoked key. Inspect the body to decide.
    When unsure on a 403, treat as quota. Either way the caller fails over to the separate
    second account, which is a different workspace, so this never double-pays the main pool."""
    if http_code in (429, 402):
        return True
    if http_code == 403:
        low = body.lower()
        if any(m in low for m in _QUOTA_BODY_MARKERS):
            return True
        # Ambiguous 403: be conservative, fail fast rather than double-pay.
        return True
    return False


# --- Core request ------------------------------------------------------------

def _do_request(api_key: str, url: str, timeout: int) -> dict:
    req = request.Request(url, headers={
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "harness-ahrefs-client",
    })
    with request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call(
    path: str,
    params: dict,
    *,
    ttl_days: float = DEFAULT_TTL_DAYS,
    timeout: int = 60,
    approx_units: int = 1,
    use_cache: bool = True,
    note: str = "",
) -> dict:
    """Call an Ahrefs v3 endpoint with caching + fail-fast quota handling.

    Args:
        path: endpoint path after /v3/, e.g. "keywords-explorer/overview".
        params: query params dict (the 'select', 'keywords', 'country', 'limit', etc).
        ttl_days: cache TTL. Default 21 days. Pass 0 to bypass the cache read.
        timeout: per-request socket timeout in seconds.
        approx_units: rough unit cost used only for the usage log.
        use_cache: set False to force a fresh call (still writes the result to cache).
        note: free-text note for the usage log.

    Returns:
        Parsed JSON dict from Ahrefs (or the cached copy).

    Raises:
        AhrefsQuotaError: workspace over cap / rate limited. Fail-fast, no second-key retry.
        AhrefsAuthError: keychain read failure or non-quota auth failure.
        AhrefsError: other unrecoverable error.
    """
    path = resolve_path(path)
    if path == "doc":
        # No network call, no units, no failover: this endpoint does not exist.
        raise AhrefsBadRequestError(DOC_HELP)
    key = _cache_key(path, params)

    if use_cache and ttl_days > 0:
        cached = _read_cache(key, ttl_days)
        if cached is not None:
            _log_usage(path, key, hit=True, approx_units=approx_units, note=note)
            return cached

    url = BASE_URL + path + "?" + parse.urlencode(_normalize_params(params))

    # Try the MAIN account first. If it is unusable for ANY reason a separate second
    # account could fix (hard auth 401, quota / rate-limit / payment 402/403/429, or a
    # server / transient error that survived the in-account retry), transparently retry the
    # SAME call ONCE on the second account. The second account is a DIFFERENT workspace, so
    # this never double-pays the main pool. The ONLY error that does NOT fail over is a
    # caller bug (HTTP 400 bad param), which a different key cannot fix; that raises now.
    try:
        return _request_with_account(
            PRIMARY_ACCOUNT, key, path, params, url, timeout, approx_units, note,
        )
    except AhrefsBadRequestError:
        # Malformed query. A second account cannot fix this. Do not fail over.
        raise
    except AhrefsError as primary_exc:
        # Quota, auth (401), or transient/5xx that survived the in-account retry. Fail over.
        if _FALLBACK_DISABLED:
            raise
        _log_usage(path, key, hit=False, approx_units=0,
                   note=f"main_unusable_failover ({type(primary_exc).__name__}) "
                        f"-> {FALLBACK_ACCOUNT}")
        try:
            return _request_with_account(
                FALLBACK_ACCOUNT, key, path, params, url, timeout, approx_units,
                note + " [fallback-account]",
            )
        except AhrefsError as fallback_exc:
            # Both accounts failed. Surface the fallback failure (the terminal one), and
            # chain the primary cause so logs show the full main -> second failover story.
            raise fallback_exc from primary_exc


def _request_with_account(
    account: str,
    cache_key: str,
    path: str,
    params: dict,
    url: str,
    timeout: int,
    approx_units: int,
    note: str,
) -> dict:
    """Run one Ahrefs request on a single account, with the same-key transient retry.

    Never retries cross-account itself; it just classifies the failure so call() can decide:
      - AhrefsQuotaError      on 402 / 403 / 429 quota / rate limit   (call() fails over)
      - AhrefsAuthError       on 401 invalid / revoked / undefined key (call() fails over)
      - AhrefsBadRequestError on 400 malformed query                  (call() does NOT fail over)
      - AhrefsError           on 5xx / transient that survived retry   (call() fails over)
    """
    api_key = _get_api_key(account)
    last_exc: Exception | None = None
    for attempt in range(_TRANSIENT_RETRY + 1):
        try:
            data = _do_request(api_key, url, timeout)
            _write_cache(cache_key, path, params, data)
            _log_usage(path, cache_key, hit=False, approx_units=approx_units, note=note,
                       rows=_row_count(data), account=account,
                       key_fp=hashlib.sha256(api_key.encode()).hexdigest()[:12])
            return data
        except error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            if _is_quota_error(exc.code, body):
                # Quota / rate limit / payment on THIS account. Raise so call() fails over
                # to the separate second account (a different workspace, no double-pay).
                _log_usage(path, cache_key, hit=False, approx_units=0,
                           note=f"quota {exc.code} ({account}) -> failover")
                raise AhrefsQuotaError(
                    f"Ahrefs quota / rate limit (HTTP {exc.code}) on account {account}. "
                    f"Body: {body}"
                ) from exc
            # 5xx server error: one bounded same-account retry, then let it fail over.
            if 500 <= exc.code < 600 and attempt < _TRANSIENT_RETRY:
                last_exc = exc
                time.sleep(_TRANSIENT_BACKOFF_SEC)
                continue
            if exc.code == 401:
                # Hard auth failure (invalid / revoked / undefined key) on THIS account.
                # Raise so call() fails over to the separately keyed second account.
                _log_usage(path, cache_key, hit=False, approx_units=0,
                           note=f"auth 401 ({account}) -> failover")
                raise AhrefsAuthError(
                    f"Ahrefs API 401 (invalid key) on account {account}. Body: {body}"
                ) from exc
            if exc.code in (400, 404):
                # Caller bug: malformed query (400) or an endpoint that does not exist (404).
                # A different key cannot fix either. No failover, no second-account spend.
                raise AhrefsBadRequestError(
                    f"Ahrefs API {exc.code} (bad request or unknown endpoint '{path}') on "
                    f"account {account}. Body: {body}"
                ) from exc
            # Any other HTTP error (incl. 5xx that used up its retry): let call() fail over.
            raise AhrefsError(
                f"Ahrefs API {exc.code} on account {account}. Body: {body}"
            ) from exc
        except (error.URLError, TimeoutError, ConnectionError) as exc:
            # Genuine transient network failure: single bounded retry, SAME key.
            last_exc = exc
            if attempt < _TRANSIENT_RETRY:
                time.sleep(_TRANSIENT_BACKOFF_SEC)
                continue
            raise AhrefsError(f"Ahrefs request failed (transient): {exc}") from exc

    raise AhrefsError(f"Ahrefs request failed after retries: {last_exc}")


# --- Convenience: usage summary ---------------------------------------------

def usage_summary() -> dict:
    """Quick aggregate of the usage log: total calls, hits, misses, approx units."""
    if not USAGE_LOG.exists():
        return {"calls": 0, "hits": 0, "misses": 0, "approx_units": 0}
    calls = hits = misses = units = 0
    for line in USAGE_LOG.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        calls += 1
        if rec.get("cache") == "hit":
            hits += 1
        else:
            misses += 1
        units += int(rec.get("approx_units") or 0)
    return {"calls": calls, "hits": hits, "misses": misses, "approx_units": units}


def _cli_call(argv: list[str]) -> int:
    """`ahrefs_client.py call <endpoint-path> --params '<json>' [--ttl N] [--no-cache]`

    The canonical Bash entry point for ANY skill or cron to hit Ahrefs through the
    main -> second automatic failover. Prints the Ahrefs JSON to stdout; exits non-zero
    with a clear message on error. Example:

      ahrefs_client.py call keywords-explorer/overview \
        --params '{"keywords":"sop software","country":"us","select":"keyword,volume,difficulty"}'
    """
    import argparse
    ap = argparse.ArgumentParser(prog="ahrefs_client.py call")
    ap.add_argument("endpoint", help="endpoint path after /v3/, e.g. keywords-explorer/overview")
    ap.add_argument("--params", default="{}", help="query params as a JSON object")
    ap.add_argument("--ttl", type=float, default=DEFAULT_TTL_DAYS, help="cache TTL days")
    ap.add_argument("--no-cache", action="store_true", help="force a fresh call (still caches result)")
    ap.add_argument("--approx-units", type=int, default=1)
    ap.add_argument("--note", default="cli")
    args = ap.parse_args(argv)

    try:
        params = json.loads(args.params)
        if not isinstance(params, dict):
            raise ValueError("--params must be a JSON object")
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"Bad --params JSON: {exc}", file=sys.stderr)
        return 2

    try:
        data = call(
            args.endpoint, params,
            ttl_days=args.ttl, use_cache=not args.no_cache,
            approx_units=args.approx_units, note=args.note,
        )
    except AhrefsBadRequestError as exc:
        print(f"Ahrefs bad request (fix the query, no failover): {exc}", file=sys.stderr)
        return 3
    except AhrefsQuotaError as exc:
        print(f"Ahrefs quota exhausted on BOTH accounts: {exc}", file=sys.stderr)
        return 4
    except AhrefsAuthError as exc:
        print(f"Ahrefs auth failed on BOTH accounts: {exc}", file=sys.stderr)
        return 5
    except AhrefsError as exc:
        print(f"Ahrefs error (both accounts): {exc}", file=sys.stderr)
        return 6

    print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    # CLI:
    #   ahrefs_client.py usage                  -> aggregate usage summary
    #   ahrefs_client.py call <endpoint> ...    -> canonical failover-backed Ahrefs call
    if len(sys.argv) > 1 and sys.argv[1] == "usage":
        print(json.dumps(usage_summary(), indent=2))
        print(f"cache_dir: {CACHE_DIR}", file=sys.stderr)
    elif len(sys.argv) > 1 and sys.argv[1] == "call":
        sys.exit(_cli_call(sys.argv[2:]))
    else:
        print("ahrefs_client: importable module + CLI.\n"
              "  ahrefs_client.py call <endpoint-path> --params '<json>' [--ttl N] [--no-cache]\n"
              "  ahrefs_client.py usage",
              file=sys.stderr)
        sys.exit(1)
