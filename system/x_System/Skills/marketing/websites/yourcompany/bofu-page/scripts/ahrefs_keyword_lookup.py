#!/usr/bin/env python3
"""Ahrefs keyword lookup via direct API. Fallback when MCP tools are unavailable.

Usage:
    ahrefs_keyword_lookup.py overview "sop compliance software"
    ahrefs_keyword_lookup.py matching-terms "sop compliance software"
    ahrefs_keyword_lookup.py related-terms "sop compliance software"
    ahrefs_keyword_lookup.py search-suggestions "sop compliance software"
    ahrefs_keyword_lookup.py volume-history "sop compliance software"

Reads the API key from macOS Keychain (harness-secret / ahrefs-api-key) via the
shared cached client (utilities/api/ahrefs-api/scripts/ahrefs_client.py).

Caching: identical (endpoint + params) queries within the cache TTL (~21 days) return
from a local disk cache and cost 0 Ahrefs units.

Quota: on an over-cap / rate-limit (HTTP 403/429 quota) error the client FAILS FAST and
does NOT retry the same query on the fallback key (both keys share one workspace pool;
retrying would double-pay). This script then exits non-zero with a clear quota message.

Outputs JSON to stdout.
"""

import argparse
import json
import sys
from pathlib import Path

# Vault root: scripts/ -> bofu-page/ -> yourcompany/ -> websites/ -> marketing/ ->
# Skills/ -> x_System/ -> vault root. Then add the shared client to the path.
_VAULT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(_VAULT_ROOT / "x_System/Skills/utilities/api/ahrefs-api/scripts"))

import ahrefs_client  # noqa: E402


ENDPOINT_MAP = {
    "overview": {
        "path": "keywords-explorer/overview",
        "select": "keyword,volume,difficulty,cpc,global_volume,traffic_potential,parent_topic,intents",
    },
    "matching-terms": {
        "path": "keywords-explorer/matching-terms",
        "select": "keyword,volume,difficulty,cpc,traffic_potential,intents",
    },
    "related-terms": {
        "path": "keywords-explorer/related-terms",
        "select": "keyword,volume,difficulty,cpc,traffic_potential,intents",
    },
    "search-suggestions": {
        "path": "keywords-explorer/search-suggestions",
        "select": "keyword,volume,difficulty,cpc,traffic_potential",
    },
    "volume-history": {
        "path": "keywords-explorer/volume-history",
        "select": "keyword,volume_monthly",
    },
}


def ahrefs_request(endpoint: str, keyword: str, country: str = "us", limit: int = 50) -> dict:
    cfg = ENDPOINT_MAP.get(endpoint)
    if not cfg:
        raise SystemExit(f"Unknown endpoint: {endpoint}. Available: {', '.join(ENDPOINT_MAP)}")

    params = {
        "select": cfg["select"],
        "keywords": keyword,
        "country": country,
        "limit": str(limit),
    }
    try:
        return ahrefs_client.call(
            cfg["path"], params, approx_units=1,
            note=f"bofu_keyword_lookup:{endpoint}",
        )
    except ahrefs_client.AhrefsQuotaError as exc:
        # Fail fast: workspace over cap. Do not double-pay on the second key.
        raise SystemExit(f"Ahrefs quota exhausted (fail-fast, no second-key retry): {exc}")
    except ahrefs_client.AhrefsError as exc:
        raise SystemExit(f"Ahrefs error: {exc}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("endpoint", choices=list(ENDPOINT_MAP))
    ap.add_argument("keyword")
    ap.add_argument("--country", default="us")
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()

    result = ahrefs_request(args.endpoint, args.keyword, args.country, args.limit)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
