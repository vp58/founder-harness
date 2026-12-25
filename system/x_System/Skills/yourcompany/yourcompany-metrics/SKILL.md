---
name: yourcompany-metrics
description: Pulls core YourCompany business metrics from Metabase and formats them for the daily brief. Revenue, sales pipeline, product/usage stats.
user-invocable: true
argument-hint: [discover|brief|full]
disable-model-invocation: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
version: 1.1
last_updated: 2026-05-25
---

> **Credentials:** Use the configured secret store. If you use macOS Keychain (service `harness-secret`), read credentials via `x_System/Scripts/get-secret.sh <name>`. Never read plaintext credential files directly. See [[Secrets Management]] for the canonical pattern.

# Skill: YourCompany Metrics

If you use Metabase, queries your configured instance for core business metrics and formats them for inclusion in the daily brief or standalone reporting.

## Connection

- **Metabase instance**: `https://your-service.metabaseapp.com/`
- **MCP server**: `metabase` (use read-only mode if configured in `.mcp.json`)
- **API key**: Keychain secret `metabase-api-key`, read via `x_System/Scripts/get-secret.sh metabase-api-key` when direct API access is needed. Never output the key.
- **State file**: `x_System/Assistant/metrics/_state.json`

## Arguments

Argument: $ARGUMENTS (default: `brief`)

- `discover` - Explore Metabase: list all dashboards, collections, and saved questions. Save the mapping to state file. Run this first or when dashboards change.
- `brief` - Generate the `## Metrics` section for today's daily brief. Uses the card/question IDs from state file.
- `full` - Full metrics report with trends, comparisons, and commentary. Standalone output or for weekly review.

## MCP Tools

The Metabase MCP server provides read-only tools. Before first use, run `ToolSearch` to discover available tools. Key tools:

- `list_dashboards` - Find all dashboards
- `get_dashboard` - Get dashboard details and card layout
- `execute_dashboard_card` - Run a specific card within a dashboard
- `execute_card` - Run a saved question/card by ID
- `execute_query` - Check whether the MCP server provides this tool. If unavailable and API access is approved, use `x_System/Scripts/get-secret.sh metabase-api-key` then `POST /api/dataset` with the configured database ID and a read-only native query. Verify table names and join keys against your warehouse schema.
- `search_content` - Search across dashboards, cards, collections
- `list_collections` - Browse collection hierarchy
- `get_card` - Get card/question metadata

> **Sales pipeline.** Pull live pipeline from your active CRM. Never use a deprecated CRM warehouse sync. If HubSpot is your active CRM, pull pipeline value, open deals and closed-won from HubSpot deals via `x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py`; `_state.json` `sales.pipeline_value` has `source: hubspot_deals`. Never map a deprecated-CRM Metabase card to a current metric during Discover. Check `Atlas/Reference/CRM System of Record.md` if available.

## Discover Flow

Run with `discover` argument on first use or when dashboards change.

1. **List all dashboards**: Use `list_dashboards` to get the full inventory.
2. **List collections**: Use `list_collections` to understand the organization.
3. **Search for key terms**: Search for "revenue", "ARR", "MRR", "pipeline", "usage", "signups", "churn", "retention" using `search_content`.
4. **Inspect promising dashboards**: Use `get_dashboard` on each to see what cards they contain.
5. **Map card IDs**: For each metric category below, identify the card ID that provides the data.
6. **Save mapping**: Write the discovered mapping to `x_System/Assistant/metrics/_state.json`.
7. **Report findings**: Present the owner with the full dashboard inventory and recommended card mapping for approval.

### State File Format

```json
{
  "last_discovery": "2026-02-25T10:00:00",
  "last_brief": "2026-02-25T08:00:00",
  "metric_cards": {
    "revenue": {
      "arr": { "card_id": null, "dashboard_id": null, "description": "" },
      "mrr": { "card_id": null, "dashboard_id": null, "description": "" },
      "net_new_mrr": { "card_id": null, "dashboard_id": null, "description": "" },
      "churn_rate": { "card_id": null, "dashboard_id": null, "description": "" }
    },
    "sales": {
      "pipeline_value": { "card_id": null, "dashboard_id": null, "description": "" },
      "deals_closed_this_month": { "card_id": null, "dashboard_id": null, "description": "" },
      "new_trials": { "card_id": null, "dashboard_id": null, "description": "" }
    },
    "product": {
      "active_users": { "card_id": null, "dashboard_id": null, "description": "" },
      "signups_daily": { "card_id": null, "dashboard_id": null, "description": "" },
      "workflows_created": { "card_id": null, "dashboard_id": null, "description": "" }
    }
  },
  "dashboards": {},
  "custom_queries": {}
}
```

After discovery, null values get replaced with actual card IDs. Some metrics may require custom SQL queries instead of existing cards. Store those in `custom_queries`.

## Brief Flow

Run with `brief` argument (default). This is what triage calls.

1. **Read state file**: Load card mapping from `x_System/Assistant/metrics/_state.json`.
2. **Check mapping**: If card IDs are null, inform the owner that discovery hasn't been run yet. Offer to run `discover`.
3. **Execute each card**: For each mapped metric, use `execute_card` or `execute_dashboard_card` to get current values.
4. **Format output**: Generate the `## Metrics` section in daily brief format (see below).
5. **Update state**: Set `last_brief` timestamp.
6. **Return formatted section**: The calling skill (triage) inserts this into the daily brief.

### Daily Brief Metrics Format

```markdown
## Metrics

| Category | Metric | Value | vs Last Period |
|----------|--------|-------|----------------|
| Revenue | ARR | $X.XM | +X% |
| Revenue | MRR | $XXXk | +$Xk |
| Revenue | Net New MRR | $XXk | -- |
| Revenue | Churn Rate | X.X% | -0.X% |
| Sales | Pipeline | $X.XM | +X% |
| Sales | Closed (MTD) | $XXk (X deals) | -- |
| Sales | New Trials | XXX | +X% |
| Product | DAU/WAU | X,XXX / XX,XXX | +X% |
| Product | Signups (yesterday) | XXX | -- |

*Source: [Metabase](https://your-service.metabaseapp.com/) as of YYYY-MM-DD HH:MM*
```

Keep the table tight. No commentary in brief mode, just numbers. If a metric fails to load, show "--" with a note.

### Quarterly Target Comparison

After generating the metrics table, also produce a `## Quarterly Targets` section by comparing actuals against the targets in `reference/quarterly-targets.yaml`.

1. **Read targets**: Load `x_System/Skills/yourcompany/yourcompany-metrics/reference/quarterly-targets.yaml`.
2. **Calculate quarter progress**: Days elapsed since `quarter_start` / `quarter_days` from the file.
3. **Pull actuals**:
   - **YourCompany ARR Closed**: Sum of new business ARR closed this quarter. Use closed-won deals in the active CRM's sales pipeline with a close date in the quarter. If you use HubSpot, read them with `x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py`. Cross-check against new-business events in your revenue reporting system when available. Never pull current-quarter closes from a deprecated CRM or frozen historical tables. Completed prior quarters from before a CRM migration may use archived Metabase history, labelled historical. If the active CRM query fails, show "--" with the exact error.
   - **Retired Product Revenue**: When a product line is sunset, do not pull or report its revenue metric; drop the row from output.
   - **Total YourCompany ARR**: Use your authoritative ARR source. For ChartMogul, use `/metrics/arr`.
4. **Format output**:

```markdown
## Quarterly Targets

| Target | Goal | Actual | Gap | % of Target |
|--------|------|--------|-----|-------------|
| YourCompany ARR Closed (Q2) | $XXXK | $XXK | -$XXK | XX% |
| Total YourCompany ARR | $X.XM | $X.XM | +/-$XXK | XX% |

Quarter progress: XX% elapsed (Day XX of 91)
```

5. **Pace check**: If actual closed is below (% of target * % of quarter elapsed), flag in bold: "**Behind pace.**" If ahead, note "On pace." This gives the owner an instant read on whether the quarter is tracking.

When the quarterly targets file is missing or empty, skip this section with a note: "Quarterly targets not configured. Update `reference/quarterly-targets.yaml`."

A `target: null` means the target is not set: show "target not set" in the Goal column, skip the pace check for that row, and never substitute an old quarter's number. If today is before `quarter_start`, say "Q4 targets take effect <quarter_start>" and do not pace the current quarter's actuals against them. Use `quarter_days` from the file rather than assuming 91.

## Full Flow

Run with `full` argument. For weekly review or standalone reporting.

1. Run everything from Brief Flow.
2. **Add trends**: For each metric, query the last 4 weeks of data points if available.
3. **Add commentary**: Note significant changes (>10% movement either direction).
4. **Cohort data**: If available, include retention cohorts and expansion revenue.
5. **Format as standalone note**: Write to `Inbox/YourCompany Metrics - YYYY-MM-DD.md` with full analysis.

## Integration with Triage

During triage session close (Step 7), if the daily brief is being generated:

1. Triage calls this skill with `brief` argument.
2. This skill returns the formatted `## Metrics` section.
3. Triage inserts it at the TOP of the daily brief, before `## Important`.

The metrics section goes first because it provides the business context for everything else in the brief.

## Supplementary: ChartMogul API

If you use ChartMogul, pull metrics unavailable in Metabase or requiring finer granularity directly via the `chartmogul-api` skill:

| Use case | ChartMogul endpoint |
|----------|-------------------|
| Real-time MRR/ARR (may be more current than Metabase) | `/metrics/mrr`, `/metrics/arr` |
| MRR movement breakdown (new biz / expansion / contraction / churn / reactivation) | `/metrics/mrr` with `interval: day` or `month` |
| Blended churn rate, ARPA, LTV | `/metrics/all` |
| Customer-level subscription history | `/customers/{uuid}/subscriptions` |
| Subscription events (audit trail of starts, cancellations) | `/subscription_events` |

Use your designated MRR/ARR source when precision matters or when Metabase data appears stale. Check for reporting delays and differences in metric definitions.

---

## Relationship to saas-analyst skill

This skill is the **data layer** in a three-tier stack:

```
saas-analyst        (analysis + benchmarking + recommendations)
    |
yourcompany-metrics  (data fetching from configured sources)
    |
Atlas/Reference/YourCompany Financial Metrics.md  (confirmed point-in-time cache + SQL patterns)
```

This skill fetches and formats numbers. It does not interpret them. For benchmarking, investor framing, or strategic analysis of what the numbers mean, hand off to `saas-analyst`. Reference confirmed metrics and SQL patterns in `Atlas/Reference/YourCompany Financial Metrics.md`.

## Safety

- **Read-only**: Run the MCP server with the `--read` flag. No writes to Metabase.
- **No credentials in output**: Never display the API key or connection strings.
- **Tier 1**: All operations are read-only queries. No confirmation needed.

## Known Dashboards (from vault, may need updating)

These were referenced in vault notes and may or may not still exist:
- Dashboard 9: Attribution
- Dashboard 81: Leadership v2
- Dashboard 101: Website funnel

Run `discover` to get the current, complete list.

[[Work]]
