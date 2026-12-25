---
name: site-b-blog-refresh
description: "Targeted refresh workflow for existing site-b.example blog posts. Use for title/meta refreshes, dead-link fixes, intro rewrites, section patches, internal links, FAQ block updates, and hero/inline photo-realistic image refreshes within the existing article."
argument-hint: "[post url or slug or id] [refresh scope]"
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Bash, mcp__bm-wordpress__*
deps: [marketing/websites/site-b, marketing/create/image, utilities/api/discord-api]
version: 1.0
last_updated: 2026-09-05
---

# site-b Blog Refresh Sub-Skill

Targeted refresh of an existing site-b.example blog post. The URL stays the same. The core topic stays the same. The body is modernized within a strict refresh envelope.

This skill is a coordinator. It owns scope, preservation policy, draft editing, and final QA. It delegates link/image/editorial audits to parallel specialist sub-agents before editing begins.

## Mandatory shared context

Before any refresh work, read in order:

1. `x_System/Skills/marketing/websites/site-b/SKILL.md` (parent site skill, MCP source of truth)
2. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/wordpress-draft-ops.md` (MCP plus WP REST hybrid recipes)
3. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/image-system.md` (useful asset selection, encoding, upload and visual QA)
4. `x_System/Skills/marketing/websites/site-b/reference/editorial.md` (the site's editorial guidance, author byline, FAQ rules, intent-led heading, external citation policy, internal linking, intro hook style)
5. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/refresh-envelope.md` (refresh-only envelope limits, removal triggers, preservation ledger)
6. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/tool-and-link-refresh.md` (link audit, internal linking targets, external citation policy)
7. `Efforts/YourCompany/Marketing/site-b-voice.md` (the owner's voice brief, if configured)

## Outcome-led selection

Use the 28/56/90-day baseline and cohort rules in shared editorial. Prioritize actionable technical defects, verified relevant losses, near-winning queries and conversion opportunity. A page is not eligible merely because it is old. Outlier siblings need minimum evidence and an original contribution; send briefs to research using the unified `Blog Posts` contract, never create a duplicate queue.

## Core rule

Refresh when an evidenced improvement is useful. Choose leave alone when the page already satisfies its task, or propose consolidation when intent overlaps. Preserve a working live page while preparing changes.

Keep the work inside a true refresh:
- preserve the article's identity (title, slug, topic, useful examples and task-serving structure)
- modernize what is weak, broken, or outdated (links, dates, stale tool references, image style)
- do not drift into article replacement

If a post is weak, apply the highest-leverage refresh possible within the refresh envelope. Do not skip the refresh because deeper weaknesses exist.

## Use / don't use

Use when:
- the URL stays the same
- the core topic is still correct
- useful original material can be preserved while satisfying the same task
- the request is to refresh, tighten, update, fix, or modernize an existing post

Do not use when:
- the post needs a new angle, new target keyword, and a new section structure
- the request is really a different article hiding inside an old slug
- the post is a QuickBooks vendor-instruction post AND the request is a structural overhaul (see QuickBooks Lane Rule)

## Instruction priority

Apply in order:
1. Protect live-post integrity
2. Protect draft data integrity
3. Preserve factual accuracy and current relevance
4. Preserve strong original editorial value (FAQ block, intent-led heading, question-anchored sections)
5. Improve the highest-leverage weak or outdated material
6. Stay inside refresh bounds
7. Tighten only after preservation and modernization decisions are complete
8. If preservation and tightening conflict, preserve
9. If deeper improvement would exceed refresh scope, stop at the best valid refresh inside the envelope
10. If the draft becomes flatter, thinner, or more generic than the original without strong justification, fail QA

## Preservation bias

- preserve the original title unless explicitly asked to change it
- preserve the original canonical slug unless explicitly asked to change it
- preserve useful answers, remove redundant FAQs and synchronize any schema
- preserve a definition opener only where it serves the intent
- preserve headings that help complete the task
- preserve internal links to other Site B posts where still relevant
- preserve product widgets and product identifiers (e.g., SKU codes) in the top banner and bottom grid
- replace only what fails relevance, accuracy, quality, or operational checks

## Voice, attribution and structure

`reference/editorial.md` is the single source for intent-led length/headings, optional FAQs, claim-level sources, truthful attribution and dates, useful assets, canonical consistency and outcome tracking. Preserve useful original value, not arbitrary formatting counts.

## QuickBooks Lane Rule

QuickBooks-specific posts (those in category `quickbooks` slug, id `<categoryId>`) are vendor instruction content, not thought leadership. They get a simpler refresh template:

- No mandatory FAQ block (the post is a procedure, not an explainer)
- Step-by-step body structure preserved
- Screenshots welcomed and refreshed (subject to image-system.md photo-realistic rules where applicable)
- Intent-led heading not required
- Voice stays utility-procedural, not authoritative-explainer

The agent detects this lane by checking the post's categories from `get_ai_post_draft`. If `quickbooks` slug appears, set `LANE: quickbooks` in the manifest and apply the simpler template. Otherwise default to the standard lane.

## Anti-patterns

These are failure modes the verifier checks below exist to prevent.

**Article identity erasure.** The post title promises one thing, the body delivers something else. The verifier check `title_body_coherence` requires the title's most-distinctive bigram to appear in the body.

**Cumulative drift across refreshes.** Each refresh looks reasonable compared to the prior one but the post has drifted far from where it started over N refreshes. The original-body check (`body_preserves_original_terms`) compares against the oldest WP revision retained.

**Redundant FAQs.** Retain useful answers; remove repetition and keep any schema aligned with the final visible section.

**Misleading visual evidence.** A generated image must not impersonate a real product screenshot or testing evidence. Use real UI and readable instructional diagrams.

**UI on bezel or laptop lid.** The image model paints UI elements on surfaces that aren't displays. The image skill enforces this in prompts; verifier check `inline_no_uipattern_on_lid` is the deterministic backstop.

**Screen on the back of the laptop.** A generated hero image showed the display facing the camera while the person sat behind the lid. Pixel checks cannot see this. `scripts/site_b_image_qa.py` now runs `scripts/site_b_device_anatomy_qa.py`, a vision judge, on the hero and every inline image before upload. It fails on screens facing away from the user, extra or merged keyboards or screens, warped displays, UI on non-display surfaces and malformed hands on devices. A FAIL or judge ERROR blocks upload: regenerate with a stricter prompt (state the hinge side, which way the display faces, and a three-quarter or over-the-shoulder camera), never repaint.

**Mangled text on screen UI.** Mode 2 (labeled UI) requests that come back with gibberish text. Verifier check `inline_screen_text_legibility` runs Tesseract OCR on the detected screen region for Mode 2 images only.

**Distracting product card.** Remove a mid-article card when its placement interrupts the task; preserve relevant functional widgets and document the decision.

- Support each material factual claim with a verified source and claim ledger; citation count alone is not proof.

**Refresh meta-commentary leaked.** "The original article said X", "This refresh updates Y", preservation ledger sections dumped into the body. Verifier check `no_refresh_meta_commentary` scans for these patterns.

**Empty `alt_text` on hero or inline images.** Accessibility violation and missed SEO. Verifier checks `hero_alt_text_set` and `inline_alt_text_set` enforce non-empty alt text >= 10 chars.

**Orphan media uploads.** Multiple test or rejected images uploaded in the same run window, only one used. Verifier check `hero_no_orphan_uploads` flags these. The backup script also cleans them up before retry.

**Unhelpful images.** Preserve useful legible assets and replace or remove misleading/decorative clutter. No image count preservation quota.

## Queue source of truth: Google Sheet

If you use Google Sheets for the queue, use the configured content database and blog posts tab (`GOOGLE_FILE_ID`, sheet).

Refresh-relevant columns:

| Column | Lifecycle |
|---|---|
| `refresh_status` | Empty or `pending` ready to be picked. `in-progress` picker has claimed. `completed` finished. `failed` transient error (still eligible if due_date <= today). `skipped` permanent fail, no auto-retry. `none` never refresh |
| `refresh_priority` | `P0`/`P1`/`P2`/`P3`. Lower number = higher priority. Primary tiebreaker |
| `refresh_due_date` | ISO date. Picker eligibility = `due_date <= today`. Picker clears on `complete` |
| `refresh_completed_on` | ISO date. Set by picker on `complete`. Audit trail |

Picker (`scripts/picker.py`) eligibility filter for `next`: `refresh_status in {'', 'pending', 'failed'}` AND (`refresh_due_date <= today` OR `refresh_due_date` empty). Sort P0 first, then evidenced opportunity, inherited P1-P3, then stable date/slug tie-breakers. Missing measurements are unavailable, not a zero-performance result. Pick first row, set `refresh_status=in-progress`, return URL.

After completion, the picker clears `refresh_due_date` and writes `refresh_completed_on`. The post drops out of the queue until a human resets the due date.

## Hard rules summary

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
Critical invariants:

- Keep existing published pages live. Prepare backed-up changes locally or in an isolated draft duplicate, then apply authorized content changes through direct REST without changing live status.
- NEVER touch the draft until the original raw HTML backup exists in `Efforts/site-b/Marketing/Blog Refresh Backups/`. The verifier check `backup_exists` is the first check in the registry and is a hard gate: it FAILs the entire run if `--backup-path` is missing, points to a non-existent file, lacks its sibling `.restore.json`, references the wrong post_id, or cannot parse the raw HTML body. Step 1.5 is non-negotiable.
- NEVER lose `categories`, `featured_media`, `seo`, or `tags` during updates. Always carry them forward explicitly in update payloads (see `reference/wordpress-draft-ops.md`).
- NEVER leave a refreshed draft with `featured_media: 0`.
- ALWAYS pick categories from the existing WP category allowlist (`verifier/site-b-categories-allowlist.json`). NEVER create new categories during a refresh run.
- FAQs are optional; any FAQ schema must match visible questions and answers exactly. Never pad to a quota.
- Preserve original publication dates on refresh; new posts use actual first publication. Record substantive updates truthfully, per shared editorial.
- NEVER use em dashes. Vault-wide rule, enforced by pre-tool-use hook.
- Review mid-article product cards for task relevance and layout; preserve functional relevant widgets and exact product identifiers.
- Verify authorship against real contribution, preserve existing attribution on refresh, and align byline/schema. See shared editorial and the content evidence contract.
- Verify the theme/body Article author graph matches the visible truthful attribution. Do not duplicate the Article graph or invent a Person for an organizational byline.
- **JSON-LD schema MUST be wrapped in `<script type="application/ld+json">...</script>` inside `<!-- wp:html -->...<!-- /wp:html -->`**. NEVER wrap JSON-LD in `<div>` (Kses strips the div, the inner JSON renders as visible text on the page). NEVER wrap in HTML comments. NEVER leave naked. Automated refreshes have previously regressed this way. Verifier check `schema_in_script_tags` enforces. Exact required form:
  ```html
  <!-- wp:html -->
  <script type="application/ld+json">
  {"@context": "https://schema.org", ...}
  </script>
  <!-- /wp:html -->
  ```
- **NEVER change the post slug during refresh**. Preserve the original canonical slug. Without automatic redirects, changing it breaks external backlinks and returns a 404. Verifier check `slug_preserved` enforces (reads canonical from the Sheet queue cache).
- **NEVER change the post category during refresh**. If the permalink structure includes categories, changing the category moves the URL path (e.g., `/category-a/` to `/category-b/`) and can break existing links. Carry forward the original category assignment verbatim.
- **DO NOT edit the configured content database Sheet directly**. The Sheet at `GOOGLE_FILE_ID` is the queue, not the canonical content source. The only allowed writes are via `scripts/picker.py {complete,fail,skip} <post_id>` which touch only the `refresh_status`, `refresh_completed_on`, `refresh_due_date` columns. Preserve the original slug column so the audit can detect unauthorized slug changes.
- NEVER ship duplicate inline images. Verifier check `inline_images_unique` enforces.
- NEVER ship an image with empty `alt_text` (hero or inline). Verifier checks `hero_alt_text_set` and `inline_alt_text_set` enforce.
- NEVER use the MCP's `upload_media_image` for images > 70KB raw. Use direct WP REST `/wp/v2/media` upload instead per `site-b/SKILL.md` Media Upload section. The MCP body-parser limit is ~100KB JSON-RPC.
- ALWAYS run the deterministic verifier (`verifier/verify.py`) before publishing AND after publishing. The agent's self-graded QA does not satisfy this gate.
- Support each material factual claim with a verified source and claim ledger; citation count alone is not proof.
- Slack notifications are off until the owner approves them and designates a channel. Once enabled, post a notification (root + full change log in thread) after each successful live refresh publish. Verify that the approved channel is on the allowlist before using `x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py`.
- **Auto-publish mode** (off until the owner has recorded permission for this job): if the pre-publish verifier returns 0 failures with all mandatory checks completed and every not-applicable case justified, auto-publish without a human gate. If the owner has enabled Slack notifications, the notification serves as the publish record. The post-publish tripwire is the rollback safety net.

## Evidence and canonical completion

Read `reference/content-evidence-contract.md` under the parent skill. After the final save produce hash-bound claim/authorship/intent/asset evidence. Pass `--evidence-path` to verification or use `/tmp/site-b-evidence-<post-id>.json`. Complete the shared canonical contract against the bare live URL and record 28/56/90-day outcome baselines. Missing mandatory QA is unresolved, never success.

## Required inputs

Before editing, lock these down:
- target post URL, slug, or ID
- lane (standard or quickbooks)
- refresh scope (high-leverage list)
- preservation boundary
- what should refresh by default: hero photo, date, links, tools, FAQ block content
- whether the article's core concept still holds in today's market

If the user does not specify the exact refresh scope, infer the minimum necessary from context and write the manifest before editing.

## Refresh manifest

Before making changes, define:

```text
Target post: <url, slug, id>
Lane: <standard | quickbooks>
Reason for refresh:
Change scope:
- [element]
Preserve:
- original title
- original canonical slug
- Useful questions and answers; schema synchronized if used
- intent-led heading ("What is X?")
- top product banner widget
- bottom product grid widget
- structural section order
Refresh by default:
- date (original publication preserved; real substantive update recorded, both date and date_gmt)
- featured image (photo-realistic, full-width situational scene)
- inline images per image-system.md compositions
- broken or stale outbound links
- outdated tools and references
- mid-article product card (DROP if present)
- claim-level supporting citations added as needed (.gov / .edu / industry-pub)
Research standard:
- every tool checked
- every statement checked
- every proof/data point checked
- every external link verified live
AI relevance verdict:
- still valid / partially outdated / concept needs modernization
Sections actively refreshed:
- [section list]
Sections largely preserved:
- [section list]
Strongest material to preserve:
- examples
- stories / anecdotes
- references
- explanatory beats
Highest-value weak areas to improve:
- [list]
Original approximate body word count:
Expected refreshed body word count range:
Original image count:
Expected refreshed image count:
External citations to add:
- url 1: <topic, authority>
- url 2: <topic, authority>
```

Do not edit until this is clear.

## Required artifacts

Every refresh run must produce four ledgers in the working doc:
- **Research Ledger** - sources, links, tools, proofs, and image checks for edited or potentially outdated scope
- **Preservation Ledger** - meaningful assets, examples, structures, and beats deliberately kept
- **Removal Ledger** - anything removed rather than preserved or replaced, with justification
- **Change Ledger** - exact before/after changes made to the draft

Working doc lives at:
`Efforts/site-b/Marketing/blog-refresh/<YYYY-MM-DD>_<slug>/working-doc.md`

## Parallel specialist delegation

Default to parallel specialist sub-agents for refresh depth. The main agent integrates all outputs before editing begins.

### Main agent owns
- final manifest
- final scope decisions
- preservation boundary
- draft editing
- final validation
- final report
- publish workflow

### Specialists must not
- edit the final draft independently
- publish
- override scope
- replace the manifest
- decide final preservation/removal globally

### Required specialist agents (v1.0 ships 3, others deferred)

1. **`link-and-tool-audit agent`** - returns link validation table, dead/stale sources, replacement recommendations, tool currency check, and Research Ledger rows for links/tools/proof. Outputs the claim-specific source candidates to add.

2. **`image-audit agent`** - returns visual inventory, hero verdict, slot-by-slot keep/replace table for inline images, and the locked composition (A: Screen-showing-UI vs B: Person-in-front-of-UI) for each replacement slot per `reference/image-system.md`.

3. **`editorial-preservation agent`** - returns strongest material to preserve, weak sections, flattening risks, FAQ block state, mid-article product card detection, intro hook analysis.

### Integration rule

Do not begin draft editing until all required specialist outputs have been integrated into the final manifest, all four ledgers, and the visual plan.

## Workflow

Follow these steps in order.

### Step 1: Read the existing post

Use `reference/wordpress-draft-ops.md` recipes. Call `mcp__bm-wordpress__get_ai_post_draft` with the post id (or `search_ai_content` by slug). Capture title, slug, status, post_content (raw + rendered), featured_media, seo, categories, tags, date, modified.

### Step 1.5: Save original backup (HARD GATE)

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/backup_live_post.py \
  --post-id <id> --run-id <iso-timestamp>
```

Writes to `Efforts/site-b/Marketing/Blog Refresh Backups/<date>_<slug>.md` plus a sibling `<date>_<slug>.restore.json`. The pair contains:
- raw HTML
- complete restore payload for `mcp__bm-wordpress__update_ai_post_draft`
- featured-media metadata
- source page snapshot
- categories/tags/seo snapshot

Hard rule: no MCP write before this file exists. The verifier `backup_exists` check runs first and FAILs the entire verifier (blocking publish) if the backup is missing, empty, incomplete, or references the wrong post_id. There is no override.

Capture the backup file path for Step 11 (you'll pass it as `--backup-path` to `verify.py`).

### Step 2: Write the refresh manifest

Use the schema above. Save to `Efforts/site-b/Marketing/blog-refresh/<YYYY-MM-DD>_<slug>/working-doc.md`.

### Step 3: Load Site B reference notes

Read `Efforts/YourCompany/Marketing/site-b-voice.md` to refresh voice context.

### Step 4: Run parallel specialist agents

Run link-and-tool-audit, image-audit, and editorial-preservation in parallel. Wait for all three.

### Step 5: Integrate specialist outputs

Main agent integrates all specialist results into the manifest and four ledgers.

### Step 6: Run editorial pass

Use `reference/editorial-refresh.md` and the task-based refresh envelope. Repair the material factual and usability weaknesses needed to satisfy the brief; preserve useful original examples, the existing URL and original publication timestamps. Add the original asset and supporting claims ledger. Remove redundant FAQ content and synchronize any schema. Do not impose arbitrary section/image/citation counts.

### Step 7: Build useful assets

Deliver the brief's worked example, template, scorecard or diagram. Use actual screenshots for product UI and clearly label hypothetical data. A photograph is optional supporting illustration, not mandatory evidence. Preserve accurate, legible existing assets. Follow `reference/image-system.md` (relative to blog-refresh) for dimensions, encoding, WP REST uploads and visual QA; apply only checks appropriate to the actual asset type. Record asset purpose, source and download paths in the manifest and evidence JSON. Verify each file before upload and verify live readability on desktop/mobile.

### Step 8: Build the refreshed post payload

Carry forward EVERY existing field. Then apply changes:
- post_content (refreshed HTML)
- title (only if explicitly changed)
- slug (preserved)
- featured_media (new hero attachment id)
- seo.title / seo.description (only if refreshed)
- categories (carry forward; never invent)
- tags (carry forward)
- date / date_gmt (preserved original dates)

### Step 9: Validate payload before write

```
mcp__bm-wordpress__validate_ai_post_payload({"operation":"update","payload":{...}})
```

Fix any validation errors before proceeding.

### Step 10: Update the draft

```
mcp__bm-wordpress__update_ai_post_draft({...})
```

For an existing live post, do not use a mutation that drafts it. Stage locally or in an isolated duplicate and apply approved changes via direct REST with the original status preserved.

**Existing live posts must never go through `update_ai_post_draft`, even temporarily.** Use that MCP tool only for an isolated unpublished duplicate. On a published post it can re-derive the slug or category path despite a preserved payload, causing WordPress Redirection rules and canonical loops. For the live article, validate the payload with the MCP, then save through `scripts/save_site_b_post.py` with no slug or category field. Confirm the locked permalink still returns a direct HTTP 200 immediately after the save and before running the full verifier.

### Step 10.5: Pre-surface gate

Mandatory. Do not surface the draft if any check fails:

- `featured_media == 0`
- any image slot marked `replace` still references the old URL
- any link marked `dead` still in body
- image audit output missing
- visual contact sheet inspection missing (agent must actually open and view each rendered image)
- refresh meta-commentary patterns detected (run `no_refresh_meta_commentary` inline)
- FAQ schema exists but does not match visible content
- mid-article product card still present
- Material factual claim lacks supporting evidence

### Step 11: Deterministic verifier gate (mandatory)

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/verifier/verify.py \
  --post-id <id> \
  --mode pre-publish \
  --backup-path "<vault path>" \
  --run-date <iso-date>
```

Exit 0 = all checks pass. Non-zero = hard block on publish. Treat as a Step 10 QA failure; do not advance to surfacing.

**Ranking query preservation.** A refresh must never remove a term the page already ranks for. Before rewriting, pull the page's Search Console queries for the last 90 days (`python3 x_System/Scripts/seo_ranking_query_guard.py --site <gsc property> --url <live url> --old-html <backup> --new-html <draft>` or the verifier). Keep every ranking query (10+ impressions, position 30 or better, top 15 by clicks) in the title, SEO title, H1, a heading or the intro wherever the original had it, and keep its exact phrase in the body. The verifier FAILS the refresh when any of them was dropped, and FAILS closed when Search Console cannot be read. No override: restore the terms. Prior refresh audits found ranking pages losing their top queries after refreshes.

**Keep the images that earn search traffic.** Before replacing or removing any original image, check the page's Google Images clicks in Search Console. If the page earns image traffic, keep every original image at its original URL, filename and alt text, in its original position. Add new images beside them; never swap them out. Replacing an image that ranks usually loses its clicks.

**Content diff gate (check `content_diff_gate`).** The verifier compares the backup with the draft body through the shared `x_System/Scripts/seo_content_diff_gate.py` and FAILS when the refresh drops any table, any FAQ item, any JSON-LD schema type, an H2 section (an H2 demoted to an H3 with the same title is fine), more than 15% of the words, or a required key term (`SEO_CONTENT_DIFF_KEY_TERMS="term|term"`). Restore the dropped material; do not route around the check. A deliberate loss (e.g. an FAQ merged into another post) needs `SEO_CONTENT_DIFF_OVERRIDE="<reason>"` on the verify.py call: it is logged to `x_System/Assistant/logs/seo-content-diff-overrides.jsonl`, reported as OVERRIDDEN, and the reason goes in the change log. Image and link drops are reported as warnings: name them in the change log.

### Step 12: Surface to human (skipped in auto-publish mode)

If the pre-publish verifier had **any FAIL**, the run STOPS here and surfaces the draft to a human reviewer for fix decisions. Include the following details in the review request. Only if the owner has approved Slack notifications, send it to the designated allowlisted channel via `x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py`:

- post id, slug, title
- preview URL: `https://site-b.example/?p=<id>&preview=true`
- the failing verifier checks with details
- refresh manifest + all four ledgers
- verifier output

If the pre-publish verifier had **0 FAIL** with mandatory checks complete; unresolved SKIPs block completion, and the owner has recorded permission for this job, SKIP this step and proceed directly to Step 13 (auto-publish). Otherwise stop here and ask. The Slack thread reply at Step 15 contains the full change log for the record.

### Step 13: Publish

WP REST direct (the MCP `update_ai_post_draft` does not expose `status: publish`):

```bash
curl -s -X POST -u "$SITE_B_USER:$SITE_B_PASS" \
  -H "Content-Type: application/json" \
  -d '{"status":"publish","date":"<iso past date>","date_gmt":"<iso>"}' \
  "https://site-b.example/wp-json/wp/v2/posts/<id>"
```

**Always include `date` in the publish payload**. WordPress overwrites the publish date to "now" on flip-from-draft. If "now" is later than WP's clock (timezone drift), the post becomes `status=future` and is scheduled instead of published. Sending an explicit past date avoids the schedule trap.

If WordPress still returns `status=future`, immediately re-send `{"status":"publish","date":"<same past local date>"}` without `date_gmt`, then set `date_gmt` in a separate request and refetch. Sending `date` alone on the scheduled object is the proven recovery path; it prevents the transition hook from replacing both fields with its near-future timestamp.

Refetch via `mcp__bm-wordpress__get_ai_post_draft` (or WP REST) and verify `status == "publish"`.

### Step 13.5: Post-publish screenshot QA (visual gate)

After the live publish lands and before the tripwire runs, capture full-page screenshots of the live URL at desktop / tablet / mobile widths and review the actual rendered output. The deterministic verifier catches structural issues, but visual problems (theme-rendered duplicate hero, broken layouts, image rendering, sidebar interference, oversized embeds) only surface in pixels.

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_desktop.png --device desktop --public
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_tablet.png --device tablet --public
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_mobile.png --device mobile --public
```

The script returns a JSON summary including `duplicateHero` (a list of images appearing more than once with `-hero` in the filename). If `duplicateHero` is non-empty, FAIL the QA and run the tripwire immediately. Same for any layout / image-render issue surfaced by reviewing the screenshots.

The agent must Read the screenshot files inline to visually inspect them. Do not skip; the deterministic verifier is not a substitute for pixel review.

If the screenshot QA fails:
1. Identify the cause (theme duplication, missing image, layout break, etc.)
2. Update the draft to fix it (the post is currently published, so this updates in place)
3. Re-screenshot to confirm
4. If unfixable, run the tripwire to restore from backup

For DRAFT previews (Step 12 review), screenshot capture via this script does not work because WP returns 404 for unauthenticated draft URLs. The reviewer (the owner) handles draft visual review in their already-logged-in admin browser tab; this Step 13.5 captures the post-publish state for the final QA gate.

### Step 14: Post-publish tripwire

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/verifier/tripwire.py \
  --post-id <id> \
  --backup-path "<vault path>" \
  --run-date <iso-date>
```

Re-runs the verifier in `post-publish` mode against the live post. If anything failed (WP plugin rewrote content on save, image upload didn't take, etc.), the tripwire calls `restore_live_post.py` to revert using the backup.

### Step 15: Slack publish notification (root + threaded change log)

Auto-push pattern, mirrors the YourCompany `marketing-blog-refresh` channel pattern.

Posting is off until the owner approves the destination channel. Use the approved channel ID in the command below only after verifying it against `x_System/Skills/utilities/api/slack-api/auto-approve-channels.json`.

**Root post** (concise, ~6-10 lines):

```
*Site B Blog Refresh published, post <id>* (auto-publish, verifier PASS)

*Title*: <title>
*Live URL*: <<live-url>>
*Verifier*: <p>/<t> PASS, 0 FAIL, <s> SKIP (tooling)
*Tripwire*: TRIPWIRE_OK (post-publish <p>/<t> PASS, 0 FAIL)

Full change log in thread.
```

Send via:

```bash
export CALLING_SKILL="marketing/websites/site-b/blog-refresh"
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account <slack-bot-token-account> \
  --channel C0EXMRD000 \
  --text "<root text>"
```

Capture the returned `ts`.

**Thread replies** (full change log, split if > 3500 chars per message). Send each as `--thread-ts <root_ts>`. The complete change log covers:

1. Identity preserved (title, slug, structural anchors)
2. Body expansion (word count, intro rewrite, structural additions, per-lesson expansion)
3. Links (added, kept, updated, removed) and authoritative citations
4. Author + metadata (reassignment, date, categories, tags)
5. Images (per-slot composition, dimensions, diversity slot plan)
6. Skill improvements landed during the run (fix-at-root learnings)
7. Verifier + tripwire results, backup path

**Slack integrity rules** (post_to_auto_approved_channel.py enforces):
- All URLs and bare domains must be wrapped in mrkdwn: `<https://...|label>` or `<http://domain|domain>`
- File paths with extensions trigger Slack auto-linking integrity check; avoid `.py`/`.md`/`.json` filenames in the text or wrap them as code spans `` `name` ``
- Each thread reply must be < 3500 chars; split into N parts if longer
- The `--single-root-window-sec` default prevents duplicate root posts; do NOT use `--allow-multi-root` casually

If a thread reply fails the integrity check, the live message is auto-deleted and the script reports what to fix. Re-send the corrected version.

### Step 16: Update queue Sheet

Picker writes back via `scripts/picker.py complete <post_id>`:
- `refresh_status = completed`
- `refresh_completed_on = <today>`
- clear `refresh_due_date`

## Reference loading map

Load only what the current step needs:
- `reference/wordpress-draft-ops.md` for MCP and WP REST hybrid recipes
- `reference/image-system.md` for hero and inline prompt grammar, photo-realistic style stanza, UI mode decision
- `../reference/editorial.md` (shared) for voice direction, author byline, FAQ rules, intent-led heading, external citation policy, internal linking, intro hook style
- `reference/refresh-envelope.md` (refresh-only) for envelope limits, removal triggers, preservation ledger
- `reference/tool-and-link-refresh.md` for link audit, internal linking, external citation policy

## Allowed outcomes

- `refresh-draft-created`
- `refresh-qa-failed`

Old posts must always receive a refresh attempt.

## Quality standard

A good refresh should feel like precise surgery, not article replacement in disguise.

The user should be able to answer what changed, what stayed the same, why the rest was preserved, what outdated tools/claims/references were removed. The draft must not be thinner, flatter, or more generic than the original without strong justification.

## Output format

```text
Refresh manifest:
- ...

Changed:
- ...

Preserved:
- ...

Removed:
- ...

Research ledger:
- ...

Preservation ledger:
- ...

Removal ledger:
- ...

Change ledger:
- ...

External citations added:
- ...

Images:
- hero: <attachment id, source url, alt_text, composition>
- inline 1..N: <attachment id, source url, alt_text, composition A or B, UI mode 1 or 2>

Draft:
- id
- preview URL
- edit URL
- featured image attachment ID
- featured image URL

Publish:
- live URL
- discord root message id
- discord verification message id

Flags:
- ...
```

## Related

- Parent Site B skill: `marketing/websites/site-b/SKILL.md`
- Owner's voice brief, if configured: `Efforts/YourCompany/Marketing/site-b-voice.md`
- Image generation: `marketing/create/image/SKILL.md`
- Discord API: `x_System/Skills/utilities/api/discord-api/SKILL.md`
- Reference of the pattern this skill is modeled on: `marketing/websites/yourcompany/blog-refresh/SKILL.md`

[[Work]]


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
inbound links that may not return on republish. A mistaken status change can leave
multiple live pages and blog posts offline for
extended periods, while automated runs reported success.

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `marketing-websites-site-b-blog-refresh` (`routine_type: goal_driven`).

- **Outcome:** Increase qualified organic clicks and commercial conversions on existing site-b blog posts while preserving every live URL and existing rankings. **Owner role:** The owner or the person they designate to manage SEO. **Primary measure:** Post-refresh non-brand clicks, CTR, and verified commercial outcomes versus pre-refresh baseline and control posts. **Review horizon:** 28 days. **Harm if stalled:** Decaying site-b articles lose rankings and product-funnel traffic.
- **Move:** Select the highest-upside queued post, back up the original HTML, execute the verified refresh with zero unapproved deletions or live-page removals, pass pre-publish and post-publish QA plus live desktop/mobile visual verification, and update the queue and GTM ledger. Never stop at a status report.
- **Experiment:** When testing a structural blog-refresh hypothesis (such as FAQ placement, table format, or product CTA framing), log one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline or bypass the preservation and QA gates.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, recent post-refresh evaluation reports (`site-b-performance`), and any owner feedback since the last run. Mark prior refresh patterns `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update refresh rules after two repeated outcomes.
- **Discovery:** Pull ranking queries, Search Console deltas, SERP competitors, and product-link opportunities by signal type for up to 3 rounds, expanding from newly surfaced query gaps, and record useful sources.
- **Output:** Report only verified completed refreshes with live URL, QA counts, and ledger receipt, or surface a concrete blocker; stay silent when no valid queue item or learning exists.
