#!/usr/bin/env python3
"""Daily SEO agent: evidence collector (read only).

Daily SEO evidence collector for multiple sites (company.example, site-b, and
site-c).

Pulls, per site, through official APIs only:
  - Search Console: page and query level, last 28 days vs the prior 28 (ends 3 days
    ago, Search Console lag). Losing pages with their losing queries, winning pages,
    striking-distance queries (position 4 to 15, real impressions), low-CTR top-5 rows.
  - URL Inspection on the biggest losers (index status, canonical, last crawl).
  - GA4 organic landing pages, 28 vs prior 28.
  - Ahrefs domain metrics now vs 28 days ago (small unit budget, quota guarded).
  - YourCompany search signups traced to their source (leads.py), written to leads.md.
  - HubSpot organic search contacts and demo requests (search_contacts.py), same count as Owner's
    dashboard, written to search-contacts.md.
  - AI visibility (ai_visibility.py): clicks from Google's AI answers, contacts and demo requests from AI
    assistants, 50 buyer questions, and who is named and cited instead. Written to ai-visibility.md.
  - AI answer panel (latest weekly snapshot): prompts where we are absent or tail.
  - Live technical checks on a page sample at human pace (1 request per 3 seconds):
    status, redirects, noindex, canonical, title, meta description, H1 count.

Writes x_System/Assistant/seo/daily-agent/runs/<date>/<site>.json and evidence.md.
Never writes to any site. Every failed source is recorded, never silently dropped.

Usage: collect.py [--sites company,site-b,site-c] [--date YYYY-MM-DD] [--max-tech 25]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET
import os

# If you use iCloud Drive, reads under x_System/Attachments can hang in the kernel
# for synced cache directories. Keep the Ahrefs
# cache on local disk unless the caller sets one.
os.environ.setdefault("AHREFS_CACHE_DIR", os.path.expanduser("~/.cache/ahrefs-cache-local"))
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
sys.path.insert(0, str(VAULT / "x_System/Skills/utilities/api/google-search-performance/scripts"))
sys.path.insert(0, str(VAULT / "x_System/Skills/utilities/api/ahrefs-api/scripts"))
OUT_ROOT = VAULT / "x_System/Assistant/seo/daily-agent/runs"
AIO_DIR = VAULT / "x_System/Assistant/aio-outreach/state/aeo_volatility"

SITES = {
    "yourco": {"label": "company.example", "gsc": "sc-domain:company.example", "ga4": "properties/YOUR_GA4_ID_1",
           "ahrefs": "company.example", "home": "https://company.example/",
           "sitemaps": ["https://company.example/sitemap_index.xml"]},
    "site-b": {"label": "site-b.example", "gsc": "https://site-b.example/", "ga4": "properties/YOUR_GA4_ID_2",
           "ahrefs": "site-b.example", "home": "https://site-b.example/",
           "sitemaps": ["https://site-b.example/sitemap_index.xml"]},
    "site-c": {"label": "site-c.example", "gsc": "sc-domain:site-c.example", "ga4": "properties/YOUR_GA4_ID_3",
            "ahrefs": "site-c.example", "home": "https://site-c.example/",
            "sitemaps": ["https://site-c.example/sitemap-index.xml"]},
}
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
PACE = 3.0
_last_fetch = [0.0]


def pace():
    wait = PACE - (time.time() - _last_fetch[0])
    if wait > 0:
        time.sleep(wait)
    _last_fetch[0] = time.time()


_svc = {}


def creds(scope):
    from seo_credentials import load_credentials
    return load_credentials([scope])


def gsc():
    if "gsc" not in _svc:
        from googleapiclient.discovery import build
        _svc["gsc"] = build("searchconsole", "v1",
                            credentials=creds("https://www.googleapis.com/auth/webmasters.readonly"),
                            cache_discovery=False)
    return _svc["gsc"]


def ga4():
    if "ga4" not in _svc:
        from googleapiclient.discovery import build
        _svc["ga4"] = build("analyticsdata", "v1beta",
                            credentials=creds("https://www.googleapis.com/auth/analytics.readonly"),
                            cache_discovery=False)
    return _svc["ga4"]


def windows(today):
    end = today - dt.timedelta(days=3)
    cur = (end - dt.timedelta(days=27), end)
    prev = (end - dt.timedelta(days=55), end - dt.timedelta(days=28))
    return cur, prev


def gsc_rows(prop, start, end, dims, limit=5000, filters=None):
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": dims,
            "rowLimit": limit, "dataState": "final"}
    if filters:
        body["dimensionFilterGroups"] = [{"filters": filters}]
    return gsc().searchanalytics().query(siteUrl=prop, body=body).execute().get("rows", [])


def ghost_pages(rows):
    """Pages whose clicks no person made: 5+ clicks from below position 18 and not one on a phone.

    Example: dozens of pages can show 1,000+ desktop clicks in 28 days while mobile shows thousands of
    impressions with zero clicks and Analytics logs almost no visits, yet reports misread it as growth.
    rows: Search Console rows by [page, device].
    """
    agg = {}
    for r in rows:
        g = agg.setdefault(r["keys"][0], [0, 0, 0.0, 0])
        g[0] += r["clicks"]
        g[1] += r["impressions"]
        g[2] += r["position"] * r["impressions"]
        g[3] += r["clicks"] if r["keys"][1] == "MOBILE" else 0
    return {u: int(g[0]) for u, g in agg.items() if g[0] >= 5 and g[3] == 0 and g[2] / g[1] > 18}


def gsc_section(site, today):
    prop = site["gsc"]
    cur, prev = windows(today)
    out = {"window": {"current": [str(cur[0]), str(cur[1])], "prior": [str(prev[0]), str(prev[1])]}}
    pc = {r["keys"][0]: r for r in gsc_rows(prop, *cur, ["page"])}
    pp = {r["keys"][0]: r for r in gsc_rows(prop, *prev, ["page"])}
    tot = lambda d, k: int(sum(r[k] for r in d.values()))  # noqa: E731
    out["totals"] = {"clicks_now": tot(pc, "clicks"), "clicks_prior": tot(pp, "clicks"),
                     "impr_now": tot(pc, "impressions"), "impr_prior": tot(pp, "impressions"),
                     "pages_with_clicks_now": sum(1 for r in pc.values() if r["clicks"] > 0)}
    gc = ghost_pages(gsc_rows(prop, *cur, ["page", "device"], 25000))
    gp = ghost_pages(gsc_rows(prop, *prev, ["page", "device"], 25000))
    out["ghost_clicks"] = {"now": sum(gc.values()), "prior": sum(gp.values()), "pages_now": gc,
                           "note": "take these out before saying clicks rose, and never call these pages winners"}
    deltas = []
    for url in (set(pc) | set(pp)) - set(gc):
        a, b = pc.get(url, {}), pp.get(url, {})
        deltas.append({"url": url, "clicks_now": int(a.get("clicks", 0)), "clicks_prior": int(b.get("clicks", 0)),
                       "impr_now": int(a.get("impressions", 0)), "impr_prior": int(b.get("impressions", 0)),
                       "pos_now": round(a.get("position", 0), 1) if a else None,
                       "pos_prior": round(b.get("position", 0), 1) if b else None,
                       "delta": int(a.get("clicks", 0)) - int(b.get("clicks", 0))})
    deltas.sort(key=lambda r: r["delta"])
    out["losers"] = [r for r in deltas[:15] if r["delta"] < 0]
    out["winners"] = [r for r in sorted(deltas, key=lambda r: -r["delta"])[:8] if r["delta"] > 0]
    # Query level for the top 6 losers: which queries lost the clicks, and position change.
    for r in out["losers"][:6]:
        f = [{"dimension": "page", "operator": "equals", "expression": r["url"]}]
        qc = {x["keys"][0]: x for x in gsc_rows(prop, *cur, ["query"], 200, f)}
        qp = {x["keys"][0]: x for x in gsc_rows(prop, *prev, ["query"], 200, f)}
        qd = []
        for q in set(qc) | set(qp):
            a, b = qc.get(q, {}), qp.get(q, {})
            qd.append({"query": q, "clicks_now": int(a.get("clicks", 0)), "clicks_prior": int(b.get("clicks", 0)),
                       "pos_now": round(a["position"], 1) if a else None,
                       "pos_prior": round(b["position"], 1) if b else None,
                       "impr_now": int(a.get("impressions", 0)), "impr_prior": int(b.get("impressions", 0))})
        qd.sort(key=lambda x: (x["clicks_now"] - x["clicks_prior"]))
        r["top_lost_queries"] = qd[:6]
    # Striking distance and low CTR (query + page).
    qp_rows = gsc_rows(prop, *cur, ["query", "page"], 5000)
    sd = [{"query": x["keys"][0], "url": x["keys"][1], "impr": int(x["impressions"]),
           "clicks": int(x["clicks"]), "pos": round(x["position"], 1), "ctr": round(x["ctr"], 4)}
          for x in qp_rows if 4 <= x["position"] <= 15 and x["impressions"] >= 100]
    sd.sort(key=lambda x: -x["impr"])
    out["striking_distance"] = sd[:20]
    low = [{"query": x["keys"][0], "url": x["keys"][1], "impr": int(x["impressions"]),
            "clicks": int(x["clicks"]), "pos": round(x["position"], 1), "ctr": round(x["ctr"], 4)}
           for x in qp_rows if x["position"] <= 5 and x["impressions"] >= 300 and x["ctr"] < 0.02]
    low.sort(key=lambda x: -x["impr"])
    out["low_ctr_top5"] = low[:12]
    return out


def url_inspect(prop, urls):
    res = []
    for u in urls:
        try:
            r = gsc().urlInspection().index().inspect(body={"inspectionUrl": u, "siteUrl": prop}).execute()
            ir = r.get("inspectionResult", {}).get("indexStatusResult", {})
            res.append({"url": u, "verdict": ir.get("verdict"), "coverage": ir.get("coverageState"),
                        "google_canonical": ir.get("googleCanonical"), "user_canonical": ir.get("userCanonical"),
                        "last_crawl": ir.get("lastCrawlTime"), "robots": ir.get("robotsTxtState"),
                        "indexing": ir.get("indexingState")})
        except Exception as e:  # noqa: BLE001
            res.append({"url": u, "error": str(e)[:200]})
    return res


def ga4_section(site, today):
    cur, prev = windows(today)

    def run(start, end):
        body = {"dateRanges": [{"startDate": str(start), "endDate": str(end)}],
                "dimensions": [{"name": "landingPagePlusQueryString"}],
                "metrics": [{"name": "sessions"}, {"name": "engagedSessions"}],
                "dimensionFilter": {"filter": {"fieldName": "sessionDefaultChannelGroup",
                                               "stringFilter": {"value": "Organic Search"}}},
                "limit": 2000}
        rows = ga4().properties().runReport(property=site["ga4"], body=body).execute().get("rows", [])
        return {r["dimensionValues"][0]["value"].split("?")[0]: int(r["metricValues"][0]["value"]) for r in rows}

    a, b = run(*cur), run(*prev)
    agg_a, agg_b = {}, {}
    for k, v in a.items():
        agg_a[k] = agg_a.get(k, 0) + v
    for k, v in b.items():
        agg_b[k] = agg_b.get(k, 0) + v
    d = [{"path": p, "now": agg_a.get(p, 0), "prior": agg_b.get(p, 0), "delta": agg_a.get(p, 0) - agg_b.get(p, 0)}
         for p in set(agg_a) | set(agg_b)]
    d.sort(key=lambda r: r["delta"])
    return {"organic_sessions_now": sum(agg_a.values()), "organic_sessions_prior": sum(agg_b.values()),
            "losers": [r for r in d[:10] if r["delta"] < 0],
            "winners": [r for r in sorted(d, key=lambda r: -r["delta"])[:8] if r["delta"] > 0],
            "top_now": sorted(({"path": p, "sessions": v} for p, v in agg_a.items()), key=lambda r: -r["sessions"])[:15]}


def ahrefs_section(site, today):
    # The Keychain read inside ahrefs_client can time out. Retry once.
    for attempt in (1, 2):
        try:
            return _ahrefs_once(site, today)
        except Exception:  # noqa: BLE001
            if attempt == 2:
                raise
            time.sleep(15)


def _ahrefs_once(site, today):
    import ahrefs_client
    out = {}
    for label, d in (("now", today - dt.timedelta(days=1)), ("d28", today - dt.timedelta(days=29))):
        m = ahrefs_client.call("site-explorer/metrics", {"target": site["ahrefs"], "date": d.isoformat(),
                                                         "mode": "subdomains"}, note="seo-daily-agent",
                               approx_units=5)["metrics"]
        out[label] = {"keywords": m.get("org_keywords"), "top3": m.get("org_keywords_1_3"),
                      "traffic": m.get("org_traffic")}
    return out


def aio_section(site_key):
    snaps = sorted(AIO_DIR.glob("*.json"))
    if not snaps:
        return {"error": "no AI answer snapshot found"}
    d = json.loads(snaps[-1].read_text())
    rows = d.get("rows", [])
    gaps = []
    for r in rows:
        allc = (r.get("engines") or {}).get("ALL", {})
        if allc.get("class") in ("absent", "tail"):
            gaps.append({"prompt": r.get("prompt"), "class": allc.get("class"), "rate": allc.get("rate"),
                         "phase": r.get("phase")})
    gaps.sort(key=lambda g: (g["class"] != "absent", g.get("rate") or 0))
    note = "panel measures YourCompany mentions" if site_key == "yourco" else \
        "panel covers YourCompany prompts only; no panel for this site yet"
    return {"snapshot": snaps[-1].stem, "counts": d.get("class_counts_all_engines"), "note": note,
            "gaps": gaps[:12] if site_key == "yourco" else [],
            "top_cited_competitor_domains": [x["domain"] for x in d.get("repeat_cited_domains", [])[:8]]}


def fetch(url):
    pace()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.geturl(), r.read(600_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception as e:  # noqa: BLE001
        return None, url, str(e)[:200]


def sitemap_urls(site, cap=4000):
    urls, queue, seen = [], list(site["sitemaps"]), set()
    while queue and len(urls) < cap and len(seen) < 12:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        st, _, body = fetch(sm)
        if st != 200 or not body:
            continue
        try:
            root = ET.fromstring(body.encode())
        except ET.ParseError:
            continue
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        for loc in root.iter(ns + "loc"):
            u = (loc.text or "").strip()
            if root.tag.endswith("sitemapindex"):
                queue.append(u)
            else:
                urls.append(u)
    return urls, len(seen)


def tech_check(url):
    st, final, html = fetch(url)
    r = {"url": url, "status": st, "final_url": final if final != url else None}
    if not html or st != 200:
        return r
    low = html.lower()
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    r["title"] = re.sub(r"\s+", " ", m.group(1)).strip()[:160] if m else None
    r["title_len"] = len(r["title"] or "")
    md = re.search(r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']*)', html, re.I)
    r["meta_desc_len"] = len(md.group(1)) if md else 0
    cn = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', html, re.I)
    r["canonical"] = cn.group(1) if cn else None
    r["canonical_self"] = bool(cn) and cn.group(1).rstrip("/") == (final or url).rstrip("/")
    r["noindex"] = bool(re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', html, re.I))
    r["h1_count"] = len(re.findall(r"<h1[\s>]", low))
    issues = []
    if r["noindex"]:
        issues.append("noindex")
    if not r["canonical_self"]:
        issues.append("canonical_not_self")
    if r["h1_count"] != 1:
        issues.append(f"h1_count_{r['h1_count']}")
    if not r["title"] or r["title_len"] > 65 or r["title_len"] < 20:
        issues.append(f"title_len_{r['title_len']}")
    if r["meta_desc_len"] == 0:
        issues.append("no_meta_description")
    elif r["meta_desc_len"] > 165:
        issues.append(f"meta_desc_len_{r['meta_desc_len']}")
    r["issues"] = issues
    return r


def tech_section(site, focus_urls, max_n):
    urls, maps = sitemap_urls(site)
    sample = []
    for u in focus_urls + urls[-10:] + urls[:5]:
        if u and u not in sample:
            sample.append(u)
    sample = sample[:max_n]
    checks = [tech_check(u) for u in sample]
    return {"sitemap_files": maps, "sitemap_urls": len(urls), "checked": len(checks),
            "non_200": [c for c in checks if c.get("status") != 200],
            "with_issues": [c for c in checks if c.get("issues")],
            "clean": sum(1 for c in checks if c.get("status") == 200 and not c.get("issues"))}


def section(store, name, fn):
    """Run one read source with one bounded self-healing retry."""
    started = time.time()
    errors = []
    for attempt in (1, 2):
        try:
            store[name] = fn()
            store.setdefault("_sources", {})[name] = {
                "ok": True,
                "attempts": attempt,
                "secs": round(time.time() - started, 1),
                "recovered": attempt > 1,
            }
            return
        except Exception as e:  # noqa: BLE001
            errors.append(f"{type(e).__name__}: {str(e)[:300]}")
            traceback.print_exc(file=sys.stderr)
            if attempt == 1:
                time.sleep(2)
    store.setdefault("_sources", {})[name] = {
        "ok": False,
        "attempts": 2,
        "error": errors[-1],
        "errors": errors,
        "secs": round(time.time() - started, 1),
    }


def collect(key, today, max_tech):
    import ai_visibility
    site = SITES[key]
    s = {"site": site["label"], "key": key, "date": str(today)}
    if site["gsc"]:
        section(s, "gsc", lambda: gsc_section(site, today))
        losers = [r["url"] for r in (s.get("gsc") or {}).get("losers", [])[:5]]
        if losers:
            section(s, "url_inspection", lambda: url_inspect(site["gsc"], losers))
    else:
        s.setdefault("_sources", {})["gsc"] = {
            "ok": False, "error": "no Search Console property for this site (not verified yet)"}
    section(s, "ga4", lambda: ga4_section(site, today))
    if key == "yourco":
        import leads
        import search_contacts
        section(s, "leads", lambda: leads.trace(today, gsc_rows, site["gsc"]))
        section(s, "search_contacts", lambda: search_contacts.trace(today))
        section(s, "ai_contacts", lambda: search_contacts.trace(today, search_contacts.AI))
        section(s, "ai_answers", lambda: ai_visibility.answers())
        if s.get("ai_answers"):
            section(s, "ai_sources", lambda: ai_visibility.sources_section(s["ai_answers"]["questions"], today))
            if (s.get("ai_sources") or {}).get("error"):  # no blind retry: each one spends eight answers
                s["_sources"]["ai_sources"] = {"ok": False, "attempts": 1, "error": s["ai_sources"]["error"]}
    section(s, "google_ai", lambda: ai_visibility.google_ai(site["gsc"], today))
    section(s, "ahrefs", lambda: ahrefs_section(site, today))
    section(s, "aio", lambda: aio_section(key))
    focus = [r["url"] for r in (s.get("gsc") or {}).get("losers", [])[:8]]
    if not focus and s.get("ga4"):
        base = site["home"].rstrip("/")
        focus = [base + r["path"] for r in s["ga4"].get("top_now", [])[:8] if r["path"].startswith("/")]
    section(s, "tech", lambda: tech_section(site, focus, max_tech))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sites", default="company,site-b,site-c")
    ap.add_argument("--date", default=None)
    ap.add_argument("--max-tech", type=int, default=25)
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    out_dir = OUT_ROOT / str(today)
    out_dir.mkdir(parents=True, exist_ok=True)
    failed, runs = [], {}
    for key in a.sites.split(","):
        data = runs[key.strip()] = collect(key.strip(), today, a.max_tech)
        (out_dir / f"{key}.json").write_text(json.dumps(data, indent=1, default=str))
        if data.get("leads"):
            import leads
            (out_dir / "leads.md").write_text(leads.markdown(data["leads"]))
        if data.get("search_contacts"):
            import search_contacts
            (out_dir / "search-contacts.md").write_text(search_contacts.markdown(data["search_contacts"], data.get("ai_contacts")))
        for n, v in data["_sources"].items():
            if not v["ok"]:
                failed.append(f"{data['site']} {n}: {v['error']}")
        print(f"{data['site']}: " + ", ".join(f"{n}={'ok' if v['ok'] else 'FAILED'}"
                                              for n, v in data["_sources"].items()))
    import primeindexer_weekly
    if primeindexer_weekly.due(today):  # Mondays: the week's PrimeIndexer summary
        box: dict = {}
        section(box, "primeindexer", lambda: primeindexer_weekly.write(today, out_dir / "primeindexer.md"))
        v = box["_sources"]["primeindexer"]
        print("primeindexer=" + ("ok" if v["ok"] else "FAILED"))
        if not v["ok"]:
            failed.append(f"primeindexer: {v['error']}")
    if "ps" in runs:
        import ai_visibility
        (out_dir / "ai-visibility.md").write_text(ai_visibility.markdown(
            {d["site"]: d.get("google_ai") for d in runs.values()}, runs["ps"].get("ai_contacts"),
            runs["ps"].get("ai_answers"), runs["ps"].get("ai_sources"), today))
    (out_dir / "sources.json").write_text(json.dumps({"failed": failed}, indent=1))
    print(f"wrote {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
