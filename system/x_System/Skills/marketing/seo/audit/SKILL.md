---
name: seo-audit
description: Technical SEO audit. 50-point checklist across 5 pillars (crawlability, indexing, performance, structured data, JavaScript). P0-P3 severity. AI crawler checks.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: Technical SEO Audit

Technical health check using the 50-point checklist (5 pillars x 10 checks) from `technical-seo-checklist.md`. Combines Ahrefs Site Audit data with Site Explorer metrics. Categorizes issues by P0-P3 severity and generates actionable fix list with priority order.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Site Audit section)
- `registry.md` (resolve product slug)
- `technical-seo-checklist.md` (50-point audit checklist with 5 pillars and prioritization framework)

Read state: `x_System/Assistant/seo/_state.json` (for project_id)

## Key Context

- **INP replaced FID** as a Core Web Vital in March 2024. 43% of websites still fail the 200ms threshold.
- **Google's December 2025 Rendering Shift**: Pages returning non-200 status codes may be excluded from rendering entirely.
- **JavaScript rendering introduces 3-7 day indexing delay** for Googlebot.
- **Most AI bots do NOT execute JavaScript** (Gemini is the exception). Critical content must be in raw HTML.
- **llms.txt** is an emerging standard (like robots.txt for AI systems). Check if it exists.
- **Structured data** earns 35% higher CTR and helps AI engines interpret content.

## Workflow

1. Load `technical-seo-checklist.md` for the full 50-point framework
2. **Ahrefs Site Audit** (if `project_id` exists):
   - Call `site-audit-issues` for all crawl issues with severity and category
   - Map issues to the 5 pillars using the mapping table in the checklist
   - Call `site-audit-page-explorer` for specific page-level issues on critical URLs
   - Call `site-audit-page-content` for content analysis on flagged pages
3. **Domain health**: Call `site-explorer-metrics` for current organic traffic, keywords, referring domains
4. **Orphan pages**: Call `site-explorer-pages-by-internal-links` to find pages with zero or very few internal links
5. **Broken internal links**: Use issue data from Site Audit or check via `site-explorer-broken-backlinks`
6. **E-E-A-T audit** (critical for 2025-2026 rankings and AI citations):
   - Author pages: do key content pieces have author bylines linking to profile pages with Person schema?
   - About page: does it have Organization schema with team bios and verifiable claims?
   - datePublished/dateModified: present on all blog posts and guides?
   - External citations: does content include sourced statistics and references (fact density)?
   - Customer proof: are case studies and testimonials present with Review/AggregateRating schema?
   - First-hand experience: does content reference real customer outcomes with specific metrics?
7. **AI Crawler Accessibility** (bonus checks from checklist):
   - Check robots.txt for GPTBot, ClaudeBot, PerplexityBot blocks
   - Check if llms.txt exists at domain root
   - Verify critical content is server-rendered (not JS-only)
8. **Cross-reference with web-quality-audit** for Lighthouse/Core Web Vitals measurements (do NOT duplicate)
9. **Categorize by P0-P3 severity** (from checklist prioritization framework):
   - **P0 (Immediate)**: Noindex on production, robots.txt blocking site, canonical errors, 5xx errors, sitemap failures
   - **P1 (2 weeks)**: Core Web Vitals failures, duplicate content, critical JS links, schema errors, broken redirects
   - **P2 (30 days)**: Hreflang issues, orphan pages, image optimization, crawl trap fixes
   - **P3 (Next sprint)**: Schema enhancement, pagination refinement, crawl depth improvement
10. Save report to `x_System/Assistant/seo/reports/audit-{slug}-YYYY-MM-DD.md`

## Ahrefs Tools Used

- `site-audit-issues` - Crawl issues with severity and category (requires project_id). Issues include: importance (Error/Warning/Notice), category, affected URL count, change since last crawl.
- `site-audit-page-explorer` - Page-level crawl data with `where` filtering (requires project_id)
- `site-audit-page-content` - Detailed content analysis for specific pages (requires project_id)
- `site-explorer-metrics` - Domain health overview
- `site-explorer-pages-by-internal-links` - Orphan page detection (pages with zero internal links)

## Output

Technical audit report organized by severity:

**Audit Summary**
- Total issues: {count} (P0: X, P1: Y, P2: Z, P3: W)
- Pillar health: Crawlability {pass/fail}, Indexing {pass/fail}, Performance {pass/fail}, Structured Data {pass/fail}, JavaScript {pass/fail}
- AI Crawler Accessibility: {pass/partial/fail}

**P0: Fix Immediately**
| Issue | Pillar | Affected URLs | Fix |
(Noindex on production, robots.txt blocks, canonical errors, 5xx errors, sitemap failures)

**P1: Fix Within 2 Weeks**
| Issue | Pillar | Affected URLs | Fix |
(CWV failures, duplicate content, JS rendering issues, schema errors, broken redirects)

**P2: Fix Within 30 Days**
| Issue | Pillar | Affected URLs | Fix |
(Hreflang, orphan pages, image optimization, crawl traps)

**P3: Schedule for Next Sprint**
| Issue | Pillar | Affected URLs | Fix |
(Schema enhancements, pagination, crawl depth)

**E-E-A-T Signals**
- [ ] Author pages with Person schema exist for key content authors
- [ ] About page has Organization schema with team bios
- [ ] Blog posts have datePublished and dateModified
- [ ] Content includes sourced statistics and external citations
- [ ] Case studies reference real customers with specific metrics
- [ ] Review/AggregateRating schema on testimonial pages

**AI Crawler Accessibility**
- [ ] GPTBot allowed in robots.txt
- [ ] ClaudeBot allowed in robots.txt
- [ ] PerplexityBot allowed in robots.txt
- [ ] llms.txt exists at domain root
- [ ] Critical content renders without JavaScript

Saved to: `x_System/Assistant/seo/reports/audit-{slug}-YYYY-MM-DD.md`

## Rules

- Do NOT duplicate Lighthouse/Core Web Vitals measurements. Defer to `web-quality-audit` for INP, LCP, CLS measurement. This skill flags CWV issues from Ahrefs Site Audit data and provides context, but does not run Lighthouse.
- If no `project_id` exists, skip Site Audit tools and note the gap. Recommend setting up an Ahrefs project. Still run Site Explorer checks for domain health and orphan pages.
- Always include AI Crawler Accessibility as a bonus section regardless of project_id availability.

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/web-design/web-quality-audit/SKILL.md` - Lighthouse performance measurement (complementary, no overlap)
- `marketing/reference/technical-seo-checklist.md` - Full 50-point checklist reference
- `marketing/seo/geo/SKILL.md` - AI visibility (depends on crawler accessibility from this audit)

[[Work]]
