# Campaign Playbook

YourCompany's Google Ads campaign structure, targeting, and conventions.

## Campaign Structure

| Campaign | Type | Focus | Status |
|----------|------|-------|--------|
| `TBD` | Search | Core keywords (compliance, workflow automation) | TBD |
| `TBD` | Search | Competitor keywords | TBD |
| `TBD` | Search | Brand protection | TBD |

**Populate this table after first `campaigns` pull from MCP.**

## Campaign Types

### Search (Primary)
- Core product keywords: compliance automation, workflow automation, SOP software
- Category keywords: GRC software, BPM tools, document management
- Competitor keywords: [Competitor A] alternatives, [Competitor B] alternatives, [Competitor C] alternatives
- Long-tail ICP keywords: compliance automation for financial services, etc.
- **Match type**: 60% broad (with Smart Bidding), 30% exact, 10% phrase. See keyword-strategy.md.

### Performance Max (PMax)
PMax is Google's AI-driven campaign type that runs across Search, Display, YouTube, Gmail, Discover, and Maps from a single campaign. Critical for B2B SaaS remarketing and in-market audiences.

**When to use PMax:**
- Remarketing: visitors who hit pricing page or started signup
- In-market audiences aligned with ICP
- When you have 50+ conversions in 30 days for the campaign to optimize

**Asset group best practices:**
- 3-7 asset groups per campaign (enough to segment, few enough for data)
- Each asset group needs: 20 text headlines, 5 long headlines, 5 descriptions, 15+ images (landscape, square, portrait), 5+ videos (horizontal, vertical, square)
- Replace Low-rated assets after 4-6 weeks; never replace all assets simultaneously
- Use keyword themes (up to 25 per asset group) to direct the algorithm toward specific search queries

**Audience signals** (suggestions that guide AI learning):
- Customer Match lists from Attio/HubSpot (your highest-value signal)
- Website visitor remarketing lists
- In-market segments for B2B software
- These are "suggestions" not restrictions. PMax will expand beyond them once it learns.

**Budget allocation:** 60-80% of PMax spend typically goes to Shopping/Search placements. If Display or YouTube consumes too much, the product feed quality needs attention.

### Demand Gen Campaigns
Replaced Discovery Ads and absorbed Video Action Campaigns (July 2025). Single home for all visual, engagement-driven advertising across YouTube, Discover, and Gmail.

**When to use:**
- Top/mid funnel awareness
- Reaching users who haven't seen Search ads (68% of Demand Gen conversions come from these users)
- Video ad distribution

**Best practices (4 pillars):**
1. **Audiences**: Apply optimized targeting, Lookalikes, and new customer acquisition goals
2. **Bid and Budget**: Use tROAS bidding (Demand Gen shifted from tCPA to tROAS as primary)
3. **Creative**: All three image ratios (landscape, square, portrait) + all three video orientations (6-30 seconds)
4. **Data**: Sitewide tagging with Google Tag Gateway; connect offline sources via Data Manager API

**Adding product feeds increases conversions by 33%** without raising CPA. Always include when applicable.

### YouTube Shorts Ads
- 70 billion daily Shorts views, 2 billion MAU
- 9:16 vertical creative, 6-30 seconds
- Hook in first 3 seconds
- Target specifically through Demand Gen channel controls
- AI automatically creates video ads from image assets and product feeds
- Product stickers and swipe-to-landing-page available

## Geographic Targeting

- Primary: United States
- Secondary: UK, Australia, Canada (English-speaking markets)
- Exclude: regions with low conversion rates (check data)

## Account Structure Principle

**Fewer campaigns with more data beats many campaigns starved for signals.** Budget fragmentation across too many campaigns starves Smart Bidding of conversion data. Consolidate where possible.

Recommended structure for YourCompany:
- 1 Search campaign (core + category keywords, broad match with Smart Bidding)
- 1 Search campaign (competitor conquesting)
- 1 Search campaign (brand protection)
- 1 PMax campaign (remarketing + in-market audiences)
- 1 Demand Gen campaign (video + visual awareness)

That's 5 campaigns total. Each gets enough conversion volume to optimize. Resist the urge to split into 15+ campaigns.

## Audience Targeting

### First-Party Data (Highest Priority)

| Source | Type | Use |
|--------|------|-----|
| Attio/HubSpot CRM | Customer Match list | Lookalike audiences, exclusion of existing customers |
| Website visitors | GA4 audiences | Remarketing, PMax audience signals |
| Demo requesters | Enhanced conversions | Offline conversion import, value-based bidding |
| Email subscribers | Customer Match | Exclusion, expansion |

First-party data is the new currency. Without it, Google loses 30-40% of user behavior visibility.

### In-Market Segments
- Business Management Software
- Compliance Software
- Project Management Software
- Document Management Software
- Workflow Automation

### Custom Audiences
- People who searched for competitor names
- People who visited competitor websites
- People researching "compliance automation" topics

### Remarketing Lists
- Pricing page visitors (high intent)
- Signup started but not completed
- Blog readers (lower intent, broader funnel)

## Conversion Actions

| Action | Type | Value |
|--------|------|-------|
| Demo request | Primary | High |
| Signup | Primary | High |
| Pricing page view | Secondary | Medium |
| Resource download | Secondary | Low |

## Landing Page Mapping

| Campaign Theme | Landing Page |
|---------------|-------------|
| Compliance automation | https://company.example/compliance/ (or similar) |
| Workflow automation | https://company.example/ |
| Competitor alternatives | https://company.example/alternatives/ |
| SOP management | https://company.example/docs/ |

**Verify actual URLs with the ads owner and update.**

## Naming Conventions

Recommended format: `{Product} - {Type} - {Theme}`
- Example: `YourCompany - Search - Compliance Automation`
- Example: `YourCompany - Search - Competitor Conquesting`
- Example: `YourCompany - Remarketing - Pricing Visitors`

Ad groups: `{Keyword Theme}`
- Example: `Compliance Software`
- Example: `[Competitor] Alternative`

## Strategy References

- Strategy framework referenced in channels.md
- Demand Curve (https://www.demandcurve.com/) for growth tactics
- Three-step LinkedIn complement: organic post > promote to target accounts > thoughtful outbound
