#!/usr/bin/env python3
"""Fetch Ahrefs organic keyword data for one exact URL.

Uses the shared cached client (utilities/api/ahrefs-api/scripts/ahrefs_client.py):
  - Identical (URL + params) queries within the cache TTL (~21 days) return from a
    local disk cache and cost 0 Ahrefs units.
  - On an over-cap / rate-limit quota error (HTTP 403/429 quota) the client FAILS FAST
    and does NOT retry the same query on the fallback key (both keys share one
    workspace pool; retrying would double-pay). This script then exits non-zero.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "x_System/Skills/utilities/api/ahrefs-api/scripts"))

import ahrefs_client  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--country", default="us")
    parser.add_argument("--limit", default="50")
    return parser.parse_args()


def summarize(rows: list[dict]) -> dict:
    if not rows:
        return {
            "trend": "unknown",
            "top_keyword": "",
            "best_position": None,
            "sum_traffic": 0,
            "keyword_count": 0,
            "note": "Ahrefs returned no organic keywords for the exact URL.",
        }
    top = rows[0]
    positions = [
        float(row["best_position"])
        for row in rows
        if row.get("best_position") not in (None, "")
    ]
    return {
        "trend": "current_snapshot",
        "top_keyword": top.get("keyword", ""),
        "best_position": top.get("best_position"),
        "sum_traffic": sum(float(row.get("sum_traffic") or 0) for row in rows),
        "keyword_count": len(rows),
        "best_observed_position": min(positions) if positions else None,
        "top_keywords": rows[:10],
        "note": "Ahrefs direct exact-URL organic keyword snapshot.",
    }


def main() -> int:
    args = parse_args()
    params = {
        "target": args.url,
        "mode": "exact",
        "protocol": "https",
        "date": args.date,
        "country": args.country,
        "select": "keyword,volume,best_position,sum_traffic,keyword_difficulty,is_informational,is_commercial,is_transactional",
        "order_by": "sum_traffic:desc",
        "limit": args.limit,
    }
    try:
        raw = ahrefs_client.call(
            "site-explorer/organic-keywords", params, timeout=90,
            approx_units=1, note="page_performance:organic-keywords",
        )
    except ahrefs_client.AhrefsQuotaError as exc:
        raise SystemExit(f"Ahrefs quota exhausted (fail-fast, no second-key retry): {exc}")
    except ahrefs_client.AhrefsError as exc:
        raise SystemExit(f"Ahrefs error: {exc}")

    rows = raw.get("keywords", [])
    result = {
        "source": "ahrefs_api_v3",
        "target": args.url,
        "date": args.date,
        "country": args.country,
        "rows": rows,
        "summary": summarize(rows),
        "raw_row_count": len(rows),
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
