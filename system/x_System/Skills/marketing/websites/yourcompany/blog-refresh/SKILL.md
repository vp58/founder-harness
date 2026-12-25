---
name: yourcompany-blog-refresh
description: Targeted refresh workflow for existing YourCompany blog posts. Use for partial updates such as title/meta refreshes, dead-link fixes, intro rewrites, section patches, internal links, CTA swaps, FAQ add-ons, and hero image updates within the existing article.
argument-hint: "[post url or slug] [refresh scope]"
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
deps: [marketing/websites/yourcompany, utilities/api/slack-api, skill-update]
version: 1.17
last_updated: 2026-12-22
---

## P0: WordPress Access Boundaries

Confirm the permitted content types and operations with the site administrator before editing.

- With the owner's approval, use only the `yourco-wordpress` MCP tools for granted content operations (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Refer these changes to the person who runs the website and never attempt them yourself: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify help center permissions separately and route changes through its designated administrator.
- Scope every job up front into "granted controls" vs "needs the website administrator" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Direct WordPress credentials must NOT be used to route around this policy; all content operations must go through the guarded `yourco-wordpress` bridge for granted content types only. The bridge hides and refuses site-level tools.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


## Automation Mode

`Mode: auto-publish` is off until the owner has recorded permission for this job. Without that record, stop at the draft and ask. With it, a scheduled run works like this:

- Skip the human approval wait at Step 12. After all QA gates pass AND the deterministic verifier (Step 11.5) returns exit 0, publish immediately.
- The hard rule "NEVER publish without explicit human approval" is satisfied only by the owner's recorded permission.
- All QA gates (operational, preservation, editorial, pre-surface) still apply with full rigor. If any QA class fails, do NOT publish. Output `BLOG_REFRESH_FAILED: <url> <reason>` and stop.
- The Step 11.5 verifier is a hard gate. A non-zero exit blocks publish even if the agent's self-graded QA passed. The cron wrapper also runs the verifier post-publish as a tripwire. A failure fails the run and is reported; the page stays live (never set a live post to draft).
- All Slack notifications (Step 13) still fire normally with full change detail.
- The staging draft cleanup still happens after live verification.
- At the end, output exactly one of:
  - `BLOG_REFRESH_COMPLETE: <url>` on success
  - `BLOG_REFRESH_FAILED: <url> <reason>` on any failure

When `auto-publish` is NOT present, the existing human-gate behavior applies unchanged.

The production wrapper performs an exact WordPress object-family preflight
before invoking this skill. When a single-segment URL resolves to `pages`
instead of `posts`, the wrapper permanently removes the bad Blog Posts queue
row, clears its due date, emits `BLOG_REFRESH_REROUTED_COMPLETE`, and exits zero.
That is a successful routing result, not `BLOG_REFRESH_FAILED`; no blog output
blocks or blog tripwire apply because the blog worker never ran.

# YourCompany Blog Refresh Sub-Skill

Use this when an existing YourCompany blog post needs a targeted refresh within the existing article.
This skill is a coordinator. It owns scope, preservation policy, draft editing, and final QA. It delegates deep specialist audits in parallel before editing begins.

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

Before any refresh work, read:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`

## 2x Outlier Promotion Rule

When selecting the next refresh from the queue, first check the cohort: any YourCompany post whose 28-day GSC clicks are at least 2x the median of the posts refreshed in the last 30 days is an outlier. An outlier's structure, angle, and heading pattern become the brief template for the next 3 refreshes in the same lane, and its primary keyword's sibling variants (vs/alternative/how-to/template forms) are appended to the queue sheet as new candidate rows. The data picks the template, not taste. Log the outlier and the 3 briefs it seeded in the refresh manifest.

## Core Rule

For old posts, always execute a refresh.
Keep the work inside a true refresh:
- preserve the article's identity
- modernize what is weak, broken, or outdated
- do not drift into article replacement

If a post is weak or outdated, apply the highest-leverage refresh possible within the refresh envelope. Do not skip the refresh because the post has deeper weaknesses.

For changes to these editorial instructions, use the synthetic offline pilot in
`evals/README.md` alongside `reference/evals.md`. Its replay checks preserve
failure and uncertainty and cannot certify changed-skill effectiveness. Live model
adapters remain unavailable until fixture-only configuration and tool isolation
are demonstrated. This pilot does not create or publish real drafts or replace
the existing editorial and production QA gates.

## Use / Don't Use

Use this skill when:
- the URL should stay the same
- the core topic is still correct
- at least 60% of the body should remain intact
- the user asks to refresh, tighten, update, fix, improve, or modernize an existing post

Do not use this skill when:
- the post needs a new angle, new target keyword, and a new section structure
- the request is really a different article hiding inside an old slug

## Instruction Priority

Apply instructions in this order:

1. Protect live-post integrity.
2. Protect draft data integrity.
3. Preserve factual accuracy and current relevance.
4. Preserve strong original editorial value.
5. Improve the highest-leverage weak or outdated material.
6. Stay inside refresh bounds.
7. Tighten only after preservation and modernization decisions are complete.
8. If preservation and tightening conflict, preserve.
9. If deeper improvement would exceed refresh scope, stop at the best valid refresh inside the refresh envelope.
10. If the draft becomes flatter, thinner, or more generic than the original without strong justification, fail QA.

## Preservation Bias

- preserve the original title unless explicitly asked to change it
- preserve the original canonical slug unless explicitly asked to change it
- preserve existing YourCompany templates, article links, and YouTube embeds when still relevant
- preserve the overall article skeleton, section order, and visible feel where possible
- preserve accurate, engaging stories, examples, references, and explanatory beats by default
- replace only what fails relevance, accuracy, quality, or operational checks

## Autopilot Default

- preserve article depth by default
- preserve the strongest examples, stories, and explanatory beats by default
- preserve interesting legacy references when still accurate and still useful
- modernize what is outdated, broken, misleading, redundant, or clearly weak
- do not materially reduce body word count unless failing material requires removal
- if preservation and optimization conflict, preserve

## Anti-Patterns

These are failure modes the verifier checks below exist to prevent. Each one ships when the agent self-grades preservation but the deterministic verifier has no jurisdiction; never assume the rule is soft.

**Article identity erasure.** The post title promises one thing, the body delivers something else. Failure shape: the body becomes generic content about the post's operational subject while the title's distinctive imagery disappears entirely from the prose. The verifier check `title_body_coherence` requires the title's most-distinctive bigram to appear in the body. Never strip a title's defining theme term out of the body even if the modernization story makes it tempting.

**Cumulative drift across refreshes.** Each refresh looks reasonable compared to the prior one but the post has drifted far from where it started over N refreshes. Failure shape: each refresh expands lightly on the prior body, but the prior body was already a refresh-induced rewrite, and so on backwards. The rolling backup check (`body_preserves_backup_terms`) hides this because each refresh diff is small; the original-body check (`body_preserves_original_terms`) compares against the oldest WP revision retained, which is the only floor available without an external archival source.

**Hero overlay drops the title's anchor word.** The agent shortens the post title to fit the hero's 6-word overlay limit and drops the title's most-distinctive bigram in the process, leaving the overlay topic-adjacent but identity-less. The verifier check `hero_overlay_title_match` requires the title's most-distinctive bigram to appear in the hero's `title_text` (read from sidecar). The shortening must keep the bigram, even at the cost of dropping function words elsewhere in the title.

**B2 composite misalignment.** Subject sits outside the template circle. The B2 step in `x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py` is supposed to scale and position the subject inside the circle. When it misaligns, the hero looks broken but the agent's self-grade stamps the visual gate as PASS. The verifier check `hero_subject_in_circle` measures actual subject-pixel overlap with the circle and requires at least 70%.

**Wrong-prop hero.** A literal operational prop (handheld document, paper artifact, screen device, stationery item) substituted for a metaphorical title's imagery. Failure shape: the body is operational so the agent maps the prop to the body's mechanics, even though the title is non-literal and would have produced a different scene under the imagery test. Filling the prop with on-topic content does not fix this; the prop type is the wrong choice when the title is metaphorical. Fix is at the brainstorm stage: the title's distinctive bigram drives concept 1 in the unified hero brainstorm at `yourcompany/references/image-system.md` Hero Pipeline, and an office-prop concept disqualifies whenever the title fails the imagery test. The `subject_brief` in the sidecar must reference the title's imagery, not the prop's printed contents.

**Empty `alt_text` on the hero.** Accessibility violation and missed SEO. Failure shape: heroes uploaded via the bare WP REST API skip the alt_text field, leaving `alt_text` empty by default. The verifier check `hero_alt_text_set` enforces non-empty alt_text, length >= 10, and not just the slug or title. Heroes must be uploaded via `x_System/Skills/marketing/websites/yourcompany/scripts/upload_blog_hero.py`, which sets alt_text from the sidecar.

**Orphan hero uploads.** Multiple `blog_hero_final_*` PNGs uploaded in the same run window, with an abandoned candidate not used as `featured_media` by the current post and not attached to another post or staging draft through the WordPress media `post` field. Failure shape: the agent's first upload fails a downstream check (often the slug-filename match), the agent re-renders and re-uploads under a corrected filename, and the first upload is left in the media library with no active post attachment. The verifier check `hero_no_orphan_uploads` flags these. It must not flag a candidate attached to another live post or staging draft. The wrapper retry path applies the same attachment safety check before trashing verified orphans.

**Self-graded inline QA without doing the work.** The agent recites the inline visual gates and rubber-stamps PASS without genuinely inspecting the rendered hero. Verifier checks `hero_image_qa`, `hero_subject_in_circle`, and `hero_overlay_title_match` are the deterministic replacements for the gates that can be measured. The agent's self-grade still appears in the run log but it does not gate publish; the deterministic checks do.

**Slack root with miscounted verifier numbers.** The root template historically hardcoded specific PASS counts; agents miscounted that line in every direction. The wrapper now substitutes real `VERIFIER_PASSED_PLACEHOLDER` / `VERIFIER_TOTAL_PLACEHOLDER` / `VERIFIER_SKIPPED_PLACEHOLDER` tokens from the post-publish tripwire's JSON output. Never rewrite those tokens by hand.

**Refresh meta-commentary leaked to readers.** The refreshed body contains language that reveals to a new reader that the article was updated: "the original article used X", "this refresh keeps the original spine", "that made sense at the time", "historical notes preserved from the original article", preservation ledger sections dumped into the body. Keep internal editing notes out of the article and disclose substantive updates where appropriate. The verifier check `no_refresh_meta_commentary` scans for these patterns. The preservation ledger, removal ledger, and research ledger belong in the Slack thread and working document, never in the published body. If the refresh must acknowledge a tool or platform changed (App Annie became data.ai), state the current fact directly ("The ASO platform landscape has consolidated. App Annie became data.ai, and Sensor Tower acquired data.ai in 2024.") without framing it as an editorial decision about the article itself.

**Slack thread change log silently dropped.** The root publish notification posts to `#marketing-blog-refresh`, but the thread reply with the full change log fails due to post-integrity mismatch (bare URLs that Slack auto-links differently than the sent text). The wrapper logs a warning but reports success, so the thread is missing and nobody notices. The wrapper now sends a Discord alert on thread failure. The fix in the agent output is to pre-wrap every URL and every bare domain in the `SLACK_DRAFT_THREAD` block using Slack mrkdwn: `<https://url/>` or `<http://domain|label>`. The post_to_auto_approved_channel.py script's integrity checker compares sent text against delivered text; Slack auto-linking bare URLs changes the text, causing mismatch and rollback.

**Template-assembled inline images.** The inline images are primitive template diagrams (gray silhouettes, basic shapes, colored bars, ~15-50KB) instead of AI-generated images from the image contract pipeline (~200KB-2MB). Failure shape: the agent skips the concept brief, compiled prompt, and gpt-image-2 generation steps and instead uses a local primitive renderer to assemble placeholder-quality graphics. The verifier check `inline_image_min_filesize` requires every inline image to be at least 100KB. The existing `inline_images_unique` and `inline_images_for_listicle` checks do not catch this because they verify uniqueness and count, not generation quality.

## Queue Source of Truth: Google Sheet

The cron's queue lives in the Google Sheet "YourCompany Website Master Content Database", tab "Blog Posts" (https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit). The local file `Efforts/YourCompany/Marketing/blog-refresh-queue.json` is a read-only mirror cache, regenerated by the picker on every `next` or `sync` invocation; the verifier checks read it for fast metadata lookup.

Refresh-relevant columns:

| Column | Lifecycle |
|---|---|
| `refresh_status` | Empty or `pending` ready to be picked. `in-progress` picker has claimed. `completed` finished (cleared due_date). `failed` transient error (still eligible if due_date <= today). `skipped` permanent fail, no auto-retry. `none` never refresh. |
| `refresh_reason` | Free text. On failure, picker writes the last error here. Human-set notes on success are not overwritten. |
| `refresh_priority` | `P0`/`P1`/`P2`/`P3`. Lower number = higher priority. Primary tiebreaker. |
| `refresh_due_date` | ISO date `YYYY-MM-DD`. Picker eligibility = `due_date <= today`. Picker clears on `complete`. |
| `refresh_completed_on` | ISO date. Set by picker on `complete`. Append-only audit trail. |

Picker eligibility filter for `next`: `refresh_status in {'', 'pending', 'failed'}` AND `refresh_due_date <= today` AND passes all hard guardrails (`blog-refresh-pick.py check_refresh_guardrails`, established after auditing historical GSC refresh outcomes):
- **Hard position floor (pos > 20 only):** Refuse any URL ranking position 20.0 or better in GSC (pages 1 and 2 are off limits; prioritize lower-ranking and unranked pages to limit risk to established rankings). Checked against `state/gsc-rank-guard.json`, the sheet's `gsc_position`, and `state/change-ledger.json`.
- **Hard 180-day double-refresh lock:** Refuse any URL refreshed within the last 180 days (checked against both sheet `refresh_completed_on` and `state/change-ledger.json`).
- **Permanent do-not-touch list:** Refuse any slug listed in `state/do-not-touch.json` (e.g., previously reverted posts).
- **Temporary traffic hold (optional, time-boxed):** Refuse any post with 10 or more Search Console clicks in the rank-guard window, whatever its rank, during site-wide editorial cleanups so automated refreshes do not overwrite manual edits. Expires automatically.

Sort: `(refresh_priority asc, published_date asc)`. Pick first guardrail-passing row, set `refresh_status=in-progress`, return URL.

After completion, the picker clears `refresh_due_date` and writes `refresh_completed_on`. The post drops out of the cron until a human sets a new due date manually.

There is no archetype column. The agent detects archetype at runtime from the post itself and emits it in the wrapper output (see Archetypes section).

## Content Shape

Orthogonal to archetype. Archetype drives date and voice rules. Content shape drives the inline-image gate and the listicle decision-table requirement.

`content_shape` is column BC on the master sheet. The cron wrapper reads it via the picker and threads it into the agent prompt and the verifier (`--content-shape`).

| Value | When | Inline-image rule |
|---|---|---|
| `prose` (default for narrative posts) | Long-form essay, opinion piece, framework explainer prose | Hero only; inline images are bonus, not required |
| `listicle` | 5+ H2s each name a tool/product/framework/vendor/template/process | One inline YourCompany-style UI illustration per H2 entry. Verifier: `inline_images_for_listicle` |
| `q-and-a-listicle` | 5+ H2s framed as questions ("What is X?", "How do I Y?") covering distinct entities | One inline image per question H2. Verifier: same as listicle |
| `step-by-step` | 5+ H2s with `Step N` or numeric prefix forming a sequential workflow | Inline images recommended at major steps; not enforced count-wise yet |
| `framework` | Named framework or playbook with 4-8 H2s, often with diagrams | Diagram or canvas image required at the conceptual core; not enforced count-wise yet |

The shape is operator-set. Backfill via `x_System/Skills/marketing/websites/yourcompany/scripts/blog-refresh-backfill-shape.py`. The classifier uses the same H2 patterns the verifier does.

If the value is empty, the verifier falls back to a regex heuristic for tool-named H2s (legacy behavior). This is transitional: post-backfill the field should always be populated.

The verifier check `content_shape_h2_tripwire` fails closed when the sheet says NOT-listicle but the H2 pattern strongly suggests one (catches operator mis-classification).

## Listicle Decision Table

When `content_shape == listicle` or `q-and-a-listicle`, the working doc must include this table BEFORE any draft write:

| entry | decision | evidence | image action | section action |
|---|---|---|---|
| <tool/question 1> | keep / rewrite / remove / replace / add | <one-sentence rationale, ideally with a link or stat> | preserve image / replace image / generate new | preserve / patch / rewrite |

Mirrors the demand-page-refresh listicle audit contract. Three rules:
1. URL liveness alone is not evidence. The decision must rest on whether the entry is current-market valid for the publish year.
2. Preserving every entry to minimize editing is a skill failure. If the original list reads like a 2020 best-of, the refresh fails preservation QA, even if every URL still resolves 200.
3. Image action and section action are independent decisions. An entry can keep its section text and still have its image replaced under Default-Replace Trigger #5 (era mismatch).

## P0: Consistent, evidence-backed comparison rankings

On alternatives and competitor pages, keep the numbered list, comparison table and ItemList positions consistent with the documented evaluation criteria. Apply the same evaluation criteria to every product and disclose the publisher's commercial interest.

A ranking consistency check should flag inconsistent or unsupported rankings across all comparison-page workflows. Verify the rankings before using a comparison page as a video source.

Apply standard product claim verification rules to all products, including those from the same publisher.



## Comparison Table Rule (alternatives / best-of posts)

**Applies to any post in the "X alternatives" / "X competitors" / "best N tools" family, including the five YourCompany alternatives pages that live as WordPress BLOG POSTS rather than demand pages.**

**Why this rule is here.** `demand-page/SKILL.md` has carried a comparison-table requirement since May, but five YourCompany alternatives pages are blog posts, so they run through blog-refresh, which had NO table rule and NO table check. Apply the same comparison-table checks across publishing workflows. Both code paths now enforce the same standard for this page family.

**The requirement, in evidence order:**
1. **POSITION (the hard part).** At least one comparison table must START within the FIRST 45% of the body content, above the per-tool sections. Measure the OFFSET; do not eyeball it. 
2. **PRESENCE.** A comparison table must exist, with category-specific columns, one row per named tool.
3. **PREFER 3+ TABLES.** An at-a-glance table, a head-to-head table against the incumbent, and a must-have checklist. Three or more tables is the strongest single signal in the data.

**Evidence basis.** To evaluate the rule, compare table prevalence on AI-Overview-cited or organic top 10 alternatives pages with a control group of pages ranking 21–30 for the same queries.

| signal | winners (n=178) | losers (n=111) | odds ratio |
|---|---|---|---|
| has a table | 70% | 51% | 2.18 (1.79 length-adjusted) |
| table in first 45% | 34% | 21% | 1.99 |
| three or more tables | 16% | 5% | 3.41 |
| 3,500+ words | - | - | 2.08 (1.71 table-adjusted) |

All gaps significant at chi-square p<0.05 or better; presence at p<0.01. A Mantel-Haenszel stratification tested the obvious confound and killed it: adjusting for word count only drops the table OR from 2.18 to 1.79, so "tables only look good because thorough pages are long" is false.

**State the evidence honestly.** Treat differences in table prevalence as correlations. They do not establish causation. Report the percentage-point difference between groups and disclose the sample sizes.

**Scope: FUTURE builds and refreshes only.** Do NOT retroactively republish or edit already-published pages to add or move a table. Whether to migrate the existing pages is a separate decision that is still open.

**Enforcement.** Deterministic verifier check `comparison_table_position` (`verifier/checks/comparison_table_position.py`, registered in `verifier/registry.py`). It measures the first table's byte offset inside `content.raw`, not merely presence, and skips cleanly on non-alternatives posts. Tests: `tests/test_comparison_table_position.py`.

## Archetypes

Three archetypes drive different rule sets. Pick exactly one before editing. The agent decides at runtime; archetype is not stored in the sheet.

| Archetype | When | Date rule | Voice rule |
|---|---|---|---|
| `evergreen` (default) | Educational guide, list, framework explainer, how-to | **Preserve original `date` and `date_gmt`** | Modernize voice, current YourCompany positioning, present tense |
| `case-study` | Customer story with quantified results | **Preserve original `date` and `date_gmt`** | Preserve customer voice; do not reframe their story |
| `feature-announcement` | Release notes, "Fresh from the Lab", "Introducing X", launch posts, version announcements | **Preserve original `date` and `date_gmt`** | "As written then" voice; do NOT reframe as if just updated; do NOT add "we just" / "now" / "today" framing |
| `guest-post` | Body contains an explicit signed third-party guest byline and sustained guest voice | **Preserve original `date` and `date_gmt`** | Preserve the named guest attribution and first-person ownership. Modernize facts and links without rewriting the article as the owner's work. |

A feature-announcement misclassified as evergreen will time-shift a moment-in-history post and lose its archival meaning.

**Agent-side archetype detection (mandatory before editing):** archetype is not persisted to the sheet. Before any refresh, the agent must inspect the live post and the cached row metadata, then evaluate these feature-announcement signals:
- title pattern matches a known release-flavored phrase (Introducing, Announcing, Fresh from, Meet, Stay Organized with, X is Here!, now available, rolling out, just shipped, just launched)
- original publish date (queue `date_published`) is more than 5 years old
- WP categories include `Update` (id 15)
- the original body opens with release language ("we just", "today we", "we are excited", "now in beta", "shipping today")

If 2 or more signals match, treat the post as `feature-announcement`. Otherwise default to `evergreen`. Emit `ARCHETYPE: <value>` on its own line in the wrapper output (the wrapper greps this and threads it into the post-publish verifier). Note the decision and the signals in the Slack thread report.

The deterministic verifier check `archetype_signal_check` enforces this from the other side: if signal_score >= 4 and archetype is anything other than feature-announcement, the check fails and the run is reported as failed; the page stays live.

**Signed guest-post detection (mandatory and higher priority than the evergreen default):** inspect the opening body before Step 1. If it explicitly says `guest post by <name>`, `written by <name>`, or an equivalent signed third-party attribution, and the body continues in that person's first-person voice, classify it as `guest-post`. A guest-post refresh preserves the visible guest byline, the original `date` and `date_gmt`, and the source post's WordPress author field. Do not reassign the post to the owner. The guest-post lane still performs the full refresh, hero, QA, verifier, publish, and notification workflow.

The deterministic verifier check `guest_post_attribution_preserved` enforces that a declared guest post retains a signed guest attribution and the original queue publication date.

## Feature Announcement Rule

When archetype is `feature-announcement`, treat the post as a moment-in-history record. The original publish date is part of the artifact's meaning.

Preserve:
- original `date` and `date_gmt` (do NOT update to yesterday)
- the past-tense framing of the announcement
- the original "we are excited to release" / "now in beta" / "shipping today" voice
- product names, screenshots, and numbers as they were at the time, UNLESS the reference is broken or stale (see below)

Do refresh:
- B1+B2 hero image (modern YourCompany template, current 1920x1080, sidecar provenance)
- dead and stale outbound links
- broken internal links and redirects
- screenshots that no longer match current product UI (replace with archival screenshots if available; otherwise modernize while keeping the post's chronology intact)
- SEO title and meta description if outdated
- stale third-party references that are factually broken (e.g., "now integrates with 200 apps via Zapier" when Zapier inventory has changed materially), but write the correction in past tense or note "as of <original year>" rather than as if updated today
- structural issues: TOC anchors with no destination ids, broken `<!--more-->` placement, missing `featured_media`

Do NOT:
- shift the post date forward
- rewrite the announcement in present-tense "this is the current state"
- remove the historical context that situates the post in time
- add "Updated <today>" notes or visible timestamps
- bring the product positioning section up to date with how you describe the product today; that section IS the artifact

The agent's Slack thread report should explicitly call out: "archetype: feature-announcement, original date preserved (YYYY-MM-DD)". The verifier's `date_is_yesterday` check skips with that reason.

## YourCompany Integration Positioning Rule

YourCompany's lead integration positioning is: "YourCompany has direct, universal integrations to 5,000+ systems. Need a new one? An AI agent builds it on the fly." Canonical reference: `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`.

How this rule applies during refresh, by archetype:

- **`evergreen` post that POSITIONS YourCompany as a product** (general/category posts, "what is YourCompany", "how YourCompany works", workflow-platform category posts, comparison/listicle posts that include YourCompany as a category contender): when the post mentions how YourCompany integrates with the world, lead with the agentic framework. Replace any "via Zapier" / "1,000 apps" / "8,000 apps" / "Zapier for SMBs" / "iPaaS partner" lead framing with the canonical phrase. Zapier, Tray, Power Automate may still appear further down as supported partners.
- **`evergreen` post that TEACHES how to use Zapier (or Tray or Power Automate)**: this is documentation content. Keep the Zapier framing intact. The post's job is to teach the integration. Refresh other elements (dates, links, screenshots, UI conventions) but do NOT modernize the integration story.
- **`feature-announcement`**: preserve the original framing per the Feature Announcement Rule. Do not modernize integration positioning. The post is a moment-in-history record.
- **`case-study`**: preserve the customer voice. Do not modernize integration positioning in customer quotes or the story. If the surrounding YourCompany framing (intro, CTA, sidebars) mentions integrations, apply the canonical phrase rule there only.

Litmus: is the post TEACHING a user how to set up a Zapier/Tray/Power Automate connection, or POSITIONING what YourCompany IS? The former keeps the existing framing; the latter updates to the canonical lead.

## Case Study Rule

If the post is a case study, default to a minimal refresh.

Prioritize:
- post date
- author
- dead links and redirects
- outdated help-doc or internal links
- broken embeds or images
- featured image compliance
- obvious factual corrections
- minor metadata cleanup

Do not default to:
- intro rewrites
- section rewrites
- broad product-framing changes
- new statistics layered onto the narrative
- tone or voice reshaping

Only make broader content edits in a case study when:
- a statement is false or materially outdated
- a link, image, or embed is broken
- the customer/company context is no longer accurate enough to leave untouched
- the existing wording creates a factual, legal, or attribution risk

## Hard Rules Summary

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
Critical invariants:

- NEVER edit the live published post in place.
- NEVER touch the draft until the original raw HTML backup exists in `Inbox/`.
- NEVER lose `categories`, `featured_media`, or `seo` during updates.
- ALWAYS pick categories from the existing WP category list. NEVER `POST /wp/v2/categories` to create new ones during a refresh run. If a post genuinely needs a category that does not exist, FAIL the run with `BLOG_REFRESH_FAILED: <url> categories: needs new category <slug>` and surface for human decision (the human will refresh the allow-list snapshot or pick a different category).
- NEVER place a `wp:table` block immediately after a `wp:image` block. If the theme floats the `<img>` inside `figure.wp-block-image` left and gives `figure.wp-block-table` `overflow-x: auto`, the table figure becomes a block formatting context that shrinks to avoid the float. A full-column-width float can reduce the table figure to zero width, hiding the table while reserving its full height as a blank gap on the live page. This breaks layout across desktop, tablet, and mobile widths. Put at least one paragraph between the image and the table. Enforced by the `table_not_directly_after_image` verifier check.
- NEVER ship an alternatives / best-of post without a comparison table starting inside the first 45% of the body. See "Comparison Table Rule"; enforced by the `comparison_table_position` verifier check.
- ALWAYS assign exactly 2 categories per post. The deterministic verifier check `categories_count_is_2` enforces this. Pick the most-relevant 2 from the existing list. If only 1 fits, fail and surface; do not pad with `Uncategorized`.
- NEVER leave a refreshed draft with `featured_media: 0`.
- NEVER re-date any post during a refresh. Evergreen re-dating is permanently disabled: ALWAYS preserve the original `date` and `date_gmt` across ALL archetypes (`evergreen`, `feature-announcement`, `case-study`, `guest-post`), verified via refetch and enforced by `verifier/checks/date_is_yesterday.py`.
- NEVER refresh any post ranking position 20 or better in Google Search Console (pages 1 and 2 are off limits; automated refreshes target Page 3+ `pos > 20` and unranked posts only) or any post refreshed within the last 180 days, or any slug in `state/do-not-touch.json`. Enforced in `scripts/blog-refresh-pick.py`.
- ALWAYS preserve the original canonical slug, and preserve the existing title/H1 on any ranked post unless explicitly targeting an unranked or Page 3+ (`pos > 20`) rewrite. Enforced by `verifier/checks/title_and_slug_preserved.py`.
- ALWAYS validate `<!--more-->` placement directly after body paragraph 2.
- NEVER remove existing YourCompany template embeds.
- NEVER use the AI post endpoint for posts that contain iframes or need category integrity.
- NEVER leave legacy `[caption]` shortcodes in refreshed content. Convert every `[caption id="X" align="Y" width="Z"]...[/caption]` to `<figure id="X" aria-describedby="caption-X" style="width: 100%" class="wp-caption Y">...<figcaption>...</figcaption></figure>`. The shortcode's pixel width attribute renders as a fixed `style="width: NNNpx"` that breaks mobile responsiveness. Also convert any existing `<figure style="width: NNNpx">` to `style="width: 100%"`.
- Every H2 and H3 in the refreshed body MUST be wrapped in a `<!-- wp:heading -->` block. Bare `<h2>` and `<h3>` tags inside a post that ALSO contains any `<!-- wp:image -->`, `<!-- wp:embed -->`, or other Gutenberg block markers will render INLINE with the preceding paragraph because the interleaved blocks disrupt `wpautop`. For example, mixing Gutenberg blocks with bare headings can cause headings to collapse inline onto the preceding paragraph on a single line. Required markup per heading:

  ```html
  <!-- wp:heading {"level":3} -->
  <h3>Section Title</h3>
  <!-- /wp:heading -->
  ```

  Replace `"level":3` with `"level":2` for H2s. The wrapper makes the heading a Gutenberg block, which renders deterministically regardless of surrounding whitespace or adjacent blocks. The deterministic verifier check `headings_in_wp_block` enforces this. Skips only when the body is 100% classic content (no wp:blocks anywhere); the moment a single wp:image lands in the body, every heading needs the wrapper.

- YouTube iframes MUST be wrapped in a responsive 16:9 container. The iframe alone with `width="100%"` and no `height` collapses to the browser's default ~150px and renders as a squashed banner. Required markup (exact pattern, do not deviate):

  ```html
  <div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;margin:0 0 1.5em;">
    <iframe src="//www.youtube.com/embed/<VIDEO_ID>?&amp;autohide=1&amp;modestbranding=1&amp;showinfo=0" style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;" frameborder="0" allowfullscreen></iframe>
  </div>
  ```

  The wrapper div uses `padding-bottom:56.25%` (9/16 ratio) to reserve 16:9 height while the inner iframe is absolutely positioned to fill it. Do NOT leave a bare `<iframe ... width="100%" frameborder="0" allowfullscreen></iframe>` without the wrapper. Do NOT add a fixed pixel `height` (e.g. `height="400"`) to YouTube iframes; that breaks mobile. YourCompany template iframes use `width="100%" height="600"` which is a separate standard and DO NOT get the responsive wrapper.
- NEVER materially reduce meaningful visual density without explicit justification.
- NEVER ship duplicate inline images. Exact repeated `src`, repeated `wp-image-*` IDs, identical image bytes, or near-identical image pixels across non-hero inline images are hard failures. The verifier check `inline_images_unique` enforces this, but the agent must still visually inspect a contact sheet before publish.
- NEVER publish without explicit human approval (unless running in auto-publish mode; see Automation Mode section).
- ALWAYS post a Slack publish update after a successful live refresh publish.
- ALWAYS run the deterministic verifier (`verifier/verify.py`) before publishing in auto-publish mode and after publishing in any mode. The agent's self-graded QA does not satisfy this gate.
- ALWAYS emit `ARCHETYPE: <evergreen|case-study|feature-announcement|guest-post>` on its own line in the wrapper output. The cron wrapper greps this and threads it into the post-publish verifier. Missing or invalid value defaults to evergreen, which the verifier will flag if signals disagree.
- CONTENT SHAPE rule: every blog row in the master sheet has a `content_shape` value at column BC. Allowed values: `prose`, `listicle`, `q-and-a-listicle`, `step-by-step`, `framework`. The cron wrapper reads it and threads it into both the agent prompt and the deterministic verifier. The shape is the single source of truth for whether the listicle inline-image gate fires. Operator-set; do not infer at run time.
- LISTICLE rule: when `content_shape == listicle` (5+ named-item H2s) OR `content_shape == q-and-a-listicle` (5+ question-shaped H2s), inline images must cover ALL entries (one per named item, one per question). Generate via the unified Listicle Tool-Visual Rule in `yourcompany/references/image-system.md`: each named-item slot uses `yourco_product_ui_inline` or `competitor_product_ui_inline` from the closed image type registry, with the prompt written from that type's contract in `image-contracts.md`. A listicle or q-and-a-listicle that lands with the hero as its only image is a hard fail. The verifier check `inline_images_for_listicle` enforces this. If `content_shape` is empty, the check falls back to the H2 regex heuristic for tool-titled sections (legacy behavior).
- LISTICLE DECISION TABLE: when `content_shape == listicle` or `q-and-a-listicle`, the working doc must include a per-entry decision table with columns `entry | decision (keep / rewrite / remove / replace / add) | evidence summary | image action | section action`. Preserving the original list to minimize editing is a skill failure. Mirrors the demand-page-refresh listicle audit contract.
- ERA-MISMATCH rule: when the hero is freshly uploaded in the current refresh window (within 14 days of the run date) but any inline image is more than 12 months older than the hero, the run fails. This is the deterministic version of image-audit Default-Replace Trigger #5. Verifier check `inline_image_era_mismatch` enforces it. The only exception is a page with verified Google Images clicks in the audited 90-day window where every offending image is an original backup image preserved at the exact URL, filename, alt text, and reading order. The verifier checks the image-search evidence and backup relationship itself, fails closed if evidence is unavailable, and still fails for any changed or newly introduced old image.
- INLINE LOGO rule: generated YourCompany UI images may not contain model-generated YourCompany logos, approximate chevrons, fake wordmarks, partial wordmarks, reserved logo slots, or repaired logo areas. Inline images use `logo_strategy: no_logo`. Do not insert, patch, overlay, paint over, mask, or composite logos, wordmarks, UI chrome, panels, or text after generation. A generated app logo that merely "looks close" is a hard visual QA failure; regenerate or replace the whole image.
- CONTENT-SHAPE TRIPWIRE: when the sheet's `content_shape` says NOT-listicle (prose, step-by-step, framework) but the H2 pattern strongly suggests a listicle (5+ tool-named or 5+ question-shaped H2s), the verifier fails closed and the post is reverted. Reclassify the row before retrying. Verifier check `content_shape_h2_tripwire`.
- The Google Sheet "YourCompany Website Master Content Database" tab "Blog Posts" is the single source of truth for the cron queue. Do NOT edit `blog-refresh-queue.json` directly: it is a derivative cache regenerated by the picker.
- GEO ENFORCEMENT rule (C4): every refresh must satisfy the answer-engine (GEO) requirements so the page is citable by ChatGPT / Perplexity / Claude and eligible for Google AI Overviews. Produce ALL of: (1) a concise top-of-page definition lede directly under the H1 (a plain "X is a ..." sentence answering the head query, snippet-target length); (2) Article/BlogPosting schema; (3) Person/author schema (author with a name); (4) HowTo or FAQPage schema appropriate to the content; (5) a curated `/llms.txt` entry for the page. The verifier check `geo_enforcement` measures all five against the LIVE published HTML and `/llms.txt` in post-publish mode (the definition lede is also checked pre-publish from the draft body). It is ADVISORY by default (reports every gap loudly in the verifier output but does not revert), because the pre-GEO back catalog would otherwise mass-revert. It becomes a HARD gate (fails the run) when the env var `BLOG_REFRESH_GEO_ENFORCE=1` is set. Do not treat WARN as pass: fix the listed gaps.
- MEASUREMENT LOOP rule (C1): after a successful live publish, `scripts/measurement/record_baseline.py` records immutable publish identity and observed GSC baselines in `blog-refresh/state/change-ledger.json`. The existing daily `com.harness.blog-refresh-measurement` LaunchAgent runs `scripts/measurement/check_deltas.py` against fixed 7-day and 28-day windows. Missing or incompatible evidence stays unknown; failed checks remain pending with explicit errors. Numeric zero is valid only when recorded. Report due, attempted, verified, partial, unavailable and not-due work separately, and keep delivery independent from measurement. Only verified comparisons consume a checked flag or append a win/loss lesson. Preserve historical records and deduplicate unchanged reports; never automatically resend an uncertain write. To recover missing observations, the measurement job first runs `scripts/measurement/backfill_baselines.py`, which stores missing baselines from GSC history as a separate `baseline_backfill` observation, and the scorecard lists every due check plus every page still waiting (TOO NEW when there is not enough Google data). See `reference/measurement-evidence.md`. This remains a bolt-on to the existing publish path; do not invoke it by hand.
- LLMS-FULL rule (C4): `scripts/generate_llms_full.py` regenerates a curated `state/llms-full.txt` from the content queue (money pages first). It runs weekly via the `com.harness.blog-llms-full-generator` LaunchAgent. Serving it at the site root (`/llms-full.txt`) is a hosting/deploy step outside the generator's scope.

Detailed operational rules live in:
- `reference/keyword-intelligence.md`
- `reference/measurement-evidence.md`
- `reference/tool-and-link-refresh.md`
- `reference/image-audit.md`
- `reference/editorial-refresh.md`
- `reference/wordpress-draft-ops.md`
- `reference/evals.md`
- `x_System/Skills/utilities/api/slack-api/SKILL.md`

## Required Inputs

Before editing, lock these down:
- target post URL, slug, or ID
- post type / archetype
- refresh scope
- preservation boundary
- what should be refreshed by default: hero, date, author, metadata, links, tools, proofs
- whether the article's core concept still holds in today's market

If the user does not specify the exact refresh scope, infer the minimum necessary from context and write the manifest before editing.

## Refresh Manifest

Before making changes, define:

```text
Target post:
Post type:
Reason for refresh:
Change scope:
- [element]
Preserve:
- original title
- original canonical slug
- original publish date (`date` and `date_gmt`, across all archetypes; evergreen re-dating is disabled)
- existing title/H1 (unless explicitly targeting an unranked or Page 3+ `pos > 20` rewrite)
- headline structure / section order / body sections
- original count of meaningful visual assets unless explicit approval says otherwise
- as much of the original article structure as can be honestly preserved
Refresh by default:
- author attribution (preserve the original author and credit substantive revisions accurately)
- featured image compliance
- broken links
- images and embeds
- outdated tools and references
Research standard:
- every tool checked
- every statement checked
- every proof/data point checked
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
Expected retained continuity:
- high / medium
Keyword intelligence:
- GSC top queries (clicks)
- GSC top queries (impressions)
- Ahrefs top keywords (traffic)
- protect tier
- strengthen tier
- keyword gaps
```

Do not edit until this is clear.

## Required Artifacts

Every refresh run must produce:
- `Research Ledger` - source, link, tool, proof, and image checks for edited or potentially outdated scope.
- `Preservation Ledger` - meaningful assets, examples, structures, and beats deliberately kept.
- `Removal Ledger` - anything removed rather than preserved or replaced, with justification.
- `Change Ledger` - exact before/after changes made to the draft.

Detailed ledger semantics live in:
- `reference/tool-and-link-refresh.md`
- `reference/editorial-refresh.md`
- `reference/image-audit.md`

## Parallel Specialist Delegation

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

### Required specialist agents

1. `keyword-intelligence agent`
   Returns keyword brief: top queries, protect tier, strengthen tier, keyword gaps, intent verdict.

2. `tool-and-link-validation agent`
   Returns link validation table, dead/stale sources, replacement recommendations, and Research Ledger rows for links/tools/proof.

3. `image-audit agent`
   Returns visual inventory, hero verdict, slot-by-slot keep/replace table, and any specificity or render issues.

4. `editorial-preservation agent`
   Returns strongest material to preserve, weak sections, flattening risks, and case-study conservative-handling verdict when relevant.

5. `wordpress-state agent`
   Returns metadata snapshot, iframe/category/featured-media state, more-tag state, update constraints, and carry-forward fields.

### Integration rule

Do not begin draft editing until all required specialist outputs have been integrated into the final manifest, Research Ledger, Preservation Ledger, and visual plan.

## Workflow

Follow these steps in order.

### Step 1: Read the existing post

Use `reference/wordpress-draft-ops.md`.
### Step 1.5: Save original HTML backup to Inbox

Use `reference/wordpress-draft-ops.md`.
### Step 2: Write the refresh manifest

Use the schema above.
### Step 3: Load YourCompany reference notes

Read only the minimum needed from `Efforts/YourCompany/Marketing/`: `yourco-voice.md`, `yourco-positioning.md`, `yourco-facts.md`, plus `yourco-customer-stories.md` and `yourco-seo-keywords.md` when relevant.
### Step 4: Run parallel specialist agents

Run the required specialist audits in parallel: keyword-intelligence, tool-and-link-validation, image-audit, editorial-preservation, and wordpress-state.
### Step 5: Integrate specialist outputs

Main agent integrates all specialist results into the manifest and ledgers.
### Step 6: Run editorial pass

Use `reference/editorial-refresh.md`.
### Step 7: Preserve the base post and make scoped edits

Use `reference/wordpress-draft-ops.md`, `reference/editorial-refresh.md`, and `reference/image-audit.md`.

If the target is published:
- keep the live post untouched
- create or use a separate draft
- preserve original title and canonical slug unless explicitly told otherwise

If the target is already a draft:
- update that draft directly

Allowed edit envelope:
- maximum 1 title change
- maximum 1 excerpt/meta block change
- maximum 1 intro rewrite
- maximum 3 body section replacements
- section deletions or merges inside those replacements are allowed
- maximum 1 FAQ block addition
- maximum 1 hero image replacement
- maximum 1 author update
- maximum 1 date refresh

If more work would help but would exceed the refresh envelope, keep the refresh bounded, improve the highest-leverage areas, and do not skip the refresh.
### Step 8: Refresh links and product references

Use `reference/tool-and-link-refresh.md`.

Every blog refresh must include at least 1 demand-page internal link:
- use the active master sheet `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit`, tab `Demand Pages`
- read or update that tab only through `scripts/gws_fallback.py` or the reviewed route form `x_System/Scripts/gws-acct work sheets spreadsheets values get --params '{"spreadsheetId":"GOOGLE_FILE_ID","range":"Demand Pages!A1:BC2000"}'`; never call raw `gws sheets +read`, which the headless guard correctly rejects as `route_not_reviewed`
- the legacy sheet `GOOGLE_FILE_ID` is only a redirect stub and must not receive link-tracker writes
- read headers by name: `content_key`, `published_url`, and `internal_links_from`
- treat the newline-delimited URLs in `internal_links_from` as the source-page set and prefer the most topically relevant published demand page with fewer than 4 distinct source URLs
- if multiple relevant under-4 candidates exist, choose the closest valid topical match
- if no relevant under-4 candidate exists, use the closest valid topical match anyway, but a demand-page link is still required
- if the current edited scope does not naturally include a demand-page link, expand the refresh scope minimally so one is inserted into the article body
- if the article already has a demand-page link, replace it when needed so the final refreshed article includes a relevant target selected by this rule
- record the chosen target, matched sheet row, and pre-publish tracker values in the Change Ledger / working doc before updating the draft

### Step 9: Apply modern SEO and AI-answer checks

Use `reference/editorial-refresh.md` and `reference/keyword-intelligence.md`.
### Step 10: Validate carry-forward fields

Use `reference/wordpress-draft-ops.md`.
### Step 10.5: Pre-surface gate

This gate is mandatory. Do not surface the draft if any check fails.

Block if:
- `featured_media == 0`
- required featured-image media was not applied to the draft
- image audit output is missing
- visual contact sheet inspection is missing. The image audit must include a rendered contact sheet or equivalent actual-pixel review covering every live/draft image in reading order, not only attachment metadata, alt text, URLs, or media IDs.
- any image slot marked `replace` still uses the old URL
- keyword brief is missing
- link validation output is missing
- any link marked dead still appears unchanged in the draft

Fix the issue before proceeding.

### Step 11: Validate the refreshed draft

Operational QA must pass:
- unchanged sections are still intact
- edited sections fit the surrounding article
- no broken links remain in the edited scope
- first mention of YourCompany is linked if the opening was touched
- no banned claims or outdated positioning remain
- `featured_media` is set to a valid attachment ID > 0
- hero image renders correctly inline and as featured media
- date/date_gmt verified
- `<!--more-->` placement verified
- no broken or visibly flawed images remain in scope
- no duplicate or accidental repeated visual assets remain
- no generated, broken, overlaid, patched, repaired, or reserved YourCompany app logos remain in inline images. If a YourCompany mark is wrong, reject and regenerate the whole inline image or replace the slot with an approved source visual.
- every inline image (not just the hero) has an explicit visual verdict recorded in the Research Ledger; no `preserve` verdict is recorded on URL status alone, and no Default-Replace Trigger image survives as `preserve`
- required ledgers are complete and consistent

Preservation QA must pass:
- strongest examples preserved or explicitly justified if removed
- strongest stories, references, and explanatory beats preserved or equivalently replaced
- visual density preserved unless a removal is explicitly justified
- article continuity remains high
- body depth remains broadly intact

Editorial QA must pass:
- draft is materially fresher
- draft is not flatter
- draft is not more generic than the original
- draft does not read like a compressed summary of the original
- draft does not show:
  - flattening
  - legacy purge
  - optimization override
  - mechanical tightening
  - scope overstep

If any QA class fails, do not present the run as a successful refresh.

### Step 11.5: Deterministic verifier gate (mandatory)

Run the automated verifier against the draft post before any publish action:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/blog-refresh/verifier/verify.py \
  --post-id <draft_post_id> \
  --mode pre-publish \
  --backup-path "<path to Inbox backup md>" \
  --run-date <ISO date the refresh ran>
```

The verifier returns JSON with per-check status. Exit 0 = all pass, 1 = at least one failure, 2 = error.

Hard rule: if exit code is non-zero, do NOT publish. Treat as a Step 11 QA failure. In auto-publish mode, output `BLOG_REFRESH_FAILED: <url> verifier-pre-publish: <failed check names>` and stop.

**Ranking query preservation.** A refresh must never remove a term the page already ranks for. Before rewriting, pull the page's Search Console queries for the last 90 days (`python3 x_System/Scripts/seo_ranking_query_guard.py --site <gsc property> --url <live url> --old-html <backup> --new-html <draft>` or the verifier). Keep every ranking query (10+ impressions, position 30 or better, top 15 by clicks) in the title, SEO title, H1, a heading or the intro wherever the original had it, and keep its exact phrase in the body. The verifier FAILS the refresh when any of them was dropped, and FAILS closed when Search Console cannot be read. No override: restore the terms. Preserve established search relevance when editing ranking phrases.

**Keep the images that earn search traffic.** Before replacing or removing any original image, check the page's Google Images clicks in Search Console. If the page earns image traffic, keep every original image at its original URL, filename and alt text, in its original position. Add new images beside them; never swap them out. Preserving original diagrams and screenshots helps protect existing image-search traffic.

When this preservation rule collides with generated-image quality checks (`inline_image_era_mismatch`, `inline_image_min_filesize`, `inline_person_is_bw`, or the perceptual near-duplicate part of `inline_images_unique`, where distinct original screenshots share a device frame), preservation wins only through the verifier's narrow search-preservation exception: verified image clicks plus exact backup URL, filename, alt-text, and reading-order preservation. Do not use an override, backdate media, replace bytes behind an existing URL, or exempt unrelated legacy images. For `inline_images_unique` the exception covers only near-identical pixel pairs where both images are protected originals; repeated srcs, repeated media IDs, identical bytes, and any pair that includes a new image still fail (prevents deadlocks when distinct original screenshots share a similar device frame).

**Content diff gate (check `content_diff_gate`, first in the registry).** The verifier compares the `--backup-path` body with the draft through the shared `x_System/Scripts/seo_content_diff_gate.py` and FAILS when the refresh drops any table, any FAQ item, any JSON-LD schema type, an H2 section (an H2 demoted to an H3 with the same title is fine), more than 15% of the words, or a required key term (`SEO_CONTENT_DIFF_KEY_TERMS="term|term"`). Pre-publish without `--backup-path` FAILS. Restore the dropped material; a deliberate loss needs `SEO_CONTENT_DIFF_OVERRIDE="<reason>"` on the verify.py call, which is logged to `x_System/Assistant/logs/seo-content-diff-overrides.jsonl`, reported as OVERRIDDEN, and named in the change log designated by the owner. Internal and external link drops are warnings. Keep or replace links and name any loss in the change log.

The verifier is a registry of independent checks under `verifier/checks/`. Adding a new check is one new file + one line in `registry.py`. Treat the verifier as the source of truth for invariants the agent might self-grade past, not a substitute for Step 11 QA.

### Step 12: Surface the draft

**Auto-publish mode:** If running in auto-publish mode and all QA gates passed, skip the approval wait. Proceed directly to publishing the draft live, then continue to Step 13 (Slack notification) and staging draft cleanup. Output `BLOG_REFRESH_COMPLETE: <url>` at the end.

If the run succeeds and the pre-surface gate passed, present:
- draft ID
- preview URL
- edit URL
- featured image attachment ID and URL
- exact refresh manifest
- short diff summary
- Research Ledger
- Preservation Ledger
- Removal Ledger
- Change Ledger
- image audit summary
- unresolved flags
- exact Slack root-post draft
- exact Slack thread-report draft

Wait for explicit human approval before publishing or replacing the live page. For published posts, the approval package must also include the exact Slack root-post draft and exact Slack thread-report draft that will be sent after publish.

After a successful live replacement:
- verify the live URL first
- update the working document with the live URL and final status
- update the required demand-page target row in the tracker sheet:
  - append the refreshed source post's canonical URL to `internal_links_from` only when it is not already present
  - preserve the existing newline-delimited URLs and deduplicate before writing
  - read the row back and log the before/after source set in the working doc
- if a temporary staging draft was used, delete it after live verification
- record the deleted staging draft ID
- post a short root update in Slack channel `#marketing-blog-refresh` with the live URL
- post the full refresh report as a threaded reply to that root update

### Step 13: Slack publish notification

After the live URL is verified, notify Slack.

If the owner approves Slack notifications, use the channel they designate for blog refreshes. Otherwise, leave notifications off.

This channel is on the auto-approve allowlist (`x_System/Skills/utilities/api/slack-api/auto-approve-channels.json`). The blog-refresh skill is the source of truth for what gets posted, so per-message manual approval is not required. The mechanical safeguards (outbound consistency PASS gate, sha256 integrity check, dedupe window, single-root window, em-dash check, 3500-char ceiling) all still run.

Use `post_to_auto_approved_channel.py`:

```bash
CALLING_SKILL="marketing/websites/yourcompany/blog-refresh" \
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account <slack-bot-keychain-account> \
  --channel <owner-approved-channel-id> \
  --text "<root post text>"
```

Capture the returned `ts`, then send the thread report:

```bash
CALLING_SKILL="marketing/websites/yourcompany/blog-refresh" \
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account <slack-bot-keychain-account> \
  --channel <owner-approved-channel-id> \
  --thread-ts <root_ts> \
  --text "<thread report text>"
```

Requirements:
- send a concise root post first, then send the full refresh report as a thread reply
- the thread report must include the COMPLETE change list, not just counts or summaries:
  - every content change (intro rewrites, section rewrites, paragraphs added/removed, filler removed)
  - every link fix with before/after detail (dead links, stale links, replacements)
  - every metadata change (author, date, featured_media, SEO, hero image)
  - what was NOT changed (preserved sections, preserved examples, preserved assets)
- use the approved Slack delivery path and preserve accurate sender attribution
- if the full report exceeds 3500 chars, split the thread reply into sequential threaded replies
- pre-wrap every URL and every bare domain (e.g. `example.com`) in Slack mrkdwn `<https://url/>` or `<http://domain|domain>` to avoid post-send integrity failures from Slack auto-linking. Path-only references like `/workflows/` are safe. See `x_System/Skills/utilities/api/slack-api/SKILL.md` URL auto-linking section.
- include the Slack message timestamps in the working document under `slack-root-ts` and `slack-thread-reply-ts`

For ad-hoc decision messages outside this channel (DMs, other channels), stage an Approve card with `request_approval.py`; never run a send script.

Repeat-link rule:
- every time additional edits are made after first handoff, repost the current preview URL
- if the draft ID changes, repost both preview and edit URLs immediately

## Reference Loading Map

Load only what the current step needs:
- `reference/keyword-intelligence.md` for keyword research, discovery, rankings, and striking-distance terms
- `reference/measurement-evidence.md` for fixed-window comparisons, pending checks, uncertainty and report-delivery status
- `reference/tool-and-link-refresh.md` for product mentions, external references, and internal links
- `yourcompany/references/image-system.md` for hero pipeline, inline image rules, anchor commitment, logo policy, and the Post-Generation QA matrix
- `yourcompany/references/image-contracts.md` for the image type registry, brief schemas, and manifest schema
- `reference/image-audit.md` (in this skill's directory) only for image-and-embed audit, default-replace triggers, visual inventory, and count-preservation rules specific to refresh runs. The image-system.md file is the source of truth for everything else.
- `reference/editorial-refresh.md` for intro rewrites, section patches, pruning, and example changes
- `reference/wordpress-draft-ops.md` for draft creation, draft updates, and final verification
- `reference/evals.md` when updating or testing this skill

## Allowed Outcomes

- `refresh-draft-created`
- `refresh-qa-failed`

Old posts must always receive a refresh attempt.

## Quality Standard

A good refresh should feel like precise surgery, not article replacement in disguise.

The user should be able to answer what changed, what stayed the same, why the rest was preserved, what outdated tools/claims/references were removed, and how AI changed the framing. The draft must not be thinner, flatter, or more generic than the original without strong justification.

## Output Format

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

Draft:
- ID
- preview URL
- edit URL
- featured image attachment ID
- featured image URL

Publish:
- live URL
- Slack root message ts / link
- Slack thread ts / link

Flags:
- ...
```

## Related

- YourCompany website router: `marketing/websites/yourcompany/SKILL.md`
- Unified image system: `yourcompany/references/image-system.md`
- Image contract registry: `yourcompany/references/image-contracts.md`
- Editorial details: `reference/editorial-refresh.md`
- Keyword details: `reference/keyword-intelligence.md`
- Refresh-only image audit: `reference/image-audit.md`
- Tool and link details: `reference/tool-and-link-refresh.md`
- WordPress ops: `reference/wordpress-draft-ops.md`
- Skill evals: `reference/evals.md`
- Slack send path: `x_System/Skills/utilities/api/slack-api/SKILL.md`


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
inbound links that may be difficult to recover.



The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).

## Best-Of Backfill Additions

When a queued blog post is a "best X" or tools roundup (refresh_reason starts "best-of backfill"), apply the same additive sections defined in `demand-page-refresh/SKILL.md` "Best-Of Backfill Additions": summary block, "how we evaluated" section backed by YourCompany data, early comparison table with "Best for", decision guide, 6 to 8 FAQs, in-body byline and bio, and sibling links. Additive only: keep URL, slug, published date, title, categories, status and the existing tool list (add tools only, never remove or reorder them). YourCompany stays in the category position. Follow approved product positioning guidelines for integration claims.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `marketing-websites-yourcompany-blog-refresh` (`routine_type: goal_driven`).

- **Outcome:** Grow non-brand organic traffic and verified YourCompany qualified signups from refreshed blog posts while preserving every live URL and existing WordPress boundaries. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Post-refresh non-brand clicks and qualified organic signups versus matched controls in `blog-refresh-measurement`. **Review horizon:** 28 days. **Harm if stalled:** Legacy YourCompany blog posts decay in search and lose trial signups to competitors.
- **Move:** Select the highest-upside queued post, back up the original content, execute the additive/preservation refresh, pass all deterministic and visual QA checks, update the change ledger and queue sheet, and verify live rendering. Never stop at a status report.
- **Experiment:** When testing an article structure, CTA block, or best-of framing with uncertain signup lift, record one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline or attempt site-level WordPress changes outside granted content types (refer these changes to the person who runs the website).
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, `state/change-ledger.json`, recent `blog-refresh-measurement` delta checks, and owner feedback since the last run. Mark prior refresh patterns `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; promote repeated patterns after two runs.
- **Discovery:** Search available sources such as Search Console, Ahrefs, signup data from GA4 or Metabase, SERP competitors, and internal queues by signal type for up to 3 rounds, expanding from newly discovered converting queries, and record newly productive sources.
- **Output:** With the owner's approval, post only verified published refreshes with live URL, QA counts, and measurement hook, or concrete blockers; stay silent when no valid queue item or learning exists.
