---
title: YourCompany Website Content Operations
last_updated: 2026-05-06
scope: company.example website content system
---

# YourCompany Website Content Operations

This is the canonical cross-system operations manual for YourCompany website content work.

## How to use this file

**Read this file at the start of every YourCompany website skill run.** Blog, blog-refresh, demand-page, demand-page-refresh, page, page-performance, bofu-page, battle, use-case, and the parent router all defer here for cross-system rules. If you are touching anything under `yourcompany/`, read this first.

**This is the canonical home for YourCompany website system references.** Anything you learn about how the website system works, including new endpoints, new audit techniques, new cron quirks, new sheet-tab ownership, new verifier expectations, or new file locations, goes in this file. Not in a lane SKILL.md, not in a memory file, not in Atlas/Reference. If a future session needs to know something about how the YourCompany website operates, this is where they will look, so this is where it must live.

**When you discover something new while working on a YourCompany website skill, update this file in the same edit.** Do not split the knowledge across multiple files. Do not create a sibling reference doc. Do not stash it in memory. Update this file. The lane skills point here; they should not duplicate what this file already says.

Use this file for any task that touches the YourCompany website content system:
- content-type routing
- how the scheduled jobs behave
- spreadsheet ownership and field semantics
- QA and verifier expectations
- WordPress data access (current state, revision history, media library)
- page-performance analysis

Child skills own lane-specific execution details. This file owns the shared system rules across all lanes.

## Core Rule

Decide in this order:

1. page type
2. site section or subtype
3. automation lane

Do not start from format or cron shape and force keywords into it.

## Page Types

The live YourCompany website content families are:

- `blog posts`
- `core pages`
- `demand pages`
- `landing pages`
- `BOFU`, split into `hubs` and `children`

Refresh workflows and performance analysis are operational lanes on top of those content families, not separate page types.

## Routing Rules

### Demand Pages

Use demand pages for:
- root-level long-form search demand
- definitions
- guides
- frameworks
- how-to pages
- checklists
- broad listicles that should live at a root URL

Typical signals:
- `what is X`
- `how to do X`
- `X guide`
- `X checklist`
- `best X software` when the intended output is a root-URL listicle rather than a BOFU hub child

Examples:
- `best SOP software` belongs in Demand Pages as a listicle support page
- `procedure management software` and `policy-and-procedure-management-software` already follow this pattern

### BOFU

Use BOFU for:
- commercial category ownership
- hub-and-child buyer clusters
- narrow software and solution pages
- persona-specific commercial children
- shortlist or evaluation pages that fit the fixed BOFU hub or child system

Typical signals:
- category ownership
- software category pages
- workflow family clusters
- comparison families that are intentionally part of a `/hub/` cluster

Important rule:
- commercial intent alone does not force a page into BOFU
- if the page needs to behave like a root-level listicle and the live site already handles that class in Demand Pages, keep it in Demand Pages

### Landing Pages

Use landing pages for:
- teams
- industries
- feature pages
- solution pages

These are not demand pages and not BOFU hubs.

### Core Pages

Use core pages for:
- homepage and primary site navigation pages
- product and platform pages
- legal, trust, security, compliance, and privacy pages
- partner, pricing, jobs, help, templates, sitemap, and footer utility pages
- non-overlapping customer, case-study, partner-spotlight, industry, team, use-case, comparison, and site-page inventory rows discovered during explicit crawl or migration tasks

Core Pages is an inventory and lifecycle tab. It does not replace the content-specific automation tabs for Blog Posts, Demand Pages, Landing Pages, or BOFU.

### Blog Posts

Use blog posts for:
- editorial guides
- opinion
- announcements
- case studies
- educational search content that should live in the blog system rather than as a demand page

## Site Section vs Page Type vs Automation Lane

- `page type` decides the CMS surface and structural rules
- `site section` decides the URL neighborhood and internal-link neighborhood
- `automation lane` decides how work is queued, refreshed, and published

Examples:
- `use case` is a landing-page style lane, not a top-level replacement for page type
- `blog refresh` is an automation lane for published blog posts, not a new page type
- `demand-page refresh` is an automation lane for live demand pages, not a new page type

## Automation Topology

### Where the jobs run

Run the checked-in launch agents and shell wrappers on a computer that is awake when YourCompany content automations are scheduled to run.

### Checked-in LaunchAgents

- `x_System/Skills/marketing/websites/yourcompany/launchagents/com.harness.yourco-bofu-page.plist`
- `x_System/Skills/marketing/websites/yourcompany/launchagents/com.harness.demand-page-refresh.plist`
- `x_System/Skills/marketing/websites/yourcompany/launchagents/com.harness.yourco-demand-page.plist`

The blog-refresh wrapper is also checked in, but its checked-in LaunchAgent template is not in this folder. The wrapper remains part of the production automation surface.

### Wrappers and pickers

Primary automation wrappers:
- `x_System/Skills/marketing/websites/yourcompany/scripts/run-blog-refresh.sh`
- `x_System/Skills/marketing/websites/yourcompany/scripts/run-demand-page-refresh.sh`
- `x_System/Skills/marketing/websites/yourcompany/scripts/yourco-bofu-page-runner.sh`
- `x_System/Skills/marketing/websites/yourcompany/scripts/yourco-demand-page-runner.sh`

Execution runtime:
- if you use the Codex content wrappers, run them with `codex exec`
- if a wrapper or checked-in cron script references a different runtime from the one you configured, update it before relying on unattended execution

Primary queue helpers:
- `x_System/Skills/marketing/websites/yourcompany/scripts/blog-refresh-pick.py`
- `x_System/Skills/marketing/websites/yourcompany/scripts/demand-page-refresh-pick.py`
- `x_System/Skills/marketing/websites/yourcompany/scripts/bofu-page-pick.py`

For a controlled single-row demand-page run, set `DEMAND_CONTENT_KEY` to the exact
master-sheet `content_key` before invoking `yourco-demand-page-runner.sh`. The picker
still enforces normal eligibility and date gates, but it will not claim an older
unrelated due row. Normal scheduled runs must leave this variable unset.
When an interactive request also locks editorial requirements that are not fully
represented by the sheet row, pass them through `DEMAND_RUN_ADDENDUM`. The runner
appends that text to the worker prompt. Scheduled runs must leave it unset.

Production schedule:
- use the owner's configured cadence and time zone for production content jobs
- staggered delays:
  - `blog-refresh`: `DELAY_MINUTES = 0`
  - `demand-page-refresh`: `DELAY_MINUTES = 80`
  - `yourco-demand-page`: `DELAY_MINUTES = 160`
  - `yourco-bofu-page`: `DELAY_MINUTES = 240`

Common wrapper pattern:
- auth preflight
- exact WordPress object-family preflight before a blog worker runs
- claim one row from a sheet-backed queue
- run the skill
- enforce verifier or tripwire
- write queue success or failure back
- notify logs and error channels

`run-blog-refresh.sh` also supports `BLOG_REFRESH_POST_URL=<url>` for a
controlled single-post retry. Use this only when recovering a claimed or failed
row and avoiding a new queue pick matters. Normal cron runs must leave the
variable unset.

Before a blog worker runs, `run-blog-refresh.sh` resolves the single-segment
slug across the authenticated WordPress `posts` and `pages` collections through
`yourco_url_classifier.resolve_wp_content`. A confirmed `posts` object continues
through blog refresh. A confirmed non-post object is permanently skipped in the
Blog Posts queue, including clearing its due date, and the wrapper emits
`BLOG_REFRESH_REROUTED_COMPLETE` with exit code zero. This is a successful
routing outcome, not a blog QA failure: it must not consume retries, run the blog
tripwire, post a blog notification, or be rewritten to `failed`. An unavailable
or unresolved preflight does not claim the object is absent; the existing
fail-closed workflow continues and records the preflight gap.

Blog-refresh retry prompts must preserve the full workflow prompt when the prior
attempt only fixed harness infrastructure. For example, after
`image_generation_fallback_fixed_smoke_pass_full_refresh_requires_new_attempt`,
the retry must restart the full blog-refresh workflow instead of repeating the
generator smoke test.

Signed third-party guest posts use the `guest-post` refresh archetype. The lane
preserves the visible guest byline, the original `date` and `date_gmt`, and the
source WordPress author field while still running technical maintenance, hero,
verifier, publish, and notification workflow. Never route a signed guest post
through evergreen metadata defaults.

On resumed blog-refresh retries, the last valid standalone `ARCHETYPE:` line in
the worker output is authoritative. Earlier attempts can be replayed into the
same output stream, so selecting the first match can apply stale evergreen
rules to a corrected guest-post retry and falsely revert a valid publication.

Blog-refresh wrapper retries must re-read `content_shape` from the sheet after a
worker emits `BLOG_REFRESH_COMPLETE` and before the wrapper runs its own
post-publish tripwire. A recovery attempt may correctly reclassify the row, such
as `prose` to `listicle`, and using the pre-attempt value can produce a false
tripwire failure. If the tripwire fails and reverts the post, the wrapper must
skip the URL-based inline image quality script for that attempt so it does not
mask the real tripwire reason with a secondary draft-URL 404.

The `content_shape_h2_tripwire` check also consults the synced blog-refresh
queue cache for the post's latest `content_shape` before failing a stale
wrapper argument. This is a belt-and-braces guard for already-running shells
whose `POST_CONTENT_SHAPE` variable was captured before a recovery attempt fixed
the sheet row.

The tripwire treats a numbered H2 or H3 as a named list entry only when the
text after the number looks like an entity name, such as `Wrike`, `Microsoft
Teams`, or `YourCompany`. Ordered action headings such as `1. Gather
customer feedback` are execution steps, not tool evidence. A numeric prefix by
itself must never reclassify prose or a short step sequence as a listicle.

The tripwire also excludes top-level prose topic headings from tool-entry
detection. This includes category framings such as `Top BPM software` and
acronym-led explanatory sections such as `BPM basics: ...` or `BPM in
practice: ...`. These headings describe parts of one guide, not named products.
The detector must still count numbered or entity-named product headings.

Blog-refresh post-publish tripwire URL resolution must query WordPress posts
with `status=any` and `context=edit`. A failed attempt reverts the target to
draft before the retry starts, and the default posts collection excludes that
draft. Omitting `status=any` turns a recoverable verifier failure into a false
`stage=resolve` error even though the post still exists at the same ID.

The post-publish tripwire must pass the run's original-HTML backup into
`verify.py`, just as the pre-publish gate does. It resolves only a dated Inbox
backup whose frontmatter `source_url` exactly matches the canonical post URL.
Without that backup, the narrow Google Images preservation exception cannot
prove unchanged URL, filename, alt text, and reading order, so
`inline_image_era_mismatch`, `inline_image_min_filesize`, and
`inline_person_is_bw` will falsely fail after passing pre-publish.

The blog-refresh verifier retries authenticated WordPress post and featured-media
reads because those content endpoints can exceed 60 seconds under load. A final
transport failure must become parseable verifier JSON with `stage=verify-context`;
it must never escape as a traceback with empty stdout and be mislabeled
`verify-parse`. The wrapper retry prompt must also state the real no-unpublish
behavior: the canonical post remains live while the verifier is retried.

When that deterministic post-publish verifier proves the search-preservation
exception, the wrapper passes the same backup to
`verify_inline_image_quality.py`. That secondary generated-image gate excludes
only exact original image URLs from the backup and continues to inspect every
new or changed inline image. Without the verifier's explicit exception flag,
the secondary gate receives no exclusion and checks every inline image.

The post-publish inline image quality tripwire (`verify_inline_image_quality.py`)
`tonal_complexity` check was originally a single grayscale-stddev floor (> 35)
calibrated for B&W photographic person cutouts. That floor structurally
false-positives on legitimate flat-palette line-art (BPMN, swimlane, and
flowchart diagrams), which are mostly white canvas with thin colored strokes and
so score low grayscale variance despite being correct, high-quality visuals. On
a diagram-heavy tutorial refresh, this caused repeated
`inline_image_quality_fail` reverts. Fix: an image with low grayscale variance
now also passes when it has high structural edge density (real diagrams measured
1.26-6.27%; synthetic flat primitives 0.53-0.92%; threshold 1.1%). Genuine
template primitives still fail, both on low edge density and on the separate
100KB `file_size` floor. Do NOT degrade a correct diagram to satisfy the tonal
floor; the images were already good, the heuristic was the wrong shape.

### Logs and alerts

Runtime logs live under:
- `x_System/Assistant/logs/`

Auth health preflight:
- `x_System/Assistant/scripts/check-auth-health.sh`

### Rendered UAT browser recovery

The Browser plugin may expose zero backends even when the Node Playwright MCP
runtime is available. A second failure mode occurs when that runtime imports
`playwright` successfully but its default Chromium launch targets a missing
cached browser revision. The approved recovery path is documented in
`references/uat-testing.md`: launch Playwright through `mcp__node_repl__js` with
the installed Google Chrome executable at
`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`, then run the full
desktop and mobile suite. A plain HTTP fetch is still not rendered UAT.

Error notifications use:
- Discord error posting via `x_System/Scripts/notify.py`

Live-page approval requests must persist a numeric Discord channel ID. The
sender accepts friendly aliases such as `errors`, but the protected proof read
uses Discord snowflakes. `x_System/Scripts/live_page_gate.py` normalizes
`errors` and `#errors` to the owner's channel before storing a new
request and also normalizes legacy pending records during execution. Unknown
aliases fail closed. Do not write a channel alias into approval state directly.

Approval codes may be reused for an identical manifest after an earlier request
expires. Execution ignores expired records before resolving the one current
request, so an expired duplicate cannot shadow a fresh approval with the same
two-digit code.

### Verifier and rollback pattern

Blog refresh:
- deterministic pre-publish verifier
- post-publish tripwire
- revert to draft on tripwire failure
- The alternatives-family classifiers exclude the narrative phrase `competitors to advertise`. A historical campaign story with that phrase in its canonical slug is not an alternatives ranking and must not trigger alternatives-ranking checks.
- `inline_person_is_bw` requires both more than 2% warm skin-like pixels and a
  contiguous region of at least 20 pixels in the 100x56 sample. The connected
  region guard prevents emoji grids and other scattered warm UI details from
  being misclassified as a full-color person while retaining the full-color
  human backstop.
- inline duplicate protection via `blog-refresh/verifier/checks/inline_images_unique.py`, which excludes the body hero, downloads actual inline image bytes, and fails repeated media IDs, repeated URLs, identical bytes, or near-identical perceptual hashes. This exists because metadata-only checks missed a live duplicate image on `https://company.example/proposal-template/`.

Demand-page refresh:
- backup live page into vault first
- deterministic pre-publish verifier
- post-publish tripwire
- restore from saved backup on failure
- `no_refresh_meta_commentary` runs against the demand-page verifier context's
  `page` object. Older checks that reference `ctx.post` are drift from the
  blog verifier context and should be corrected before relying on final gates.


Demand-page creation:
- deterministic pre-publish verifier
- post-publish tripwire
- wrapper marks the run failed if tripwire disagrees
- the verifier context allows up to 120 seconds for the primary authenticated
  WordPress page read because the granted REST endpoint can complete well after
  30 seconds under load. Transport failures must be converted to a structured
  verifier context error so `verify.py` still prints parseable JSON instead of
  crashing with empty stdout.
- resolve the page's declared image attachments through one batched media read
  and reuse that response in the attachment-id check. Do not turn eight slow
  per-image REST reads into false `unresolvable id` failures when the page and
  media objects are valid.
- target URL pre-flight must distinguish exact-live pages from redirect collisions. A 200 at the same normalized target URL blocks creation as already live. A 301/302 from the target slug to a different published URL is a redirect collision, not proof that the planned row is complete. In that case, continue to the exact-slug WP REST duplicate check, reuse an exact-slug draft if one exists, and log the redirect collision in the working document.

BOFU creation:
- deterministic pre-publish verifier
- post-publish tripwire
- wrapper trashes the just-published BOFU object on tripwire failure
- direct MCP `list_ai_bofu_children` currently requires the parent hub argument as `id`, not `hub_id`; use `{ "id": <hub id>, "status": "publish", "per_page": 100 }`
- parent hub auto-creation must run a root demand-page collision check before creating a new hub. Check `https://company.example/<hub_slug>/`. If it returns HTTP 200, the default strategy is guarded coexist only when the hub is a distinct BOFU aggregator and children are narrower buyer-stage pages. Preserve the root demand page as the broad informational or product-category canonical unless a separate human-approved redirect or merge exists. Record `mixed cluster`, `refresh supporting`, or `blocked` in the working doc and sheet notes before continuing.

### Shared hero renderer templates

`x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py` is the shared B2 renderer for blog, blog-refresh, demand-page, and demand-page-refresh heroes. The renderer first checks `yourcompany/templates/`, then falls back to the existing checked-in template pack at `yourcompany/blog/templates/`. Do not duplicate template PNGs into each lane. Keep the template pack centralized unless a deliberate cross-lane template migration is made.

Hero title orphan repair must preserve the renderer's width limit. Before moving a word from the previous line onto a one-word final line, `wrap_text` measures the repaired line and leaves the original wrapping intact when the repaired line would overflow. This prevents valid three-word keyword overlays such as `Fintech Wealth Management` from being rejected after they initially wrapped within the title column.

### Hero B1 generation fallback

`x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py` is the shared B1 subject generator. It first uses the YourCompany illustration service at `https://illustration-service.example/mcp`. If that service fails or returns a hard service-side blocker such as insufficient credits, the script falls back to `gpt-image-2` using the `openai-api-key` Keychain secret and writes a native 2048x1152 PNG. The same compiled image-contract prompt remains the source of truth in both paths. Downstream B2, QA, upload, verifier, and tripwire gates remain unchanged.

### Hero physical plausibility QA

Hero QA must treat physical object integrity as part of `no_impossible_person_prop_geometry`. This includes binders, folders, books, clipboards, ring binders, and other hinged or bound props. An image fails when covers float at impossible angles, pages emerge from the wrong side, spine or ring structures do not connect the covers, or hand contact points could not support the object. This is a hard fail before upload or publish, even if the B2 template, face quality, logo placement, and dimensions pass.

This check runs twice: once on the raw B1 subject before compositing, and once on the final B2 hero before upload. If B1 has an impossible held object or colored/ghost background geometry, fix B1 first. Do not upload a B2 hero whose `no_impossible_person_prop_geometry` note does not name the physical object and explain the spine, hinge, cover, page, ring, clip, and hand-support geometry where applicable.

### Inline UI density QA

Generated inline UI images must not turn a section into a whole-app collage. The current contract requires one primary screen, matrix, workflow board, or control artifact, with no more than three visible columns, six major rows/cards/buttons/chips, and two callout arrows or highlight overlays. If a prompt asks for every control, KRI, owner, evidence state, escalation, and remediation screen at once, the prompt is wrong before generation. Pick one selected scenario or row and show one or two supporting relationships.

Any generated inline image with seven-column tables, 40+ visible UI controls, duplicate table-and-card summaries, or multiple downstream mini-screens fails `focused_single_screen_composition` and must be regenerated before upload.

Icon-only lifecycle diagrams, pictogram grids, and generic symbol clusters also fail the inline standard. They can pass attachment-id, freshness, dimensions, and alt checks while still missing the section anchor. A meaningful inline image must show one focused surface that proves the anchor: a workflow board, matrix, product screen, control artifact, or selected step. If the visual is only a set of icons and labels, it fails `specificity_anchor_identifiable` and `focused_single_screen_composition`.

If a human is used in a framework or control inline image, the human is supporting context only. Reject giant edge-crop people, hands, tablets, or props that cover the primary UI surface or become the dominant subject. The artifact has to carry the image.

No precision artifact fallback. No documented fallback. No escape hatch. Framework, workflow, and comparison inline images must pass the same post-generation QA AND `verify_inline_image_quality.py` as every other inline. If two prompt-only generations fail, regenerate with a corrected brief and prompt. Keep iterating until the image passes. If iteration cannot reach the bar, emit `DEMAND_PAGE_FAILED: <slug> inline_quality_unrecoverable` and stop. Shipping a low-quality image because the model is hard to wrangle is forbidden. Quality is non-negotiable.

### Inline logo policy

Inline images do not have a YourCompany logo insertion path. Do not add,
patch, overlay, mask, composite, or repair logos, wordmarks, UI chrome, panels,
or text after generation. The deprecated helper
`yourcompany/scripts/composite_inline_logo.py` intentionally exits with an
error for inline work.

For YourCompany screenshot replacements, use `screenshot_replacement_inline`
with the Product Screenshot Replacement prompt grammar: variant, current YourCompany
concept, primary action, surface type, inner-zone primitives, allowed copy
strings, and human context. The output is still one whole generated image. If a
YourCompany logo, chevron, wordmark, reserved logo slot, or repaired logo area appears,
reject and regenerate the whole image or replace the slot with an approved
source visual.

## Spreadsheet Operating Model

### Primary sheet

Master sheet:
- `YourCompany Website Master Content Database`
- sheet id: `GOOGLE_FILE_ID`

Primary tabs in active use:
- `Blog Posts`
- `Core Pages`
- `Demand Pages`
- `Landing Pages`
- `BOFU`

Separate refresh queue sheet currently in use:
- `Demand Page Refresh`
- sheet id default in picker: `GOOGLE_FILE_ID`

### Tab ownership

`Blog Posts`
- lifecycle rows are created and maintained by `blog-sheet-upsert.py`
- refresh queue semantics are owned by `blog-refresh-pick.py`
- page-performance may write `gsc_*`, `ga_sessions`, `last_updated`, and `perf_*`
- every seeder must classify URLs via `yourco_url_classifier.assert_blog_post_url` before stamping `content_family = blog`. See "Blog Posts seeder filter contract" under Writeback Rules by Workflow.

`Demand Pages`
- published lifecycle rows are maintained by the demand-page skill upsert helper
- planned demand rows may be maintained manually by humans
- page-performance may write `gsc_*`, `ga_sessions`, `last_updated`, and `perf_*`
- inbound-link attribution lives in `internal_links_from` as a newline-delimited, deduplicated set of canonical source URLs
- the legacy tracker sheet id `GOOGLE_FILE_ID` is a redirect stub for this purpose; blog and page publish workflows must write inbound-link attribution to the master `Demand Pages` tab instead

`Core Pages`
- inventory rows are maintained manually or through explicit migration and crawl tasks
- source rows may come from `YourCompany Core Pages - WIP`, homepage nav/footer crawl, and YourCompany page/use-case sitemaps
- current tab schema: `content_key`, `title`, `content_family`, `subtype`, `status`, `current_or_future`, `source_status`, `nav_location`, `canonical_url`, `target_slug`, `published_url`, `wp_object_id`, `wp_draft_url`, `published_date`, `google_drive_link`, `tier`, `lastmod`, `crawl_source`, `source_sheet_id`, `source_tab`, `source_row_id`, `root_section`, `audience`, `notes`, `last_updated`
- use `content_family = core`
- use `content_key = CORE-<normalized-slug>`
- use `subtype` to separate `homepage`, `site_nav`, `legal_trust`, `partner`, `product`, `platform`, `industry`, `team`, `use_case`, `customer_hub`, `case_study`, `partner_spotlight`, `comparison`, `site_page`, and `customer_page`
- this tab is an inventory surface. Do not let it become the operational queue owner for blog refresh, demand-page refresh, BOFU creation, landing-page creation, or live publish workflows
- if a URL already belongs to `Blog Posts`, `Demand Pages`, `Landing Pages`, or `BOFU`, do not duplicate it in `Core Pages`; move ownership to the correct content-family tab and keep `Core Pages` limited to true core/nav/footer/product/platform/legal pages plus non-overlapping discovered inventory rows

`BOFU`
- hub and child lifecycle rows are maintained by `upsert_master_bofu_row.py`
- queue claiming semantics for future rows are owned by `bofu-page-pick.py`

`Demand Page Refresh`
- refresh queue semantics are owned by `demand-page-refresh-pick.py`
- the runner writes runtime state like `refresh_status`, `last_run_id`, `backup_path`, `draft_url`, `last_refresh_at`, and `log`

### Shared lifecycle fields

Common meaning across content tabs:
- `status`: current content lifecycle state for that lane
- `current_or_future`: `current` when live, `future` when planned or draft-phase
- `priority`: editorial or execution priority, usually `P0` through `P3`
- `content_key`: stable row key for that content object
- `target_slug`: normalized target path
- `wp_object_id`: WordPress object id when the object exists
- `wp_draft_url`: current draft or editor URL when relevant
- `published_url`: live URL when published
- `published_date`: live publish date
- `source_sheet_id`, `source_tab`: row provenance metadata

### Blog refresh fields

On `Blog Posts`, refresh queue behavior is controlled by:
- `refresh_status`
- `refresh_reason`
- `refresh_priority`
- `refresh_due_date`
- `refresh_completed_on`
- `content_shape` (column BC)

Eligibility for `blog-refresh-pick.py next`:
- `refresh_status` in `''`, `pending`, or `failed`
- and `refresh_due_date <= today`

The picker writes:
- on claim: `refresh_status = in-progress`
- on success: `refresh_status = completed`, set `refresh_completed_on`, clear `refresh_due_date`
- on fail: `refresh_status = failed`, update `refresh_reason`
- on skip: `refresh_status = skipped`, update `refresh_reason`

The picker reads (does not write):
- `content_shape` via `blog-refresh-pick.py content-shape <url>`. The cron wrapper threads this into the agent prompt and the verifier's `--content-shape` flag.

`content_shape` values: `prose`, `listicle`, `q-and-a-listicle`, `step-by-step`, `framework`. Operator-set; backfilled by `x_System/Skills/marketing/websites/yourcompany/scripts/blog-refresh-backfill-shape.py`. Drives the listicle inline-image gate and the listicle decision-table requirement. Empty falls back to a regex heuristic for backwards compatibility.

The blog-refresh verifier uses `content_shape` in three checks:
- `inline_images_for_listicle` requires one inline image per H2 entry when shape is `listicle` or `q-and-a-listicle`
- `inline_image_era_mismatch` fails when a freshly uploaded hero is paired with inline images more than 12 months older (image-audit Default-Replace Trigger #5, deterministic). The same narrow search-preservation exception applies to this check, `inline_image_min_filesize`, and `inline_person_is_bw` only when the page has verified Google Images clicks in the audited 90-day window and every offender is proven against the backup to retain its exact URL, filename, alt text, and reading order. Evidence failure, changed assets, and newly introduced old images still fail closed.
- `content_shape_h2_tripwire` fails closed when the sheet says NOT-listicle but the H2 pattern strongly suggests one

This is the blog-side equivalent of the demand-page-refresh `archetype` column: a sheet-set classification that drives lane-specific verifier behavior, replacing brittle run-time H2 inference.

Important:
- `blog-sheet-upsert.py` never touches refresh columns
- refresh columns are owned by the refresh cron path
- `content_shape` is owned by the operator and the backfill script; the cron path reads but does not write it

### Hero sidecar persistence

Hero PNGs produced by `render_blog_header.py` carry a sidecar JSON describing the B2 composite parameters (template_type, variant, circle_center, paste_xy, title_text, subtitle_text, alt_text, subject_brief, post_title, output_sha256). Pre-publish, the sidecar lives at `/tmp/<stem>.json`. It stays there: a media description is public, so it is never uploaded. Checks that need it read the local file and skip with "no sidecar" when it is gone.

The Context loader at `blog-refresh/verifier/context.py` fetches the oldest WP revision body and exposes it as `ctx.original_body` plus a `ctx.refresh_count` count, used by the new `body_preserves_original_terms` check to catch cumulative drift across refreshes.

### Content-only bridge metadata completion

The hosted `yourco-wordpress` MCP does not expose post `author`, `date`, `date_gmt`, media `description`, or cleanup operations, but blog refresh requires those fields for case-study/guest-post date preservation, author preservation, hero sidecar verification, and safe staging cleanup. The guarded local bridge at `x_System/Scripts/http_mcp_bridge.py` therefore appends four narrow tools:

- `update_ai_post_metadata`: author/date/date_gmt only, never status, slug, visibility, users, roles, settings, themes, plugins, or redirects
- `update_ai_media_description`: media description only, used for sentinel-wrapped hero provenance
- `trash_ai_post_draft`: moves a post to trash only after a fresh read proves its current status is `draft`; refuses live, pending, future, private, and already-trashed posts
- `delete_ai_orphan_media`: permanently deletes only an unattached media item whose filename matches the caller-supplied expected prefix; refuses attached or mismatched media

Both tools run through the existing `yourco-wordpress` bridge, use the approved Keychain credentials, and remain inside granted content-type operations. The bridge still hides and refuses every non-content tool. Codex user config must include the `mcp_servers.yourco-wordpress` stdio bridge entry so Claude Code and Codex have parity.

### Blog-refresh verifier inventory

The verifier registry includes these deterministic checks:

| Check | Catches |
|---|---|
| `title_body_coherence` | Body has drifted away from the title's distinctive terms (the title-body identity gap) |
| `body_preserves_backup_terms` | Current draft preserves <40% of the backup body's distinctive terms (refresh became a rewrite) |
| `body_preserves_original_terms` | Current draft preserves <30% of the oldest WP revision's distinctive terms (cumulative drift across N refreshes) |
| `hero_overlay_title_match` | Hero overlay text drops the title's anchor bigram (hero is unrelated to post identity) |
| `hero_subject_in_circle` | B2 composite misaligned the subject; <70% of subject pixels inside the template circle |
| `hero_image_qa` | Hero edge crops, bottom flush, title word count, and template_type/variant declared in sidecar |
| `hero_alt_text_set` | WP media alt_text empty, too short, or just the slug/title (accessibility + SEO miss) |
| `hero_no_orphan_uploads` | Multiple `blog_hero_final_*` uploads in the run window where a non-featured candidate is abandoned. A candidate attached to another live post or staging draft through the WordPress media `post` field is valid and must never be proposed for deletion. |

Additional failure conditions:
- `hero_face_quality` also fails when 8+ medium holes (>=50px each) totaling >=400px appear (catches noisy AI generations that escape the SIGNIFICANT_HOLE_MIN floor)

### Wrapper hardening

`run-blog-refresh.sh`:
- Substitutes real verifier counts (`VERIFIER_PASSED_PLACEHOLDER`/`VERIFIER_TOTAL_PLACEHOLDER`/`VERIFIER_SKIPPED_PLACEHOLDER`) into the Slack root draft from the post-publish tripwire JSON output. The hardcoded "11/11 PASS" and "15/15 PASS" lines are gone.
- Retry path trashes orphan `blog_hero_final_*` uploads from the failed attempt before the next attempt fires, preventing media-library accumulation across retries.
- `hero_no_orphan_uploads` and the wrapper retry cleanup both inspect the WordPress media `post` field before classifying or deleting a slug-matched candidate. This prevents staging validation or rollback cleanup from treating the canonical live hero as disposable when both objects were modified in the same run window.
- Tripwire retry prompts parse `failed_checks` from the saved tripwire JSON before the temporary file is removed, so the recovery agent receives the exact failed check names instead of `unknown checks`.
- Orphan cleanup deletes only unattached slug-matched hero media. Any media object with a nonzero WordPress `post` parent is preserved, including media attached to the current post, even if a featured-media refetch is temporarily unavailable after rollback.

### Demand-page refresh fields

The `Demand Page Refresh` queue uses these columns:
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

Eligibility for `demand-page-refresh-pick.py next`:
- `refresh_status` is not `running` or `completed`
- and `scheduled_date <= today`

The picker writes:
- on claim: `refresh_status = running`, `last_run_id`, plus inferred `slug`, `url`, and `primary_keyword` when blank
- on success: `refresh_status = completed`, `backup_path`, `draft_url`, `last_refresh_at`
- on failure: marks row failed through the runner path and appends to `log`

Current human-required trigger:
- `scheduled_date`

### BOFU queue fields

The `BOFU` picker treats these rows as eligible:
- `content_family = bofu`
- `current_or_future = future`
- `scheduled_publish_date` is nonblank and on/before today in the owner's time zone
- `published_url` blank
- `published_date` blank
- `status` in `planned`, `draft_ready`, or `failed`
- `research_status != reclassified`

Additional BOFU queue guardrails:
- child rows only run when the parent hub row is already `published`
- hubs sort ahead of children in the due queue
- if the target URL already returns `200`, the row is skipped from claim

The picker writes on claim:
- `status = in-progress`
- `refresh_status = running`
- `last_updated = today`

The picker writes on success:
- `status = published`
- `current_or_future = current`
- `published_url`
- `published_date`
- `refresh_status = completed`
- `refresh_completed_on = today`
- `last_updated = today`

The picker writes on failure:
- `status = failed`
- `refresh_status = failed`
- `refresh_reason`

BOFU rows also use:
- `bofu_row_type`
- `hub_slug`
- `hub_id`
- `parent_hub_title`
- `parent_hub_url`
- `cluster_name`
- `research_status`
- `working_doc`

Use `research_status` and `notes` to mark reclassification decisions when a row should not advance in BOFU.

Current human-required trigger:
- `scheduled_publish_date`

### Performance fields

The page-performance system writes:
- `gsc_clicks`
- `gsc_impressions`
- `gsc_ctr`
- `gsc_position`
- `ga_sessions`
- `last_updated`
- `perf_last_checked_at`
- `perf_report_path`
- `perf_update_date`
- `perf_index_status`
- `perf_verdict`
- `perf_summary`
- `perf_ga_trend_30d`
- `perf_gsc_trend_30d`
- `perf_rank_trend_30d`
- `perf_winner_queries`
- `perf_loser_queries`
- `perf_next_check_on`

Current v1 coverage:
- `Blog Posts`
- `Demand Pages`

### Readback rule

After any sheet write:
- read the row back
- verify the fields that were meant to change
- do not report success without readback

## Writeback Rules by Workflow

### Blog creation

Use:
- `x_System/Skills/marketing/websites/yourcompany/scripts/blog-sheet-upsert.py`

Write at:
- draft creation
- every meaningful draft edit
- after publish

Do not touch:
- refresh queue fields

#### Blog Posts seeder filter contract

Any seeder that writes a row to the `Blog Posts` tab (regardless of source sheet) MUST classify the URL through `x_System/Skills/marketing/websites/yourcompany/scripts/yourco_url_classifier.py` before stamping `content_family = "blog"`. This is a hard contract. The blog-refresh cron pool reads exclusively from `content_family = blog` rows, so silent mis-classification breaks unrelated workflows.

The classifier provides two layers:

1. URL-pattern fast-fail via `assert_blog_post_url(url)`. Raises `NonBlogURLError` for any URL that starts with a known non-blog prefix or has a multi-segment slug. This is the cheap, no-network guard. Every seeder must call it.
2. Optional WP REST verification via `verify_wp_post_type(slug, auth)`. Resolves the slug against `/wp-json/wp/v2/posts?slug=<slug>` and returns `'post'` only if the slug is a real blog post. Use when the URL passes pattern inspection but the slug may not exist as a published `post`-type entry.

URL prefixes that are NEVER blog posts on company.example (the canonical list is `NON_BLOG_PREFIXES` in `yourco_url_classifier.py`; keep this manual in sync if that list changes):

- `/category/`, `/tag/`, `/author/`, `/page/` (WP archives and pagination)
- `/checklist/` (YourCompany Checklist post-type, the public workflow library)
- `/use-cases/`, `/use_cases/` (custom post type)
- `/teams/`, `/industries/`, `/features/` (Landing Pages tab territory)
- `/hub/` (BOFU tab territory)
- `/templates/`, `/help/` (template gallery and docs)
- `/partners/`, `/product/`, `/platform/` (Core Pages territory)
- `/yourcompany-vs-` (comparison family, Landing or BOFU territory)
- `/request-demo`, `/pricing`, `/enterprise`, `/security`, `/compliance`, `/jobs`, `/about`, `/sitemap`, `/wp-` (singletons or system paths)

A real blog post lives at `/<slug>/` with a single path segment and no leading section prefix. Any URL with an internal `/` after stripping leading and trailing slashes is suspicious for a Blog Posts row.

Live wiring:
- `x_System/Skills/marketing/websites/yourcompany/scripts/blog-sheet-upsert.py` aborts with exit code 2 if the WP post type is not `post` or the candidate URL fails `assert_blog_post_url`.
- `Efforts/YourCompany/Marketing/scripts/rebuild_master_landing_tab.py` carries a defensive `_assert_no_blog_rows` check, since this script is the canonical `source_sheet_id = page-level-seo-audit` audit-CSV ingest template and is the most likely script to be copy-pasted for a Blog Posts seeder. Any clone for the Blog Posts tab must wire the classifier before it stamps the family.

If you are introducing a new Blog Posts seeder (audit CSV, sitemap scrape, Ahrefs export, etc.), the contract is:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path("__HARNESS_HOME__/x_System/Skills/marketing/websites/yourcompany/scripts")))
from yourco_url_classifier import assert_blog_post_url, NonBlogURLError

for url in candidate_urls:
    try:
        normalized = assert_blog_post_url(url)
    except NonBlogURLError as exc:
        skipped.append((url, str(exc)))
        continue
    # safe to stamp content_family = "blog" for `normalized` here
```

Filter audit-driven imports to `Blog Posts` by post type at the seeder boundary. Mark existing non-blog rows, such as `/category/` archives and `/checklist/` post-type pages, as `content_family = non-blog`.

### Blog refresh

Owns:
- refresh queue fields in `Blog Posts`

May also indirectly change post metadata in WordPress, but the queue contract is the main sheet write surface.

### Demand-page creation

Use:
- `x_System/Skills/marketing/websites/yourcompany/demand-page/scripts/upsert_master_demand_row.py`

The demand-page upsert helper routes every Sheet read, update, and append through
the reviewed `gws_fallback.gws_run()` transport. Do not restore raw `gws`
subprocess calls. The raw command is blocked as `route_not_reviewed` in
unattended runs.

After publish:
- update or append the `Demand Pages` row
- verify readback

### BOFU creation and planning

Use:
- `x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/upsert_master_bofu_row.py`

The BOFU upsert helper routes every Sheet read, update, and append through the
reviewed `gws_fallback.gws_run()` transport. Do not restore raw `gws` subprocess
calls here. The raw command is blocked as `route_not_reviewed` in unattended
runs, while the shared fallback uses the approved work-profile headless guard.

Use the helper for:
- new hubs
- new children
- planned rows
- reclassification notes on existing BOFU rows
- queue rows scheduled for the BOFU cron

When the BOFU cron publishes a row end to end, it also writes:
- `status = published`
- `current_or_future = current`
- `published_url`
- `published_date`
- `refresh_status = completed`
- `refresh_completed_on`
- `wp_object_id`
- `wp_draft_url`
- `last_updated`

BOFU metadata limitation:
- A published BOFU child with a valid `featured_media` attachment can render the correct hero image in body while the page-level `og:image` meta remains the site's generic image.
- The live BOFU MCP schema exposes `seo.title`, `seo.description`, and `featured_media`, but does not expose a writable Open Graph image field.
- Treat this as a BOFU template or SEO-layer limitation. Record it in UAT, but do not use thin REST workarounds to mutate BOFU metadata outside the MCP path.

BOFU inline-link limitation:
- Child content fields declared as `plain_text`, including `section_2.description` and FAQ answers, strip anchor tags at render time even when the validator accepts the payload with an HTML warning.
- When a collision guard requires a child to reference a broader root demand page, preserve the full canonical URL in natural copy so the destination survives rendering. Do not use a thin REST workaround or claim that the current template produced a clickable anchor.

BOFU child rendered-UAT warning:
- Headless Chrome can report `Cannot read properties of null (reading 'setAttribute')` from `wp-rocket/assets/js/wpr-beacon.min.js` on published BOFU child pages. Check whether the same exception appears on a sibling page and the parent hub.
- Record the exact stack in UAT and distinguish it from content-script failures. The page can still render completely, load its hero, preserve all content and links, and pass desktop and mobile layout checks.
- Treat child-template or WP Rocket issues as outside the scope of BOFU content changes. Do not attempt a plugin, theme, or thin REST workaround. Refer remediation to the person who runs the website.

### Page performance

Use:
- `x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/upsert_page_performance.py`

Default behavior:
- dry-run unless explicitly applying

## QA and Publish Safety

Shared rules:
- draft first
- do not edit the live published object in place while preparing a draft or refresh
- use lane-specific verifier rules where they exist
- preserve carry-forward fields required by that surface
- verify sheet readback after lifecycle writes
- check for a slug collision before updating any live page, and confirm the slug in the tool response is unchanged afterwards

Internal-link completion gates:
- an alternatives page, or any comparison-category demand page, is not done until it is linked both ways with the Alternatives hub at `https://company.example/alternatives/`, verified in the rendered HTML on both sides. Canonical rule: `demand-page/SKILL.md`, section "P0: Alternatives hub linkage is a completion gate"
- a live page shipped without its hub linkage is an orphan and earns nothing.

Slug collision hazard:
- a stale unpublished draft sharing a live page's slug will steal that slug during an update, pushing the live page to a `-2` URL and 404ing the original. Search for duplicate drafts first, park the draft's slug, then edit.

Deterministic verifier surfaces:
- blog refresh: `blog-refresh/verifier/verify.py`
- demand-page creation: `demand-page/verifier/verify.py`
- demand-page refresh: `demand-page-refresh/verifier/verify.py`
- case-study blog flow has its own verifier

Tripwire or rollback surfaces:
- blog refresh tripwire can revert to draft
- demand-page refresh tripwire restores from saved backup
- demand-page create tripwire marks failure and may revert through the wrapper path
- BOFU create tripwire trashes the just-published BOFU object through the BOFU REST surface

Image QA ownership:
- every page follows `references/image-system.md`; pages being refreshed also use the image audit reference
- a list shows a tool only with a real capture the owner may use, and treats every tool alike

Slack automation path:
- blog refresh uses the auto-approved Slack helper for its bounded routine publish updates
- demand-page create uses the auto-approved Slack helper for `#marketing-demand-page`
- Keep BOFU creation notifications off until the owner approves the Slack helper and destination channel
- do not send routine publish notifications through MCP Slack tools

## Auditing Past Runs (WP Revision History)

Use this whenever you need to verify what a prior cron run, refresh, or manual edit actually changed on a published YourCompany page or post. Applies to every WordPress-backed surface in this system: blog, blog refresh, demand pages, demand-page refresh, landing pages, BOFU pages, battle pages.

### Source of truth

WordPress is the system of record for what changed and when. The cron queue (`blog-refresh-queue.json`, the master Sheet refresh columns, etc.) records what the cron *intended* to do. The two can disagree, and when they do, WordPress wins.

### How to read it

WP REST API, Basic Auth using WordPress application-password credentials (via `get-secret.sh`):

- `GET /wp-json/wp/v2/posts/<id>` for current state (date, modified, status, featured_media, categories, author).
- `GET /wp-json/wp/v2/posts/<id>/revisions` to list revisions.
- `GET /wp-json/wp/v2/posts/<id>/revisions/<rev_id>` for one revision in full.
- `GET /wp-json/wp/v2/pages/<id>` and `/pages/<id>/revisions` for non-blog post types (demand, landing, use-case, battle).
- `GET /wp-json/wp/v2/media?parent=<id>` to trace hero or inline-image uploads tied to a post.

For blog audits, prefer the helper:
- `python3 x_System/Skills/marketing/websites/yourcompany/scripts/wp_post_audit.py --post-id <id> --revisions`
- `... --diff <revA>,<revB>` for a word-level diff
- `... --save-bodies <dir>` to dump every revision's HTML for offline diffing

The same script works against any post type by changing the endpoint inside the helper, but at the time of writing it targets `/posts/`.

### Caveats every auditor needs to know

1. **Metadata-only edits do not produce a revision row.** WordPress only writes a revision when title, excerpt, or content changes. A run that touches only `date`, `featured_media`, `categories`, `author`, or `status` will move the post's `modified` timestamp but leave no revision. If the queue says completed but no revision exists, this is the most likely explanation.
2. **Revisions can be pruned.** `WP_POST_REVISIONS` caps how many are retained. Missing revision does not prove the run did not happen.
3. **Revision objects do not always carry `featured_media`.** Trace hero swaps via the `wp-image-XXXXX` class on the inline `<img>` inside the rendered content, or via the media listing.
4. **Body comparisons must normalize whitespace and strip HTML comments** before hashing or diffing. The helper script does this; inline code should do the same.

### Triage pattern when a run looks wrong

Use this sequence when the queue, the Slack notification, and what is on the live page disagree:

1. List revisions for the post. Map each revision date to a cron run window.
2. Cross-reference with the queue (`blog-refresh-queue.json` git history) and the master Sheet refresh columns.
3. If queue says completed on day X with no revision for day X: the run probably touched only metadata, OR (less likely) the revision was pruned. Check the post's `modified` value and the media library for hero uploads that day.
4. If the queue has a `failed` row with `refresh_reason=exit_code_0` (script exited 0 but the wrapper marked failed): a revision will usually exist for that run, meaning the WP write succeeded and the failure is downstream (post-publish gate, Slack notification, verifier).
5. If a `failed` row was followed by another full refresh, diff the two revisions to see the *incremental* change set, not the full change set against the original.

For example, when a queue shows multiple retry runs over a few days while WordPress holds fewer revisions, diffing those revisions is the only true record of what each retry changed.

## Performance Analysis Rules

Use the page-performance skill for authoritative page-level growth checks:
- `x_System/Skills/marketing/websites/yourcompany/page-performance/SKILL.md`

Google data helper:
- `x_System/Skills/utilities/api/google-search-performance/SKILL.md`
- wrapper script:
  - `python3 x_System/Skills/utilities/api/google-search-performance/scripts/fetch_page_metrics.py --url <url> --pretty`

Ranking-query preservation guard:
- `x_System/Scripts/seo_ranking_query_guard.py` reads the direct Google Search Console API first.
- If the host's Google SEO OAuth path is unavailable, it falls back to the zero-unit Ahrefs GSC Insights `gsc/keywords` endpoint for the connected YourCompany project (`<ahrefs-project-id>`). This is connected Search Console evidence, not Ahrefs organic-keyword estimation.
- Both sources use the same URL, date window, impression floor, position ceiling, and top-query limit. If both sources fail, the guard still fails closed.

### Source-of-truth hierarchy

1. URL Inspection result, when available, for indexation
2. GSC page metrics for search visibility and query movement
3. GA4 organic landing-page sessions for page traffic direction
4. Ahrefs for external ranking direction and current keyword context
5. master-sheet metadata for publish date, refresh date, and row identity

### How to judge whether a page is growing

Check:
- is it indexed or at least visible in GSC
- are impressions rising or falling
- are clicks rising or falling
- is GA4 organic traffic rising or falling
- are rankings improving, flat, or slipping
- which queries are winning or losing

Use the page-performance verdicts:
- `early-positive`
- `early-neutral`
- `watch`
- `declining`
- `needs-investigation`
- `data-gap`

Interpretation rules:
- rising impressions with visibility is an early positive, even if clicks are still small
- falling GA4 sessions and falling GSC clicks together is decline
- not indexed or not visible after a meaningful interval is `needs-investigation`
- if the underlying sources are missing or incomplete, use `data-gap`

### GSC 401 and retired feed exclusions

Do not treat every new-reason email as indexable page loss. Verify the live GSC
example composition and the public end assets before starting recovery.

- A domain-level `Blocked due to unauthorized request (401)` report may list
  authenticated API routes (e.g. `api.company.example`) with
  documentation-style placeholder identifiers and authenticated WordPress
  REST routes. Protected API and REST routes are expected exclusions unless a
  public HTML page or intended public document enters the bucket.
- A URL-prefix `Not found (404)` report may list retired per-template
  `/feed/` URLs returning 410 with `X-Robots-Tag: noindex, nofollow`, while
  the parent pages return 200, and neither the section sitemap nor the
  root sitemap includes `/feed/` URLs.
- Do not click `VALIDATE FIX` when the intended after-state remains 401 or 410.
  Monitor example composition instead. Escalate if a parent page fails, a
  sitemap includes a 4xx URL, or a user-facing URL appears in the 401 set.
- Keep intentionally retired feed URLs separate from restored-page reindexing
  queues. A 410 feed is not a candidate for sitemap submission or Request
  Indexing.

### Metrics discipline

- GSC and GA4 are the authoritative growth sources for page-level website performance
- Ahrefs is directional support, not the sole truth
- sheet values are a cached reflection of recent runs, not a replacement for live Google reads
- Blog-refresh measurements use the fixed-window evidence contract in `blog-refresh/reference/measurement-evidence.md`. Missing baselines, missing metrics, incompatible scope and incomplete GSC dates remain unknown. Keep due, attempted, verified, partial and unavailable checks separate; consume a horizon only after a verified comparison. Preserve historical observations, and report delivery independently from measurement. A readable, valid ledger with no due checks verifies a measurement no-op, while unresolved reporting gaps retain warning status. An unreadable ledger means eligibility unknown.

## Maintenance Contract

Update this file whenever any of these change:
- a YourCompany website cron or runner
- a queue picker contract
- a sheet tab or field ownership rule
- a verifier or tripwire expectation
- a routing rule between demand, BOFU, landing, and blog
- a page-performance source or verdict rule

Same-edit rule:
- if you add a new YourCompany website skill, content type, queue, tab, verifier, runner, or routing rule, update this file in the same edit
- do not treat this update as optional cleanup or follow-up work

If a child skill starts contradicting this file on cross-system behavior:
- update the child skill immediately
- do not fork the rules

Use this marker phrase in YourCompany website skills:
- `Mandatory shared context: yourcompany/references/website-content-operations.md`

That marker is the grep target for future drift audits.
