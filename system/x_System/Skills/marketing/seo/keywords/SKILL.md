---
name: seo-keywords
description: Keyword research and opportunity discovery. Cluster-first methodology with intent scoring, traffic potential, and zero-volume strategies.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.1
last_updated: 2026-09-25
exportable: true
---

# Sub-skill: Keyword Research

Discover new keyword opportunities using cluster-first methodology. Scores by traffic potential, business value, and difficulty. Identifies intent, clusters related terms, and expands the per-product keyword database.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Keywords Explorer section)
- `registry.md` (resolve product slug)
- `content/{slug}-seo-keywords.md` (existing keyword DB)
- `positioning/{slug}-positioning.md` (for business relevance scoring)

Read state: `x_System/Assistant/seo/_state.json`

## Key Concepts

### Traffic Potential > Raw Volume

Traffic Potential is the sum of organic traffic the #1 ranking page receives from ALL keywords it ranks for. It reflects total traffic a page can capture, not just searches for one term. Always use Traffic Potential as the primary sizing metric.

### Keyword Clustering

Group related keywords into single content targets based on SERP overlap and intent:

- **SERP-based clustering**: Keywords that share 3+ of the same URLs in their top 10 results belong in the same cluster. Most reliable method because it reflects Google's actual understanding of intent.
- **Intent grouping**: Keywords with the same intent (informational, commercial, transactional, navigational) cluster naturally.

Create 5 comprehensive pieces that each rank for multiple related terms instead of 20 separate thin articles. This builds topical authority faster.

### Business Potential (Ahrefs 0-3)

Ahrefs scores topics 0-3 on how easy it is to pitch your product while covering the keyword. Prioritize topics scoring 2 or 3.

### Zero-Volume Keywords

Keywords showing zero search volume in tools can represent emerging trends and niche interests. 70% of all search traffic comes from long-tail keywords. These offer first-mover advantages.

## Workflow

1. Load existing keyword DB from `content/{slug}-seo-keywords.md`
2. Take top seed keywords from each category in the DB
3. **Discovery phase**:
   - Call `keywords-explorer-matching-terms` for each seed (use `terms=questions` for question-based keywords)
   - Call `keywords-explorer-related-terms` with seeds for "also rank for" expansion
   - Call `keywords-explorer-search-suggestions` for long-tail and autocomplete queries
4. **Enrichment phase**:
   - Call `keywords-explorer-overview` for volume, KD, CPC, traffic potential, intents
   - Note: `volume` costs 10 units, `difficulty` 10 units, `traffic_potential` 10 units, `intents` 10 units per keyword
   - Use `volume_monthly_history` sparingly (2 units per month, 50-unit minimum) for trend analysis on top candidates
5. **Gap analysis**:
   - Call `site-explorer-organic-keywords` on top 3 competitors to find keywords they rank for that the product does not
   - Use `where` filter: `{"field": "position", "is": ["lte", 20]}` to focus on their strongest terms
6. **Cluster and score**: Group by SERP overlap and intent, then score each cluster:

### 2x Outlier Boost

After base scoring, check GSC (or Ahrefs organic pages) for the target site: any keyword cluster containing a page whose 28-day clicks are at least 2x the site median gets a score boost, and that page's sibling keyword variants (vs/alternative/best/template/calculator forms) are surfaced first in the output. Proven outliers seed the next batch; note the seeding page beside each boosted row.

### Scoring Framework

Score each keyword cluster on three dimensions (1-10 each), then sum:

| Dimension | Scoring Logic |
|-----------|--------------|
| Traffic Potential | 1-10 based on total Traffic Potential across all clustered keywords |
| Difficulty (inverse) | KD 10 = score 9, KD 40 = score 3 |
| Business Value | 1-10 based on how directly the topic drives conversions (Ahrefs Business Potential 0-3 maps to 1/4/7/10) |

Priority Score = Traffic Potential Score + Difficulty Score + Business Value. A KD-20 keyword with high business value outranks a KD-5 keyword about an irrelevant topic.

7. **Intent classification**: Tag each cluster with primary intent using Ahrefs `intents` field:
   - `is_informational`: Educational content (blog posts, guides)
   - `is_commercial`: Comparison/evaluation content (vs pages, best-of lists)
   - `is_transactional`: Purchase-ready (product pages, pricing pages)
   - `is_navigational`: Brand-related (feature pages, documentation)

8. **Zero-click risk assessment**: For top clusters, call `serp-overview` to check if AI Overviews appear. Keywords with AI Overviews have 83% zero-click rate (position 1 CTR drops to 0.016%). Flag as High/Medium/Low zero-click risk. For high-risk keywords, recommend structuring content for AI citation rather than organic click-through.
8b. **AI answer stability (AIO targets only)**: if a keyword has a matching HubSpot-tracked prompt, read its class from the latest `marketing/aio-outreach/scripts/aeo_volatility.py --save` snapshot: `core` (YourCompany named on 80%+ of days: defend, no new spend), `tail` (named sometimes: highest ROI, prioritize), `absent` (never named: longer bet, needs several third-party citation surfaces). Report it per engine (ChatGPT and Gemini separately) with the 95% interval, never a single-day check, and flag keywords with no tracked prompt as unmeasured. Method: aio-outreach skill "AEO volatility method".
9. Present top 30 opportunities with full data including zero-click risk and AI answer class
10. On approval, append new keywords to `content/{slug}-seo-keywords.md` with cluster tags

## Ahrefs Tools Used

- `keywords-explorer-matching-terms` - Exact and phrase match discovery. Use `terms=questions` for question queries.
- `keywords-explorer-related-terms` - "Also rank for" expansion (reveals SERP clustering)
- `keywords-explorer-search-suggestions` - Long-tail / autocomplete (zero-volume opportunity source)
- `keywords-explorer-overview` - Volume, KD, CPC, Traffic Potential, intents enrichment
- `keywords-explorer-volume-history` - Trend analysis for seasonality and emerging keywords
- `site-explorer-organic-keywords` - Competitor keyword gaps

## Output

Table of top 30 keyword cluster opportunities:

| Cluster | Primary Keyword | Volume | Traffic Potential | KD | CPC | Intent | Business Value | Zero-Click Risk | Priority Score |
|---------|----------------|--------|-------------------|-----|-----|--------|---------------|----------------|----------------|

Each cluster includes: related keywords (grouped), recommended content type, suggested URL path.

On approval, appends new keywords to the product's `{slug}-seo-keywords.md` with cluster and intent tags.

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/content-ideas/SKILL.md` - Uses keyword data to generate content briefs
- `marketing/seo/serp/SKILL.md` - Deep-dive any keyword from this list

[[Work]]
