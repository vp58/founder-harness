---
name: site-b-blog-post-publish
description: "End-to-end new blog post creation and publish workflow for site-b.example. Picks the next pending candidate from the Blog Posts queue, runs SERP analysis, drafts to archetype, generates useful visual assets, validates, publishes via WP REST, tripwires, posts to Discord, and writes back to the unified Blog Posts tab. Scheduled publishing is off until the owner enables it and chooses a cadence."
argument-hint: "[planned slug or \"next\"]"
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Bash, mcp__site-b-wordpress__*
deps: [marketing/websites/site-b, marketing/create/image, utilities/api/discord-api, marketing/websites/site-b/blog-post-research]
version: 1.0
last_updated: 2026-09-05
---

# site-b Blog Post Publish Sub-Skill

End-to-end new-post workflow on site-b.example. Picks a fully-researched candidate from the Blog Posts tab and ships a finished, published post.

This skill is the downstream consumer of `blog-post-research`. It requires the complete buyer/task/offering/contribution/coverage/demand brief, duplicate check, slug, category and lane. Volume and KD may be unavailable when alternative demand evidence is documented.

## Mandatory shared context

Before any publish work, read in order:

1. `x_System/Skills/marketing/websites/site-b/SKILL.md` (parent site-b skill, MCP source of truth)
2. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/wordpress-draft-ops.md` (MCP plus WP REST hybrid recipes; refresh and publish share the WP integration)
3. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/image-system.md` (useful assets, encoding, uploads and visual QA; shared with refresh)
4. `x_System/Skills/marketing/websites/site-b/reference/editorial.md` (shared site-b voice direction, author byline, FAQ rules, intent-led heading, external citation policy, internal linking, intro hook style)
5. `x_System/Skills/marketing/websites/site-b/blog-refresh/reference/tool-and-link-refresh.md` (link audit, internal linking targets, external citation policy)
6. `Efforts/YourCompany/Marketing/site-b-voice.md` (current site-b voice brief)
7. `x_System/Skills/marketing/websites/site-b/blog-post-research/SKILL.md` (upstream feeder; understand the pipeline schema this skill consumes)

## Core rule

The research brief is the starting contract. Verify current facts and promised assets; never trust stale claims because they are in a row. Re-validate the SERP and duplicate check at draft time (the SERP can shift week-over-week), Retain the intent and revalidate offering, link targets and source support during drafting.

If re-validation surfaces a blocker (slug now taken, primary keyword now dominated by a single dominant authoritative result that site-b cannot displace, duplicate appeared since research run), set the pipeline row to `publish_status=blocked`, note the blocker, and pick the next row.

## Use / don't use

Use when:
- The Blog Posts tab has at least one eligible `current_or_future=future` row with empty `post_id`
- The candidate's primary keyword and slug are still available
- site-b's WP and MCP are reachable

Do not use when:
- The candidate is already on the site (handle via `blog-refresh` instead)
- The candidate is a QuickBooks vendor procedure that materially overlaps an existing QB post (refresh the existing one)
- The pipeline is empty (run `blog-post-research` first)

## Instruction priority

Apply in order:
1. Protect the rest of the site-b.example site (no broken category links, no slug collisions, no duplicate FAQ schemas)
2. Protect draft data integrity (carry forward every field across MCP plus WP REST hops)
3. Hit the editorial standard from `site-b/reference/editorial.md`
4. Hit the archetype's structural standard from the table below
5. Pass the deterministic verifier
6. Publish and notify

## Hard rules

- Verify authorship against real contribution, preserve existing attribution on refresh, and align byline/schema. See shared editorial and the content evidence contract.
- FAQs are optional; any FAQ schema must match visible questions and answers exactly. Never pad to a quota.
- Ensure the actual Article author graph matches truthful visible attribution; reuse valid theme markup and avoid duplicates.
- NEVER include a mid-article embedded product card. Top banner and bottom grid only.
- NEVER use em dashes. Vault-wide rule, hook-enforced.
- NEVER ship with `featured_media: 0`.
- NEVER use a slug containing a year, month name, or current/latest/now/today/this/best token.
- NEVER publish without the deterministic verifier returning 0 FAIL.
- NEVER ship duplicate inline images. Verifier check `inline_images_unique` enforces.
- NEVER ship an image with empty `alt_text`. Verifier checks `hero_alt_text_set` and `inline_alt_text_set` enforce.
- NEVER use the MCP's `upload_media_image` for images > 70KB raw. Use direct WP REST `/wp/v2/media` via `x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/upload_site_b_hero.py` and `x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/upload_site_b_inline.py`.
- NEVER pick a category outside `site-b/blog-refresh/verifier/site-b-categories-allowlist.json`.
- NEVER include refresh meta-commentary. This is a new post; nothing to compare to. Banned patterns: "Updated for 2026", "This article has been refreshed", "Originally posted in...".
- NEVER edit the Blog Posts tab outside of the lifecycle columns the picker owns (post_id, url, title, categories, tags, featured_media, word_count_est, published_date, modified_date, status, current_or_future, last_audit_date, notes). Research-lane columns (primary_keyword, archetype, etc.) are written once by the research skill and are read-only thereafter.
- Preserve original publication dates on refresh; new posts use actual first publication. Record substantive updates truthfully, per shared editorial.
- ALWAYS post a Discord publish notification (root plus change log thread) to `#content` (channel id `100000000001057723`) after a successful publish.
- ALWAYS promote the planned row to `current_or_future=current` after a successful publish via `picker.py complete <slug>` (this is the single sheet writeback; the row stays in place and enters the refresh inventory).

## Queue source of truth: Google Sheet

Use the `Blog Posts` tab of the Google Sheet configured as `GOOGLE_FILE_ID` for the pick queue. This is the same tab the refresh skill uses for its inventory; the two lanes coexist in the same table and are separated by the `current_or_future` column.

Publish-relevant columns:

| Column | Lifecycle |
|---|---|
| `current_or_future` | `future` = planned, eligible for publish. `current` = already live, eligible for refresh. Set to `current` by publish picker on `complete` |
| `post_id` | Empty for planned rows; set to WP post id when publish picker `complete` lands |
| `priority` | `P0`/`P1`/`P2`/`P3`. Lower = higher priority |
| `scheduled_publish_date` | Optional ISO date. If set, eligibility = `<= today`. If empty, eligible immediately |
| `duplicate_check` | `PASS` / `REVIEW` / `FAIL`. Only `PASS` (or empty for legacy rows) is pickable |
| `notes` | Picker stores `in-progress: YYYY-MM-DD` here while a row is claimed; stripped on `complete`/`fail` |
| `slug` | Primary key. Picker takes the slug for all subcommands |

Picker (`scripts/picker.py`) eligibility filter for `next`:
- `current_or_future == future`
- `post_id` empty (not yet published)
- `scheduled_publish_date <= today` OR empty
- `duplicate_check` NOT in `{REVIEW, FAIL}`
- `notes` does NOT contain `in-progress` or `blocked`

Sort: `(priority asc nulls last, scheduled_publish_date asc, slug asc)`. Pick first row, write `in-progress: <date>` to `notes`, return all row data.

On `complete`, picker sets: `post_id`, `url`, `published_date`, `modified_date`, `status=publish`, `current_or_future=current`, `last_audit_date`, and strips the `in-progress` marker. Optional flags `--featured-media`, `--word-count`, `--title`, `--categories`, `--tags` write the matching cells. The row now belongs to the refresh inventory.

## Hard rules summary (publish-specific subset of refresh rules)

- NEVER touch WordPress before claiming the pipeline row (picker `claim <idea_id>` sets `publish_status=in-progress` first).
- NEVER lose `categories`, `seo`, or `tags` during updates. Carry forward explicitly in payloads.
- **If the site uses WP Rocket full-page caching, check for stale HTML after an SEO-only MCP update.** Writing only `seo` via `update_ai_post_draft` updates Yoast meta at the origin but leaves the cached HTML intact, so the live canonical URL keeps serving the OLD `<title>` and `og:title` indefinitely. A `?cachebust=1` query string bypasses the cache and will lie to you that the fix landed. After any SEO-field repair, fire a core WP REST post update (POST the post's own `title` back to `/wp/v2/posts/<id>`) to trigger WP Rocket's purge, then re-read the bare canonical URL with a browser User-Agent and confirm the rendered title. Never verify a live-page fix through a cache-busting query string.
- ALWAYS pick categories from the existing WP category allowlist (`site-b/blog-refresh/verifier/site-b-categories-allowlist.json`).
- ALWAYS pick tags from the WP tag allowlist (`site-b/blog-refresh/verifier/site-b-tags-allowlist.json`) or create new tags only via the parent site-b skill's tag-creation flow.
- **JSON-LD schema MUST be wrapped in `<script type="application/ld+json">...</script>` inside `<!-- wp:html -->...<!-- /wp:html -->`**. The same rule applies to refreshes.
- ALWAYS run the deterministic verifier (`verifier/verify.py`) before publishing AND after publishing.
- Auto-publish is off until the owner explicitly authorizes it for this workflow. Otherwise obtain the owner's approval before publishing. In either mode, require 0 FAIL, every mandatory check completed and every not-applicable case justified. Send the Discord notification only with the owner's approval. Keep the post-publish tripwire as the rollback safety net.

## Evidence and canonical completion

Read `reference/content-evidence-contract.md` under the parent skill. After the final save produce hash-bound claim/authorship/intent/asset evidence. Pass `--evidence-path` to verification or use `/tmp/site-b-evidence-<post-id>.json`. Complete the shared canonical contract against the bare live URL and record 28/56/90-day outcome baselines. Missing mandatory QA is unresolved, never success.

## Required inputs

Before drafting, the picker returns these fields from the planned row:
- `slug` (the proposed slug; primary key)
- `title` (working title; can refine at draft time)
- `primary_keyword`
- `secondary_keywords` (comma-separated)
- `archetype` (definition / listicle / guide / how-to / framework)
- `categories` (suggested category name; allowlist-validated at write time)
- `lane` (standard / quickbooks)
- `search_volume`, `keyword_difficulty` when available; otherwise documented alternative demand evidence
- `serp_archetype`
- `internal_link_targets` (comma-separated URLs)
- `external_citation_targets` (comma-separated domains)
- `gsc_existing_queries` (optional, helps with secondary keyword weaving)
- `scheduled_publish_date` (informational; was the publish target date)
- `priority` (P0-P3)

## Intent-led content structure

Use the researched buyer task and original contribution to choose length, headings and assets. Definitions answer what/why; how-to pages deliver executable steps; templates include the actual editable example; comparisons share evidence-based criteria. No fixed word, H2, FAQ or image counts. QuickBooks pages use verified current instructions and real screenshots when helpful.

## Draft manifest

Before drafting, fill out:

```text
Pipeline row: <idea_id>
Primary keyword:
Slug:
Lane: <standard | quickbooks>
Archetype: <definition | listicle | guide | how-to | framework>
Category: <allowlist value>
Tags: <comma-separated; new tags must match existing or be flagged for manual approval>
Title (locked or refined from working_title):
H1 (matches title):
SEO title: (MUST be the literal rendered post title text; NEVER a token like #post_title or %%title%%, WordPress stores it verbatim and it ships to Google as-is)
Meta description: (145-160 chars, includes primary keyword, ends with value statement)
H2 outline:
- H2 1 (anchor: <slug>)
- H2 2 (anchor: <slug>)
- ...
- FAQs (anchor: faqs)
Word target: <archetype band>
Image plan:
- Hero: <concept brief, composition>
- Inline 1: <H2 anchor, composition A or B, UI mode 1 or 2>
- Inline 2: ...
External citations:
- url 1: <topic, authority>
- url 2: <topic, authority>
Internal links (3-5 from pipeline row, validate live before write):
- url 1: <anchor text in body>
- url 2: ...
FAQ planning (only unresolved useful questions; omit when unnecessary):
- Q1: ... A: ...
- Q2: ... A: ...
- ...
```

Working doc: `Efforts/site-b/Marketing/blog-post-publish/<YYYY-MM-DD>_<slug>/working-doc.md`

## Workflow

Follow in order.

### Step 1: Claim the next planned row

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-post-publish/scripts/picker.py next
```

Returns JSON with all 31 columns of the picked row (Blog Posts tab full schema). Writes `in-progress: <today>` to the `notes` cell to claim it.

If the response is `{"error": "no_eligible_rows"}`, exit with `SITE_B_POST_FAILED: <none> no_eligible_rows` and stop. Do NOT fall back to refresh.

### Step 2: Re-validate the candidate

The planned row may be days or weeks old. Re-check:

1. **Slug still available**: `HEAD https://site-b.example/<slug>/` returns 404. If 200/301, the slug is taken; run `picker.py block <slug> slug_taken_at_publish_time` and exit `SITE_B_POST_FAILED: <slug> slug_taken_at_publish_time`.
2. **SERP archetype still matches**: `python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call serp-overview/serp-overview --params '{"keyword":"<primary_keyword>","country":"us","select":"title,url,position"}'` (shared API client). If the top 5 archetype has shifted away from the planned row's `archetype`, reclassify and adjust the draft outline accordingly (minor adjustment, not a blocker).
3. **No duplicate appeared**: `mcp__site-b-wordpress__search_ai_content(query=<primary_keyword>, type="post", status="publish", per_page=10)`. If a near-match has shipped since research ran, run `picker.py block <slug> duplicate_appeared` and exit.
4. **Search Console cannibalization check (mandatory)**: `python3 x_System/Scripts/seo_gsc_cannibalization.py --site site-b --keyword "<primary_keyword>" --json` (read-only, last 90 days, keyword plus close variants). Exit 1 / `"decision": "refresh"` means an existing site-b page already earns impressions or clicks for this query: do NOT publish a duplicate. Run `picker.py block <slug> gsc_cannibalization_refresh_<existing path>` and exit `SITE_B_POST_FAILED: <slug> gsc_cannibalization: refresh <url>`. Exit 0 / `"new page OK"` proceeds. Exit 3 / `"unavailable"` (no `google-seo-token` on this host) proceeds, but record `GSC cannibalization: UNVERIFIED (<error>)` in the working doc and the Discord publish notification; never report it as checked.

### Step 3: Create the working doc

Path: `Efforts/site-b/Marketing/blog-post-publish/<YYYY-MM-DD>_<slug>/working-doc.md`. Fill the draft manifest schema above.

### Step 4: Load editorial references

Read `site-b/reference/editorial.md`, `Efforts/YourCompany/Marketing/site-b-voice.md`, and `site-b/blog-refresh/reference/image-system.md` if not already loaded.

### Step 5: Parallel specialist agents (optional, for listicle/guide archetypes)

For listicle and comprehensive-guide archetypes (which require more research), spawn two parallel sub-agents:

1. **`tool-and-citation-research agent`**: For listicles, identifies the N tools/examples to feature with current-market validation. For all archetypes, validates the proposed external citation domains and resolves them to specific URLs.

2. **`internal-link-validation agent`**: Confirms each `internal_link_targets` URL still resolves on site-b.example and is still topically relevant. Proposes replacements for any that fail.

For definition, how-to, and framework archetypes, run inline (no specialists). The research depth is lower for these archetypes.

### Step 6: Outline plus draft

Write the body in WordPress block markup (`<!-- wp:paragraph -->`, `<!-- wp:heading -->`, `<!-- wp:list -->`, `<!-- wp:html -->`). Follow archetype defaults. Hard requirements:

1. **Top product banner**: Standard site-b catalog header at the top of the body. Reuse the pattern from any recently refreshed post via `mcp__site-b-wordpress__get_ai_post_draft` on a recent published refresh.
2. **Intro**: Answer the main question early and establish the concrete task. Use a grounded observation when it helps; no fixed paragraph count.
3. **Intent-led heading** (standard lane): Choose the first section for the task; define the term first only when that is the reader intent.
4. **Body sections**: One H2 per major section. H3s freely under each. 2-4 sentences per paragraph. Use `<!-- wp:list -->` generously for enumeration. `<strong>` for emphasis on key phrases.
5. **Internal links**: 3-5 weave inline from the pipeline row, descriptive anchor text. First mention of YourCompany (if any) links to `https://company.example`.
6. **External citations**: Verified sources for material factual claims; record exact URLs and supporting passages in the evidence ledger.
7. **Author schema**: Inspect the existing theme graph and align it with truthful visible attribution. Add script-wrapped markup only if needed, per shared editorial.
8. **FAQ block** (standard lane only): H2 "Frequently Asked Questions", Only unresolved useful questions, direct answers, and matching optional FAQ JSON-LD.
9. **Bottom product grid**: Standard site-b bottom grid widget. Reuse pattern from recent refresh.
10. **Word count**: Use the length needed to complete the task and deliver the promised asset.

### Step 7: Build useful assets

Deliver the brief's worked example, template, scorecard or diagram. Use actual screenshots for product UI and clearly label hypothetical data. A photograph is optional supporting illustration, not mandatory evidence. Preserve accurate, legible existing assets. Follow `reference/image-system.md` (relative to blog-refresh) for dimensions, encoding, WP REST uploads and visual QA; apply only checks appropriate to the actual asset type. Record asset purpose, source and download paths in the manifest and evidence JSON. Verify each file before upload and verify live readability on desktop/mobile.

### Step 8: Build the create payload

```json
{
  "title": "<page title>",
  "slug": "<slug>",
  "status": "draft",
  "categories": [<id from allowlist>],
  "tags": [<ids from allowlist or new tag flow>],
  "featured_media": <hero attachment_id>,
  "seo": {
    "title": "<the exact post title text, e.g. What Is a Letter of Interest? Never the token #post_title>",
    "description": "<meta description>"
  },
  "post_content": "<full block markup body>"
}
```

### Step 9: Validate payload before create

```
mcp__site-b-wordpress__validate_ai_post_payload({"operation":"create","payload":{...}})
```

Fix all validation errors before proceeding.

### Step 10: Create the draft

```
mcp__site-b-wordpress__create_ai_post_draft({...})
```

Returns the new post id. Capture as `post_id`. The MCP enforces draft status.

### Step 11: Verify authorship and save evidence

Use the author ID justified by the actual attribution and contribution. Do not automatically assign a default individual author. Align the visible byline and theme/body schema. After the final content save, create the evidence JSON per `reference/content-evidence-contract.md`; bind it to the final body hash and post ID. Recreate it after any substantive content change.

### Step 12: Pre-surface gate

Mandatory. Do not advance to publish if any check fails:
- `featured_media == 0`
- any planned inline image attachment_id is 0 or missing
- internal link URL returns non-200 on HEAD
- FAQ schema exists but does not match visible content
- Article author graph conflicts with truthful visible attribution
- mid-article product card present
- Material factual claim lacks supporting evidence

### Step 13: Deterministic verifier gate (mandatory)

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-post-publish/verifier/verify.py \
  --post-id <id> \
  --mode pre-publish \
  --slug <slug> \
  --run-date <iso-date>
```

The publish verifier reuses the refresh check registry with these deltas:
- **Drop**: `backup_exists`, `body_preserves_original_terms`, `body_preserves_backup_terms`, `slug_preserved`, `image_count_preserved`, `mid_article_product_card_removed`, `no_refresh_meta_commentary`, `inline_image_era_mismatch`
- **Add**: `slug_is_evergreen` (no year/month/current/latest/now/today/this/best/new tokens; a best-of post keeps "Best" in the title and drops it from the slug), `slug_not_in_use` (HEAD site-b.example/<slug>/ returns 404 except for the new draft preview), `intent_and_original_value_review`, `seo_meta_description_set`, `seo_title_is_rendered`, `internal_links_resolve` (all 3-5 internal targets return 200), `category_in_allowlist`
- **Keep**: everything else (FAQ block, JSON-LD wrapping, truthful authorship, useful assets, image quality, alt text, schema in script tags, etc.)

Exit 0 = all checks pass. Non-zero = hard block on publish.

### Step 14: Publish via WP REST

```bash
curl -s -X POST -u "$SITE_B_USER:$SITE_B_PASS" \
  -H "Content-Type: application/json" \
  -d '{"status":"publish","date":"<actual first-publication timestamp>","date_gmt":"<iso>"}' \
  "https://site-b.example/wp-json/wp/v2/posts/<id>"
```

Always include `date` explicitly to avoid the `status=future` schedule trap (same as refresh).

Refetch via `mcp__site-b-wordpress__get_ai_post_draft` and verify `status == "publish"`.

### Step 15: Post-publish screenshot QA

After live publish, capture screenshots and visually inspect. Same script the refresh skill uses:

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_desktop.png --device desktop --public
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_tablet.png --device tablet --public
python3 x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/screenshot_qa.py \
  --post-id <id> --out /tmp/site_b_qa_<slug>_mobile.png --device mobile --public
```

Read each screenshot inline via the Read tool. Verify rendering, image legibility, FAQ block placement, no duplicate hero, layout integrity.

If any screenshot fails: identify the cause, update the draft to fix, re-screenshot. If unfixable, revert to draft via WP REST `POST /wp/v2/posts/<id>` with `{"status": "draft"}` and exit `SITE_B_POST_FAILED: <slug> screenshot_qa: <reason>`.

### Step 16: Post-publish tripwire

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-post-publish/verifier/tripwire.py \
  --post-id <id> \
  --slug <slug> \
  --run-date <iso-date>
```

Re-runs the verifier in `post-publish` mode against the live post. If any check fails (WP plugin rewrote content on save, image upload didn't take, etc.), the tripwire reverts the post to draft.

Unlike refresh, there is no "restore from backup" here; the post is new, so the fallback is `status=draft`, which hides the post from the public site while preserving the WP draft for repair.

### Step 17: Discord publish notification

Channel: `#content`. Send via `x_System/Scripts/notify.py`.

**Root message** (concise):

```
**site-b Blog Post published, post <id>** (<approved publication mode>, verifier PASS)

**Title**: <title>
**Live URL**: <live-url>
**Primary keyword**: <primary_keyword> (vol <v>, KD <k>)
**Archetype**: <archetype>
**Word count**: <n>
**Verifier**: <p>/<t> PASS, 0 FAIL, <s> SKIP
**Tripwire**: TRIPWIRE_OK (post-publish <p>/<t> PASS, 0 FAIL)

Full draft summary in thread.
```

Capture the returned message id. Then post a thread reply with the change log covering: H2 outline, internal links chosen, external citations used, image briefs, FAQ questions, verifier output, working doc path.

### Step 18: Sheet writeback

Single call. The planned row already exists in Blog Posts (the research skill wrote it). Publish promotes it from `current_or_future=future` to `current` and fills in the post-publish fields:

```bash
python3 x_System/Skills/marketing/websites/site-b/blog-post-publish/scripts/picker.py complete <slug> \
  --post-id <id> --live-url <live-url> \
  --featured-media <attachment_id> --word-count <n> \
  --title "<final title>" --categories "<comma-separated names>" \
  --tags "<comma-separated names>"
```

The picker sets: `post_id`, `url`, `title`, `categories`, `tags`, `featured_media`, `word_count_est`, `published_date=today`, `modified_date=today`, `status=publish`, `current_or_future=current`, `last_audit_date=today`, and strips the `in-progress: <date>` marker from `notes` (replacing it with `published: <date>`).

The row now belongs to the refresh inventory. The refresh picker will not pick it up until a human or scheduled rule resets `refresh_status=pending` and `refresh_due_date`.

### Step 19: Final output

Emit one of:
- `SITE_B_POST_COMPLETE: <live-url>` on success
- `SITE_B_POST_FAILED: <slug> <reason>` on any failure

## Reference loading map

Load only what the current step needs:
- `site-b/blog-refresh/reference/wordpress-draft-ops.md` for MCP and WP REST hybrid recipes (shared)
- `site-b/blog-refresh/reference/image-system.md` for hero and inline prompt grammar (shared)
- `site-b/reference/editorial.md` for voice direction, FAQ rules, intent-led heading, citation policy, intro hook (shared)
- `site-b/blog-refresh/reference/tool-and-link-refresh.md` for link audit and citation domain map

## Automation

If the owner enables scheduled publishing on macOS, use the following LaunchAgent:

- LaunchAgent: `com.harness.site-b-blog-post-publish.plist`
- Runner: `x_System/Skills/marketing/websites/site-b/blog-post-publish/scripts/run-site-b-blog-post-publish.sh`
- Schedule: use the owner's configured times and time zone, staggered from any refresh job
- Each invocation picks ONE pipeline row, processes end-to-end, exits
- If the picker returns `no_eligible_rows`, the runner exits silently (no Discord error; this is a sign to run research)

## Scripts

Ships under `scripts/`:
- `picker.py` (mirrors blog-refresh picker but targets the unified Blog Posts tab; eligibility filter checks `current_or_future=future` + empty `post_id`; subcommands: `next`, `claim`, `complete`, `fail`, `block`, `sync`, `status`). `complete` accepts optional `--featured-media`, `--word-count`, `--title`, `--categories`, `--tags` flags so the publish lifecycle is one call.
- `run-site-b-blog-post-publish.sh` (LaunchAgent runner; mirrors `x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/run-site-b-blog-refresh.sh`)

## Verifier

Ships under `verifier/`:
- Reuses 80% of the refresh check registry
- Drops refresh-only checks (backup_exists, body_preserves_original_terms, etc.)
- Adds publish-only checks (slug_is_evergreen, slug_not_in_use, intent_and_original_value_review, internal_links_resolve, category_in_allowlist, seo_meta_description_set, seo_title_is_rendered)

## Allowed outcomes

- `SITE_B_POST_COMPLETE: <live-url>` (success, post live, tripwire OK)
- `SITE_B_POST_FAILED: <slug> <reason>` (any failure path; pipeline row marked `failed` or `blocked` per reason)

## Quality standard

A good new post meets these standards:
- Intent-led heading sets up the topic cleanly
- Mode B grounded-observation intro hook
- Complete practical answer with an original useful contribution
- Optional non-redundant FAQs, with matching schema when supplied
- Author schema matches the verified visible attribution
- Material factual claims have direct supporting primary sources
- 3-5 internal links route the reader into site-b's existing inventory
- Choose useful, clean visuals that follow the owner's brand guidelines and the shared image system.
- No mid-article product card; top banner and bottom grid only

The post should read clearly and naturally, meeting the editorial bar of a flagship guide without robotic phrasing or pipeline artifacts.

## Output format

```text
Pipeline row: <idea_id>
Slug: <slug>
Archetype: <archetype>
Lane: <standard | quickbooks>

Draft manifest:
- ...

H2 outline:
- ...

Internal links:
- ...

External citations:
- ...

FAQ block:
- Q1: ...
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
- Discord root message id
- Discord thread reply message id

Sheet writeback:
- Blog Posts row N promoted: current_or_future=current, post_id, url, published_date, status=publish, featured_media, word_count_est, title, categories, tags, last_audit_date all set; notes "in-progress" marker stripped

Flags:
- ...
```

## Related

- Upstream feeder skill: `marketing/websites/site-b/blog-post-research/SKILL.md`
- Sibling refresh skill: `marketing/websites/site-b/blog-refresh/SKILL.md`
- Parent site-b skill: `marketing/websites/site-b/SKILL.md`
- Shared editorial: `marketing/websites/site-b/reference/editorial.md`
- Reference of the pattern this skill is modeled on: `marketing/websites/yourcompany/demand-page/SKILL.md`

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
inbound links that do not come back on republish.

periods, while every automated run reported success.

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).
