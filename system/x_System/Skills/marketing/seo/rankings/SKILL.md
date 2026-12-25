---
name: seo-rankings
description: Ranking snapshot. Visibility score, SERP feature ownership, topic cluster performance, AI visibility metrics, winners/losers.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: Ranking Tracking

Point-in-time ranking snapshot measuring visibility score, SERP feature ownership, topic cluster performance, and AI visibility. Individual keyword positions are secondary to aggregate visibility metrics.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Rank Tracker section)
- `registry.md` (resolve product slug)
- `content/{slug}-seo-keywords.md` (tracked keywords and clusters for context)
- `seo-strategy.md` (KPIs and metrics guidance)

Read state: `x_System/Assistant/seo/_state.json` (for project_id and baseline metrics)

## Key Concepts

### Visibility Score (Primary Metric)

`Visibility Score = Sum(Keyword Volume x CTR by Position x Market Share) / Total Market Opportunity`

This estimates the percentage of possible clicks received across the entire keyword portfolio. Much more meaningful than checking individual keyword positions.

### SERP Feature Ownership

Track whether the product appears in: featured snippets, People Also Ask, knowledge panels, video carousels, AI Overviews, and sitelinks. Owning multiple SERP features for a high-value query blocks out competitors more effectively than position alone.

### Topic Cluster Performance

Instead of tracking individual keywords, measure per cluster:
- Average visibility across the cluster
- Number of keywords ranking in top 10
- Total estimated traffic from the cluster
- Trend direction (improving/declining/stable)

### AI Visibility Metrics

- Does an AI Overview appear for tracked keywords? (check `ai_overview` in SERP features)
- Is the product cited in AI Overviews?
- Branded search volume trend (proxy for AI visibility impact)

### Metrics to Avoid in Reports

Do not report these as standalone metrics (per seo-strategy.md): average keyword position, organic traffic without revenue context, total impressions without intent segmentation, share of top 10 rankings without value weighting.

## Workflow

1. **Position data**:
   - If `project_id` exists: call `rank-tracker-overview` with `date` (today) and `date_compared` (30 days ago), `device=desktop`
   - Request `select`: keyword, position, position_prev, position_diff, url, volume, traffic, keyword_difficulty, serp_features, ai_overview, intents
   - Fallback (no project): call `site-explorer-organic-keywords` for current positions with `where` filter on tracked keywords
2. **Categorize position changes**:
   - Winners: position improved by 3+ spots
   - Losers: position declined by 3+ spots
   - Stable: moved fewer than 3 spots
   - New: entered top 100
   - Dropped: fell out of top 100
3. **SERP feature audit**: For top 20 keywords by traffic potential, note which SERP features appear and whether the product owns any (featured snippet, PAA, AI Overview citation)
4. **Topic cluster rollup**: Group keywords by cluster (from `{slug}-seo-keywords.md`), calculate per-cluster visibility
5. **Top pages**: Call `site-explorer-pages-by-traffic` for top 20 pages by estimated organic traffic
6. **Competitive context** (if project exists): Call `rank-tracker-competitors-stats` for competitor SOV and avg position comparison
7. **Save** to `x_System/Assistant/seo/reports/rankings-{slug}-YYYY-MM-DD.md`

## Ahrefs Tools Used

- `rank-tracker-overview` - Project-based position tracking with comparison dates (requires project_id)
- `rank-tracker-competitors-stats` - Competitor ranking stats: SOV, traffic, avg position (requires project_id)
- `site-explorer-organic-keywords` - Fallback: current organic positions (no project needed)
- `site-explorer-pages-by-traffic` - Top pages by estimated organic traffic

## Output

Ranking snapshot report:

**Visibility Summary**
- Visibility Score: {score} ({delta} vs last snapshot)
- Keywords in Top 3: {count} ({delta}) | Top 10: {count} ({delta}) | Top 100: {count}
- SERP Features Owned: {count} (featured snippets: X, PAA: Y, AI Overview citations: Z)

**Topic Cluster Performance**
| Cluster | Keywords Tracked | Avg Position | Top 10 Count | Est. Traffic | Trend |
|---------|-----------------|-------------|-------------|-------------|-------|

**Winners** (position improved 3+)
| Keyword | Old | New | Delta | Volume | Traffic | SERP Features |

**Losers** (position declined 3+)
| Keyword | Old | New | Delta | Volume | Traffic | SERP Features |

**Top 20 Pages by Traffic**
| URL | Keywords | Traffic Est. | Top Keyword | Position |

Saved to: `x_System/Assistant/seo/reports/rankings-{slug}-YYYY-MM-DD.md`

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/serp/SKILL.md` - Deep-dive any specific keyword showing movement
- `marketing/seo/keywords/SKILL.md` - Discover new keywords to track
- `marketing/seo/geo/SKILL.md` - AI visibility detail (Brand Radar data)

[[Work]]
