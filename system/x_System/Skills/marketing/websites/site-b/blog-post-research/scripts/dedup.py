#!/usr/bin/env python3
"""Dedup a candidate post against the existing Site B Blog Posts inventory.

Three-pass check:
  1. Slug match: exact OR within-1-edit Levenshtein against existing slugs
  2. Title trigram overlap: max Jaccard over character-trigrams; >= 0.6 -> REVIEW
  3. Live WP search: search_ai_content via WP REST returning near-matches

Used by:
  - blog-post-research skill (per-candidate dedup before queueing)
  - blog-post-publish skill (re-dedup at draft time, in case research is stale)

CLI:
  python3 dedup.py check --slug what-is-process-engineering \\
    --title "What Is Process Engineering?"

Returns JSON:
  {
    "verdict": "PASS" | "REVIEW" | "FAIL",
    "reasons": ["..."],
    "matches": [{"slug": "...", "url": "...", "score": 0.8}],
    "passes": {"slug_pass": "PASS|FAIL", "trigram_pass": "PASS|REVIEW", "live_pass": "PASS|REVIEW"}
  }
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

# Reuse refresh skill's site_b_auth helper for credentials
REFRESH_SCRIPTS = Path("__HARNESS_HOME__/x_System/Skills/marketing/websites/site-b/blog-refresh/scripts")
sys.path.insert(0, str(REFRESH_SCRIPTS))
from site_b_auth import get_secret  # noqa: E402

SHEET_ID = "GOOGLE_FILE_ID"
SHEET_TAB = "Blog Posts"
GWS_ENV = {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": str(Path.home() / ".config/gws-work")}
WP_BASE = "https://site-b.example/wp-json/wp/v2"

TRIGRAM_REVIEW_THRESHOLD = 0.6
TRIGRAM_FAIL_THRESHOLD = 0.85


def gws_read(range_: str) -> list[list]:
    """Read a range from the Blog Posts sheet.

    For unattended runs, avoid CLI authentication that requires interaction
    or depends on an unlocked keyring. Interactive authentication
    can stall automation. Use an approved token supplier and the
    Sheets v4 REST helper instead, which is bounded and noninteractive.
    """
    sys.path.insert(0, "__HARNESS_HOME__/x_System/Skills/marketing/aio-outreach/scripts")
    import sheets_rest  # noqa: E402
    return sheets_rest.values_get(SHEET_ID, range_).get("values", [])


def normalize_slug(s: str) -> str:
    return re.sub(r"[^a-z0-9-]", "", s.strip().lower().replace("_", "-"))


def trigrams(s: str) -> set:
    s = re.sub(r"\s+", " ", s.lower().strip())
    s = re.sub(r"[^a-z0-9 ]", "", s)
    s = f"  {s}  "
    return {s[i:i+3] for i in range(len(s) - 2)}


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def levenshtein_le_1(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs = sum(1 for x, y in zip(a, b) if x != y)
        return diffs <= 1
    short, long_ = (a, b) if la < lb else (b, a)
    i = j = mismatches = 0
    while i < len(short) and j < len(long_):
        if short[i] == long_[j]:
            i += 1
            j += 1
        else:
            mismatches += 1
            if mismatches > 1:
                return False
            j += 1
    return True


def slug_pass(candidate_slug: str, existing_slugs: list[str]) -> tuple[str, list[dict]]:
    cs = normalize_slug(candidate_slug)
    matches = []
    for es in existing_slugs:
        if not es:
            continue
        es_norm = normalize_slug(es)
        if levenshtein_le_1(cs, es_norm):
            matches.append({"slug": es, "score": 1.0 if cs == es_norm else 0.95})
    return ("FAIL" if matches else "PASS", matches)


def trigram_pass(candidate_title: str, existing_titles: list[str], existing_slugs: list[str]) -> tuple[str, list[dict]]:
    if not candidate_title:
        return ("PASS", [])
    cand_grams = trigrams(candidate_title)
    if not cand_grams:
        return ("PASS", [])
    hits = []
    for title, slug in zip(existing_titles, existing_slugs):
        score = jaccard(cand_grams, trigrams(title))
        if score >= TRIGRAM_REVIEW_THRESHOLD:
            hits.append({"slug": slug, "title": title, "score": round(score, 3)})
    if not hits:
        return ("PASS", [])
    hits.sort(key=lambda h: -h["score"])
    top = hits[0]["score"]
    verdict = "FAIL" if top >= TRIGRAM_FAIL_THRESHOLD else "REVIEW"
    return (verdict, hits[:5])


def wp_search(query: str) -> list[dict]:
    user = get_secret("site-b-wp-username")
    pw = get_secret("site-b-wp-app-password")
    qs = urllib.parse.urlencode({"search": query, "per_page": 10, "status": "publish"})
    url = f"{WP_BASE}/posts?{qs}"
    req = urllib.request.Request(url, headers={
        "Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode(),
        "User-Agent": "site-b-blog-post-research-dedup/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read())
        return data if isinstance(data, list) else []
    except Exception:
        return []


def live_pass(candidate_title: str, candidate_slug: str) -> tuple[str, list[dict]]:
    if not candidate_title:
        return ("PASS", [])
    hits = wp_search(candidate_title)
    matches = []
    cand_grams = trigrams(candidate_title)
    for h in hits:
        title = (h.get("title", {}) or {}).get("rendered", "")
        slug = h.get("slug", "")
        score = jaccard(cand_grams, trigrams(title))
        if score >= TRIGRAM_REVIEW_THRESHOLD or normalize_slug(slug) == normalize_slug(candidate_slug):
            matches.append({"slug": slug, "url": h.get("link", ""), "title": title, "score": round(score, 3)})
    if matches:
        top = max(m["score"] for m in matches)
        verdict = "FAIL" if top >= TRIGRAM_FAIL_THRESHOLD else "REVIEW"
        return (verdict, matches[:5])
    return ("PASS", [])


def cmd_check(slug: str, title: str) -> int:
    rows = gws_read(f"{SHEET_TAB}!A2:D")  # post_id, slug, url, title
    existing_slugs = [r[1] if len(r) > 1 else "" for r in rows]
    existing_titles = [r[3] if len(r) > 3 else "" for r in rows]

    sp_v, sp_m = slug_pass(slug, existing_slugs)
    tp_v, tp_m = trigram_pass(title, existing_titles, existing_slugs)
    lp_v, lp_m = live_pass(title, slug)

    # Aggregate verdict: any FAIL -> FAIL; any REVIEW -> REVIEW; else PASS
    severity = {"PASS": 0, "REVIEW": 1, "FAIL": 2}
    verdict_int = max(severity[sp_v], severity[tp_v], severity[lp_v])
    verdict = {0: "PASS", 1: "REVIEW", 2: "FAIL"}[verdict_int]

    reasons = []
    if sp_v != "PASS":
        reasons.append(f"slug collision: {sp_m[0]['slug']!r}")
    if tp_v != "PASS":
        reasons.append(f"title trigram match: {tp_m[0]['slug']!r} ({tp_m[0]['score']})")
    if lp_v != "PASS":
        reasons.append(f"live WP search match: {lp_m[0].get('url') or lp_m[0].get('slug')} ({lp_m[0]['score']})")

    matches = []
    seen = set()
    for src in (sp_m, tp_m, lp_m):
        for m in src:
            key = m.get("slug") or m.get("url")
            if key not in seen:
                matches.append(m)
                seen.add(key)

    print(json.dumps({
        "verdict": verdict,
        "reasons": reasons,
        "matches": matches[:5],
        "passes": {"slug_pass": sp_v, "trigram_pass": tp_v, "live_pass": lp_v},
    }, indent=2))
    return 0 if verdict == "PASS" else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check")
    p.add_argument("--slug", required=True)
    p.add_argument("--title", required=True)
    args = ap.parse_args()
    if args.cmd == "check":
        return cmd_check(args.slug, args.title)
    return 1


if __name__ == "__main__":
    sys.exit(main())
