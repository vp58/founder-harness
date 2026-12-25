---
name: seo-competitors
description: SEO competitor analysis. Content gaps, AI citation gaps, content velocity, share of search, technology analysis, competitive matrix.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: Competitor Analysis

Identify and analyze organic search competitors. Build a competitive matrix covering traditional SEO metrics, AI citation gaps, content velocity, and share of search. Content gap analysis now includes AI visibility gaps.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Batch Analysis and Site Explorer sections)
- `registry.md` (resolve product slug)
- `content/{slug}-seo-competitors.md` (existing competitor profiles, if any)
- `competitive.md` (business-level competitive landscape)

Read state: `x_System/Assistant/seo/_state.json`

## Key Concepts

### Content Gap Analysis (2026 Methodology)

Modern content gap analysis combines:
1. SERP overlap: keywords competitors rank for that the product does not
2. Backlink cross-reference: topics that naturally attract backlinks in the niche
3. AI citation gaps: topics where competitors are cited by AI engines but the product is not
4. Content format analysis: what format ranks (guides, comparisons, tools, case studies)

### Content Velocity

Monitor how often competitors publish new or updated content. A competitor shipping 4 blog posts/week vs your 1/month creates a compounding gap. Track publication cadence and content freshness.

### Share of Search

Estimated traffic market share across the shared keyword universe. More meaningful than comparing individual keyword positions.

### AI Citation Landscape

Which competitors appear in AI-generated answers? Use Brand Radar `cited-domains` to see which domains AI cites in responses related to your brand keywords.

## Workflow

1. Load `competitive.md` and `content/{slug}-seo-competitors.md` if they exist
2. **Discover organic competitors**: Call `site-explorer-organic-competitors` for the product domain
   - `select`: domain, keywords_unique_to_competitor, keywords_common, org_traffic, org_keywords
3. **Competitive matrix**: Call `batch-analysis` on product + top 10 competitors
   - `select`: ["url", "domain_rating", "org_traffic", "org_keywords", "org_keywords_1_3", "org_keywords_4_10", "refdomains", "backlinks"]
   - Remember: `select` is an **array** for batch-analysis, not comma-separated
4. **Content strategy analysis**: Call `site-explorer-top-pages` on top 3 competitors
   - Analyze: what topics drive their traffic, what content format dominates, what clusters they own
5. **DR trend comparison**: Call `site-explorer-domain-rating-history` for product vs top 3 competitors (last 12 months)
6. **Keyword gap**: Call `site-explorer-organic-keywords` on top competitor with `where` filter for top-traffic keywords the product doesn't rank for
7. **AI citation gap** (if project exists and Brand Radar configured): Call `brand-radar-cited-domains` to see which competitor domains get cited in AI responses for brand-relevant queries
8. **Content velocity estimate**: Compare `site-explorer-pages-history` for product vs top competitors to gauge publication pace
9. Build competitive matrix and content gap list
10. Update `content/{slug}-seo-competitors.md` with fresh data and date

## Ahrefs Tools Used

- `site-explorer-organic-competitors` - Discover who competes for the same keywords
- `batch-analysis` - Multi-domain comparison (DR, traffic, keywords, referring domains). `select` is an **array**.
- `site-explorer-top-pages` - Competitor content strategy (what pages drive their traffic)
- `site-explorer-domain-rating-history` - DR trend comparison over time
- `site-explorer-organic-keywords` - Competitor keyword inventory for gap analysis
- `site-explorer-pages-history` - Page count trend for content velocity estimation
- `brand-radar-cited-domains` - AI citation landscape (which competitor domains AI cites)

## Output

**Competitive Matrix**

| Domain | DR | Organic Traffic | Keywords (Total) | Top 3 | Top 10 | Refdomains | DR Trend (12mo) |
|--------|-----|----------------|-----------------|-------|--------|-----------|-----------------|

**Share of Search**: Product captures X% of the shared keyword universe. Top competitor captures Y%.

**Content Gaps** (keywords competitors rank for that the product does not):

| Keyword | Volume | Competitor | Their Position | Content Type | Priority |
|---------|--------|-----------|---------------|-------------|----------|

**AI Citation Gaps** (competitors cited by AI engines where product is not):
Domains cited, frequency, and the queries that trigger those citations.

**Content Velocity Comparison**:
| Domain | Pages Added (30d) | Pages Updated (30d) | Total Pages |

**Recommended Actions**: Top 5 opportunities to close gaps, prioritized by traffic potential and business relevance.

Updates: `content/{slug}-seo-competitors.md`

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/backlinks/SKILL.md` - Compare backlink profiles with competitors
- `marketing/seo/content-ideas/SKILL.md` - Mine competitor top pages for content ideas
- `marketing/seo/geo/SKILL.md` - Full AI visibility comparison via Brand Radar

[[Work]]
