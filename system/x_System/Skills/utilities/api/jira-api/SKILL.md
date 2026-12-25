---
name: jira-api
description: Jira Cloud REST API access for the configured Jira site. Use it to list/search/create/update issues, add comments, transition status, resolve projects and assignees. Use when the owner mentions Jira or a Jira issue key and Jira is the configured tracker for that work.
user-invocable: false
allowed-tools: Read, Bash
version: 1.0
last_updated: 2026-09-01
exportable: false
---

# Jira API (YourCompany)

> **Check the configured issue tracker.** If the owner uses Linear for this work, use `x_System/Skills/utilities/api/linear-api/SKILL.md` and the designated Linear workspace. Verify any Jira project-to-team mappings before routing work.

Direct access to Jira Cloud via its REST v3 API. All calls go through one helper:

```bash
x_System/Skills/utilities/api/jira-api/scripts/jira_api.sh <METHOD> <path> [<json-body>]
```

The helper pulls `atlassian-api-token` from Keychain via `x_System/Scripts/get-secret.sh`, uses HTTP basic auth against `https://yourcompany.atlassian.net`, pretty-prints the JSON response, and exits non-zero on HTTP 400 or above.

## Tracker routing (P0, read this first)

**Jira is for YourCompany. Linear is for yourproduct and YourProduct.**

| Work lands on | Tracker | Workspace or site |
|---|---|---|
| YourCompany product, the company.example website, YourCompany marketing pages, YourCompany testimonials | **Jira** | `yourcompany.atlassian.net` |
| YourProduct / yourproduct product, product.example, the product-website repo | **Linear** | `linear.app/yourproduct`, team `TEAM` |

The deciding factor is **which company's product or website the work lands on**, not who asked for it and not which tracker is easier to reach. The owner asking for a change to the YourCompany testimonials page is Jira work even though the owner also owns YourProduct.

Reachability is not routing. If the correct tracker is unreachable, report the blocker; do not file into the wrong one.

See also `x_System/Skills/utilities/api/linear-api/SKILL.md` and the Tool Routing section of the vault `CLAUDE.md`.

## Never Put Engineering Time Estimates in Tickets

No agent writes a duration, effort, day count, story-point guess, or "roughly N to M days" figure into a Jira or Linear ticket, comment, or any message to engineering. We describe the work: the goal, the scope, the components, the acceptance criteria, the links. Engineering decides how long it takes. If a scope choice depends on size, name the options ("minimal path" vs "full self-serve path") without attaching durations. This also binds Slack, Teams, email and Discord drafts that describe engineering work.

Never invent per-component estimates or engineer-day totals in tickets or internal drafts. Use estimates supplied by engineering. Remove unsupported estimates before sharing a ticket or draft.

## Credentials

- **Keychain account: `atlassian-api-token`** (service `harness-secret`). This is an Atlassian API token, used as the password in basic auth.
- **Keychain account: `atlassian-email`** (optional). Defaults to `you@company.example` if absent.
- Site override: `JIRA_SITE` env var. Defaults to `https://yourcompany.atlassian.net`.

Generate a token at https://id.atlassian.com/manage-profile/security/api-tokens, then store it in **both** keychains, because crons and background agents read unattended and the login keychain refuses non-interactive reads:

```bash
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents atlassian-api-token
```

Verify with `x_System/Scripts/mirror-secrets-to-system-keychain.sh --audit`.

## Why interactive OAuth is not an acceptable path

The Atlassian MCP server (`mcp.atlassian.com/v1/mcp/authv2`) uses browser OAuth. That path is **broken by design for this vault** and must not be used or offered:

- The access token expires in roughly one hour. Any agent that runs later than that finds it dead.
- Refreshing requires a client secret and a consent round trip that a headless agent cannot complete. Treat `unauthorized_client: refresh_token is invalid` as a failed refresh.
- If the Codex CLI caches credentials under `Codex MCP Credentials`, do not assume they are vault-managed or mirrored to the System keychain. Reading them from another client can trigger an interactive dialog that hangs an unattended run.
- Standing vault rule: a Keychain miss is a Keychain bug to fix, never something to route around with a browser session, an SSH hop, or Computer Use. Anything that blocks on an interactive dialog or a browser is a broken system.

So: an API token in the Keychain is the supported path. If the token is missing, the helper fails closed and prints the exact fix. Report the blocker; do not open a browser.

## Read recipes

Who am I (use this to smoke-test the credential):

```bash
scripts/jira_api.sh GET /rest/api/3/myself
```

List projects (run this to resolve the YourCompany project keys):

```bash
scripts/jira_api.sh GET '/rest/api/3/project/search?maxResults=100'
```

Get one issue:

```bash
scripts/jira_api.sh GET '/rest/api/3/issue/YourCompany-123?fields=summary,status,assignee,description,labels'
```

Search with JQL:

```bash
scripts/jira_api.sh GET '/rest/api/3/search/jql?jql=project%3DPROJ%20AND%20statusCategory!%3DDone%20ORDER%20BY%20updated%20DESC&maxResults=50&fields=summary,status,assignee'
```

Find a user (to resolve an `accountId` for assignment):

```bash
scripts/jira_api.sh GET '/rest/api/3/user/search?query=teammate@company.example'
```

List the issue types and required fields for a project:

```bash
scripts/jira_api.sh GET '/rest/api/3/issue/createmeta/<PROJECT_KEY>/issuetypes'
```

Available transitions for an issue:

```bash
scripts/jira_api.sh GET /rest/api/3/issue/YourCompany-123/transitions
```

## Write recipes (approval required)

**Writes are real.** Per vault P0, get the owner's approval of the exact title, body, and target before any create or update. Read queries need no approval.

Jira v3 takes description and comment bodies as **ADF** (Atlassian Document Format), not markdown. Simplest valid ADF for plain paragraphs:

```json
{"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"Line one"}]}]}
```

Create an issue:

```bash
scripts/jira_api.sh POST /rest/api/3/issue '{
  "fields": {
    "project": {"key": "<PROJECT_KEY>"},
    "summary": "<title>",
    "issuetype": {"name": "Task"},
    "description": {"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"<body>"}]}]},
    "assignee": {"id": "<accountId>"}
  }
}'
```

Update fields:

```bash
scripts/jira_api.sh PUT /rest/api/3/issue/YourCompany-123 '{"fields":{"summary":"<new title>"}}'
```

Add a comment:

```bash
scripts/jira_api.sh POST /rest/api/3/issue/YourCompany-123/comment '{"body":{"type":"doc","version":1,"content":[{"type":"paragraph","content":[{"type":"text","text":"<comment>"}]}]}}'
```

Transition status (get the transition id from the transitions endpoint first):

```bash
scripts/jira_api.sh POST /rest/api/3/issue/YourCompany-123/transitions '{"transition":{"id":"<transition-id>"}}'
```

Always read the issue back from `GET /rest/api/3/issue/<KEY>` after a create or update and echo the key and URL. Do not trust the create response alone.

## Site constants

| Thing | Value |
|---|---|
| Site | `https://yourcompany.atlassian.net` |
| Deployment | Cloud, REST API v3 |
| Issue web URL pattern | `https://yourcompany.atlassian.net/browse/<KEY>-<n>` |

Project keys and the front-end or website project are **not yet verified**, because no `atlassian-api-token` existed at the time this skill was written. Resolve them with the `project/search` recipe above on the first authenticated run, then record them in this table. Do not guess a project key.

## Notes

- A large ADF body is easier to build in Python and POST via `urllib.request` than to quote through bash. Same footgun as the Linear helper.
- Jira paginates with `startAt` and `maxResults`; `/rest/api/3/search/jql` uses `nextPageToken`.
- Assign website tickets to whoever owns front-end and websites in your org (look up their accountId with the user search recipe above).
- API reference: https://developer.atlassian.com/cloud/jira/platform/rest/v3/

[[Work]]
