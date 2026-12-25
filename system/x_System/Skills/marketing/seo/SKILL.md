---
name: seo
description: SEO intelligence and optimization. Keyword research, ranking tracking, competitor analysis, backlink analysis, technical audits, content ideation, SERP analysis, GEO/AIO optimization, and AI visibility monitoring.
user-invocable: true
argument-hint: audit [product], keywords [product], rankings [product], competitors [product], backlinks [product], content-ideas [product], serp "[kw]", geo [product], report [product], discover, status
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

## P0: WordPress Access Boundaries

Restrict this workflow to approved posts and pages through the designated WordPress MCP. Route administrative changes to the site manager.

- Use only the CMS tools and operations the owner has authorized, such as the `yourco-wordpress` MCP tools if configured (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Route these requests to the person who runs the website without attempting the changes: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Treat separate CMS installations independently. Read public pages only and route changes to the designated site manager.
- Scope every job up front into "authorized controls" vs "needs the site manager" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Separate admin-level credentials must NOT be used to route around this policy. Access to credentials does not grant permission.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# Skill: SEO Intelligence

Router for all SEO workflows. Resolves the action and product, then delegates to the appropriate sub-skill. Handles `discover` and `status` inline (lightweight, no sub-skill needed).

## Context

80% of Google searches now end without a click. AI Overviews appear in ~47% of US searches. When they appear, 83% are zero-click. The goal is no longer just ranking; it is getting cited. This skill covers both traditional organic SEO and Generative Engine Optimization (GEO).

## Sub-skills

| Action | Sub-skill | Description |
|--------|-----------|-------------|
| `keywords [product]` | `seo/keywords/SKILL.md` | Keyword research: clusters, intent, zero-volume, scoring |
| `rankings [product]` | `seo/rankings/SKILL.md` | Visibility score, SERP features, topic clusters, AI visibility |
| `competitors [product]` | `seo/competitors/SKILL.md` | Content gaps, AI citation gaps, content velocity, share of search |
| `backlinks [product]` | `seo/backlinks/SKILL.md` | Topical relevance, link velocity, digital PR, link gap analysis |
| `outreach [input CSV]` | `seo/outreach/SKILL.md` | Review-gated editorial citation and partnership opportunity scanner |
| `audit [product]` | `seo/audit/SKILL.md` | 50-point technical audit across 5 pillars, P0-P3 severity |
| `content-ideas [product]` | `seo/content-ideas/SKILL.md` | Pillar+cluster opportunities, E-E-A-T, programmatic SEO |
| `serp "[keyword]"` | `seo/serp/SKILL.md` | SERP landscape: AI Overviews, features, zero-click, intent |
| `geo [product]` | `seo/geo/SKILL.md` | GEO: Brand Radar across 6 AI platforms, Share of Model, citations |
| `report [product]` | `seo/report/SKILL.md` | Monthly report: revenue attribution, visibility, AI visibility |

## Routing Protocol

1. Parse `$ARGUMENTS` for action (first word) and product/keyword (remaining)
2. If action requires a product: resolve slug from `marketing/reference/registry.md`
3. Load the sub-skill's `SKILL.md` and follow its instructions
4. All sub-skills share: `marketing/reference/ahrefs-tools.md`, `marketing/reference/registry.md`, `x_System/Assistant/seo/_state.json`

## Inline Actions

### discover

One-time setup. No sub-skill needed.

1. Confirm schema in `x_System/Skills/marketing/reference/ahrefs-tools.md` (the old MCP `doc` tool does not exist on the REST API and 404s), then call `python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call management/projects`
2. List all Ahrefs projects: `python3 .../ahrefs-api/scripts/ahrefs_client.py call management/projects --params '{}'`
3. For each project matching a product domain, store `project_id` in `_state.json`
4. Call `management-project-keywords` and `management-project-competitors` for each
5. If no project exists for a domain, inform the owner and provide Ahrefs dashboard link for project creation
6. Call `site-explorer-metrics` for each domain to capture baseline: DR, organic traffic, keywords, referring domains
7. Call `subscription-info-limits-and-usage` to check remaining API budget
8. Save baselines to `_state.json` with today's date

### status

Quick dashboard. No sub-skill needed.

1. For resolved product, call `site-explorer-metrics` with `target={domain}, mode=subdomains`
2. Call `site-explorer-domain-rating` for current DR
3. Call `site-explorer-backlinks-stats` for referring domain count
4. Compare to baseline in `_state.json`, show deltas with direction arrows
5. Output a compact dashboard card:

```
{Product} SEO Dashboard ({date})
DR: {current} ({delta}) | Organic Traffic: {est} ({delta})
Keywords: {total} ({delta}) | Top 3: {count} | Top 10: {count}
Referring Domains: {count} ({delta})
```

## Product Domain Mapping

Derived from registry.md. All Ahrefs queries use `mode=subdomains`.

| Slug | Domain | Notes |
|------|--------|-------|
| main | company.example | Primary website |
| product-b | product.example | Secondary product |
| owner | N/A | Personal brand, no owned domain to audit |

## State

File: `x_System/Assistant/seo/_state.json`

Tracks: Ahrefs project IDs, GSC properties, baseline metrics per product, last run dates, report count.

## Report Storage

Reports: `x_System/Assistant/seo/reports/{type}-{slug}-{date}.md`

Types: report (monthly), audit, geo, rankings, backlinks, competitors.

## Rules

- There is NO Ahrefs MCP. ALL Ahrefs calls go through the shared failover client `x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call <endpoint-path> --params '<json>'`, which supports automatic failover across configured API keys. See `marketing/reference/ahrefs-tools.md` for the endpoint catalog and the tool-name -> endpoint-path mapping.
- Confirm a schema first when unsure in `x_System/Skills/marketing/reference/ahrefs-tools.md`; there is no `doc` endpoint. The client accepts either `category/method` or the old dashed tool name.
- Always use `mode=subdomains` for domain-level queries
- Use `select` to request only needed columns (reduces API unit consumption)
- Monetary values from Ahrefs are in USD cents. Divide by 100 for display.
- `select` in `batch-analysis` is an **array**, not comma-separated string
- Do not duplicate Lighthouse/Core Web Vitals checks (use `web-quality-audit` for those)
- When GSC is not configured, gracefully skip GSC-dependent steps and note the gap
- Reports are operational artifacts, saved to `x_System/Assistant/seo/reports/`, not vault content folders
- Check `subscription-info-limits-and-usage` before heavy analysis sessions to verify remaining API budget

## Related

- `marketing/SKILL.md` - Parent meta-skill. SEO lives under marketing.
- `marketing/web-design/web-quality-audit/SKILL.md` - Lighthouse/performance checks. No duplication.
- `marketing/create/blog/SKILL.md` - Blog SEO rules. Use keyword data from this skill.
- `yourcompany/yourcompany-metrics/SKILL.md` - Similar pattern: discover flow, state management, MCP tools.

[[Work]]
