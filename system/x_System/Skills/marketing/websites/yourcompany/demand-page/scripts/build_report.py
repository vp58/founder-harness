#!/usr/bin/env python3
"""Build report.md from pages.json + ranked CSVs + top_30_audit.json."""
import json
import os
import csv
from pathlib import Path

AUDIT = Path(os.environ.get("AUDIT_DIR") or Path(__file__).resolve().parent.parent)


def main():
    top30 = list(csv.DictReader(open(AUDIT / "top_30.csv")))
    audit = json.loads((AUDIT / "top_30_audit.json").read_text())
    meta = json.loads((AUDIT / "top_30_meta.json").read_text())
    agg = audit["aggregate"]

    gsc_rows = sum(1 for _ in open(AUDIT / "raw/gsc_raw.csv")) - 1
    ahrefs_rows = sum(1 for _ in open(AUDIT / "raw/ahrefs_raw.csv")) - 1

    lines = []
    lines.append("# Demand Page Audit")
    lines.append("")
    lines.append("## Inventory")
    lines.append("- Inventory source: MCP search_ai_content (type=demand-page)")
    lines.append("- Published demand pages are recorded in `pages.json` (source of truth)")
    lines.append("- Drafts are excluded from the published inventory")
    lines.append("- WP REST cross-check criteria: template=demand.php, status=publish")
    lines.append("")
    lines.append("## Traffic data quality")
    lines.append(f"- GSC rows pulled (last 90 days, paginated): {gsc_rows}")
    lines.append(f"- Ahrefs rows pulled (US, paginated): {ahrefs_rows}")
    lines.append(f"- Demand pages with GSC clicks > 0 (in sample): {meta['count_with_gsc_clicks']}")
    lines.append(f"- Demand pages with Ahrefs traffic > 0 (in sample): {meta['count_with_ahrefs_traffic']}")
    lines.append(f"- Intersection (both > 0): {meta['count_intersection']}")
    lines.append("")
    lines.append("### Interpreting traffic coverage")
    lines.append("- High-traffic root URLs may be WordPress *posts* rather than demand pages. They share root URL pattern but are excluded from `pages.json` (which is template=demand.php only).")
    lines.append("- Compare the number of pages with GSC clicks over 90 days against those with positive Ahrefs US traffic in the top-200 sample.")
    lines.append("- The MCP returns the AI-managed demand-page set. Other content types may account for a substantial share of organic traffic.")
    lines.append("")
    lines.append("## Top 30 (composite score, GSC clicks * 0.6 + Ahrefs traffic * 0.4, normalized within demand-page subset)")
    lines.append("")
    lines.append("| # | id | clicks | ahrefs | slug | title |")
    lines.append("|---|----|-------:|-------:|------|-------|")
    for i, r in enumerate(top30, 1):
        title = r["title"].replace("|", "\\|")
        lines.append(f"| {i} | {r['id']} | {r['gsc_clicks']} | {r['ahrefs_traffic']} | `{r['slug']}` | {title} |")
    lines.append("")
    lines.append("Note: the fallback ranking can include pages with zero sampled traffic when too few pages have positive traffic. Selection rule: " + meta["selection_rule"])
    lines.append("")
    lines.append("## Pattern medians across the top 30")
    lines.append(f"- Word count: {agg['median_word_count']}")
    lines.append(f"- H2 count: {agg['median_h2_count']}")
    lines.append(f"- H3 count: {agg['median_h3_count']}")
    lines.append(f"- FAQ blocks (aioseo/faq): {agg['median_faq_count']}")
    lines.append(f"- Images: {agg['median_image_count']}")
    lines.append(f"- Internal links: {agg['median_internal_link_count']}")
    lines.append(f"- External links: {agg['median_external_link_count']}")
    lines.append(f"- Slug word count: {agg['median_slug_words']}")
    lines.append(f"- SEO title length (when not templated): {agg['median_seo_title_len_when_set']}")
    lines.append(f"- SEO description length (when not templated): {agg['median_seo_description_len_when_set']}")
    lines.append("")
    lines.append("## Pattern modes")
    lines.append(f"- Most common title opener: `{agg['title_pattern_mode'][0]}` ({agg['title_pattern_mode'][1]} of 30)")
    lines.append(f"- Most common intro structure: `{agg['intro_structure_mode'][0]}` ({agg['intro_structure_mode'][1]} of 30)")
    lines.append(f"- Most common keyword intent (top_keyword): `{agg['keyword_intent_mode'][0]}` ({agg['keyword_intent_mode'][1]} of 30)")
    lines.append("")
    lines.append("### Title pattern distribution")
    for k, v in sorted(agg["title_pattern_distribution"].items(), key=lambda x: -x[1]):
        lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("### Intro structure distribution")
    for k, v in sorted(agg["intro_structure_distribution"].items(), key=lambda x: -x[1]):
        lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("### Keyword intent distribution")
    for k, v in sorted(agg["keyword_intent_distribution"].items(), key=lambda x: -x[1]):
        lines.append(f"- {k}: {v}")
    lines.append("")
    lines.append("## Block presence (% of top 30)")
    lines.append(f"- Hero image: {agg['pct_has_hero']:.0%}")
    lines.append(f"- TOC: {agg['pct_has_toc']:.0%}")
    lines.append(f"- Comparison table: {agg['pct_has_table']:.0%}")
    lines.append(f"- Ordered list: {agg['pct_has_ordered_list']:.0%}")
    lines.append(f"- Embed iframe: {agg['pct_has_iframe']:.0%}")
    lines.append(f"- CTA block (Try / Get started / Book a demo): {agg['pct_has_cta']:.0%}")
    lines.append(f"- SEO title templated (`#post_title` placeholder): {agg['pct_seo_title_templated']:.0%}")
    lines.append(f"- SEO description templated (`#post_content` placeholder): {agg['pct_seo_description_templated']:.0%}")
    lines.append("")
    lines.append("## Three comparisons between higher- and lower-ranked pages")
    lines.append("1. **Content depth**: Compare word counts and H2 and H3 counts across traffic tiers.")
    lines.append("2. **Internal linking**: Compare internal and external link counts and identify pages that route readers to templates, blog posts and other demand pages.")
    lines.append("3. **FAQ coverage**: Compare FAQ block counts and internal linking across traffic tiers, accounting for publication dates.")
    lines.append("")
    lines.append("## Three patterns to check across all ranks")
    lines.append("1. **Page structure**: Compare the prevalence of hero images, tables of contents and comparison tables.")
    lines.append("2. **Slug structure**: Measure slug length, identify noun-led and verb-led patterns, and check alignment with the primary keyword.")
    lines.append("3. **SEO metadata**: Measure how often `seo.title` uses `#post_title` and `seo.description` uses `#post_content`, and check how the template renders these placeholders.")
    lines.append("")
    lines.append("## Files in this audit")
    lines.append("- `pages.json`, published demand page inventory (source of truth)")
    lines.append("- `raw/gsc_raw.csv`, concatenated paginated GSC pulls")
    lines.append("- `raw/ahrefs_raw.csv`, concatenated paginated Ahrefs pulls")
    lines.append("- `gsc_pages.csv` / `gsc_pages.json`, GSC rows filtered to demand-page URL pattern")
    lines.append("- `ahrefs_pages.csv` / `ahrefs_pages.json`, Ahrefs rows filtered the same way")
    lines.append("- `top_100.csv`, composite-ranked top 100 demand pages with all metrics")
    lines.append("- `top_30.csv`, top 30 (selection rule in `top_30_meta.json`)")
    lines.append("- `top_30_audit.json`, per-page structural patterns + aggregated medians/modes")
    lines.append("- `scripts/build_pages.py`, fetch+filter pages.json from WP REST")
    lines.append("- `scripts/rank.py`, join + composite score + outputs (re-runnable, no args)")
    lines.append("- `scripts/audit_top_30.py`, fetch each top-30 draft, extract metrics, aggregate")
    lines.append("- `scripts/build_report.py`, regenerate this report")

    (AUDIT / "report.md").write_text("\n".join(lines))
    print(f"Wrote report.md ({len(lines)} lines)")


if __name__ == "__main__":
    main()
