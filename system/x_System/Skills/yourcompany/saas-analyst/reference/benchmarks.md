# SaaS Benchmarks Reference

Detailed benchmark tables from authoritative sources. The main SKILL.md contains inline benchmarks for quick reference; this file has the full per-source data for deeper analysis.

Last updated: 2026-02-27

---

## NRR Benchmarks by Segment

| Source | Segment | Median | Good | Great | Elite |
|--------|---------|--------|------|-------|-------|
| ChartMogul 2024 | All SaaS | 100% | 105% | 110% | 120%+ |
| ChartMogul 2024 | SMB (<$5K ACV) | 90-95% | 95% | 100% | 110% |
| ChartMogul 2024 | Mid-market ($5-25K) | 100-105% | 110% | 115% | 120% |
| ChartMogul 2024 | Enterprise (>$25K) | 110-115% | 115% | 120% | 130%+ |
| Bessemer 2024 | All cloud | 110% | 115% | 120% | 130%+ |
| OpenView 2024 | $1-10M ARR | 100% | 105% | 110% | 120% |
| OpenView 2024 | $10-50M ARR | 105% | 110% | 115% | 125% |
| Scale VP | All SaaS | 100% | 110% | 120% | 130%+ |

**Benchmark note:** Compare your NRR against your primary ACV segment median above, and break out SMB vs. enterprise cohorts separately.

---

## GRR Benchmarks

| Source | Segment | Median | Good | Great |
|--------|---------|--------|------|-------|
| ChartMogul 2024 | All SaaS | 85% | 90% | 95% |
| ChartMogul 2024 | SMB | 80% | 85% | 90% |
| ChartMogul 2024 | Enterprise | 90% | 93% | 95%+ |
| Bessemer 2024 | Cloud (IPO-ready) | 90% | 93% | 95% |
| First Round | All | 85% | 90% | 95% |

**Benchmark note:** GRR below the SMB median (80%) signals meaningful revenue leakage before any expansion and should be treated as a core retention priority.

---

## Logo Retention Benchmarks

| Source | Segment | Acceptable | Good | Great |
|--------|---------|------------|------|-------|
| ChartMogul 2024 | SMB monthly | 95-97% | 97%+ | 98%+ |
| ChartMogul 2024 | SMB annual | 70-80% | 80-85% | 85%+ |
| ChartMogul 2024 | Enterprise annual | 85-90% | 90-95% | 95%+ |
| ProfitWell | All SaaS monthly | 95% | 97% | 98.5%+ |

**Benchmark note:** For an SMB-heavy base, annual logo retention in the 70-80% range sits at the low end of acceptable (implying ~2% monthly churn).

---

## Churn Rate Benchmarks

| Source | Metric | SMB | Mid-market | Enterprise |
|--------|--------|-----|------------|------------|
| ProfitWell | Monthly logo churn | 3-7% | 1-3% | 0.5-1% |
| ProfitWell | Annual logo churn | 30-50% | 10-25% | 5-10% |
| ChartMogul | Monthly revenue churn | 3-5% | 1-2% | 0.5-1% |
| Bessemer | Annual revenue churn (IPO) | - | <10% | <5% |

**ProfitWell distinction (voluntary vs involuntary):**
- Voluntary: customer decides to leave (product-market fit, competition, budget)
- Involuntary: failed payment, expired card, billing error
- ProfitWell data: involuntary churn is 20-40% of total churn for SMB SaaS
- Fix: dunning sequences, card updaters, grace periods can recover 30-50% of involuntary churn

---

## Growth Rate Benchmarks

| Source | Stage | Exceptional | Good | Acceptable |
|--------|-------|-------------|------|------------|
| Sacks/Craft | Seed (<$1M ARR) | >300% | >200% | >100% |
| Sacks/Craft | Series A ($1-5M) | >150% | >100% | >80% |
| Sacks/Craft | Series B ($5-20M) | >100% | >60% | >40% |
| Sacks/Craft | Series C+ (>$20M) | >60% | >40% | >30% |
| Bessemer | $5-20M ARR | >80% | >50% | >30% |
| a16z | T2D3 framework | 3x, 3x, 2x, 2x, 2x | - | - |

**T2D3 (a16z):** Triple revenue twice, then double three times. From $2M ARR: $6M, $18M, $36M, $72M, $144M over 5 years.

**CMGR (Sacks):** Compound monthly growth rate. 15%+ under $1M ARR, 10%+ over $1M for Series A readiness.

---

## Unit Economics Benchmarks

### LTV:CAC Ratio

| Source | Poor | Acceptable | Good | Great | Over-indexed |
|--------|------|------------|------|-------|--------------|
| Sacks/Craft | <1x | 1-3x | 3-5x | 5-8x | >10x |
| Bessemer | <3x | 3x | 4-5x | 5-8x | >8x |
| a16z | <1x | 1-3x | 3-5x | 5x+ | - |

**Benchmark note:** An LTV:CAC ratio above 10x often indicates underinvesting in sales and marketing relative to growth potential.

### CAC Payback (months)

| Source | B2C | SMB | Mid-market | Enterprise |
|--------|-----|-----|------------|------------|
| Sacks/Craft | - | 6-12 | 12-18 | 18-24 |
| Bessemer | - | <12 | 12-18 | 18-24 |
| OpenView | - | 9-12 | 15-18 | 18-24 |

### Magic Number (Sales Efficiency)

| Source | Inefficient | Acceptable | Efficient | Fire Away |
|--------|-------------|------------|-----------|-----------|
| Sacks/Craft | <0.5 | 0.5-0.75 | 0.75-1.0 | >1.0 |
| Scale VP | <0.5 | 0.5-0.75 | 0.75-1.5 | >1.5 |

---

## Efficiency Benchmarks

### Rule of 40

| Source | Poor | Acceptable | Good | Great | Elite |
|--------|------|------------|------|-------|-------|
| McKinsey | <20 | 20-30 | 30-40 | 40-60 | >60 |
| Bessemer | <20 | 20-30 | 30-40 | 40-55 | >55 |
| Sacks/Craft | <20 | 20-30 | 30-40 | 40-60 | >80 |

**Valuation impact (McKinsey):** >40% trades at 10.7x+ revenue. <40% trades at 4-6x.

### Burn Multiple (Sacks/Craft)

| Rating | Multiple (Net Burn / Net New ARR) |
|--------|-----------------------------------|
| Exceptional | <1x |
| Great | 1-1.5x |
| Good | 1.5-2x |
| Concerning | 2-3x |
| Dangerous | >3x |

**Bessemer Efficiency Score** = inverse of burn multiple (Net New ARR / Net Burn). >1 is exceptional.

### Gross Margin

| Source | Poor | Acceptable | Good | Great |
|--------|------|------------|------|-------|
| Bessemer | <60% | 60-70% | 70-80% | >80% |
| a16z | <50% | 60-70% | 70-80% | >80% |
| Scale VP | <65% | 65-75% | 75-85% | >85% |

**Benchmark note:** Track both CS-inclusive and infrastructure-only gross margin; clearing 80% CS-inclusive places a SaaS business in the "great" tier.

---

## SaaS Quick Ratio (Social Capital)

**Formula:** (New MRR + Expansion MRR) / (Contraction MRR + Churned MRR)

| Rating | Quick Ratio |
|--------|-------------|
| Dangerous | <1 |
| Unhealthy | 1-2 |
| Healthy | 2-4 |
| Excellent | >4 |

Measures growth efficiency: how much new/expansion revenue you generate for every dollar lost.

---

## Expansion Revenue Benchmarks

| Source | Metric | Good | Great |
|--------|--------|------|-------|
| ChartMogul 2024 | Expansion as % of new ARR | 25-30% | >35% |
| OpenView | Expansion revenue share | 20-30% | >30% |
| Point Nine | Net expansion rate | >110% | >120% |

**Key insight (all sources):** The best-performing SaaS companies derive 30-40% of new ARR from expansion. Price increases, usage-based pricing, and land-and-expand motions are the primary drivers.

---

## Benchmark Sources

| Source | Focus | URL |
|--------|-------|-----|
| ChartMogul SaaS Benchmarks | Comprehensive per-segment benchmarks | chartmogul.com/resources/saas-metrics-cheat-sheet |
| ProfitWell/Paddle | Churn science, pricing, voluntary vs involuntary | profitwell.com (now paddle.com/resources) |
| Craft Ventures | Operator metrics, burn multiple, SaaSGrid | sacks.substack.com, saasgrid.com |
| Bessemer Cloud Index | IPO-ready benchmarks, efficiency score | bvp.com/cloud-index |
| a16z | Growth frameworks, T2D3 | a16z.com/growth-metrics |
| OpenView Expansion SaaS | PLG metrics, expansion benchmarks | openviewpartners.com/expansion-saas-benchmarks |
| Scale Venture Partners | SaaS metrics framework | scalevp.com |
| Point Nine Capital | European SaaS benchmarks | medium.com/point-nine-news |
| First Round Capital | Seed/Series A benchmarks | firstround.com |
| McKinsey | Rule of 40, valuation correlation | mckinsey.com (SaaS and the Rule of 40) |
| Tomasz Tunguz (Redpoint) | Simpson's Paradox in NDR, cohort analysis | tomtunguz.com |
