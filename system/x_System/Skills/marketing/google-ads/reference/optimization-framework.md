# Optimization Framework

Bid strategies, budget allocation, quality score improvement, and reporting cadence for YourCompany Google Ads.

## Bid Strategy Recommendations (2025-2026)

**ECPC was removed March 31, 2025.** Campaigns not migrated defaulted to Manual CPC. Smart Bidding makes 50,000+ micro-decisions daily using signals no human can process (device, location, time, audience, search context, weather, seasonality).

| Campaign Type | Recommended Strategy | When to Use |
|--------------|---------------------|-------------|
| High-volume search | Target ROAS (value-based bidding) | 50+ conversions/month, conversion values assigned |
| High-volume search | Target CPA | 30+ conversions/month, no conversion values yet |
| Low-volume search | Maximize Conversions | < 30 conversions/month (need data first) |
| Brand protection | Maximize Clicks (with bid cap) | Predictable, low competition, budget defense |
| Competitor conquesting | Target CPA or Max Conversions | Depends on volume |
| Performance Max | Target ROAS or Max Conversion Value | 50+ conversions in 30 days preferred |
| Demand Gen | Target ROAS | Primary bid strategy for Demand Gen in 2026 |
| Remarketing | Target ROAS | High-intent, assign conversion values |

**Strategy progression:**
1. Start: Maximize Conversions (accumulate data)
2. After 30+ conversions: Switch to Target CPA (set at observed CPA)
3. After assigning conversion values: Switch to Target ROAS (set at observed ROAS)
4. Advanced: Feed Google actual profit data, not just revenue, for margin-based optimization

**Portfolio Bid Strategies:** Apply across multiple campaigns for dynamic budget reallocation. 19-27% ROAS improvement reported by cutting-edge practitioners. Google shifts budget toward the campaign with the best conversion opportunity in real time.

**Value-Based Bidding (VBB):**
- The biggest shift in 2025-2026. Your customer list is more important than your keyword list.
- Two strategies: Max Conversion Value and Target ROAS (tROAS)
- Feed Google real profit data through Customer Match, enhanced conversions, and CRM integration
- tROAS example: 400% = $4 revenue per $1 ad spend

## Budget Allocation Framework

### Priority Tiers

| Priority | Campaigns | Budget Share |
|----------|-----------|-------------|
| 1 (Highest ROI) | Brand, high-converting core keywords | 30-40% |
| 2 (Growth) | Core category terms, competitor conquesting | 40-50% |
| 3 (Discovery) | Broad match, new verticals, long-tail | 10-20% |

### Reallocation Triggers

- **Increase budget** when: Impression share lost to budget > 20% AND CPA is below target
- **Decrease budget** when: CPA is 2x+ target AND no improvement trend over 14 days
- **Pause campaign** when: Zero conversions after significant spend (> 3x target CPA in total cost)
- **Test new campaign** when: Existing campaigns are maxed out (impression share > 80%) and CPA is stable

## Quality Score Optimization

Quality Score = Expected CTR + Ad Relevance + Landing Page Experience

### Checklist for Low Quality Score Keywords (< 5)

1. **Ad relevance**: Does the ad copy include the keyword? Create tighter ad groups with keyword-specific copy.
2. **Expected CTR**: Test new headlines. Include the keyword in Headline 1. Add urgency or specificity.
3. **Landing page**: Does the landing page match the search intent? Check load speed, mobile experience, and content relevance.

### Priority Actions by Component

| Component | Score | Action |
|-----------|-------|--------|
| Expected CTR | Below avg | New ad copy with keyword in H1, stronger CTA |
| Ad Relevance | Below avg | Restructure ad groups (tighter keyword themes), keyword in ad |
| Landing Page | Below avg | Check page speed, content match, mobile UX |

## Wasted Spend Analysis

Flag as wasted spend when ANY of these are true:

- Keyword has > $200 spend and 0 conversions (last 30 days)
- Search term is clearly irrelevant (add as negative)
- CPA is > 3x account average with no improvement trend
- Ad group CTR < 1% (likely poor targeting or ad relevance)
- Display/partner network spend with 0 conversions (check network settings)

## Weekly Optimization Routine

the ads owner or the AI audit should check these weekly:

1. **Search terms**: Add negatives, add converting terms as keywords. Critical when using broad match.
2. **Budget pacing**: Over/underspending? Impression share lost to budget?
3. **CPA/ROAS trends**: Any campaigns trending away from targets?
4. **Quality scores**: Any new keywords below 5?
5. **Ad performance**: Any ads with CTR < 1%? Pause and replace.
6. **Asset performance** (PMax): Replace Low-rated assets after 4-6 weeks. Never replace all assets at once.
7. **Conversion tracking health**: Check enhanced conversion match rates, consent mode coverage, and any GA4 data gaps.
8. **Learning phase status**: Any campaigns stuck in learning? Avoid changes during learning phase (need 50 conversions).

## Monthly Reporting Template

### Report Sections

1. **Executive Summary**: Total spend, conversions, CPA, MoM change
2. **Campaign Performance Table**:
   - Campaign | Spend | Clicks | CTR | Conversions | CPA | Conv Rate | Imp Share
3. **Top Keywords**: Top 10 by conversions, top 10 by spend
4. **Search Term Insights**: New terms discovered, negatives added
5. **Quality Score Distribution**: Count of keywords by QS (1-10)
6. **Recommendations**: Prioritized actions for next month
7. **Budget Recommendation**: Any reallocation suggestions

### Performance Benchmarks (B2B SaaS)

| Metric | YourCompany Target | B2B SaaS Avg |
|--------|-----------|--------------|
| Blended CPA | TBD (set with the ads owner) | $50-150 |
| CTR (Search) | > 4% | 2-3% |
| Conversion Rate | > 4% | 2-4% |
| Impression Share | > 60% on core terms | Varies |
| Quality Score (avg) | > 7 | 5-6 |

**Note:** YourCompany-specific targets should be set with the ads owner based on actual historical performance. The B2B SaaS averages are reference points only.

## Privacy-Safe Measurement (Critical for 2025-2026)

Without first-party data, Google loses visibility into 30-40% of user behavior. This section is the foundation for all optimization.

### Three-Part Data Recovery Strategy

1. **Advanced Consent Mode** (15-25% conversion uplift): Sends anonymous cookieless pings even when users reject cookies. Use Advanced mode (not Basic) for maximum data recovery. Mandatory for EEA/UK.
2. **Enhanced Conversions** (5-25% uplift): Uses first-party data (hashed emails, phone numbers) to fill in missing conversion data from cookie-deleted users. Enable in Google Ads > Goals > Conversions.
3. **Server-Side Tagging** (10-30% accuracy improvement): Bypasses browser restrictions entirely. Run a server-side GTM container.

### First-Party Data Strategy

| Data Source | How to Feed Google | Impact |
|------------|-------------------|--------|
| CRM customer list | Customer Match (upload or API) | Tells Google who actually generates profit |
| Website visitors | Enhanced conversions + GA4 | Recovers cookie-deleted conversion data |
| Offline conversions | Data Manager API (launched Dec 2025) | Closes the loop from ad click to closed deal |
| Email subscribers | Customer Match segments | Exclusion lists + lookalike signals |

**Data Manager API** (December 2025): Consolidates first-party data ingestion across Google Ads, Analytics, and DV360 into a single endpoint. Automates CRM data syncing at scale.

**For YourCompany specifically:** Feed HubSpot/Attio CRM data (demo requests that became paying customers) as offline conversions. This teaches Google which ad clicks lead to revenue, enabling value-based bidding on actual LTV.

## A/B Testing Protocol

### Ad Copy Testing
- Always have 2-3 active RSAs per ad group
- Let each RSA accumulate 1,000+ impressions before judging
- Winner criteria: statistically significant CTR or conversion rate improvement
- Replace losers, keep winners, introduce new challengers

### Landing Page Testing
- Coordinate with marketing/web team
- Test one variable at a time (headline, CTA, form length)
- Minimum 2-week test duration or 100+ conversions per variant
