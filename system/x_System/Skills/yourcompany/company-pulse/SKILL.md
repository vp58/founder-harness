---
name: company-pulse
description: Scans configured sources such as Slack, Microsoft Teams, HubSpot, Gmail, Metabase, ChartMogul, and Attio for the top 5-10 most important company events in the last 24 hours. Deduplicates against prior daily briefs. Gives the morning brief its company events and decisions.
user-invocable: true
argument-hint: "[hours]", "[focus area]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
deps: [slack-api, utilities/api/teams-api, gmail-api, chartmogul-api, yourcompany/yourcompany-metrics, vault-ace]
version: 1.5
last_updated: 2026-08-28
---

# Skill: Company Pulse

Surfaces the top 5-10 most important things that happened at YourCompany in the last 24 hours. Pulls from every connected system, deduplicates against prior briefs, and hands the few that matter to the morning brief.

This is not a triage skill (it doesn't process or archive items). It's an awareness skill: what happened that the CEO should know about.

## Dependencies

- `x_System/Skills/utilities/api/slack-api/SKILL.md` - Slack channel reads via direct Slack Web API (`x_System/Skills/utilities/api/slack-api/scripts/slack_read.py`), not MCP
- `x_System/Skills/utilities/api/gmail-api/SKILL.md` - Gmail search (work account)
- `x_System/Skills/utilities/api/chartmogul-api/SKILL.md` - Revenue and churn signals
- `x_System/Skills/yourcompany/yourcompany-metrics/SKILL.md` - Product metrics
- `x_System/Skills/utilities/attio/SKILL.md` - CRM activity
- `x_System/Skills/vault-ace/SKILL.md` - vault conventions
- Use the CRM designated as the system of record for YourCompany and YourProduct opportunities. If you use HubSpot, read deals via `x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py` (read-only).
- HubSpot access via direct HubSpot API (no MCP dependency)

## Source Coverage Contract (Mandatory)

Before ranking events, run a connector preflight and record source status for:

- HubSpot
- Attio

Status options are:
- `ok` - primary path succeeded this run
- `degraded` - fallback path succeeded after primary path failed
- `blocked` - no read path worked

Never silently omit a source. The output must include a `Source Coverage` line listing both statuses and failure reasons for any `blocked` source.

Current session baseline (audit):
- CRM: use the designated system of record for opportunities, renewals and expansions. Do not report a status for retired systems.
- HubSpot: no MCP dependency, use direct API
- Slack: use the direct Slack Web API (`x_System/Skills/utilities/api/slack-api/scripts/slack_read.py`), not MCP
- Attio: use the direct Attio REST API (`x_System/Skills/utilities/attio/scripts/attio_read.py`), not MCP

## Trigger

- Called by `morning-pulse`, when this pack is on
- `/yourcompany/company-pulse` (direct invocation)
- "What happened at YourCompany yesterday", "company pulse", "company highlights"

## Inputs

- `$HOURS` (default: 24) - lookback window in hours
- `$FOCUS` (optional) - focus area: sales, product, team, customer, revenue

## Workflow

### Step 1: LOAD PRIOR BRIEFS (dedup baseline)

Read the last 7 daily briefs from `Inbox/Daily Briefs/` and note every company event they mention, in any section. Build a set of previously reported events (by topic/entity key) so we don't re-report stale news.

```
Glob: Inbox/Daily Briefs/Daily Brief 2026-*.md
Read last 7 files, note every company event in them
Build dedup set: {event_key: date_first_reported}
```

An event is considered "already reported" if the same topic+entity combination appeared in any brief within the last 7 days, UNLESS there is genuinely new information (status change, resolution, escalation, new data point).

### Step 2: SCAN SYSTEMS (parallel subagents)

Launch parallel scans across all connected systems. Each scan returns candidate events ranked by importance.

**2a. Slack scan**

Search key YourCompany Slack channels for significant messages in the last $HOURS hours. Use the direct Slack Web API (read-only), NOT MCP:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/slack_read.py \
  scan --channels general,sales,product,customer-success-team,gong-customer-success,solutions-engineering,marketing,ceo-assist \
  --hours $HOURS --limit 30
```

The script reads the `slack-user-token` from Keychain internally (never on the command line) and returns JSON per channel: `{status, count, messages:[{ts,user,text}]}`. Channels where the user is not a member return `status: not_found_or_not_member`; log those and proceed. This path uses `conversations.history` and does not require the `search:read` scope. Sending stays forbidden here (reads only).

**2b. Microsoft Teams scan**

Scan joined Teams channels and chats for the same `$HOURS` window and event criteria using `utilities/api/teams-api`, including replies where material. Use only the verified YourCompany configuration: tenant `00000000-0000-4000-8000-218408146937`, Graph CLI client `14d82eec-204b-4c2f-b7e8-296a70dab67e`, refresh account `ms-graph-refresh-token-yourcompany`. Reads only. Record Slack and Teams status independently; a failure in one connector must not suppress the other's results.

Priority channels (search these first):
- `#general` - company announcements
- `#sales` - deal wins/losses, pipeline updates
- `#product` - launches, bugs, incidents
- `#customer-success-team` - churn risks, escalations, expansions
- `#gong-customer-success` - call signals, CS conversation highlights
- `#solutions-engineering` - deploys, outages, technical milestones
- `#marketing` - campaign results, content performance
- `#ceo-assist` - EA flagged items

What to look for:
- Deal won/lost announcements
- Customer churn or expansion signals
- Product launches or significant deploys
- Incidents or outages
- Team announcements (hires, departures, promotions)
- Significant metrics shared (MRR updates, usage milestones)
- Customer escalations
- Partner or integration news

**2b. Pipeline scan (HubSpot deals, YourCompany and YourProduct)**

If HubSpot is your pipeline system of record, read deals with `python3 x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py --format json recent --days 1` and `... open`, then report:
- Deals that changed stage in the last 24 hours (`change_reasons` contains `stage_changed`; `recent` already excludes bulk-sync-only touches and is complete, so quote its stderr `coverage=complete` line as the CRM coverage evidence instead of reporting a cap)
- New deals created
- Deals marked closed-won or closed-lost
- Any deal with amount > $10K that moved
- Pipeline stage summary (YourCompany pipelines still carry the labels "Salesforce - Sales", "Salesforce - Renewals"; they are live HubSpot pipelines)

Never query retired CRM systems, stale BI pipeline cards or archived CRM mirror tables for current events. If you use Metabase, consult it for product metrics (2e) and explicitly historical questions.

**2c. HubSpot scan**

If you use HubSpot, use its CRM API to pull:
- Deals that changed stage (exclude sunset legacy products; never report retired-product deals as active pipeline)
- New contacts created from inbound
- Any deal with amount > $10K that moved

**2d. Gmail scan (work account)**

Search the owner's configured inbox for:
- Significant emails from direct reports or team leads, if any
- Customer escalation threads
- Investor or board communications
- Partner communications
- Anything flagged as important by the owner or their assistant, if they have one

Use query: `newer_than:1d (from:lead1 OR from:lead2 OR from:person_dhh OR from:lead3 OR label:important OR label:assistant-flag-for-review)`

**2e. Metabase scan**

Use `mcp__metabase__*` tools to pull key dashboards:
- Daily active users trend
- New trial signups (last 24h)
- Trial-to-paid conversions
- Feature adoption changes
- Support ticket volume

Search for dashboards with names containing "daily", "executive", "CEO", "KPI", or "overview".

**2f. ChartMogul scan**

Use `x_System/Skills/utilities/api/chartmogul-api/SKILL.md` to pull:
- MRR changes (new, expansion, contraction, churn, reactivation)
- Any customer that churned in the last 24h
- Any customer that expanded
- Net new MRR vs churn MRR (daily delta)

**2g. Attio CRM scan**

Use the direct Attio REST API (read-only), NOT MCP:

```bash
python3 x_System/Skills/utilities/attio/scripts/attio_read.py whoami
python3 x_System/Skills/utilities/attio/scripts/attio_read.py query --object companies --limit 500 --all --filter '{"last_interaction":{"interacted_at":{"$gte":"<window start, ISO 8601 UTC>"}}}'
python3 x_System/Skills/utilities/attio/scripts/attio_read.py query --object people --limit 500 --all --filter '{"last_interaction":{"interacted_at":{"$gte":"<window start, ISO 8601 UTC>"}}}'
```

The script reads the `attio-api-key` from Keychain internally and returns JSON records. Scope interaction reads to the same 24-hour window with the `last_interaction.interacted_at` filter and `--all`, so every record with an interaction in the window is returned. Attio coverage for the window is complete only when each query returns `"pagination_complete": true`; otherwise disclose it as partial. `whoami` returns the workspace identity. Pass a different `--filter '<Attio filter JSON>'` (for example `created_at`) to scope to newly created records. Use this to check:
- New interactions logged (calls, emails, meetings)
- Deal stage changes
- Tasks completed or created
- New records created

### Step 3: RANK AND FILTER

From all candidate events, rank by CEO importance:

| Signal | Importance Weight |
|--------|------------------|
| Revenue impact (churn, expansion, new deal) | 10 |
| Customer escalation or risk | 9 |
| Product incident or outage | 9 |
| Deal closed (won or lost) | 8 |
| Team change (hire, departure) | 8 |
| Significant product launch or deploy | 7 |
| Pipeline movement (large deal stage change) | 6 |
| Metric milestone or threshold crossed | 6 |
| Partner or integration news | 5 |
| Marketing campaign result | 4 |
| Routine operational update | 2 |

**Filtering rules:**
- Exclude events already in the dedup set (from Step 1) unless there's genuinely new info
- Exclude routine/automated messages (deploy bots, monitoring alerts with no action needed)
- Exclude events the owner directly participated in (they already know)
- Combine related events into a single entry (e.g., "3 new trials from a conference campaign" not 3 separate trial entries)

Select the top 5-10 events by importance score.

### Step 4: FORMAT

When called directly, show this table. For the morning brief, step 6 says where each event goes.

```markdown
## Company Pulse

Top events in the last 24 hours across the configured sources.

| # | Event | Source | Impact |
|---|-------|--------|--------|
| 1 | [Event description - specific, concrete] | [Slack #channel / HubSpot / ChartMogul / etc.] | [Revenue/Customer/Product/Team] |
| 2 | ... | ... | ... |
...

**Revenue snapshot:** MRR $XXXk (+/- $Xk vs yesterday). [X] new, [X] expansion, [X] churn.
**Pipeline:** [X] deals moved, [X] new opportunities, [X] closed.
```

Each event entry must be:
- Specific and concrete (company names, dollar amounts, feature names)
- One line, scannable on a phone
- Sourced (which system it came from)
- Categorized by impact area

### Step 5: WHAT NEEDS THE OWNER

Look for events that only the owner can settle: a customer about to leave, a deal or a price that waits for them, an incident without an owner, a team that is blocked. For each one, open the source and check that it is still open. Then write the decision, what is at stake and by when, your recommendation, and the link. Bring none if there is none, and never more than three.

An event is not a decision. "Attend the 2 PM call" and "focus on growth" do not belong here, and neither does anything someone else can do.

### Step 6: HAND OVER

**Called by the morning pulse:** return material, not a finished section. The pulse and `x_System/Skills/personal/day-planning/SKILL.md` choose the one result of the day, so do not rank the owner's day here. The format is `x_System/Skills/triage/reference/daily-brief.md`:

- outages, incidents and complaints that are getting worse go to `## Exceptions`
- the decisions from step 5 go to `## Needs you`, where at most three moves fit for the whole page
- at most three other events go to `## Good to know`, one line each with a link
- a source that could not be read goes to `## Not checked`, with the reason

**Called directly:** save the full table to `Inbox/Company Pulse YYYY-MM-DD.md` and show it in the conversation.

## Event Description Rules

- Use specific names, not pronouns or generic labels. "Acme Corp churned ($2.4K MRR)" not "A customer churned."
- Include dollar amounts for any revenue event.
- Include person names for team events.
- For deals: include company name, deal size, and stage.
- For product: include feature name and user impact.
- For incidents: include duration and resolution status.

## Dedup Contract

An event matches a prior brief entry if:
- Same company/person AND same topic category (e.g., "Acme Corp churn" matches "Acme Corp churn risk" from 3 days ago)
- Same metric AND same direction (e.g., "MRR dropped" matches a prior "MRR decline" entry)

An event is allowed despite matching if:
- There is a STATUS CHANGE (risk escalated to actual churn, deal moved from negotiation to closed-won)
- There is a NEW DATA POINT (updated dollar amount, new timeline, resolution)
- The prior entry is 7+ days old

When updating a prior event, format as: "[Update] Acme Corp churn - now confirmed, $2.4K MRR lost (previously flagged as risk on Mar 3)"

## Error Handling

| System | On failure |
|--------|-----------|
| Slack (direct API via slack_read.py) | Log error, proceed with other systems. Note "Slack unavailable" in output header. |
| Microsoft Teams (Graph API) | Log error, proceed with Slack and other systems. Note "Microsoft Teams unavailable" in output header. |
| HubSpot API | Log error, proceed. Pipeline events will be missing; say so explicitly and post the exact error to #errors. Never fill the gap from an old CRM. Mark HubSpot as `blocked` in Source Coverage. |
| Gmail API | Log error, proceed. Email signals will be missing. |
| Metabase MCP | Log error, proceed. Product metrics will be missing. |
| ChartMogul API | Log error, proceed. Revenue snapshot will show "ChartMogul unavailable" instead of numbers. |
| Attio (direct REST API via attio_read.py) | Log error, proceed. CRM activity will be missing. Mark Attio as `blocked` in Source Coverage. |
| Prior briefs (dedup) | Skip dedup, proceed with all events. Note "Dedup skipped - prior briefs unreadable." |
| All systems down | Return: "Company Pulse unavailable - all systems unreachable." Do not block morning pulse. |

## Rules

- Never include confidential financial details beyond what's in the brief (no runway, burn, margin, segment splits).
- Customer-level commercial data (deal size, MRR) is fine for internal pulse.
- Never surface M&A, investor, or board-level activity in the company pulse (that's confidential per SOUL.md).
- If a system is unreachable, note it and continue with available systems. Never block the entire pulse on one failed source.
- In the full table, always include `Source Coverage: HubSpot=[status], Attio=[status]`. In the brief, name only what failed.
- Never claim HubSpot or Attio coverage unless at least one live read query succeeded for that source in this run.
- Read deals only from the CRM the owner uses today. An old CRM or a copy of one is history.
- Slack and Attio reads use the direct API scripts (`slack_read.py`, `attio_read.py`), not MCP. Never use MCP for Slack or Attio. Never use any path for Slack sending here (this is a read-only awareness skill).
- In the full table, always include the revenue snapshot line.

## Related

- `morning-pulse` - calls this as a step
- `triage` - different purpose (processes items); pulse is read-only awareness
- `yourcompany/yourcompany-metrics` - deeper metrics drill-down
- `triage/reference/daily-brief.md` - daily brief format spec

[[Work]]
