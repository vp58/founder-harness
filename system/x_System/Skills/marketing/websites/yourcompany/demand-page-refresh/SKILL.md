---
name: yourcompany-demand-page-refresh
description: Refresh an existing YourCompany demand page in place at the same URL. Uses the demand page spreadsheet as the queue, saves a vault rollback backup before any mutation, edits via a separate draft clone, runs deterministic verification, and publishes from the refresh loop after all gates pass only with the owner's approval (auto-publish is off until the owner turns it on).
argument-hint: [live url or page id] [refresh scope]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*, mcp__<connector-id>__*
deps: [marketing/websites/yourcompany]
version: 1.7
last_updated: 2026-12-22
---

## P0: WordPress Content-Only Scope Boundary

Use only explicitly authorized WordPress tools and content permissions. Refer administrative changes to the designated site manager.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Request from the site manager, never attempt directly: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify help centre permissions independently. Refer changes outside the authorized scope to the site manager.
- Scope every job up front into content-only changes vs site-manager tasks and say so before planning. Never propose a fix that requires theme, plugin, or hosting changes from this workflow.
- Never attempt to bypass this content-only scope boundary.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Demand Page Refresh Sub-Skill

Use this when an existing live YourCompany demand page should be refreshed at the same URL.

This is a refresh workflow, not a new-page workflow:
- preserve the page identity
- preserve the slug and `demand.php` template
- preserve strong sections unless they are wrong, stale, or weak
- modernize the page enough to materially improve it without drifting into a different asset

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

Before any refresh work, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`


**P0 YourProduct claim bar.** A refresh must omit hardcoded YourProduct price figures (including Offer / priceSpecification values in JSON-LD) and any unapproved YourProduct security or architecture claim. Replace a YourProduct pricing table cell with "Published on the YourProduct pricing page" linked to `https://product.example/pricing/`, never a blank cell. Full rule: `demand-page/SKILL.md` and `references/alternatives-product-funnel-spec.md`.

## Automation Mode

When the prompt includes `Mode: auto-publish`, this is the every-4-hours refresh loop (`com.harness.demand-page-refresh`, `StartInterval 14400`).

- The queue source of truth is the Google Sheet tab `Demand Page Refresh`.
- If you enable scheduled runs, configure the scheduler (such as a LaunchAgent or cron job) on your own computer; keep scheduled automation off until the owner turns it on.
- The runner saves the original live page backup into the vault before invoking this skill.
- After all QA gates pass and `verifier/verify.py` exits 0 in `pre-publish` mode, publish automatically.
- After publish, the runner invokes `verifier/tripwire.py`. If it fails, the runner restores the live page from the saved vault backup and marks the row failed.
- End the run with exactly one of:
  - `DEMAND_PAGE_REFRESH_COMPLETE: <live url>`
  - `DEMAND_PAGE_REFRESH_FAILED: <slug> <reason>`

## Execution Boundary

Use two different execution paths:

- scheduled refresh automation:
  - `x_System/Skills/marketing/websites/yourcompany/scripts/run-demand-page-refresh.sh`
  - This path uses a **3-phase pipeline** to prevent context-window degradation:
    - **Phase 1 (Editorial):** SERP analysis, tool audit, content refresh, header picture, publish, emit the picture table
    - **Phase 2 (Images):** Separate agent session with clean context. Reads ONLY the picture rules. Takes real captures, draws diagrams, makes labelled illustrations, checks each record, uploads. Emits media map.
    - **Phase 3 (Assembly):** Patches live page content with new image IDs from media map, runs UAT, finalizes.
  - **Why 3 phases:** A single agent session cannot reliably handle 700+ lines of skill docs, SERP analysis, editorial rewrite, AND every picture on a long page. Late in a long session, checks get skipped. A separate session keeps the picture checks careful.
- Manual / interactive refresh from chat:
  - execute the workflow directly in the current session
  - for inline images, spawn dedicated sub-agents (one per image) to keep context clean
  - do NOT spawn a nested `codex exec` run from inside Codex just to perform the refresh

Reason:
- nested Codex execution wastes turns re-loading workspace bootstrap and can fail before reaching the actual WordPress work
- the manual path should reuse the same backup, verifier, and Slack rules, but run directly in-session

## 2x Outlier Promotion Rule

At queue-selection time, compare each live demand page's 28-day GSC clicks to the median of the demand-page cohort. Any page at 2x median or better: (a) its layout, product ordering rationale, and FAQ pattern become the template for the next 3 demand-page refreshes; (b) its keyword's sibling variants (best/alternatives/vs/free forms) are appended to the sheet as new-page candidates. Record the outlier and seeded rows in the refresh manifest.


Apply this rule consistently across all alternatives and competitors pages.

The same gate blocks the alternatives video pipeline from grounding on such a page.

Whenever YourProduct is mentioned on these pages, rank it by the same published criteria as every other product, and check every claim about it.

Legacy templates or automated rewrites can accidentally ship another product at #1 or omit a single ranked list. Check every page in code before it goes out.

## Hard Rules

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
- NEVER mutate WordPress state before the original backup exists in the vault.
- NEVER refresh a demand page without a rollback bundle under `Efforts/YourCompany/Marketing/Demand Refresh Backups/`.
- The live page NEVER leaves `status: publish`. The pipeline edits the live page in place and rolls CONTENT back from the backup on failure. Never unpublish. See the P0 section at the end of this file.
- NEVER change the live slug unless explicitly instructed.
- NEVER remove the `demand.php` template.
- NEVER ship a refreshed demand page without 5+ AIOSEO FAQ blocks.
- NEVER ship a refreshed demand page without anchor IDs on every H2.
- NEVER ship a refreshed demand page without `featured_media`.
- NEVER let the first Gutenberg block stop being the hero image.
- NEVER preserve the original hero asset as the refreshed featured image.
- NEVER preserve the original first-block hero image on the refreshed page.
- ALWAYS give the refreshed page a current header picture: a real photo, a real capture, or a labelled illustration.
- ALWAYS choose the header picture with `references/image-system.md`: a real photo, a real capture, or a labelled illustration.
- ALWAYS set the refreshed hero asset as BOTH `featured_media` and the first inline Gutenberg image block.
- NEVER include refresh meta-commentary in the published content. A new reader must never know the page was refreshed. Banned patterns: "This refreshed list", "What changed in this refresh", "The previous page treated", "The original page", "This refresh addresses", "keeps the original page intent". The preservation ledger, removal ledger, tool audit decisions, and what-changed sections belong in the Slack thread report and working document, never in the published body. If the page must explain why certain tools were chosen, state the selection criteria directly ("This list focuses on tools that earn a place in a 2026 stack") without referencing a prior version.
- ALWAYS run UAT testing after publish (see `yourcompany/references/uat-testing.md`). UAT is a hard gate before reporting success.
- NEVER upload a picture without a record that passes `scripts/image_truth.py check`. A generated picture is only ever a labelled illustration.
- NEVER ask an image model for a logo, an app screen, a real person, a customer or a place.
- NEVER treat broken UI text as acceptable. Clean product-surface text is allowed only when it is brief-sourced and intrinsic to the UI.
- NEVER treat a listicle refresh as complete without re-evaluating whether the named tools are still the right tools for the current year and market.
- ALWAYS run a current-market tool audit on listicle refreshes before deciding what stays, what moves, what gets removed, and what gets added.
- NEVER assert a material fact about a tool/product/company (pricing, plan names, features, product/engine/version names, integration counts, company/funding facts, ratings) without a PRIMARY-source row in the Competitor Fact Table verified THIS run. NO fabricated specifics, ever (no invented engines, prices, counts, versions). Do NOT carry facts forward from the old page without re-verifying; pricing and integration counts go stale. If unverifiable this run, omit or generalize. `fact_gate.py` is a fail-closed pre-publish gate. See the Fact-Research Gate in the listicle tool-audit step.
- NEVER skip the deterministic verifier.
- NEVER place a `wp:table` block immediately after a `wp:image` block. If your WordPress theme floats the `<img>` inside `figure.wp-block-image` left and gives `figure.wp-block-table` `overflow-x: auto`, the table figure becomes a block formatting context that shrinks to avoid the float. When the float is the full column width, the table figure computes to ZERO width, the table is clipped to nothing, and its full height stays reserved as a giant blank gap on the live page. Put at least one paragraph between the image and the table. Enforced by the `table_not_directly_after_image` verifier check.
- NEVER republish an alternatives / competitors / best-of listicle page without at least one comparison table whose start falls inside the FIRST 45% of the body, above the per-tool deep dives. Presence is a HARD requirement, not a strong default: The rule is to always keep a table. Position is enforced alongside presence so tables are not buried deep in the page. Prefer THREE OR MORE tables (at-a-glance, head-to-head vs the incumbent, must-have checklist). Measure the offset, do not eyeball it. Enforced by the `comparison_table_position` verifier check. This is a default editorial convention rather than a proven causal rule; adjust it and the verifier if you prefer a different layout. This mirrors the identical rules in `demand-page/SKILL.md` and `blog-refresh/SKILL.md`; all three write paths enforce the same standard.
- NEVER rollback from memory or inference. Always restore from the saved vault backup bundle.
- ALWAYS look at every picture on the page on every refresh, with `reference/image-audit.md`. First ask whether it is honest, then whether it is current, readable and useful. Being there already is not a reason to keep it.
- NEVER fill a gap with an invented picture. When no honest picture exists for a slot, leave it empty and say so in the working document.

## Inputs

Lock these down before editing:
- live URL
- page ID
- archetype: `definition`, `listicle`, `guide`, `how-to`, or `framework`
- refresh scope
- top problem / reason for refresh
- backup path
- preservation boundary

## Best-Of Backfill Additions

Applies to every listicle-archetype refresh (best-of, alternatives, "-software" and tools pages). Source: an internal best-of template study and an author E-E-A-T audit. Additive only: keep URL, slug, published date, title, categories and status.

Add each item that is missing:
1. Summary block directly under the intro: a one-sentence verdict plus 3 to 5 "Best for" picks.
2. "How we evaluated" section: the criteria and the YourCompany data behind them (for example workflows built, templates in the library, customer use cases). Never invent figures; every number passes the fact gate.
3. Comparison table starting in the first 45% of the body with a "Best for" column (existing rule, keep enforcing).
4. Decision guide: "Choose X if" lines for the top tools, YourCompany first.
5. 6 to 8 AIOSEO FAQ blocks phrased as searched.
6. In-body byline and 2-sentence bio for a verified human author or editor who reviewed the page (content-level only; refer template author box and Person schema changes to the site manager).
7. Internal links: 2 sibling best-of pages, 2 matching alternatives pages, 3 relevant templates.

YourCompany stays in the category position. Use the approved integrations wording from yourco-facts.md.

Needs the site manager (do not attempt): template author box, Article and Person schema, visible Updated date in the template, ItemList and SoftwareApplication schema, sitemap removal of 410 URLs.

For rows whose refresh_reason starts "best-of backfill", this section overrides the listicle current-market tool audit: keep every existing tool and its order; additions only.

Backfill queue order: all live best-of demand pages ranked by 28-day GSC impressions where average position is 8 to 60, highest first. One page per run.

## Sheet Contract

Queue source of truth: Google Sheet tab `Demand Page Refresh` in the demand-page master spreadsheet.

Expected columns:
- `scheduled_date`
- `page_id`
- `slug`
- `url`
- `title`
- `archetype`
- `priority`
- `refresh_status`
- `refresh_scope`
- `top_problem`
- `recommended_action`
- `source_clicks_90d`
- `source_priority_label`
- `last_refresh_at`
- `last_run_id`
- `backup_path`
- `draft_url`
- `notes`
- `log`

Picker rule:
- only rows with `refresh_status = queued` are eligible
- only rows with `scheduled_date <= today` are eligible
- pick highest priority first, then oldest `last_refresh_at`, then row order

## Backup Contract

Before any draft creation or edit:

1. Save the original live page bundle with `scripts/backup_live_page.py`.
2. Verify the backup file exists.
3. Verify the backup contains:
   - raw page HTML
   - restore payload JSON
   - source page snapshot JSON
   - featured-media metadata
4. Record the absolute backup path in the working doc and the sheet row.

If any backup check fails, stop the run.

## Workflow

Follow these steps in order.

### Step 1: Read the existing live page

Read the current live demand page and capture:
- title
- slug
- template
- status
- featured_media
- SEO block if present
- raw Gutenberg content
- publish dates

Load:
- `reference/editorial-refresh.md` (in this skill's directory)
- `reference/tool-and-link-refresh.md` (in this skill's directory)
- `reference/image-audit.md` (in this skill's directory)

### Demand Page Structural Invariants

These are the structural constraints that every demand page must satisfy, whether new or refreshed:

- **FAQ minimum**: 5+ AIOSEO FAQ blocks per page. Every block must include a unique `schemaBlockId` (pattern: `aioseo-faq-{page-slug}-{n}`, n=1..5+). Without unique IDs, AIOSEO does not generate FAQPage JSON-LD.
- **Anchor ID format**: Every H2 must have a slug-style `id="..."` attribute. Manual TOC at top links to all H2 anchors. Example: `<h2 class="wp-block-heading" id="who-files-form-adv">Who Files Form ADV?</h2>`
- **Word count targets by archetype**: Definition 1,800-2,500. Listicle 2,500-5,000. Comprehensive guide 2,500-4,000. How-to 1,800-3,500. Framework 2,000-3,500. Use the median of audited top-ranking pages as a guide.
- **Template**: Must remain `demand.php`. Never change or remove.
- **Featured media**: Must have a non-zero `featured_media` attachment. If the source has `featured_media: 0`, that is a deficit to fix, not a preservation case.
- **Slug preservation**: Never change the live slug unless explicitly instructed.
- **First Gutenberg block**: Must be the hero image (`wp:image` block).
- **Gutenberg block markup**: Always serialize as `<!-- wp:paragraph -->`, `<!-- wp:heading -->`, `<!-- wp:list -->`, `<!-- wp:image -->`, `<!-- wp:aioseo/faq -->`. Plain HTML is unreliable.

### Step 1.5: Verify rollback backup

Use the backup path provided by the runner.

Confirm:
- file exists
- `backup_type: demand-page-original`
- `source_post_id` matches the target page
- restore payload JSON is present

Do not create or edit a draft until this passes.

### Step 2: Write the refresh manifest

Document:
- target page
- archetype
- reason for refresh
- source priority / diagnostic rationale
- sections to preserve
- sections to modernize
- structural deficits to fix
- visual plan
- expected retained continuity

### Step 3: Load YourCompany reference notes

Read the minimum needed from:
- `Efforts/YourCompany/Marketing/yourco-voice.md`
- `Efforts/YourCompany/Marketing/yourco-positioning.md`
- `Efforts/YourCompany/Marketing/yourco-facts.md`
- `Efforts/YourCompany/Marketing/yourco-customer-stories.md` when relevant
- `Efforts/YourCompany/Marketing/yourco-seo-keywords.md` when relevant

### Step 4: Run refresh audits

Audit:
- keyword intent and striking-distance terms
- internal/external links
- every picture: honest, current, readable, with a passing record
- structural gaps versus current demand-page playbook
- outdated YourCompany positioning
- current hero quality versus the sitewide hero standard

Listicle audit, mandatory when `archetype = listicle`:
- verify each named tool is still active, relevant, and competitive for the current year
- compare the current list against today's likely category leaders, not just the legacy page
- identify tools to remove, replace, reorder, or add
- verify that claims, positioning, and category framing still hold
- do not assume the existing ranking is valid just because the page is long or already has tool images
- use `reference/tool-and-link-refresh.md` (in this skill's directory) as the minimum standard for vendor and ranking validation

### Step 5: Edit the live page in place (never unpublish it)

If the target is published:
- edit the LIVE page in place. WordPress REST applies a `content` PATCH to a
  published page without changing its status.
- NEVER PATCH `status` to `draft`, `pending`, `private`, or `trash`. Not to
  edit, not on failure, not between retries. See the P0 section at the end of
  this file.
- if the run fails, roll the CONTENT back from the pre-run backup. The page
  stays live throughout.

If the target is already a draft:
- update it, then publish it with the owner's approval (or if auto-publish is turned on) so it stops 404ing.

### Step 6: Apply the refresh

Refresh the highest-leverage weak areas while preserving identity.

Always maintain:
- same slug
- same template
- same core keyword intent
- 5+ FAQ blocks
- H2 anchor IDs
- hero as first Gutenberg image block
- `featured_media`

Hero rule:
- every refresh ends with a current header picture
- do not preserve the source hero asset, even if it is technically usable
- replace the first inline hero block with the new refreshed hero asset
- set that same new attachment as `featured_media`
- the first block hero attachment and `featured_media` must point to the same refreshed asset

Header picture:

1. Choose the kind with `references/image-system.md`. A real photo or capture comes first; an illustration is always labelled.
2. For an illustration, generate one idea that belongs only to this page, then open it at full size and reject anything impossible or anything that looks like a real person, product, customer or place.
3. To set it in the owner's template: `python3 x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py "<picture path>" "<header text, max 6 words>" /tmp/blog_hero_final_<page-slug>.png`.
4. Write and check the record for the finished file (`python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template <kind>`).
5. Upload with `yourcompany/scripts/upload_blog_hero.py --png /tmp/blog_hero_final_<page-slug>.png --post-id <page_id>`.
6. Set the returned media id as BOTH `featured_media` and the first `wp:image` block in `content_html`, with the caption visible.

Listicle inline rule:

Audit the actual list, not just the presentation. Every listicle refresh must explicitly decide for each named tool: keep, rewrite, remove, replace, or add. If the current list is not market-valid for the current year, rewrite the ranking and sections accordingly. Show a tool only with a real capture the owner may use, with its source. Never a generated or imitated screen. Rank every tool, including the owner's, by the same published criteria.

Required listicle artifact in the working doc:
- a tool audit table with columns:
  - tool
  - decision (`keep`, `rewrite`, `remove`, `replace`, `add`)
  - evidence summary
  - image action
  - section action

FACT-RESEARCH GATE (mandatory, fail-closed). A refresh touches competitor facts (pricing, features, integration counts, product/engine names, ratings, funding). Those MUST be re-verified against PRIMARY sources THIS run, not carried from the old page or recalled from memory. Stale or carried-forward facts are a top failure mode on refreshes. In addition to the tool audit table, build a Competitor Fact Table in the working doc with one row per material claim that will appear on the refreshed page:

| tool | claim_type | claim (as on page) | source_url | verified_this_run |
|------|-----------|--------------------|------------|-------------------|

- claim_type is one of: `pricing`, `plan_name`, `feature`, `product_name`, `integration_count`, `company_fact`, `funding`, `rating`.
- source_url MUST be a PRIMARY source fetched THIS run: the tool's own site/docs for product/pricing/feature/integration facts, G2/Capterra for ratings, the official announcement for funding/launch facts. A carried-forward fact from the old page does NOT count as verified.
- NO fabricated specifics. No invented engine/product/version names, no made-up prices, no guessed integration counts. A past alternatives page invented an engine name, conflated two launches into one wrong date, asserted a per-seat price for a credit-based tool, and wrong integration counts. If a specific cannot be verified this run, OMIT or GENERALIZE it.
- Before publish, run: `python3 x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/fact_gate.py --post-id <draft_page_id> --fact-table "<working_doc_path>"`. It fails closed on any high-risk specific in the body not backed by a primary-sourced fact-table row. Fix by adding the real source row (verified this run) or removing/generalizing the specific. Never add a fake URL. If a required tool cannot be verified, emit `DEMAND_PAGE_REFRESH_FAILED: <slug> fact-unverifiable` and STOP.
- Use the same criteria for every product, keep competitor facts accurate, and say plainly when another product fits a buyer better.
- a picture table with columns:
  - slot
  - section H2
  - kind (`own_capture`, `third_party_capture`, `photo`, `diagram`, `illustration`)
  - what the reader needs to see
  - source and right to use it
  - caption
  - record path

### Step 7: Validate carry-forward fields

Before any update or publish action, preserve or explicitly replace:
- `featured_media`
- SEO/meta block
- template
- slug

For hero handling, `featured_media` is an explicit replace, not a carry-forward field:
- keep slug, template, and SEO unless intentionally changed
- replace the hero with a new refreshed asset on every run
- ensure the new hero is used in both required locations before verification

### Step 8: Run QA

Operational QA must pass:
- page is materially fresher
- no broken links in refreshed scope
- no missing hero / featured media
- hero asset is newly refreshed, not preserved from the source page
- first Gutenberg image block and `featured_media` point to the same refreshed hero asset
- 5+ FAQ blocks
- all H2s have anchors
- no broken TOC anchor links
-
- template remains `demand.php`
- on listicles, the current-year tool list has been revalidated, not merely reformatted

Preservation QA must pass:
- strong sections preserved or explicitly justified if changed
- continuity remains high
- refreshed page is not thinner, flatter, or more generic
- refreshed hero is on-brand and consistent with the current sitewide standard

For listicles, preservation does NOT mean preserving stale rankings:
- if current research says a tool should be removed, replaced, demoted, or added, make the editorial change
- preserving a stale tool list to minimize editing is a skill failure

### Step 9: Deterministic verifier gate

Run:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/demand-page-refresh/verifier/verify.py \
  --post-id <draft_page_id> \
  --mode pre-publish \
  --backup-path "<absolute backup path>" \
  --archetype <archetype> \
  --primary-keyword "<primary keyword>" \
  --run-date <ISO date>
```

If exit code is non-zero, do not publish.

The verifier is expected to fail when:
- `featured_media` still points at the source hero asset
- the first Gutenberg image block still points at the source hero asset
- the first Gutenberg image block and `featured_media` do not match

### Step 10: Publish

If running in `Mode: auto-publish` and Step 9 passed:
- publish automatically
- verify the live URL
- post a concise root summary to `#marketing-demand-page`
- post the full detailed refresh changelog as a threaded reply to that root message
- emit `DEMAND_PAGE_REFRESH_COMPLETE: <live url>`

If not in automation mode:
- wait for explicit human approval before publishing
- after successful publish, post the same two-part Slack update to `#marketing-demand-page`:
  - concise root summary
  - threaded full detailed changelog

## Slack Notification Contract

After a successful live refresh, notify `#marketing-demand-page` in the same channel used for demand-page publishes.

Use the same two-part pattern as blog-refresh:
- first post a concise root summary
- then post the complete detailed changelog as a thread reply

Use this contract in both modes:
- interactive/manual publish mode
- `Mode: auto-publish`

Root post should include:
- linked live title
- target keyword / topic
- archetype
- word count
- H2 count
- FAQ count
- hero image URL
- working doc path

Thread report must include the COMPLETE change list, not just a summary:
- sections rewritten
- sections preserved
- link fixes
- metadata changes
- image changes
- template / hero / FAQ / anchor verification notes
- backup path used for rollback

If the thread exceeds Slack limits, split it into sequential threaded replies.

### Interactive / Manual Mode

In interactive mode, stage the root summary as an Approve card; the daemon posts it after the owner's tap:

```bash
python3 x_System/Skills/utilities/api/discord-api/scripts/request_approval.py --no-wait --send-operation slack_post --slack-channel <channel_id> \
  --slack-token-keychain-account <slack-bot-token-account> \
  --channel-id <discord_thread_id> --action "Slack post" --target "#marketing-demand-page" --draft-file <file>
```

Then stage the full changelog as a second card with `--slack-thread-ts` set to the root message timestamp the daemon reported.

### Auto-Publish Mode

In `Mode: auto-publish`, use the allowlisted helper:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account <slack-bot-token-account> \
  --channel <channel_id> \
  --text "<root summary>"
```

Then capture the returned `ts` and post the full changelog as a threaded reply via the same helper with `--thread-ts <root_ts>`.

## Reference Loading Map

- Use the **Demand Page Structural Invariants** section in Step 1 above for demand-page structure constraints
- Use `reference/editorial-refresh.md` (in this skill's directory) for preservation-minded content refresh rules
- Use `reference/tool-and-link-refresh.md` (in this skill's directory) for links, references, and stale-tool cleanup
- Use `yourcompany/references/image-system.md` for every picture on the page
- Use `yourcompany/references/image-contracts.md` for the record each picture needs
- Use `reference/image-audit.md` (in this skill's directory) for the pictures that are already on the page.


## P0: Never take a live page offline

Never take a page that is live and good offline, under any circumstance. This
pipeline must never set a published page or post to `draft`, `pending`,
`private`, or `trash`, on the happy path or the failure path: not to edit it,
not between retry attempts, not when the verifier fails, not when the retry
budget is exhausted, not on a crash. Edit the live page in place (the
WordPress REST API updates a published post without touching its status) and,
if the run fails, roll the CONTENT back to the pre-run backup while the page
keeps serving.

Why: unpublishing is destructive and not reversible in effect. Bad content is fixable in an hour; a 404 costs rankings, sitemap presence, crawl budget, and inbound links that do not come back on republish. Check the live page itself: a run that reports success does not prove the page is up.

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `marketing-websites-yourcompany-demand-page` (`routine_type: goal_driven`).

- **Outcome:** more qualified signups from demand pages. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Non-brand organic clicks and verified qualified signups on refreshed demand pages versus pre-refresh baseline. **Review horizon:** 28 days. **Harm if stalled:** High-converting alternatives and category demand pages lose rankings or present outdated positioning.
- **Move:** refresh the one page with the most to gain, and check it live. Never stop at a status report.
- **Experiment:** When testing a demand-page comparison angle, proof block, or CTA layout with uncertain conversion lift, record one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline, never lock your own product into a preset ranking instead of using explicit, verifiable criteria, and never attempt site changes that are outside your permissions.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, demand-page performance deltas, and owner feedback since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Pull Search Console query shifts, competitor pricing/feature changes, signup performance from your analytics tool (such as Metabase, if you use it), and queue sheets by signal type for up to 3 rounds, expanding from newly active competitor comparisons, and log useful sources.
- **Output:** Report only verified published demand-page refreshes with live URL and QA verification, or concrete blockers; stay silent when nothing actionable or learned exists.
