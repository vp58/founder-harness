#!/usr/bin/env python3
"""For each of the top 30 demand pages, fetch full draft via WP REST and extract patterns.

Calls /wp-json/yourco/v1/ai-demand-pages/{id} via the WP REST API directly (since this
is what the MCP wraps).
Writes top_30_audit.json with per-page metrics + an aggregated section.
"""
import json
import os
import re
import csv
import subprocess
import urllib.request
import ssl
import base64
import html
from pathlib import Path
from collections import Counter
from statistics import median

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
AUDIT = Path(os.environ.get("AUDIT_DIR") or Path(__file__).resolve().parent.parent)
USER = subprocess.check_output([GET_SECRET, "yourco-wp-username"], text=True).strip()
PWD = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()
AUTH = base64.b64encode(f"{USER}:{PWD}".encode()).decode()


def fetch_draft(post_id):
    """Fetch via WP REST. The custom AI demand page endpoint is yourco/v1/ai-demand-pages/<id>."""
    ctx = ssl.create_default_context()
    url = f"https://company.example/wp-json/yourco/v1/ai-demand-pages/{post_id}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Basic {AUTH}"},
    )
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
            return json.loads(resp.read())
    except Exception as e:
        # Fallback to standard pages endpoint
        url2 = f"https://company.example/wp-json/wp/v2/pages/{post_id}?context=edit"
        req2 = urllib.request.Request(
            url2,
            headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Basic {AUTH}"},
        )
        try:
            with urllib.request.urlopen(req2, context=ctx, timeout=30) as resp:
                return json.loads(resp.read())
        except Exception as e2:
            return {"_fetch_error": f"{e} / {e2}"}


def strip_block_comments(html_str: str) -> str:
    return re.sub(r"<!--\s*/?wp:[^>]*-->", "", html_str)


def first_n_words(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    words = text.split()
    return " ".join(words[:n])


def classify_intro(intro: str) -> str:
    s = intro.lower().strip()
    if s.endswith("?") or any(s.startswith(q) for q in ("what", "how", "why", "who", "when", "where")):
        if "?" in s[:100]:
            return "question"
    if re.search(r"\b\d{1,3}(\.\d+)?%|\$\d|\d{2,}\b", s[:200]):
        return "stat"
    if any(w in s[:120] for w in ("imagine", "picture this", "story", "once upon", "i was", "my", "when i ")):
        return "story"
    if any(w in s[:80] for w in (" is ", " are ", " refers to", "definition")):
        return "definition"
    return "other"


def classify_title(title: str) -> str:
    t = title.strip()
    tl = t.lower()
    if re.match(r"^\d+\s+", t) or re.match(r"^the\s+\d+", tl):
        return "number_listicle"
    if tl.startswith("what is") or tl.startswith("what are"):
        return "what_is"
    if tl.startswith("how to"):
        return "how_to"
    if tl.startswith("the best"):
        return "the_best"
    if "complete guide" in tl or "ultimate guide" in tl:
        return "complete_guide"
    if "vs " in tl or " vs. " in tl:
        return "comparison"
    return "other"


def classify_keyword_intent(kw: str) -> str:
    if not kw:
        return "unknown"
    kl = kw.lower()
    if " vs " in kl or " vs." in kl:
        return "comparison"
    if any(t in kl for t in ("best ", "top ", "tools", "software", "platforms", "solutions", "apps")):
        return "listicle"
    if kl.startswith("how to") or "step by step" in kl:
        return "howto"
    if kl.startswith("what is") or kl.startswith("what are") or "definition" in kl or "meaning" in kl:
        return "definition"
    return "other"


def audit_page(page_meta, draft):
    """Extract pattern metrics from one demand page draft."""
    if "_fetch_error" in draft:
        return {**page_meta, "_error": draft["_fetch_error"]}

    # Demand pages may have content in different nests
    content_html = ""
    if isinstance(draft.get("content_html"), str):
        content_html = draft["content_html"]
    elif isinstance(draft.get("content"), dict):
        content_html = draft["content"].get("rendered") or draft["content"].get("raw") or ""
    elif isinstance(draft.get("content"), str):
        content_html = draft["content"]

    title = page_meta["title"]
    seo = (
        draft.get("seo")
        or draft.get("yoast_meta")
        or {}
    )
    seo_title = ""
    seo_desc = ""
    if isinstance(seo, dict):
        seo_title = (
            seo.get("title")
            or seo.get("meta_title")
            or seo.get("og_title")
            or ""
        )
        seo_desc = (
            seo.get("description")
            or seo.get("meta_description")
            or seo.get("og_description")
            or ""
        )
    # Treat #post_title / #post_content / #site_title placeholders as "templated"
    seo_title_templated = "#post_title" in (seo_title or "") or "#site_title" in (seo_title or "")
    seo_desc_templated = "#post_content" in (seo_desc or "") or "#post_title" in (seo_desc or "")
    seo_title_effective = "" if seo_title_templated else (seo_title or "")
    seo_desc_effective = "" if seo_desc_templated else (seo_desc or "")

    # Strip block comments for cleaner text-extraction
    cleaned = strip_block_comments(content_html)
    text_only = re.sub(r"<[^>]+>", " ", cleaned)
    text_only = html.unescape(text_only)
    text_only = re.sub(r"\s+", " ", text_only).strip()
    word_count = len(text_only.split())

    h2_count = len(re.findall(r"<h2[\s>]", content_html, re.IGNORECASE))
    h3_count = len(re.findall(r"<h3[\s>]", content_html, re.IGNORECASE))
    faq_count = len(re.findall(r"<!--\s*wp:aioseo/faq", content_html, re.IGNORECASE))
    image_count = (
        len(re.findall(r"<!--\s*wp:image", content_html, re.IGNORECASE))
        + len(re.findall(r"<img\b", content_html, re.IGNORECASE))
    )
    internal_links = len(re.findall(r'href="https?://[^"]*company\.example', content_html, re.IGNORECASE))
    external_links = (
        len(re.findall(r'href="https?://', content_html, re.IGNORECASE)) - internal_links
    )

    has_toc = bool(re.search(r"table of contents|wp:yoast/table-of-contents|toc-container", content_html, re.IGNORECASE))
    has_table = bool(re.search(r"<table\b|<!--\s*wp:table", content_html, re.IGNORECASE))
    has_ordered_list = bool(re.search(r"<ol\b", content_html, re.IGNORECASE))
    has_iframe = bool(re.search(r"<iframe\b", content_html, re.IGNORECASE))
    has_cta = bool(
        re.search(
            r"try yourcompany|get started|book a demo|sign up free|start (free|your)",
            text_only,
            re.IGNORECASE,
        )
    )

    intro = first_n_words(text_only, 60)
    intro_class = classify_intro(intro)
    title_class = classify_title(title)

    slug = page_meta["slug"]
    slug_hyphens = slug.count("-")
    slug_words = len(slug.split("-"))
    first_word = slug.split("-")[0]
    verbs = {
        "create", "build", "make", "use", "choose", "find", "compare", "manage",
        "automate", "optimize", "improve", "implement", "set", "track", "design",
        "write", "what", "how", "why",
    }
    starts_with_verb = first_word in verbs

    # Hero image / featured: look for first <img> or wp:image alt
    hero_match = re.search(r'<img[^>]*alt="([^"]*)"', content_html, re.IGNORECASE)
    hero_alt = hero_match.group(1) if hero_match else ""
    has_hero = bool(hero_match)

    return {
        **page_meta,
        "word_count": word_count,
        "h2_count": h2_count,
        "h3_count": h3_count,
        "faq_count": faq_count,
        "image_count": image_count,
        "internal_link_count": internal_links,
        "external_link_count": max(external_links, 0),
        "has_toc": has_toc,
        "has_table": has_table,
        "has_ordered_list": has_ordered_list,
        "has_iframe": has_iframe,
        "has_cta": has_cta,
        "intro_first_60w": intro,
        "intro_structure": intro_class,
        "title_pattern": title_class,
        "slug_hyphens": slug_hyphens,
        "slug_words": slug_words,
        "slug_starts_with_verb": starts_with_verb,
        "seo_title_len": len(seo_title_effective),
        "seo_description_len": len(seo_desc_effective),
        "seo_title_templated": seo_title_templated,
        "seo_description_templated": seo_desc_templated,
        "has_hero": has_hero,
        "hero_alt": hero_alt[:150],
    }


def main():
    with open(AUDIT / "top_30.csv") as f:
        top30 = list(csv.DictReader(f))

    audits = []
    for row in top30:
        post_id = int(row["id"])
        meta = {
            "id": post_id,
            "title": row["title"],
            "slug": row["slug"],
            "permalink": row["permalink"],
            "gsc_clicks": int(row["gsc_clicks"]),
            "ahrefs_traffic": int(row["ahrefs_traffic"]),
            "ahrefs_top_keyword": row.get("ahrefs_top_keyword", ""),
            "gsc_top_keyword": row.get("gsc_top_keyword", ""),
        }
        print(f"Auditing id={post_id}: {meta['title'][:60]}")
        draft = fetch_draft(post_id)
        result = audit_page(meta, draft)
        result["keyword_intent"] = classify_keyword_intent(
            result.get("ahrefs_top_keyword") or result.get("gsc_top_keyword")
        )
        audits.append(result)

    # Aggregate metrics
    def med(field):
        vals = [r[field] for r in audits if isinstance(r.get(field), (int, float))]
        return median(vals) if vals else None

    def mode_of(field):
        c = Counter(r.get(field) for r in audits if r.get(field) is not None)
        return c.most_common(1)[0] if c else (None, 0)

    aggregate = {
        "count": len(audits),
        "median_word_count": med("word_count"),
        "median_h2_count": med("h2_count"),
        "median_h3_count": med("h3_count"),
        "median_faq_count": med("faq_count"),
        "median_image_count": med("image_count"),
        "median_internal_link_count": med("internal_link_count"),
        "median_external_link_count": med("external_link_count"),
        "median_slug_words": med("slug_words"),
        "median_seo_title_len_when_set": median(
            [r["seo_title_len"] for r in audits if r["seo_title_len"] > 0]
        ) if any(r["seo_title_len"] > 0 for r in audits) else None,
        "median_seo_description_len_when_set": median(
            [r["seo_description_len"] for r in audits if r["seo_description_len"] > 0]
        ) if any(r["seo_description_len"] > 0 for r in audits) else None,
        "pct_seo_title_templated": sum(1 for r in audits if r.get("seo_title_templated")) / len(audits),
        "pct_seo_description_templated": sum(1 for r in audits if r.get("seo_description_templated")) / len(audits),
        "pct_has_toc": sum(1 for r in audits if r.get("has_toc")) / len(audits),
        "pct_has_table": sum(1 for r in audits if r.get("has_table")) / len(audits),
        "pct_has_ordered_list": sum(1 for r in audits if r.get("has_ordered_list")) / len(audits),
        "pct_has_iframe": sum(1 for r in audits if r.get("has_iframe")) / len(audits),
        "pct_has_cta": sum(1 for r in audits if r.get("has_cta")) / len(audits),
        "pct_has_hero": sum(1 for r in audits if r.get("has_hero")) / len(audits),
        "title_pattern_mode": mode_of("title_pattern"),
        "intro_structure_mode": mode_of("intro_structure"),
        "keyword_intent_mode": mode_of("keyword_intent"),
        "title_pattern_distribution": dict(Counter(r.get("title_pattern") for r in audits)),
        "intro_structure_distribution": dict(Counter(r.get("intro_structure") for r in audits)),
        "keyword_intent_distribution": dict(Counter(r.get("keyword_intent") for r in audits)),
    }

    out = {"aggregate": aggregate, "pages": audits}
    (AUDIT / "top_30_audit.json").write_text(json.dumps(out, indent=2))
    print("\nAggregate:")
    for k, v in aggregate.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
