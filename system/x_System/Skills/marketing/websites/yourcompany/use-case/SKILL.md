---
name: yourcompany-use-case
description: YourCompany use case page creation (/use-cases/). Full workflow and image templates TBD.
argument-hint: [use-case-topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
deps: [marketing/websites/yourcompany]
version: 0.1-stub
status: pending
last_updated: 2026-04-05
---

## P0: WordPress Content-Only Automation Scope

This automation operates with content-only access to the company.example WordPress site via the `yourco-wordpress` MCP, scoped to posts and pages rather than site administration.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Out of scope for automation (handle via the site administrator): themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.

- Scope every job up front into content-tool changes vs site-admin changes and say so before planning. Never propose a fix that requires theme, plugin or hosting access as an automated step.
- Elevated or direct WordPress credentials must NOT be used to route around this policy.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Use Case Sub-Skill (Stub)

Creates BOFU use case pages at `/use-cases/{slug}`. These are conversion-focused pages with a fixed template structure: problem, solution, outcome, CTA. Uses `create_ai_use_case_draft`. Visual purpose: show a specific workflow being executed successfully and its concrete outcome.

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

Before any use-case work, read:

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

- MCP tool: `create_ai_use_case_draft`, `update_ai_use_case_draft`, `publish_ai_use_case`
- Schema: fetch via `get_ai_use_case_schema` before building any payload
- Pictures: real captures, diagrams or labelled illustrations, under the rules in `yourcompany/references/image-system.md`

## Workflow

TBD. Full step-by-step workflow with [AUTO]/[HUMAN GATE] labels pending a dedicated build session.

For shared workflow steps and safety rules, see parent SKILL.md.

## Image System

Every picture follows `yourcompany/references/image-system.md`: real captures of real products, real photos of real people, and generated pictures only as labelled illustrations. The record each picture needs is in `yourcompany/references/image-contracts.md`.

Lane-specific notes for use-case pages:

- Header: a real photo, a real capture, or a labelled illustration.
- Problem and outcome sections use a `diagram` of the work before and after.
- The solution section shows the real screen that solves it, as an `own_capture` from a demo account.
- Audit and compliance pages draw the control or checklist as a `diagram`, with facts from the text.
- TBD: lane-specific image count by section. Fill during the dedicated build session.

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Unified image system: `yourcompany/references/image-system.md`
- Picture records: `yourcompany/references/image-contracts.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`

[[Work]]
