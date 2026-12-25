#!/usr/bin/env python3
"""Per-agency proxy readings from our own systems. Read only. Used by the daily run.

Sources (each reported as read or unreachable, never estimated):
  - HubSpot contacts with product_signup_delivery_source = workspace_created (one per YourProduct workspace sign-up),
    with HubSpot's own first-touch fields (hs_analytics_source, _data_1, first referrer, first url, utm_*).
  - GA4 product.example (property YOUR_GA4_PROPERTY_ID): daily sessions by session source, and the sign-up button event
    product_signup_started by session source.
Writes state/proxy_readings.json. Usage: proxies.py [--start 2026-10-01] [--end today]
"""
import argparse, collections, datetime as dt, json, os, re, subprocess, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = "__HARNESS_HOME__"
sys.path.insert(0, f"{VAULT}/x_System/Skills/utilities/api/google-search-performance/scripts")
ap = argparse.ArgumentParser(); ap.add_argument("--start", default="2026-10-01"); ap.add_argument("--end", default=dt.date.today().isoformat())
a = ap.parse_args()
OUT = {"pulled_at": dt.datetime.now().isoformat(timespec="minutes"), "window": [a.start, a.end], "sources": {}}

def bucket(p):
    """Channel a sign-up came from, from HubSpot's own first-touch fields."""
    src = (p.get("hs_analytics_source") or "").upper()
    d1 = (p.get("hs_analytics_source_data_1") or "").lower()
    ref = ((p.get("hs_analytics_first_referrer") or "") + " " + (p.get("hs_analytics_first_url") or "")).lower()
    if "utm_source=x" in ref or re.search(r"\b(t\.co|x\.com|twitter)", ref) or d1 in ("twitter", "x"): return "x"
    if "linkedin" in ref or d1 == "linkedin": return "linkedin"
    if "whatsapp" in ref or "wa.me" in ref: return "whatsapp"
    if re.search(r"tiktok|instagram|youtube", ref) or d1 in ("instagram", "youtube", "tiktok"): return "short_video"
    if src == "PAID_SOCIAL": return "meta_ads"
    if src == "AI_REFERRALS" or re.search(r"chatgpt|perplexity|gemini|claude\.ai|copilot", ref): return "ai_answers"
    if src == "ORGANIC_SEARCH": return "organic_search"
    if src == "REFERRALS": return "referral_sites"
    if src == "SOCIAL_MEDIA": return "social_other"
    if src == "DIRECT_TRAFFIC": return "direct"
    if src == "OFFLINE": return "no_source_recorded"
    return "other"

# HubSpot sign-ups
try:
    t = subprocess.run([f"{VAULT}/x_System/Scripts/get-secret.sh", "hubspot-private-app-token"], capture_output=True, text=True, timeout=30).stdout.strip()
    props = ["createdate", "hs_analytics_source", "hs_analytics_source_data_1", "hs_analytics_source_data_2",
             "hs_analytics_first_referrer", "hs_analytics_first_url", "utm_source", "utm_campaign", "product_surface", "email"]
    since = int(dt.datetime.fromisoformat(a.start).timestamp() * 1000); rows, after = [], None
    while True:
        b = {"filterGroups": [{"filters": [{"propertyName": "product_signup_delivery_source", "operator": "EQ", "value": "workspace_created"},
                                           {"propertyName": "createdate", "operator": "GTE", "value": since}]}], "properties": props, "limit": 100}
        if after: b["after"] = after
        rq = urllib.request.Request("https://api.hubapi.com/crm/v3/objects/contacts/search", data=json.dumps(b).encode(),
                                    headers={"Authorization": "Bearer " + t, "Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(rq, timeout=60).read()); rows += d["results"]
        after = d.get("paging", {}).get("next", {}).get("after")
        if not after: break
    daily = collections.defaultdict(collections.Counter)
    for r in rows:
        p = r["properties"]; em = (p.get("email") or "").lower()
        if em.endswith(("@company.example", "@product.example", "@ops.example")): continue
        daily[p["createdate"][:10]][bucket(p)] += 1
    OUT["signups_by_day_channel"] = {k: dict(v) for k, v in sorted(daily.items())}
    OUT["sources"]["hubspot"] = f"read, {len(rows)} workspace sign-ups"
except Exception as e:
    OUT["sources"]["hubspot"] = f"unreachable: {e}"

# GA4
try:
    from seo_credentials import load_credentials
    from google.auth.transport.requests import AuthorizedSession
    s = AuthorizedSession(load_credentials(["https://www.googleapis.com/auth/analytics.readonly"]))
    def rep(dims, mets, filt=None):
        b = {"dateRanges": [{"startDate": a.start, "endDate": a.end}], "dimensions": [{"name": x} for x in dims],
             "metrics": [{"name": m} for m in mets], "limit": 100000}
        if filt: b["dimensionFilter"] = filt
        r = s.post("https://analyticsdata.googleapis.com/v1beta/properties/YOUR_GA4_PROPERTY_ID:runReport", json=b).json()
        if "error" in r: raise RuntimeError(r["error"]["message"])
        return [([v["value"] for v in x["dimensionValues"]], [v["value"] for v in x["metricValues"]]) for x in r.get("rows", [])]
    sess = collections.defaultdict(dict)
    for (date, src), (n,) in rep(["date", "sessionSource"], ["sessions"]):
        sess[f"{date[:4]}-{date[4:6]}-{date[6:]}"][src] = int(n)
    clicks = collections.defaultdict(dict)
    for (date, src), (n,) in rep(["date", "sessionSource"], ["eventCount"], {"filter": {"fieldName": "eventName", "stringFilter": {"value": "product_signup_started"}}}):
        clicks[f"{date[:4]}-{date[4:6]}-{date[6:]}"][src] = int(n)
    OUT["ga4_sessions_by_day_source"] = dict(sorted(sess.items())); OUT["ga4_signup_clicks_by_day_source"] = dict(sorted(clicks.items()))
    OUT["sources"]["ga4"] = "read"
except Exception as e:
    OUT["sources"]["ga4"] = f"unreachable: {e}"

json.dump(OUT, open(os.path.join(HERE, "..", "state", "proxy_readings.json"), "w"), indent=1)
print(json.dumps(OUT["sources"]))
