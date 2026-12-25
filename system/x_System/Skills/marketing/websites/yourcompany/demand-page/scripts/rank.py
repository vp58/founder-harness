#!/usr/bin/env python3
"""Rank YourCompany demand pages by composite score (60% GSC clicks + 40% Ahrefs traffic).

Loads pages.json (source of truth), gsc raw csv, and ahrefs raw csv.
Filters out non-demand-page URLs. Joins on normalized URL (trailing slash stripped).
Writes:
  - gsc_pages.csv, gsc_pages.json (filtered, demand-only)
  - ahrefs_pages.csv, ahrefs_pages.json (filtered, demand-only)
  - top_100.csv
  - top_30.csv with intersection rule (clicks > 0 AND traffic > 0); falls back to OR if <30
"""
import csv
import json
import os
from pathlib import Path

AUDIT = Path(os.environ.get("AUDIT_DIR") or Path(__file__).resolve().parent.parent)
RAW = AUDIT / "raw"

NON_DEMAND_PATTERNS = [
    "/how-to/",
    "/templates/",
    "/help/",
    "/platform/",
    "/blog/",
    "/jobs/",
    "company.example",
]


def is_demand_url(url: str) -> bool:
    if not url:
        return False
    for p in NON_DEMAND_PATTERNS:
        if p in url:
            return False
    return True


def norm(url: str) -> str:
    if not url:
        return ""
    return url.rstrip("/").lower()


def load_pages():
    return json.loads((AUDIT / "pages.json").read_text())


def load_gsc():
    rows = []
    with open(RAW / "gsc_raw.csv", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows


def load_ahrefs():
    rows = []
    with open(RAW / "ahrefs_raw.csv", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows


def filter_demand_rows(rows, url_field):
    out = []
    seen = set()
    for r in rows:
        u = r.get(url_field, "")
        if not is_demand_url(u):
            continue
        n = norm(u)
        if n in seen:
            continue
        seen.add(n)
        out.append(r)
    return out


def to_float(v, default=0.0):
    try:
        return float(v) if v not in (None, "", "None") else default
    except (TypeError, ValueError):
        return default


def main():
    pages = load_pages()
    gsc_all = load_gsc()
    ahrefs_all = load_ahrefs()

    gsc_demand = filter_demand_rows(gsc_all, "page")
    ahrefs_demand = filter_demand_rows(ahrefs_all, "url")

    # Save filtered csv + json
    (AUDIT / "gsc_pages.json").write_text(json.dumps(gsc_demand, indent=2))
    with open(AUDIT / "gsc_pages.csv", "w", newline="") as f:
        if gsc_demand:
            w = csv.DictWriter(f, fieldnames=gsc_demand[0].keys())
            w.writeheader()
            w.writerows(gsc_demand)

    (AUDIT / "ahrefs_pages.json").write_text(json.dumps(ahrefs_demand, indent=2))
    with open(AUDIT / "ahrefs_pages.csv", "w", newline="") as f:
        if ahrefs_demand:
            w = csv.DictWriter(f, fieldnames=ahrefs_demand[0].keys())
            w.writeheader()
            w.writerows(ahrefs_demand)

    # Index by normalized URL
    gsc_idx = {norm(r["page"]): r for r in gsc_demand}
    ahrefs_idx = {norm(r["url"]): r for r in ahrefs_demand}

    # Build joined records keyed by demand pages
    joined = []
    for p in pages:
        n = norm(p["permalink"])
        g = gsc_idx.get(n, {})
        a = ahrefs_idx.get(n, {})
        joined.append({
            "id": p["id"],
            "title": p["title"],
            "slug": p["slug"],
            "permalink": p["permalink"],
            "gsc_clicks": int(to_float(g.get("clicks", 0))),
            "gsc_impressions": int(to_float(g.get("impressions", 0))),
            "gsc_ctr": to_float(g.get("ctr", 0)),
            "gsc_position": to_float(g.get("position", 0)),
            "gsc_top_keyword": g.get("top_keyword", ""),
            "ahrefs_traffic": int(to_float(a.get("sum_traffic", 0))),
            "ahrefs_top_keyword": a.get("top_keyword", ""),
            "ahrefs_top_keyword_volume": int(to_float(a.get("top_keyword_volume", 0))),
            "ahrefs_top_keyword_position": to_float(a.get("top_keyword_best_position", 0)),
            "ahrefs_keywords": int(to_float(a.get("keywords", 0))),
            "ahrefs_ur": to_float(a.get("ur", 0)),
            "ahrefs_referring_domains": int(to_float(a.get("referring_domains", 0))),
        })

    max_clicks = max((r["gsc_clicks"] for r in joined), default=0) or 1
    max_traffic = max((r["ahrefs_traffic"] for r in joined), default=0) or 1
    for r in joined:
        norm_clicks = r["gsc_clicks"] / max_clicks
        norm_traffic = r["ahrefs_traffic"] / max_traffic
        r["composite_score"] = round(norm_clicks * 0.6 + norm_traffic * 0.4, 6)

    joined.sort(key=lambda x: x["composite_score"], reverse=True)

    # top 100
    top100 = joined[:100]
    fields = list(joined[0].keys())
    with open(AUDIT / "top_100.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(top100)

    # top 30: intersection (both > 0). Fallback to OR. Final fallback to top by composite score.
    intersect = [r for r in joined if r["gsc_clicks"] > 0 and r["ahrefs_traffic"] > 0]
    note = "intersection (gsc_clicks>0 AND ahrefs_traffic>0)"
    if len(intersect) < 30:
        wider = [r for r in joined if r["gsc_clicks"] > 0 or r["ahrefs_traffic"] > 0]
        if len(wider) >= 30:
            intersect = wider
            note = (
                f"FALLBACK: only {len([r for r in joined if r['gsc_clicks']>0 and r['ahrefs_traffic']>0])} "
                "qualified for intersection; widened to OR (clicks>0 OR traffic>0)"
            )
        else:
            intersect = list(joined)  # all, sorted by composite below
            note = (
                f"DOUBLE FALLBACK: only {len(wider)} pages have any traffic in GSC or Ahrefs sample; "
                "ranking by composite score across all demand pages"
            )
    intersect.sort(key=lambda x: x["composite_score"], reverse=True)
    top30 = intersect[:30]
    with open(AUDIT / "top_30.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(top30)

    (AUDIT / "top_30_meta.json").write_text(json.dumps({
        "selection_rule": note,
        "count_with_gsc_clicks": sum(1 for r in joined if r["gsc_clicks"] > 0),
        "count_with_ahrefs_traffic": sum(1 for r in joined if r["ahrefs_traffic"] > 0),
        "count_intersection": sum(1 for r in joined if r["gsc_clicks"] > 0 and r["ahrefs_traffic"] > 0),
        "count_total_demand_pages": len(joined),
    }, indent=2))

    print(f"Joined {len(joined)} demand pages")
    print(f"Top 30 selection rule: {note}")
    print("Top 30 sample:")
    for r in top30[:5]:
        print(f"  {r['id']:>6}  clicks={r['gsc_clicks']:>4}  ahrefs={r['ahrefs_traffic']:>4}  {r['title'][:60]}")


if __name__ == "__main__":
    main()
