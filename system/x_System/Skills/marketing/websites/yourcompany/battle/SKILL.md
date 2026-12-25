---
name: yourcompany-battle
description: YourCompany battle page creation (/alternatives/). Competitor comparison pages. Full workflow and image templates TBD.
argument-hint: [competitor-name]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
deps: [marketing/websites/yourcompany]
version: 0.1-stub
status: pending
last_updated: 2026-04-05
---

## P0: WordPress Content-Only Scope

Use only content operations through the `yourco-wordpress` MCP. Handle site administration outside this workflow.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Out of scope for this workflow (do not attempt): themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Help centre pages are out of scope for this workflow; read public articles for reference only.
- Scope every job up front into automated content work vs site administration before planning. Never propose theme, plugin, or hosting changes inside this workflow.
- Stick strictly to the configured MCP content tools; do not use administrative CMS credentials from this workflow.




# YourCompany Battle Page Sub-Skill (Stub)

Creates competitor comparison pages at `/alternatives/{slug}` (e.g., YourCompany vs Competitor X). Uses `create_ai_battle_draft` with a fixed template. Visual purpose: communicate competitive advantage clearly. YourCompany wins on compliance operations depth, audit trails, and AI-native workflows.



Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

Before any battle-page work, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`

## Hard Rules

```
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, colons, or restructure the sentence instead. Zero exceptions.
NEVER reference: YourCompany founding year, age of company, or specific tenure phrases (e.g., "since <year>", "over a decade").
NEVER publish without explicit human approval.
NEVER create and publish in one step. Draft first, always.
NEVER modify a live or published page in place to prepare a revision.
  Create or use a separate draft first, and wait for explicit approval before touching the live page.
```

Additional rule for battle pages: never make unverifiable claims about competitor capabilities. All competitive comparisons must be grounded in publicly available information.

## Shared Parameters

See parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`

- MCP tool: `create_ai_battle_draft`, `update_ai_battle_draft`, `publish_ai_battle`
- Schema: fetch via `get_ai_battle_schema` before building any payload
- Pictures: real captures, diagrams or labelled illustrations, under the rules in `yourcompany/references/image-system.md`

## Workflow

TBD. Full step-by-step workflow with [AUTO]/[HUMAN GATE] labels pending a dedicated build session.

For shared workflow steps and safety rules, see parent SKILL.md.

## Image System

Every picture follows `yourcompany/references/image-system.md`: real captures of real products, real photos of real people, and generated pictures only as labelled illustrations. The record each picture needs is in `yourcompany/references/image-contracts.md`.

Lane-specific notes for battle pages:

- Header: a real capture or a labelled illustration.
- Most pictures here are a `diagram`: a table or chart built from the checked facts on the page.
- Show the other product only with a real capture the owner may use, with its source in the caption. Never imitate its screen or logo. With no such capture, use words.
- Show both products with the same care: same kind of screen, same size, both up to date.
- TBD: lane-specific image count by section (intro, capability comparison, migration, conclusion). Fill during the dedicated build session.

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Unified image system: `yourcompany/references/image-system.md`
- Picture records: `yourcompany/references/image-contracts.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`
- Competitive positioning: `Efforts/YourCompany/Marketing/yourco-positioning.md`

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
inbound links that do not come back on republish. A past audit found
dozens of live pages taken offline this way, some for
an extended period, while every run reported success.

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).
