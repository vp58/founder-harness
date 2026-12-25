# Tool and Link Refresh (site-b)

How the link-and-tool-audit specialist agent evaluates the existing post and produces a Research Ledger of changes.

## Inputs

- The live post HTML (from `mcp__bm-wordpress__get_ai_post_draft` raw content)
- The four ledgers (Research, Preservation, Removal, Change) in the working doc

## Outputs (specialist returns)

| Output | Schema |
|---|---|
| Link validation table | Rows: `url`, `anchor_text`, `internal_external`, `http_status`, `verdict`, `replacement_url` |
| Tool currency table | Rows: `tool_name`, `vendor`, `current_state` (active / acquired / shut down), `replacement` |
| External citations to add | List of: `claim`, `source_url`, `source_excerpt`, `checked_at`, and limitation |
| Internal link candidates to add | List of: `target_url`, `anchor_text`, `placement_section`, `why_relevant` |
| Research Ledger rows | One row per evidence-based decision |

## Link validation procedure

For every `<a href="...">` in post_content:

1. Classify as internal (host == site-b.example) or external
2. HEAD request with 15s timeout. Follow redirects up to 5 hops
3. Capture final URL, status code, and any redirect chain
4. Verdict:
   - `live`: HTTP 200 final URL, no major redirect
   - `redirect`: HTTP 200 but final URL != original (note in ledger)
   - `dead`: HTTP 404, 410, or DNS failure
   - `stale`: HTTP 200 but content has clearly moved (parked domain, "site for sale" page, expired affiliate redirect)
   - `slow`: HTTP 200 but > 10s response (note, do not necessarily replace)

For internal links:
- Cross-reference against the Site B Master Content Database sheet (`GOOGLE_FILE_ID`) to confirm the target is still published
- If the linked post has been refreshed since, the link is still valid
- If the linked post is in `refresh_status = skipped` or `none`, leave the link alone

For external links:
- Read the relevant source passage and verify it directly supports the exact factual claim and its qualifications
- If the page has clearly moved or pivoted topics, treat as stale even with HTTP 200

## Replacement rules

| Verdict | Action |
|---|---|
| live, relevant, recent | Preserve |
| redirect, target still topical | Update URL to final redirect target |
| redirect, target moved off-topic | Treat as stale; find replacement or remove |
| dead | Find replacement or remove citation |
| stale | Find replacement or remove citation |

When finding a replacement:
- Prefer the same authority class (a dead .gov link gets replaced by another .gov, not a content-marketing blog)
- Prefer same-topic specificity (a dead BLS unemployment statistic page gets replaced by a current BLS source, not a generic Forbes article)
- If no equivalent replacement exists, refactor the sentence to remove the citation rather than dropping in a weak source

## Tool / product audit

For every named tool, product, or vendor referenced in the post:

1. Verify the company / product still exists
2. Check for major events: acquisition (App Annie -> data.ai), rebrand, shutdown, major version change
3. If acquired, note in Research Ledger; replace product name with current name only if the original article's point doesn't require the historical name
4. If shut down, replace with current-market alternative or refactor the sentence
5. Re-verify all material pricing and feature claims during the run against official current documentation

Example Research Ledger row:

> Tool reference: "Sensor Tower". Current state: acquired data.ai in 2024, ASO market consolidated. Action: in the body sentence referencing the ASO market, replace "Sensor Tower and data.ai compete" with "Sensor Tower (which acquired data.ai in 2024) is the consolidated ASO platform leader." Source: TechCrunch acquisition announcement, [link].

## Claim-level citations

Follow shared editorial and the content evidence contract. Surface exact primary source URLs and supporting passages for material factual claims, with retrieval dates and qualifications. No citation minimum or maximum. A credible domain and a working link are not proof. Qualify or remove unsupported claims. Place support near the claim, including in introductions or FAQs when needed. Qualitative advice should explain its reasoning without an artificial citation quota.

## Internal linking targets

Use live inventory to find relevant content and product/sample destinations.

### Refresh policy for internal links

| Action | When |
|---|---|
| Preserve existing internal link | Target still published, target still topical, anchor text still works |
| Update internal link URL | Target slug has changed and the new destination is verified |
| Replace internal link | Target dead or pivoted topic; find nearest topical match in the same category |
| Add new internal link | The refreshed content creates a natural opportunity (max 4 added per refresh) |
| Remove internal link | Target dead with no replacement, and removing improves the sentence (max 2 removed per refresh) |

### Finding internal targets

Use the Site B Master Content Database sheet (`GOOGLE_FILE_ID`, tab "Blog Posts"):

1. Filter by category overlap with the current post (the categories column has comma-separated slugs)
2. Filter `refresh_status` NOT IN ("skipped", "none") - don't link to posts marked never-refresh
3. Filter `status == "publish"`
4. Sort by topical similarity (use the slug or title; the specialist agent makes a heuristic call)

If the picker lacks related-content suggestions, use the topical similarity procedure above.

## QuickBooks Lane considerations

For `LANE: quickbooks` posts:
- Verify material factual claims against current official Intuit documentation
- The relevant external link is to Intuit / QuickBooks documentation when applicable; cite the canonical Intuit help URL, not third-party blog posts
- Internal links should point to related tutorials and product pages on the same site, not to general business policy content
- Tool/product audit focuses on the QuickBooks product itself: version (Online vs Desktop), UI changes, deprecated features

## Research Ledger schema

In the working doc:

```
## Research Ledger

| element | original | finding | action | source |
|---|---|---|---|---|
| outbound link "ISO standards" | https://example.com/iso-standards | HTTP 404 | replace | https://www.iso.org/standards.html |
| tool reference "App Annie" | "App Annie tracks app store data" | acquired by data.ai 2021, then Sensor Tower acquired data.ai 2024 | update to "Sensor Tower (which acquired App Annie via data.ai)" | https://techcrunch.com/<source> |
| external citation candidate | n/a | SBA small business statistics page is the authoritative source for "X% of businesses" claim in section 3 | add citation | https://www.sba.gov/advocacy/data/small-business-statistics |
| internal link "purchase order template" | /save-time-writing-procedures/purchase-order-procedure.html | HTTP 200, topically aligned | preserve | n/a |
| internal link "compliance checklist" | /simplify-compliance/compliance-checklist.html | HTTP 200, but linked from this post 3 times already | remove 2 of 3 | n/a |
```

Every row in this ledger maps to a concrete edit in the Change Ledger and a citation in the published refresh.

## Operational checklist

Before declaring the link-and-tool audit complete:

- [ ] every outbound link validated and verdict recorded
- [ ] every internal link validated and verdict recorded
- [ ] every named tool / vendor checked for current state
- [ ] Every material factual claim has supporting source evidence or is qualified/removed
- [ ] 0-4 new internal link candidates surfaced
- [ ] dead links identified with replacements OR refactor-and-remove plans
- [ ] mid-article product card (if present in original) flagged for removal

## Related

- Master content database: the Google Sheet configured as `GOOGLE_FILE_ID`
- Editorial pass: `site-b/blog-refresh/reference/editorial-refresh.md`
- WordPress draft ops: `site-b/blog-refresh/reference/wordpress-draft-ops.md`
- Image system: `site-b/blog-refresh/reference/image-system.md`
