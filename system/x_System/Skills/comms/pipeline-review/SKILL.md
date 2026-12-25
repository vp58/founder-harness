---
name: pipeline-review
description: Quick CRM pipeline snapshot. Pulls overnight deal movements, new opportunities, renewals and stale pipeline items from the current CRM configured for YourCompany and YourProduct. Produces a Pipeline Pulse section for the Daily Brief.
user-invocable: true
argument-hint: "[company|all]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [attio, hubspot, vault-ace, comms/claim-verification]
version: 2.0
last_updated: 2026-10-04
exportable: true
---

# Skill: Pipeline Review

Quick snapshot of the YourCompany and YourProduct sales pipeline. Surfaces deal movements, new opportunities, renewals in review, stale items, and active proposals.

**CRM system of record (P0):** Use the CRM designated by the owner for current deals. Treat archived CRM data as historical only. Never use archived reports, frozen CRM mirrors or `reference/active-opportunities.sql` for current pipeline data. Never conclude "no opportunity" from historical data. If available, consult `Atlas/Reference/CRM System of Record.md` for the current source.

Use the approved active product lineup. Leave deals for retired products out of the active pipeline. Consult the current product catalog for scope.

## Dependencies

- HubSpot deals, read-only: `x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py` (primary and only live pipeline path)
- `x_System/Skills/utilities/api/hubspot/SKILL.md` - HubSpot auth, scopes, pitfalls
- `x_System/Skills/utilities/attio/SKILL.md` - Attio (if used for relationship context or deal tracking)
- Metabase - use archived Salesforce opportunities only for explicit historical questions, if available
- `x_System/Skills/vault-ace/SKILL.md` - vault conventions

## Claim Verification (Mandatory)

Pipeline reviews are Tier 3 outputs. Apply `x_System/Skills/comms/claim-verification/SKILL.md`:
- Run the inflation test on all deal status claims. A demo is not an implementation. A proposal sent is not a deal accepted. An outbound email is not a conversation.
- Run the test record test. Verify that CRM records referenced are real deals, not test/sandbox data (skip the "Test Pipeline").
- Run the bidirectional test on any relationship claims. "In discussions" requires evidence of a reply from the other party.

## Source Coverage Contract (Mandatory)

At the start of every run, validate live read access for:

- HubSpot deals (required)
- Attio (optional, relationship context)
- Dropbox Sign (optional, contract status): for deals moving to Closed Won or with a renewal in the window, `python3 x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup "<company>" <domain> <email>` lists every YourCompany agreement with them (order forms, SOWs, NDAs, consulting and partner agreements): status, who signed and on what date, and the request id. `files <id>` saves the signed PDF to `x_System/Attachments/Dropbox Sign/`. Calls queue themselves, so never run lookups in parallel by hand. Details: `utilities/api/dropbox-sign-api/SKILL.md` "Research and legal lookups". Report a signed or still-pending order form beside the deal.

Classify each as `ok`, `degraded`, or `blocked`, and include those statuses in the output. Leave retired CRM systems out of coverage reporting and availability checks.

HubSpot status mapping:
- `HubSpot=ok`: `hubspot_deals.py open` returned deals in this run.
- `HubSpot=blocked`: the deals read failed (report the exact HTTP error; a 403 on deals is a scope regression to fix, not "no pipeline").

## Error Handling

| System | On failure |
|--------|-----------|
| Current CRM | If using HubSpot deals, mark `HubSpot=blocked` and return "Pipeline Pulse unavailable - HubSpot deals unreachable: <exact error>". For other CRMs, report the affected source and exact error. Post to the configured error channel only with the owner's approval. Do not substitute archived CRM data for current records. |
| Attio | Log error, proceed. Note "Attio unavailable". |

## Trigger

- Called by `morning-pulse` orchestrator
- `/comms/pipeline-review` (direct invocation)
- "Pipeline check", "deal status", "what's in the pipeline"

## Workflow

### Step 1: PULL CRM DATA (HubSpot deals)

```bash
H=__HARNESS_HOME__/x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py
python3 $H --format json open            # every open deal, all YourCompany pipelines plus YourProduct, with owner, company, amount, close date, record URL
python3 $H --format json recent --days 1 # deals created, moved stage or with notes logged in the last 24 hours (complete; change_reasons per row)
python3 $H search --query "<company>"    # one account
```

- Migrated pipelines may retain legacy CRM prefixes. Verify that they are live in HubSpot and report them under their current business names, such as Sales, Renewals and Solutions Consulting.
- `recent` can include unrelated changes after bulk syncs. For movements, compare stage and amount against yesterday's brief rather than trusting `hs_lastmodifieddate` alone.
- After a migration, check for open deals with a close date in the past. Count them separately as "stale, close date passed" instead of inflating Active.

**Relationship notes (optional):** if a separate relationship database is configured, use it only for relevant relationship context.

**Historical questions only:** "what did we sell them in 2024", "who owned it before" may use Salesforce history if available in Metabase (`reference/active-opportunities.sql`, `ANALYTICS.DIM_OPPORTUNITIES`). Label the result historical.

### Step 2: CLASSIFY MOVEMENTS

For each deal with recent activity, classify:

| Movement | Priority |
|----------|----------|
| Closed-won | HIGH (celebrate) |
| Closed-lost | HIGH (learn) |
| Stage advanced | MEDIUM |
| Stage regressed | HIGH (investigate) |
| New deal created | MEDIUM |
| Stale (no activity 14+ days) | LOW (nudge) |
| At-risk (signals from notes/emails) | HIGH |

### Step 3: FORMAT

```
PIPELINE PULSE

Wins: [count] closed ($XXk total)
Losses: [count] closed ($XXk total)
New: [count] opportunities created
Active: [count] deals in pipeline ($XXk weighted)
Stale: [count] deals with no activity 14+ days

Recent movements:
  [Company] - [stage change] - $[amount] - [owner]
  [Company] - [stage change] - $[amount] - [owner]

Needs attention:
  [Company] - stale 21 days, last contact [date]
  [Company] - regressed from [stage] to [stage]
```

### Step 4: EXCLUDE RETIRED PRODUCT PIPELINES

For any retired product, treat legacy records in any CRM as historical only. Exclude them from active pipeline totals and movement reports.

## Rules

- Include dollar amounts for every deal.
- Flag any deal that regressed or went stale.
- Only surface items within the approved sales pipeline scope.
- Always include: `Source Coverage: HubSpot=[status], Attio=[status]`.
- Never claim CRM coverage unless at least one live read query succeeded for that CRM in this run.
- Read the pipeline only from the CRM the owner uses today. An old CRM or a copy of one is history, never the current pipeline.
- When called from morning pulse, return formatted section. When called directly, present inline.

## Related

- `morning-pulse` - calls this as a step
- `utilities/attio/SKILL.md` - Attio patterns

[[Work]]
