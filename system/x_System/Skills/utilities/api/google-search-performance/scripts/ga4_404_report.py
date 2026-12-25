#!/usr/bin/env python3
"""Report GA4 traffic that actually hit a 404, per URL.

WHY: A single URL can serve both a live page and an error page.
In this example, the WordPress error template
sets a distinct <title> ("Page not found ..."), and GA4 stores it in pageTitle,
so a 404 view IS separable from a real view on the same path. No property
change and no site change is needed, only the right query.

Usage:
  python3 ga4_404_report.py --start 2026-04-01 --end 2026-08-26
  python3 ga4_404_report.py --path client-onboarding-template --start ... --end ...
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

from seo_credentials import load_credentials
SCOPES = ["https://www.googleapis.com/auth/analytics.readonly",
          "https://www.googleapis.com/auth/webmasters.readonly"]
DEFAULT_PROPERTY = "properties/GA4_PROPERTY_ID"   # company.example
NOT_FOUND_TITLE = "Page not found"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--property", default=DEFAULT_PROPERTY)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--path", help="only paths containing this substring")
    ap.add_argument("--exclude", default="/how-to/", help="path substring to exclude")
    ap.add_argument("--title", default=NOT_FOUND_TITLE)
    ap.add_argument("--by-month", action="store_true")
    ap.add_argument("--limit", type=int, default=200)
    a = ap.parse_args()

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = load_credentials(SCOPES)
    data = build("analyticsdata", "v1beta", credentials=creds)

    exprs = [{"filter": {"fieldName": "pageTitle",
                         "stringFilter": {"matchType": "CONTAINS", "value": a.title}}}]
    if a.path:
        exprs.append({"filter": {"fieldName": "pagePath",
                                 "stringFilter": {"matchType": "CONTAINS", "value": a.path}}})
    if a.exclude:
        exprs.append({"notExpression": {"filter": {"fieldName": "pagePath",
                      "stringFilter": {"matchType": "CONTAINS", "value": a.exclude}}}})

    dims = ["yearMonth"] if a.by_month else ["pagePath"]
    body = {"dimensions": [{"name": d} for d in dims],
            "metrics": [{"name": "sessions"}, {"name": "screenPageViews"}],
            "dateRanges": [{"startDate": a.start, "endDate": a.end}],
            "dimensionFilter": {"andGroup": {"expressions": exprs}},
            "limit": a.limit,
            "orderBys": [{"dimension": {"dimensionName": "yearMonth"}}] if a.by_month
                        else [{"metric": {"metricName": "sessions"}, "desc": True}]}
    r = data.properties().runReport(property=a.property, body=body).execute()
    rows = r.get("rows", [])
    if not rows:
        print("No 404-titled traffic matched.")
        return 0
    for row in rows:
        key = " | ".join(v["value"] for v in row["dimensionValues"])
        s, v = (m["value"] for m in row["metricValues"])
        print(f"{key}\tsessions={s}\tviews={v}")
    print(f"-- distinct rows: {r.get('rowCount')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
