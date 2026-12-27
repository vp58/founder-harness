---
name: product-linear
description: Track all YourProduct work in Linear (workspace yourcompany, teams ENG and GTM). File issues, link PRs and devlogs, update status, assign owners. Invoke whenever a bug, feature, decision, blocker, or planned change is found in the YourProduct repo (yourcompany/yourproduct) or surfaces in Slack/Discord/Loom about YourProduct. Triggers on phrases like "file a YourProduct bug", "create GTM ticket", "create ENG ticket", "track in Linear", "link to Linear", "GTM-NN", "ENG-NN", or any work inside __HOME__/Websites/yourproduct that doesn't already have a Linear issue.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
version: 2.0
last_updated: 2026-12-22
exportable: false
---

# YourProduct work tracking in Linear

> **Scope (P0):** this skill covers **YourProduct** work if you use Linear. Use the Linear workspace and team keys configured in USER.md (for example, separating engineering/product and GTM teams if you use them). Keep separate products or websites (such as YourCompany work) in their own configured teams rather than mixing them into a YourProduct team. The deciding factor is which product or website the work lands on, not who asked.

Linear is the source of truth for **all** YourProduct work: bugs, features, refactors, security issues, deploy follow-ups, decisions made and rejected. The YourProduct repo (`yourcompany/yourproduct`) and Linear move together: every PR, devlog session and Slack or Discord report links to an ENG or GTM issue.

This skill is the high-level workflow. For raw GraphQL access, see [[linear-api]] at `x_System/Skills/utilities/api/linear-api/SKILL.md`.

## Repo and git access (read before any push/clone)

The YourProduct app repo lives at **`github.com/yourcompany/yourproduct`** (the work org), after being transferred from `your-github-user/yourproduct`. The old `your-github-user/yourproduct` URL now returns a hard 404 with no rename redirect, because the repo moved orgs rather than renaming.

Access requires the **`owner` work GitHub account**, NOT the `your-github-user` personal account. On the local machine, `gh` and git may be authed as `your-github-user` (personal) by default, which has zero access to the `yourcompany` org, so it sees a 404. The standing vault rule: `yourcompany/*` repos need the `owner` work account.

If you hit `404` / `Repository not found` on `yourcompany/yourproduct`, it is almost certainly a **wrong-account auth issue, not a missing repo**. Do not conclude the repo is gone, do not push to a guessed destination, and do not create a fresh repo. Instead:

1. Confirm the work account is added: `gh auth status` should list `owner`. If not, add it (`gh auth login` as `owner`) or switch with `gh auth switch --user owner`.
2. Check the local remote: the clone at `__HOME__/Websites/yourproduct` may still have `origin` pointing at the stale `https://github.com/your-github-user/yourproduct.git`. Re-point it: `git remote set-url origin https://github.com/yourcompany/yourproduct.git`.
3. Then `git ls-remote`, push, and open the PR.

Do not trust the repo's own `docs/CLAUDE.md` / `docs/troubleshooting.md` if they still cite `your-github-user/yourproduct` as the live URL; those predate the transfer. The canonical location is `yourcompany/yourproduct`. Agents submit changes to the YourProduct app repo for review and never merge or deploy there (rule submit-code-for-review-never-merge).

## Repo engineering harness

The engineering harness is live on `yourcompany/yourproduct`. This changes how PRs and pushes work, so any worker landing a YourProduct change must respect it:

- `main` is **PR-only**. No direct pushes, including admins. The `ci` check must be green to merge. CI runs typecheck + lint + test + build on every PR. Copilot auto-review is on.
- After pulling, run `bun install` (wires the lefthook pre-push hook that runs CI checks locally). Use **Node 20**.
- **New files cap at 500 LOC** (existing big files are grandfathered and can only shrink, never grow). Biome rules are tightened.
- Harness reference docs in the repo: `docs/harness/00-plan.md` (phased plan), `docs/harness/01-inspection-findings.md` (diagnostic baseline), `docs/conventions.md` (conventions).

## When to file

File a Linear issue whenever any of the following happens, before or during the work, never after:

1. A bug is reported in Slack, Discord, a Loom, or directly to the owner.
2. A feature, refactor, or hardening pass is planned in the YourProduct repo.
3. A failing deploy, hotfix, or production incident.
4. A decision is made and explicitly rejected (file as a Done issue or a Canceled issue with the reasoning, so the next person knows the option was considered).
5. A devlog session in `docs/devlog/YYYY-MM-DD.md` describes work that isn't already linked to an issue.

If a work session lands a PR and no issue exists yet, create one **before** opening the PR so the PR description can link to it from the start.

## Workspace constants

Verify workspace-specific teams, states, and priorities against your live Linear API.

| Thing | Value |
|---|---|
| Organization | urlKey `yourcompany` |
| Team `ENG` (YourProduct EPD: engineering, product, design) | id `00000000-0000-4000-8000-203701361462` |
| Team `GTM` (YourProduct GTM) | id `00000000-0000-4000-8000-161694774801` |
| Issue URL pattern | `https://link.example/removed>-<n>` |

Look up state, label, project and member ids at runtime, for the team you are filing into (they differ per team, and projects open and close):

```bash
x_System/Skills/utilities/api/linear-api/scripts/linear_gql.sh 'query($t:String!){ team(id:$t){ states{ nodes{ id name type } } labels{ nodes{ id name } } projects{ nodes{ id name state lead{ id name } } } members{ nodes{ id name } } } }' '{"t":"<team id>"}'
```

Always attach at least one of `Bug`, `Feature`, `Improvement`, or `Vulnerability`. Security work gets `Vulnerability` even when it overlaps with `Bug`.

## Team, project and assignee

1. **Team:** product, engineering, design, bugs and infra go to ENG. Go-to-market (launch, marketing, sales, listings) goes to GTM.
2. **Project:** pick the open project in that team that matches the surface the user actually sees (for example Permissions, Security, Integrations, or Billing). Leave a completed project alone. If none fits, file without one.
3. **Assignee:** the project lead, unless the owner is personally driving the work or has already named someone else. With no lead, leave it for the team's triage. Never default to the owner just because they opened the report; the owner is product, not implementation.

## Issue template

Title format: imperative, short, scoped. Examples:
- `Auth callback: redirect to /login on missing workspace session`
- `Background worker: stop swallowing upstream API rate-limit errors`
- `Dashboard: tab indicator misaligned on Firefox`

Body:

```markdown
## What

One paragraph describing the observable behavior.

## Why it matters

User impact (who hits it, how often, what they see).

## Repro / context

Steps, screenshots, Loom links, Slack thread links, or the relevant code path.

## Acceptance

A short checklist of what "done" looks like. Be concrete: "users hitting the callback with no workspace land on the login page with the install button visible" beats "fix the error page".

## Refs

- PR: <link if one exists yet>
- Devlog: <docs/devlog/YYYY-MM-DD.md anchor or path>
- Slack: <permalink>
- Loom: <share URL>
```

## Priority

Use Linear's 0-4:

| Value | Meaning | When to pick it |
|---|---|---|
| 1 | Urgent | Production broken, security incident, paying customer blocked, multi-tenant data exposure. |
| 2 | High | Onboarding broken for new customers, core workflow regression, billing math wrong, blocker for a teammate. |
| 3 | Normal | Default. Real work that should ship in the current or next session. |
| 4 | Low | Polish, nice-to-have, "would be nice" copy tweaks. |
| 0 | No priority | Decisions/explainers/log-only entries with no action attached. |

## Workflow

### A. Reactive: bug or report comes in

1. Read the source (Slack thread, Loom, Discord, PR comment).
2. If an ENG or GTM issue already covers it, link the source to that issue via a Linear comment instead of opening a new one.
3. If not, create a new issue with the template above. Set state to `Backlog` if you're not starting now, `Todo` if next-up, `In Progress` if working on it this session.
4. Post the issue identifier back into the source thread so the reporter can follow along (normal send rules apply).

### B. Proactive: starting a YourProduct code change

1. Create the issue **before** the branch. Set state `In Progress`, assign yourself.
2. Use `<identifier>-<short-slug>` for the git branch name when reasonable (e.g. `eng-123-auth-callback-redirect`), so Linear auto-links the PR. Otherwise drop the identifier in the PR body and Linear picks it up.
3. Reference the issue in:
   - The PR description (under `## Why`)
   - Today's devlog entry (`### Refs` block)
   - Any commit message that materially advances the issue
4. When the PR merges, move the issue to `Done`. Don't leave merged PRs pointing at `In Progress` issues.

### C. Decision logging

A decision that's made and not implemented is still a thing to track. File it, write the rationale in the body, set state `Canceled` or `Done` (Done if the decision is the deliverable), priority `0`.

## File the issue

Use the [[linear-api]] helper script (it reads the key from Keychain itself). Put the variables in a file in your scratch directory so quoting stays intact:

```bash
x_System/Skills/utilities/api/linear-api/scripts/linear_gql.sh 'mutation($i:IssueCreateInput!){ issueCreate(input:$i){ success issue{ identifier url } } }' "$(cat <scratch>/issue.json)"
```

`issue.json` is `{"i":{"teamId":"...","projectId":"...","title":"...","description":"<markdown>","priority":3,"assigneeId":"...","labelIds":["..."]}}`.

Always print the returned `identifier` and `url`, and paste them into the source thread.

## Approval rules

- **Reads** (list, search, get): no approval needed.
- **Writes that change priority/state/assignee on an existing issue**: only with the owner's approval (autonomous updates to existing issues are off until the owner turns them on).
- **Issue create**: only with the owner's approval (autonomous issue creation is off until the owner turns it on). Once approved and in scope, create the issue, then echo and verify the URL.
- **Comments**: show the body and get the owner's approval before posting. Unprompted routine status updates ("PR #11 merged, moving to Done") are off until the owner turns them on.

## Existing related skills

- [[linear-api]] (`utilities/api/linear-api/SKILL.md`): low-level GraphQL helper. This skill is the playbook on top of it.
- The YourProduct repo's own `CLAUDE.md` enforces Linear tracking as a hard rule. The PR template asks for the issue link; the devlog protocol asks for it in `### Refs`.
- [[verify]] and [[code-review]] in the YourProduct repo's `.claude/skills/` reference Linear identifiers in their output formats.

## Notes

- The Linear personal API key is in Keychain as `linear-api-key`; where it comes from and how to re-import it is in [[linear-api]]. Run `linear-api/scripts/linear_access_probe.sh` before saying Linear is unreachable.
- Linear's GraphQL `issue(id:"ENG-123")` accepts the short identifier directly; you only need the UUID for `issueUpdate` and `commentCreate`. Fetch the UUID first if you don't have it.

[[Work]] [[YourProduct]] [[linear-api]]
