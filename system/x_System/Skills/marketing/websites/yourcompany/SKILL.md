---
name: yourcompany
description: Top-level router and shared policy for YourCompany website work. Load this first, then route into the lane-specific skill.
argument-hint: [content-type] [topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
version: 2.1
last_updated: 2026-12-22
---

## P0: WordPress Content-Only Scope

Use only explicitly granted content operations through the approved WordPress MCP. Refer administrative work to the site manager.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Out of scope for the content agent (route to the site manager): themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Treat help-centre changes as separate from the WordPress bridge and route them to the authorized owner.
- Scope every job up front into content-API work vs site-admin work and say so before planning. Never propose a theme, plugin, or hosting fix as if the content agent can apply it.
- Never use privileged credentials to bypass access restrictions. Use an approved bridge restricted to authorized content operations. It must refuse site-level operations.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Website Router

> **Copy default:** every headline, subhead, body line and button on this site is written with `marketing/create/copy/value-equation/SKILL.md`. This site's voice, claims and length rules still win the wording.

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every page listed, one change, one two-digit code), never a series of per-page codes; pages beyond the listed manifest need a new approval. A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restoring a page with its original date is always allowed. Detail: AGENTS.md "Never Take a Live Page Offline".


## Tracker routing (P0)

Work on this website is **YourCompany** work, so tickets go to **Linear**, workspace `yourcompany`, team **Websites (WEB)**, via `x_System/Skills/utilities/api/linear-api/SKILL.md`.

- Separate product teams for YourProduct are out of scope here. Never file a company.example website change there.


The deciding factor is which company's website the change lands on, not who asked. If the person or team who runs the website is unreachable, report the blocker rather than filing somewhere else.

The site manager owns front end and websites and is the usual assignee.


This is the top-level router and shared policy for YourCompany website work.

Before using any child workflow, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`

Mandatory shared context: `yourcompany/references/website-content-operations.md`

## What Lives Where

- shared cross-system rules live in `references/website-content-operations.md`
- lane-specific execution steps live in the child skills
- if a child skill conflicts with the shared manual on cross-system behavior, the shared manual wins until the child skill is updated

Use the shared manual for:
- page-type routing
- cron and scheduled automation topology
- spreadsheet ownership and field semantics
- verifier and tripwire expectations
- page-performance interpretation rules

## Maintenance Rule

If you change the YourCompany website system itself, update `references/website-content-operations.md` in the same edit.

This applies to:
- new skills in this skill tree
- new content types or page families
- new sheet tabs or field contracts
- cron, runner, picker, verifier, or tripwire changes
- routing-rule changes between blog, demand, landing, and BOFU

Do not ship YourCompany website system changes without checking whether the shared manual also needs an update.

## Routing Table

| Workflow | Use when | Skill |
|---|---|---|
| Blog post creation | net-new blog post | `yourcompany/blog/SKILL.md` |
| Blog refresh | existing blog post refresh at same URL | `yourcompany/blog-refresh/SKILL.md` |
| Demand-page creation | net-new demand page | `yourcompany/demand-page/SKILL.md` |
| Demand-page refresh | live demand-page refresh at same URL | `yourcompany/demand-page-refresh/SKILL.md` |
| Landing page | teams, industries, features, solution pages | `yourcompany/page/SKILL.md` |
| Use case page | `/use-cases/` workflow pages | `yourcompany/use-case/SKILL.md` |
| Battle page | competitor comparison pages | `yourcompany/battle/SKILL.md` |
| BOFU hub or child | BOFU cluster work under `/hub/` | `yourcompany/bofu-page/SKILL.md` |
| Page performance | indexation, GSC, GA4, ranking movement | `yourcompany/page-performance/SKILL.md` |

## Shared Safety Rules

These apply across the YourCompany website system:

```
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, colons, or restructure the sentence instead.
Leave out any company fact the owner has asked to keep out. Setting to fill in: the list, empty by default.
NEVER publish without explicit human approval, unless the specific automation workflow documents standing pre-approval.
NEVER create and publish in one step unless the lane-specific automation workflow explicitly allows it.
NEVER modify a live or published page or post in place while preparing a draft, refresh, or revision.
ALWAYS verify spreadsheet readback after sheet writes.
ALWAYS run UAT testing after any change to a live page (see references/uat-testing.md). UAT is a hard gate before reporting success or posting Slack notifications.
```

## Related

- UAT testing: `x_System/Skills/marketing/websites/yourcompany/references/uat-testing.md`
- Shared manual: `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`
- Child skills in this folder own the lane-specific mechanics

[[Work]]

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
