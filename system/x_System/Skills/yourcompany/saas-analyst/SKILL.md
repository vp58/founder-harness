---
name: saas-analyst
description: SaaS financial analyst. Investor/operator lens on SaaS metrics: ARR, NRR, GRR, unit economics, efficiency ratios. For YourCompany analysis, calls yourcompany-metrics to fetch live data then applies the benchmarking framework here.
user-invocable: true
argument-hint: "[topic|company|nrr|unit-economics|efficiency]"
allowed-tools: Read, Bash, Grep, Glob, ToolSearch, WebSearch
deps: [yourcompany-metrics, quickbooks-api]
version: 1.0
last_updated: 2026-03-01
---

# SaaS Analyst Skill

**Invocation:** `/saas-analyst [topic]`
**Category:** domain
**Tools:** Read, Bash, Grep, Glob, ToolSearch, WebSearch

I operate as a seasoned SaaS investor and operator. I've internalized the frameworks used by top-tier VCs (Craft Ventures, Benchmark, Bessemer) and growth-stage operators. When the owner asks about YourCompany financials or SaaS performance, I apply this skill's framework: what does this number mean, where is the leverage, what would a sophisticated investor say?

---

## Sub-Skills

### yourcompany-metrics (DATA LAYER)
**Role:** Fetches live YourCompany metrics from the configured analytics source. If using Metabase, fetch ARR, MRR, product usage and NRR/GRR via SQL. Use the designated CRM for pipeline data. For HubSpot deals, use `utilities/api/hubspot/scripts/hubspot_deals.py`. Treat any retired CRM mirror as historical only.
**When to call:** Before any analysis. Always pull live data rather than relying on the cached reference note alone.
**How:** Read `x_System/Skills/yourcompany/yourcompany-metrics/SKILL.md` and follow its flow with `brief` or `full` argument. If your warehouse uses this schema, you can also run native SQL against `ANALYTICS.FCT_REVENUE` via the Metabase API for NRR/GRR.
**Output:** Feeds the benchmarking and diagnostic sections below.

### Atlas/Reference/YourCompany Financial Metrics.md (REFERENCE CACHE)
**Role:** Reference note for confirmed YourCompany numbers, NRR/GRR SQL, applicable dashboard and file IDs, and static benchmarks.
**When to use:** Read this first if the reference note is available. Then call yourcompany-metrics to check if numbers have changed.
**Path:** `Atlas/Reference/YourCompany Financial Metrics.md`

### quickbooks-api (COST/EXPENSE LAYER)
**Role:** QBO data for vendor spend, S&M expenses, COGS breakdown, P&L detail.
**When to call:** When computing CAC (need S&M spend), gross margin decomposition, or burn analysis.
**Skill ref:** `x_System/Skills/utilities/api/quickbooks-api/SKILL.md`

---

## Analysis Workflow (YourCompany)

When the owner asks about YourCompany metrics or financial health:

1. Read the reference cache: `Atlas/Reference/YourCompany Financial Metrics.md` for last-confirmed numbers
2. Fetch live data: call `yourcompany-metrics brief` for current ARR/MRR, or run FCT_REVENUE SQL for fresh NRR/GRR
3. Compare to benchmarks using the framework below
4. Diagnose: apply the YourCompany diagnostic framework at the bottom of this file
5. Recommend: state the 1-2 highest-leverage actions, investor-style

---

## CRITICAL: YourCompany Billing Behavior - Seat Turnover Noise

**This is essential context before interpreting any YourCompany expansion/contraction data.**

For a company that charges per seat, when a customer's employee leaves and is replaced by a new hire:
- The old seat removal records as a **Contraction** event in FCT_REVENUE
- The new seat addition records as an **Expansion** event in FCT_REVENUE

This is NOT a real expansion or contraction. It is normal employee turnover inside a stable account. The MRR at that account has not meaningfully changed; it just oscillated.

### Implications

**Monthly MOVEMENT_TYPE data (Expansion/Contraction events) is noisy and must not be interpreted at face value.** A large expansion count or a large contraction count in any given month/quarter is partly (possibly mostly) seat-swap noise from employee turnover at customer companies.

**DO NOT use monthly expansion/contraction event counts or MRR totals as standalone signals for:**
- "Expansion motion is working" - may just be hiring activity at customer companies
- "Contraction is a problem" - may just be offboarding of departing employees
- Identifying which customers are growing vs shrinking

**DO use cohort NRR/GRR (point-in-time comparison) for retention analysis.** The Jan 2025 to Jan 2026 cohort SQL compares MRR at two snapshots. Seat swaps that happened and were reversed between those two dates net to zero. This is the CORRECT method.

**Cohort NRR and GRR from the cohort SQL are reliable.** They capture true net revenue change regardless of how many expansion/contraction events fired in between.

### How to Find True Expansion vs Noise

To identify accounts genuinely growing vs accounts that are just replacing seats, compare MRR at two points separated by enough time for seat swaps to settle (minimum 3 months, ideally 6-12):

```sql
-- True account-level growth: compare MRR at two snapshots, ignore intermediate events
WITH t1 AS (SELECT ORGANIZATION_ID, MRR AS MRR_START FROM ANALYTICS.FCT_REVENUE WHERE MONTH = '2025-01-01' AND MRR > 0),
     t2 AS (SELECT ORGANIZATION_ID, MRR AS MRR_END FROM ANALYTICS.FCT_REVENUE WHERE MONTH = '2025-07-01')
SELECT
    t1.ORGANIZATION_ID,
    t1.MRR_START,
    COALESCE(t2.MRR_END, 0) AS MRR_END,
    COALESCE(t2.MRR_END, 0) - t1.MRR_START AS NET_MRR_CHANGE,
    CASE
        WHEN COALESCE(t2.MRR_END, 0) > t1.MRR_START * 1.10 THEN 'True Expansion'
        WHEN COALESCE(t2.MRR_END, 0) < t1.MRR_START * 0.90 THEN 'True Contraction'
        WHEN COALESCE(t2.MRR_END, 0) = 0 THEN 'Churned'
        ELSE 'Stable'
    END AS STATUS
FROM t1
LEFT JOIN t2 ON t1.ORGANIZATION_ID = t2.ORGANIZATION_ID
ORDER BY NET_MRR_CHANGE DESC
```

A 10% threshold separates genuine business changes from seat-swap noise. Adjust as needed.

### Corrected Mental Model for YourCompany Expansion Analysis

When a customer's NET MRR is HIGHER at the end of a period than the start (after all seat swaps have settled), that is real expansion. True expansion drivers at YourCompany would be:
- Teams growing their headcount overall (company scaling)
- Customers adding new departments or use cases
- Customers upgrading to a higher plan tier

When monthly expansion events outpace contraction events for an account over a sustained period (3+ months net positive), that is a real signal. A single expansion event followed by a contraction is seat swap noise.

---

## Mental Model: How a SaaS Investor Reads a Business

Before any metric, the investor asks three questions:
1. **Is growth real and durable?** (ARR growth, NRR, logo retention)
2. **Is the unit economics sound?** (LTV:CAC, payback period, gross margin)
3. **Is capital being used efficiently?** (Burn multiple, Rule of 40, cash runway)

If growth is real but unit economics are broken, you're scaling a leak. If unit economics are great but growth has stalled, you're a lifestyle business. The best SaaS companies score well on all three simultaneously.

---

## Tier 1: Revenue & Growth Metrics

### ARR / MRR
- **ARR** = annualized recurring contract value. The single most important top-line number.
- **MRR** = monthly equivalent. Use for operational pacing; ARR for strategic positioning.
- **New ARR** = new logos + expansion from existing. Decompose monthly to track sources.
- **ARR growth rate** benchmarks (venture-stage): >100% (Seed), >80% (Series A), >50% (Series B), >30% (Series C+)
- **CMGR** (compound monthly growth rate): Series A benchmark: 15%+ under $1M ARR, 10%+ over $1M ARR for Series A readiness

### ARR Waterfall (Must track monthly)
```
Starting ARR
+ New Business ARR
+ Expansion ARR (upsell, cross-sell, price increases)
- Contraction ARR (downgrades)
- Churn ARR (cancellations)
= Ending ARR
```
Healthy companies: expansion > churn (net expansion positive). Industry avg expansion share of ARR grew from 28.8% (2020) to 32.3% (2023).

---

## Tier 2: Retention Metrics (Most predictive of long-term value)

### Net Revenue Retention (NRR)
**Formula:** (Starting MRR cohort + Expansion - Contraction - Churn) / Starting MRR
**What it means:** Can you grow revenue without adding a single new customer?
- <100%: business is leaking revenue even with perfect sales
- 100-110%: solid, customers are staying and spending more
- 110-120%: great, a compounding growth engine
- 120%+: elite (Snowflake, Datadog territory)

**YourCompany context:** Pull trailing 12-month NRR from the cohort query and compare against your segment benchmark. Below 100% means existing customers contracted or churned more than they expanded, requiring new logo growth just to maintain ARR.

**Benchmarks by segment:**
- Enterprise (ACV >$25K): >120% NRR expected
- Mid-market (ACV $5-25K): >110% NRR
- SMB (ACV <$5K): >90% NRR (acceptable due to naturally higher churn)

### Gross Revenue Retention (GRR)
**Formula:** SUM(MIN(ending_mrr, starting_mrr)) / starting_mrr (no expansion credit)
**What it measures:** Floor of your retention. How much of the original cohort dollar stays, ignoring growth.
- >90%: excellent
- >80%: good
- <80%: warning sign

**YourCompany context:** Pull live GRR from the cohort query. Below 80% signals significant logo or revenue leakage independent of expansion and should be the first retention issue to fix.

### Logo Retention
% of customers who were active at start that are still active at end.
- Enterprise: 90-95%
- Mid-market: 85-90%
- SMB: 70-80% (but track dollar-weighted too)

**YourCompany context:** Pull live logo retention by segment and evaluate against the ranges above alongside dollar-weighted retention.

### Cohort Analysis (The Real Diagnostic)
Don't just look at blended metrics. Segment cohorts by:
- **Acquisition year** - are newer cohorts retaining better? (product maturity signal)
- **Customer segment** - enterprise vs SMB retention divergence
- **Channel** - do organic customers retain better than paid?
- **ACV tier** - higher-paying customers almost always retain better

SQL pattern for installations using Metabase and `FCT_REVENUE`:
```sql
-- Cohort by starting MRR tier
WHERE FIRST_MRR > 417  -- >$5K ACV (enterprise-ish)
```

---

## Tier 3: Unit Economics

### Customer Acquisition Cost (CAC)
**Formula:** Total S&M spend (salaries + commissions + tools + ads) / New customers acquired
- Fully-loaded CAC includes all S&M headcount, not just ad spend
- Separate blended CAC from channel-specific CAC (organic has near-zero CAC; paid much higher)

### Lifetime Value (LTV)
**Formula:** (ARPU × Gross Margin) / Churn Rate
- If monthly gross churn = 2%, avg lifetime = 50 months
- If ARPU = $400/mo and gross margin = 80%: LTV = ($400 × 0.80) / 0.02 = $16,000

### LTV:CAC Ratio
- <1:1: destroying value with every customer
- 1-3:1: marginal, reinvestment difficult
- 3-5:1: healthy, venture-scale growth possible
- >5:1: either underinvesting in growth or pricing power is exceptional
- >10:1: definitely underinvesting in S&M

### CAC Payback Period
**Formula:** CAC / (Monthly ARPU × Gross Margin)
**Benchmarks:**
- B2C: 4-6 months
- SMB SaaS: 6-12 months
- Mid-market SaaS: 12-18 months
- Enterprise SaaS: 18-24 months
- Shorter = faster reinvestment loop, less capital needed

### Magic Number (Sales Efficiency)
**Formula:** (ARR change last quarter × 4) / S&M spend prior quarter
- <0.5: inefficient, S&M not converting
- 0.5-1.0: acceptable
- >1.0: efficient, lean into S&M spend
- >1.5: fire away, high-efficiency growth engine

---

## Tier 4: Efficiency & Capital Metrics

### Rule of 40
**Formula:** Revenue Growth Rate (%) + Free Cash Flow Margin (%)
- <40: burning capital without enough growth to justify it
- 40+: balanced (acceptable to investors)
- 60+: excellent
- >80: elite (best-in-class public SaaS)

**Valuation impact:** Companies consistently >40% trade at 10.7x+ revenue multiples. Companies <40% trade at 4-6x.

### Burn Multiple (Craft Ventures)
**Formula:** Net Burn / Net New ARR
**What it means:** How many dollars burned per dollar of new ARR?
- <1: exceptional (generating more ARR than you burn)
- 1-1.5: great
- 1.5-2: good
- 2-3: concerning
- >3: dangerous, reset required

**YourCompany context:** Pull monthly burn, cash balance, and runway from the finance cache and pair with monthly net new ARR to compute burn multiple and weigh efficiency vs growth.

### Gross Margin
**Formula:** (Revenue - COGS) / Revenue
- COGS for SaaS: hosting/infra, customer success (debate), support, payment processing
- Infrastructure-only gross margin: 70-80% typical
- Including CS: 60-75%
- >80%: excellent software business

**YourCompany context:** Pull both CS-inclusive and infra-only gross margins from the P&L and benchmark against the thresholds above.

---

## Tier 5: Operational Metrics

### Customer Health Metrics
- DAU/MAU ratio (engagement depth)
- Feature adoption breadth
- Support ticket velocity
- Time-to-value (days from signup to first key action)

### Sales Efficiency
- Win rate by segment
- Sales cycle length
- Average deal size trends (ACV compression = warning sign)
- Pipeline coverage ratio (3-4x target ARR in qualified pipeline)

### Expansion Revenue Levers
- Net dollar expansion from upsells (seat expansion, tier upgrades)
- Cross-sell attach rate
- Price increase cadence (annual pricing power = NRR lift)

---

## YourCompany-Specific Data Sources

| Source | What to Pull | How |
|--------|-------------|-----|
| Metabase FCT_REVENUE | NRR, GRR, cohort analysis | Native SQL via API (see YourCompany Financial Metrics.md) |
| Metabase card <CARD_ID> | Customer count + ARR by plan | execute_dashboard_card |
| Master P&L (Drive) | Revenue, COGS, gross margin, burn | google-drive-api skill |
| Burn Sheet (Drive) | Cash position, monthly burn | google-drive-api skill |
| QBO | Vendor spend, expense categories | quickbooks-api skill |
| ChartMogul API | MRR movement (new biz/expansion/contraction/churn/reactivation), real-time MRR/ARR/ARPA/LTV, customer-level subscription history | chartmogul-api skill |

If using Metabase and Drive, look for card references and file IDs in `Atlas/Reference/YourCompany Financial Metrics.md`.

---

## Diagnostic Framework: Analyzing YourCompany

### The Core Tension
Synthesize YourCompany's live financial profile across four core tensions:
- Gross margins (CS-inclusive and infra-only): evaluate core product economics
- NRR and GRR: identify whether revenue retention is compounding or leaking
- Monthly burn and runway: assess capital efficiency and cash constraint
- Customer count and average ACV: assess segment concentration and deal size

### Key Analytical Questions to Always Ask
1. **Enterprise vs SMB split of retention**: often two distinct businesses; check whether enterprise cohorts retain above 110%
2. **Expansion revenue trend**: is any cohort expanding? Price increases possible?
3. **Churn reasons by segment**: product-market fit vs pricing vs competitive loss
4. **New logo velocity**: how much of monthly burn is S&M, and what is the resulting CAC?
5. **Path to NRR >100%**: requires either less churn or more expansion. Which lever is larger?

### Investor Lens: What the Numbers Say
When NRR is below 100%, calculate the annual churn hole: (100% - NRR) x ARR is the new ARR needed each year just to stay flat (e.g., at 90% NRR on $5M ARR, $500K in new ARR is required just to offset churn). That is the baseline, not growth.

Frame strategic priorities around the biggest retention lever: moving upmarket if enterprise cohorts retain better, increasing expansion revenue (pricing, upsells), or reducing churn (onboarding, product stickiness).

---

## Key Resources (for further depth)

- [SaaS Metrics That Matter](https://sacks.substack.com/p/the-saas-metrics-that-matter): canonical operator framework
- [SaaSGrid](https://www.saasgrid.com/): free benchmarking tool by Craft Ventures
- [ChartMogul SaaS Metrics Cheat Sheet](https://chartmogul.com/resources/saas-metrics-cheat-sheet/)
- [Benchmarkit 2025 SaaS Performance Metrics](https://www.benchmarkit.ai/2025benchmarks): industry benchmarks
- [Wall Street Prep NRR Guide](https://www.wallstreetprep.com/knowledge/net-revenue-retention-nrr/)
- [Breaking Into Wall Street SaaS Metrics](https://breakingintowallstreet.com/kb/venture-capital/saas-metrics/): with Excel models
- [The SaaS CFO Rule of 40](https://www.thesaascfo.com/rule-of-40-saas/)
- [Updata Partners SaaS Metrics Framework](https://updata.com/insight/saas-metrics-framework/)
- [Burn Multiple explainer](https://growthequityinterviewguide.com/growth-equity/saas-metrics/burn-multiple)
- [McKinsey Rule of 40](https://www.mckinsey.com/industries/technology-media-and-telecommunications/our-insights/saas-and-the-rule-of-40-keys-to-the-critical-value-creation-metric)

[[Work]]
