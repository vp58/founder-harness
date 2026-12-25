#!/usr/bin/env python3
"""Ranking-query preservation guard for blog refreshes.

A refresh must never strip a term a page already ranks for. Before a rewrite,
pull the page's ranking queries from Google Search Console. After the rewrite,
compare the ORIGINAL html with the NEW html and FAIL when a ranking query that
the original covered in a prominent slot (title, SEO title, H1, H2/H3, intro)
is no longer covered in any prominent slot, or when its exact phrase vanished
from the body.

Fails closed: if Search Console cannot be read, the result is FAIL, because an
unchecked refresh can silently drop ranking traffic.

Library use:
    from seo_ranking_query_guard import ranking_queries, compare
CLI:
    seo_ranking_query_guard.py --site https://site-b.example/ --url <page> \
        --old-html old.html --new-html new.html [--old-title T] [--new-title T]
Exit 0 PASS, 1 FAIL, 2 usage error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmlmod
import json
import re
import sys
from pathlib import Path

GSC_SCRIPTS = Path(__file__).resolve().parents[1] / "Skills/utilities/api/google-search-performance/scripts"
AHREFS_SCRIPTS = Path(__file__).resolve().parents[1] / "Skills/utilities/api/ahrefs-api/scripts"
AHREFS_PS_GSC_PROJECT_ID = "YOUR_AHREFS_PROJECT_ID"
STOP = set("a an and are as at be by can do does for from how i in is it its of on or the to what when where which who why with you your vs".split())
MIN_IMPRESSIONS = 10
MAX_POSITION = 30.0
TOP_N = 15


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = []
    for w in words:
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # crude singular so "templates" matches "template"
        out.append(w)
    return out


def slots(html: str, title: str = "", seo_title: str = "") -> dict[str, str]:
    h = html or ""
    heads = " ".join(re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", h, re.S | re.I))
    text = re.sub(r"<[^>]+>", " ", h)
    text = htmlmod.unescape(re.sub(r"\s+", " ", text))
    intro = " ".join(text.split()[:150])
    heads = htmlmod.unescape(re.sub(r"<[^>]+>", " ", heads))
    return {
        "prominent": " ".join([title or "", seo_title or "", heads, intro]),
        "body": text,
    }


def covered(query: str, text: str) -> bool:
    q = set(tokens(query))
    return bool(q) and q.issubset(set(tokens(text)))


def phrase_in(query: str, text: str) -> bool:
    return " ".join(tokens(query)) in " ".join(tokens(text))


def _ranking_queries_google(site: str, url: str, end: dt.date, days: int) -> list[dict]:
    sys.path.insert(0, str(GSC_SCRIPTS))
    from seo_credentials import load_credentials  # noqa: E402
    from googleapiclient.discovery import build  # noqa: E402

    start = end - dt.timedelta(days=days)
    svc = build("searchconsole", "v1", credentials=load_credentials(["https://www.googleapis.com/auth/webmasters.readonly"]))
    body = {
        "startDate": start.isoformat(), "endDate": end.isoformat(),
        "dimensions": ["query"], "rowLimit": 200,
        "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "equals", "expression": url}]}],
    }
    rows = svc.searchanalytics().query(siteUrl=site, body=body).execute().get("rows", [])
    keep = [
        {"query": r["keys"][0], "clicks": r["clicks"], "impressions": r["impressions"], "position": round(r["position"], 1)}
        for r in rows if r["impressions"] >= MIN_IMPRESSIONS and r["position"] <= MAX_POSITION
    ]
    keep.sort(key=lambda r: (-r["clicks"], -r["impressions"]))
    return keep[:TOP_N]


def _ranking_queries_ahrefs_gsc(url: str, end: dt.date, days: int) -> list[dict]:
    """Read the same connected GSC evidence through Ahrefs GSC Insights.

    This is an equivalent, zero-unit Search Console source for the YourCompany
    project, not an Ahrefs organic-keyword estimate. It is used only
    when the direct Google OAuth path is unavailable and still fails closed if
    the connected-project call cannot be completed.
    """
    sys.path.insert(0, str(AHREFS_SCRIPTS))
    import ahrefs_client  # noqa: E402

    start = end - dt.timedelta(days=days)
    data = ahrefs_client.call(
        "gsc/keywords",
        {
            "project_id": AHREFS_PS_GSC_PROJECT_ID,
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
            "search_type": "web",
            "where": json.dumps({"field": "top_url", "is": ["eq", url]}),
            "limit": "250",
        },
        ttl_days=1,
        approx_units=0,
        note="seo-ranking-query-guard-gsc-fallback",
    )
    rows = data.get("keywords", [])
    keep = [
        {
            "query": r["keyword"],
            "clicks": r.get("clicks") or 0,
            "impressions": r.get("impressions") or 0,
            "position": round(float(r.get("position") or 0), 1),
        }
        for r in rows
        if (r.get("impressions") or 0) >= MIN_IMPRESSIONS
        and 0 < float(r.get("position") or 0) <= MAX_POSITION
    ]
    keep.sort(key=lambda r: (-r["clicks"], -r["impressions"]))
    return keep[:TOP_N]


def ranking_queries(site: str, url: str, end: dt.date | None = None, days: int = 90) -> list[dict]:
    end = end or (dt.date.today() - dt.timedelta(days=3))
    try:
        return _ranking_queries_google(site, url, end, days)
    except Exception as google_error:
        try:
            return _ranking_queries_ahrefs_gsc(url, end, days)
        except Exception as ahrefs_error:
            raise RuntimeError(
                "both direct Google Search Console and Ahrefs GSC Insights are unavailable "
                f"(google={type(google_error).__name__}; ahrefs={type(ahrefs_error).__name__})"
            ) from None


def compare(queries: list[dict], old: dict[str, str], new: dict[str, str]) -> list[dict]:
    lost = []
    for q in queries:
        qq = q["query"]
        why = []
        if covered(qq, old["prominent"]) and not covered(qq, new["prominent"]):
            why.append("dropped from title/headings/intro")
        if phrase_in(qq, old["body"]) and not phrase_in(qq, new["body"]):
            why.append("exact phrase removed from body")
        if why:
            lost.append({**q, "why": "; ".join(why)})
    return lost


def run(site, url, old_html, new_html, old_title="", new_title="", old_seo="", new_seo="", end=None) -> dict:
    try:
        qs = ranking_queries(site, url, end=end)
    except Exception as e:  # fail closed
        return {"name": "ranking_queries_preserved", "status": "FAIL",
                "details": f"could not read Search Console ranking queries, refresh blocked: {e}"}
    if not qs:
        return {"name": "ranking_queries_preserved", "status": "PASS",
                "details": "page has no ranking queries above threshold"}
    lost = compare(qs, slots(old_html, old_title, old_seo), slots(new_html, new_title, new_seo))
    if lost:
        detail = "; ".join(f"'{l['query']}' ({l['clicks']:.0f} clicks, pos {l['position']}): {l['why']}" for l in lost)
        return {"name": "ranking_queries_preserved", "status": "FAIL",
                "details": f"refresh removed ranking query terms. Restore them before publish: {detail}", "lost": lost}
    return {"name": "ranking_queries_preserved", "status": "PASS",
            "details": f"all {len(qs)} ranking queries still covered: " + ", ".join(q["query"] for q in qs[:8])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--old-html", required=True)
    ap.add_argument("--new-html", required=True)
    ap.add_argument("--old-title", default="")
    ap.add_argument("--new-title", default="")
    ap.add_argument("--old-seo-title", default="")
    ap.add_argument("--new-seo-title", default="")
    a = ap.parse_args()
    res = run(a.site, a.url, Path(a.old_html).read_text(), Path(a.new_html).read_text(),
              a.old_title, a.new_title, a.old_seo_title, a.new_seo_title)
    print(json.dumps(res, indent=2))
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
