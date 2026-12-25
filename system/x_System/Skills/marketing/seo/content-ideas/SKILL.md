---
name: seo-content-ideas
description: Content opportunity discovery. Pillar+cluster architecture, E-E-A-T requirements, programmatic SEO, freshness scoring, SERP feature targeting.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.1
last_updated: 2026-04-05
exportable: true
---

# Sub-skill: Content Ideas

Identify content opportunities using pillar+cluster methodology. Scores by business value, traffic potential, and content gap size. Considers E-E-A-T requirements, content freshness, SERP feature opportunities, and AI citability. Cross-references the marketing pipeline to avoid duplicates.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP)
- `registry.md` (resolve product slug)
- `content/{slug}-seo-keywords.md` (existing keyword DB with clusters)
- `content/{slug}-content-themes.md` (content pillars and themes)
- `positioning/{slug}-positioning.md` (for business relevance and E-E-A-T alignment)
- `web/{slug}-website-pages.md` (existing page inventory, if exists)
- `seo/{slug}-seo-strategy.md` (product-specific E-E-A-T requirements and programmatic SEO patterns). Fall back to `seo-strategy.md` only if no slug-specific file exists.

Also load: `x_System/Assistant/marketing/_pipeline.md` (to avoid duplicate ideas)

Read and write state: `x_System/Assistant/seo/_state.json`

## Key Concepts

### Pillar + Cluster Architecture

Build one comprehensive pillar page (3,000-5,000 words) per major topic, supported by 8-12 cluster articles (1,500-2,500 words each). Link clusters back to pillars.

- **Pillar content**: Comprehensive overview targeting the broadest keyword cluster
- **Cluster content**: Deep dives into specific subtopics that link back to the pillar
- **Supporting content**: FAQ pages, glossary entries, comparisons that round out the topic
- **Internal linking**: Every cluster article links to its pillar. Pillars link to all clusters.

### E-E-A-T Requirements

Every content recommendation must consider:
- **Experience**: Can we demonstrate first-hand experience? (customer case studies, product expertise)
- **Expertise**: Who authors this? (the owner for core domain ops, domain experts for industry content)
- **Authoritativeness**: Is this within YourCompany's topical authority? (core product domain = yes, broad generic topics = weak)
- **Trustworthiness**: Can claims be verified? (specific metrics, named customers, sourced data)

AI engines systematically favor content from recognized entities with demonstrated expertise.

### Content Freshness

Perplexity strongly prefers articles published within the past 90 days. AI engines cite sources 26% more recent than traditional search results prefer. Recommendations should include a refresh cadence.

### Programmatic SEO Opportunities

Template-based pages at scale for long-tail capture. Patterns come from `seo/{slug}-seo-strategy.md` (or `seo-strategy.md` as fallback). Do not use hardcoded URL patterns; read the programmatic SEO section from the strategy file for the active product slug. Common pattern types:

- Template/use-case pages: `/{slug-path}/{industry}/{use-case}`
- Integration pages: `/{slug-path}/integrations/{tool}`
- Industry vertical pages: `/{slug-path}/{industry}`
- Alternative/comparison pages: `/{slug-path}/alternatives/{competitor}`

Each needs unique value (not just swapped keywords): industry-specific data, customer stories, tailored features, unique FAQs.

## Workflow

1. Load keyword DB, content themes, positioning, and existing website pages
2. **Identify gaps**: Map existing pages to keyword clusters. Find high-volume clusters with no coverage.
3. **Select competitors**: Pull the competitor list from `positioning/{slug}-positioning.md` (preferred). If not listed there, call `site-explorer-organic-competitors` for the product domain and take the top 3 by traffic overlap. Do not hardcode competitor domains.
4. **Competitor mining**: Call `site-explorer-top-pages` on the 3 selected competitors.
   - What topics drive their traffic? What content format dominates? What clusters do they own?
5. **Keyword expansion**: Call `keywords-explorer-related-terms` for topic cluster expansion around identified gaps
6. **Question queries**: Call `keywords-explorer-search-suggestions` with `terms=questions` for question-based content opportunities (FAQ sections, how-to guides)
7. **Apply traffic floor**: Discard any keyword cluster where total Traffic Potential across the cluster is below 100. This prevents low-signal noise from entering the scoring pool.
8. **SERP feature analysis**: For all remaining candidate keywords (not just top 10), call `serp-overview` to check:
   - What SERP features appear (featured snippets, PAA, AI Overviews)?
   - What content format ranks (list posts, guides, tools, comparisons)?
   - What word count range do top results use?
   - Is there an AI Overview? What sources does it cite?
   If the candidate count is large (>30), batch calls and process in groups of 10.
9. **Cross-reference pipeline**: Check `_pipeline.md` to avoid recommending content already in production
10. **Score and prioritize** each opportunity:

### 2x Outlier Boost

Before scoring, identify the site's outliers: pages at 2x or more the 28-day median clicks (GSC or Ahrefs top pages). Ideas that extend an outlier (sibling keyword variant, next cluster article, deeper subtopic) score above net-new ideas of equal raw potential, and each such idea's output row names the outlier it extends. Every ideas run must include at least one outlier scan.

### Scoring Framework

| Factor | Weight | Scoring Logic |
|--------|--------|--------------|
| Traffic Potential | 30% | Total Traffic Potential across keyword cluster |
| Business Relevance | 25% | How directly the topic connects to product value (Ahrefs Business Potential 0-3) |
| Content Gap Size | 20% | How far behind competitors we are on this topic |
| Difficulty (inverse) | 15% | Lower KD = higher score |
| AI Citability | 10% | Does an AI Overview appear? Can we structure for citation? |

Priority Score = weighted sum. Break ties by: topics with existing partial coverage > net new topics (easier to build on existing authority).

11. Present top 20 ideas with full context
12. If any content opportunity is based on a competitor article, SERP result, AI Overview citation, report, or external article/source, preserve the exact source artifact with the idea. Include title, domain/publication, observed date, and URL. If the opportunity is later captured into `x_System/Assistant/content/_master.md`, write the artifact as `source_post:{title/domain/date/url}` on the same idea line.

## Ahrefs Tools Used

- `site-explorer-top-pages` - Competitor content strategy mining (what drives their traffic)
- `keywords-explorer-related-terms` - Topic cluster expansion
- `keywords-explorer-search-suggestions` - Question-based and long-tail queries. Use `terms=questions` for FAQ content.
- `serp-overview` - SERP feature analysis, AI Overview detection, content format requirements

## Output

**Content Opportunities (Top 20)**

| # | Topic Cluster | Primary Keyword | Traffic Pot. | KD | Content Type | Format | AI Overview? | Freshness | Priority Score |
|---|--------------|----------------|-------------|-----|-------------|--------|-------------|-----------|----------------|

For each opportunity, include:

**[Topic Name]** (Priority Score: X/100)
- **Content type**: Pillar page / Cluster article / Programmatic template / Comparison / FAQ
- **Target keyword cluster**: [primary + 3-5 related keywords]
- **Recommended format**: [guide / list post / comparison table / tool page]
- **Key H2 topics**: [from SERP analysis of top results]
- **E-E-A-T angle**: [who should author, what experience to showcase]
- **Competitor URLs**: [who currently ranks, their approach]
- **Source artifacts**: [exact competitor/source article titles, domains, dates, and URLs that inspired this opportunity]
- **SERP features to target**: [featured snippet, PAA, AI Overview citation]
- **Freshness requirement**: [one-time / quarterly refresh / evergreen]
- **Internal linking**: [which existing pillar/cluster to connect to]

## State Write-Back

After presenting output, update `x_System/Assistant/seo/_state.json` with:

```json
{
  "last_content_ideas_run": {
    "slug": "{product-slug}",
    "date": "{YYYY-MM-DD}",
    "ideas_generated": 20,
    "competitors_used": ["domain1.com", "domain2.com", "domain3.com"],
    "top_opportunity": "{primary keyword of #1 idea}",
    "ideas_added_to_pipeline": []
  }
}
```

Merge into any existing state rather than overwriting the full file.

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/keywords/SKILL.md` - Keyword research feeds into content ideas
- `marketing/seo/serp/SKILL.md` - Deep-dive any keyword from the ideas list
- `marketing/create/blog/SKILL.md` - Create content from these ideas
- `marketing/reference/seo/{slug}-seo-strategy.md` - Product-specific E-E-A-T requirements and programmatic SEO patterns (falls back to `seo-strategy.md`)

[[Work]]
