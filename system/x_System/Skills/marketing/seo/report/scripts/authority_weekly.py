#!/usr/bin/env python3
"""Weekly SEO authority section for the Monday AIO Report.

Added after a request for regular SEO authority reporting: "Any change in backlinks, domain
Report domain authority alongside AI answers and
AI readiness. Include the following for each configured site:
  - Ahrefs Domain Rating, live backlinks, live referring domains, organic keywords and
    estimated organic traffic: now vs 7 days ago vs 28 days ago (Ahrefs v3 history by date)
  - Notable new and lost referring domains this week (dofollow, not spam, highest DR first)
  - Google Search Console clicks and impressions: last 7 days vs the 7 days before
    (and last 28 days vs the prior 28), ending 3 days ago because Search Console lags

Official APIs only: Ahrefs via the shared ahrefs_client, Search Console via the read-only Keychain OAuth in google-search-performance.

Usage: authority_weekly.py [--dry-run] [--message-out PATH]
  --dry-run prints the section only.
  --message-out PATH writes the section text to PATH (how ai_search_digest_weekly.py calls it).
A site that fails is shown as failed and the run exits non-zero so the digest marks it.
"""
import argparse, json, sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
sys.path.insert(0, str(VAULT / "x_System/Skills/utilities/api/ahrefs-api/scripts"))
sys.path.insert(0, str(VAULT / "x_System/Skills/utilities/api/google-search-performance/scripts"))
import ahrefs_client  # noqa: E402

SITES = [
    # (label, Ahrefs target, Search Console property)
    ("company.example", "company.example", "sc-domain:company.example"),
    ("product.example", "product.example", "sc-domain:product.example"),
    ("site-b.example", "site-b.example", "https://site-b.example/"),
]
NOTE = "authority-weekly"
GSC_LAG_DAYS = 3


def ah(path, params):
    return ahrefs_client.call(path, params, note=NOTE, approx_units=5)


def snapshot(target, d):
    ds = d.isoformat()
    dr = ah("site-explorer/domain-rating", {"target": target, "date": ds})["domain_rating"]
    bl = ah("site-explorer/backlinks-stats", {"target": target, "date": ds, "mode": "subdomains"})["metrics"]
    met = ah("site-explorer/metrics", {"target": target, "date": ds, "mode": "subdomains"})["metrics"]
    return {"dr": dr.get("domain_rating"), "backlinks": bl.get("live"),
            "refdomains": bl.get("live_refdomains"), "keywords": met.get("org_keywords"),
            "top3": met.get("org_keywords_1_3"), "traffic": met.get("org_traffic")}


def refdomain_moves(target, since, limit=3):
    out = {}
    for kind, field in (("new", "first_seen"), ("lost", "last_seen")):
        where = {"and": [{"field": field, "is": ["gte", since.isoformat()]},
                         {"field": "dofollow_links", "is": ["gt", 0]},
                         {"field": "is_spam", "is": ["eq", False]}]}
        r = ah("site-explorer/refdomains", {
            "target": target, "mode": "subdomains", "history": f"since:{since.isoformat()}",
            "select": "domain,domain_rating,first_seen,last_seen,dofollow_links",
            "where": json.dumps(where), "order_by": "domain_rating:desc", "limit": str(limit)})
        out[kind] = [(x["domain"], int(x.get("domain_rating") or 0)) for x in r.get("refdomains", [])]
    return out


_gsc = None


def gsc_service():
    global _gsc
    if _gsc is None:
        from seo_credentials import load_credentials
        from googleapiclient.discovery import build
        creds = load_credentials(["https://www.googleapis.com/auth/webmasters.readonly"])
        _gsc = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
    return _gsc


def gsc_totals(prop, start, end):
    body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dataState": "final"}
    rows = gsc_service().searchanalytics().query(siteUrl=prop, body=body).execute().get("rows", [])
    if not rows:
        return {"clicks": 0, "impressions": 0}
    return {"clicks": int(rows[0]["clicks"]), "impressions": int(rows[0]["impressions"])}


def gsc_block(prop, today):
    end = today - timedelta(days=GSC_LAG_DAYS)
    res = {}
    for n in (7, 28):
        cur = gsc_totals(prop, end - timedelta(days=n - 1), end)
        prev = gsc_totals(prop, end - timedelta(days=2 * n - 1), end - timedelta(days=n))
        res[n] = (cur, prev)
    return res


def fmt_num(v):
    if v is None:
        return "?"
    v = float(v)
    if v == int(v):
        return f"{int(v):,}"
    return f"{v:,.1f}"


def delta(now, then):
    if now is None or then is None:
        return ""
    d = float(now) - float(then)
    if d == 0:
        return "flat"
    s = f"{d:+,.0f}" if abs(d) >= 1 or d == int(d) else f"{d:+.1f}"
    if then:
        s += f" ({d / float(then) * 100:+.1f}%)"
    return s


def line(label, key, now, wk, mo):
    return f"{label}: {fmt_num(now[key])} (week {delta(now[key], wk[key])}, 28d {delta(now[key], mo[key])})"


def site_section(label, target, prop, today):
    parts = [f"**{label}**"]
    errors = []
    try:
        now, wk, mo = (snapshot(target, today), snapshot(target, today - timedelta(days=7)),
                       snapshot(target, today - timedelta(days=28)))
        parts += [line("Domain Rating", "dr", now, wk, mo),
                  line("Referring domains", "refdomains", now, wk, mo),
                  line("Backlinks", "backlinks", now, wk, mo),
                  line("Organic keywords", "keywords", now, wk, mo),
                  line("Top 3 keywords", "top3", now, wk, mo),
                  line("Est. organic traffic", "traffic", now, wk, mo)]
        mv = refdomain_moves(target, today - timedelta(days=7))
        if mv["new"]:
            parts.append("New links of note: " + ", ".join(f"{d} (DR {r})" for d, r in mv["new"]))
        if mv["lost"]:
            parts.append("Lost links of note: " + ", ".join(f"{d} (DR {r})" for d, r in mv["lost"]))
    except Exception as e:  # noqa: BLE001
        errors.append(f"{label} Ahrefs: {e}")
        parts.append("Ahrefs data failed this week.")
    try:
        g = gsc_block(prop, today)
        (c7, p7), (c28, p28) = g[7], g[28]
        parts.append(f"Google clicks, 7d: {c7['clicks']:,} ({delta(c7['clicks'], p7['clicks'])}), "
                     f"impressions {c7['impressions']:,} ({delta(c7['impressions'], p7['impressions'])})")
        parts.append(f"Google clicks, 28d: {c28['clicks']:,} ({delta(c28['clicks'], p28['clicks'])}), "
                     f"impressions {c28['impressions']:,} ({delta(c28['impressions'], p28['impressions'])})")
    except Exception as e:  # noqa: BLE001
        errors.append(f"{label} Search Console: {e}")
        parts.append("Search Console data failed this week.")
    return "\n".join(parts), errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--message-out")
    a = ap.parse_args()
    today = date.today()
    blocks, errors = [], []
    for label, target, prop in SITES:
        text, errs = site_section(label, target, prop, today)
        blocks.append(text)
        errors += errs
    msg = ("**Backlinks, Domain Rating and Google search**\n"
           "Ahrefs now vs 7 and 28 days ago. Search Console windows end 3 days ago.\n\n"
           + "\n\n".join(blocks))
    if a.message_out:
        Path(a.message_out).write_text(msg)
    print(msg)
    if errors:
        sys.exit("FAIL: " + " | ".join(e[:200] for e in errors))


if __name__ == "__main__":
    main()
