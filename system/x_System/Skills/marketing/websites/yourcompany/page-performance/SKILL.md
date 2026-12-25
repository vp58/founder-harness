---
name: yourcompany-page-performance
description: Analyze one or more YourCompany pages for indexing, traffic, and ranking movement after a publish or refresh. Uses Google Search Console, GA4, the master content sheet, and Ahrefs MCP.
user-invocable: true
argument-hint: [url-or-slug[,url-or-slug...]] [--batch ...] [--limit N] [--dry-run]
allowed-tools: Read, Bash, Grep, Glob
deps: [utilities/api/google-search-performance]
version: 1.0
last_updated: 2026-04-29
exportable: true
---

## P0: WordPress MCP Scope Boundary

Restrict automated WordPress changes to the scoped `yourco-wordpress` MCP content tools rather than site-admin controls.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Hand off to the site administrator rather than attempting via automation: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.

- Scope every job up front into MCP content operations vs site-admin requests before planning, and do not propose automated fixes that require theme, plugin, or hosting changes.
- Elevated or direct WordPress credentials must NOT be used to route around this policy.




# YourCompany Page Performance

Use this when the owner wants to understand whether a published or refreshed YourCompany page is:
- indexed in Google
- gaining or losing search visibility
- gaining or losing GA4 organic traffic
- moving up or down in rankings

This skill is YourCompany only in v1. It uses the master content sheet as the source of truth.

Mandatory shared context: `yourcompany/references/website-content-operations.md`

Before running page analysis, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`

## Default Sources

- Master sheet: `YourCompany Website Master Content Database`
- Tabs: `Blog Posts`, `Demand Pages`
- GSC property: `sc-domain:company.example`
- GA4 property: `properties/<GA4_PROPERTY_ID>`
- Rankings: Ahrefs MCP when available, otherwise fall back to GSC position direction
- Direct Ahrefs fallback: `scripts/fetch_ahrefs_keywords.py` pulls exact-URL organic keyword snapshots via the shared cached client `utilities/api/ahrefs-api/scripts/ahrefs_client.py`. The client reads the Ahrefs API key from macOS Keychain and caches each (endpoint+params) query on disk for ~21 days (repeat queries cost 0 units). See `utilities/api/ahrefs-api/README.md` for configuration details.

## Invocation Shapes

Examples:

```text
/page-performance https://company.example/employee-onboarding-email-templates/
/page-performance /performance-management-tools/,/employee-onboarding-email-templates/
/page-performance batch refreshed-since:2026-04-01 --limit 10
/page-performance batch tab:Demand Pages --limit 5 --dry-run
```

Accepted target styles:
- full URL
- slug like `/employee-onboarding-email-templates/`
- `content_key`
- WordPress object ID

## Required Workflow

For normal single-page or multi-page runs, use the runner:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/run_page_performance.py \
  <url-or-slug> --apply
```

The sections below describe the runner's internal steps and the manual fallback path.

### 1. Resolve targets from the master sheet

Read both tabs and resolve targets against:
- `published_url`
- `canonical_url`
- `target_slug`
- `content_key`
- `wp_object_id`

Use the helper functions in:
- `scripts/page_performance_lib.py`

### 2. Canonical update date

For before/after framing use:
1. `refresh_completed_on`
2. `published_date`
3. `scheduled_publish_date`
4. `last_updated`

If the sheet is missing a meaningful update date and WordPress context is needed, fetch it before finalizing the verdict.

### 3. Google data pull

For each resolved page, run:

```bash
python3 x_System/Skills/utilities/api/google-search-performance/scripts/fetch_page_metrics.py \
  --url <canonical-url> --pretty
```

This returns:
- GA4 windows: `7/14/30/90/365`
- GSC windows: `7/14/30/90/365`
- GSC query winners/losers for trailing 30d vs prior 30d
- URL Inspection output when available

### 4. Parallel page sub-agents

If there is more than one page, spawn one sub-agent per page, capped at 5 concurrent page agents.

Each page agent owns exactly one page and must:
- read the resolved row metadata
- read the Google JSON output for that page
- query Ahrefs MCP or the direct Ahrefs helper for ranking direction and current top keyword context
- produce:
  - ranking trend (`up`, `flat`, `down`, `unknown`)
  - top keyword summary
  - concise verdict
  - recommended next action

The page agent must not edit the master sheet directly.

### 5. Verdict rules

The final page verdict must be one of:
- `early-positive`
- `early-neutral`
- `watch`
- `declining`
- `needs-investigation`
- `data-gap`

Use these heuristics:
- `indexed` or `gsc_visible` plus rising impressions is a positive early signal even if clicks are still small
- falling GA4 sessions and falling GSC clicks together is a decline signal
- not indexed or not visible after a meaningful interval is `needs-investigation`
- if the data source is missing or inconclusive, use `data-gap`

### 6. Report artifact

Write a run JSON bundle first, then render the markdown report:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/build_page_performance_report.py \
  --input-json <run-json> \
  --output x_System/Assistant/reports/yourcompany-page-performance/YYYY-MM-DD/run-<timestamp>.md
```

The run JSON should contain:
- `target`
- `google_result`
- `ahrefs_summary`
- `sheet_update`

### 7. Sheet writeback

After the report path is known, write back:
- latest `gsc_*` and `ga_sessions` values
- `perf_*` summary fields

Use:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/upsert_page_performance.py \
  --input-json <run-json> [--apply]
```

Default to dry-run unless the user asked for a real run. After any write, read back and verify the edited row(s).

## Output Requirements

For each page, answer:
- Is it indexed or at least visible in GSC?
- Are impressions up or down?
- Are clicks up or down?
- Is GA4 organic traffic up or down?
- Are rankings improving or slipping?
- Which queries are winning or losing?
- What should happen next?

## Notes

- Treat URL Inspection as the strongest indexation signal when it succeeds.
- If Ahrefs is unavailable, say that rankings are using GSC position direction only.
- The report must always include an `Ahrefs` section, even when Ahrefs is unavailable.
- Multi-page runs should end with a short ranked summary across all pages plus the saved report path.

[[Work]]
