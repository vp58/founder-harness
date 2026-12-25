---
name: yourcompany-page
description: YourCompany landing page creation (teams, industries, features). Full workflow and image templates TBD.
argument-hint: [page-type] [topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
deps: [marketing/websites/yourcompany]
version: 0.1-stub
status: pending
last_updated: 2026-04-05
---

## P0: WordPress MCP Scope Boundary

Restrict automated WordPress changes to the scoped `yourco-wordpress` MCP content tools rather than site-admin controls.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Hand off to the site administrator rather than attempting via automation: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.

- Scope every job up front into MCP content operations vs site-admin requests before planning, and do not propose automated fixes that require theme, plugin, or hosting changes.
- Elevated or direct WordPress credentials must NOT be used to route around this policy.




# YourCompany Landing Page Sub-Skill (Stub)

Creates structured landing pages on company.example: team pages (`/teams/`), industry pages (`/industries/`), feature pages, and solution pages. Uses block-based JSON payloads via `create_ai_page_draft`. Visual purpose: product and industry visualization. Show YourCompany workflows in context of the target audience's world.

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

Before any landing-page work, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`

## Hard Rules

```
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, colons, or restructure the sentence instead. Zero exceptions.
NEVER reference: YourCompany founding year, age of company, "since YYYY", "over a decade", "N years".
NEVER publish without explicit human approval.
NEVER create and publish in one step. Draft first, always.
NEVER modify a live or published page in place to prepare a revision.
  Create or use a separate draft first, and wait for explicit approval before touching the live page.
```

## Shared Parameters

See parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`

- MCP tool: `create_ai_page_draft`, `update_ai_page_draft`, `publish_ai_page`
- Schema: fetch via `get_ai_page_schema` before building any payload
- Pictures: real captures, diagrams or labelled illustrations, under the rules in `yourcompany/references/image-system.md`

## Workflow

TBD. Full step-by-step workflow with [AUTO]/[HUMAN GATE] labels pending a dedicated build session.

For shared workflow steps and safety rules, see parent SKILL.md.

## Image System

Every picture follows `yourcompany/references/image-system.md`: real captures of real products, real photos of real people, and generated pictures only as labelled illustrations. The record each picture needs is in `yourcompany/references/image-contracts.md`.

Lane-specific notes for landing pages:

- Header: a real photo, a real capture, or a labelled illustration.
- Feature pages show the feature with an `own_capture` from a demo account. Never a generated screen.
- Team, industry and solution pages explain how the work changes with a `diagram`.
- A customer or a place appears only in a real `photo` the owner may use.
- TBD: lane-specific image count by page sub-type. Fill during the dedicated build session.

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Unified image system: `yourcompany/references/image-system.md`
- Picture records: `yourcompany/references/image-contracts.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`

[[Work]]


## P0: Never take a live page offline

Never take a page that is live and good offline, under any circumstance. This
pipeline must never set a published page or post to `draft`, `pending`,
`private`, or `trash`, on the happy path or the failure path: not to edit it,
not between retry attempts, not when the verifier fails, not when the retry
budget is exhausted, not on a crash. Edit the live page in place (the
WordPress REST API updates a published post without touching its status) and,
if the run fails, roll the CONTENT back to the pre-run backup while the page
keeps serving.

Why: unpublishing is destructive and not reversible in effect. Bad content is
fixable in an hour; a 404 costs rankings, sitemap presence, crawl budget, and
inbound links that do not come back on republish.



The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).
