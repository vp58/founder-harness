---
name: yourcompany-demand-page
description: End-to-end YourCompany demand page creation. WP Gutenberg block draft workflow, AIOSEO FAQ schema, SEO/GEO checklist, internal linking strategy, honest pictures (real captures, labelled illustrations), working document, and publish gate. Self-contained for team and agent use. Triggers on "create demand page", "new demand page", "SEO landing on X", "demand-gen page".
argument-hint: [topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*, mcp__ahrefs__*
deps: [marketing/websites/yourcompany]
version: 1.13
last_updated: 2026-12-22
---

## P0: WordPress Content-Only Scope

Use only explicitly authorized WordPress tools and content permissions. Refer administrative changes to the designated site manager.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Request to the site manager, never an attempt: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Help centre updates on separate installs are out of scope for content credentials; route those requests to the site manager.
- Scope every job up front into "our granted controls" vs "needs the site manager" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Do not use direct REST credentials to route around this policy.

Detail: see the internal WordPress access boundary note.


## Automation Mode

`Mode: auto-publish` is off until the owner has recorded permission for this job. Without that record, stop at the draft and ask. With it, a scheduled run works like this.

- Skip the human approval gates at Step 17 (surface for review) and Step 18 (publish). After all QA gates pass AND the deterministic verifier (`verifier/verify.py`) returns exit 0, publish immediately.
- The hard rule "NEVER publish without explicit human approval" is satisfied only by the owner's recorded permission.
- All QA gates apply with full rigor. If any gate fails, do NOT publish. Output `DEMAND_PAGE_FAILED: <slug> <reason>` and stop.
- The deterministic verifier (`verifier/verify.py`) is a hard gate. Non-zero exit blocks publish even if the agent's self-graded QA passed. The cron wrapper runs the verifier on the draft and publishes only on a pass. A page that is live stays live (rule never-take-page-offline): a problem found after publishing is fixed in the content and reported to `#errors`, never reverted to draft.
- The picture check at Step 10 still runs as written. `qa_and_upload_image.py` enforces it without prompts.
- Slack notifications fire normally but use `post_to_auto_approved_channel.py` instead of an Approve card (the auto-approved helper is on the allowlist for the `#marketing-demand-page` channel and skips the explicit-approval JSON gate).
- Discord `#content` post fires normally.
- After publish, upsert the page into the master YourCompany content spreadsheet:
  - spreadsheet: `https://docs.google.com/spreadsheets/d/<sheet_id>/edit#gid=<gid>`
  - tab: `Demand Pages`
  - if the row exists, update it
  - if the row does not exist, append it
  - verify the write by reading the row back and recording the result in the working document
- Output token at the end of the run, exactly one of:
  - `DEMAND_PAGE_META: {"page_id":"<id>","wp_url":"<wp admin or preview url>","working_doc":"<path>","published_url":"<live url>"}`
  - `DEMAND_PAGE_COMPLETE: <live url>` on success
  - `DEMAND_PAGE_FAILED: <slug> <reason>` on any failure
- Working doc filename MUST include the slug to avoid collisions in same-day parallel runs: `Efforts/Work/Create/demand-page/YYYY-MM-DD <slug>.md`.

When `Mode: auto-publish` is NOT present, the existing human-gate behavior applies unchanged.

Future work: the related-posts ACF cluster field (Topic Cluster) cannot yet be set via the AI Demand Pages REST endpoint. The site manager is shipping an allowlist extension. When that lands, this skill will read the Type column from the sheet, map to the appropriate cluster value, and POST it to the demand-page endpoint as part of the draft-create payload. Until then, the cron stubs the field; the published page falls back to the workflow cluster default.

# YourCompany Demand Page Sub-Skill

Creates SEO-driven demand pages on company.example using the demand.php WordPress template. These are root-URL pages (https://company.example/{slug}/) built around a target keyword. They are NOT blog posts and NOT BOFU comparison pages. The format is a long-form, structured guide built from Gutenberg blocks: paragraphs, headings with anchor IDs, lists, images, and AIOSEO FAQ blocks for FAQPage schema.

This skill is data-grounded. The structural defaults below come from auditing the 30 highest-trafficked demand pages on the site. See PLAYBOOK.md in this folder for the full audit findings.

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

## 2x Outlier Promotion Rule

Inherit the outlier page's archetype and section structure as the starting template for the new page and note the seed page in the working document.

## Before Writing

Read these files before drafting any content:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`

Load these files from Efforts/YourCompany/Marketing/ before drafting any content:

5. yourco-voice.md (writing voice and tone)
6. yourco-positioning.md (product positioning and category)
7. yourco-facts.md (approved facts and proof points)
8. yourco-customer-stories.md (customer proof points; load if relevant)
9. yourco-seo-keywords.md (target keywords by topic)

Also read PLAYBOOK.md in this folder so the structural defaults are loaded into context.

Also load the canonical integration positioning reference:

10. `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md` (how YourCompany describes its integration story; lead with the agentic framework; iPaaS partners stay as supported features further down, never the headline)



The same gate blocks the alternatives video pipeline from grounding on such a page.



Enforcing the check in code prevents formatting drift across refreshes.

## Hard Rules

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
No exceptions. These never change regardless of brand evolution.

```
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, colons, or restructure the sentence instead. Zero exceptions.
NEVER reference: YourCompany founding year, age of company, "since 2013", "over a decade", "13 years".
NEVER publish without explicit human approval (unless running in auto-publish mode; see Automation Mode section above).
NEVER create and publish in one step. Draft first, always.
NEVER modify a published demand page in place while drafting or refreshing.
  If the source page is live, create or use a separate draft cloned from the current live page and keep the live page untouched.
  Only update or publish the live page after the owner explicitly approves the exact live action.
NEVER ship a demand page without AIOSEO FAQ blocks. Minimum 5 FAQ blocks per page.
  Every FAQ block MUST include a unique schemaBlockId in the block comment JSON.
  Without unique IDs, AIOSEO does NOT generate FAQPage JSON-LD and the page loses search-feature eligibility.
  Naming pattern: schemaBlockId="aioseo-faq-{page-slug}-{n}", n=1..5+.
NEVER ship a demand page below the target word count for its archetype.
  Definition: 1,800 to 2,500 words. Listicle: 2,500 to 5,000 words. Comprehensive guide: 2,500 to 4,000 words.
  The audited median across the top 30 demand pages is 2,766 words. Below 1,500 words and the page reads like a stub.
NEVER ship a demand page without anchor IDs on every H2.
  Top performers use a manual TOC at the top (wp:list with #anchor-link items) that points to id="..." attributes on each H2 heading.
  Example: <h2 class="wp-block-heading" id="who-files-form-adv">Who Files Form ADV?</h2>
NEVER use the AI Demand Pages endpoint without explicit Gutenberg block markup.
  Plain HTML paragraphs are auto-wrapped but unreliable. Always serialize as <!-- wp:paragraph -->, <!-- wp:heading -->, <!-- wp:list -->, <!-- wp:image -->, <!-- wp:aioseo/faq -->.
NEVER skip the pre-flight checklist. Every step must be verified before presenting the draft.
NEVER skip the duplicate check. Many demand pages already exist; refresh them rather than create new pages with overlapping intent.
NEVER use upload_media_image MCP for top images or any image over 500KB.
  It silently truncates large payloads. Always use direct WP REST API (requests.post to /wp-json/wp/v2/media).
NEVER publish a picture that passes for something it is not.
  Follow `yourcompany/references/image-system.md`. The owner's product is shown only by real captures. Another company's product is shown only by a real capture the owner may use, with its source, or not at all. A generated picture is only ever a labelled illustration, and never shows a real person, product, screen, customer or place.
NEVER upload a picture without its record. Fields are in `yourcompany/references/image-contracts.md`.
Every demand page has a header picture: a real photo, a real capture, or a labelled illustration set into the owner's template. Use it as `featured_media` and as the first picture in the page, with its caption. Header text is 6 words or fewer.
NEVER group two or more products into a single numbered list item on any listicle or alternatives page. (Cross-property hard rule across all sites this skill drives.)
  One product per entry, always. Each product gets its own numbered heading (its own `## N. <Product>`) and its own copy. Combined entries like "9. Buzz and QM" are a hard failure. If two products are similar, still give them separate consecutive numbered items and renumber cleanly.
NEVER list the incumbent product (the tool named in the page title, the one being replaced) as one of its own alternatives, AND ALWAYS describe the incumbent at the top of the page before the alternatives. (Cross-property hard rule, all sites this skill drives.)
  On an "{X} alternatives" page, {X} is the incumbent, not a numbered alternative. Two enforced parts:
  (a) NOT AN ALTERNATIVE: {X} must NOT appear as a numbered/named deep-dive entry, as a row in the at-a-glance comparison table, as a "Choose {X} when..." selection bullet, in the intro "tools we cover" enumeration, or in any ItemList/comparison JSON-LD. A FAQ that discusses the incumbent as the benchmark (e.g. "Is {X} still worth considering?") is fine; a list/table/JSON-LD entry that ranks it against itself is a hard failure.
  (b) DESCRIBED AT TOP: the page must open with a clearly labeled incumbent section (heading "What is {X}?" or "The incumbent: {X}", with a matching table-of-contents anchor) placed BEFORE the alternatives at-a-glance table and deep dives. It explains what {X} is and frames it as the baseline every alternative is measured against. The reader must understand the core tool before seeing its alternatives.


NEVER put in-body JSON-LD on any WordPress property without a `<script type="application/ld+json">` wrapper, and NEVER trust that the wrapper survived the save. (Cross-property hard rule, all sites this skill drives.)
  In-body structured data on WordPress must be exactly `<!-- wp:html --><script type="application/ld+json">{...}</script><!-- /wp:html -->`. Bare JSON in a wp:html block renders as visible text and wptexturize curls its quotes, which both leaks it into the article body and corrupts the schema. Kses can also STRIP the script tag on save depending on the write path: verified that one MCP page update path strips `<script>` from pages, while direct WP REST with an authenticated app password preserves it. So after EVERY save that carries in-body JSON-LD, you MUST (a) re-fetch the stored content (`context=edit`) and confirm the script tag survived, and (b) fetch the LIVE URL and confirm the JSON-LD extracts and json-parses from a script tag AND that no `@context` text renders visibly in the body (grep the rendered HTML for `{&#8220;@context` and `@context` outside script tags). A page showing schema JSON as visible text is a hard publish failure.
If you use a team announcement channel (such as Slack), NEVER publish a demand page without posting a publish announcement to your configured channel: an Approve card in interactive runs, or `post_to_auto_approved_channel.py` if the owner has turned on auto-publish.
  The publish event must be observable in your configured marketing or publishing channel (if you use one), not buried in the working doc.
  MCP Slack tools (`slack_send_message`, `slack_send_message_draft`) are BANNED for this send per `comms/slack` and the parent comms policy. (Applies to non-Grok agents; if you run Grok Bot agents, send via the Slack MCP connector directly per the `Slack Send Routing (by agent) #rule #slack #p0` rule in CLAUDE.md.)
  Required message fields: title (linked to live URL via `<https://...|title>` mrkdwn), target keyword, word count, H2 count, FAQ block count, working doc path, any SEO/GEO checklist flags. Do not include a separate hero image URL in the root post. Let the live page URL unfurl carry the hero preview so Slack only shows one visual preview. Slack auto-encodes `&` to `&amp;` in URLs, which trips the post-send integrity check; pre-encode `&amp;` in any query-string URLs and avoid em dashes.
NEVER choose a picture before writing its row in the working document: slot, section, kind, what the reader needs to see, source, caption.
NEVER upload a picture outside `scripts/qa_and_upload_image.py` or `scripts/upload_blog_hero.py`. Both check the record first, and there is no override. A failed check means take a real capture, label the illustration, or publish without the picture.
If you embed a templates iframe on your site, set its height to 600 (or the standard height configured for your theme).
  This is the YourCompany-wide iframe standard, verified across 325 occurrences. See Iframe Embeds section.
NEVER use the SEO title field if you are happy with the post title.
  80% of audited demand pages leave seo.title as "#post_title" because the demand.php template fills it from post_title at render. Only override when the SEO title needs to differ from the page title.
NEVER keep a picture only because it was already there. Look at each one: is it honest, current, readable and useful in that section?
NEVER ship an illustration with an extra, floating or impossible hand, arm or object. Look at it at full size.
NEVER hold a page back for want of a picture. When no honest picture exists for a slot, leave the slot empty and say so in the working document.
NEVER assert a material factual claim about any tool, product, or company on the page without a recorded PRIMARY-SOURCE URL. Material claims are: pricing (numbers, plan names, billing model), named features and product/engine/version names, integration or connector counts, founding/funding/company facts, ratings (G2/Capterra). Every such claim MUST appear as a row in the Competitor Fact Table (see Fact-Research and Verification Gate section) with a source_url that you actually fetched this run. The source must be PRIMARY: the tool's own website or docs for product/pricing/feature/integration facts, G2 or Capterra for ratings, the official press release or the company's own announcement for funding/launch facts. A model recollection, a "commonly known" fact, or a second-hand blog is NOT a primary source and does NOT satisfy this gate.
NEVER fabricate a specific. No invented product names, engine names, model names, feature names, version numbers, integration counts, prices, or statistics. Model-generated specifics without a primary source are unreliable. If a specific cannot be verified against a primary source THIS run, you MUST omit it or generalize it ("supports popular integrations", "offers a free tier"), never assert the invented specific. When in doubt, leave it out.
Facts about competitors must be accurate and neutral. Evaluate every tool, including YourCompany, on transparent buyer criteria and state honestly where each tool or a specialist alternative fits best.
COMPARISON TABLE: required by default, and POSITION is part of the requirement. Every alternatives/"best of"/listicle page MUST include at least one comparison table whose start falls within the FIRST 45% of the body content, placed after the at-a-glance lead and BEFORE the first per-tool deep dive, with the standard columns Tool | Best for | Standout feature | Pricing, one row per named tool. Prefer THREE OR MORE tables (an at-a-glance table, a head-to-head table against the incumbent, and a must-have checklist), which is the strongest single signal in the data.


    - table present: winners 70%, losers 51%. Odds ratio 2.18, p<0.01. Holds at OR 1.79 after Mantel-Haenszel adjustment for word count, so "length is the real driver" was tested and is false.
    - table in the first 45% of the page: winners 34%, losers 21%, OR 1.99.
    - three or more tables: winners 16%, losers 5%, OR 3.41.
    - 3500+ words: OR 2.08, 1.71 adjusted. Independent of the table effect.
  STATE IT HONESTLY, DO NOT INFLATE IT. This is CORRELATIONAL, not causal. **30% of top-ranking alternatives pages have NO table at all.** The real lift on presence is 19 percentage points, not "69% of winners do this". Only a controlled test on our own pages would prove causation. The numbers were reviewed and the decision was that the majority pattern is a sufficient basis to keep the rule. The rule stands on that decision plus a real control group, not on a claim of proof. If you ever restate this basis, restate it with the 30% counterexample attached.
  SCOPE: this governs FUTURE builds and rebuilds only. Do NOT retroactively republish or edit already-published pages to add or move tables without the owner's explicit approval.
  Every factual cell (pricing, "best for", standout feature, any count) MUST map to a sourced Competitor Fact Table row and pass fact_gate.py. See templates/listicle.md.
NEVER label the direct-answer lead "Quick answer:". The at-a-glance direct-answer lead block is mandatory on alternatives/listicle pages, but it must use a NEUTRAL label: "<Subject> alternatives at a glance" or a short bolded verdict. Do not use "Quick answer:" as an H2, a TOC entry, or a label on any new or refreshed page.
NEVER ship a listicle/alternatives page where a named tool lacks a one-line "best for" use-case tag. The per-tool "best for" tag and the comparison table's "Best for" cell for that tool must be consistent.
```

## Archetype Detection

Identify the archetype before writing. The archetype determines structure, length, and the keyword-intent target. See PLAYBOOK.md for the data behind these defaults.

| Archetype | Intent | Length | Structure |
|-----------|--------|--------|-----------|
| Definition | "What is X?" search intent | 1,800-2,500 words | Lead with definition, then sections explaining components, uses, who-needs-it, how-to-do-it. Fewer H2s (5-7), more H3s under each. |
| Listicle | "Best X tools/software/platforms" or "X examples" | 2,500-5,000 words | One H2 per item, each with the tool/example name, features, pros/cons. Plus framing H2s at top (intro + selection criteria) and end (FAQs). |
| Comprehensive Guide | "Complete guide to X" or "Everything you need to know about X" | 2,500-4,000 words | Multi-part deep dive, often with phased steps. 7-10 H2s, ~25-30 H3s. |
| How-to | "How to do X" or "How to make a Y" | 1,800-3,500 words | Numbered steps with substantial prose under each. Often paired with a downloadable template iframe. |
| Framework / Regulation explainer | Specific regulatory or methodology terms (Form ADV, FINRA Rule 1240, MNPI, ISO standards) | 2,000-3,500 words | Definition + parts/sections + who-files + how-to-comply + access/file steps + FAQ. The Form ADV pattern. |

If unsure, fall back to Comprehensive Guide at 2,500-4,000 words.

### YourProduct-funnel override (AI-agent / AI-coworker / AI-employee cluster)

**Naming YourProduct on these pages is off until the owner turns it on.** Once approved by the owner, YourProduct may be named here. Two conditions attach. First, every claim about YourProduct must be verified firsthand against the live product.example site and the vault, never assumed; an inaccurate claim about your own product is worse than one about a competitor. Check your disclosure policy in the vault before naming any product.

Competitor prices from their own published pricing pages are fine. Where a YourProduct pricing cell is required, write "Published on the YourProduct pricing page" linked to `https://product.example/pricing/`; in prose write "YourProduct publishes its current plans on its pricing page". Never leave the cell blank. Never claim any uncleared YourProduct security or architecture property; limit claims to verified, approved documentation. Only cite product capabilities, compliance claims, and brand disclosures explicitly cleared in the approved product brief. Do not invent a claim to fill a gap. Applies to every property, including refreshes.

Use the configured topic cluster to select the applicable product brief. Follow the applicable brief for product links and use documented evaluation criteria for rankings. Check the current product catalogue and approved positioning before including related products. The cron runner (`yourco-demand-page-runner.sh`) detects this from the claimed row's `topic_cluster` and injects the YourProduct-funnel addendum automatically. Full spec: `yourcompany/references/alternatives-product-funnel-spec.md`. For other pages, follow `references/alternatives-spec.md`. Both specs share the same incumbent handling (subject tool never ranked against itself, described in a labeled section at the top) and the "Research-backed enhancements" section in `references/alternatives-spec.md` (direct-answer-first passages, quotable per-tool verdict, "choose if / skip if" framing, category-specific real-HTML table columns, explicit methodology + E-E-A-T + dual dates, query-phrased FAQ, brand-mention off-page plan). Apply that enhancement section to every alternatives build on every property.

## Pre-Flight Checklist (Mandatory)

Verify every item before presenting the draft to the user (Step 17). If any item is unchecked, complete that step. Do not present a draft with unchecked items.

```
[ ] Step 1:  Duplicate check run (search_ai_content called against demand-page + page + post types)
[ ] Step 2:  Keyword + SERP intelligence pulled (gsc-keywords for similar terms, keywords-explorer-overview for primary, serp-overview for top SERP context)
[ ] Step 2b: Competitor Fact Table built for every named tool/product/company, each material claim (pricing, plan names, features, product/engine names, integration counts, company/funding facts, ratings) backed by a PRIMARY source_url fetched THIS run. fact_gate.py passes (no unsourced high-risk specific in the body OR in the top comparison table; run with --scan-table on listicle/alternatives pages). No fabricated specifics. Mandatory for listicle/alternatives/vs pages.
[ ] Step 3:  Schema fetched (get_ai_demand_page_schema called)
[ ] Step 4:  Reference files loaded (yourco-voice, yourco-positioning, yourco-facts, yourco-seo-keywords, PLAYBOOK.md)
[ ] Step 5:  Archetype detected and outline written
[ ] Step 6:  Working document created at Efforts/Work/Create/demand-page/YYYY-MM-DD {Title}.md
[ ] Step 7:  Body draft written (Gutenberg blocks, target word count met, every H2 has id="...") | Listicle/alternatives: at-a-glance neutral-label lead (no "Quick answer:") + comparison table with its start measured inside the first 45% of the body (3+ tables preferred) with columns Tool | Best for | Standout feature | Pricing + per-tool "best for" tag all present
[ ] Step 8:  Manual TOC inserted (wp:list at top with #anchor links to every H2)
[ ] Step 9:  AIOSEO FAQ block section appended (5+ blocks, every one with unique schemaBlockId)
[ ] Step 10a: Picture table written in the working document (slot, section, kind, what the reader needs to see, source, caption)
[ ] Step 10b: Header picture ready, record passes `image_truth.py check`, uploaded, caption on the page
[ ] Step 11: Every other picture is a real capture, a photo with rights, a diagram from the page's facts, or a labelled illustration. Each record passes and each was opened at full size
[ ] Step 12: Internal links inserted (target: 12-18 internal, 4-8 external, woven into prose with descriptive anchor text, including at least 2 relevant demand pages with `Inbound Internal Source Pages < 4` when available)
[ ] Step 13: Payload validated (validate_ai_demand_page_payload, operation=create, zero errors)
[ ] Step 14: Draft created (create_ai_demand_page_draft, draft ID stored, working doc updated with preview URL)
[ ] Step 15: SEO/GEO checklist run (all items checked, failures documented)
[ ] Step 16: featured_media set on draft via WP REST API to the header picture's attachment_id (the AI endpoint does not handle this; categories taxonomy is NOT registered for pages, so related posts surface via the demand.php template's hardcoded query, not via category assignment)
[ ] Step 17: Draft surfaced with preview URL, edit URL, screenshots, working doc path
```

Copy this checklist into the working document. Check each box as the step completes. Present the filled checklist to the user alongside the draft in Step 17.

## Workflow

Follow these steps in order. Steps marked [AUTO] proceed without human input. Steps marked [HUMAN GATE] require explicit written approval before continuing.

---

**[AUTO] Step 1: Duplicate check**

```
search_ai_content(query: "[primary keyword]", type: "demand-page,page,post", per_page: 25, status: "publish,draft")
```

If a demand page on the same primary keyword already exists with traffic (check your site's existing page inventory or search traffic data), refresh it rather than create a duplicate so new pages fill genuine gaps.

If a similar BOFU comparison page or blog post exists, the demand page should still be distinct (TOFU intent) but should not duplicate the BOFU positioning. Note overlaps in the working document.

---

**[AUTO] Step 2: Keyword + SERP intelligence**

Pull search-intent data so the page targets a real keyword cluster, not a guess. Use the Ahrefs MCP tools (server `ahrefs`).

```
keywords-explorer-overview(target=[primary keyword], country=us)
keywords-explorer-related-terms(target=[primary keyword], country=us, limit=25)
serp-overview(query=[primary keyword], country=us)
gsc-keywords(project_id=<your_project_id>, date_from=<90d ago>, date_to=<today>, where={"field":"query","is":["isubstring","[keyword stem]"]}, limit=25)
```

Capture in the working document:
- Primary keyword volume + difficulty
- Top 5 SERP competitors and their structural archetype (listicle / definition / guide)
- Top 10 related terms to weave into H2 / H3 / body
- Any GSC queries we already rank for that this page should consolidate

This step is what makes the page rank-able. Skipping it leads to content that targets phrases nobody searches for.

Ahrefs is KEYWORD research only. It does NOT verify any competitor or product fact. Do not treat keyword/SERP data as a source for pricing, features, or integration counts.

---

**[AUTO] Step 2b: Fact research and the Competitor Fact Table (FAIL-CLOSED GATE)**

This step prevents publishing unverified specifics about third-party tools. Without a primary-source check, model-generated specifics can be wrong. This gate closes that failure class.

Applies to ANY page that names or describes a specific tool, product, or company, and is MANDATORY for listicles, "alternatives", "vs", and "best X tools" pages. If the page names competitors, you cannot pass this step by reciting facts from memory.

For EVERY named tool/product/company on the page, before writing its section, build a Competitor Fact Table in the working doc. One row per material claim:

| tool | claim_type | claim (as it will appear on page) | source_url | verified_this_run |
|------|-----------|-----------------------------------|------------|-------------------|

Rules:
1. claim_type is one of: `pricing`, `plan_name`, `feature`, `product_name`, `integration_count`, `company_fact`, `funding`, `rating`. These are the high-risk types that get fabricated.
2. source_url MUST be a PRIMARY source you actually fetched THIS run (use WebFetch / WebSearch):
   - pricing, plan names, features, product/engine/version names, integration counts: the tool's OWN site or docs (e.g. the vendor pricing page, the vendor product page).
   - ratings: G2 or Capterra listing for that tool.
   - funding, launch dates, founding facts: the official press release, the company's own announcement, or a first-party investor/news post. Do not conflate separate launches into one event; verify the date and the nature of each.
3. No invented specifics. If you cannot find a primary source for a specific (a named engine, an exact price, an exact integration count, a version number), you DROP or GENERALIZE the claim. "Supports popular integrations" with no number beats a fabricated "200+". "Offers a free tier and paid plans" beats an invented price. Never assert an unverified specific.
4. Integration / connector counts and pricing change constantly. Treat any count or price older than what the vendor currently shows as stale. Re-fetch; do not carry a remembered number.
5. YourCompany / YourCompany-product facts come from `yourco-facts.md` (already an approved source). Still record them in the table with `yourco-facts.md` as the source so the gate sees a source for every claim.
6. Judge every product, ours included, by the same stated criteria and report who fits which buyer best, even when it is a competitor. Say on the page that YourCompany makes one of the products compared.

Verification pass before you finish the draft (and re-checkable by the verifier):
- Run `python3 x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/fact_gate.py --post-id <draft_id> --fact-table "<working_doc_path>"`. It scans the draft body for high-risk claim patterns (named engines/versions, exact prices, exact integration counts, exact ratings, funding/round language) and checks each against the Competitor Fact Table. It FAILS CLOSED: any high-risk specific in the body that is not backed by a fact-table row with a non-empty primary source_url blocks the run.
- On listicle/alternatives pages, add `--scan-table`. The gate then ALSO extracts the cells of the top comparison table (the highest-risk surface, since it concentrates competitor pricing/feature claims) and applies the same fail-closed sourcing check to every factual cell. A flagged or unsourced table cell blocks the run.
- If it fails, either add the missing primary-source row (only if you actually verified it this run) or remove/generalize the unsourced specific in the body. Do NOT add a fake source URL to silence the gate; that is a hard-rule violation.
- If the topic makes primary-source verification impossible for a required competitor (e.g. the vendor site is unreachable), do NOT assert specifics about it. Generalize, or emit `DEMAND_PAGE_FAILED: <slug> fact-unverifiable: <tool>` and stop. Fail closed, never ship guessed facts.

Record the completed Competitor Fact Table and the fact_gate.py result in the working document.

---

**[AUTO] Step 3: Fetch schema**

```
get_ai_demand_page_schema()
```

Always fetch the live schema before building the payload. The schema documents the AIOSEO FAQ block requirements (unique schemaBlockId), the allowed top-level fields, and the example payload.

---

**[AUTO] Step 4: Load reference files**

Read the files listed in the Before Writing section above plus PLAYBOOK.md in this folder.

---

**[AUTO] Step 5: Detect archetype and write outline**

Use the Archetype Detection table above. Write a numbered outline in the working document:
- H2-level structure with proposed anchor IDs (every H2 gets one)
- Word target for each section
- FAQ questions (5+ planned)
- Picture slots (header, plus only the pictures the reader needs) and the kind of each
- Internal link targets (12-18 planned, with which page each links to and why, including at least 2 relevant demand-page targets whose tracker rows show `Inbound Internal Source Pages < 4` when available)

The outline gates the body draft. If the outline does not produce the target word count, re-outline before writing prose.

---

**[AUTO] Step 6: Working document**

Create the working document. Path: Efforts/Work/Create/demand-page/YYYY-MM-DD {Title}.md.

Required frontmatter:

```yaml
date: YYYY-MM-DD
status: draft        # draft | review | published
wp-page-id: 
wp-preview: https://company.example/?page_id={id}&preview=true
wp-edit: https://company.example/wp-admin/post.php?post={id}&action=edit
platform: Demand Page
archetype:           # definition | listicle | guide | how-to | framework
target-keyword: 
secondary-keywords: 
search-volume: 
keyword-difficulty: 
top-serp-competitors: 
gsc-existing-queries:    # any queries we already partially rank for that this page should win
url-slug: 
meta-description: 
seo-title:           # leave blank to use #post_title placeholder (default)
top-image-kind:      # own_capture | third_party_capture | photo | diagram | illustration
top-image-wp-attachment: 
top-image-wp-url: 
top-image-alt: 
inline-images:       # list of {slot, kind, source, wp_attachment, wp_url, alt, caption}
faq-questions:       # list of 5+ Q&A planned
internal-links:      # list of 12-18 {target_url, anchor_text, why}
external-links:      # list of 4-8 {target_url, anchor_text, why}
publication-url:     # add when published
```

Body: outline, full draft, SEO checklist results, any flags.

---

**[AUTO] Step 7: Body draft**

Write the body in Gutenberg block markup. Hard requirements:

1. Lead-in: 3-4 short paragraphs (`<!-- wp:paragraph -->`) defining the topic and stating what the article covers. Definition pattern is the most common winning intro (12 of 30 audited top performers). For listicles, the lead-in introduces the category and selection criteria.

   Listicle/alternatives extra structure (mandatory, see templates/listicle.md):
   - At-a-glance direct-answer lead block right after the hero, under a NEUTRAL label ("<Subject> alternatives at a glance" or a short bolded verdict). NEVER "Quick answer:".
   - Top comparison table directly under the at-a-glance lead and before the first per-tool H2 deep dive, and measurably inside the first 45% of the body, columns Tool | Best for | Standout feature | Pricing, one row per named tool, every factual cell sourced in the Competitor Fact Table. Prefer 3+ tables across the page (at-a-glance, head-to-head vs the incumbent, must-have checklist).
   - One "best for" use-case tag per named tool, consistent with that tool's row in the comparison table.

2. Manual TOC: Right after the lead-in, an inline `<!-- wp:list -->` with anchor links to every H2 below (`<a href="#anchor-id">H2 text</a>`). This is how the audited top pages do navigation, not a TOC plugin. Pattern from the Form ADV page:

   ```
   <!-- wp:paragraph -->
   <p>In this article, we are going to cover everything you need to know about [topic], including:</p>
   <!-- /wp:paragraph -->

   <!-- wp:list -->
   <ul class="wp-block-list">
     <!-- wp:list-item --><li><a href="#anchor-1" title="H2 1 text">H2 1 text</a></li><!-- /wp:list-item -->
     <!-- wp:list-item --><li><a href="#anchor-2" title="H2 2 text">H2 2 text</a></li><!-- /wp:list-item -->
   </ul>
   <!-- /wp:list -->
   ```

3. H2 sections: Every H2 MUST have a slug-style anchor `id="..."` matching the TOC link. Format:

   ```
   <!-- wp:heading -->
   <h2 class="wp-block-heading" id="anchor-id">Heading text</h2>
   <!-- /wp:heading -->
   ```

4. H3 subsections: Use freely under H2s for structure. Median H3 count across top 30 is 29; generous subdivision is the norm.

   ```
   <!-- wp:heading {"level":3} -->
   <h3 class="wp-block-heading">Subheading text</h3>
   <!-- /wp:heading -->
   ```

5. Lists: Use `<!-- wp:list -->` blocks generously. Top performers use bulleted lists for any enumeration of features, steps, or attributes.

6. Bolding: Use `<strong>` for emphasis on key phrases. The Form ADV page averages 2-4 bold phrases per H2 section.

7. Linking inside prose: Internal links to other YourCompany pages, especially `/templates/{slug}/` for product cross-sell, woven into prose at relevant moments. External links to authoritative sources (.gov, official sites, SEC, etc.) for proof points.

Demand-page link equity tracker:
- Use the live tracker sheet as the source of truth: `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit#gid=0`, tab `Demand Pages`.
- Read headers by name, not fixed letters. Required fields: `Published URL`, `Inbound Internal Source Pages`, `Inbound Internal Links`.
- At least 2 of the `other demand pages` in the internal-link plan must be topically relevant published demand pages with `Inbound Internal Source Pages < 4`, when such candidates exist.
- If fewer than 2 relevant under-4 demand pages exist for the topic, use as many as fit naturally, then fall back to the closest topical demand pages.
- Record every chosen demand-page target, the matched tracker row, and the pre-publish tracker values in the working document before creating the draft.

8. First mention of YourCompany: If the body mentions "YourCompany", link the first mention to the homepage: `<a href="https://company.example">YourCompany</a>`. Only the first mention.

9. Word count target: hit the archetype band defined above. The audited top-30 median is 2,766 words.

---

**[AUTO] Step 8: AIOSEO FAQ section (mandatory)**

Append a `## FAQs` H2 section at the end of the body, then 5+ AIOSEO FAQ blocks. Pattern:

```
<!-- wp:heading -->
<h2 class="wp-block-heading">FAQs</h2>
<!-- /wp:heading -->

<!-- wp:aioseo/faq {"question":"What is X and why does it matter?","schemaBlockId":"aioseo-faq-{page-slug}-1"} -->
<div data-schema-only="false" class="wp-block-aioseo-faq">
  <h3 class="aioseo-faq-block-question">What is X and why does it matter?</h3>
  <div class="aioseo-faq-block-answer">
    <!-- wp:paragraph --><p>Answer in 2-4 sentences. Conversational. Includes the primary keyword naturally.</p><!-- /wp:paragraph -->
  </div>
</div>
<!-- /wp:aioseo/faq -->

(repeat for 5 questions, schemaBlockId 1..5)
```

Mandatory rules for FAQ blocks:
- Minimum 5 blocks. Top-30 median is 5; bottom performers have fewer or none.
- Every block MUST include a unique `schemaBlockId` in the block comment JSON.
- Naming pattern: `aioseo-faq-{page-slug}-{n}` where n is 1, 2, 3, etc.
- Without unique schemaBlockIds, AIOSEO does NOT emit FAQPage JSON-LD and the page loses search feature eligibility.
- Question text in the JSON attribute MUST exactly match the H3 text inside the block.
- Answers should be 2-4 sentences. Long enough to be useful in an AI Overview snippet, short enough to scan.

FAQ topic selection: Pick the 5 questions an actual searcher would type into Google or ask an AI assistant about this topic. Look at the People Also Ask box on the SERP for the primary keyword (Step 2 SERP overview surfaces this). Mix definition questions, how-to questions, comparison questions, and a "why does this matter" question.

---

**[AUTO] Step 9: Header picture**

1. Choose the kind with `yourcompany/references/image-system.md`. A real photo or capture comes first. Use an illustration when there is nothing real to show.
2. For an illustration, write one idea that belongs only to this page, and generate it with the owner's image tool or `yourcompany/scripts/generate_hero_b1.py`. No screens, logos, readable text, or anything a reader could take for a real person or place.
3. Open it at full size. Reject impossible hands, objects and marks.
4. To set it in the owner's template: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py "<picture path>" "<header text, max 6 words>" /tmp/blog_hero_final_<page-slug>.png`.
5. Write the record for the finished file (`python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template <kind>`) and check it.
6. Upload with `yourcompany/scripts/upload_blog_hero.py --png /tmp/blog_hero_final_<page-slug>.png --post-id <draft_page_id>`. Store the returned media id as `hero_attachment_id`.

Embed the hero as the first wp:image block in `content_html` (full-width):

```
<!-- wp:image {"id":<hero_attachment_id>,"sizeSlug":"full","linkDestination":"none"} -->
<figure class="wp-block-image size-full"><img src="<hero_wp_url>" alt="<alt text from the record>" class="wp-image-<hero_attachment_id>"/><figcaption class="wp-element-caption"><caption from the record></figcaption></figure>
<!-- /wp:image -->
```

Store `hero_attachment_id` for Step 16 (`featured_media`).

---

**[AUTO] Step 10: Pictures in the page**

The rules are in `yourcompany/references/image-system.md`. This step only maps them to page types.

| Page type | What usually helps |
|---|---|
| Definition | One diagram at the hardest idea, or none |
| List of tools | A real capture for each tool the owner may show, with its source. No capture, no picture. Same care for every tool |
| Guide | One diagram or capture where the reader would otherwise get lost |
| How-to | A real capture for each step that happens on a screen |
| Framework or regulation | A diagram of its real structure, with the official source |

1. Fill in the picture table in the working document.
2. Capture or draw each picture. Use a demo account, and remove private data.
3. Write the record: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template <kind> > /tmp/<page-slug>-<slot>.png.qa.json`. Fill it in from what you see at full size.
4. Check and upload:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/qa_and_upload_image.py \
    --image-path /tmp/<page-slug>-<slot>.png \
    --qa-json /tmp/<page-slug>-<slot>.png.qa.json \
    --target-filename <page-slug>-<slot>.png
```

5. Put it under its heading, with the caption visible:

```
<!-- wp:image {"id":<attachment_id>,"sizeSlug":"large","linkDestination":"none"} -->
<figure class="wp-block-image size-large"><img src="<wp_url>" alt="<alt text from the record>" class="wp-image-<attachment_id>"/><figcaption class="wp-element-caption"><caption from the record></figcaption></figure>
<!-- /wp:image -->
```

---

**[AUTO] Step 11: Internal linking (12-18 internal, 4-8 external)**

Top-30 audited median: 15 internal links, 5 external. This is a hub-page strategy: top-performing demand pages route the reader to YourCompany templates, related demand pages, blog posts, help articles, and product pages.

Required link mix:

| Slot type | Count | How to find | Anchor pattern |
|-----------|-------|-------------|----------------|
| /templates/{slug}/ (YourCompany public templates) | 5-8 | WebSearch("site:company.example/templates [keyword]"). Pick the templates most relevant to the topic. | <a href="https://company.example/templates/{slug}/" target="_blank" rel="noopener">descriptive anchor</a> |
| Other demand pages | 2-4 | search_ai_content(query: "[adjacent topic]", type: "demand-page", status: "publish", per_page: 10). Closest topic neighbors, but at least 2 should be relevant targets with `Inbound Internal Source Pages < 4` when available in the tracker sheet. | <a href="https://company.example/{slug}/" target="_blank" rel="noopener">descriptive anchor</a> |
| Blog posts | 2-4 | search_ai_content(query: "[topic]", type: "post", status: "publish"). Most relevant published post. | Same |
| /help/docs/{slug}/ | 1-2 | WebSearch("site:company.example/help [YourCompany feature]"). Link to the docs for the specific YourCompany capability mentioned. | Same |
| Battle / BOFU pages | 0-1 | search_ai_content(query: "[competitor]", type: "battle"). Only when a comparison is relevant. | Same |
| External authoritative sources | 4-8 | Web search for the official source on each cited claim (.gov, .edu, vendor official sites, regulatory bodies). | <a href="https://...." target="_blank" rel="noopener">descriptive anchor</a> |

Anchor text rules:
- Never "click here", "learn more", "read more". Anchor text describes the destination.
- Internal anchor text should weave the related concept into the sentence.
- All target="_blank" rel="noopener".

Why hub-page strategy works: The top performers (Form ADV: 15 internal, 5 external; Customer Onboarding: 41 internal, 6 external) function as concept hubs. They send readers into the YourCompany template library and adjacent demand pages, which compounds session depth and builds topical authority.

---

**[AUTO] Step 12: Validate**

```
validate_ai_demand_page_payload(operation: "create", payload: {title, slug, content_html, seo})
```

Fix all validation errors before proceeding. Do not skip.

---

**[AUTO] Step 13: Create draft**

```
create_ai_demand_page_draft({
  title: <page title>,
  slug: <slug>,
  status: "draft",
  seo: {
    title: "#post_title",         # leave templated unless overriding
    description: <meta description, 145-160 chars, includes primary keyword>
  },
  content_html: <full Gutenberg-block markup body>
})
```

Store the returned page ID. Update working doc with `wp-page-id`, `wp-preview`, `wp-edit`.

---

**[AUTO] Step 14: SEO/GEO pre-publish checklist**

Run the full checklist in the SEO/GEO section below.

- 3+ failures: fix all before surfacing.
- 1-2 failures: flag explicitly to user with proposed fixes when presenting in Step 17.
- 0 failures: proceed to Step 15.

---

**[AUTO] Step 15: Set featured_media (header picture) + template confirmation via standard WP REST API**

The `create_ai_demand_page_draft` endpoint does NOT accept `featured_media`. After the draft is created, use the standard WP REST API to attach the header picture from Step 9 as `featured_media`.

```python
import requests, subprocess

def secret(name):
    return subprocess.check_output(
        ["__HARNESS_HOME__/x_System/Scripts/get-secret.sh", name], text=True
    ).strip()

WP_USER, APP_PASSWORD = secret("<wp-username-secret>"), secret("<wp-app-password-secret>")

requests.post(
    f"https://company.example/wp-json/wp/v2/pages/{page_id}",
    auth=(WP_USER, APP_PASSWORD),
    json={
        "featured_media": <hero_attachment_id from Step 9>,
        "status": "draft",
    },
    timeout=60,
).raise_for_status()
```

After this update, refetch the page (`GET /wp/v2/pages/{id}?context=edit`) and assert:
- `featured_media != 0` (if 0, the update silently failed; retry)
- `template == "demand.php"` (auto-set by the AI endpoint on create; if not, the page will not render with the demand-page chrome and related-posts area)

**Template + related posts**: The demand.php template is auto-assigned on draft creation via `create_ai_demand_page_draft`. Do not override it. Standard WordPress pages do NOT have a `category` taxonomy registered (`/wp/v2/types/page` returns `taxonomies: []`, and `category` is post-only unless your theme adds it). The demand.php template's "related posts" area at the bottom of every demand page is therefore driven entirely by the template's hardcoded query (likely `WHERE post_type = page AND _wp_page_template = demand.php` with a date or random sort), NOT by category or tag assignment. The related posts that surface on the live page will be whatever that template query returns at render time. Topic-relevant related-post curation requires a theme-side change and is out of scope for this skill. Document this in the working doc as a known limitation if the topic relevance of related posts matters for the launch.

---

**[AUTO] Step 16: Post-update verification**

Refetch via `get_ai_demand_page_draft(id)` and verify:
- `content_html_length` matches expected (within 200 chars of draft)
- All planned anchor IDs are present in the response
- `seo.title` and `seo.description` set correctly
- 5+ AIOSEO FAQ blocks present (`grep` for `wp:aioseo/faq` in returned content_html)
- All FAQ blocks have `schemaBlockId` attribute (fail if any missing)

---

**[HUMAN GATE] Step 17: Surface draft for review**

Present to the user:
- Page ID and WP preview URL (`https://company.example/?page_id={id}&preview=true`)
- WP edit URL (`https://company.example/wp-admin/post.php?post={id}&action=edit`)
- Top image (URL or inline)
- Word count, H2 count, FAQ count
- Internal/external link counts
- SEO checklist flags from Step 14 with proposed fixes
- Working document path
- Render the live preview via `WebFetch` and scan for layout issues

Wait for explicit written approval before publishing.

**Auto-publish mode carve-out:** when running with `Mode: auto-publish` (cron automation), skip the surface-and-wait step entirely. Run the deterministic verifier (`verifier/verify.py --post-id {id} --mode pre-publish`) instead. If exit code is 0, proceed directly to Step 18. If non-zero, do NOT publish; emit `DEMAND_PAGE_FAILED: <slug> verifier-pre-publish: <failed-checks>` and stop.

---

**[HUMAN GATE] Step 18: Publish**

Only after explicit written OK from the user:

```
publish_ai_demand_page(id)
```

**Auto-publish mode carve-out:** when running with `Mode: auto-publish`, skip the wait for written approval. Call `publish_ai_demand_page(id)` immediately after Step 17's verifier exits 0. This applies only when the owner's permission for this job is on record. After publish, the runner re-invokes `verifier/verify.py --post-id {id} --mode post-publish` as a tripwire; if it fails (e.g., AIOSEO did not emit FAQPage JSON-LD at render time), the page stays live (rule never-take-page-offline), the content is fixed forward and the run emits `DEMAND_PAGE_FAILED: <slug> tripwire-post-publish: <failed-checks>`.

Then:
1. `WebFetch` the published URL to verify content renders and images load.
2. Verify FAQ JSON-LD is present: `curl -s https://company.example/{slug}/ | grep -o 'FAQPage' | head -1` should return at least one match.
3. Update working document: set `status: published`, add `publication-url`.
4. Upsert the published page into the master content spreadsheet:
   - spreadsheet: `https://docs.google.com/spreadsheets/d/<sheet_id>/edit#gid=<gid>`
   - tab: `Demand Pages`
   - matching order:
     - `wp_object_id`
     - `published_url`
     - `canonical_url`
     - `target_slug`
   - required fields after publish:
     - `content_key`
     - `title`
     - `content_family = demand`
     - `subtype = demand_page`
     - `status = published`
     - `current_or_future = current`
     - `primary_keyword`
     - `secondary_keywords`
     - `topic_cluster`
     - `search_intent`
     - `funnel_stage`
     - `canonical_url`
     - `target_slug`
     - `wp_object_id`
     - `wp_draft_url`
     - `published_url`
     - `published_date`
     - `source_sheet_id`
   - preserve existing values on update for planning fields the current run does not own:
     - `scheduled_publish_date`
     - `owner`
     - `priority`
     - `refresh_status`
     - `refresh_reason`
     - `refresh_priority`
     - `refresh_due_date`
     - `refresh_completed_on`
   - use the helper script:
   ```bash
   python3 x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/upsert_master_demand_row.py \
     --title "<page title>" \
     --published-url "https://company.example/<slug>/" \
     --target-slug "/<slug>/" \
     --wp-object-id "<page id>" \
     --primary-keyword "<primary keyword>" \
     --secondary-keywords "<comma-separated secondary keywords>" \
     --topic-cluster "<topic cluster>" \
     --search-intent "<search intent>" \
     --funnel-stage "<TOFU|MOFU|BOFU>" \
     --canonical-url "https://company.example/<slug>/" \
     --wp-draft-url "https://company.example/wp-admin/post.php?post=<id>&action=edit" \
     --published-date "<YYYY-MM-DD>" \
     --source-sheet-id "demand-page-skill"
   ```
   - read the helper output back and record the `action`, `row_number`, and readback values in the working document
5. Update the demand-page internal-link tracker for each demand-page link added under Step 11:
   - increment `Inbound Internal Links` by 1 for each target demand page linked from this page
   - increment `Inbound Internal Source Pages` by 1 if this newly published page is a new linking source for that target
   - for a brand-new published demand page, treat the page as a new source page for every tracked demand-page target linked from it
   - read back every edited row and record the before/after values in the working document
6. Report the live URL.
7. Post a publish announcement to your team's demand-page Slack channel (`<slack_channel_id>`). This is the team's working channel; the publish event must be observable there, not buried in the working doc.

   Required message fields:
   - Title (with link to live URL using `<https://...|title>` Slack mrkdwn)
   - Target keyword
   - Word count, H2 count, FAQ block count
   - Link to the working doc in the vault
   - Any SEO/GEO checklist flags that landed despite human approval

   Do not include a separate hero image URL in the root post. Let the live page URL unfurl carry the hero preview so Slack only shows one visual preview.

   In interactive runs, stage it as an Approve card; the daemon posts it after the owner's tap (MCP Slack tools are BANNED for sends per `comms/slack` and the parent comms policy):

   ```bash
   python3 x_System/Skills/utilities/api/discord-api/scripts/request_approval.py --no-wait --send-operation slack_post --slack-channel <slack_channel_id> \
     --slack-token-keychain-account <slack-bot-token-account> \
     --channel-id <discord_thread_id> --action "Slack post" --target "#marketing-demand-page" --draft-file <file>
   ```

   Slack mutates `&` in URLs to `&amp;` on insert, which trips the post-send integrity check. Use `&amp;` directly in any query-string URLs in the message body. Avoid em dashes and other unicode that can be normalized.

   **Auto-publish mode Slack helper swap:** in `Mode: auto-publish`, use `post_to_auto_approved_channel.py` instead of a card. The auto-approved helper is on the allowlist for the demand-page Slack channel (`<slack_channel_id>`) and skips the explicit-approval JSON gate that requires human acknowledgment. Identical message body, identical channel, no `--gate-json` or `--approval-json` arguments:

   ```bash
   python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
     --token-keychain-account <slack-bot-token-account> \
     --channel <slack_channel_id> \
     --text "$MESSAGE"
   ```

   Use the Approve card in interactive runs, where the owner is reviewing the draft. Use `post_to_auto_approved_channel.py` only when `Mode: auto-publish` is in the cron prompt. Never both.

8. Post to Discord `#content` channel via the discord-api skill: title, live URL, key metric (target keyword + word count + FAQ count). This stays as a parallel notification for the broader content channel; the Slack post is the demand-page-team-specific update.

---

## SEO/GEO Pre-Publish Checklist

Run all items before surfacing the draft. Self-contained; no cross-file lookup required.

### SEO

- [ ] Title: Primary keyword present. Under 70 characters. (Audited median when set: 60 chars.)
- [ ] First paragraph: Primary keyword appears naturally in the opening paragraph.
- [ ] H2s: Primary keyword in at least 2 H2 headings (or close variants).
- [ ] Meta description: Present. 140-160 characters. Includes primary keyword. Ends with a value statement. (Audited median when set: 148 chars.)
- [ ] URL slug: Lowercase, hyphens only, no stop words. Slug is short and noun-led (median 3 words, all top performers are noun-led, none verb-led). EVERGREEN RULE: NEVER include year (2026), month (april, q2), or current/latest/now/today tokens. The post date lives in frontmatter, not the slug. Bad: compliance-software-2026. Good: compliance-software, what-is-compliance-operations.
- [ ] Anchor IDs: Every H2 has `id="..."`. Manual TOC at the top of the body links to all of them. No orphan H2s.
- [ ] Top image: Present as the first wp:image block in content_html. Alt text is descriptive and includes primary keyword naturally.
- [ ] Internal links: 12-18 internal links, mix of /templates/, demand pages, blog posts, help docs (per Step 11 distribution).
- [ ] External links: 4-8 to authoritative sources.
- [ ] Target keyword in body: Primary keyword (or close variant) appears 5-10 times naturally. Not stuffed.
- [ ] Word count: Hits archetype band (Definition 1,800-2,500; Listicle 2,500-5,000; Guide 2,500-4,000; How-to 1,800-3,500; Framework 2,000-3,500). Audited top-30 median is 2,766.

### GEO / AI Citability

- [ ] Direct answer: First 2 paragraphs answer the page core question or define the topic clearly. AI engines cite content that answers directly. For alternatives/listicle pages, this is a standardized at-a-glance lead block under a NEUTRAL label ("<Subject> alternatives at a glance" or a short bolded verdict), NEVER "Quick answer:". (Most ranking alternatives pages lead with such a block; none used "Quick answer:".)
- [ ] Comparison table (alternatives/listicle only): at least one comparison table is present AND its start falls within the FIRST 45% of the body (measure the offset, do not eyeball it), after the at-a-glance lead and before the per-tool deep dives, with columns Tool | Best for | Standout feature | Pricing, one row per named tool, every factual cell sourced in the Competitor Fact Table, YourCompany/YourProduct held in the category. Three or more tables preferred.
- [ ] Per-tool "best for" tag (alternatives/listicle only): every named tool carries a one-line use-case "best for" tag, consistent with its comparison-table cell. (100% of ranking winners.)
- [ ] Definitions inline: Any specialized term used is defined at first use within the body.
- [ ] First-hand evidence: At least one specific, concrete example (real product feature, named regulatory body, named tool, specific data point). No purely generic claims. EVERY specific about a tool/product/company (feature name, product/engine/version name, price, plan name, integration count, funding/company fact, rating) MUST be backed by a primary-source row in the Competitor Fact Table verified this run. A "concrete example" is NOT a license to invent specifics. If you cannot source it, generalize it. fact_gate.py must pass.
- [ ] AIOSEO FAQ schema: 5+ FAQ blocks at the bottom, every one with unique `schemaBlockId`. Verify the rendered page emits FAQPage JSON-LD by curling the live preview.
- [ ] Manual TOC: Present as a wp:list near the top with anchor links to every H2. AI engines and screen readers both use this for navigation.
- [ ] Author authority: Demand pages do not have a byline by default (the demand.php template does not render one), but if the topic benefits from authority signaling, link out to industry standards bodies or cite the owner perspective in a quote.

### YourCompany Content Rules

- [ ] No sensitive data: No ARR, MRR, revenue, churn, customer counts, deal sizes.
- [ ] No founding year: No "since <year>", "<N> years", "over a decade".
- [ ] No em dashes: Zero em dashes anywhere in the page. Use commas, colons, semicolons, or restructure.
- [ ] Voice match: Conversational educational voice. Second-person "you" for guides and how-tos. Third-person for definition and framework explainers.


Gate: 3+ failures = fix all before presenting. 1-2 failures = flag to user with proposed fixes.

---

## P0: Clear the floated image before a table or embed

The company.example theme floats every content image left (`.content-post img { float: left }`). An image figure followed directly by a table block (`figure.wp-block-table`, which has `overflow-x: auto`) or a responsive video wrapper (`div style="position:relative;padding-bottom:56.25%..."`) gets squeezed to 0px wide beside the float. The table or video disappears and leaves a 500 to 900px blank gap. Seen on several published demand pages.

When the block right after an image is a table or a video/iframe wrapper, add `clear:both` to that block's opening tag: `<figure class="wp-block-table" style="clear:both">` or `<div style="clear:both;position:relative;...">`. Post-Publish QA: confirm no direct child of `.content-post .content` renders under 40% of the column width. The theme fix is a request to the web developer.

## Iframe Embeds (When Linking YourCompany Templates)

Demand pages occasionally embed a company.example/templates iframe (3% of audited top 30 do; the listicle and how-to archetypes are more likely to). Every iframe MUST use `width="100%" height="600"`. No exceptions.

```html
<!-- wp:html -->
<iframe src="https://company.example/templates/{slug}/" width="100%" height="600" frameborder="0"></iframe>
<!-- /wp:html -->
```

After every update with iframes, refetch the page and assert each iframe has `height="600"`.

---


## Audit Script

`scripts/audit_demand_pages.py` is a re-runnable audit that pulls fresh GSC + Ahrefs data for all demand pages, joins, ranks, and refreshes `PLAYBOOK.md`. Run quarterly to keep the structural defaults in this skill grounded in current data.

```bash
python3 x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/audit_demand_pages.py
```

Output goes to `Efforts/YourCompany/Marketing/Demand/audit-YYYY-MM-DD/`.

---

## Working Document (Mandatory)

Create the working document in Step 6, update at each milestone. Path: `Efforts/Work/Create/demand-page/YYYY-MM-DD {Title}.md`. Frontmatter spec is in Step 6.

When published: update `status: published` and add `publication-url`.
Also record the master-sheet upsert result: whether the row was updated or appended, the target row number, and the helper readback summary.

---

## Post-Publish QA

After `publish_ai_demand_page` succeeds:
1. `WebFetch` the live URL.
2. Verify content renders, top image loads, inline images load.
3. Verify FAQ schema with curl + grep for `FAQPage`.
4. **Wire the page into the Alternatives hub, both directions. This is a completion gate, see the P0 section below. A page is not done until both links are live.**
5. Report the live URL to the user.
6. Update working document with `publication-url`.
7. Upsert the page into the master `Demand Pages` sheet and verify readback.
8. Post the publish announcement to the team's demand-page Slack channel: an Approve card in interactive runs, `post_to_auto_approved_channel.py` in auto-publish. See Step 18.5 for the message format.
9. Post to Discord `#content` (parallel notification for the broader content channel).

---

## P0: Alternatives hub linkage is a completion gate

**Every new alternatives page, and every new demand page that belongs in a comparison category, must be wired into the Alternatives hub in BOTH directions before the page counts as done.** A page that is live but unlinked is an orphan: it receives no internal link authority, so unlinked pages fail to accumulate search visibility.

The hub is `https://company.example/alternatives/`.

Two mandatory edits, neither optional:

1. **Hub to page.** Add the new page to the correct category list on the hub. Use the `update_ai_demand_page_draft` tool with a `content_patches` `insert_after` or `replace` op targeting that category's list, so you never resend the whole hub body. Anchor text is the vendor or category name plus the word alternatives, in the same alphabetical position as its siblings. If the page does not fit an existing category heading, add a new heading and add it to the "Compare by Category" index at the top as well.
2. **Page to hub.** Add one contextual in-content sentence on the new page linking back to the hub. It goes in the body, in a place a reader would actually follow it, not as a bare footer line. Vary the anchor text between pages rather than repeating one string across the cluster.

Then verify both live, not in the draft: fetch the hub URL and confirm the new page's link is present in the rendered HTML, and fetch the new page and confirm the hub link is present. A green tool response is not proof. If either link is missing from the rendered page, the gate has failed and the page is not done.

**Slug collision check before any edit to a live page (hard requirement).** Before running an update against a published page, search for other content sharing the target slug. A stale unpublished draft sitting on the same slug will steal it during the update, WordPress will rename the live page to a `-2` variant, and the original ranking URL will start returning 404. This has happened before on a live alternatives page. If you find a duplicate draft, move the draft's slug to something parked first, then edit the live page. After every update, read the returned `slug` in the tool response and confirm it is unchanged; if it moved, repair it immediately and re-verify the original URL returns 200.

The same gate applies when a BOFU or battle page is created for a competitor that belongs in the comparison set. The rule is about the cluster, not about one content type.

---

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Audit data + playbook: `Efforts/YourCompany/Marketing/Demand/audit-YYYY-MM-DD/`
- Local playbook: `PLAYBOOK.md` in this folder
- YourCompany reference files: `Efforts/YourCompany/Marketing/`
- YourCompany positioning: `Efforts/YourCompany/Marketing/yourco-positioning.md`
- Existing audit reports: `x_System/Assistant/seo/reports/`

[[Work]]

## P0: AIOSEO FAQPage schema does NOT regenerate on a WP REST content update

Editing an `wp:aioseo/faq` block through `wp-json/wp/v2/pages/{id}` updates the VISIBLE answer on the page and leaves the FAQPage JSON-LD serving the OLD answer. The rendered document then contains a corrected visible FAQ and a stale schema FAQ at the same time, which is the worst possible state: Google and the AI systems read the schema.

Reproduced on two pages the same day. Both had corrected body text and stale JSON-LD.

Things that DO NOT fix it, all tried and measured:
- Saving the post again through wp/v2 (twice, including a content-changing save in between).
- `POST /wp-json/aioseo/v1/post/{id}/process-content`, which returns `success: true` and the processed content but does not refresh the stored schema.
- Changing the block's `schemaBlockId` so AIOSEO should treat it as a new block.

It is not page caching. The body and the schema disagree inside a single response, so a cached page cannot explain it. AIOSEO keeps schema in its own `aioseo_posts` store and only rebuilds it on an editor-side save.

RULE: after ANY edit that changes FAQ answer text on a company.example page, you MUST verify the FAQPage JSON-LD in the rendered DOM separately from the visible text, and report the two results separately. Never report "FAQ updated" on the strength of the visible answer alone. If the schema is stale, either open the page in the WP editor and save it there, or escalate, and say plainly in the report that the schema is stale and what the stale text says.


## P0: Never take a live page offline

Never take a page that is live and good offline, under any circumstance. This
pipeline must never set a published page or post to `draft`, `pending`,
`private`, or `trash`, on the happy path or the failure path: not to edit it,
not between retry attempts, not when the verifier fails, not when the retry
budget is exhausted, not on a crash. Edit the live page in place (the
WordPress REST API updates a published post without touching its status) and,
if the run fails, roll the CONTENT back to the pre-run backup while the page
keeps serving.

Why: unpublishing is destructive and not reversible in effect. Bad content is
fixable in an hour; a 404 costs rankings, sitemap presence, crawl budget, and
inbound links that do not come back on republish.


The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).
