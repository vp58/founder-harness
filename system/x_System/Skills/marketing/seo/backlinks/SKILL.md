---
name: seo-backlinks
description: Backlink profile analysis. Topical relevance scoring, link velocity, digital PR metrics, link gap analysis, broken link reclamation.
argument-hint: [product]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Sub-skill: Backlink Analysis

Comprehensive backlink profile audit prioritizing topical relevance over raw domain authority. Covers referring domain quality, anchor text distribution, link velocity, broken link reclamation, link gap analysis, and digital PR opportunity assessment.

## Before Running

Load from `marketing/reference/`:
- `ahrefs-tools.md` (Ahrefs endpoint patterns via the failover client, no MCP, especially Backlinks & Links section)
- `registry.md` (resolve product slug)
- `content/{slug}-seo-competitors.md` (for competitor comparison, if exists)
- `seo-strategy.md` (link building strategy context)

Read state: `x_System/Assistant/seo/_state.json`

## Key Concepts

### Topical Relevance > Domain Authority

A link from a DR 45 industry-specific blog is worth more than a DR 80 generic directory. Google's algorithms weight topical relevance heavily. When evaluating link quality, prioritize:

1. **Topical relevance**: Linking page's content is thematically related to the target
2. **Content placement**: Editorial, in-content links vastly outperform footer/sidebar links
3. **Organic traffic of linking page**: A link from a page with real traffic signals editorial quality
4. **Domain authority of linking site**: Still matters, but secondary to relevance
5. **Anchor text naturalness**: Diverse, natural distribution vs over-optimized exact match
6. **Dofollow status**: Primary value signal

### Link Velocity

Tracks how fast new backlinks are acquired. A big spike overnight looks unnatural. Search engines track these patterns to spot manipulation. Healthy link growth is gradual and consistent. Monitor via `refdomains-history`.

### Digital PR as Top Strategy

Digital PR is the most effective link building strategy (48.6% of professionals). Key metrics:
- Data-led content generates highest ROI (94.8% of respondents)
- One well-executed data study can earn 50-200 links
- Expert commentary through Connectively, Qwoted, Featured.com
- Consistent digital PR earns 3-5x more high-authority links than outreach alone

### Link Gap Analysis

Ahrefs Link Gap shows which domains link to competitors but not to you. Cross-reference with content gaps to identify content that would naturally attract links from domains already predisposed to linking in your niche.

## Workflow

1. **Overview**: Call `site-explorer-backlinks-stats` for total backlinks, referring domains, dofollow/nofollow split
2. **Growth trend**: Call `site-explorer-refdomains-history` with `date_from` (12 months ago) for referring domain trend. Flag any unnatural spikes or drops.
3. **Top referring domains**: Call `site-explorer-referring-domains` sorted by `domain_rating_source:desc` (top 30)
   - Assess topical relevance: are these compliance/ops/SaaS domains or generic directories?
   - Flag any potentially toxic patterns (PBN-looking domains, link farms)
4. **Anchor text distribution**: Call `site-explorer-anchors` for top 30 anchors
   - Check for over-optimization (too many exact-match anchors)
   - Healthy distribution: 40-50% branded, 20-30% generic/URL, 10-20% topical, <10% exact match
5. **Most-linked pages**: Call `site-explorer-pages-by-backlinks` for top 15 pages
   - Which content types attract links? (data studies, tools, comprehensive guides)
6. **Broken backlinks**: Call `site-explorer-broken-backlinks` for reclamation opportunities
   - Use `where` filter: `{"field": "domain_rating_source", "is": ["gte", 20]}` to focus on quality referring domains
   - Each broken backlink = a 301 redirect or content recreation opportunity
7. **Link gap analysis**: Call `site-explorer-referring-domains` on top 2 competitors, then compare with product's referring domains to find domains linking to competitors but not to product
8. **Competitive comparison**: Call `batch-analysis` for product + top 3 competitors
   - `select`: ["url", "backlinks", "backlinks_dofollow", "refdomains", "refdomains_dofollow", "domain_rating"]
   - Remember: `select` is an **array** for batch-analysis

## Ahrefs Tools Used

- `site-explorer-backlinks-stats` - Overview: total, dofollow, nofollow, referring domains
- `site-explorer-refdomains-history` - 12-month referring domain growth trend (link velocity)
- `site-explorer-referring-domains` - Top referring domains by DR (quality assessment)
- `site-explorer-anchors` - Anchor text distribution (over-optimization detection)
- `site-explorer-pages-by-backlinks` - Most-linked pages (what content attracts links)
- `site-explorer-broken-backlinks` - 404 pages with inbound links (reclamation opportunities)
- `batch-analysis` - Compare backlink metrics across product + competitors. `select` is an **array**.

## Output

**Summary Stats**
- Total backlinks: {count} ({dofollow}% dofollow)
- Referring domains: {count} ({delta} vs last snapshot)
- Link velocity: {new_refdomains_30d} new referring domains in last 30 days
- Anchor health: {branded}% branded, {exact}% exact match ({assessment})

**Growth Trend (12 Months)**
| Month | Referring Domains | Net Change |

**Top 20 Referring Domains (by quality)**
| Domain | DR | Backlinks | Topical Relevance | Traffic |
(Topical relevance = High/Medium/Low based on whether the domain covers compliance/operations/SaaS topics)

**Anchor Text Distribution**
| Anchor | Count | % of Total | Type (branded/generic/exact/topical) |

**Most-Linked Pages (Top 10)**
| Page | Backlinks | Refdomains | Content Type |

**Broken Backlink Reclamation Opportunities**
| Broken URL | Referring Page | Anchor | Ref Domain DR | Action |
(Action = redirect to equivalent page, or recreate content)

**Link Gap (Domains Linking to Competitors But Not Product)**
| Domain | DR | Links to Competitor | Topic |

**Digital PR Opportunity Assessment**
Based on most-linked content types, recommend: data study topics, expert commentary angles, and partner link targets from `seo-strategy.md`.

## Related

- Parent router: `marketing/seo/SKILL.md`
- `marketing/seo/competitors/SKILL.md` - Full competitor analysis
- `marketing/reference/seo-strategy.md` - Link building strategy

[[Work]]
