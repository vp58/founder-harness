---
name: yourcompany-bofu-page
description: Plan and create YourCompany BOFU hub clusters and child drafts via MCP. Use for new BOFU hubs, adding BOFU children, or refreshing BOFU cluster pages, with mandatory Ahrefs, GSC, GA, SERP, and GEO research before drafting.
argument-hint: [cluster] [topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, Bash, WebSearch, WebFetch, mcp__00000000-0000-4000-8000-532933618378__*
deps: [marketing/websites/yourcompany, utilities/api/slack-api]
version: 1.2-hero-pose-variety
status: draft
last_updated: 2026-12-22
---

## P0: WordPress Content-Only Access Boundary

Use only explicitly authorized WordPress content permissions. Refer administrative changes to the designated site manager.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Request from the site manager, never attempt directly: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify authorization separately for help centre installations. Public read access does not grant write permission. Refer unauthorized changes to the site manager.
- Scope every job up front into "our granted controls" vs "needs site manager approval" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Never use higher-privilege credentials to bypass the authorized scope.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


## Automation Mode

`Mode: auto-publish` is off until the owner has recorded permission for this job. Without that record, stop at the draft and ask. With it, a scheduled run works like this.

- Skip the human approval gates at Step 14 and Step 15. After all QA gates pass and the deterministic BOFU verifier returns exit `0`, publish immediately.
- The hard rule "NEVER publish without explicit human approval" is satisfied only by the owner's recorded permission for that run.
- All QA gates still apply. If any gate fails, do NOT publish. Output `BOFU_FAILED: <slug-or-content-key> <reason>` and stop.
- The deterministic verifier is a hard gate. Non-zero exit blocks publish even if the draft appears correct by inspection.
- The verifier includes the `content_gate` check (sunset products, banned register, concrete opener, non-empty headings). It fails CLOSED: a raised exception is a failure, not a pass. Run `verifier/content_gate.py --payload <draft.json>` on the payload before you write it to WordPress so a bad draft never reaches a live object.
- The cron wrapper also runs the BOFU tripwire post-publish. If it fails, the wrapper trashes the just-published BOFU object and marks the row failed.
- Auto-publish and automated team-chat notifications (e.g., Slack, if used) are off until the owner turns them on. If enabled in `Mode: auto-publish`, do NOT post notifications directly; instead, emit an exact draft notification block and let the cron wrapper post it to the owner's configured channel after the tripwire passes.
- After publish, update the `BOFU` tab in the master content sheet and verify the write by reading the row back.
- Output tokens at the end of the run, exactly one `BOFU_META` line on success and exactly one final status line:
  - `BOFU_META: {"object_id":"<id>","entry_type":"hub|child","hub_id":"<hub id>","hub_slug":"<hub slug>","child_count":"<count-or-blank>","working_doc":"<path>","wp_url":"<edit url>","published_url":"<live url>"}`
  - `BOFU_COMPLETE: <live url>`
  - `BOFU_FAILED: <slug-or-content-key> <reason>`
- In `Mode: auto-publish`, also emit:
  - `SLACK_DRAFT_ROOT_BEGIN`
  - one exact root message draft for `#marketing-landing-pages`
  - `SLACK_DRAFT_ROOT_END`

When `Mode: auto-publish` is NOT present, the normal human-gate behavior applies unchanged.

# YourCompany BOFU Cluster Sub-Skill

Creates or refreshes BOFU clusters and BOFU child pages on company.example using the newer BOFU plus hub system discussed in Slack during April 2026.

The BOFU system is a hierarchical custom post type with top-level hubs and child BOFUs. Use the confirmed contract below, then still re-check the live schema at runtime before drafting in case the server changes.

Mandatory shared context: `yourcompany/references/website-content-operations.md`

## What This Skill Is For

Use this skill when the target is:

- a BOFU cluster hub with multiple child pages
- a new hub that needs to be created
- an existing hub that needs new child pages added
- commercial or shortlist intent
- directly tied to a category, software, solution, comparison, workflow family, or other high-intent query cluster
- intended to collect commercial performance data early, not just publish informational content

Typical examples:

- hub: `/hub/sop-software/`
- hub: `/hub/compliance-management/`
- hub: `/hub/best-tools-lists/`
- child page: `/hub/compliance-management/policy-management-software/`
- child page: `/hub/best-tools-lists/best-audit-management-tools/`

This is NOT the demand-page workflow. Demand pages are long-form root-URL SEO guides with TOCs, many H3s, and FAQ-heavy informational intent. BOFU clusters are money-page systems: a parent hub plus multiple commercial-intent child pages designed to learn quickly from live publishing.

## Current Rollout Assumption

Assume there are zero trustworthy live hubs unless the current run verifies otherwise.

This skill must work for software, workflow, comparison, industry, template bridge, best-tools, and regulated-work clusters.

Do not assume older live category pages are already part of this new hub system.

For the architecture history and Slack reasoning, read:

- [references/slack-context.md](references/slack-context.md)

## Before Writing

Read these files before drafting any BOFU cluster:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`

Load these files before drafting any BOFU cluster:

3. `Efforts/YourCompany/Marketing/yourco-voice.md`
4. `Efforts/YourCompany/Marketing/yourco-positioning.md`
5. `Efforts/YourCompany/Marketing/yourco-facts.md`
6. `Efforts/YourCompany/Marketing/yourco-customer-stories.md`, when proof is needed
7. `Efforts/YourCompany/Marketing/yourco-seo-keywords.md`

Load any additional cluster-specific research docs that match the target topic.

If the cluster overlaps compliance, audit, ISO, policy, QMS, SOX, or regulated workflows, also load:

8. Your SEO taxonomy document (if you maintain one)
9. Your URL decision matrix (if you maintain one)
10. Your BOFU content briefs (if you maintain them)

If the cluster overlaps broader SEO prioritization or internal-link planning, also load the relevant current reports in:

11. `x_System/Assistant/seo/reports/`

Only load the cluster-relevant files, not the entire reports directory.

If you need the last known BOFU MCP contract, read:

- [references/mcp-contract-2026-04-28.md](references/mcp-contract-2026-04-28.md)

If you need the BOFU research pre-step, required sources, fallback logic, and per-page brief schema, read:

- [references/research-prestep.md](references/research-prestep.md)

## YourProduct-topic pages: one owner per query

Before any company.example page or brief on a YourProduct topic (YourProduct category terms, key use cases, or competitor-alternative queries), read `x_System/Assistant/seo/yourproduct_query_owner_map.json` and run `seo_gsc_cannibalization.py` on both `--site yourcompany` and `--site yourproduct`. If product.example already owns the query, extend or link to that page instead of adding a second one. Reason: Search Console previously showed both sites earning impressions for the same YourProduct queries, which splits ranking (detail in `aio-outreach/SKILL.md`). Live-page changes still need `live_page_gate.py`.

## 2x Outlier Promotion Rule

Within a BOFU cluster, any child page whose 28-day GSC clicks reach 2x the cluster median becomes the template for the next 3 child pages built (structure, comparison framing, FAQ pattern), and its keyword's sibling variants are added to the cluster plan as candidate children. Log the outlier and the briefs it seeded in the cluster working doc.

## Hard Rules

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
No exceptions.

```text
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, periods, or restructure.
NEVER reference: YourCompany founding year, age of company, "since YYYY", "over a decade", "N years".
NEVER publish without explicit human approval, unless running in auto-publish mode as defined in the Automation Mode section above.
NEVER create and publish in one step. Draft first, always.
NEVER modify a published BOFU page in place while preparing a draft or refresh.
  If the source page is live, create or use a separate draft and keep the live page untouched until approval.
NEVER assume the contract is unchanged just because this skill was tested once.
  Re-run the live schema check and capture the result in the working document first.
NEVER assume older live category pages are already wired into the new hub system.
NEVER claim a field is writable unless the live MCP schema proves it.
NEVER skip the working document.
NEVER skip the duplicate check.
NEVER skip the cluster decision.
NEVER skip the hub architecture decision.
NEVER draft a BOFU hub or child without an Ahrefs lookup for that target term. Try MCP tools first, then fall back to the direct API script at `scripts/ahrefs_keyword_lookup.py`. Only block if both are unavailable.
Note: `ahrefs_keyword_lookup.py` now routes through the shared cached client `utilities/api/ahrefs-api/scripts/ahrefs_client.py`. Repeat (endpoint+term) lookups within ~21 days return from a local disk cache and cost 0 Ahrefs units. On a quota / rate-limit error (HTTP 403/429 quota) the script FAILS FAST and does NOT retry the same query on the second key (if multiple keys share one workspace, retrying can trigger duplicate overage charges). It exits non-zero with a clear quota message so the gate handles it. See `utilities/api/ahrefs-api/README.md`.
NEVER skip GSC for an existing or adjacent YourCompany URL when data access is available.
NEVER skip GA or GA4 baseline checks for an existing or adjacent YourCompany URL when data access is available.
NEVER improvise long-tail, tangential, or commercial modifier keywords outside the documented research brief.
NEVER treat SERP shape, AI Overview risk, or GEO signal as optional for a BOFU target.
NEVER leave a created or published BOFU object unsynced from the master YourCompany content spreadsheet.
  Use the `BOFU` tab in `YourCompany Website Master Content Database` and verify the readback after every write.
NEVER publish a new BOFU hub or child page without posting a publish announcement to `#marketing-landing-pages`.
  In interactive runs stage it as an Approve card with `request_approval.py`; auto-publish runs use `post_to_auto_approved_channel.py`. Never MCP Slack send tools.
NEVER ship a cluster without explicit proof architecture.
  Every BOFU child page needs product proof, workflow proof, and buyer-orientation proof.
NEVER build near-clone pages.
  A cluster needs coherent variation, not templated duplication with swapped nouns.
NEVER ship a BOFU child page without its own header picture from Step 9.5: something real, or a labelled illustration.
  The default theme fallback is not acceptable for any new BOFU child page. Hubs are unaffected; hubs do not have a hero.
NEVER reuse the same hero image across two child pages in the same cluster.
  Each child must have its own generation. Cluster cohesion comes from voice, proof, and links, not from cloned imagery.
NEVER omit content.hero.image_alt on a BOFU child draft.
  Start it with "Illustration" when the picture was generated, and describe what it shows.
NEVER write to the refresh_* columns from the BOFU create or publish flow.
  refresh_status, refresh_reason, refresh_priority, refresh_due_date, and refresh_completed_on are owned by the future bofu-page-refresh skill, not this one. Existing values must be preserved on upsert. The upsert_master_bofu_row.py helper does not accept refresh CLI args; do not add them, do not pass values to those columns from this skill.
NEVER ship a BOFU child hero whose native aspect ratio is outside 1.00 to 1.50.
  Below 1.00 is portrait, which renders disproportionately tall on the page. Above 1.50 is 16:9-class widescreen, which renders too short. Inside the band the cluster cohesion comes from the brand palette and style, not from exact pixel-matching render heights. Re-roll or pick a different idea from the 5 brainstormed; never crop or pad, post-processing is forbidden.
NEVER write a BOFU hero scene description without first reading the child page's actual hero copy, section copy, and FAQ topics from the live BOFU object.
  The scene description cannot be written from the slug or page title alone. The working doc must show the page content summary used.
NEVER write a BOFU hero scene description without brainstorming 5 directionally divergent ideas first.
  The 5 ideas are written in the working doc with angle labels (literal, tangential, word play, use case, surreal, or any other angles that produce real divergence). The picked idea must reference which of the 5 was chosen and why. Free-association with a single metaphor is rejected.
NEVER ship a BOFU cluster run where two siblings ended up with the same composition skeleton.
  Diversity across the cluster is the architectural goal. Cohesion comes from the brand palette and style, not from matching compositions. If two siblings collide, revise the weaker one's scene and re-generate.
NEVER update a BOFU through Claude tool wrappers like `mcp__yourco-wordpress__*` or through the thin `/wp-json/yourco/v1/ai-bofus/<id>` REST endpoint.
  Both paths skip `save_post` and leave WP Rocket and Cloudflare serving the old hero until natural cache TTL expires (observed at 45+ hours). The only correct path is direct HTTPS to the YourCompany WordPress MCP server at `https://wp-mcp.company.example/mcp` via the `set_bofu_featured_media.py` script (or its analogues for other operations). That path runs `wp_update_post()` on the WP origin, which fires `save_post`, which fires the cache-purge hooks.
NEVER let a hero ship if its props show inconsistent geometry across instances.
  Multiple instances of the same prop (cards in an orbit, tabs in a stack, pages in a row) must have matching shape, crisp edges, and consistent perspective. Warped, crumpled, melted, or wavy renderings of objects that should be flat clean shapes are a hard fail and require re-roll.
NEVER let more than 1 in 6 siblings in a cluster end up with the "holds up at chest height" or "to the camera" pose.
  That pose is the safe stock-photo choice, so models fall back to it. When you write the five ideas, give each a different pose.
NEVER write a hero scene description without first naming the chosen pose verb explicitly.
  Name one clear action (kneels, climbs, reaches, examines, sits, sculpts) and keep to it in the description.
```

Treat a BOFU cluster as a commercial parent hub plus multiple buyer-intent child pages. The cluster matters more than any single page. Treat each BOFU child as a shortlist or evaluation page, not an informational guide.

For the static checklist, frontmatter template, and default page spine, read:

- [references/working-doc-template.md](references/working-doc-template.md)

## Pre-Flight Checklist

Copy the checklist from:

- [references/working-doc-template.md](references/working-doc-template.md)

## Workflow

Follow these steps in order. Steps marked [AUTO] proceed without human input. Steps marked [HUMAN GATE] require explicit written approval before continuing.

---

**[AUTO] Step 0: Verify the live BOFU and hub surface**

Before drafting, verify the live MCP surface and record the exact contract in the working doc.

First, run the live schema check. If you need the last verified baseline before doing that, read:

- [references/mcp-contract-2026-04-28.md](references/mcp-contract-2026-04-28.md)

Minimum facts to capture:

- exact BOFU page tool names
- exact hub tool names
- whether separate schema endpoints exist
- whether validate endpoints exist
- whether draft versus publish states exist
- whether preview URLs are exposed
- whether parent or hub assignment is page-owned or hub-owned
- exact writable fields the schema exposes
- whether the current system supports `/hub/` pathing
- whether the current system still needs any manual WordPress fallback for the current run
- whether your configured WordPress MCP server (e.g., `https://wp-mcp.company.example/mcp`) exposes `featured_media` as an updateable field on the bofu update tool (verify against the live schema). All BOFU updates go through that MCP server via direct HTTPS, never through Claude tool wrappers. Hub schema is not expected to expose `featured_media`; record that hubs are skipped for hero work.

Required working-doc output:

```text
BOFU MCP discovery
- Tool names:
- Schema endpoints:
- Draft model:
- Publish model:
- Hub assignment field:
- Writable page fields:
- Writable hub fields:
- Hierarchy support:
- URL path contract:
- Manual fallback required:
- Response shape notes:
- Open gaps or ambiguous fields:
```

If the exact BOFU toolchain is unavailable in the current session, stop and report the blocker clearly instead of fabricating a payload.

---

**[AUTO] Step 1: Confirm the cluster topic**

Decide the cluster before selecting pages.

Document:

- cluster name
- target hub slug
- cluster type
- why this cluster matters
- whether the goal is refresh-led, net-new-led, or mixed

Supported cluster types include:

- software category
- workflow family
- best-tools list family
- comparison family
- industry family
- compliance or regulated-work family
- template bridge family

Do not bias the skill toward any single topic family.

---

**[AUTO] Step 2: Confirm hub architecture**

Pick one of these modes explicitly:

- existing live hub already wired into BOFU system
- manual hub page created in WordPress first, BOFUs created via MCP
- full MCP hub plus BOFU workflow

Default to `full-mcp` when the live runtime check passes. Use `manual-first` only if the current runtime check shows a real blocker.

**Auto-create the parent hub when it does not exist (mandatory for cron runs).** When the row being processed is a child (`bofu_row_type=child`) and the parent hub identified by `hub_id` or `hub_slug` does not exist live on YourCompany, the cron must create the hub as part of this run, BEFORE drafting or creating the child. Children cannot be parentless per the MCP contract.

**Root demand-page collision check, mandatory before any hub auto-create.** BOFU hubs may coexist with root demand pages only when the working doc records a canonical verdict and the hub is positioned as a BOFU aggregator, not as a replacement for the root page.

Before creating any missing parent hub, check the root demand URL:

```text
https://company.example/<hub_slug>/
```

If the root URL returns HTTP 200:

1. Record the root URL, status, final URL, title if available, and template or content-family evidence in the working doc.
2. Treat the default verdict as `mixed cluster` when the BOFU hub has a distinct aggregator role and the child target is narrower than the root demand-page intent.
3. Treat the verdict as `refresh supporting` when the root demand page is the better canonical page for the head term and the BOFU row is better handled as a narrower child under an existing umbrella hub.
4. Treat the verdict as `blocked` when no distinct BOFU aggregator or child angle exists. Do not create the hub or child. Mark the sheet row blocked with the collision evidence.
5. Preserve the root demand page as the canonical owner of the broad informational or product-category intent unless a separate human-approved redirect or merge decision exists.
6. If continuing with a hub under `mixed cluster`, make the hub self-canonical, differentiate the hub copy as buyer-stage aggregation, link the hub back to the root demand page as the broader category guide, and link any child back to the root demand page where it helps clarify scope.
7. Do not add inbound internal links from the root demand page to the new hub unless the anchor naturally supports a BOFU cluster path. Existing high-value root pages are guardrails, not free link inventory.

Required working-doc output:

```text
Root demand-page collision check
- Root URL checked:
- HTTP status and final URL:
- Existing page role:
- Canonical verdict:
- Decision:
- How the hub or child is differentiated:
- Guardrail links:
```

Pre-flight existence check, in order:

1. If `hub_id` is non-empty, call `get_ai_bofu_hub` via direct HTTPS to `https://wp-mcp.company.example/mcp` with `{ "id": <hub_id> }`. If it returns a published hub, capture its `permalink` and `id` and proceed to Step 3 with the existing hub.
2. Otherwise call `list_ai_bofu_hubs` via direct HTTPS with `{ "slug": "<hub_slug>", "status": "publish", "per_page": 5 }` and look for a hub whose `slug` equals the target. If a match is found, capture its `id` and `permalink` and proceed.
3. If neither lookup returns a live hub, create one before drafting the child:
   - Derive the hub title from `hub_slug` (e.g. `policy-management-software` → "Policy Management Software"). The cluster `topic_cluster` and `primary_keyword` from the sheet row are additional context for tone, but the hub title should be a clean, evergreen category noun phrase, not a long-tail variant.
   - Write a 2 to 3 sentence hub description that defines the category and explains how YourCompany fits, derived from the same cluster context used for the child. No revenue, ARR, customer counts, or other prohibited claims.
   - Generate hub SEO `title` and `description` from the same hub title and description.
   - Call `validate_ai_bofu_hub_payload` first. Re-roll the description if validation rejects it.
   - Call `create_ai_bofu_hub_draft` then `publish_ai_bofu_hub`, both via direct HTTPS to `wp-mcp.company.example`. Capture the returned `id`, `slug`, and `permalink`.
   - Re-fetch with `get_ai_bofu_hub` and assert the hub is `publish` and the permalink resolves to HTTP 200 before proceeding.
4. Use the resolved hub `id` (existing or newly created) as the `hub_id` for the child draft in Step 12.
5. Record the resolved hub_id, hub_slug, hub_permalink, and whether the hub was pre-existing or auto-created in the working doc.

**Step 2b: Wire inbound internal links when the hub was auto-created in this run.** This is mandatory when the hub was just created in Step 2 (newly auto-created). Skip this when the hub already existed before this run.

A new hub has zero inbound internal links on day one, which kneecaps its discoverability and authority. Before drafting the child, seed 6 inbound internal links pointing to the new hub: 3 from existing blog posts and 3 from existing demand pages. Use the Ahrefs MCP and the WP REST API to do this directly.

Procedure:

1. **Find blog candidates.** Use the Ahrefs MCP `site-explorer-pages-by-traffic` or `site-explorer-top-pages` with a URL filter for `https://company.example/blog/` and a keyword filter on the hub's primary keyword and 1 to 2 close variants. Take the top 10 by traffic, then pick the 3 where a link to this hub fits naturally given the post's topic. If Ahrefs returns nothing relevant, fall back to the WP REST search `GET /wp-json/wp/v2/posts?search=<keyword>&per_page=20&_fields=id,title,slug,link`. Skip blog posts that already link to the hub (rare but possible if the hub was created in a prior session).
2. **Find demand-page candidates.** Same approach but filter for top-level URLs (no `/blog/`, no `/hub/`). These are YourCompany demand pages such as `/sop-software/`, `/business-process-management-software/`, `/document-control-software/`. Use Ahrefs `site-explorer-top-pages` with no path prefix filter and apply keyword-based ranking. WP REST fallback: `GET /wp-json/wp/v2/pages?search=<keyword>&per_page=20&_fields=id,title,slug,link`. Pick the 3 demand pages where the hub link fits naturally.
3. **Add the link on each target page (6 total).** For each target:
   - Fetch the current content via `GET /wp-json/wp/v2/posts/<id>` (or `/pages/<id>`) with HTTP Basic Auth using your configured WordPress API credentials.
   - Find an existing natural anchor phrase in the body that matches the hub's category noun phrase (e.g. on a blog post about SOPs, look for an existing mention of "workflow automation" to link from). Do NOT inject new sentences. Do NOT append paragraphs. The anchor must already be in the existing copy. If no suitable anchor exists, drop this candidate and pick another from the top-10 list.
   - Anchor-text rules: use the hub's category noun phrase verbatim or a tightly-related variant (e.g. anchor = "workflow automation software" for hub `workflow-automation-software`). Do NOT use generic anchors like "learn more", "click here", "here", or "this guide". Do NOT use the hub's exact long-tail keyword if it forces unnatural phrasing.
   - Replace the first occurrence of the anchor phrase with `<a href="<hub permalink>">anchor</a>` in the post content. Only the first occurrence per page. Never link the same phrase twice on one page.
   - Forbidden patterns (this is the meta-commentary rule from the runner): never frame the link as "YourCompany already covers this in", "see our other guide on", "we have related content on". The link must read as a contextual reference in the existing sentence, not as a self-referential inventory note.
   - Update via `POST /wp-json/wp/v2/posts/<id>` (or `/pages/<id>`) with the updated content. This endpoint fires `save_post` which triggers the cache purge.
   - Re-fetch and assert the anchor is present and the href matches the hub permalink.
4. **Verify.** After all 6 are wired, HEAD-check the new hub URL and confirm it's still HTTP 200. Record the 6 target URLs, the 6 anchor phrases, and the 6 successful update timestamps in the working doc under a section "Hub inbound-link wiring".
5. **Failure handling.** If you can find fewer than 3 blog or 3 demand candidates with natural anchor placement, do NOT inject artificial sentences to hit the count. Record what you wired and what was missing, and continue to the child. The next planning pass for this cluster will add more inbound links as more children publish.

Hubs do not get heroes. Skip Step 9.5 when this run is creating only a hub (no child queued). When this run creates a hub plus a child in one pass, the hero generation in Step 9.5 still applies to the child only.

Hubs do not get heroes. Skip Step 9.5 when this run is creating only a hub (no child queued). When this run creates a hub plus a child in one pass, the hero generation in Step 9.5 still applies to the child only.

---

**[AUTO] Step 3: Duplicate and overlap check**

Search existing YourCompany content before creating anything new.

Check:

- existing BOFU pages on the same query family
- existing live pages already covering the same child terms
- existing demand pages on the same query family
- existing blog posts already owning the same intent
- existing canonical or supporting pages from relevant strategy materials

Document:

- the exact overlapping URLs
- whether each child-page target is a refresh, a net-new page, or blocked by cannibalization

---

**[AUTO] Step 4: Canonical decision check**

Review cluster ownership before choosing the page actions.

Use the cluster-relevant canonical or strategy docs if they exist.

Write a one-line verdict:

`Canonical verdict: [rebuild canonical | refresh supporting | mixed cluster | blocked | merge candidate] because [reason].`

If no canonical doc exists for the cluster, say so explicitly and make the best evidence-based decision from current search intent and existing URLs.

---

**[AUTO] Step 5: Build the cluster keyword set**

Build the batch as a cluster, not as isolated pages. This is a mandatory research gate, not a quick brainstorm.

Use the full checklist in:

- [references/research-prestep.md](references/research-prestep.md)

Run this for the hub term and for every child-page target.

Document:

- hub head term and target child terms
- refresh vs net-new verdict for each target
- fastest-to-ship terms vs highest-commercial-value terms
- primary keyword plus 5 to 15 close variants per page
- matching terms, related terms, and search suggestions
- volume, keyword difficulty, traffic potential, CPC, parent topic, and trend notes
- intent and SERP overlap notes
- top SERP archetypes, AI Overview presence, and zero-click risk
- competitor leaders, content gaps, and cited-page patterns
- GSC protect, strengthen, and ignore tiers when a related YourCompany URL exists
- GA or GA4 baseline when a related YourCompany URL exists
- tangential and long-tail opportunities worth weaving into the page
- template, support, or adjacent educational pages that can bridge internal links

The objective is to launch a coherent cluster fast enough to learn. The child count can vary by cluster. Do not assume a fixed size unless the run explicitly calls for one.

If live GSC or GA access is unavailable in the current environment, fall back to the latest relevant vault reports, note the quality downgrade explicitly, and continue. Missing live access is not permission to skip the research note.

---

**[AUTO] Step 6: Create the working document**

Path:

`Efforts/Work/Create/bofu-page/YYYY-MM-DD {cluster-slug}.md`

Use the frontmatter and required section template from:

- [references/working-doc-template.md](references/working-doc-template.md)

Master sheet for this workflow:

- spreadsheet: `YourCompany Website Master Content Database`
- sheet ID: `GOOGLE_FILE_ID`
- tab: `BOFU`

Before any sheet write:

- read the live BOFU header row first
- confirm the target columns by header name, not memory
- after each write, read the target row back and record the result in the working doc
- notes-on-anomaly rule (P0): whenever a row's status is set to failed, skipped, or blocked, a dated human-readable reason MUST be written into the notes column (use `upsert_master_bofu_row.py --anomaly-reason "..."`, which appends it automatically); the sheet itself must answer "which ones were skipped and why"

---

**[AUTO] Step 7: Write the hub brief**

Before any child-page prose, define the parent hub strategy in the working doc:

- hub term
- hub purpose
- what the hub intro explains
- how children will be listed
- what makes the cluster coherent
- internal-link expectations
- whether the hub itself should rank, route, or both

Then define the cluster-level commercial strategy:

- target buyer
- trigger moment, what made them search now
- category promise
- YourCompany's fit across the cluster
- strongest cluster differentiators
- important non-fit or caveat
- CTA objective
- proof sources available right now
- proof sources still missing

This brief is mandatory. If the buyer, CTA, or differentiation is fuzzy, the cluster will collapse into generic category content.

---

**[AUTO] Step 8: Write the child-page brief matrix**

For each child page, capture:

- target term
- slug
- refresh vs new
- page angle
- overlap risks
- keyword brief summary
- buyer nuance
- CTA nuance
- proof nuance
- SERP and GEO nuance

This matrix is the heart of the cluster rollout.

---

**[AUTO] Step 9: Write the BOFU outline pattern**

Write a reusable H2-level outline pattern for the cluster, then note where each child page deviates.

Default outline pattern:

1. What [category] or [solution family] does
2. Signs you need it
3. What to look for when comparing options
4. How YourCompany fits the category
5. Use cases or workflows
6. Comparison or evaluation section
7. FAQs
8. CTA

The outline must also include:

- where the main CTA appears
- where proof appears
- where sibling or parent hub links appear
- whether a comparison table is needed

---

**[AUTO] Step 9.5: The child page's header picture (per child)**

Runs once per child page. Hubs do not have one. The rules are in `yourcompany/references/image-system.md`.

1. **Read the page content** from the live BOFU object first. Do not choose a picture from the slug or title alone.
2. **Look for something real.** A capture of the owner's product from a demo account, or a photo the owner may use, comes before any illustration.
3. **Otherwise make a labelled illustration.** Write down five different ideas, pick the one that belongs only to this page, and describe it in two or three sentences. No app screens, dashboards, logos, seals, approval stamps, customers, or anything a reader could take for a photograph of a real person or place. Vary the idea and the pose across sibling pages.
4. **Generate it:**

   ```bash
   python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/generate_hero_bofu.py \
     --scene "<the scene description>" \
     --output /tmp/bofu_hero_<child-slug>.png
   ```

5. **Open it at full size and show it in the conversation.** Make another if there are extra hands, impossible objects, garbled words, or anything that looks real and is not.
6. **Size:** at least 1024 by 768, between square and 3:2 landscape.
7. **Write the record** (`python3 x_System/Skills/marketing/websites/yourcompany/scripts/image_truth.py template illustration`) and check it. The alt text starts with "Illustration" and goes into `content.hero.image_alt`. Put the caption, or the word "Illustration", where readers can see it on the page.
8. **Record in the working document,** by child slug: the idea and why, the picture path, the record path, and the alt text.

The image URL in the generator's sidecar is what Step 12 passes as `featured_media`.

---

**[AUTO] Step 10: Draft the pages**

Draft for buyers who are already category-aware.

Writing requirements:

- **Target word count: 400 to 450 words across all body copy combined** (hero description, section_2 body, product cards, FAQ answers, CTA copy). Verifier hard-fails outside 380 to 475. Recent pages have drifted to 480-560 words. Tighten paragraphs and drop redundant filler to stay in band. Do NOT pad to hit the floor; if the topic is genuinely thin, trim FAQ count rather than inflating prose.
- lead with commercial clarity, not a slow educational intro
- define the category quickly
- keep paragraphs tight
- use specific workflow language
- show the operational problem YourCompany solves
- avoid generic filler
- include explicit decision criteria
- include at least one section where YourCompany is positioned honestly against alternatives
- answer the primary query quickly, then cover the high-value fan-out terms from the research brief naturally
- use tables, FAQs, and scannable subheads where the SERP and AI-summary pattern make them useful
- keep proof-bearing facts in crawlable body copy, not only in images or design flourishes
- set `content.hero.image_alt` from the alt-text recorded in Step 9.5 for every child page

Cluster rule:

- pages must feel related but not duplicated
- each child page needs a distinct angle or sub-intent
- if two child pages read like near-clones, the matrix is wrong

What strong BOFU copy sounds like:

- "Use this when..."
- "Choose this if..."
- "This matters when your team needs..."
- "Where YourCompany fits best..."
- "If you need deep board-level GRC reporting, use X. If you need recurring operational execution, use YourCompany."

What weak BOFU copy sounds like:

- "In today's fast-paced landscape..."
- "Businesses of all sizes..."
- "All-in-one transformation..."

---

**[AUTO] Step 11: Validate payload**

Build payloads only after Step 0 discovery is complete.

Validation requirements:

- every field name matches the live schema
- carry-forward fields are preserved on update
- hub or parent assignment is explicit
- slug and parent path match the selected cluster architecture
- no field is passed purely because a prior skill used it
- any unsupported field is removed and logged
- do not pass `requested_by` or `source` into validate calls unless the live validator explicitly accepts them

If the MCP exposes separate validate endpoints, use them before create or update.

If the live schema shape is unclear, check the last verified tool names in:

- [references/mcp-contract-2026-04-28.md](references/mcp-contract-2026-04-28.md)

---

**[AUTO] Step 12: Create drafts**

Create drafts only after validation passes.

For every BOFU child create or update, set the `featured_media` field to the image URL from the Step 9.5 sidecar (or to an existing WP attachment id) by running:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/set_bofu_featured_media.py \
  --post-id <bofu post id> \
  --featured-media-url "<image_url from sidecar>"
```

The script POSTs directly to `https://wp-mcp.company.example/mcp` (the YourCompany WordPress MCP server) via JSON-RPC + SSE, calling the `update_ai_bofu_draft` tool with the username and app password from Keychain (`yourco-wp-username`, `yourco-wp-app-password`). The WP MCP sideloads remote URLs into the media library, performs `wp_update_post()`, fires `save_post`, and that fires WP Rocket and Cloudflare cache invalidation. The page goes live with the new hero on the next request.

Hubs do not get a `featured_media`; the hub schema does not expose it.

After the script returns, re-fetch via the same MCP server's `get_ai_bofu` tool (or read back via `set_bofu_featured_media.py` with the same `--featured-media-id`) and assert `featured_media != 0` and `featured_media` matches the attachment id. Record the result in the working doc.

If the WP MCP server returns "could not be found, is parentless, or is not AI-managed" for an object that should be AI-managed, the BOFU was created outside the AI flow and the WP MCP cannot edit it. In that case the fix is to flip the AI-managed flag on the post (an EPD task) rather than working around it with a thinner REST path. Do not bypass the WP MCP just because it returns this error; thin-REST writes will leave the cache stale.

Record in the working doc:

- draft IDs
- preview URLs
- edit URLs
- final payload snapshot or field summary
- hub assignment result
- per-child `featured_media` attachment id and `featured_media != 0` readback result
- which pages are blocked vs ready

Then upsert the BOFU master-sheet rows for every created or updated hub or child:

- tab: `BOFU`
- matching order:
  - `content_key`
  - `wp_object_id`
  - `published_url`
  - `canonical_url`
  - `target_slug`
- required fields at draft stage:
  - `content_key`
  - `title`
  - `content_family = bofu`
  - `subtype = hub|child`
  - `status`
  - `current_or_future`
  - `primary_keyword`
  - `secondary_keywords`
  - `topic_cluster`
  - `search_intent`
  - `funnel_stage = bofu`
  - `canonical_url`
  - `target_slug`
  - `wp_object_id`
  - `wp_draft_url`
  - `source_sheet_id`
  - `source_tab`
  - `source_row_id`
  - `notes`
  - `last_updated`
  - `bofu_row_type`
  - `hub_slug`
  - `hub_id`
  - `parent_hub_title`
  - `parent_hub_url`
  - `cluster_name`
  - `child_count`
  - `research_status`
  - `working_doc`
- preserve existing values on update for performance and refresh fields the current run does not own
- use:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/upsert_master_bofu_row.py \
  --title "<hub or child title>" \
  --subtype "<hub|child>" \
  --status "<planned|draft_ready|published|blocked|failed>" \
  --current-or-future "<future|current>" \
  --primary-keyword "<primary keyword>" \
  --target-slug "/hub/<hub-slug>/<child-slug>/" \
  --wp-object-id "<wp object id>" \
  --wp-draft-url "<preview or edit url when draft exists>" \
  --canonical-url "https://company.example/hub/<hub-slug>/<child-slug>/" \
  --published-url "https://company.example/hub/<hub-slug>/<child-slug>/" \
  --priority "<P0|P1|P2>" \
  --notes "<short sync note>" \
  --bofu-row-type "<hub|child>" \
  --hub-slug "<hub-slug>" \
  --hub-id "<hub id>" \
  --parent-hub-title "<hub title>" \
  --parent-hub-url "https://company.example/hub/<hub-slug>/" \
  --cluster-name "<cluster slug>" \
  --child-count "<number>" \
  --research-status "<planned|verified|blocked>" \
  --working-doc "__HARNESS_HOME__/Efforts/Work/Create/bofu-page/YYYY-MM-DD <cluster>.md"
```

Record the helper output and readback summary in the working doc.

If the BOFU object does not support preview URLs in a future run, record the exact limitation.

---

**[AUTO] Step 13: QA**

Minimum QA:

- title matches the target keyword intent
- hub assignment is correct
- cluster cohesion is clear
- no cannibalization conflict was ignored
- CTA is explicit
- proof is present, not promised
- buyer-language fit is strong
- unsupported fields were not silently dropped
- no prohibited claims or stale positioning

Child-only hero QA (hubs are unaffected):

- every child has a unique hero, no two siblings share an attachment id
- every child has `featured_media != 0` on the readback in Step 12
- every child has non-empty `content.hero.image_alt`
- if any child draft was created without `featured_media`, the run is blocked from publish

If the live surface supports post-create fetch, re-read the created drafts and confirm the saved fields match what was intended.

---

**[HUMAN GATE] Step 14: Surface the cluster draft**

## Standing Defences (P0, structural)

The content gate below catches a bad page at publish time. These three catch the
failures a publish-time gate structurally cannot.

### 1. Live drift sweep, weekly

`scripts/sweep_live_bofu.py` re-reads every PUBLISHED BOFU page and re-applies
the CURRENT content gate to content that was published under older rules.

A publish-time gate sees each page only once. Live pages that passed at publish can
still go stale later when a product or feature is sunset. Without periodic re-checks,
stale pages remain live undetected. The periodic drift sweep is that
missing half.

- Read only. It never edits, republishes, or trashes. Remediation is a human
  call, because a rule change that fails 60 live pages is as often a rule
  problem as a content problem.
- Fails LOUD: exit 1 on drift plus a Discord `#errors` post naming the slugs.
- Fails LOUD when it cannot run at all: exit 2 and a separate `#errors` alert,
  because a silent sweep must never read as a clean estate.
- A page it cannot read counts as drift, not as a pass.
- Scheduled by `launchagents/com.harness.bofu-drift-sweep.plist`, Mondays
  07:15, through `run-cron.sh`. Latest report:
  `x_System/Assistant/logs/bofu-drift-sweep-latest.json`.

Run it by hand any time: `python3 scripts/sweep_live_bofu.py --no-notify`

### 2. Error-path coverage, not just happy-path

`verifier/test_error_paths.py` drives the pipeline into each FAILURE state and
asserts the failure branch runs to completion.

The tripwire bug survived because every test and every healthy cron run took
the happy path. The branch that trashes a bad publish only executes when a
publish is already broken, so its `NameError` shipped and sat there. A safety
net that raises is worse than no safety net, because the pipeline reads as
covered.

Covered branches: tripwire trash-on-failure, `--no-trash`, trash API error,
unparseable verifier output, healthy pass-through, content gate failing closed
on an exception, a raising verifier check counting as a failure, and the sunset
list working as a single registration point.

Run before any change to the verifier, tripwire, or gate:
`python3 verifier/test_error_paths.py`

### 3. Static lint for the never-executed branch

`verifier/lint_error_paths.py` finds undefined names and argparse attribute
mismatches anywhere in the pipeline, including in branches no test reaches.
This is what would have caught `args.no-trash` on the day it was written.

`python3 verifier/lint_error_paths.py` defaults to the BOFU pipeline and exits
non-zero on any finding. It takes paths, so it also sweeps sibling pipelines:
`python3 verifier/lint_error_paths.py ../ ../../site-b`

### Registering a future sunset product

One place, one line. Add the term to `SUNSET_PRODUCT_TERMS` in
`verifier/content_gate.py`. The publish gate, the post-publish tripwire and the
weekly live sweep all read that same list, so a new sunset is enforced on new
pages and detected on old ones from the same edit. Do not add the term anywhere
else. `test_error_paths.py` asserts this single-source behaviour.

### Alerting

The `#errors` route used by the BOFU runner and the sweeper was verified end to
end in a live test by posting through `discord-api/scripts/send_message.py
--channel-id errors --mention-owner` and reading the message back out of the
channel. If you change the alert path, re-verify by reading the channel, never
by reading the code.

## Content Gate (P0, hard, fails closed)

`verifier/content_gate.py` is a deterministic content-quality gate. It runs as
the `content_gate` check inside `verifier/verify.py`, so it blocks both the
pre-publish gate and the post-publish tripwire. It can also be run standalone
on a draft payload BEFORE you write anything to WordPress:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/verifier/content_gate.py \
  --payload <draft-payload.json>
```

Exit `0` means clean, `1` means a blocking rule failed. Do not publish on `1`.

Blocking rules (any one of these blocks a publish):

- **no_sunset_product_mentions.** Sunset products are LOCKED. No BOFU payload
  may carry a retired `products.<sunset>` card or any registered sunset product name anywhere in its content,
  in any field, at any casing. This is a hard block, not a style note. Add any
  future sunset product to `SUNSET_PRODUCT_TERMS` in `content_gate.py`, which
  is the single source of truth.
- **no_banned_register_phrases.** Category-spec voice is banned outright:
  "use this category when", "choose this category when", "strong software
  should", "the right system does more than", and the pre-existing filler list.
  Copy must address a person with a problem, not someone shopping a category.
- **section_2_opens_concrete.** The first sentence of `section_2.description`
  must name a concrete failure the buyer recognises, in the buyer's nouns.
  It may not open with a definition of the software category ("X software
  helps teams...") or with what a class of product ought to do.
- **required_headings_present.** Every rendered heading slot must be non-empty:
  hero title and description, `section_2` title and description, CTA title,
  `products_heading` when product cards exist, `features.heading` when feature
  items exist.

Advisory (reported, never blocking): `concrete_proof_above_fold`. Prefer one
concrete, checkable fact (a named customer, a number) in `section_2` or the
product cards rather than buried in FAQ five.

Failure modes that produced this gate:

- Without periodic sweeps, live BOFU pages can keep shipping a retired product card with a
  "Learn more" link long after a product is sunset.
- Without this check, a BOFU page can ship pure
  category-spec voice with zero concrete detail, while its single strongest
  proof point sat in FAQ answer five below the CTA.
- Several pages shipped with an empty `products_heading`.
- `verifier/tripwire.py` referenced `args.no-trash`, which raised at runtime,
  so the post-publish trash-on-failure branch had never actually worked.

Product cards are optional. Omit any template product-card
keys that correspond to sunset or deprecated sub-products
instead of carrying them forward.
Do not populate a retired card and do not pad `products` with
empty keys to satisfy a check. The verifier's `structured_payload_present`
now passes when the page has either a populated product card or at least
three populated `features.items` under a non-empty `features.heading`; an
empty-keys `products` dict does not count. Previously, several
drafts were blocked because the old check demanded a non-empty
`products` object.

Note on heading levels: `section_2.title` renders as an H3 on every BOFU child
page. That is the theme template, not a content bug, and changing it is a
request to the site manager. Never attempt it directly. See
the applicable WordPress access policy.

Auto-publish carve-out: when running with `Mode: auto-publish`, skip this step entirely. Record the review summary in the working doc instead, then proceed directly to the deterministic verifier and Step 15 publish path.

Present:

- cluster name
- hub slug
- chosen architecture
- child-page matrix
- canonical verdict
- keyword and performance intelligence summary
- draft URLs or preview URLs
- edit URLs
- cluster CTA logic
- proof plan used
- any schema limitations discovered
- master-sheet row status and readback summary
- exact Slack publish draft for `#marketing-landing-pages`
- recommendation, publish now, revise, or block

Do not publish until the owner approves the exact action.

---

**[HUMAN GATE] Step 15: Publish approved hub or child pages**

Auto-publish carve-out: when running with `Mode: auto-publish`, do not wait for written approval. Run the deterministic BOFU verifier first:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/verifier/verify.py \
  --object-id "<draft id>" \
  --mode pre-publish
```

If exit code is non-zero, do NOT publish. Output `BOFU_FAILED: <slug-or-content-key> verifier-pre-publish: <failed-checks>` and stop.

If exit code is `0`, publish immediately. The cron wrapper will independently run the post-publish tripwire and trash the BOFU object if it fails.

Only after the owner approves the exact action:

- publish the hub if it is part of the approved action
- publish each approved child page
- re-read every published object after publish

Record in the working doc:

- final live URLs
- final statuses
- any publish warnings
- whether the action covered hub only, child only, or both

Then update the matching BOFU sheet rows so the tab reflects the published state:

- `status = published`
- `current_or_future = current`
- `published_url`
- `published_date`
- `last_updated`
- `child_count` for any published hub row

Use the same helper:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/scripts/upsert_master_bofu_row.py \
  --title "<hub or child title>" \
  --subtype "<hub|child>" \
  --status published \
  --current-or-future current \
  --target-slug "/hub/<hub-slug>/<child-slug>/" \
  --wp-object-id "<wp object id>" \
  --published-url "https://company.example/hub/<hub-slug>/<child-slug>/" \
  --published-date "<YYYY-MM-DD>" \
  --bofu-row-type "<hub|child>" \
  --hub-slug "<hub-slug>" \
  --hub-id "<hub id>" \
  --parent-hub-title "<hub title>" \
  --parent-hub-url "https://company.example/hub/<hub-slug>/" \
  --cluster-name "<cluster slug>" \
  --child-count "<number>" \
  --research-status verified \
  --working-doc "__HARNESS_HOME__/Efforts/Work/Create/bofu-page/YYYY-MM-DD <cluster>.md"
```

Read the row back immediately and record the verified result in the working doc before calling the publish step complete.

---

**[AUTO] Step 16: Post publish announcement to Slack**

After publish succeeds, post a publish update to `#marketing-landing-pages`.

Use:

- interactive runs: stage an Approve card with `request_approval.py --no-wait --send-operation slack_post`; the daemon posts it after the tap
- auto-publish runs: do not send Slack directly. Emit the exact root draft between `SLACK_DRAFT_ROOT_BEGIN` and `SLACK_DRAFT_ROOT_END`, then let the cron wrapper post it with `x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py` after tripwire passes.

Do not use MCP Slack send tools directly; post announcements through the approval or auto-approved wrapper script.

Minimum message fields:

- hub title linked to the live hub URL using Slack mrkdwn
- each newly published child title linked to its live URL
- whether this was a new hub, a new child, or both
- cluster slug
- working doc path
- any important rollout note, for example if an older canonical URL still has an unresolved coexistence decision

Record in the working doc:

- Slack channel name
- Slack message draft used
- Slack timestamp or permalink when available

At the end of the full workflow, emit:

- `BOFU_META: {"object_id":"<id>","entry_type":"hub|child","hub_id":"<hub id>","hub_slug":"<hub slug>","child_count":"<count-or-blank>","working_doc":"<path>","wp_url":"<edit url>","published_url":"<live url>"}`
- `BOFU_COMPLETE: <live url>` on success
- `BOFU_FAILED: <slug-or-content-key> <reason>` on any failure

## BOFU Cluster QA Questions

Before recommending publish, answer these explicitly:

1. Does each child page target a buyer who is ready to evaluate the solution?
2. Is the category promise clear in the first screenful?
3. Does each page explain where YourCompany fits, not just that it exists?
4. Is the hub architecture strategically correct?
5. Does the cluster strengthen the term family instead of fragmenting it?
6. If this cluster ranks, does it produce commercially useful next steps?

If any answer is "no", the cluster is not ready.

## Scope Rule

This skill is cluster-agnostic.

It must support:

- creating a new hub for any valid BOFU cluster
- adding pages to an existing hub
- mixing refreshed pages and net-new pages inside one cluster
- handling clusters that are software-led, workflow-led, comparison-led, or industry-led

If the skill starts drifting toward one specific cluster's assumptions, remove that specialization and move the cluster-specific logic into the working document for that run instead.

## Related

- Parent manual: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Demand-page system: `x_System/Skills/marketing/websites/yourcompany/demand-page/SKILL.md`
- Legacy stub to revisit after BOFU MCP is confirmed: `x_System/Skills/marketing/websites/yourcompany/use-case/SKILL.md`

- Verified MCP baseline: `references/mcp-contract-2026-04-28.md`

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
inbound links that do not come back on republish. The run
still reports success, so nobody notices.

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `marketing-websites-yourcompany-bofu-page` (`routine_type: goal_driven`).

- **Outcome:** Capture bottom-of-funnel commercial search demand for YourCompany with verified, non-cannibalizing hub and child BOFU pages that drive qualified signups. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Non-brand impressions, clicks, and verified qualified signups on published BOFU pages without cannibalizing parent hubs. **Review horizon:** 28 days. **Harm if stalled:** High-intent buyers evaluating workflow software find competitors instead of YourCompany.
- **Move:** Validate cluster coexistence and one-owner-per-query rules, produce and QA-verify the planned BOFU page plus compliant visual assets, publish within granted WordPress content types, pass desktop/mobile live UAT, and update the BOFU master tracker. Never stop at a status report.
- **Experiment:** When testing a BOFU template block, comparison table, or conversion CTA with uncertain lift, log one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline, violate YourProduct/YourCompany query ownership, or bypass the fail-closed content gate.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, `bofu-drift-sweep` results, and recent owner or team feedback since the last run. Mark prior BOFU patterns `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update template guidance after two repeated outcomes.
- **Discovery:** Inspect BOFU trackers, Search Console cluster signals, signup attribution analytics (e.g., Metabase, if used), competitor comparison SERPs, and internal product docs by signal type for up to 3 rounds, expanding from winning commercial clusters, and record productive sources.
- **Output:** Emit only verified BOFU drafts (or published pages with live URL and QA proof, if auto-publish is enabled by the owner), or concrete blockers; stay silent when no actionable item or learning exists.
