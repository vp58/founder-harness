#!/usr/bin/env python3
"""Fetch GA4 + GSC page metrics for a single URL."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

try:
    from googleapiclient.discovery import build
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "google-api-python-client is required. Install dependencies before using this helper."
    ) from exc


ROOT = Path(__file__).resolve().parents[6]
from seo_credentials import load_credentials as load_keychain_credentials
GA_PROPERTY = "properties/GA4_PROPERTY_ID"
GSC_SITE = "sc-domain:company.example"
SCOPES = [
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters.readonly",
]

# datetime.UTC was introduced in Python 3.11. The cron runs under the macOS
# system Python 3.9, where timezone.utc is the equivalent constant.
UTC = timezone.utc


@dataclass(frozen=True)
class Window:
    days: int
    start: date
    end: date
    previous_start: date
    previous_end: date


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Canonical page URL")
    parser.add_argument("--ga-property", default=GA_PROPERTY)
    parser.add_argument("--gsc-site", default=GSC_SITE)
    parser.add_argument("--windows", default="7,14,30,90,365")
    parser.add_argument("--pretty", action="store_true")
    return parser.parse_args()


def load_credentials() -> Credentials:
    return load_keychain_credentials(SCOPES)


def normalize_url(url: str) -> str:
    raw = url.strip()
    parsed = urlparse(raw if "://" in raw else f"https://company.example{raw if raw.startswith('/') else '/' + raw}")
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower() or "company.example"
    path = parsed.path or "/"
    if path != "/" and not path.endswith("/"):
        path += "/"
    return f"{scheme}://{netloc}{path}"


def normalize_path(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    return parsed.path or "/"


def build_window(days: int) -> Window:
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=days - 1)
    return Window(
        days=days,
        start=start,
        end=end,
        previous_start=previous_start,
        previous_end=previous_end,
    )


def pct_delta(current: float, previous: float) -> float | None:
    if previous == 0:
        if current == 0:
            return 0.0
        return None
    return round(((current - previous) / previous) * 100, 2)


def build_ga4_service(creds: Credentials):
    return build("analyticsdata", "v1beta", credentials=creds)


def build_gsc_service(creds: Credentials):
    return build("searchconsole", "v1", credentials=creds)


def ga4_window_report(service, property_name: str, path: str, window: Window) -> dict[str, Any]:
    def query(start: date, end: date) -> dict[str, Any]:
        body = {
            "dimensions": [{"name": "landingPagePlusQueryString"}],
            "metrics": [
                {"name": "sessions"},
                {"name": "totalUsers"},
                {"name": "screenPageViews"},
                {"name": "engagementRate"},
                {"name": "averageSessionDuration"},
            ],
            "dateRanges": [{"startDate": start.isoformat(), "endDate": end.isoformat()}],
            "dimensionFilter": {
                "filter": {
                    "fieldName": "landingPagePlusQueryString",
                    "stringFilter": {"matchType": "EXACT", "value": path},
                }
            },
            "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}],
            "limit": 1,
        }
        response = service.properties().runReport(property=property_name, body=body).execute()
        rows = response.get("rows", [])
        if not rows:
            return {
                "sessions": 0,
                "users": 0,
                "pageviews": 0,
                "engagement_rate": 0.0,
                "avg_session_duration": 0.0,
            }
        row = rows[0]
        return {
            "sessions": int(row["metricValues"][0]["value"]),
            "users": int(row["metricValues"][1]["value"]),
            "pageviews": int(row["metricValues"][2]["value"]),
            "engagement_rate": round(float(row["metricValues"][3]["value"]) * 100, 2),
            "avg_session_duration": round(float(row["metricValues"][4]["value"]), 2),
        }

    current = query(window.start, window.end)
    previous = query(window.previous_start, window.previous_end)
    return {
        "current": current,
        "previous": previous,
        "delta_vs_prev_pct": {
            "sessions": pct_delta(current["sessions"], previous["sessions"]),
            "pageviews": pct_delta(current["pageviews"], previous["pageviews"]),
            "users": pct_delta(current["users"], previous["users"]),
        },
    }


def gsc_window_report(service, site_url: str, page_url: str, window: Window) -> dict[str, Any]:
    def query(start: date, end: date) -> dict[str, Any]:
        body = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": ["page"],
            "rowLimit": 1,
            "dimensionFilterGroups": [
                {
                    "filters": [
                        {
                            "dimension": "page",
                            "operator": "equals",
                            "expression": page_url,
                        }
                    ]
                }
            ],
        }
        response = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
        rows = response.get("rows", [])
        if not rows:
            return {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0}
        row = rows[0]
        return {
            "clicks": round(float(row.get("clicks", 0)), 4),
            "impressions": round(float(row.get("impressions", 0)), 4),
            "ctr": round(float(row.get("ctr", 0)) * 100, 2),
            "position": round(float(row.get("position", 0)), 2),
        }

    current = query(window.start, window.end)
    previous = query(window.previous_start, window.previous_end)
    return {
        "current": current,
        "previous": previous,
        "delta_vs_prev_pct": {
            "clicks": pct_delta(current["clicks"], previous["clicks"]),
            "impressions": pct_delta(current["impressions"], previous["impressions"]),
            "ctr": pct_delta(current["ctr"], previous["ctr"]),
            "position": round(previous["position"] - current["position"], 2)
            if current["position"] and previous["position"]
            else None,
        },
    }


def gsc_query_breakout(service, site_url: str, page_url: str, window: Window) -> dict[str, Any]:
    def query(start: date, end: date) -> dict[str, dict[str, float]]:
        body = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": ["query"],
            "rowLimit": 100,
            "dimensionFilterGroups": [
                {
                    "filters": [
                        {
                            "dimension": "page",
                            "operator": "equals",
                            "expression": page_url,
                        }
                    ]
                }
            ],
        }
        response = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
        items: dict[str, dict[str, float]] = {}
        for row in response.get("rows", []):
            items[row["keys"][0]] = {
                "clicks": float(row.get("clicks", 0)),
                "impressions": float(row.get("impressions", 0)),
                "position": float(row.get("position", 0)),
            }
        return items

    current = query(window.start, window.end)
    previous = query(window.previous_start, window.previous_end)
    deltas = []
    for key in set(current) | set(previous):
        cur = current.get(key, {"clicks": 0.0, "impressions": 0.0, "position": 0.0})
        prev = previous.get(key, {"clicks": 0.0, "impressions": 0.0, "position": 0.0})
        deltas.append(
            {
                "query": key,
                "current_clicks": cur["clicks"],
                "previous_clicks": prev["clicks"],
                "click_delta": round(cur["clicks"] - prev["clicks"], 4),
                "current_impressions": cur["impressions"],
                "previous_impressions": prev["impressions"],
                "impression_delta": round(cur["impressions"] - prev["impressions"], 4),
                "current_position": round(cur["position"], 2),
                "previous_position": round(prev["position"], 2),
                "position_change": round(prev["position"] - cur["position"], 2)
                if cur["position"] and prev["position"]
                else None,
            }
        )

    winners = sorted(deltas, key=lambda item: (item["click_delta"], item["impression_delta"]), reverse=True)[:10]
    losers = sorted(deltas, key=lambda item: (item["click_delta"], item["impression_delta"]))[:10]
    return {"winners": winners, "losers": losers}


def inspect_url(service, site_url: str, page_url: str) -> dict[str, Any]:
    body = {"inspectionUrl": page_url, "siteUrl": site_url, "languageCode": "en-US"}
    response = service.urlInspection().index().inspect(body=body).execute()
    status = response.get("inspectionResult", {}).get("indexStatusResult", {})
    return {
        "verdict": status.get("verdict"),
        "coverage_state": status.get("coverageState"),
        "indexing_state": status.get("indexingState"),
        "page_fetch_state": status.get("pageFetchState"),
        "last_crawl_time": status.get("lastCrawlTime"),
        "google_canonical": status.get("googleCanonical"),
        "user_canonical": status.get("userCanonical"),
    }


def derive_index_status(inspection: dict[str, Any] | None, gsc_30: dict[str, Any]) -> str:
    if inspection and inspection.get("verdict") == "PASS":
        return "indexed"
    if inspection and inspection.get("verdict") == "FAIL":
        return "not_indexed"
    if gsc_30.get("current", {}).get("impressions", 0) > 0 or gsc_30.get("current", {}).get("clicks", 0) > 0:
        return "gsc_visible"
    return "not_yet_visible_in_gsc"


def main() -> int:
    args = parse_args()
    page_url = normalize_url(args.url)
    path = normalize_path(page_url)
    windows = [build_window(int(part)) for part in args.windows.split(",") if part.strip()]
    creds = load_credentials()
    ga4 = build_ga4_service(creds)
    gsc = build_gsc_service(creds)

    result: dict[str, Any] = {
        "url": page_url,
        "path": path,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "ga_property": args.ga_property,
        "gsc_site": args.gsc_site,
        "windows": {},
        "query_deltas_30d": {},
        "inspection": None,
        "index_status": "unknown",
        "errors": [],
    }

    for window in windows:
        key = f"days_{window.days}"
        try:
            ga_window = ga4_window_report(ga4, args.ga_property, path, window)
        except Exception as exc:  # pragma: no cover
            ga_window = {"error": str(exc)}
            result["errors"].append(f"ga4_{window.days}: {exc}")
        try:
            gsc_window = gsc_window_report(gsc, args.gsc_site, page_url, window)
        except Exception as exc:  # pragma: no cover
            gsc_window = {"error": str(exc)}
            result["errors"].append(f"gsc_{window.days}: {exc}")
        result["windows"][key] = {
            "date_range": {
                "current": [window.start.isoformat(), window.end.isoformat()],
                "previous": [window.previous_start.isoformat(), window.previous_end.isoformat()],
            },
            "ga4": ga_window,
            "gsc": gsc_window,
        }

    if "days_30" in result["windows"]:
        try:
            result["query_deltas_30d"] = gsc_query_breakout(gsc, args.gsc_site, page_url, build_window(30))
        except Exception as exc:  # pragma: no cover
            result["query_deltas_30d"] = {"error": str(exc)}
            result["errors"].append(f"gsc_queries_30: {exc}")

    try:
        result["inspection"] = inspect_url(gsc, args.gsc_site, page_url)
    except Exception as exc:  # pragma: no cover
        result["errors"].append(f"gsc_inspect: {exc}")

    gsc_30 = result["windows"].get("days_30", {}).get("gsc", {})
    result["index_status"] = derive_index_status(result["inspection"], gsc_30)

    indent = 2 if args.pretty else None
    json.dump(result, sys.stdout, indent=indent)
    if indent:
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
