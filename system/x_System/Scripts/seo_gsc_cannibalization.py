#!/usr/bin/env python3
"""Search Console cannibalization check: run BEFORE creating any new page.

Given a target keyword and a site, pull the last 90 days of Search Console
query+page rows, keep the queries that are the keyword or a close variant
(same core words, plural or singular, extra modifier words allowed), and
aggregate them per existing page.

Recommendation:
  "refresh <url>"  an existing page already earns impressions or clicks for
                   the query above the threshold: refresh it, do not publish
                   a duplicate that splits the ranking.
  "new page OK"    nothing on the site earns meaningful visibility for it.

This is the same refresh / net-new / blocked-by-cannibalization decision the
YourCompany BOFU page skill makes in its research pre-step (GSC section),
provided as one shared, read-only call. Callers:
  - site-b new blog posts (blog-post-publish Step 2 re-validation)
  - site-b competitor alternatives cron (site_b_alternatives_run.py, before claim)
  - YourProduct compare and alternatives pages (yourproduct-web skill)
  - YourCompany BOFU pages (bofu-page research pre-step)

Read-only. Credentials: Keychain item google-seo-token through the shared
seo_credentials helper (noninteractive; a missing credential is reported as
status "unavailable", never prompted for).

CLI:
  python3 seo_gsc_cannibalization.py --site site-b --keyword "iso 9001 quality manual"
  [--days 90] [--min-impressions 100] [--min-clicks 3] [--exclude-url URL] [--json]
Exit: 0 new page OK, 1 refresh recommended, 3 Search Console unavailable, 2 usage.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

VAULT = Path(__file__).resolve().parents[2]
CRED_DIR = VAULT / "x_System/Skills/utilities/api/google-search-performance/scripts"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"

SITES = {
    "site-b": "https://site-b.example/",
    "site-b.example": "https://site-b.example/",
    "company.example": "sc-domain:company.example",
    "yourcompany": "sc-domain:company.example",
    "yc": "sc-domain:company.example",
    "yp": "sc-domain:product.example",
    "yourproduct": "sc-domain:product.example",
    "product.example": "sc-domain:product.example",
}
STOP = {"a", "an", "the", "of", "for", "to", "and", "or", "in", "on", "with", "vs", "versus",
        "best", "top", "free", "what", "is", "are", "how", "do", "does", "can", "your", "my",
        "2023", "2024", "2025", "2026", "2027"}
DEFAULT_MIN_IMPRESSIONS = 100
DEFAULT_MIN_CLICKS = 3
MAX_EXTRA_TOKENS = 4


def stem(token: str) -> str:
    t = token.lower()
    if len(t) <= 3 or not t.endswith("s") or t.endswith("ss"):
        return t
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith(("sses", "xes", "ches", "shes", "zes")):
        return t[:-2]
    return t[:-1]


def tokens(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower())]


def core(text: str) -> set[str]:
    return {t for t in tokens(text) if t not in STOP} or set(tokens(text))


def is_variant(target: str, query: str) -> bool:
    """Same core words (any order, plural or singular), at most a few extra words."""
    want, got = core(target), core(query)
    return want <= got and len(got - want) <= MAX_EXTRA_TOKENS


def property_for(site: str) -> str:
    s = site.strip().lower()
    if s.startswith(("sc-domain:", "http://", "https://")):
        return site.strip()
    if s not in SITES:
        raise ValueError(f"unknown site {site!r}; use one of {sorted(set(SITES))} or a GSC property")
    return SITES[s]


def _service():
    sys.path.insert(0, str(CRED_DIR))
    from seo_credentials import load_credentials  # noqa: E402
    from googleapiclient.discovery import build  # noqa: E402
    return build("searchconsole", "v1", credentials=load_credentials([SCOPE]), cache_discovery=False)


def fetch_rows(service, prop: str, keyword: str, days: int) -> list[dict]:
    """Query+page rows whose query contains the rarest core word (server-side
    narrowing), then the variant test runs locally."""
    words = sorted(core(keyword), key=len, reverse=True)
    if not words:
        raise ValueError("keyword has no usable words")
    end = dt.date.today() - dt.timedelta(days=2)  # GSC data lags about two days
    start = end - dt.timedelta(days=days - 1)
    anchor = words[0]
    pattern = re.escape(anchor[:-1] if len(anchor) > 4 else anchor)  # tolerate plural/singular endings
    rows, start_row = [], 0
    while True:
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(),
                "dimensions": ["query", "page"], "rowLimit": 25000, "startRow": start_row,
                "dimensionFilterGroups": [{"filters": [
                    {"dimension": "query", "operator": "includingRegex", "expression": pattern}]}]}
        resp = service.searchanalytics().query(siteUrl=prop, body=body).execute()
        batch = resp.get("rows", [])
        rows.extend(batch)
        if len(batch) < 25000:
            break
        start_row += 25000
    return rows, start.isoformat(), end.isoformat()


def analyze_rows(keyword: str, rows: list[dict], *, min_impressions=DEFAULT_MIN_IMPRESSIONS,
                 min_clicks=DEFAULT_MIN_CLICKS, exclude_urls=()) -> dict:
    excluded = {u.rstrip("/").lower() for u in exclude_urls if u}
    pages: dict[str, dict] = {}
    for r in rows:
        query, page = r["keys"]
        if not is_variant(keyword, query) or page.rstrip("/").lower() in excluded:
            continue
        p = pages.setdefault(page, {"url": page, "clicks": 0, "impressions": 0, "_pos": 0.0, "queries": []})
        p["clicks"] += r.get("clicks", 0)
        p["impressions"] += r.get("impressions", 0)
        p["_pos"] += r.get("position", 0) * r.get("impressions", 0)
        p["queries"].append({"query": query, "clicks": r.get("clicks", 0),
                             "impressions": r.get("impressions", 0),
                             "position": round(r.get("position", 0), 1)})
    ranked = []
    for p in pages.values():
        p["position"] = round(p.pop("_pos") / p["impressions"], 1) if p["impressions"] else None
        p["queries"] = sorted(p["queries"], key=lambda q: -q["impressions"])[:5]
        ranked.append(p)
    ranked.sort(key=lambda p: (-p["impressions"], -p["clicks"]))
    # A homepage earns impressions for head terms but is never the page to
    # refresh for a specific query, so it is listed but not recommended.
    qualifying = [p for p in ranked if (p["impressions"] >= min_impressions or p["clicks"] >= min_clicks)
                  and urlsplit(p["url"]).path.strip("/") != ""]
    if qualifying:
        best = qualifying[0]
        rec, decision = f"refresh {best['url']}", "refresh"
        reason = (f"{best['url']} already has {best['impressions']} impressions and {best['clicks']} clicks"
                  f" for '{keyword}' or close variants (avg position {best['position']})")
        if len(qualifying) > 1:
            reason += f"; {len(qualifying)} pages already split this query, consider merging into the best one"
    else:
        rec, decision, best = "new page OK", "new", None
        reason = (f"no page reaches {min_impressions} impressions or {min_clicks} clicks for '{keyword}'"
                  " or close variants")
    return {"status": "ok", "keyword": keyword, "decision": decision, "recommendation": rec,
            "reason": reason, "existing_pages": ranked[:10],
            "thresholds": {"min_impressions": min_impressions, "min_clicks": min_clicks}}


def check(site: str, keyword: str, *, days=90, min_impressions=DEFAULT_MIN_IMPRESSIONS,
          min_clicks=DEFAULT_MIN_CLICKS, exclude_urls=(), service=None) -> dict:
    """Shared entry point. Never raises for Search Console trouble: returns
    status 'unavailable' with the error so callers decide how to proceed."""
    prop = property_for(site)
    try:
        svc = service or _service()
        rows, start, end = fetch_rows(svc, prop, keyword, days)
    except Exception as exc:  # credential, network, API
        return {"status": "unavailable", "keyword": keyword, "property": prop, "decision": "unknown",
                "recommendation": "unverified: Search Console unavailable",
                "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    out = analyze_rows(keyword, rows, min_impressions=min_impressions, min_clicks=min_clicks,
                       exclude_urls=exclude_urls)
    out.update({"property": prop, "window": {"start": start, "end": end, "days": days},
                "rows_scanned": len(rows)})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", required=True)
    ap.add_argument("--keyword", required=True)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--min-impressions", type=int, default=DEFAULT_MIN_IMPRESSIONS)
    ap.add_argument("--min-clicks", type=int, default=DEFAULT_MIN_CLICKS)
    ap.add_argument("--exclude-url", action="append", default=[],
                    help="the page being refreshed itself, so it does not count against itself")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        r = check(args.site, args.keyword, days=args.days, min_impressions=args.min_impressions,
                  min_clicks=args.min_clicks, exclude_urls=args.exclude_url)
    except ValueError as exc:
        print(f"seo_gsc_cannibalization: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"GSC_CANNIBALIZATION {r['recommendation']}")
        print(f"  {r.get('reason') or r.get('error')}")
        for p in r.get("existing_pages", [])[:5]:
            print(f"  {p['impressions']:>6} impr {p['clicks']:>4} clicks pos {p['position']}  {p['url']}")
    return {"new": 0, "refresh": 1}.get(r["decision"], 3)


if __name__ == "__main__":
    sys.exit(main())
