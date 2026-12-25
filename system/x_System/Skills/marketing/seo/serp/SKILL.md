---
name: seo-serp
description: SERP analysis for a specific keyword. AI Overview detection, zero-click impact, SERP feature mapping, intent classification, content requirements.
argument-hint: "[keyword]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: SERP Analysis

Analyze the search engine results page for a specific keyword. Identifies AI Overview presence, SERP features, zero-click risk, intent classification, and content requirements to compete. Provides a complete landscape card for any keyword.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially SERP Overview section)
- `registry.md` (resolve product slug for "does our product rank?" check)

Read state: `x_System/Assistant/seo/_state.json`

## Key Context: The 2026 SERP Landscape

The SERP is no longer 10 blue links. Current reality:

- **AI Overviews**: ~47% of US searches. When present, 83% are zero-click.
- **Featured Snippets**: ~19% of queries. First snippet gets 42.9% CTR.
- **People Also Ask**: ~8.5% of searches. Expandable question boxes.
- **Zero-click overall**: 80% of Google searches end without a click (desktop + mobile combined).
- **Position 1 CTR with AI Overview**: Dropped from 0.073% to 0.016% between Dec 2023 and Dec 2025 (78% decline per Ahrefs study of 300,000 keywords).

**Implication**: For keywords with AI Overviews, the goal shifts from ranking to getting cited in the AI response.

## Workflow

1. Confirm schema in `x_System/Skills/marketing/reference/ahrefs-tools.md` (no `doc` endpoint exists on the REST API), then call `python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call serp-overview/serp-overview` (via the shared Ahrefs API client; there is NO Ahrefs MCP)
2. Call the endpoint: `python3 .../ahrefs-api/scripts/ahrefs_client.py call serp-overview/serp-overview --params '{"keyword":"<kw>","country":"us","select":"position,url,title,type,domain_rating,url_rating,backlinks,refdomains,keywords,traffic,value,top_keyword,top_keyword_volume"}'`
   - Request `select`: position, url, title, type, domain_rating, url_rating, backlinks, refdomains, keywords, traffic, value, top_keyword, top_keyword_volume
3. Analyze the SERP:

### Analysis Steps

**a. AI Overview Detection**
- Check the `type` array for `ai_overview` or `ai_overview_sitelink` in any result
- If present: note which domains are cited, what format the AI response uses
- Flag: "AI Overview present. Zero-click risk is HIGH. Optimize for citation, not just ranking."

**b. SERP Feature Mapping**
Map all features present: featured_snippet, people_also_ask, knowledge_panel, local_pack, video_carousel, shopping, image_pack, sitelinks, reviews, events. Note which domains own each feature.

**c. Intent Classification**
Determine primary intent from the SERP composition:
- **Informational**: Blog posts, guides, Wikipedia, educational content dominate
- **Commercial**: Comparison pages, review sites, "best of" lists dominate
- **Transactional**: Product pages, pricing pages, shopping results dominate
- **Navigational**: Brand pages, official sites dominate

**d. Content Requirements**
From top 10 results, determine:
- Content format that ranks (guide, list, comparison, tool, video)
- DR range of ranking pages (minimum to compete)
- Estimated word count range (from content depth signals)
- Backlink threshold (median backlinks of top 5 results)
- Key H2 topics (common themes across top results)

**e. Product Position Check**
Check if any product domain (company.example, product.example) appears in the results:
- If yes: current position, URL, and whether it owns any SERP features
- If no: note the gap and what would be needed to compete

**f. Citation Opportunity Assessment**
If AI Overview is present:
- What type of content gets cited? (data-rich, structured, FAQ, comparison tables)
- Are competitors cited? Which ones?
- What structural changes to existing content might earn a citation?

## Ahrefs Tools Used

- `serp-overview` - Full SERP breakdown for any keyword (standalone, no project needed). Returns position, url, title, type (includes ai_overview), DR, backlinks, refdomains, traffic.

## Output

**SERP Landscape Card**

```
Keyword: [keyword]
Monthly Volume: [vol] | KD: [score] | CPC: $[cpc]
Intent: [Informational/Commercial/Transactional/Navigational]
Zero-Click Risk: [LOW/MEDIUM/HIGH/VERY HIGH]
AI Overview: [Yes/No]. [If yes: cites X domains, format is Y]
SERP Features: [list of features present]
```

**Top 10 Results**

| # | Domain | DR | Page Type | Backlinks | Refdomains | SERP Features Held | AI Cited? |
|---|--------|-----|-----------|-----------|-----------|-------------------|-----------|

**Product Position**: [Position X / Not on page 1]

**Content Requirements to Compete**:
- **Format**: [guide / list / comparison / tool / etc.]
- **Estimated word count**: [range based on top results]
- **Key H2 topics**: [common themes from top results]
- **Backlink threshold**: [median of top 5]
- **DR threshold**: [minimum DR of page 1 results]
- **SERP features to target**: [which features are winnable]
- **AI citation strategy**: [if AI Overview present, what to optimize for]

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/keywords/SKILL.md` - Keyword research surfaces keywords for SERP analysis
- `marketing/seo/content-ideas/SKILL.md` - Uses SERP data to refine content briefs
- `marketing/seo/geo/SKILL.md` - Full AI visibility analysis across platforms

[[Work]]
