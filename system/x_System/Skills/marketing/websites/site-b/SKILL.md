---
name: site-b
description: Manage site-b.example WordPress content via the `site-b-wordpress` MCP server. Create, validate, publish posts and pages, upload media, and list taxonomy.
argument-hint: "[action] [target]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, mcp__bm-wordpress__*
version: 1.3
last_updated: 2026-12-22
---

# site-b Website Skill

> **Copy default:** every headline, subhead, body line and button on this site is written with `marketing/create/copy/value-equation/SKILL.md`. This site's voice, claims and length rules still win the wording.

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every page listed, one change, one two-digit code), never a series of per-page codes; pages beyond the listed manifest need a new approval. A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restore a page with its original date only with the owner's approval. Detail: AGENTS.md "Never Take a Live Page Offline".


Use this skill if you manage a WordPress site configured as site-b (https://site-b.example). Use the `site-b-wordpress` MCP for discovery, validation and compatible draft operations; use direct WP REST for JSON-LD-preserving saves, metadata and media as documented below. Read `reference/editorial.md` for all content work.

## MCP Server

- **Name**: `site-b-wordpress`
- **Server identity**: `site-b-wordpress-ai-pages` v1.0.0
- **Endpoint**: `https://wordpress-mcp.example/mcp` (hosted on Render)
- **Transport**: HTTP, MCP protocol 2024-11-05
- **Auth**: HTTP headers `X-WP-Username` and `X-WP-App-Password` (WordPress application password)
- **Configured in**:
  - the one shared list, `x_System/Scripts/shared-connectors.json`, which names the apps that get it. Never add it straight to an app.
- **When the hosted server returns HTTP 401 but direct authentication succeeds**: `x_System/Scripts/http_mcp_bridge.py site-b-wordpress` answers look-ups from the site's own `site/v1` endpoints: search, read a post or page, schemas, categories, tags. It refuses every save. Save through `blog-refresh/scripts/save_site_b_post.py` as below.

## Credentials

All three values live in macOS Keychain only:

| Keychain item | Service | Value |
|---|---|---|
| `site-b-wp-username` | `harness-secret` | WordPress username |
| `site-b-wp-app-password` | `harness-secret` | WP application password (4-block format) |
| `site-b-wp-mcp-url` | `harness-secret` | MCP endpoint URL |

Read with `__HARNESS_HOME__/x_System/Scripts/get-secret.sh <name>`.

Keep a backup in the approved password manager.

## Re-provisioning

If an app lacks `site-b-wordpress`, run `x_System/Scripts/connector_sync.py sync`. The password is read from Keychain when the
connector starts and never sits in a settings file. Never write credentials into application settings.

## Tool Inventory (16 tools)

**Schema and validation (read-only):**
- `get_ai_post_schema`, `get_ai_page_schema` - fetch field schema for posts/pages
- `validate_ai_post_payload`, `validate_ai_page_payload` - preflight a payload before write (always do this first)

**Posts:**
- `create_ai_post_draft` - create a draft post (status forced to draft)
- `update_ai_post_draft` - update an existing post by id
- `get_ai_post_draft` - read a post by id
- `publish_ai_post` - flip draft to published

**Pages:**
- `create_ai_page_draft` - create a draft page
- `update_ai_page_draft` - update an existing page by id
- `get_ai_page_draft` - read a page by id
- `publish_ai_page` - flip draft to published

**Discovery:**
- `search_ai_content` - search posts and pages by title/content
- `list_pages` - list pages, useful for finding parent_id when creating child pages
- `list_categories` - list post categories (by slug or term id)
- `list_tags` - list post tags

**Media:**
- `upload_media_image` - upload base64-encoded image (jpeg, png, gif, webp). Returns attachment id usable as `featured_media`. **Subject to the ~100KB JSON-RPC body limit, see Media Upload section below.**

## Standard Workflow

The MCP enforces a draft-then-publish discipline: every write creates a draft, you review it on WP, then publish via a separate call.

1. **Plan**: confirm with the owner the content type (post or page), title, target slug, categories/tags, parent (pages only).
2. **Fetch schema** if unsure of field shape: `get_ai_post_schema` or `get_ai_page_schema`.
3. **Build payload**: title, post_content (HTML / Gutenberg blocks), slug, excerpt, categories (slugs), tags (slugs), seo.title, seo.description, featured_media (attachment id or URL to sideload).
4. **Validate**: `validate_ai_post_payload` (or page) with `operation: "create"`. Fix any validation errors before creating.
5. **Create draft**: `create_ai_post_draft` (or page). Save the returned post id.
6. **Show the owner** the draft URL (`https://site-b.example/?p=<id>&preview=true`) and the payload summary.
7. **On approval**: `publish_ai_post` (or page).
8. **Verify**: `get_ai_post_draft` after publish, confirm status is `publish` and the slug/URL match expectations.

## Media Upload

The Render-hosted `site-b-wordpress` MCP server enforces a **~100KB JSON-RPC body limit** (HTTP 413 above that threshold). Base64 inflation adds ~33% overhead, so the raw image must be < ~73KB to upload via MCP. That's too small for photo-realistic blog images (typical 200-650KB at 1200x672).

**Hybrid pattern** (the rule for this site):

- For images < 70KB raw: use `mcp__bm-wordpress__upload_media_image` (base64, MCP). Suitable for icons, small thumbnails, low-res illustrations.
- For images >= 70KB raw (the common case for photos): use the WordPress REST API `/wp/v2/media` endpoint directly with HTTP Basic Auth using the same app password.

Direct REST upload (binary multipart, no base64 inflation):

```bash
curl -X POST \
  -u "$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh site-b-wp-username):$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh site-b-wp-app-password)" \
  -H "Content-Disposition: attachment; filename=<name>.jpg" \
  -H "Content-Type: image/jpeg" \
  --data-binary @/path/to/image.jpg \
  "https://site-b.example/wp-json/wp/v2/media"
```

Returns the standard WP attachment JSON including `id` and `source_url`. Use the `id` as `featured_media` on a subsequent `update_ai_post_draft` or `update_ai_page_draft` payload. Tested with 631KB JPEG -> HTTP 201, ~5 second upload.

The MCP's `featured_media` also accepts a remote image URL for the MCP to sideload server-side. This is a viable third option for images already hosted somewhere public.

**Why the carve-out**: the MCP server's body-parser limit is a server-side configuration on `wordpress-mcp.example` managed by the hosting provider. Until that limit is raised, the WP REST path is the documented bypass for any image > ~73KB. Direct WP REST is also required for schema-preserving content saves, author/date metadata and safe in-place live repairs.

## Audit Fields

Every create/update/publish call accepts two optional fields:

- `requested_by` - audit string, recommend setting to `claude-code-owner` or `codex-owner`
- `source` - audit source, recommend setting to `site-b-skill` or the calling sub-task

These are not sent to WordPress; they're for the MCP server's own audit log.

## Hard Rules

- **Draft first, always**. Never use `publish_ai_*` until the owner has reviewed the draft URL.
- **Validate before create**. Use `validate_ai_*_payload` first; the MCP returns structured errors that are cheaper than a failed create.
- **No em dashes** (vault-wide rule, enforced by pre-tool-use hook).
- **No sensitive YourCompany data**. Keep each brand's financial and customer data separate from published content.
- **No M&A or acquisition talk** in published content.
- **Re-fetch after publish** to confirm WordPress accepted the payload as sent (some plugins rewrite content on save).
- **In-body JSON-LD needs a script tag AND a survival check**. Structured data in post_content must be `<!-- wp:html --><script type="application/ld+json">{...}</script><!-- /wp:html -->`. The MCP PAGE update path strips `<script>` tags on save (Kses filtering), leaving bare JSON that renders as visible curly-quoted text in the body. For pages carrying in-body JSON-LD, write via direct WP REST with the Keychain app password (`blog-refresh/scripts/site_b_auth.py`), then re-fetch `context=edit` to confirm the script tag survived, and fetch the live URL to confirm no `@context` renders as visible text.
- **Never change the status of a live post or page as a cleanup or SEO step (P0).** Drafting, privating, trashing or rescheduling something that is published is taking it offline, whatever the goal (sitemap hygiene, duplicate cleanup, redirect tidying). Removing redirecting URLs from a sitemap does not authorize drafting the underlying content. A redirect may point to the same post under a newer category path, so drafting it can turn the destination into a 404. Checking that the old URL still 301s proves nothing; the redirect TARGET is what readers land on. If a sitemap entry is wrong, fix the cause (the post's category so its permalink matches the live path, or a sitemap exclusion that leaves the post published) and verify every redirect target still returns 200 with the right title before and after. Status changes on established content need the owner's explicit approval of the exact item list, and anything retired on purpose must be recorded with `scripts/live_page_guard.py --retire`.
- **"Publish to Schedule" plugin hijacks plain publishes of posts.** If the site runs the Publish to Schedule plugin, a REST `{"status": "publish"}` on a draft POST (not pages) is turned into `status: future` at the next free slot, days or weeks out, and the original publish date is overwritten. To put a post back live, always send its original `date` and `date_gmt` (calculate UTC using the site's timezone at the original publication date) with the status, then confirm the response says `publish` and the live URL returns 200. Original dates live in the live page guard snapshot, the blog refresh backups ("Original date:" header line, site local time), or Yoast `article:published_time` (UTC) on an archived copy of the page.
- **Credentials Keychain-only**. Check whether the client persists authentication headers in local configuration. The workspace mirror and Codex config must use environment-backed headers, and Keychain remains the source of truth for every re-provisioning path. Never commit `~/.claude.json` to a public repo.

## Connection Troubleshooting

Quick smoke test:

```bash
curl -s -X POST https://wordpress-mcp.example/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -H "X-WP-Username: $(__HARNESS_HOME__/x_System/Scripts/get-secret.sh site-b-wp-username)" \
  -H "X-WP-App-Password: $(__HARNESS_HOME__/x_System/Scripts/get-secret.sh site-b-wp-app-password)" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"smoke","version":"1.0"}}}' | head -5
```

HTTP 200 with `serverInfo.name == "site-b-wordpress-ai-pages"` means the server is up and auth is good. 401 means the app password is wrong or rotated.

The Render server cold-starts; first call after idle can take 30 to 60 seconds.

## Alternatives / Demand Pages (BM variant)

Read `reference/editorial.md` and `reference/alternatives-cron.md` for the governing content and daily execution contracts. Shared YourCompany references are research and integration inputs only; they do not prescribe BM's ranking, roster, word count, FAQs or images. Use evidence-based rankings and adapt the format to the reader's needs.

Evaluate tools specifically for implementing documented procedures in smaller businesses. Define a shared scenario and assess migration effort, approvals, auditability, required skills and when a downloadable manual is enough. Record official feature evidence and actual test observations separately. Include balanced choose/skip advice. An equivalent company.example page is a research starting point, not a roster/order template; explain independent selection and material differences in the research ledger. Never list the incumbent as its own alternative.

YourCompany and YourProduct may be included for relevant substitution use cases. Rank first only when the documented criteria justify first placement for the stated buyer. Commercial preference must not masquerade as an independent finding. Clearly disclose ownership, sponsorship and other material relationships prominently alongside the comparison. Do not fabricate use of any tool or mandatory first-person asides. This changes no other boundary.

Use an H1 with the same wording as the SEO title, a descriptive evergreen title and useful meta description, with natural query wording. Answer the question early and put a real HTML comparison table before the detailed tool discussion. Tool count, article length, section sequence and FAQs follow the task. Show source-backed strengths, limitations and relevant implementation costs. Prefer durable pricing descriptions with links to official pricing; never guess prices. Do not print public schema commentary.

**SEO title formula.** The `<title>` is `{N} Best {Tool} Alternatives`, plus at most ONE modifier, and only when Ahrefs proves it. `{N}` is the real count of ranked tools on the page. A modifier is allowed only when Ahrefs `keywords-explorer/matching-terms` for "{tool} alternatives" (US) shows at least 50 monthly searches summed across terms containing that modifier, AND the page genuinely covers it (for example `for Enterprise Search` on Glean, `& Competitors` only where "competitors" variants are searched). With no evidence, or when Ahrefs is unavailable, the title is the plain formula, even if it is short. NEVER default a modifier: use `for Small Business`, `for Small Teams` or `& Competitors` only when supported by search evidence. No invented qualifiers (`Safer`, `Controlled`, `Practical`), no year. Max 60 characters, no minimum. The benefit line goes in the H1. Build titles with `scripts/site_b_title_formula.py` (`build_title`), which drops any modifier under the threshold. The `seo_title_formula` check in `scripts/site_b_alternatives_verify.py` calls `check_title`, which fails any modifier without Ahrefs evidence (fail closed) and any title that does not start with the count. Tests: `scripts/test_site_b_title_formula.py`. Never retitle an already-live page without the owner's approval of the exact list.

WP mechanics: alternatives are PAGEs. Site B page templates do not reliably render featured_media as a visible hero; embed a useful hero in the body and set featured_media for social when using one. Blogs render the featured hero and must not duplicate it. Use useful screenshots/diagrams/annotated examples; no per-tool photo quota. Actual screenshots must show genuine UI. Verify uploaded media and alt text individually. Save JSON-LD through direct REST, then re-fetch raw and live output. Follow the shared canonical contract after taxonomy, save and cache purge.

Internal links should serve the task. Add relevant contextual inbound links during the publish when existing catalogue passages support them; preserve source publication dates/status and verify live rendering. Target three relevant inbound sources, but document a smaller legitimate set rather than add irrelevant links.

**Anchor text is the product or topic name ONLY.** The linked span is the name of the thing being linked to and nothing else: `LogicGate alternatives`, `Dust alternatives`, `HubSpot alternatives`, `compliance workflow tools`. The surrounding sentence supplies the context and stays OUTSIDE the `<a>` tag. Never wrap a whole sentence, a clause, a descriptive qualifier, or trailing punctuation in the link. Examples to avoid: `<a>LogicGate alternatives by procedure, control, audit, and reporting task</a>` and `<a>Dust alternatives for approval, procedure fit, and audit visibility</a>`. Correct form: `<a>LogicGate alternatives</a> by procedure, control, audit, and reporting task`. Practical test before saving: the anchor reads as a NAME, not a statement, and is at most 7 words. The words `for`, `to`, `that`, `before`, `when`, `which`, `because`, `while` must not appear inside the anchor; they signal a qualifying clause that belongs outside it. (`and`, `by`, `of`, `with` are allowed because real names contain them.) Keep contextual sentences outside the anchor. **Applies to EXTERNAL citation links too:** avoid linking entire citation sentences. Link only the source name ("Vanta's MCP server") and keep the claim outside the tag; no utm/srsltid/#:~:text= hrefs. Enforced for every link by `blog-post-publish/verifier/checks/anchor_text_is_short.py`. Enforced by `blog-refresh/verifier/checks/internal_anchor_is_name_only.py`, which fails any internal anchor over 7 words or containing one of those connectives.

Live QA: confirm bare final URL/canonical/schema/sitemap agreement, indexability, clear title/H1/meta, logical headings, comparison above detail, justified roster/order, evidence for claims, prominent and accurate disclosure of ownership, sponsorship and other material relationships, working useful assets and links, valid optional FAQ schema, truthful dates/byline and no mobile overflow at 390px. Required QA coverage must be complete; record specific justified not-applicable cases. Minimum length and arbitrary counts are not completion gates.

### Existing Site B visual markup mechanics

Use the following proven styling when these components are present. Omit unneeded components and use a one-column tool intro when no image is useful. The SOP software page is a visual reference only, not an authority for current claims or mandatory structure.

12b. **Markup fidelity (required)**: if `site-b.example/sop-software` is the approved reference, matching its HEADING OUTLINE is NOT matching the page. When it uses the custom template (`page-template-best-sop-software`) with hand-written Tailwind markup, default Gutenberg blocks render as plain unstyled prose and look nothing like it. Publish the body as ONE `<!-- wp:html -->` block containing the approved reference markup after confirming its classes exist in the site's compiled CSS:

    - Intro lede: `<div class="text-xl text-darkgray">para<br /><br />para</div>`.
    - What is / benefits pair: one `<div class="bg-whitesmoke mt-24 p-8 rounded grid grid-cols-1 md:grid-cols-2 gap-12 shadow text-lg">` with an `<h2 class="text-3xl text-black mb-6">` in each cell.
    - Winner heading: `<h2 class="text-4xl text-black mb-12 mt-24">Best X alternative: <strong class="border-b-4 border-green">Brand</strong></h2>`. Every later tool: `<h3 class="text-3xl text-black mb-8 mt-24">Name</h3>`.
    - Tool intro row: `<div class="md:border-l-4 border-lightgreen md:px-8 pt-0 pb-6 grid grid-cols-1 mt-10 md:grid-cols-2 gap-12">` with the tool IMAGE in the left cell and `<div class="text-lg text-darkgray">intro<br /><br /><strong class="font-bold">Best for</strong>: ...</div>` in the right.
    - Features/Pros/Cons: one `<div class="bg-whitesmoke mt-12 p-8 rounded grid grid-cols-1 md:grid-cols-2 gap-12 shadow text-lg">`, Features left, Pros then Cons right, headings `<h4 class="text-xl text-black mb-4" style="margin-top:0">` and Cons `<h4 class="text-xl text-black mb-4 mt-8" style="margin-top:32px">`. **The inline `margin-top` is required, not optional** (see the heading-margin gotcha below): without it the theme injects 40px on top of the card's own 32px `p-8` padding, so "Features" floats 72px down inside the card instead of the reference's 32px. Verify the rendered card padding.
    - Bullets: `<ul class="text-black" style="list-style:none;margin:0;padding:0">` and `<li style="margin:0 0 8px 0;padding:0;list-style:none">`. The inline list-style on the LI is required (a theme LI rule beats inheritance and reinstates discs). Icons: Features `<i class="fa-regular fa-angle-right"></i>&nbsp;`, Pros `<i class="fa-solid fa-check text-darkgreen"></i>&nbsp;`, Cons `<i class="fa-solid fa-xmark text-red"></i>&nbsp;`.
    - Pricing line: `<div class="mt-10 text-xl text-black">Check out the <a target="_blank" rel="noopener" class="text-darkgreen hover:text-green underline" href="REAL_PRICING_URL">pricing plan for X.</a></div>`. Always a real link, never plain text.
    - Closing block: `<h2 class="text-4xl text-black mt-24 mb-12" style="margin-bottom:24px"><span class="border-b-4 border-green">X must-have features</span></h2>` then `<div class="flex flex-col md:flex-row justify-stretch gap-12">` with two `<div class="w-full md:w-1/2">` columns of `<h3 class="text-2xl text-black mb-6 mt-10">` + `<div class="text-lg text-darkgray">`. The inline `margin-bottom:24px` is required: `mb-12` (48px) plus the theme's forced 56px h3 margin-top renders a 104px hole under the heading, against the reference's 80px. Verify the rendered heading gap.
    - **Heading-margin gotcha (theme specificity)**: our body renders inside `.site-b-post-content`, and the theme sets `.site-b-post-content h2/h3 {margin-top:3.5rem}` and `.site-b-post-content h3,h4,h5,h6 {margin-top:2.5rem}`. Those selectors have specificity 0,1,1 and BEAT every Tailwind `mt-*` utility (0,1,0), so **no `mt-*` class on a heading ever takes effect on our pages**. sop-software escapes this only because its markup sits outside `.site-b-post-content`. Therefore any heading whose spacing must match the reference needs an INLINE `style="margin-top:..."` / `margin-bottom`. Do not add a `<style>` block and do not rely on the `mt-*` class alone. Verified live values to match: Features/Pros h4 = 32px from card top; Cons h4 = 32px above; must-have H2 to first H3 = 80px.
    - Known and accepted deviation: tool `<h3 class="... mt-24">` renders at 56px rather than the reference's 96px because of the same theme override. That is TIGHTER than the reference, not looser, so leave it alone unless the owner asks; avoid unsolicited spacing changes.
    - Image sizing for the sop-software layout: per-tool images live in the left grid cell at roughly half column width with `class="... rounded shadow w-full h-auto"`; the hero goes BELOW the intro lede capped at `max-width:860px` centered, never full bleed flush under a heading. Keep full-width images separated from headings.
    - **Full-page heading sweep after ANY spacing change (required)**: treat a reported spacing problem as a possible pattern across the page. Never ship a targeted patch. After any spacing edit, enumerate EVERY heading on the page (h2 to h6, including every heading you added this turn), measure computed `margin-top`/`margin-bottom` and the rendered gap above and below each one, run the identical measurement on `site-b.example/sop-software`, and fix every heading that renders LOOSER than the reference. Any heading added in a turn must carry its correct inline margin from the start. Report the full heading table in the reply so the sweep is auditable. Check headings that are the FIRST child of a `bg-whitesmoke ... p-8` card (the What is / benefits band H2s and the Features/Pros h4s). Apply `style="margin-top:0"` if the theme adds 40 to 56px on top of the card's own 32px padding. Check band H2s and card h4s together whenever either is adjusted.
    - Save via direct WP REST (not the MCP page path), then screenshot the LIVE page headlessly at desktop and mobile and compare it side by side with sop-software before claiming a match. Spacing is verified by MEASURING computed margins on both pages (`getBoundingClientRect` deltas), never by eyeballing markup: identical markup can render differently under different parent styles. Keep reference screenshots with the QA evidence.


### Daily publisher and lifecycle

14. **Competitor-only daily publisher**: if enabled by the owner, use the configured site-b post tracker's Posts tab as the sole queue and lifecycle source of truth. When publishing is authorized, use the approved cadence and select relevant comparison topics from the queue. Include adjacent products only when a credible buyer could use them for the same documented task, and explain the limits of the substitution. The page must still target a named product with genuine substitution intent. No generic AEO guides, features lists, category best-ofs, wholly unrelated categories, own-brand alternatives, or coding-agent comparisons. Existing published pages remain live.

    > **Paused publisher policy.** Keep disabled jobs off until explicitly authorized to resume. Preserve the scheduler configuration. Queue rows are kept. No agent turns it back on, builds the next queued page or reports it as broken. Live pages stay live. When testing improvements to existing pages, define the treatment and control groups in advance. Compare performance against untouched controls at predetermined checkpoints. Leave designated controls unedited until the trial ends. Use `page-performance/SKILL.md` for live-page improvements and preserve active controls. Archive original versions before testing.
    >
    > **What a rewrite needs** (editorial criteria): something a reader cannot get elsewhere (a real install or run, what does and does not move over, a stay-or-leave answer), direct answers to the queries Google already shows the page for, claims checked at the vendor's page, no self-made scores and no text about how the page was made.

    Reuse the configured scheduler and run-cron.sh only when the job is enabled. Entry point scripts/run-site-b-aeo-page.sh calls scripts/site_b_alternatives_run.py. Read reference/alternatives-cron.md for the automated creation and QA evidence contract. Only if the owner enables Slack announcements, announce each successful alternatives publish in the approved publishing channel using scripts/site_b_alternatives_run.py via slack-api post_to_auto_approved_channel.py using the authorized bot credential. The announcement is idempotent on the live URL (channel read before send, plus readback after) and is best effort: a Slack failure is written to the tracker row Last Error rather than failing a page that is already live. scripts/site_b_alternatives_sheet.py reads fresh headers and verifies every writeback to the existing Posts tab; if the owner has authorized database updates, also upsert published PAGE metadata into the configured content database's Pages tab without changing audit fields.

    Require explicit approval for the exact publishing scope before enabling automated publication. The agent creates a draft and submits a content-hash-bound QA receipt. The wrapper independently verifies the draft, publishes, verifies the live page, updates both spreadsheets, and sends the verified live URL to the existing Discord thread. It reads the actual message back and stores its ID and URL. Notification failures remain pending, alert #errors, and retry without creating another page. A full-lifecycle lock and one-per-Eastern-day guard prevent overlapping claims and extra publishes. Missing receipts, duplicate slugs, generic topics and failed QA fail closed. Never unpublish an existing page to repair it.

    Test with scripts/test_site_b_alternatives.py and DRY_RUN=1 on the runner. Dry-run/status never claim or mutate the sheet. Reconcile interrupted runs against the exact WordPress slug and receipt before retrying; never blindly release stale claims. Add competitors in the existing sheet with Type Alternative, Page Type page, Lane set to the appropriate configured product identifier, Target Slug, Competitor, Target Keyword, Status queued and Source URL. After any bulk queue addition, run scripts/site_b_alternatives_conflicts.py across the complete authenticated WordPress posts and pages inventory. Confirmed exact-slug or same-alternatives-intent collisions are retained as auditable tracker rows but changed to Status duplicate-existing and QA Status blocked-duplicate, with the existing WordPress ID and live URL recorded. Never delete collision rows or leave them queued. Review-only broader or narrower title matches require inspection rather than automatic blocking. reference/alternatives-seed.json is migration provenance only, never a runtime queue. The legacy picker rejects mutations.

14b. **PrimeIndexer submissions are off until the owner enables them**:
    when enabled, submit every live site-b alternatives, comparison or best-of page, plus the hub, to PrimeIndexer
    (`utilities/api/primeindexer-api/`) once it is live. This binds every publishing path, cron or by hand.

    - Runner: the owned-sites job, `utilities/api/primeindexer-api/scripts/owned_sites_sync.py`, scheduled daily on the
      configured runner. It reads the site-b sitemap, which lists every one of these pages, checks each is live, never pays twice, and
      sends failure or low-credit alerts only to an owner-approved channel. Agents never buy credits.
    - Include site-b numbers in the owner's approved reporting schedule and channel, if configured.
    - Retire duplicate indexing jobs only with the owner's approval to prevent redundant submissions.
      By hand after a manual publish: `scripts/site_b_primeindexer_sync.py --no-post` (`--dry-run` lists what it would send).

### Alternatives hub page

15. **Every comparison page has a parent**: the hub at
    [https://site-b.example/alternatives](https://site-b.example/alternatives) (slug `alternatives`)
    lists every site-b comparison page, grouped by category. It is GENERATED, never hand curated, so it cannot
    go stale.

    - Manifest of record: `reference/alternatives-hub.json` (category -> name, path, description).
    - Renderer and CLI: `scripts/site_b_alternatives_hub.py` with `render`, `build [--publish]`, `add`, `verify --url`.
      `build` rebuilds the whole body from the manifest and refuses a save the body did not survive byte for byte.
    - The daily publisher calls `update_hub()` in `site_b_alternatives_run.py` inside `finalize()`, in the SAME run that
      published the page, after the sheet writeback and `sync_master`. It appends the entry, then re-reads the LIVE hub
      and RAISES if the new URL is not rendering there. A hub that did not update fails the run; the page stays live and
      the row is already written, so nothing is republished or taken offline. `add()` is idempotent on the path.
    - **The list never runs ahead of the live hub.** `add()` and `build` go through `publish_hub()`: drop
      any entry whose page is not HTTP 200 on the live site (a draft is never linked), save to WordPress with up to 3
      attempts, and write `alternatives-hub.json` ONLY after WordPress confirms the body. It refuses the update if the
      page being added is not live, or if many entries look dead at once (a site fault, never a reason to strip the hub).
      An entry already in the list but missing from the live hub is republished, not skipped.
    - **Ordering:** `finalize()` runs its live gate with `verify(..., hub=False)`, because
      a new page cannot be on the hub before `update_hub()` adds it. Running the `listed_on_hub` gate before the hub
      step can halt the run before the new entry is added. `update_hub()`
      now records `listed_on_hub` after the add. A run that dies at the hub step leaves the row published with Discord
      pending, and the next run's pending sweep (and `retry-notify`) calls `update_hub()` again.
    - Category comes from `hub_category()`, a keyword match over title, target keyword, competitor and slug, with the
      lane as the fallback. The one-line description is the page's own Yoast meta description, so the hub never invents
      a claim the page does not make.
    - Anchor is the NAME only and `check_anchor()` enforces it at build time: at most 7 words, none of
      `for to that before when which because while`. A competitor whose natural anchor breaks that rule fails loudly
      rather than shipping a bad anchor. `Best AI agent for property management` became `Property management AI agents`
      for exactly this reason.
    - Every comparison page carries a link BACK to the hub as the last block of its body. New pages get it from the
      cron; backfill existing pages and verify each live link individually.
    - **The hub update is part of publishing, on EVERY path, not just the cron.** Any turn that
      publishes or first makes live a comparison, alternatives or best-of page, by cron, by hand through WP REST, or by
      any future script, MUST add it to the hub in the SAME turn and then verify at the LIVE hub before reporting the
      page as shipped. A page that is live and not rendering on the hub is an orphan and the work is not done. By hand
      the two commands are `scripts/site_b_alternatives_hub.py add --name ... --path ... --category ... --description ...`
      then `scripts/site_b_alternatives_hub.py verify --url <live url>`; the cron does the same through `update_hub()`.
    - Enforced, not merely stated. `scripts/site_b_alternatives_verify.py` now carries two checks that fail the QA receipt:
      `hub_backlink` (the page body links to `/alternatives`) and `listed_on_hub` (the LIVE hub renders this URL).
      Both are exercised offline in `scripts/test_site_b_alternatives.py`, including a case proving a page whose hub entry
      is missing fails rather than passing quietly.
    - Drift check: `scripts/site_b_alternatives_hub.py audit` (read-only, no credentials) compares LIVE against LIVE: every
      published comparison page must render on the live hub, and every live hub entry must answer HTTP 200. It exits 1
      naming any missing page or dead link, and reports manifest drift for information. It never trusts the manifest. Run it after any manual publish or bulk change. It ignores `/library/`
      glossary entries, which use the word without being comparison pages.
    - `/<hand-coded-page>` is deliberately NOT cross linked: it runs the hand-coded `<page-template>.php`
      template, so its body is not ours to append to. It is still listed ON the hub.

16. **Route hardcoded footer edits to the theme maintainer**: check whether the footer "Get to Know Us" column is hardcoded in the
    `site-b` theme template or managed through a WordPress menu or widget (check `wp/v2/menus` to determine whether footer links are
    managed through a menu). When a footer change requires theme access beyond the authorized connector,
    route the requested link and placement instructions to
    whoever maintains the theme. Never route around this with a browser session or a code-snippet plugin. The exact
    line to add, matching its siblings:

    ```html
    <a class="mt-2 text-base block text-lightgray yourco-btn-hover-text-darkblue"
        href="https://site-b.example/alternatives">Software
        Alternatives</a>
    ```

## Sub-skills

- `site-b/page-performance/SKILL.md` - scheduled page optimization workflow for existing content, off until the owner enables it: at most one careful body-only edit a day, checked live, scored against controls, with all offline/noindex/pruning moves strictly gated by `live_page_gate.py`. Assign one workflow exclusive editing responsibility for the comparison pages.
- `site-b/blog-refresh/SKILL.md` - targeted refresh of existing live blog posts. Photo-realistic image system, draft-then-publish gate, deterministic verifier, post-publish tripwire.

## Email and CRM Infrastructure

**Sender of record: HubSpot only.** Use the designated HubSpot portal for email sequences, lead-capture forms and marketing automations.

**Verify the active sender.** A legacy `mailchimp-for-woocommerce` script can remain visible after migration and does not establish which service sends email. Do not assume any Mailchimp automation is running. Do not propose Mailchimp as a destination for any new lead-capture or sequence work; route everything to HubSpot.

**Lead capture flow:** identify the relevant Gravity Forms lead form. Verify the corresponding conversion event and contact creation in HubSpot. Inspect the form config and notifications in the authorized Gravity Forms editor (Notifications tab shows what fires on submit; Confirmations tab shows the post-submit redirect).

**Sequence audit gate (mandatory before any paid traffic):** a sequence can trigger successfully without producing measurable engagement or conversions. Any plan that depends on the email sequence converting leads must first re-audit engagement at the email-level in HubSpot UI (the contact-level counters may be unreliable; check email-level open/click stats) and verify the sequence is not landing in spam.

**API scope check:** verify that the authorized token has the necessary `content`, `forms` and `automation-access` scopes before use. To read or edit the workflow, forms, or marketing emails, use the HubSpot UI (Workflows, Forms, Marketing emails) or request a scope upgrade on the PAT before attempting any programmatic sequence work.

## Related

- Use the approved password manager for WordPress access.
- The app password supports authorized WP REST content writes; the MCP adds validation and AI-friendly schemas.
- YourCompany WP equivalent: `marketing/websites/yourcompany/blog/SKILL.md` (different MCP, different brand, different rules)
- Site B voice brief: `Efforts/YourCompany/Marketing/site-b-voice.md`
- Site B Master Content Database: Google Sheet `GOOGLE_FILE_ID`

[[Work]]

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
