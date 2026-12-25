# BOFU Research Pre-Step

Use this before drafting any BOFU hub or child page.

## Purpose

Turn BOFU page planning into a research-backed brief instead of a guessed keyword and copy exercise.

This pass is mandatory for:

- the hub term
- every child-page term
- every refresh candidate
- every net-new candidate

## Required Sources

### 1. Ahrefs keyword discovery

Minimum Ahrefs pass for each target:

- `keywords-explorer-overview`
- `keywords-explorer-matching-terms`
- `keywords-explorer-related-terms`
- `keywords-explorer-search-suggestions`

Use `keywords-explorer-volume-history` when trend or seasonality matters.

Capture:

- primary keyword
- 5 to 15 close variants
- commercial modifiers
- role, team, industry, or workflow modifiers
- adjacent problem keywords
- volume
- keyword difficulty
- traffic potential
- CPC
- parent topic
- intent mix
- trend notes

### 2. SERP shape and zero-click review

For each target, inspect the live SERP pattern and note:

- top ranking archetypes
- whether the SERP is category-led, comparison-led, workflow-led, or mixed
- whether AI Overviews appear
- whether listicles, directories, review sites, Reddit, YouTube, or vendors dominate
- whether the result set suggests one page or multiple pages in the cluster

### 3. Existing YourCompany overlap

Check whether YourCompany already has:

- a live BOFU page
- a demand page
- a blog post
- a template page
- a support or educational page

Decide:

- refresh
- net-new
- merge candidate
- blocked by cannibalization

### 4. Google Search Console

First, for every net-new hub or child target keyword, run the shared cannibalization check (one read-only call that returns the refresh / net-new / blocked-by-cannibalization decision):

```
python3 x_System/Scripts/seo_gsc_cannibalization.py --site company.example --keyword "<target keyword>" --json
```

`refresh <url>` (exit 1) means an existing YourCompany URL already earns impressions or clicks for that query or a close variant over 90 days: classify the target as refresh (or merge candidate when it reports several pages splitting the query), not net-new. `new page OK` (exit 0) allows net-new. `unavailable` (exit 3) is recorded as a quality downgrade in the research note, never as checked.

When a related YourCompany URL exists and access is available, pull GSC for the nearest matching page or page set.

Look for:

- top queries by clicks
- top queries by impressions
- high-impression low-CTR queries
- striking-distance terms
- terms going to the wrong page
- device or country splits if they matter

Convert this into:

- protect
- strengthen
- ignore

### 5. Google Analytics or GA4

When a related YourCompany URL exists and access is available, pull organic landing-page performance for the nearest matching page or page set.

Capture what is available:

- organic sessions
- engagement quality
- signup starts
- signup completions
- contact-sales or demo-click behavior
- relative performance versus similar adjacent pages

Use this to decide whether the cluster should refresh an existing URL, support it, or create a net-new page.

### 6. Competitor gap and adjacent demand

Review the top competitors and cited pages for the target.

Capture:

- which competitors lead
- which page formats win
- which subtopics they cover that YourCompany does not
- where YourCompany already has a weak but salvageable page

### 7. GEO and AI citation signal

Use available GEO tooling, such as Ahrefs Brand Radar, when possible.

Capture a lightweight note:

- whether the topic shows AI citation activity
- which domains or pages get cited
- whether vendor pages, review sites, or community pages dominate
- what would make the YourCompany page easier to cite

## Required Per-Page Brief Output

Record this for the hub and for every child page:

- primary keyword
- close variants
- tangential or long-tail targets to weave in naturally
- traffic potential
- keyword difficulty
- parent topic
- intent
- refresh vs net-new verdict
- existing YourCompany URL match
- GSC protect, strengthen, ignore summary
- GA or GA4 baseline summary
- top SERP archetypes
- AI Overview or zero-click risk
- competitor gap note
- GEO note
- proof modules likely needed
- internal-link source candidates

## Copy Design Rules From Research

The research pass should change the page design, not just the keyword list.

Use it to decide:

- how directly the intro answers the main query
- which subheads map to fan-out subquestions
- whether the page needs a comparison table
- which FAQs are worth including
- which terms need explicit definitions
- which claims need visible evidence

Do not force every discovered term into the copy. Prioritize the terms that support the page's actual commercial intent and SERP shape.

## Fallback Logic

### Ahrefs Fallback

Try Ahrefs access in this order:

1. **MCP tools** (preferred): `keywords-explorer-overview`, `keywords-explorer-matching-terms`, etc.
2. **Direct API script** (fallback): `python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/ahrefs_keyword_lookup.py <endpoint> "<keyword>"`. Endpoints: `overview`, `matching-terms`, `related-terms`, `search-suggestions`, `volume-history`. This shells through the shared `ahrefs_client.py`, which now does a TWO-ACCOUNT fallback. It supports two separate workspace/quota pools: a primary Keychain `ahrefs-api-key` and an optional fallback Keychain `ahrefs-api-key-2` on a separate workspace. On an over-cap or rate-limit error (HTTP 403/429 quota) on the primary, the client FAILS OVER ONCE to the fallback account. Because the fallback is a DIFFERENT workspace, this does NOT double-pay the primary's exhausted pool (that old single-workspace double-pay bug is gone). A quota error on the fallback too is terminal (both accounts exhausted) and the gate is genuinely blocked until a workspace reset. Note: if your `@ahrefs/mcp` server is configured with the same key as `ahrefs-api-key`, it shares that workspace quota and does not provide extra quota. Verify key fingerprints if quota usage looks unexpected so you do not assume MCP and CLI calls draw from separate pools. Avoid hardcoding API keys in local MCP config files; store credentials in Keychain instead. Disable the fallback with `AHREFS_NO_FALLBACK=1` if you ever need strict single-workspace behavior.

If either MCP or the API script returns data, the Ahrefs gate passes. Only if BOTH are unavailable (MCP not configured AND API returns auth failure or units exhausted), stop and report the blocker. Do not draft without keyword research data.

If GSC or GA access is unavailable:

- use the latest relevant vault reports
- note the missing live source explicitly
- mark the research confidence as degraded

If live access and recent vault reports are both unavailable:

- complete Ahrefs, SERP, overlap, and competitor review
- flag the missing first-party performance data as an open gap before drafting
