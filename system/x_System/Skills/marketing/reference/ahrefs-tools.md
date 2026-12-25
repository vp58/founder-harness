# Ahrefs Endpoint Reference (via the shared failover client)

Comprehensive reference for the 90+ Ahrefs v3 endpoints.


## How to call Ahrefs (canonical, the ONLY supported way)

There is NO Ahrefs MCP. Every Ahrefs call goes through the shared failover client
`x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py`, which tries the primary
Ahrefs account first and, if it fails due to a transient
server error, retries the same call on a backup account.
Both keys are read from a secret store; nothing is
hard-coded, and the failover is automatic on every endpoint. Call it from Bash:

```
python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call \
  <endpoint-path> --params '<json params incl. a "select" field where required>'
```

The tool names in the tables below are the Ahrefs v3 REST paths with the category and method
joined by a slash. Translate a table name to an `<endpoint-path>` by turning the category
prefix's dash into a slash, e.g. `site-explorer-metrics` -> `site-explorer/metrics`,
`keywords-explorer-overview` -> `keywords-explorer/overview`, `serp-overview` ->
`serp-overview/serp-overview`, `management-projects` -> `management/projects`. The client
disk-caches results ~21 days and prints JSON to stdout (non-zero exit with a clear message if
BOTH accounts fail).

## Confirming a schema before a call

There is NO `doc` endpoint on the v3 REST API. `doc` was a tool of the retired Ahrefs MCP;
calling it through the client returns a 404, so the client
now refuses it locally with no network call. Use the tables below, or the public reference at
https://docs.ahrefs.com/docs/api/reference, for parameter names and `select` columns. The client
also accepts the dashed tool names used in these tables (`keywords-explorer-overview`) and
resolves them to the REST path (`keywords-explorer/overview`), and it treats a 404 as a caller
bug with no second-account failover.

## Common Parameter Patterns

### target
The domain or URL to analyze. Examples: `company.example`, `https://company.example/blog/`

### mode (Site Explorer tools)
Controls scope of analysis relative to `target`:
- `exact`: Single specific URL only (e.g., `company.example/blog/post` returns data for that page)
- `prefix`: All pages under a path (e.g., `company.example/blog/*`)
- `domain`: ONLY the exact domain entered, WITHOUT subdomains (excludes www, blog.*, etc.)
- `subdomains`: (Default) The domain AND ALL its subdomains. **Always use this for domain-level queries.** Using `mode=domain` on `company.example` would miss `company.example`.

### country
Two-letter ISO 3166-1 alpha-2 code. Examples: `"US"`, `"GB"`, `"AU"`. Required for Keywords Explorer and most keyword-related endpoints. Optional for Site Explorer (filters to country-specific SERP data).

### select
Comma-separated list of output columns to return. Controls both what data you get and (for some columns) API unit consumption. Specifying only the fields you need reduces response size and can save units. The Ahrefs API reference lists all valid column identifiers per endpoint.

### limit / offset
- `limit`: Number of results to return. Default: 1000.
- `offset`: Number of rows to skip (for pagination). Default: 0.

### date / date_from / date_to
- `date`: Single date snapshot in YYYY-MM-DD format.
- `date_from` / `date_to`: Date range for historical tools.
- `date_compared`: A second date for comparison (shows `*_prev` fields).

### order_by
Sort results. Format: `column_name:asc` or `column_name:desc`. Can chain multiple: `volume:desc,difficulty:asc`.

### where (Filter Expression)
Powerful JSON-based filter syntax used across most list endpoints. Structure:

```json
{"and": [
  {"field": "volume", "is": ["gte", 100]},
  {"field": "keyword", "is": ["isubstring", "workflow"]}
]}
```

Operators: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `substring`, `isubstring` (case-insensitive), `phrase_match`, `iphrase_match`, `prefix`, `suffix`, `regex` (wildcards only: `*`), `empty`, `is_null`. Can combine with `and`, `or`, `not`. For array fields, use `list_is` with `any` or `all`.

### volume_mode
- `monthly`: Latest single month of data.
- `average`: Average over last 12 months. Affects volume, traffic, traffic value fields.

### output
Response format: `json` (default), `csv`, `xml`, `php`.

### timeout
Manual timeout in seconds for expensive queries.

**Monetary values are in USD cents.** Divide by 100 for display.

## 1. Site Explorer (22 tools)

### Core Metrics

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `site-explorer-metrics` | Current organic traffic, keywords, paid traffic, cost | target, date |
| `site-explorer-domain-rating` | Current Domain Rating (DR) score | target |
| `site-explorer-url-rating-history` | URL Rating (UR) over time | target, date_from |
| `site-explorer-domain-rating-history` | DR over time | target, date_from |
| `site-explorer-metrics-history` | Historical organic/paid traffic and cost | target, date_from |
| `site-explorer-metrics-by-country` | Traffic breakdown by country | target, date |
| `site-explorer-backlinks-stats` | Total backlinks, refdomains, dofollow/nofollow | target |
| `site-explorer-outlinks-stats` | Outbound link summary | target |
| `site-explorer-total-search-volume-history` | Total search volume over time | target, date_from |
| `site-explorer-keywords-history` | Historical keyword count in top 100 | target, date_from |
| `site-explorer-pages-history` | Historical page count metrics | target, date_from |
| `site-explorer-refdomains-history` | Referring domain count over time | target, date_from |

**Metrics snapshot** returns: `org_keywords`, `org_keywords_1_3`, `org_traffic`, `org_cost`, `paid_keywords`, `paid_traffic`, `paid_cost`, `paid_pages`.

### Organic Keywords & Competitors

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `site-explorer-organic-keywords` | All keywords target ranks for in top 100 | select, target, date |
| `site-explorer-organic-competitors` | Domains competing for same keywords | select, target, date |
| `site-explorer-paid-pages` | Pages ranking in paid search | select, target |
| `site-explorer-top-pages` | Highest-traffic pages | select, target |
| `site-explorer-pages-by-traffic` | Pages sorted by organic traffic | select, target |

**Organic keywords** output includes: keyword, best_position, volume, traffic estimate, keyword_difficulty, CPC, search intent flags (`is_informational`, `is_commercial`, `is_transactional`, `is_navigational`, `is_branded`, `is_local`), SERP features, AI overview detection.

### Backlinks & Links

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `site-explorer-all-backlinks` | Full backlink list with details | select, target |
| `site-explorer-broken-backlinks` | Broken inbound links (reclamation) | select, target |
| `site-explorer-referring-domains` | Unique domains linking to target | select, target |
| `site-explorer-anchors` | Anchor text distribution | select, target |
| `site-explorer-linked-domains` | Domains target links out to | select, target |
| `site-explorer-linked-anchors-external` | Outbound anchor text | select, target |
| `site-explorer-linked-anchors-internal` | Internal anchor text | select, target |
| `site-explorer-pages-by-backlinks` | Most-linked pages | select, target |
| `site-explorer-pages-by-internal-links` | Pages with most internal links | select, target |

**Backlinks** additional params: `aggregation` (`similar_links`, `1_per_domain`, `all`), `history` (`live`, `since:YYYY-MM-DD`, `all_time`).

**Backlink output columns** (80+): `url_from`, `url_to`, `anchor`, `domain_rating_source`, `url_rating_source`, `traffic`, `is_dofollow`, `is_content`, `is_spam`, `link_type`, `first_seen_link`, `last_visited`, AI-predicted `page_category_source`, `page_type_source`, and many more.

## 2. Keywords Explorer (6 tools)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `keywords-explorer-overview` | Volume, KD, CPC, traffic potential, intent, parent topic | select, country |
| `keywords-explorer-matching-terms` | Keywords containing seed terms | select, country |
| `keywords-explorer-related-terms` | "Also rank for" expansion keywords | select, country |
| `keywords-explorer-search-suggestions` | Autocomplete/long-tail suggestions | select, country |
| `keywords-explorer-volume-history` | Search volume trend over time | keywords, country |
| `keywords-explorer-volume-by-country` | Volume across all countries | keywords |

### Keywords Explorer Input Patterns

**Overview** accepts keywords three ways:
1. `keywords`: Comma-separated list (e.g., `"workflow software,process management"`)
2. `keyword_list_id`: ID of a saved keyword list in Ahrefs
3. `target` + `target_mode` + `target_position`: Keywords a URL/domain ranks for (in top 10 or top 100)

**Matching Terms** additional params:
- `match_mode`: `terms` (words in any order, default) or `phrase` (exact order)
- `terms`: `all` (default) or `questions` (question-phrased keywords only)

**Overview output** includes: `volume`, `volume_monthly` (latest single month), `volume_monthly_history` (historical, costs 2 units per month), `global_volume`, `difficulty`, `cpc`, `cps` (clicks per search), `clicks`, `traffic_potential`, `parent_topic`, `parent_volume`, `intents` (object with boolean flags), `serp_features`, `volume_desktop_pct`, `volume_mobile_pct`.

### Unit costs for expensive fields
- `volume`: 10 units
- `difficulty`: 10 units
- `global_volume`: 10 units
- `traffic_potential`: 10 units
- `intents`: 10 units
- `volume_monthly_history`: 2 units per historical month (minimum 50 units)

**Keyword discovery workflow**: `matching-terms` for direct matches, then `related-terms` for expansion, then `search-suggestions` for long-tail. Enrich final list with `overview` for metrics.

## 3. Rank Tracker (5 tools, require project_id)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `rank-tracker-overview` | All tracked keyword rankings with position changes | select, date, device, project_id |
| `rank-tracker-competitors-overview` | Competitor rankings for your tracked keywords | select, date, device, project_id |
| `rank-tracker-competitors-pages` | Competitor pages ranking for tracked keywords | select, date, device, project_id |
| `rank-tracker-competitors-stats` | Competitor ranking stats (SOV, traffic, avg position) | select, date, device, project_id |
| `rank-tracker-serp-overview` | SERP snapshot for a specific tracked keyword | select, date, device, project_id |

### Rank Tracker Parameters
- `project_id` (integer): Found in URL: `https://app.ahrefs.com/rank-tracker/overview/#project_id#`
- `device`: `"desktop"` or `"mobile"` (required)
- `date` / `date_compared`: For position change tracking
- `volume_mode`: `"monthly"` or `"average"`

**Overview output** includes: `keyword`, `position`, `position_prev`, `position_diff`, `url`, `volume`, `traffic`, `keyword_difficulty`, `clicks`, `clicks_per_search`, `cost_per_click`, `country`, `location`, `language`, `tags`, `serp_features`, `parent_topic`, search intent flags, SERP feature detection including `ai_overview`.

**Fallback when no project**: Use `site-explorer-organic-keywords` (broader scope, no position history tracking).

## 4. Site Audit (4 tools, require project_id)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `site-audit-projects` | List all Site Audit projects with IDs | (none) |
| `site-audit-issues` | All crawl issues by severity and category | project_id |
| `site-audit-page-explorer` | Page-level crawl data, URLs, metadata | project_id |
| `site-audit-page-content` | Detailed content analysis for specific pages | project_id |

### Site Audit Details
- `project_id`: Found in URL: `https://app.ahrefs.com/site-audit/#project_id#`
- `date` / `date_compared`: Timestamp format `YYYY-MM-DDThh:mm:ss` (UTC). Defaults to most recent crawl.
- For Always-on audits: returns data as of the provided datetime.

**Issues output**: `issue_id`, `name`, `importance` (`Error`/`Warning`/`Notice`), `category` (Internal pages, Indexability, Links, Redirects, Content, Social tags, Duplicates, Localization, Usability and performance, Images, JavaScript, CSS, Sitemaps, External pages, Other), `crawled` (affected URL count), `change`, `added`, `new`, `removed`, `missing`.

**Page Explorer** supports full `where` filtering and `order_by` sorting. Can filter by `issue_id` and `filter_mode`.

## 5. Brand Radar / GEO (9 tools)

Track brand visibility across AI platforms. All Brand Radar tools share these parameters:

### Shared Brand Radar Parameters
- `brand`: Comma-separated brand names (e.g., `"YourCompany"`)
- `competitors`: Comma-separated competitor names
- `market`: Comma-separated niche markets
- `data_source` (required): `"google_ai_overviews"`, `"google_ai_mode"`, `"chatgpt"`, `"gemini"`, `"perplexity"`, `"copilot"`
- `country`: Two-letter code
- `report_id`: ID from saved Brand Radar report URL. When provided, takes brand/competitors/market/country from the report.
- `prompts`: `"ahrefs"` (standard prompts) or `"custom"` (requires report_id)
- `where`: Filter by `cited_domain`, `cited_domain_subdomains`, `cited_url_exact`, `cited_url_prefix`, `question`, `response` (10 units), `topic`

**At least one of brand, competitors, market, or where must be non-empty.**

| Tool | Description | Output |
|------|-------------|--------|
| `brand-radar-mentions-overview` | Total brand mentions across AI responses | brand, total, only_target_brand, only_competitors_brands, target_and_competitors_brands, no_tracked_brands |
| `brand-radar-mentions-history` | Mention count trend over time | date, mentions |
| `brand-radar-impressions-overview` | Mentions weighted by Google search volume | brand, impressions |
| `brand-radar-impressions-history` | Impression trend over time | date, impressions |
| `brand-radar-sov-overview` | AI Share of Voice (% of impressions vs competitors) | brand, share_of_voice |
| `brand-radar-sov-history` | SOV trend over time | date, share_of_voice |
| `brand-radar-cited-domains` | Which domains AI cites most in responses mentioning your brand | domain, pages, responses, volume |
| `brand-radar-cited-pages` | Specific URLs cited by AI | url, responses, volume |
| `brand-radar-ai-responses` | Actual AI-generated answers mentioning your brand | question, response, country, volume, links |

### Brand Radar Metrics Defined
- **Mentions**: Number of AI responses that mention the brand at least once (matched by name variations)
- **Citations**: AI responses that cite the brand as a source (with link attribution)
- **Impressions**: Mentions weighted by Google search volume to estimate potential exposure
- **AI Share of Voice**: Percentage of brand impressions out of total impressions across all tracked brands
- Mentions/citations match by name. Impressions/SOV also account for URL matches.

### GEO Workflow Pattern
1. `mentions-overview` across all 6 data sources to see where brand appears
2. `sov-overview` with competitors to benchmark share of voice
3. `cited-pages` to identify which content AI systems actually reference
4. `ai-responses` to read the actual answers and understand context
5. `cited-domains` to see which competitor domains get cited alongside you

## 6. Batch Analysis (1 tool)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `batch-analysis` | Compare up to 100 domains/URLs side-by-side | select, targets |

### Batch Analysis Details

`targets` is an array of objects, each with:
- `url` (string): The target URL
- `mode` (enum): `exact`, `prefix`, `domain`, `subdomains`
- `protocol` (enum): `both`, `http`, `https`

**Example**:
```json
{
  "select": ["url", "domain_rating", "org_traffic", "org_keywords", "refdomains", "backlinks"],
  "targets": [
    {"url": "company.example", "mode": "subdomains", "protocol": "both"},
    {"url": "monday.com", "mode": "subdomains", "protocol": "both"},
    {"url": "asana.com", "mode": "subdomains", "protocol": "both"}
  ]
}
```

Note: `select` is an **array** here (not comma-separated string like other tools).

**Output columns** (30+): `domain_rating`, `url_rating`, `ahrefs_rank`, `backlinks`, `backlinks_dofollow`, `refdomains`, `refdomains_dofollow`, `org_keywords`, `org_keywords_1_3`, `org_keywords_4_10`, `org_keywords_11_20`, `org_keywords_21_50`, `org_keywords_51_plus`, `org_traffic`, `org_cost`, `paid_keywords`, `paid_traffic`, `paid_cost`, `linked_domains`, `outgoing_links`, `ip`, `org_traffic_top_by_country`, and more.

## 7. SERP Overview (1 tool)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `serp-overview` | Top search results for any keyword | select, country, keyword |

### SERP Overview Details
- `keyword` (string): The search query
- `country` (string): Two-letter code
- `date` (datetime, optional): Timestamp for historical SERP. Format: `YYYY-MM-DDThh:mm:ss`
- `top_positions` (integer, optional): Limit to top N organic positions

**Output**: `position`, `url`, `title`, `type` (array: organic, paid, SERP features including `ai_overview`), `domain_rating`, `url_rating`, `backlinks`, `refdomains`, `keywords`, `traffic`, `value`, `top_keyword`, `top_keyword_volume`, `page_type`, `update_date`.

## 8. Management (5 tools)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `management-projects` | List all Ahrefs projects (Rank Tracker + Site Audit) | (none) |
| `management-project-keywords` | Keywords tracked in a project | project_id |
| `management-project-competitors` | Competitors configured in a project | project_id |
| `management-keyword-list-keywords` | Keywords in a saved keyword list | keyword_list_id |
| `management-locations` | Available geographic location targets | (none) |

**Projects output**: `project_id`, `project_name`, `url`, `mode`, `protocol`, `access`, `owned_by`, `keyword_count`, `web_analytics_data_key`. Use `project_id` values for Rank Tracker and Site Audit tools.

Optional filters: `owned_by` (email), `access` (`private`/`shared`), `has_keywords` (boolean), `project_id` (specific).

## 9. Subscription/Usage (1 tool)

| Tool | Description | Required Params |
|------|-------------|-----------------|
| `subscription-info-limits-and-usage` | Check plan, API usage, limits | (none) |

**Output**: `subscription` (plan name), `usage_reset_date`, `units_limit_workspace`, `units_usage_workspace`, `units_limit_api_key`, `units_usage_api_key`, `api_key_expiration_date`.

**Best practice**: Call this at the start of heavy analysis sessions to check remaining budget.

## 10. Web Analytics (38 tools)

Full web analytics suite covering traffic sources, devices, browsers, geography, pages, and UTM tracking. Each metric has both a data endpoint and a chart endpoint.

| Category | Data Tool | Chart Tool |
|----------|-----------|------------|
| Overview stats | `web-analytics-stats` | `web-analytics-chart` |
| Source channels | `web-analytics-source-channels` | `web-analytics-source-channels-chart` |
| Sources | `web-analytics-sources` | `web-analytics-sources-chart` |
| Referrers | `web-analytics-referrers` | `web-analytics-referrers-chart` |
| Top pages | `web-analytics-top-pages` | `web-analytics-top-pages-chart` |
| Entry pages | `web-analytics-entry-pages` | `web-analytics-entry-pages-chart` |
| Exit pages | `web-analytics-exit-pages` | `web-analytics-exit-pages-chart` |
| Countries | `web-analytics-countries` | `web-analytics-countries-chart` |
| Continents | `web-analytics-continents` | `web-analytics-continents-chart` |
| Cities | `web-analytics-cities` | `web-analytics-cities-chart` |
| Devices | `web-analytics-devices` | `web-analytics-devices-chart` |
| Browsers | `web-analytics-browsers` | `web-analytics-browsers-chart` |
| Browser versions | `web-analytics-browser-versions` | `web-analytics-browser-versions-chart` |
| Operating systems | `web-analytics-operating-systems` | `web-analytics-operating-systems-chart` |
| OS versions | `web-analytics-operating-systems-versions` | `web-analytics-operating-systems-versions-chart` |
| Languages | `web-analytics-languages` | `web-analytics-languages-chart` |
| UTM params | `web-analytics-utm-params` | `web-analytics-utm-params-chart` |

## 11. Public Crawler (2 tools)

| Tool | Description |
|------|-------------|
| `public-crawler-ips` | Individual IP addresses used by Ahrefs crawler |
| `public-crawler-ip-ranges` | IP ranges (for allowlisting/firewalls) |

## Rate Limits & Usage Considerations

### API Units
- Requests consume API units. Minimum ~50 units per request on most endpoints.
- Some output columns have per-row unit costs marked in the doc output (e.g., `volume` = 10 units, `difficulty` = 10 units, `traffic` = 10 units, `refdomains_source` = 5 units).
- `volume_monthly_history` costs 2 units per historical month with a 50-unit minimum.
- `response` field in Brand Radar costs 10 units per row.

### Usage Management
- Check your plan's monthly API unit allowance
- Check usage with `subscription-info-limits-and-usage` before large operations
- Use `select` to request only needed columns (reduces unit consumption)
- Use `limit` conservatively (default 1000 can be expensive with unit-costed fields)
- API v2 was fully discontinued November 1, 2025. All tools use v3.

### Concurrency
- Concurrent requests are supported but endpoint-specific caps may apply
- Use `timeout` parameter for expensive queries to avoid timeouts

## Workflow Patterns

### Quick Domain Health Check
```
site-explorer-metrics (target, date, mode=subdomains)
  -> org_traffic, org_keywords, org_cost, paid_traffic
site-explorer-domain-rating (target)
  -> DR score
site-explorer-backlinks-stats (target)
  -> total backlinks, refdomains
```

### Competitive Landscape
```
batch-analysis (your domain + 3-5 competitors)
  -> side-by-side DR, traffic, keywords, backlinks
site-explorer-organic-competitors (your domain)
  -> discover who competes for same keywords
site-explorer-organic-keywords (competitor domain, limit top by traffic)
  -> find their winning keywords
```

### Keyword Gap Analysis
```
site-explorer-organic-keywords (competitor, country)
  -> all keywords competitor ranks for
site-explorer-organic-keywords (your domain, country)
  -> all keywords you rank for
Compare: keywords they have that you do not = gap
```

### Content Opportunity Discovery
```
keywords-explorer-matching-terms (seed keyword, country, limit=200)
  -> keyword ideas with volume
keywords-explorer-overview (top candidates, country)
  -> KD, traffic potential, parent topic
serp-overview (target keyword, country)
  -> who currently ranks, their DR and backlinks
```

### Backlink Prospecting
```
site-explorer-referring-domains (competitor, order_by=domain_rating_source:desc)
  -> highest quality domains linking to competitor
site-explorer-all-backlinks (competitor, where: is_dofollow=true, is_content=true)
  -> content-level, followed links
```

### AI/GEO Visibility Audit
```
brand-radar-mentions-overview (brand, each data_source)
  -> total mentions per AI platform
brand-radar-sov-overview (brand, competitors, each data_source)
  -> share of voice benchmarking
brand-radar-cited-pages (brand, data_source)
  -> which content gets cited
brand-radar-ai-responses (brand, data_source, limit=20)
  -> read actual AI answers
```

### Rank Change Monitoring (requires project)
```
management-projects
  -> get project_id
rank-tracker-overview (project_id, today, compared_to=30_days_ago, device=desktop)
  -> position changes
rank-tracker-competitors-stats (project_id, today, device)
  -> how competitors moved
```

## Complete Tool Index (90 tools)

### Site Explorer (22)
1. site-explorer-metrics
2. site-explorer-domain-rating
3. site-explorer-domain-rating-history
4. site-explorer-url-rating-history
5. site-explorer-metrics-history
6. site-explorer-metrics-by-country
7. site-explorer-backlinks-stats
8. site-explorer-outlinks-stats
9. site-explorer-total-search-volume-history
10. site-explorer-keywords-history
11. site-explorer-pages-history
12. site-explorer-refdomains-history
13. site-explorer-organic-keywords
14. site-explorer-organic-competitors
15. site-explorer-paid-pages
16. site-explorer-top-pages
17. site-explorer-pages-by-traffic
18. site-explorer-all-backlinks
19. site-explorer-broken-backlinks
20. site-explorer-referring-domains
21. site-explorer-anchors
22. site-explorer-linked-domains
23. site-explorer-linked-anchors-external
24. site-explorer-linked-anchors-internal
25. site-explorer-pages-by-backlinks
26. site-explorer-pages-by-internal-links

### Keywords Explorer (6)
27. keywords-explorer-overview
28. keywords-explorer-matching-terms
29. keywords-explorer-related-terms
30. keywords-explorer-search-suggestions
31. keywords-explorer-volume-history
32. keywords-explorer-volume-by-country

### Rank Tracker (5)
33. rank-tracker-overview
34. rank-tracker-competitors-overview
35. rank-tracker-competitors-pages
36. rank-tracker-competitors-stats
37. rank-tracker-serp-overview

### Site Audit (4)
38. site-audit-projects
39. site-audit-issues
40. site-audit-page-explorer
41. site-audit-page-content

### Brand Radar (9)
42. brand-radar-mentions-overview
43. brand-radar-mentions-history
44. brand-radar-impressions-overview
45. brand-radar-impressions-history
46. brand-radar-sov-overview
47. brand-radar-sov-history
48. brand-radar-cited-domains
49. brand-radar-cited-pages
50. brand-radar-ai-responses

### Batch & SERP (2)
51. batch-analysis
52. serp-overview

### Management (5)
53. management-projects
54. management-project-keywords
55. management-project-competitors
56. management-keyword-list-keywords
57. management-locations

### Subscription (1)
58. subscription-info-limits-and-usage

### Web Analytics (38)
59-96. web-analytics-* (19 data tools + 19 chart tools, see Section 10)

### Public Crawler (2)
97. public-crawler-ips
98. public-crawler-ip-ranges

### Meta (1)
99. doc
