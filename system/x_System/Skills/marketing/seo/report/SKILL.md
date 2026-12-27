---
name: seo-report
description: Monthly comprehensive SEO report. Revenue attribution, visibility score, AI visibility (Share of Model), topic cluster performance, technical health, content pipeline.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: Monthly SEO Report

Comprehensive monthly report that prioritizes business impact over technical details. Leads with revenue attribution and visibility, includes AI visibility as a dedicated section, and retires misleading vanity metrics. Delegates to sibling sub-skills for each analysis section.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP)
- `registry.md` (resolve product slug)
- `seo-strategy.md` (KPIs, reporting structure, retired metrics)

Read state: `x_System/Assistant/seo/_state.json`

## Key Principles

### Revenue First
Frame everything as: "Organic search contributed $X in attributed revenue this month, representing Y% of total website conversions." Nobody cares about DR if you can show organic contributed $1.2M in revenue last quarter.

### Visibility Score as Primary Metric
`Visibility Score = Sum(Keyword Volume x CTR by Position x Market Share) / Total Market Opportunity`

This single number communicates market presence better than any ranking spreadsheet.

### Share of Model for AI Visibility
How frequently the brand appears in AI responses vs competitors. Reported per platform and as overall aggregate.

### Retired from This Report
Do NOT include these as headline metrics (they may appear as supporting context only):
- Organic traffic without revenue context
- Total impressions without intent segmentation
- Average keyword position
- Domain Authority / Domain Rating as a goal (OK as competitive comparison)
- Total backlink volume without quality context
- Bounce rate (replaced by GA4 engagement rate)

## Report Structure

The monthly report follows this exact structure (from `seo-strategy.md`):

### 1. Executive Summary (3 bullets)
Connect SEO to business outcomes. Example:
- "Organic search drove $X in attributed revenue (+Y% MoM)"
- "Search visibility increased Z% with gains in [cluster]"
- "AI citations grew across [platforms], with SoM at X% vs [competitor] at Y%"

### 2. Revenue and Pipeline Contribution
- Organic revenue by product (from GA4 data-driven attribution, if available)
- Qualified leads via CRM (from Attio/HubSpot, if UTM tracking is configured)
- HubSpot contacts from search, **YourCompany and YourProduct in separate rows, never one total**: run `python3 x_System/Skills/marketing/seo/daily-agent/scripts/search_contacts.py --month YYYY-MM` and copy both blocks. Split deals the same way by HubSpot pipeline: the YourProduct pipeline is YourProduct, the others are YourCompany.
- Content ROI: revenue attributed to organic / cost of content production
- If revenue data unavailable: note the gap and recommend GA4 + CRM attribution setup

### 3. Search Visibility and Competitive Positioning
Delegate to: `rankings` sub-skill
- Visibility Score (current vs previous month)
- Keywords in Top 3 / Top 10 / Top 100 (with deltas)
- SERP Feature Ownership (snippets, PAA, AI Overviews)
- Competitive visibility comparison (batch-analysis on product vs top 3 competitors)

### 4. AI Visibility / GEO Scorecard
Delegate to: `geo` sub-skill
- Share of Model across all 6 platforms
- Mention and impression trends
- Top cited pages
- Accuracy of AI responses about the brand
- Competitive SoV comparison

### 5. Topic Cluster Performance
Derived from: `rankings` + `keywords` data
- Visibility, traffic, and conversions per topic cluster (from `{slug}-seo-keywords.md`)
- Which clusters are growing vs declining
- Content gaps within clusters

### 6. Backlink Summary
Delegate to: `backlinks` sub-skill (summary only)
- Referring domain count and 30-day net change (link velocity)
- Top 3 new quality referring domains this month
- Broken backlinks pending reclamation
- Competitive comparison (refdomains vs top 3 competitors)

### 7. Technical Health
Delegate to: `audit` sub-skill (summary only)
- P0/P1 issue count and trend direction
- Core Web Vitals status (pass/fail per metric)
- AI Crawler Accessibility status
- E-E-A-T signal status
- Key issues to fix this month

### 8. Content Pipeline
Delegate to: `content-ideas` sub-skill (top 5 only)
- Top 5 content opportunities with priority scores
- Status of previously recommended content (published / in progress / not started)

### 9. Recommended Actions (max 10)
Prioritized list of actions for the next month, with estimated impact:
| # | Action | Expected Impact | Owner | Effort |

## Workflow

1. Run the following analyses (delegate to sibling sub-skills or run inline):
   - `status` (inline in router): current domain metrics with baseline comparison
   - `rankings`: visibility score, SERP features, topic clusters, winners/losers
   - `backlinks`: summary stats, growth trend, reclamation opportunities
   - `audit`: P0/P1 issue summary, CWV status, AI crawler accessibility, E-E-A-T signals
   - `geo`: Share of Model across platforms, SOV, citation analysis
   - `content-ideas`: top 5 opportunities with scores
2. Compile into monthly report following the 9-section structure above
3. Include Visibility Score delta and Share of Model prominently in the executive summary
4. Save to `x_System/Assistant/seo/reports/report-{slug}-YYYY-MM.md`
5. Update `_state.json`:
   - Set `last_report.{slug}` to today's date
   - Increment `reports_generated`
   - Update `baseline_metrics.{slug}` with current metrics (for next month's comparison)

## Output

Full monthly report saved to: `x_System/Assistant/seo/reports/report-{slug}-YYYY-MM.md`

State updated with report metadata and refreshed baselines.

## Related

- Parent router: `marketing/seo/SKILL.md`
- All sibling sub-skills (keywords, rankings, competitors, backlinks, audit, content-ideas, serp, geo)
- `marketing/reference/seo-strategy.md` - KPIs, retired metrics, reporting structure

[[Work]]

## Daily log entry

When this run logs to `x_System/Assistant/daily/YYYY-MM-DD.md`, the heading must be `## [seo-monthly-report] h:mm AM/PM <TZ> - <title>` (tag first, lowercase, 12-hour time with AM/PM and the owner's time zone). Put the site and month in the title, e.g. `SEO monthly report ({slug}, 2026-09)`. Commit with `[seo-monthly-report]` in the commit message. Full rule: `x_System/Assistant/AGENTS.md` "Daily Log Entry Format".

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `seo-monthly-report` (`routine_type: goal_driven`).

- **Outcome:** Deliver a verified monthly SEO performance diagnosis for company.example that connects organic shifts to concrete next-month priorities. **Owner role:** CEO (fallback: SEO Lead). **Primary measure:** Monthly report delivered with 100 percent source transparency and at least one evidence-backed next-month priority adopted. **Review horizon:** 30 days. **Harm if stalled:** Monthly SEO reviews hide broken data sources or report traffic without actionable priorities.
- **Move:** Pull prior-month verified metrics, save report-{slug}-YYYY-MM.md with every failed source listed explicitly, and lead the summary with the top verified priority and link.
- **Experiment:** When recommending an uncertain monthly SEO bet, express it as one bounded experiment in state/experiments.jsonl with controls and review date (never take live pages offline). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read state/active-agent-learning.jsonl and any replies since the last run in the owner's configured reporting thread, if available. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Cross-check available Search Console, GA4 and Ahrefs data, qualified signups from the configured analytics source, and recent site changes across up to 3 rounds.
- **Output:** Prepare a short scannable summary titled 'SEO monthly report' with the report link. Only with the owner's approval, post it to the configured reporting thread via --job-output status and route blocking failures to the configured error channel.
