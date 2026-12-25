---
name: seo-geo
description: GEO/AIO optimization. Brand Radar across 6 AI platforms (ChatGPT, Perplexity, Google AI Overviews, AI Mode, Gemini, Copilot). Share of Model, citation analysis, optimization recommendations.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: GEO / AI Optimization

Monitor and optimize brand visibility across AI-generated answers using Ahrefs Brand Radar. Tracks mentions, citations, impressions, and Share of Model (SoM) across all 6 supported AI platforms. Generates optimization recommendations using the 7-step GEO framework.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Brand Radar section)
- `registry.md` (resolve product slug)
- `geo-playbook.md` (7-step GEO optimization framework, platform-specific citation patterns, audit checklist)
- `content/{slug}-seo-competitors.md` (for competitive SOV comparison)

Read state: `x_System/Assistant/seo/_state.json`

## Key Context

- AI Overviews appear in ~47% of US searches. When present, 83% are zero-click.
- Share of Model (SoM) is the key GEO metric: how frequently your brand appears vs competitors.
- AI engines cite only 2-7 sources per response. Overlap with Google's top organic results dropped to below 20%.
- Between 40-60% of cited sources change month to month. Consistency requires structural content qualities.
- Adding statistics and citations to content increased AI visibility by 30-40% (Princeton GEO study).
- Earned media (third-party sources) is systematically favored over brand-owned content by all AI engines.

### Platform-Specific Biases

| Platform | data_source | Bias |
|----------|-------------|------|
| ChatGPT | `chatgpt` | Wikipedia (47.9%), news, educational. Favors authoritative facts. |
| Perplexity | `perplexity` | Reddit (46.7%), fresh content (<90 days). Strong recency preference. |
| Google AI Overviews | `google_ai_overviews` | Top 20 organic (99% overlap). Leverages search index. |
| Google AI Mode | `google_ai_mode` | Extended AI answers. Same index as AI Overviews. |
| Gemini | `gemini` | Knowledge Graph, Google's index. Only AI engine that executes JavaScript. |
| Copilot | `copilot` | Bing index, Wikipedia, Microsoft docs. Follows Bing signals. |

## Workflow

1. Load `geo-playbook.md` for the full 7-step framework and audit checklist
2. **Mentions across all 6 platforms**: For each data_source (`chatgpt`, `perplexity`, `google_ai_overviews`, `google_ai_mode`, `gemini`, `copilot`):
   - Call `brand-radar-mentions-overview` with brand name
   - Record mention count per platform
3. **Share of Voice**: Call `brand-radar-sov-overview` with brand + top 3-5 competitors for each data_source
   - Compare: which competitor dominates each platform?
4. **Impressions**: Call `brand-radar-impressions-overview` for mentions weighted by Google search volume
   - This estimates real-world exposure, not just raw mention counts
5. **Cited pages**: Call `brand-radar-cited-pages` to identify which specific product pages AI systems reference
   - Which content types get cited? (guides, product pages, case studies, FAQs)
6. **Cited domains**: Call `brand-radar-cited-domains` for competitive citation landscape
   - Which competitor domains get cited alongside the product?
7. **AI responses**: Call `brand-radar-ai-responses` (limit=20) to read actual AI answers mentioning the brand
   - Check for accuracy: is the brand described correctly?
   - Check for completeness: are key product features mentioned?
   - Note: `response` field costs 10 units per row
8. **Trends**: Call `brand-radar-mentions-history` and `brand-radar-sov-history` for directional tracking
9. **Gap analysis**: Cross-reference with competitor cited pages to identify:
   - Topics where competitors are cited but the product is not
   - Queries where AI gives inaccurate information about the brand
   - Platforms where the product has zero presence
10. **Generate recommendations** per the 7-step framework in geo-playbook.md:
    - AI Crawler Accessibility issues (robots.txt, llms.txt, Cloudflare)
    - Content structure opportunities (FAQ sections, comparison tables, direct answers)
    - Fact density gaps (pages without statistics or citations)
    - Schema markup missing or incomplete
    - Topical authority gaps (missing cluster content)
    - Earned media opportunities (guest posts, podcasts, digital PR)
    - Content freshness issues (stale pages, outdated statistics)
11. Save to `x_System/Assistant/seo/reports/geo-{slug}-YYYY-MM-DD.md`

## Ahrefs Tools Used

- `brand-radar-mentions-overview` - Brand mention count across AI platforms
- `brand-radar-sov-overview` - AI Share of Voice (% of impressions vs competitors)
- `brand-radar-impressions-overview` - Mentions weighted by Google search volume (real exposure estimate)
- `brand-radar-impressions-history` - Impression trend over time
- `brand-radar-cited-pages` - Specific URLs cited by AI (what content works)
- `brand-radar-cited-domains` - Which domains AI cites (competitive landscape)
- `brand-radar-ai-responses` - Actual AI-generated text (accuracy check). 10 units/row for response field.
- `brand-radar-mentions-history` - Mention trend over time
- `brand-radar-sov-history` - SOV trend over time

### Brand Radar Parameters

All Brand Radar tools require `data_source`. At least one of `brand`, `competitors`, `market`, or `where` must be non-empty.

- `brand`: Comma-separated brand names (e.g., "YourCompany")
- `competitors`: Comma-separated competitor names
- `data_source`: One of: `chatgpt`, `perplexity`, `google_ai_overviews`, `google_ai_mode`, `gemini`, `copilot`
- `country`: Two-letter code (default: `us`)

## Output

**GEO Scorecard**

| Platform | Mentions | Impressions | SOV | Top Cited Page | Trend |
|----------|----------|-------------|-----|----------------|-------|
| ChatGPT | | | | | |
| Perplexity | | | | | |
| Google AI Overviews | | | | | |
| Google AI Mode | | | | | |
| Gemini | | | | | |
| Copilot | | | | | |

**Share of Model vs Competitors**

| Brand | ChatGPT SOV | Perplexity SOV | AI Overviews SOV | Overall |
|-------|-------------|----------------|-----------------|---------|

**Most Cited Pages** (content that AI systems reference)
| URL | Platform | Citations | Topic |

**Gap Analysis**
- Topics where competitors are cited but we are not: [list]
- Inaccurate AI responses about the brand: [list with corrections needed]
- Platforms with zero brand presence: [list]

**Optimization Recommendations** (from 7-step framework)
1. [Priority action with specific implementation detail]
2. [...]
(Max 10, ordered by expected impact)

**Sample AI Responses** (selected responses showing how AI describes the brand)
- [Platform]: "[excerpt]" for query "[query]"

Saved to: `x_System/Assistant/seo/reports/geo-{slug}-YYYY-MM-DD.md`

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/reference/geo-playbook.md` - Full 7-step GEO framework, platform patterns, audit checklist
- `marketing/seo/competitors/SKILL.md` - Identifies competitors for SOV comparison
- `marketing/seo/audit/SKILL.md` - Technical audit includes AI crawler accessibility checks

[[Work]]
