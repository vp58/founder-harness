# Ahrefs API (shared cached client, the ONLY supported way to call Ahrefs)

`scripts/ahrefs_client.py` is the single canonical path for EVERY Ahrefs call, from any skill,
script, or cron. Route all callers through this
client so primary-to-fallback failover applies consistently when a second account is configured.

Call it from Python (`import ahrefs_client; ahrefs_client.call(path, params)`) or from Bash:

```
python3 scripts/ahrefs_client.py call keywords-explorer/overview \
  --params '{"keywords":"sop software","country":"us","select":"keyword,volume,difficulty"}'
```

It tries the MAIN account first and, if that account is unusable for ANY reason a second
account could fix (HTTP 401 auth, 402/403/429 quota / rate limit / payment, or a 5xx /
transient error that survived the in-account retry), transparently retries the SAME call on
the SECOND account. Only a genuine caller bug (HTTP 400 bad param) does not fail over. Both
keys come from Keychain; nothing is hard-coded to one account.

It also prevents two recurring sources of waste:

1. Zero caching. Daily content crons re-researched the same keyword / domain metrics every
   run, paying full Ahrefs units for data that barely changes week to week.
2. Double-spend on the fallback. The old 403/429 handler retried the SAME query on a SECOND
   API key that shared ONE workspace pool, so when the workspace was over its monthly cap the
   retry just paid units twice for a query that was always going to fail. (This is now solved
   correctly: see Two-account fallback below. The retry only happens on a SEPARATE-workspace
   account, so it never double-pays the exhausted pool.)

## What it does

- **Local disk cache** keyed by a sha256 of (endpoint + normalized params). Default TTL 21
  days (override `AHREFS_CACHE_TTL_DAYS`). On a cache hit it returns the stored JSON and
  spends 0 Ahrefs units.
- **Automatic main -> second account failover on every call.** If the main account is
  unusable for ANY reason a second account could fix (HTTP 401 auth; 402/403/429 quota /
  rate limit / payment or a body mentioning quota / unit / subscription; or a 5xx / transient
  error that survived the one in-account retry), the SAME call is retried once on the separate
  second account (a different workspace / quota, so no double-pay). If BOTH accounts fail it
  raises the terminal error (`AhrefsQuotaError` / `AhrefsAuthError` / `AhrefsError`). The one
  error that does NOT fail over is a caller bug (HTTP 400 bad param -> `AhrefsBadRequestError`),
  since a different key cannot fix a malformed query. Set `AHREFS_NO_FALLBACK=1` to disable the
  failover (single-account behavior, e.g. tests).
- **Usage logging.** Every call appends one JSON line (endpoint, params hash, cache hit/miss,
  approx units) to the usage log so spend is visible. `ahrefs_client.py usage` prints an
  aggregate.
- **Secrets / two accounts.** Reads the API key from macOS Keychain via
  `x_System/Scripts/get-secret.sh`. There are TWO Ahrefs accounts with SEPARATE workspaces:
  primary `ahrefs-api-key` (main workspace) and fallback `ahrefs-api-key-2` (smaller plan,
  separate workspace). Override the account names with `AHREFS_PRIMARY_ACCOUNT` /
  `AHREFS_FALLBACK_ACCOUNT`. Key values are never printed or logged.

## Cache + log location

Default: `x_System/Attachments/ahrefs-cache/` (gitignored via the `x_System/Attachments`
rule, so it never bloats the vault git tree). Per machine, local; the cache is a units saver,
not a source of truth. Override with `AHREFS_CACHE_DIR`. The usage log is
`<cache dir>/usage.log`.

## Public interface

```python
import ahrefs_client
data = ahrefs_client.call(
    "keywords-explorer/overview",            # endpoint path after /v3/
    {"keywords": "sop compliance software",  # query params
     "country": "us", "limit": "50",
     "select": "keyword,volume,difficulty"},
    ttl_days=21,        # optional, default 21
    timeout=60,         # optional
    approx_units=1,     # optional, for the usage log
    note="my-caller",   # optional, for the usage log
)
# Raises ahrefs_client.AhrefsQuotaError on over-cap / rate limit (fail-fast, no 2nd key).
# Raises ahrefs_client.AhrefsAuthError / AhrefsError on other failures.
```

## Callers wired to it

Every Ahrefs caller now goes through this client (no MCP). Python importers:

- `marketing/websites/yourcompany/bofu-page/scripts/ahrefs_keyword_lookup.py`
- `marketing/websites/yourcompany/page-performance/scripts/fetch_ahrefs_keywords.py`
- `marketing/channels/youtube/publish/scripts/keyword_title.py`

Skills that call the `ahrefs_client.py call <endpoint> --params '<json>'` Bash CLI:

- `marketing/websites/site-b/blog-post-research/SKILL.md` (+ its cron runner)
- `marketing/websites/site-b/blog-post-publish/SKILL.md`
- `marketing/seo/*` (via the `marketing/reference/ahrefs-tools.md` endpoint reference) and
  `marketing/meta-ads/SKILL.md`

On a terminal error (both accounts failed) the CLI exits non-zero with a clear message.

## No MCP

If troubleshooting an Ahrefs MCP wrapper (`@ahrefs/mcp`, `mcp__ahrefs__*`), check whether it
sends `Bearer undefined` by exporting `AHREFS_API_KEY` when the package reads `API_KEY` and
had no failover. This client is now the only supported path, so the main -> second failover
applies to every Ahrefs call across every skill and cron.

## Note on the workspace cap

If the primary workspace reaches its monthly cap,
use a second account as a fallback only if the owner has authorized it and configured
the fallback credential for a separate workspace.
When the primary is over cap, verify that calls reach the
authorized fallback account and return the requested
keyword data. Use a separate workspace for independent quota.
double-pay bug. Keep the primary as default so the fallback's smaller quota is held in
reserve for over-cap periods.

## Cost model and the row-limit lever

Measure usage over the relevant billing cycle against the live subscription endpoint:

- Real cost averaged far more than one unit per successful call, not the `approx_units=1`
  the usage log used to record. Most Ahrefs v3 endpoints are priced PER ROW RETURNED.
- `bofu-page/scripts/ahrefs_keyword_lookup.py` and
  `page-performance/scripts/fetch_ahrefs_keywords.py` both default to `limit=50`.
  That default, not the number of calls, is what sets the bill.
- If the downstream research only reads the top ~10 rows, dropping the default from
  50 to 10 cuts those endpoints by roughly 80 percent, taking measured consumption of
  well below the current monthly level.

This has NOT been changed. Confirm how deep the research steps actually read before
touching the default: silently starving BOFU research is worse than the bill.

The 21 day disk cache is NOT the problem. Over that same cycle there were no redundant paid
calls: every paid call was a distinct query, so zero redundant paid fetches. Adding more
caching saves nothing.

## Tracking usage when multiple keys share a workspace

Each computer may hold its own `ahrefs-api-key` in its own keychain, and different
keys can bill the same workspace. On one set-up a single computer's
second background listener accounted for most of the
units burned in the Aug cycle, invisibly. Every usage log line now records `host` and
`key_fp` so this is attributable going forward.
