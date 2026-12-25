# Editorial (site-b, shared)

These rules govern new posts, refreshes, products and alternatives. Read the current brand voice brief for context; the decisions here govern content structure and evidence.

## Reader and original value

Each brief identifies a buyer, their concrete task, the relevant manual/sample/template or YourCompany/YourProduct use case, the existing coverage decision (refresh, consolidate, new, or leave alone), and an original contribution. Useful contributions include an editable procedure, a worked example, a readable process diagram, an annotated template, a decision scorecard, or a comparison supported by observations. Deliver the promised asset on the page or through a verified working download. Do not promise a template and deliver only advice to create one.

Match headings and length to the reader's task. A definition belongs first only when it answers the intent. There is no minimum word count, H2 count, contraction percentage, FAQ count, or per-tool image quota. Answer the main question early in natural language. Do not force awkward exact-match keywords. Use clear paragraphs, descriptive headings and second-person practical prose. No filler openings or public SEO/schema implementation commentary.

Retain useful original examples and relevant product widgets on refresh. Manual codes must remain accurate. Add a contextual next step to the relevant sample, manual or software use case; distinguish manual sales from software referrals in the brief and measurement. No fabricated discount or newsletter funnel.

## Author byline and schema

Bylines and reviewer credits must reflect actual contribution. Record the author identity, verified WordPress user ID, contribution and supporting evidence in the working manifest. Preserve an existing author's attribution on refresh unless a verified change is warranted; do not automatically reassign posts to a default author. Use a named author only when their contribution supports the attribution. Never claim a person's review without evidence. A real editorial organization can be the author if that is the verified attribution; do not invent a person or imply firsthand testing.

Use Article author markup consistent with the visible byline and verified profile. Inspect the theme's existing graph before adding schema to avoid conflicting duplicate Articles. Keep `url`, `mainEntityOfPage` and page identity tied to the canonical URL. Save in-body JSON-LD inside `<!-- wp:html --><script type="application/ld+json">...</script><!-- /wp:html -->` via direct WP REST and re-fetch to verify survival and parsing. Do not print JSON as visible body text. Escape JSON correctly and verify the saved version; Kses has stripped escapes on some save paths.

## Real publication and update dates

New content receives its actual first-publication timestamp. Refreshes preserve the original `date` and `date_gmt`; record the real substantive update in the visible updated date and `dateModified`. A typo, metadata-only fix or image swap does not justify claiming a substantive editorial refresh. Never randomize or cosmetically backdate either timestamp. Use timezone-correct values and verify live dates, WordPress metadata and schema agree.

## FAQs and answer extraction

FAQs are optional. Add only useful unresolved questions, with direct standalone answers and supporting citations where needed. Do not repeat the article simply to reach a quota. If FAQPage schema is used, its questions and answers must match visible content, and there must be no competing duplicate FAQ graph. Schema is not a guarantee of rich results or AI citations. QuickBooks instructions follow the same evidence rules, with steps and real screenshots when useful.

## Claim-level evidence

The number of factual claims determines the number of sources. Maintain a ledger with each material verifiable claim, exact source URL, source title, supporting observation or passage, retrieval date, and qualification/limitation. A reachable domain or one external link is insufficient proof. Put the citation near the supported claim. Verify current product capabilities, pricing structure and limitations against official documentation during the run; label hands-on observations separately from vendor claims. For statistics use the underlying research, sample and date; for regulation cite the applicable regulator and jurisdiction. If evidence is missing, remove or qualify the claim instead of filling a citation quota.

Primary source starting points include iso.org/ansi.org/nist.gov for standards; irs.gov/dol.gov/osha.gov/sec.gov for applicable regulation; and each vendor's official documentation for features. Domain reputation alone does not establish support. Do not exempt vendor tutorials from fact checking.

## Useful images and internal links

Use readable diagrams, actual annotated templates and verified screenshots for instructional content. A generated photograph is optional supporting illustration, never evidence of real product UI, a customer, an author or hands-on testing. Never fabricate a software interface and present it as a screenshot. Preserve an older asset if it remains accurate, useful and legible; age or compressed file size alone is not a reason to replace it. Follow `blog-refresh/reference/image-system.md` for upload and rendering mechanics.

Link where the destination helps complete the task. Verify final internal destinations return 200 without redirecting, use descriptive natural anchors, and include relevant manuals/samples as appropriate. Preserve useful links. Do not add irrelevant links to meet a count.

## Canonical publishing contract

Before a new publish, derive the final URL from WordPress's actual permalink after taxonomy assignment. After publish or any URL/SEO repair, fetch the bare final URL without a cache-busting parameter. Require a 200 response with no redirect; a single self-referencing canonical; indexable robots directives; page/schema URL identity equal to that URL; and a matching sitemap entry and internal link targets. A canonical that redirects back to the page fails. Confirm sitemap inclusion after cache refresh; if unavailable, mark the check unresolved and repair rather than report complete. Existing published pages stay live during repair. Never change an existing slug/category merely to match a guessed canonical. Inspect Google-selected canonical separately when GSC URL inspection is available.

## Outcomes and next selection

Record baseline, intervention date, query intent and primary conversion before publishing or refreshing. Review at 28, 56 and 90 days using comparable age and seasonality cohorts. Report GSC impressions/clicks/query positions and index state, GA4 organic engagement and configured conversions, Ahrefs estimated traffic/rankings, and available AI referrals/citations separately. Missing data is unavailable, not zero. Do not call an Ahrefs estimate measured visits, or generic referral visits verified AI citations.

Weekly evaluation assigns expand, refresh, consolidate or leave alone with supporting evidence. Outlier status requires commercially relevant intent, at least 100 GSC clicks in a complete 28-day window, at least 10 comparable pages at similar age, and at least twice that cohort's median clicks. This is a research signal, not a causal claim or reason to clone headings. With insufficient data, no outlier boost. Prioritize actionable indexing defects, demonstrable relevant losses, near-winning relevant queries and conversion opportunity over page age or price alone.

## Editorial completion gate

Confirm the task is answered, promised assets work, claims are supported, byline/dates are truthful, any schema matches visible content, and desktop/mobile content and visuals are legible. Required checks cannot pass because they were skipped; a not-applicable result needs a specific reason. Keep unresolved issues in the repair queue. Record the full baseline and evidence paths in the manifest.

Related: `blog-refresh/reference/refresh-envelope.md`, `blog-refresh/reference/wordpress-draft-ops.md`, `blog-refresh/reference/tool-and-link-refresh.md`.
