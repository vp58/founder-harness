---
name: linear-api
description: Linear GraphQL API access: list/search/create/update issues, add comments, manage states, projects, and project updates. Covers the one shared workspace, yourcompany, used by both YourCompany (its own teams) and YourProduct (its own teams, for example EPD and GTM). Use when the user mentions Linear, Linear issues/tickets, GTM-xx, EPD-xx, or wants to file/update work in Linear.
user-invocable: false
allowed-tools: Read, Bash
version: 1.2
last_updated: 2026-12-22
exportable: false
---

# Linear API

## Tracker routing (P0, read this first)

**Preferred path when configured: the Keychain API key.** `scripts/linear_gql.sh` reads `linear-api-key`, a LOGIN-keychain slot for the owner's Linear personal API key. Check the authenticated viewer, workspace and team permissions before use. Use it first; no MCP sign-in needed.

**Where the key lives.** In the key store, under `linear-api-key`. When the key changed, the owner saves the new one in Terminal with `python3 x_System/Scripts/keychain_login_write.py --prompt linear-api-key`: it asks for the value and shows nothing. After a restart the login keychain has to be unlocked by the owner first. Until then a read fails and says so.

**Never hand the owner a Linear sign-in step.** If the probe fails: (1) rerun it once, (2) check whether another session imported the key in the last hour (`git log -5 -- x_System/Skills/utilities/api/linear-api/` and today's daily log), (3) when the owner says a new key is in 1Password, run the attended import above from an attended session (fail closed if the worker cannot reach the 1Password app; never guess item names), (4) search Slack and GitHub if available. An MCP sign-in is never the first ask, and a requested write ("add to the ticket") goes through `linear_gql.sh` the same turn only if the owner has approved the exact content and target.

**Access check first, every time.** Run `scripts/linear_access_probe.sh` before saying Linear is or is not reachable. It does a real read on every path (Keychain key, Codex MCP) and prints each Claude profile's sign-in state, value-free and with no prompts. `codex mcp list` can say "logged in" while the token is dead, so only a real read counts. If the Keychain holds an expired key, follow the attended replacement procedure above. The Codex and Claude `linear` MCP servers (OAuth) are a secondary OAuth path only: `/mcp` in an interactive Claude Code session, or `codex mcp logout linear; codex mcp login linear`, using the owner's configured Linear account.

**Workspace identifiers:** Query Linear for the authenticated viewer ID and the team's current key and ID. Use the issue URL returned by Linear.
**While no path reads Linear, search harder anyway (never stop at "not signed in").** Check available sources for copies of Linear content: (1) search Slack for bot posts quoting ticket titles, links and comments (`slack-api/scripts/slack_search.py --terms "ENG-123,..."`); (2) search the relevant GitHub repository for PRs that reference tickets (`gh search prs --repo <owner>/<repo> "<topic>"`) and check what shipped against each issue ID; (3) search accessible daily and 1:1 notes in Drive if used. Report what came from each, and name the Linear comments still unread.

**Use Linear for work assigned to it in the owner's tracker configuration.** Use the configured workspace for current issues. Treat links to retired workspaces as historical references. If companies share a workspace, route issues by team:

| Work lands on | Team |
|---|---|
| Your product and its app | your product team key |
| Marketing and sales | your marketing team key |
| Website work | your website team key |
| A second product, if you have one | its team key |

The deciding factor is **which company's product or website the work lands on**, not who asked for it. Never put YourCompany work in a YourProduct team or YourProduct work in a YourCompany team. If the right tracker is unreachable, report the blocker. Use individual Linear accounts.

Reachability is not routing.

Direct access to Linear via its GraphQL API. All calls go through one helper:

```bash
x_System/Skills/utilities/api/linear-api/scripts/linear_gql.sh '<graphql>' ['<json-variables>']
```

The helper pulls `linear-api-key` from Keychain via `x_System/Scripts/get-secret.sh`, POSTs to `https://api.linear.app/graphql`, pretty-prints the JSON response, and exits non-zero if the response carries GraphQL `errors`.

## Credentials

- Keychain account: `linear-api-key` (service `harness-secret`, LOGIN keychain). If you use 1Password, store the credential in your secrets vault (id `<1password-item-id>`, field `credential`) and avoid deprecated workspace keys.
- Linear personal API keys go in the `Authorization` header **raw** (no `Bearer ` prefix). The helper handles this.
- Rotate at https://linear.app/settings/account/security (Personal API keys), then update the 1Password item and use the attended import procedure above.

## Workspace constants

Team ids and the viewer id are under "yourcompany workspace constants" above. Resolve state, label, project and member ids at runtime (see below): they differ per team, so never hardcode them.

## Safety rules

- **Never put engineering time estimates in tickets.** No duration, effort, day count or "roughly N to M days" figure in any issue, comment or message to engineering. Describe scope and acceptance criteria; engineering decides how long it takes.
- **Writes are real.** `issueCreate`, `issueUpdate`, `commentCreate`, `projectUpdateCreate` change the live workspace. Per vault P0, get the owner's approval of the exact title/body/target before any write. Run read queries (list/search/get) only within the access the owner has approved.
- Identifiers like `GTM-12` are accepted directly by the `issue(id:)` field; you do not need the UUID.
- Always echo back the returned issue identifier + URL after a create/update so the owner can verify.

## Read recipes

List your assigned, open issues:

```bash
scripts/linear_gql.sh 'query($uid:ID!){ issues(filter:{assignee:{id:{eq:$uid}}, state:{type:{nin:["completed","canceled"]}}}, first:50, orderBy:updatedAt){ nodes{ identifier title state{name} priority url updatedAt } } }' '{"uid":"00000000-0000-4000-8000-671492330563"}'
```

Search issues by text:

```bash
scripts/linear_gql.sh 'query($q:String!){ searchIssues(term:$q, first:25){ nodes{ identifier title state{name} url } } }' '{"q":"onboarding"}'
```

Get one issue with comments:

```bash
scripts/linear_gql.sh 'query($id:String!){ issue(id:$id){ identifier title description state{name} assignee{name} priorityLabel url comments{ nodes{ body user{name} createdAt } } } }' '{"id":"GTM-12"}'
```

List team states (to resolve a state id before an update):

```bash
scripts/linear_gql.sh 'query($t:String!){ team(id:$t){ states{ nodes{ id name type } } } }' '{"t":"00000000-0000-4000-8000-203701361462"}'
```

List team members / projects:

```bash
scripts/linear_gql.sh '{ team(id:"00000000-0000-4000-8000-203701361462"){ members{ nodes{ id name email } } projects{ nodes{ id name state } } } }'
```

## Write recipes (approval required)

Create an issue (priority: 0 none, 1 urgent, 2 high, 3 normal, 4 low):

```bash
scripts/linear_gql.sh 'mutation($i:IssueCreateInput!){ issueCreate(input:$i){ success issue{ identifier url } } }' '{"i":{"teamId":"00000000-0000-4000-8000-203701361462","title":"<title>","description":"<markdown body>","priority":3}}'
```

Update an issue (set state / assignee / priority). Pass the issue UUID, not `GTM-12`; fetch it first via `issue(id:"GTM-12"){ id }`, or use `issueUpdate` keyed off the search above. `stateId` comes from the team-states query:

```bash
scripts/linear_gql.sh 'mutation($id:String!,$u:IssueUpdateInput!){ issueUpdate(id:$id, input:$u){ success issue{ identifier state{name} url } } }' '{"id":"<issue-uuid>","u":{"stateId":"<state-uuid>"}}'
```

Add a comment to an issue:

```bash
scripts/linear_gql.sh 'mutation($c:CommentCreateInput!){ commentCreate(input:$c){ success comment{ url } } }' '{"c":{"issueId":"<issue-uuid>","body":"<markdown comment>"}}'
```

Post a project update (Linear "Project Updates" feature; health: `onTrack` | `atRisk` | `offTrack`):

```bash
scripts/linear_gql.sh 'mutation($u:ProjectUpdateCreateInput!){ projectUpdateCreate(input:$u){ success projectUpdate{ url } } }' '{"u":{"projectId":"<project-uuid>","body":"<markdown>","health":"onTrack"}}'
```

## Workflow

For end-to-end YourProduct work tracking (issue create + PR link + devlog ref + Slack follow-up), see [[product-linear]] at `x_System/Skills/product-linear/SKILL.md`. That skill is the playbook on top of this raw API access.

## Notes

- `searchIssues(term:)` is the full-text search; `issues(filter:)` is the structured filter. Use the filter form for precise queries (assignee, state type, label, project).
- Linear paginates with `first`/`after` cursors and `pageInfo{ hasNextPage endCursor }`. Default page sizes are small; request `first:50` and paginate if you need more.
- Schema reference: https://studio.apollographql.com/public/Linear-API/ and https://developers.linear.app/docs.
- Bash JSON quoting via the helper's second positional arg can be fragile. If `linear_gql.sh ... '<json>'` errors out with `JSONDecodeError: Extra data`, build the request in Python and POST directly with `urllib.request` (or pass the variables from a file, as [[product-linear]] shows). Avoid the `${2:-{}}` default because it can consume braces. Take care when quoting nested arrays and objects.

[[Work]]
