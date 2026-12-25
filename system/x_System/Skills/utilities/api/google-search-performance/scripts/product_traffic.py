#!/usr/bin/env python3
"""product.example traffic from GA4 (property GA4_PROPERTY_ID, stream G-XXXXXXXXXX, timezone America/Los_Angeles).

Read-only. Uses google-seo-token through seo_credentials.py (no prompts).
Usage: python3 product_traffic.py [--start today] [--end today]
Prints: daily users, hourly users (Pacific hours), source/medium, pages, events
(product_signup_started = signup button clicks), and realtime last-30-minute users.
Standard reports lag a few hours; realtime covers the last 30 minutes.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from seo_credentials import load_credentials
from google.auth.transport.requests import AuthorizedSession

P = "properties/GA4_PROPERTY_ID"
ap = argparse.ArgumentParser(); ap.add_argument("--start", default="today"); ap.add_argument("--end", default="today")
a = ap.parse_args()
s = AuthorizedSession(load_credentials(["https://www.googleapis.com/auth/analytics.readonly"]))

def run(title, dims, mets, start, end, lim=25, order=None):
    b = {"dateRanges": [{"startDate": start, "endDate": end}], "dimensions": [{"name": d} for d in dims],
         "metrics": [{"name": m} for m in mets], "limit": lim}
    if order: b["orderBys"] = [{"metric": {"metricName": order}, "desc": True}]
    r = s.post(f"https://analyticsdata.googleapis.com/v1beta/{P}:runReport", json=b).json()
    print("==", title)
    if "error" in r: print(r["error"]["message"]); return
    for row in r.get("rows", []):
        print(" ", [v["value"] for v in row["dimensionValues"]], [v["value"] for v in row["metricValues"]])

run("daily users (14 days)", ["date"], ["activeUsers", "sessions"], "14daysAgo", "today", 20)
run("hourly (Pacific)", ["dateHour"], ["activeUsers", "sessions"], a.start, a.end, 100)
run("source / medium", ["sessionSourceMedium"], ["sessions", "activeUsers"], a.start, a.end, 25, "sessions")
run("pages", ["pagePath"], ["screenPageViews", "activeUsers"], a.start, a.end, 20, "screenPageViews")
run("events", ["eventName"], ["eventCount", "totalUsers"], a.start, a.end, 25, "eventCount")
r = s.post(f"https://analyticsdata.googleapis.com/v1beta/{P}:runRealtimeReport", json={"metrics": [{"name": "activeUsers"}]}).json()
print("== realtime last 30 min users:", (r.get("rows") or [{"metricValues": [{"value": "0"}]}])[0]["metricValues"][0]["value"])
