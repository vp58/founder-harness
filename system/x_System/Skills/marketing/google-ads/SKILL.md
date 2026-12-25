---
name: google-ads
description: Google Ads performance analysis, keyword research, bid optimization, and campaign intelligence for YourCompany. Read-only Google Ads API (scripts/gads.py) for reporting and insights. Campaign changes go through the internal ads owner or Google Ads UI.
user-invocable: true
argument-hint: "[performance|keywords|campaigns|pmax|audit|budget|compete|copy|report]"
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, ToolSearch, WebSearch
version: 1.0
last_updated: 2026-12-16
exportable: true
---

# Google Ads

> **No unprompted paid campaign proposals.** Never propose, recommend or draft a new paid campaign, ad group, ad set, ad or added spend unless the owner asked for it. Report on existing campaigns within authorized access. Manage or test them only with the owner's approval and within approved budgets. Rule id: `no-unprompted-paid-ad-campaign-proposals`.

Analyze, optimize, and report on the YourCompany 555-010-0100) and YourProduct 555-010-0100) Google Ads accounts. Combines the Google Ads API via `scripts/gads.py` (campaign data via GAQL) with Ahrefs MCP (keyword research and competitor intelligence) for a complete paid search picture.

**Lead:** TBD. Verify the current ads owner via Google Ads UI: Tools → Setup → Access and security. Do NOT trust any name that appears in this skill file without first confirming via the Google Ads access list. All campaign mutations (bid changes, keyword additions, pauses) go through the verified ads owner or directly via the Google Ads UI. This skill is read-only and advisory only.

## Dependencies

**Before starting:** Load these references based on the action:

- `marketing/google-ads/reference/account-setup.md` (always: account IDs, MCP config)
- `marketing/google-ads/reference/campaign-playbook.md` (for: campaigns, audit, compete)
- `marketing/google-ads/reference/keyword-strategy.md` (for: keywords, audit, compete)
- `marketing/google-ads/reference/optimization-framework.md` (for: budget, audit, performance)
- `Efforts/YourCompany/Marketing/yourco-voice.md` (for: copy)
- `Efforts/YourCompany/Marketing/yourco-positioning.md` (for: copy, compete)
- `Efforts/YourCompany/Marketing/yourco-seo-keywords.md` (for: keywords)
- `marketing/reference/competitive.md` (for: compete)
- `x_System/Skills/comms/SKILL.md` (for: copy, report when sending externally)

## API access (read this first)

Agents read Google Ads through `scripts/gads.py` (official Google Ads API, read only). Full details and the current access level: `reference/account-setup.md`. Run `python3 x_System/Skills/marketing/google-ads/scripts/gads.py probe` before ever saying Google Ads is unreachable. Exit 3 indicates Test access (console link in account-setup.md, opened from the Google account that administers the project); anything else, read the exact error.

| Command | Purpose |
|---------|---------|
| `gads.py accounts` | List every reachable account with live names |
| `gads.py campaigns --days 7/14/30` | Campaign spend, clicks, impressions, conversions |
| `gads.py gaql --customer ID "SELECT ..."` | Any read-only GAQL query; use it for every GAQL query below |
| `gads_import_watch.py [--dry-run]` | Optional 30-minute watch (LaunchAgent `com.harness.google-ads-import-watch`). Once the owner imports a staged campaign plan, it reads counts. Enable posting to the chosen thread only with the owner's approval. Plan files: `x_System/Attachments/Google Ads/<Plan Folder>/` |
| `gads_apply.py --plan CSV --customer ID --approval-code NN --check/--apply/--readback` | The only agent write path (rule gads-build-paused-by-code). Creates a code-approved Editor plan paused, at the listed budgets, once, then reads every object back. Refuses anything else. Details: `Atlas/Reference/Payment and Spend Gate.md` |
| `gads_pulse.py [--dry-run]` | The daily pulse (7:35 AM LaunchAgent `com.harness.google-ads-pulse`, Paid Ads Reporting thread). Details in account-setup.md |

For Ahrefs, use `ToolSearch` with `+ahrefs` to load keyword and competitor tools.

## Actions

### `performance` (default)

Campaign, ad group, and keyword metrics. Default: last 30 days.

1. Load `reference/optimization-framework.md` for benchmarks
2. Run `gads.py campaigns --days 30` for campaign-level overview
3. Run GAQL for ad group and keyword drill-downs:
   - `SELECT campaign.name, ad_group.name, metrics.clicks, metrics.impressions, metrics.cost_micros, metrics.conversions, metrics.cost_per_conversion FROM ad_group WHERE segments.date DURING LAST_30_DAYS ORDER BY metrics.cost_micros DESC`
4. Calculate: total spend, total conversions, blended CPA, CTR, impression share
5. Flag anomalies against benchmarks from optimization-framework.md
6. Present as formatted tables

### `keywords`

Keyword performance + new opportunity discovery.

1. Load `reference/keyword-strategy.md` and `yourco-seo-keywords.md`
2. Run GAQL for keyword performance:
   - `SELECT ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type, metrics.clicks, metrics.impressions, metrics.cost_micros, metrics.conversions, ad_group_criterion.quality_info.quality_score FROM keyword_view WHERE segments.date DURING LAST_30_DAYS`
3. Run GAQL for search term report:
   - `SELECT search_term_view.search_term, metrics.clicks, metrics.impressions, metrics.conversions FROM search_term_view WHERE segments.date DURING LAST_30_DAYS ORDER BY metrics.impressions DESC`
4. Cross-reference with Ahrefs MCP:
   - Use `keywords-explorer-overview` for volume/difficulty on top terms
   - Use `keywords-explorer-matching-terms` to expand from seed keywords
5. Identify gaps: keywords in `yourco-seo-keywords.md` not yet in paid campaigns
6. Output: performance table + opportunity list with est. volume and CPC

### `campaigns`

Campaign structure review.

1. Load `reference/campaign-playbook.md`
2. Run GAQL: `SELECT campaign.name, campaign.status, campaign.advertising_channel_type, campaign_budget.amount_micros, campaign.bidding_strategy_type FROM campaign ORDER BY campaign.name`
3. For Search campaigns, drill into ad groups: `SELECT campaign.name, ad_group.name, ad_group.status FROM ad_group`
4. For PMax campaigns, check asset group health: `SELECT campaign.name, asset_group.name, asset_group.status, asset_group_listing_group_filter.type FROM asset_group`
5. Compare against documented structure in playbook
6. Flag: missing campaigns, inactive ad groups, over-fragmentation (too many campaigns starving data), structure deviations
7. Check if PMax and Demand Gen campaigns exist (recommended for YourCompany)

### `pmax`

Performance Max analysis and optimization.

1. Load `reference/campaign-playbook.md` and `reference/optimization-framework.md`
2. Run GAQL for PMax overview: `SELECT campaign.name, metrics.conversions, metrics.conversions_value, metrics.cost_micros, metrics.impressions, metrics.clicks FROM campaign WHERE campaign.advertising_channel_type = 'PERFORMANCE_MAX' AND segments.date DURING LAST_30_DAYS`
3. Check asset performance: `SELECT asset.name, asset.type, asset_group_asset.performance_label FROM asset_group_asset WHERE asset_group_asset.performance_label IN ('LOW', 'LEARNING')`
4. Review audience signals: `SELECT campaign.name, campaign_audience.resource_name FROM campaign_audience`
5. Flag: Low-rated assets older than 4 weeks, campaigns below 50 conversions/30 days (insufficient learning data), campaigns where Display/YouTube eats disproportionate budget
6. Output: asset health scorecard + audience signal recommendations

### `audit`

Full account health check.

1. Load all reference files
2. Run performance, keywords, campaigns, and pmax workflows internally
3. **Traditional checks:** quality score distribution (flag < 5), wasted spend (high cost, zero conversions), negative keyword gaps, ad relevance scores, impression share lost to rank/budget, landing page mismatches
4. **Modern checks (2025-2026):**
   - Conversion tracking health: enhanced conversions enabled? Consent Mode active? Server-side tagging deployed?
   - First-party data: Customer Match lists uploaded? Offline conversions feeding back?
   - Match type balance: still over-weighted on exact/phrase? Broad match + Smart Bidding in use?
   - PMax asset health: any Low-rated assets older than 4 weeks?
   - Campaign consolidation: too many campaigns fragmenting conversion data?
   - Bid strategy: any campaigns still on Manual CPC or ECPC (defunct)?
   - Demand Gen: campaign exists? Product feed connected?
5. Cross-reference with Ahrefs for competitor keyword gaps
6. Output: prioritized findings (Critical / Warning / Info) with specific recommendations for the ads owner

#### Prompt-Pattern Extension

When the user asks for a Claude-style Google Ads audit, or references paid-media MCP audit prompts, add these read-only checks to the audit output:

1. **Wasted search terms:** Pull the last 30 days of search terms, group by intent, and flag spend with zero conversions, off-intent terms, and converting terms that should become exact or phrase keywords. Do not apply negatives automatically.
2. **Account health:** Check campaign structure, low quality scores, high spend with no conversions, conversion-signal gaps, disapproved ads, landing page mismatch, budget-lost impression share, and outdated bid strategies.
3. **CPA drift:** Compare CPA and conversion volume across 7, 14, 30, and 90 day windows. Identify where CPA is rising faster than useful conversion volume.
4. **Cross-platform conversion quality:** Compare Google Ads conversions against the owner's analytics and downstream data, such as GA4, HubSpot or Metabase. Use the owner's designated sources of truth for lifecycle, pipeline, revenue and ARR claims.
5. **Top-spend keyword review:** Review the top 25 keywords and search terms by spend. For each, assess spend, conversions, CPA, quality score when available, landing page, match type, ICP fit, and recommended action.

Safety rule: this extension is advisory by default. Any negative keyword, bid, budget, campaign, ad, tracking, or landing-page change must be shown as a proposed diff and approved explicitly before execution.

### `budget`

Budget allocation and spend pacing.

1. Load `reference/optimization-framework.md`
2. Run GAQL: `SELECT campaign.name, campaign_budget.amount_micros, metrics.cost_micros, metrics.impressions, metrics.search_impression_share, metrics.search_budget_lost_impression_share FROM campaign WHERE segments.date DURING LAST_30_DAYS`
3. Calculate: spend rate vs budget, days remaining in period, projected over/underspend
4. Identify campaigns losing impression share to budget (underfunded winners)
5. Identify campaigns with low CPA that could absorb more budget
6. Output: reallocation recommendations with projected impact

### `compete`

Competitive intelligence.

1. Load `reference/keyword-strategy.md` and `competitive.md`
2. Run GAQL for auction insights: `SELECT campaign.name, auction_insight.display_domain, auction_insight.impression_share, auction_insight.overlap_rate, auction_insight.position_above_rate FROM auction_insight`
3. Use Ahrefs `site-explorer-paid-pages` for competitor landing pages
4. Use Ahrefs `site-explorer-organic-competitors` for organic overlap
5. Use Ahrefs `keywords-explorer-overview` on competitor brand terms
6. Output: who YourCompany competes against in auctions, their messaging, keyword gaps

### `copy`

Draft Responsive Search Ad components.

1. Load YourCompany voice, positioning, and keyword context
2. Run `gads.py gaql` on `ad_group_ad` (metrics by ad) to see current top-performing ads
3. Generate: 15 headline variants (max 30 chars each), 4 description variants (max 90 chars each)
4. Follow Google Ads editorial policies (no excessive caps, no misleading claims)
5. Include target keyword naturally in at least 5 headlines
6. Present draft for review (Tier 2)

### `report [weekly|monthly]`

Formatted report for the ads owner or team.

1. Run `performance` workflow for the specified period
2. Add: top 5 keywords by conversions, top 3 campaigns by ROI, key changes from prior period
3. Include recommendations from `audit` (abbreviated)
4. Format as markdown report
5. Save to vault: `Inbox/Google Ads Report - YYYY-MM-DD.md`
6. If sending to the ads owner: draft email (Tier 3, requires confirmation)

## Integration with Other Skills

| Skill | How used |
|-------|----------|
| marketing | Parent meta-skill. Delegates to google-ads for paid search work. |
| Ahrefs MCP | Keyword research, competitor analysis, SERP data. Load via ToolSearch. |
| comms | Voice rules for ad copy and external reports. |
| task-management | Create action items from audit findings. |
| Apollo MCP | Company enrichment for ABM audience targeting. |

## Safety Rules

### Tier 1 (no confirmation)
- All read-only MCP queries (performance, keywords, campaigns, budget data)
- All Ahrefs MCP calls
- Reading reference files and vault content

### Tier 2 (soft confirm: present output, wait for OK)
- Audit recommendations before saving
- Ad copy drafts before marking as ready
- Budget/bid optimization recommendations
- Report generation before saving to vault

### Tier 3 (hard confirm: user must explicitly approve)
- Sending any report or recommendations to the ads owner via email/Slack
- Any future write operations if MCP is upgraded

## State

File: `x_System/Assistant/google-ads/_state.json`

```json
{
  "last_performance_pull": null,
  "last_audit": null,
  "last_report": null,
  "reports_generated": 0,
  "audits_run": 0
}
```

## Related


- [[YourCompany]]
