# SEO Strategy

Cross-product SEO strategy for YourCompany, Inc. products.

## Target Markets

- **Primary**: United States (us)
- **Secondary**: United Kingdom (gb), Australia (au)
- **Tertiary**: Canada (ca), India (in)

Use `country=us` as default for all Ahrefs queries. Run `metrics-by-country` periodically to check traffic distribution.

## Products and Domains

| Product | Domain | SEO Focus |
|---------|--------|-----------|
| YourCompany | company.example | Compliance operations, workflow automation, SOP management, BPM |

Product lineup: focus SEO on active flagship domains only; exclude retired or sunset products from active SEO properties.

## E-E-A-T: The Primary Content Quality Signal

Google's E-E-A-T (Experience, Expertise, Authoritativeness, Trustworthiness) is the dominant ranking factor for content quality in 2025-2026. The extra "E" for Experience (added December 2022, enforced heavily by 2025) rewards first-hand experience over generic summaries.

**For YourCompany specifically:**
- **Experience**: Case studies with real customer outcomes (approved named customers). Named customers with specific metrics beat generic claims.
- **Expertise**: Author bylines from domain experts. Content by the owner on compliance operations carries more weight than unsigned content.
- **Authoritativeness**: Domain authority + topical authority. YourCompany is authoritative in compliance automation. Content outside that lane (generic productivity) carries less authority.
- **Trustworthiness**: HTTPS, clear about/contact pages, accurate claims, transparent sourcing.

**Technical E-E-A-T signals:**
- Author pages with schema markup (Person schema) linking to social profiles and credentials
- About page with Organization schema, team bios, and verifiable claims
- Content bylines linking to author profile pages
- datePublished and dateModified on all content (content freshness signal)
- External citations and references in content (fact density)
- Customer testimonials and reviews with Review/AggregateRating schema

**Why this matters for AI:** AI engines systematically favor content from recognized entities with demonstrated expertise. E-E-A-T signals directly influence GEO visibility.

## Programmatic SEO

Build landing pages at scale using templates + data for long-tail keyword capture.

**YourCompany opportunities:**
- Template gallery: `/templates/{industry}/{use-case}` (e.g., `/templates/financial-services/sox-compliance-checklist`)
- Integration pages: `/integrations/{tool}` (e.g., `/integrations/salesforce`)
- Industry pages: `/{industry}/compliance-automation` (e.g., `/healthcare/compliance-automation`)
- Alternative pages: `/alternatives/{competitor}` (e.g., `/alternatives/nintex`)

Each programmatic page needs unique value (not just swapped keywords). Include: industry-specific data points, relevant customer stories, tailored feature highlights, unique FAQs.

## Content Pillar Mapping

### YourCompany (yourco)

Maps to keyword categories in `yourco-seo-keywords.md`:

| Pillar | Keyword Categories | Content Types |
|--------|-------------------|---------------|
| Compliance Operations | Compliance Platform, Audit & Oversight, Platform-Level | Educational guides, comparison pages |
| Document Management | Document Management (Docs), Docs Keywords | How-to guides, feature pages |
| Workflow Automation | Workflow Execution (Ops), Ops Keywords | Case studies, use case pages |
| AI Compliance | AI Compliance Keywords (shared) | Thought leadership, product pages |
| Industry Solutions | Industry-Specific, Persona-Specific | Industry landing pages, buyer guides |
| Competitive | Comparisons & Alternatives | Comparison pages, alternatives pages |

### Retired Products

Sunset products should have no active content pillars, keyword targeting, or content production; fold any relevant shared keywords into an active product pillar.

## Link Building Strategy

Digital PR is the most effective link building strategy (48.6% of professionals). Topical relevance now outweighs domain authority as the primary link quality signal.

- **Digital PR**: Original data studies and expert commentary. One well-executed study can earn 50-200 links.
- **Guest posts**: Compliance, operations, and SaaS publications
- **Partner links**: Integration partners and technology partners
- **Resource page placements**: Industry directories
- **Broken link reclamation**: Identify via `site-explorer-broken-backlinks`
- **Podcast appearances**: Transcripts are heavily indexed by AI systems
- **Community participation**: Reddit, HackerNews, niche forums (Perplexity weights Reddit at 46.7%)
- **Expert sourcing**: Connectively (formerly HARO), Qwoted, Featured.com

## SEO KPIs

### Primary KPIs (Report First)

| Metric | Source | Why It Matters |
|--------|--------|---------------|
| Organic Revenue Attribution | GA4 (data-driven attribution) | Directly ties SEO to business outcomes |
| Conversion-Weighted Visibility | Ahrefs + GA4 | Focus on high-value terms driving conversions, not vanity rankings |
| Share of Model (SoM) | Ahrefs Brand Radar | AI visibility vs competitors across 6 platforms |
| Topic Cluster Conversion Rate | GA4 | Content strategy effectiveness per pillar |
| SERP Feature Ownership | Ahrefs Rank Tracker | Snippets, PAA, Knowledge Panels, AI Overviews |
| Core Web Vitals Pass Rate | Web Quality Audit | Technical health as a revenue lever (LCP <2.5s = 15-25% higher conversion) |

### Secondary KPIs (Context and Trends)

| Metric | Source | Direction |
|--------|--------|-----------|
| Search Visibility Score | Ahrefs (calculated) | Increase |
| Branded Search Growth | GSC / Ahrefs | Increase (proxy for AI visibility without clicks) |
| Organic Keywords in Top 3 | Ahrefs / Rank Tracker | Increase |
| Organic Keywords in Top 10 | Ahrefs / Rank Tracker | Increase |
| Domain Rating | Ahrefs | Increase |
| Referring Domains (quality-weighted) | Ahrefs | Increase |
| Content ROI | Revenue per content piece | Increase |

### Visibility Score Formula

`Visibility Score = Sum(Keyword Volume x CTR by Position x Market Share) / Total Market Opportunity`

This single number communicates market presence better than any ranking spreadsheet.

### Metrics Retired from Executive Reports

These metrics are actively misleading when presented without context (per Search Engine Land, 2026):

| Retired Metric | Why |
|---------------|-----|
| Organic traffic (standalone) | Without quality context, it's vanity. A 22% drop can accompany a 31% revenue increase. |
| Total impressions without intent segmentation | Informational impressions generate awareness, not revenue. |
| Average keyword position | Treats all keywords equally despite vast differences in value. |
| Domain Authority / Domain Rating (as primary KPI) | Proprietary scores Google does not use in its algorithm. Useful for comparison, not as a goal. |
| Total backlink volume | Raw count ignores quality and relevance. |
| Bounce rate | GA4 replaced with engagement rate (sessions 10+ seconds, conversions, or 2+ page views). |

DR is still tracked as a secondary KPI (useful for competitive comparison) but is never presented as the lead metric.

## AI Visibility Section

### Why AI Visibility Is a Separate Section

80% of Google searches now end without a click. When AI Overviews appear (~47% of US searches), 83% are zero-click. Position 1 CTR for AI Overview keywords dropped from 0.073% to 0.016% between December 2023 and December 2025 (78% decline). The goal is no longer just ranking. It is getting cited.

### What to Track

- **Share of Model** across all 6 Ahrefs Brand Radar data sources (chatgpt, perplexity, google_ai_overviews, google_ai_mode, gemini, copilot)
- **Mention count and trend** per platform
- **AI Share of Voice** vs top 3 competitors
- **Cited pages** (which content AI systems actually reference)
- **Citation accuracy** (are AI responses about the brand correct?)

### How to Improve

See `geo-playbook.md` for the full 7-step GEO optimization framework. Key levers: AI crawler accessibility, content structure for extraction, fact density, schema markup, topical authority, earned media, and content freshness.

## Reporting Cadence

| Report | Frequency | Skill Action |
|--------|-----------|-------------|
| Ranking snapshot | Weekly | `/seo rankings [product]` during weekly review |
| Monthly comprehensive | Monthly (1st) | `/seo report yourco` |
| Technical audit | Monthly | `/seo audit [product]` |
| GEO scorecard | Monthly | `/seo geo [product]` |
| Competitor analysis | Quarterly | `/seo competitors [product]` |
| Keyword expansion | Quarterly | `/seo keywords [product]` |

### Executive Report Structure

Monthly reports follow this structure (detail in `seo/report/SKILL.md`):

1. Executive Summary (3 bullets connecting SEO to business outcomes)
2. Revenue and Pipeline Contribution
3. Search Visibility and Competitive Positioning
4. AI Visibility / GEO Scorecard (Share of Model)
5. Topic Cluster Performance
6. Technical Health
7. Content Pipeline (top 5 opportunities)
8. Recommended Actions (prioritized, max 10)

Frame results as: "Organic search contributed $X in attributed revenue this month, representing Y% of total website conversions."

## Technical SEO Ownership

| Area | Owner |
|------|-------|
| Site speed / Core Web Vitals | The person responsible for website performance |
| Content optimization | Marketing / SEO skill |
| Schema markup / structured data | Engineering + Marketing |
| Link building | TBD |
| Keyword strategy | the owner |
| Content creation | Marketing team + contractors |
| GEO optimization | Marketing (SEO skill) |
| AI crawler accessibility | Engineering + Marketing |
