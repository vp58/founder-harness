---
name: n8n-yourcompany-api
description: Direct API access to the YourCompany n8n workspace at yourcompany.app.n8n.cloud, the home of every company workflow (anything touching YourCompany or YourProduct Slack, Stripe, HubSpot or other company systems). Use this skill when reading, inspecting, or updating workflows / credentials / executions in YourCompany n8n (NOT your-github-user.app.n8n.cloud which is the personal workspace and accessible via the n8n MCP). Covers webhook URL discovery, credential reference auditing, and webhook-driven routing workflows (such as an AI-SDR draft router).
user-invocable: false
allowed-tools: Read, Bash
version: 1.2
last_updated: 2026-12-01
exportable: false
---

# n8n YourCompany API


## Instance routing: company vs personal n8n

Any company workflow touching company systems belongs in the company n8n workspace rather than the personal one.

Pick the n8n instance BEFORE building, reading or fixing anything. Decide by what the workflow touches, not by which tool is handy.

| Workflow touches | Instance | Agent path |
|---|---|---|
| Any company system: YourCompany or YourProduct Slack (yourcompany workspace, e.g. #product-notifications, #new-customers, #sales-proposals), YourCompany or YourProduct Stripe, HubSpot, Attio company lists, Linear, company Gmail (@company.example, @product.example), YourCompany or YourProduct products, sales, revenue, customers or launch ops | **Company n8n**: `https://yourcompany.app.n8n.cloud` | MCP server `n8n-company` (tools `mcp__n8n-company__*`) when its token is installed; otherwise the REST API with Keychain `n8n-yourcompany-api-key` (skill `utilities/api/n8n-yourcompany-api`) |
| Only the owner's personal stuff: personal email, family, personal finance, personal sites and side projects with no company system in the loop | **Personal n8n**: `https://your-github-user.app.n8n.cloud` | MCP server `n8n` (tools `mcp__n8n__*`), REST fallback Keychain `n8n-api-key` |

Rules:
1. **Mixed means company.** If one node touches a company system, the whole workflow goes on the company instance.
2. **When unsure, company.** A YourProduct or YourCompany brand name, a company Slack channel or a company Stripe account settles it.
3. **The `mcp__n8n__*` tools are the PERSONAL instance.** Never build a company workflow with them just because they are loaded. Build it on the company instance through `n8n-company` or the REST API.
4. **Credentials live with the instance.** Company workflows use company credentials (the YourCompany n8n Slack bot, company Stripe keys). Never wire a company workflow to the owner's personal Slack user login.
5. **Company naming** follows what the company instance already uses: `[Team] [Brand] [Source] Event > Action`, e.g. `[Sales Ops] [YourProduct] [Stripe] New Customer > #new-customers`, `[Sales] Proposal Generator > Proposal Accepted > notify rep`. Read the company instance's existing names first.
6. **Found a company workflow on the personal instance?** Report it and move it to the company instance (rebuild there with company credentials, verify, then deactivate the personal copy).
7. The company n8n workspace admin handles invites, project moves, and MCP access settings.

## Event triggers, never polling schedules

Use event-driven triggers instead of interval polling to avoid wasting n8n execution credits on empty checks.

1. **Alerts and reactions to events use an event trigger.** Use the source's webhook trigger node (Stripe Trigger, HubSpot Trigger, Slack Trigger, a plain Webhook node the source calls). Every n8n run then maps to a real event.
2. **No Schedule Trigger polling for an event, not even as a fallback or a "safety net".** Two 15-minute polls cost about 5,800 runs a month that mostly find nothing. If the webhook cannot register yet (missing key permission, for example), leave the webhook version in place and ask the owner for the exact missing permission. Never quietly put a schedule back.
3. **Schedules are only for work that is truly time-based**: daily digests, weekly reports, a nightly cleanup. Say so in the workflow's README note.
4. **Stripe Trigger needs webhook permission.** n8n registers its own Stripe endpoint on activation, so the restricted key needs **Webhook Endpoints: Write** plus the Read scopes the workflow uses. Activation can show `active: true` even when the Stripe registration failed. Verify the end state: list the account's webhook endpoints and confirm an `n8n.cloud` URL is there, and check the trigger node's `staticData` holds a `webhookId`.
5. Reference: billing alerts (such as expansion and new-customer notifications) should run on Stripe Trigger only, without polling.

## Outage runbook: "AI SDR webhook not sending drafts to reps"

Read this BEFORE writing any new diagnosis code. The fix has been the same both times.

1. From the computer that runs it, send an authenticated probe POST to `https://yourcompany.app.n8n.cloud/webhook/<webhook-path>` with a minimal JSON payload. Expected:
   - `400 {"message":"Node \"...\" does not have access to the credential"}`, orphaned credential. Go to step 3.
   - `404 {"code":404,"message":"The requested webhook \"POST <webhook-path>\" is not registered."}`, workflow inactive OR webhook path renamed. Go to step 4.
   - `200`, webhook is healthy. The problem is elsewhere (e.g. orchestrator on EC2, HubSpot queue).
2. Pull the n8n key: `KEY=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh n8n-yourcompany-api-key)`. NOT `n8n-api-key` (that's the personal your-github-user workspace and returns 401 against YourCompany).
3. **Orphaned credential**: `GET /api/v1/workflows/<workflow-id>`, find the node named in the 400 message, look up its `credentials.gmailOAuth2.id`. List all credentials via `GET /api/v1/credentials?limit=100` and confirm the referenced ID is missing. Pick the right live ID from the "Known credential IDs" table below, patch the node, PUT the workflow, then POST `/activate`. **One orphaned credential kills the entire webhook for all AEs**, not just the branch that would have used it.
4. **404 / path mismatch**: `GET /api/v1/workflows/<workflow-id>`, locate the `n8n-nodes-base.webhook` node, check `parameters.path`, and verify it matches the canonical path in your secrets store. If it has been renamed, change it back via PUT and reactivate. If the computer that runs it has read-only access to the secrets store, fixing the path on the n8n side is faster than changing IAM permissions.
5. After fix: `curl` the probe again. Should be 200. Then trigger the worker script manually (or wait for the next scheduled cron run) to drain the backed-up queue.
6. **Cleanup**: if the test POST created a draft in a rep's mailbox, have it deleted. Also check whether any contacts got auto-flagged with a permanent do-not-send flag by an error fallback during the outage, those need to be unflagged manually because the flag is permanent.

## When to use this skill

Anything that requires reading or modifying the **YourCompany n8n workspace**:
- Inspecting / activating / fixing workflows in `yourcompany.app.n8n.cloud`
- Auditing webhook URLs called by external worker hosts
- Diagnosing credential reference errors (e.g. `Node "X" does not have access to the credential`)
- Finding correct credential IDs after a credential was deleted / replaced

**Building new company workflows** also belongs here (see the routing table above). Use MCP server `n8n-company` once its token is installed; until then use the REST API below (create with `POST /api/v1/workflows`).

**NOT for:** personal automations on `your-github-user.app.n8n.cloud`. That one uses the `mcp__n8n__*` tools directly. Different account, different API key, different workflows.

## Credentials

- **Workspace URL**: `https://yourcompany.app.n8n.cloud`
- **API key**: macOS Keychain, service `harness-secret`, account `n8n-yourcompany-api-key`
- **Lookup**: `KEY=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh n8n-yourcompany-api-key)`
- **Auth header**: `X-N8N-API-KEY: <key>`
- **Plan**: paid. Plan-change URL (hard to find): https://app.n8n.cloud/account/change-plan

The personal workspace key is at account `n8n-api-key`. Do not confuse the two. If a query returns `{"message":"unauthorized"}` against YourCompany, you are using the wrong key.

## Core operations

### List workflows

```bash
KEY=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh n8n-yourcompany-api-key)
curl -s -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/workflows?limit=100" -o /tmp/n8n-workflows.json
python3 -c "
import json
d = json.load(open('/tmp/n8n-workflows.json'))
for w in d.get('data', []):
    print(f\"  {w['id']:20s}  active={w.get('active')}  name={w.get('name')}\")
"
```

### Get a workflow detail (nodes, paths, credentials)

```bash
WF=YOUR_WORKFLOW_ID   # e.g. Draft Router
curl -s -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/workflows/$WF" -o /tmp/n8n-wf.json
python3 -c "
import json
d = json.load(open('/tmp/n8n-wf.json'))
for n in d.get('nodes', []):
    p = n.get('parameters', {}) or {}
    creds = n.get('credentials', {}) or {}
    print(n.get('name'), '|', n.get('type'))
    if 'webhook' in n.get('type','').lower():
        print('   path:', p.get('path'), 'method:', p.get('httpMethod'))
    if creds:
        for ct, c in creds.items():
            print(f'   cred[{ct}]: id={c.get(\"id\")} name={c.get(\"name\")}')
"
```

### List credentials (find the right credential ID after a delete/replace)

```bash
curl -s -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/credentials?limit=100" -o /tmp/n8n-creds.json
python3 -c "
import json
d = json.load(open('/tmp/n8n-creds.json'))
for c in d.get('data', []):
    print(f\"  {c['id']:20s}  type={c.get('type'):30s}  name={c.get('name')}\")
"
```

The credential VALUE itself cannot be fetched via API by design (n8n returns `GET method not allowed` on `/api/v1/credentials/{id}`). Only the metadata.

### Update a workflow node (e.g. swap a credential reference, change webhook path)

```bash
# 1. Fetch current workflow
curl -s -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/workflows/$WF" -o /tmp/wf-before.json

# 2. Patch the JSON in place via Python (set node[i].credentials[gmailOAuth2].id = NEW_ID,
#    or node[i].parameters.path = "new-path")
python3 -c "
import json
wf = json.load(open('/tmp/wf-before.json'))
for n in wf['nodes']:
    if n['name'] == 'Gmail Draft - Rep':
        n['credentials']['gmailOAuth2']['id'] = 'NEW_CREDENTIAL_ID'  # the right ID
    if n['name'] == 'Webhook':
        n['parameters']['path'] = 'my-webhook-path'
# n8n requires only specific top-level keys for PUT
keep = {k: wf[k] for k in ('name', 'nodes', 'connections', 'settings', 'staticData') if k in wf}
json.dump(keep, open('/tmp/wf-patched.json', 'w'))
"

# 3. PUT it back
curl -s -X PUT -H "X-N8N-API-KEY: $KEY" -H "Content-Type: application/json" \
  --data @/tmp/wf-patched.json \
  "https://yourcompany.app.n8n.cloud/api/v1/workflows/$WF" -o /tmp/wf-after.json
```

The PUT replaces the workflow definition. Only `name`, `nodes`, `connections`, `settings`, `staticData` are accepted as top-level fields; including `active`, `tags`, etc. errors. n8n auto-deactivates on update; reactivate with the activate endpoint:

```bash
curl -s -X POST -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/workflows/$WF/activate"
```

### Read executions (when did a workflow last succeed / first fail)

```bash
curl -s -H "X-N8N-API-KEY: $KEY" \
  "https://yourcompany.app.n8n.cloud/api/v1/executions?workflowId=$WF&limit=10" -o /tmp/n8n-execs.json
python3 -c "
import json
d = json.load(open('/tmp/n8n-execs.json'))
for e in d.get('data', []):
    print(e.get('id'), e.get('startedAt'), 'finished=', e.get('finished'), 'status=', e.get('status'))
"
```

## Known workflow IDs

| Workflow | ID | Webhook path | Notes |
|---|---|---|---|
| Draft Router | `<workflow-id>` | `<webhook-path>` | Receives AI-SDR draft payloads from the computer that runs it, routes by AE, creates Gmail drafts, and posts to the SDR Slack channel. Keep the webhook path aligned with the path configured in your secrets store. |
| AI-SDR Scheduler | `<workflow-id>` | n/a | Inactive / archived workflow example. |
| [Sales Ops] [YourProduct] [Stripe] New Customer > #new-customers | `<workflow-id>` | Stripe Trigger (`invoice.paid`) | Example: posts new paid YourProduct Stripe customers to `#new-customers` (`<channel-id>`) with custom `username` (`<workspace> \| YourProduct`) and YourProduct logo `icon_url` (`https://product.example/apple-touch-icon.png`). |
| [Sales Ops] [YourProduct] [Stripe] Subscription Expansion > #product-notifications | `<workflow-id>` | Stripe Trigger (`customer.subscription.created/updated`) | Example: posts YourProduct MRR expansion alerts to `#product-notifications` (`<channel-id>`). |
| [CS Ops] [HubSpot] Quiet accounts nightly > mark new workspace people Never | `<workflow-id>` | Schedule (nightly) | Example (inactive by default until explicitly approved): scheduled n8n version of a CRM quiet-accounts sync script. If you use Metabase and HubSpot, reads warehouse data via a saved Metabase question using a scoped credential and updates list membership via a HubSpot credential with lists scope. |

## Known credential IDs

| ID | Name | Type | Used by |
|---|---|---|---|
| `<cred-id-rep-1>` | Rep 1 Gmail | gmailOAuth2 | Draft Router → Gmail Draft - Rep 1 |
| `<cred-id-rep-2>` | Rep 2 Gmail | gmailOAuth2 | Draft Router → Gmail Draft - Rep 2 and Gmail Draft - Fallback |
| `<cred-id-rep-2-alt>` | Rep 2 Gmail (alt) | gmailOAuth2 | Duplicate/unused Gmail credential (audit before deleting) |
| `<cred-id-sdr-slack>` | AI SDR Slack Bot | slackApi | Slack posting from Draft Router |
| `<cred-id-slack-bot>` | Slack - YourCompany n8n bot | slackApi | Primary YourCompany n8n Slack bot (`<bot-id>`, app `<app-id>`). Has `chat:write.customize` so `chat.postMessage` accepts custom `username` and `icon_url`. |

Known-deleted credential IDs (will appear in stale node references):
- `<deleted-cred-id>` (e.g., an old Gmail credential that was deleted or replaced). Any node still pointing here causes the preflight failure described below.

If a node's `credentials.gmailOAuth2.id` references an ID NOT in this list (or NOT in a fresh `list credentials` call), the credential was deleted; "Node X does not have access to the credential" follows. Repoint the node at the right ID and PUT-update the workflow.

**CRITICAL: a broken credential on ANY node kills the whole webhook.** n8n validates credentials across all nodes during webhook preflight, not just the branch a given request would traverse. For example, one orphaned credential on Rep B's Gmail node blocks all incoming POSTs from completing, including ones routed to Rep A, so the symptom looks like "Rep A isn't getting drafts" even though the broken node belongs to Rep B.

## Common gotchas

1. **Webhook path mismatch.** EC2 calls one path; n8n listens on another. Always confirm by `curl -X POST` returns 400 (registered, bad payload) instead of 404 (not registered).
2. **Personal vs YourCompany workspace.** The personal n8n MCP at `your-github-user.app.n8n.cloud` is a different tenant. Do not assume `mcp__n8n__*` tools see YourCompany workflows, and never build a company workflow there.
2a. **MCP server `n8n-company`.** Wired in `.mcp.json` and `~/.codex/config.toml` through `x_System/Scripts/http_mcp_bridge.py n8n-company` (endpoint `https://yourcompany.app.n8n.cloud/mcp-server/http`, Keychain `n8n-yourcompany-mcp-bearer-token`). The bridge refuses to start until that token exists. Token source: company n8n Settings > Instance-level MCP, signed in as you@company.example.
3. **GET on a single credential is not allowed.** Only LIST works for inspecting credential references.
4. **PUT replaces top-level keys.** Restrict the payload to `name, nodes, connections, settings, staticData`. Other keys cause errors.
4a. **`settings` sub-keys are also filtered.** Even within the allowed `settings` object, only a small set of keys is accepted by PUT. Known accepted: `executionOrder, callerPolicy, saveDataErrorExecution, saveDataSuccessExecution, saveManualExecutions, saveExecutionProgress, timezone, errorWorkflow`. The GET response may include extra keys like `availableInMCP` and `binaryMode` that error on PUT with `request/body/settings must NOT have additional properties`. Always strip settings to the accepted whitelist before PUT.
5. **Update auto-deactivates.** Always reactivate after PUT, otherwise the workflow silently sits dormant.
5a. **Create works, edit can fail.** A PUT on a workflow in the owner's personal project can return `You don't have access to the credentials in the 'X' node` even when POST create with the same credentials worked. Move the workflow into the project that owns the data (`PUT /workflows/{id}/transfer` with `destinationProjectId`, e.g. `<project-id>`), after which PUT works. Always read the PUT response; a failed PUT leaves the old version running.
5b. **Data tables are per project.** Project-scoped data tables live inside a single project; a workflow in another project gets `Data table ... could not be found in this project`.
5c. **Metabase from n8n.** A restricted Metabase API key may not be able to run ad hoc SQL on raw databases. Use a saved native question on an accessible analytics database in a shared collection, and give the card a `parameters` entry whose id matches the template tag, or calls are refused.
6. **Workspace admin permissions** (YourCompany n8n). Access invites and project moves require a workspace admin. Workflow and credential edits within your accessible projects are supported by the API key (make live changes only with the owner's approval).

## Related

- AI-SDR worker architecture: see the worker repository's agent instructions on the computer that runs it
- Secrets store for the n8n webhook URL: keep the target URL in your secrets manager (if the worker IAM role is read-only, update it via the console or a write-permitted identity).
- n8n plan / billing: https://app.n8n.cloud/account/change-plan
