---
name: yourcompany-blog
description: End-to-end YourCompany blog post creation: WP draft workflow, 4 typed hero image templates via `x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py`, SEO/GEO checklist, and working document. Self-contained for team and agent use.
argument-hint: [topic]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*
deps: [marketing/websites/yourcompany]
version: 1.8
last_updated: 2026-12-22
---

## P0: WordPress permissions and administrative responsibilities

Operate within explicitly granted WordPress permissions. Refer administrative requests to the designated site manager. Use the `yourco-wordpress` MCP only for authorized posts and pages.

- Confirm which `yourco-wordpress` MCP tools are authorized for the task (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Refer administrative changes to the designated site manager, including themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify help centre permissions separately and route changes through the designated site manager.
- Before planning, distinguish authorized changes from those requiring additional permissions or administrative support.
- Direct API credentials (`yourco-wp-username` / `yourco-wp-app-password`) must NOT be used to route around this policy.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Blog Post Sub-Skill

Creates blog posts for company.example. Covers the full workflow from duplicate check through WP draft creation, hero image generation, SEO/GEO review, and publish gate. Self-contained: a team member or agent with access to the YourCompany reference files and MCP servers can follow this skill without additional context.

Mandatory shared context:
- `yourcompany/references/website-content-operations.md`
- `yourcompany/references/image-system.md`
- `yourcompany/references/image-contracts.md`

## 2x Outlier Promotion Rule

Before drafting, pull 28-day GSC clicks for the last 10 published posts in the same lane. If any post sits at 2x or more the lane median, inherit its structure, intro pattern, and heading style as the template for this brief, and note in the working document which outlier seeded it. If the new post's target keyword has a sibling variant of that outlier (vs/alternative/checklist/template form), propose it to the sheet as a follow-up row.

## Before Writing

Read these files before drafting any content:

1. `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
2. `x_System/Skills/marketing/websites/yourcompany/references/website-content-operations.md`
3. `x_System/Skills/marketing/websites/yourcompany/references/image-system.md`
4. `x_System/Skills/marketing/websites/yourcompany/references/image-contracts.md`

Load these files from `Efforts/YourCompany/Marketing/` before drafting any content:

5. `yourco-voice.md` (writing voice and tone)
6. `yourco-positioning.md` (product positioning and category)
7. `yourco-facts.md` (approved facts and proof points)
8. `yourco-customer-stories.md` (customer proof points; load if relevant to the post)
9. `yourco-seo-keywords.md` (target keywords; load for keyword selection)

Also scan `Efforts/Work/Create/blog/` for posts from the last 10 days to avoid repeating recent topics or angles.

## Hard Rules
- **P0 Every step, checked by you, before every publish.** No program checks this whole list for you. Before you publish or change a live post, go through the Pre-Flight Checklist, these Hard Rules, every `## P0:` section and the SEO/GEO checklist one by one, and tick each in the working document at `Efforts/Work/Create/blog/`. That document also holds `wp-post-id` and `approval-source:`, the owner's own words of approval. A missing tick or a missing approval means you do not publish.
- **P0 Structure gate on every post write.** `scripts/yourco_blog_structure_gate.py` runs as a PreToolUse hook on `mcp__yourco-wordpress__create_ai_post_draft` and `update_ai_post_draft` and blocks any write whose `content_html` has no `<!--more-->` cut after the intro, does not open with the hero image, or (on create) lacks a featured image or exactly 2 categories. After publish, run `python3 scripts/yourco_blog_structure_gate.py live --url <post>` (or `feed`) and fix any FAIL. Guest articles, launch posts and any post not built by this skill still pass through it. A missing cut can cause the blog index to display an entire article. Check the hero image separately.
- **P0 Comparison integrity:** Disclose the publisher's interest and rank alternatives according to documented criteria and verifiable evidence. Before publishing, verify that the rankings follow the stated criteria. Apply the same review to new and refreshed comparison pages.

- **No year in image naming.** Never put a year (`2024`, `2026`, "in 2026") in a WordPress media library title, an image filename, alt text, or a caption. A year dates the asset the moment the calendar turns and it outlives every copy refresh, so it is the slowest-rotting thing on the page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`. When a source title or brief hands you a year ("... for 2026"), strip it before it reaches the filename, media title, alt text, or caption. Dates genuinely needed for internal tracking live in the hero sidecar provenance JSON (`produced_at`) and the WP upload date, never in anything a reader or a crawler sees. Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.
No exceptions. These are hard-coded because they never change regardless of brand evolution.

```
NEVER include: ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, team headcount.
NEVER use em dashes. Use commas, colons, or restructure the sentence instead. Zero exceptions.
NEVER reference: YourCompany founding year, age of company, "since [year]", "over a decade", "[N] years".
NEVER publish without explicit human approval.
NEVER create and publish in one step. Draft first, always.
NEVER modify a published post in place while drafting or refreshing.
  If the source post is live, create or use a separate draft cloned from the current live post and keep the live post untouched.
  Only update or publish the live post after the owner explicitly approves the exact live action.
NEVER leave a temporary staging draft behind after a successful live replacement workflow.
  If a separate cloned draft was used only as the review surface for a published source post, delete that staging draft after the live page has been verified.
  Do not delete the canonical published post. Delete only the temporary staging copy.
NEVER call update_ai_post_draft without including categories, featured_media, and seo in the payload.
  The WP API replaces omitted fields with empty values. Every update must carry forward all previously set fields.
NEVER POST to /wp/v2/categories to create a new category during a post run.
  Always pick categories from the existing WP category list. If a post genuinely needs a category that does not exist, FAIL and surface for human decision; the human will refresh the allow-list snapshot or pick a different category.
ALWAYS assign exactly 2 categories per post.
  Pick the 2 most-relevant from the existing WP category list. The deterministic verifier check categories_count_is_2 enforces this. If only 1 category fits, fail and surface; do not pad with Uncategorized.
NEVER use upload_media_image MCP for hero images or any image over 500KB.
  It silently truncates large payloads, uploading a tiny thumbnail instead of the full-size image.
  Always use the direct WP REST API (requests.post to /wp-json/wp/v2/media) for image uploads.
ALWAYS embed the hero composite as the first inline image block of the post body content_html AND set it as featured_media on the post object.
  Setting featured_media alone is not sufficient. The YourCompany blog single-post template does not auto-render featured_media at the top of the article body; the body must include the inline `<img>`.
  The body must contain `<p><img class="aligncenter size-full wp-image-<id>" src="<source_url>" width="1920" height="1080" alt="<alt>" /></p>` as the first paragraph (Gutenberg classic) OR a `<!-- wp:image -->` block referencing the same media id (Gutenberg blocks).
  The deterministic verifier check `hero_inline_in_body` enforces this by requiring an `<img>` whose class includes `wp-image-<featured_media_id>` OR whose src matches the featured media's source_url filename.
  Same rule for refreshes: when swapping the hero, update both the inline `<img>` block AND the `featured_media` field. A featured_media swap without an inline-block swap leaves the live page rendering the OLD hero in body and the NEW hero only on archive thumbnails and OG share previews.
NEVER use yourco/v1/ai-posts endpoints (mcp__yourco-wordpress__update_ai_post_draft / create_ai_post_draft) for posts that contain iframes or need categories set by slug.
  The AI endpoint sanitizes content through wp_kses_post and silently STRIPS all <iframe> tags, and silently drops category slugs it cannot resolve.
  When iframes or categories are in play, use the standard WP REST API: POST https://company.example/wp-json/wp/v2/posts/<id> with { content, categories (integer IDs from /wp/v2/categories?slug=...), featured_media, status }.
  After every such update, re-fetch the post and assert iframe count + categories length before reporting success.
NEVER publish a quote card without a circular image for the quoted person.
  Quote cards require a named person and a visible image. If no real headshot can be found after a thorough web search, generate and upload a generic faceless avatar instead.
NEVER skip the pre-flight checklist. Every step must be verified before presenting the draft.
Use the site's configured height for template iframes.
  If the site's template embeds use a 600px height, use `width="100%" height="600"`.
  Check the rendered embed for excess whitespace, clipping and consistency with the rest of the site.
  Iframe markup must be exactly: `<iframe src="https://company.example/templates/{slug}/" width="100%" height="600" frameborder="0"></iframe>`
  After every update with iframes, refetch the post and verify each iframe has `height="600"` before reporting the draft complete.
Every H2 and H3 in the post body MUST be wrapped in a `<!-- wp:heading -->` block. Bare `<h2>` and `<h3>` tags inside a post that ALSO contains any `<!-- wp:image -->`, `<!-- wp:embed -->`, or other Gutenberg block markers will render INLINE with the preceding paragraph because the interleaved blocks disrupt `wpautop`. Required markup per heading:

  ```html
  <!-- wp:heading {"level":3} -->
  <h3>Section Title</h3>
  <!-- /wp:heading -->
  ```

  Replace `"level":3` with `"level":2` for H2s. The wrapper makes the heading a Gutenberg block, which renders deterministically regardless of surrounding whitespace or adjacent blocks. Verifier check `headings_in_wp_block` enforces this.

YouTube iframes MUST be wrapped in a responsive 16:9 container. The iframe alone with `width="100%"` and no `height` collapses to the browser's default ~150px and renders as a squashed banner. Required markup (exact pattern, do not deviate):

  ```html
  <div style="position:relative;padding-bottom:56.25%;height:0;overflow:hidden;margin:0 0 1.5em;">
    <iframe src="//www.youtube.com/embed/<VIDEO_ID>?&amp;autohide=1&amp;modestbranding=1&amp;showinfo=0" style="position:absolute;top:0;left:0;width:100%;height:100%;border:0;" frameborder="0" allowfullscreen></iframe>
  </div>
  ```

  The wrapper div uses `padding-bottom:56.25%` (9/16 ratio) to reserve 16:9 height while the inner iframe is absolutely positioned to fill it. Do NOT leave a bare `<iframe ... width="100%" frameborder="0" allowfullscreen></iframe>` without the wrapper. Do NOT add a fixed pixel `height` to YouTube iframes; that breaks mobile. YourCompany template iframes use `width="100%" height="600"` which is a separate standard and DO NOT get the responsive wrapper.
NEVER ship a new blog post with fewer than 2 inline images on top of the hero.
  Default for a new blog post is hero + 2 inline images minimum. Long guides (1,500+ words) default to hero + 3-4 inline images. Inline images follow the unified rules at `yourcompany/references/image-system.md` Inline Images. This is a creation rule, not a refresh rule.
NEVER ship a listicle without a product-specific inline image for every listed item.
  A listicle = a post whose body has 3 or more H2 sections that each name a tool, product, vendor, framework, template, or workflow. Detection: H2 text matches `<Name>: <descriptor>` or `<N>. <Name>` patterns, repeated 3+ times.
  Every listicle has one inline image per named item under the Listicle Tool-Visual Rule in `yourcompany/references/image-system.md`. Each image uses `yourco_product_ui_inline` or `competitor_product_ui_inline` from the closed registry, with the prompt written from that type's contract in `image-contracts.md`. Generic person-with-prop scenes are a hard fail for listicle slots. The hero still follows the standard B1+B2 photographic-person pipeline; this rule applies only to inline images inside listicle entries.
ALWAYS upsert the Master Database sheet row at draft creation, after every meaningful edit, and after publish.
  Use `python3 x_System/Skills/marketing/websites/yourcompany/scripts/blog-sheet-upsert.py --wp-post-id <id> --primary-keyword X --secondary-keywords X,Y --topic-cluster T --search-intent I --funnel-stage S --priority P --apply`.
  See the "Master Database Sync" section. A blog post without a sheet row is invisible to the refresh cron, SEO audit, and content tracker.
```

## Post Type Routing

Before writing, determine which post type applies and load the corresponding sub-skill for content strategy. The sub-skill governs structure, voice, and product integration. This parent SKILL.md governs WP mechanics (draft, images, categories, links, publish).

| Post Type | Sub-skill | When to Use |
|-----------|-----------|-------------|
| **Opinion** | `blog/opinion/SKILL.md` | Thought leadership, CEO perspective, contrarian takes, voice notes, manifestos. Independent value first, minimal product mentions. |
| **SEO** | `blog/seo/SKILL.md` | Educational guides, how-to content, comparisons, keyword-targeted posts. Structured for search and AI citability. |
| **Case Study** | `blog/case-study/SKILL.md` | Customer story with quantified or qualitative outcome. Accepts open-ended input (workflow run, transcript, Gong, HubSpot call, Google Meet recording/Gemini notes, call script, form, notes), normalizes into a Customer Story Brief, runs case-study-specific featured-image pipeline (6 templates + customer logo), enforces brief-review and customer-approval gates. URL pattern: `company.example/case-study-{slug}/`. |

Load the sub-skill before Step 5 (Detect archetype) and follow its content rules alongside this workflow.

## Archetype Detection

Identify which archetype fits the post before writing. The archetype determines structure, length, and voice. See `x_System/Skills/marketing/create/blog/SKILL.md` for full archetype patterns.

| Archetype | When to Use | Length | Voice |
|-----------|------------|--------|-------|
| Manifesto | Big claim, positioning statement, CEO perspective | 350-600 words | Declarative, third person or "we", no headings |
| Case Study | Customer story with quantified results | 800-1,100 words | Third person, reportorial, quotes do the work |
| Announcement | Product launch, company news, milestone | 800-1,400 words | First person CEO, confident and warm |
| Guide | Educational how-to, comprehensive reference | 1,500-4,000 words | Second person "you", educational, structured headings |

## Byline

- **the owner**: Manifestos, announcements, thought leadership, personal essays
- **YourCompany Team**: How-to guides, product updates, educational content

## Pre-Flight Checklist (Mandatory)

Before presenting the draft to the user (Step 12), verify every item. If any item is unchecked, go back and complete that step. Do not present a draft with unchecked items. An agent that skips steps must re-run them, not claim completion.

```
[ ] Step 1:  Duplicate check run (search_ai_content called)
[ ] Step 2:  Categories selected (exactly 2 slugs, both validated against list_categories response)
[ ] Step 3:  Schema fetched (get_ai_post_schema called)
[ ] Step 4:  Reference files loaded (yourco-voice, yourco-positioning, yourco-facts, yourco-seo-keywords)
[ ] Step 5:  Archetype detected and sub-skill loaded
[ ] Step 5.5: External quotes sourced and quote-card person images resolved (manifestos/thought leadership only; mark N/A for other types)
[ ] Step 6:  Payload written (content_html with first YourCompany mention linked, <!--more--> tag placed)
[ ] Step 6.5: Slug chosen and set in the payload (`slug`), free on the site, and `python3 x_System/Skills/marketing/create/blog/scripts/slug_check.py --slug <slug> --title "<title>"` exits 0
[ ] Step 7:  Payload validated (validate_ai_post_payload called, zero errors)
[ ] Step 8:  Draft created (create_ai_post_draft called, draft ID stored)
[ ] Step 8S: Master Database sheet row upserted with status=draft, all keyword/topic/intent/funnel/priority fields populated (see "Master Database Sync" section)
[ ] Step 8W: Working document created at Efforts/Work/Create/blog/YYYY-MM-DD {Title}.md
[ ] Step 9:  Hero image generated (B1 + B2), QA passed, uploaded via WP REST API (NOT MCP), attachment_id stored, upload dimensions verified as 1920x1080
[ ] Step 9.5: Mid-post diagram generated (or diagram_skipped: true documented)
[ ] Step 9.6: Inline images generated (2 minimum, YourCompany image generation service at 16:9 native, slot plan documented, set-diversity QA passed, all uploaded via direct WP REST API, embedded in content_html)
[ ] Step 9.7: Iframe height verification (every company.example/templates iframe uses height="600", verified via post-update refetch)
[ ] Step 10: Draft updated with hero image in content_html, featured_media, categories, seo (all carry-forward fields present)
[ ] Step 11: SEO/GEO checklist run (all items checked, failures documented)
[ ] Step 11.5: 5 internal links found and inserted, update_ai_post_draft called with categories + featured_media + seo
[ ] Step 12: Draft surfaced with preview URL, edit URL, hero image URL, checklist flags, working document path
[ ] Step 12S: Master Database sheet row re-upserted after every draft edit and after publish (see "Master Database Sync" section)
[ ] Step 13: After live publish, run blog-sheet-upsert.py one final time so the row reflects status=published, published_url, published_date
```

Copy this checklist into the working document. Check each box as the step completes. Present the filled checklist to the user alongside the draft in Step 12.

## Workflow

Follow these steps in order. Steps marked [AUTO] proceed without human input. Steps marked [HUMAN GATE] require explicit written approval before continuing.

---

**[AUTO] Step 1: Duplicate check**

```
search_ai_content(title: "[keyword or topic]")
```

If similar content exists, update the existing post instead of creating a new one.

---

**[AUTO] Step 2: Select categories**

```
list_categories()
```

Read the full list returned. **Only use slugs from the returned list.** Never guess or hardcode a slug that was not in the response.

**The rule:** every post has exactly 2 categories, no more and no fewer, on every new post and every update. Pick the 2 that best describe what the post is about, from the existing list. `yourcompany-2` (YourCompany, id 13) is a topic like any other: use it only when the post is about YourCompany itself (product news, a feature, a customer story). It is never added by default. This replaces the older "always include `yourcompany-2`, 2 to 4 categories" rule, which contradicted the Hard Rule below.

Why it matters: the categories decide which archive pages list the post and how readers browse to it. Changing them on a live post changes what readers see, so a live post's categories change only through `live_page_gate.py` with the owner's approval of the enumerated list.

| Rule | Detail |
|------|--------|
| Count | exactly 2. `yourco_blog_structure_gate.py` refuses a new draft without them. Check it yourself on every update |
| Source | both from `list_categories()`; never create a category |
| Never use | `uncategorized` (id: 1) |
| If only 1 fits | fail and surface for a decision; never pad |

Quick reference (all slugs verified against live WP; pick 2):

| Post Topic | Slugs |
|------------|-------|
| AI, agents, MCP, LLMs | `artificial-intelligence`, `automation` |
| Compliance, audit, GRC | `compliance`, `business-processes` |
| Workflow automation, ops | `automation`, `business-processes` |
| SOPs, document management | `document-management`, `business-processes` |
| Product announcement | `yourcompany-2` + the feature's topic |
| Case study | `case-study` + the customer's industry or topic |
| How-to guide | primary topic slug + `business-processes` |
| HR, onboarding | `human-resources` + `onboarding` or `management` |
| Quality, ISO | `quality-control`, `iso` |
| SaaS, software | `saas`, `software` |
| Competitor comparison | `business-processes`, `software` |
| Manifesto, thought leadership | `business-processes` + most relevant topic |

**Validation gate**: After selecting slugs, confirm each one appears in the `list_categories()` response before adding to the payload. If a slug is missing from the response, pick the closest valid alternative.

---

**[AUTO] Step 3: Fetch schema**

```
get_ai_post_schema()
```

Always fetch the live schema before building the payload. Never guess field names.

---

**[AUTO] Step 4: Load reference files**

Read the files listed in the Before Writing section above.

---

**[AUTO] Step 5: Detect archetype**

Use the Archetype Detection table above. Note the archetype for use in steps 6 and 9 (image template selection).

---

**[AUTO] Step 5.5: Research and source external quotes (thought leadership and manifesto archetypes only)**

For manifesto and thought leadership posts, search the web for 3-5 relevant external statements that support or contextualize the post's thesis. Look for:
- Recent statements from tech leaders, founders, or researchers on the post's topic
- Industry reports or data points with verifiable source URLs
- Emerging concepts or frameworks that the post's argument fits within

For each source found, record: exact quote (verbatim), person's name and title, source URL, date. No fabricated quotes. No unlinked citations. Every external claim must have a clickable source.

**Quote-card person image requirement (mandatory):**

Every quote card must include a circular image for the quoted person. A quote card is not complete until the image is resolved, uploaded, and embedded. Organization-only or report-only quotes must be converted to inline citations unless a named person can be tied to the quote.

For each quoted person, run a thorough web search for a usable headshot before using any fallback. Search at minimum:
- Google/web search for `"Person Name" "Company" headshot`, `"Person Name" "Company" LinkedIn`, `"Person Name" "Company" bio`, and `"Person Name" "Company" speaker`.
- The person's LinkedIn profile, company bio page, speaker/event pages, podcast guest pages, author pages, press pages, and high-confidence social profiles.
- Image search results for the person's exact name plus company, checking that the face matches the same person and not a namesake.

Use only headshots cleared for republication and any necessary cropping. Record the permission or license, verify legibility at 71x71, and upload the approved image to WordPress. Otherwise use the generic avatar. Record the image source URL and WP media URL in the working document.

When a quote card names a real person, link that person's displayed name to the strongest
public profile or source page you found during headshot search. Prefer, in order:
- a direct company bio or author page
- a direct public profile page
- a company org-chart or office roster page that clearly lists the person
- the exact source page where the person is publicly identified, if no better profile exists

Do not leave a named quote-card person unlinked when a credible public source page exists.
Record the chosen profile URL in the working document alongside the image source.

Use a fallback avatar when no suitable headshot is cleared for republication. The fallback must be a generic illustrated character portrait, not a real-person likeness, and it must be neutral, professional, and clearly non-identifying. Default style is a friendly Pixar-like professional portrait with head-and-shoulders framing, business attire such as a shirt, blazer, or suit, and a character sex that matches the person's name when that is reasonably inferable from the source context. Do not generate a likeness of the real person from memory. Upload the fallback to WordPress media and use alt text like `Generic illustrated avatar for Person Name`.

**Quote card HTML format** (matches live YourCompany blog styling):

```html
<div style="background-color: #f4f8fc;border-radius: 10px;padding: 20px;width: 100%;font-family: Cabin;line-height: 1.6;color: #333;margin-top: 52px">
<h3 style="margin-top: 0;margin-bottom: 10px;text-align: left;color: #2f6fed">Context heading as a question or topic label</h3>
<p style="margin: 0 0 20px">"Verbatim quote text here."</p>
<div style="display:flex;align-items:center;gap:15px;margin-top:20px;padding-bottom:12px;min-height:84px">
<span style="display:block;width:71px;height:71px;flex:0 0 71px"><img decoding="async" style="width:71px;height:71px;border-radius:50%;object-fit:cover;display:block" src="person_or_avatar_wp_media_url" alt="Person Name headshot" /></span>
<span style="display:block;min-width:0;line-height:1.45"><a href="source_url">Person Name</a><span style="display:block">Title, Company</span></span>
</div>
</div>
```

Place quote cards after the paragraph that introduces the source. Add `&nbsp;` after each card for spacing. Use 2-4 quote cards per post maximum. Do not use quote cards in guide or how-to archetypes (use inline citations with hyperlinks instead). Do not create a quote card if the image requirement is unresolved.

---

**[AUTO] Step 6: Write payload**

Build the content payload following the schema from Step 3. Apply YourCompany voice and positioning from the loaded reference files. Include `categories` from Step 2.

**First mention of YourCompany:** Always link the first mention of "YourCompany" in the body text to the homepage: `<a href="https://company.example">YourCompany</a>`. Only the first mention. Do not link subsequent mentions.

**More tag (required):** Insert `<!--more-->` after the second paragraph of body text (after the hero `<img>` tag that is injected in Step 10). This controls the excerpt cutoff on the blog index page. It must appear exactly as `<!--more-->` on its own line, directly after the closing `</p>` of paragraph 2 and directly before the next `<h2>`. No blank lines above or below it. The hero `<img>` tag does not count as a paragraph. Example: `<img .../>\n<p>First para...</p>\n<p>Second para...</p>\n<!--more-->\n<h2>`

---

**[AUTO] Step 7: Validate**

```
validate_ai_post_payload(payload)
```

Fix all validation errors before proceeding. Do not skip this step.

---

**[AUTO] Step 8: Create draft**

```
create_ai_post_draft(payload)
```

Store the returned draft ID. Create the working document now (see Working Document section below).

**Iframe / category gotcha (mandatory):** If the planned `content_html` contains any `<iframe>` (template embeds, YouTube, anything), OR you need categories set by anything other than slugs the AI endpoint already knows, DO NOT use `create_ai_post_draft`. Use the standard WP REST API instead (`POST /wp-json/wp/v2/posts` with `content`, `categories` as integer IDs from `/wp/v2/categories?slug=...`, `featured_media`, `status`). The AI endpoint silently strips iframes via `wp_kses_post` and silently drops unresolved category slugs, while returning a successful preflight. See Hard Rules.

---

**[AUTO] Step 9: Generate hero image**

Follow the Image Generation section below. Run B1 (generate subject) then B2 (render_blog_header.py). Pass the QA gate. Return local PNG path, `feed_id`, and `alt_text`.

**Upload to WP (mandatory):** Upload the full-size 1920x1080 PNG to WordPress using the direct WP REST API. NEVER use `upload_media_image` MCP for hero images (it silently truncates large payloads, producing a tiny thumbnail instead of the full-size image).

```python
import requests, subprocess

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
APP_PASSWORD = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()

with open("/tmp/blog_hero_final_<post-slug>.png", "rb") as f:
    img_data = f.read()

resp = requests.post(
    "https://company.example/wp-json/wp/v2/media",
    auth=("owner", APP_PASSWORD),
    headers={
        "Content-Disposition": 'attachment; filename="<post-slug>-hero.png"',
        "Content-Type": "image/png",
    },
    data=img_data,
    timeout=60,
)
assert resp.ok, f"Upload failed: {resp.status_code} {resp.text[:200]}"
attachment_id = resp.json()["id"]
hero_wp_url = resp.json()["source_url"]
print(f"Uploaded: {hero_wp_url} (attachment ID: {attachment_id})")
```

**Verify upload size:** After upload, confirm `resp.json()["media_details"]["width"]` is 1920 and `["height"]` is 1080. If either dimension is wrong, the upload was truncated. Re-upload with the original file.

Store `attachment_id` (for `featured_media`) and `hero_wp_url` (for content_html embed).

---

**[AUTO] Step 9.5: Generate mid-post diagram**

Call `yourcompany/blog/diagram/SKILL.md` with:
- `post_title`: the post title
- `post_content`: the full `content_html` from Step 6
- `post_archetype`: the archetype detected in Step 5
- `wp_post_id`: the draft ID from Step 8

The diagram sub-skill returns `content_html_with_diagram` (the `content_html` with a Gutenberg image block injected after the 2nd H2). Use this modified `content_html_with_diagram` in Step 10's update call instead of the original `content_html`.

If the diagram sub-skill returns `diagram_skipped: true`, continue with the original `content_html`.

---

**[AUTO] Step 10: Update draft with image**

**Hero image in content_html (mandatory):** Before calling the update, inject the hero image as an `<img>` tag at the very top of `content_html`, before the first `<p>` tag. This ensures the hero image renders inline in the post body, not just as the WP featured image (which only appears in listings and social cards).

**Inline screenshot rule:** If the draft includes screenshots inside the body, default to landscape screenshots rather than square crops. Preserve enough horizontal UI context to make the product recognizable and the workflow legible. Only keep square or portrait screenshots when the source interface is genuinely vertical-first and the narrower crop clearly improves comprehension.

```html
<img src="<hero_wp_url from Step 9 upload>" alt="<alt_text>" style="width:100%;height:auto;margin-bottom:20px;" />
```

Insert this tag at position 0 of `content_html`. The `<!--more-->` tag goes after the second paragraph of body text (after this image).

```
update_ai_post_draft(id, {
  hero_image_url: "<hero_wp_url from Step 9 upload>",
  hero_image_alt: "<alt_text>",
  content_html: "<hero_img_tag + content_html_with_diagram>",
  categories: [<term_ids from Step 2>],
  featured_media: <attachment_id from Step 9 upload>,
  seo: {<seo object from Step 6>}
})
```

**Carry-forward rule (mandatory):** Every `update_ai_post_draft` call must include `categories`, `featured_media`, and `seo` alongside any fields being changed. The WP API replaces omitted array/object fields with empty values. Omitting `categories` silently resets the post to Uncategorized. Use term IDs (integers), not slugs.

**Iframe / category gotcha (mandatory):** If the `content_html` contains `<iframe>` tags OR categories matter for this update, DO NOT use `update_ai_post_draft`. Use the standard WP REST API instead:

```python
requests.post(
    f"https://company.example/wp-json/wp/v2/posts/{post_id}",
    auth=("owner", APP_PASSWORD),
    json={
        "content": content_html_with_iframes,
        "categories": [17, 9, 28],        # integer IDs, not slugs
        "featured_media": attachment_id,
        "status": "draft",
    },
    timeout=60,
).raise_for_status()
```

Look up category IDs by slug via `GET /wp-json/wp/v2/categories?slug=<comma-separated-slugs>`. After every such update, re-fetch the post (`GET /wp/v2/posts/<id>?context=edit`) and assert `raw.count('<iframe') == expected` and `len(categories) == expected`. The AI endpoint silently strips iframes and drops unresolved slugs, while returning a successful preflight. See Hard Rules.

**Image upload sizing rule (mandatory):** When resizing images for WordPress upload (to stay under the MCP server's payload size limit), ALWAYS preserve the original aspect ratio. Calculate the new height proportionally: `new_height = int(original_height * (new_width / original_width))`. Never resize to a fixed target like 960x540 unless the original is already 16:9. Distorting the aspect ratio is a hard failure.

Update the working document with hero image fields.

---

**[AUTO] Step 11: SEO/GEO pre-publish checklist**

Run the full checklist in the SEO/GEO section below.

- 3 or more failures: fix all before surfacing the draft.
- 1-2 failures: flag explicitly to the user with proposed fixes when presenting.
- 0 failures: proceed to Step 12.

---

**[AUTO] Step 11.5: Internal linking (5 required links)**

Every blog post must contain exactly 5 internal links, one of each type. Links are woven into the body copy as natural anchor text at the point where each topic is most relevant. Never dump links in a footer or use "click here" / "learn more" anchor text.

Demand-page slot rule:
- Use the live demand-page tracker sheet as the source of truth: `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit#gid=0`, tab `Demand Pages`.
- Read headers by name, not fixed column letters. Required tracker fields: `Published URL`, `Inbound Internal Source Pages`, `Inbound Internal Links`.
- For the single demand-page slot, prefer the most topically relevant published demand page with `Inbound Internal Source Pages < 4`.
- If multiple relevant candidates are under 4, choose the closest topical fit.
- If no relevant under-4 candidate exists, fall back to the closest topical match as usual.
- Record the chosen demand page target, the matched sheet row, and the pre-publish tracker values in the working document before updating the draft.

| Slot | Type | How to Find |
|------|------|-------------|
| 1. Blog post | `search_ai_content(query: "[keyword]", type: "post", status: "publish", per_page: 5)` Pick the most topically relevant published post. Never link to the current post. |
| 2. Demand page | `search_ai_content(query: "[keyword]", type: "demand-page", status: "publish", per_page: 10)` Closest topic match, but prefer a relevant target whose tracker row shows `Inbound Internal Source Pages < 4`. |
| 3. Landing page | `search_ai_content(query: "[target industry or team]", type: "page", status: "publish", per_page: 5)` Match the post's target reader to the most relevant team or industry page. |
| 4. Help article | `WebSearch("site:company.example/help [specific YourCompany feature mentioned in post]")` Link to the feature docs for the specific capability referenced (MCP Server, approvals, automations, conditional logic, etc.). |
| 5. Public template | `WebSearch("site:company.example/templates [use case or industry]")` Pick the template most relevant to the post's industry or process type. |

After finding all 5, update the `content_html` with the links inserted at contextually appropriate locations. Then re-call `update_ai_post_draft` with the updated content:

```
update_ai_post_draft(id, {
  content_html: "<content_html_with_internal_links>",
  categories: [<term_ids from Step 2>],
  featured_media: <attachment_id from Step 9>,
  seo: {<seo object from Step 6>}
})
```

**Carry-forward reminder:** This update MUST include `categories`, `featured_media`, and `seo`. Omitting any of them silently wipes those fields. Copy the exact values from Step 10's call.

---

**[HUMAN GATE] Step 12: Surface draft for review**

Present to the user:
- Draft ID and WP preview URL (`https://company.example/?p={id}&preview=true`)
- WP edit URL (`https://company.example/wp-admin/post.php?post={id}&action=edit`)
- Hero image URL
- Any checklist flags from Step 11 with proposed fixes
- Working document path

Wait for explicit written approval before publishing.

---

**[HUMAN GATE] Step 13: Publish**

Only after explicit written OK from the user:

First re-read the draft (`get_ai_post_draft`) and run `slug_check.py --slug <draft slug> --title "<title>"`. Exit 1 blocks publish: set a clean slug on the draft, then publish. After publish the slug is frozen and only `live_page_gate.py` may change it.

```
publish_ai_post(id)
```

Then:
1. `WebFetch` the published URL to verify content renders and images load
2. Update working document: set `status: published`, add `publication-url`
3. If Step 11.5 added or changed the demand-page link target, update that target row in the tracker sheet:
   - increment `Inbound Internal Links` by 1
   - increment `Inbound Internal Source Pages` by 1 only if this source post did not already link to that demand page before publish
   - read the row back after the write and record the before/after values in the working document
4. Report the live URL
5. If the run used a separate temporary staging draft that is no longer canonical, delete that staging draft and note the deleted ID in the working document

---

## Hero Image Generation

The YourCompany blog hero follows the unified pipeline at `yourcompany/references/image-system.md` Hero Pipeline. It is a deterministically composited 1920x1080 PNG with a B1 photographic subject inside the template circle and the post title rendered in Cabin Bold 92px on the left.

**The image generator MCP owns the look and feel:** never add palette, brand or shape clauses to the hero prompt, never override the MCP style, never reroute around the MCP for a different look, and never recolor its output. If a hero looks wrong, report it so the owner fixes it in the MCP. Full rule in `marketing/create/image/SKILL.md`.

**Standard hero mode:** `render_blog_header.py` runs in TEMPLATE-RAW mode by default. It keeps the full branded template flow (template frame, the site's configured logo and the approved title font) and inserts the RAW generator (B1) image with ONLY its pure-white background removed, so the solid brand shapes behind the subject are PRESERVED, composited at 78% canvas height for a large prominent subject. It does NOT strip saturated pixels or the colored shapes. New blog posts use this pipeline automatically through the shared `render_blog_header.py`. Never pin `YOURCO_HERO_LEGACY_B2=1` (old shape-stripping composite) for a new hero. See `image-system.md` Hero Pipeline for the full spec.

Templates live in `yourcompany/blog/templates/`:
- `t1/` (5 variants: 1,2,4,5,6): white circle right-of-center, circle center at pixel (1408, 580)
- `t2/` (7 variants: 1-7): white circle slightly more centered, circle center at pixel (1325, 540)

The render script picks template type and variant randomly. Both template types have the YourCompany chevron already composited.

### Step A: Search gallery first

```
browse_gallery(search: "[primary topic keyword]")
```

If a strong match for the full composed header exists, reuse it (skip to Step D). If only a subject match exists, start at Step B1. If no match, start at Step B1.

### Step B1: Generate subject

Read the post content fully. Then run the imagery test on the title's distinctive bigram per `image-system.md` Hero Pipeline. Brainstorm 5 different image concepts varying imagery, silhouette, action, and moment (not Who-first). Apply the recent-header concept rotation rule from `image-system.md` so the new hero does not repeat the pose, prop type, or scene grammar of the last 5 to 10 published heroes.

Pick the concept that best satisfies both tests from the unified file: could-only-belong-to-this-post AND memorable-without-the-title.

Write the chosen concept as a `hero_b1_cutout` brief in the working document and as `/tmp/<post-slug>-hero-brief.json`. Write the prompt from that brief and the `hero_b1_cutout` contract in `image-contracts.md`. Then call:

```
generate_image(
  concept_description: "<the prompt you wrote from the brief>",
  industry: "<industry tags relevant to post topic>",
  supporting_copy: "<post title>",
  size: "1792x1024",
  resolution: "2K",
  style_ref: "photo-vector-website-illustration"
)
```

Store the returned `feed_id` and `original_image_url`.

Before B2, open the B1 subject at full resolution and run the `image-system.md` Hero Physical-Object Integrity Pass. For bound, hinged, folded, layered, or clipped props, write a one-line QA note naming the object and confirming the spine, hinge, covers, pages, rings, clips, and hand support are mechanically plausible. Regenerate or edit B1 if the object is impossible or if any colored background geometry, ghost shape, or artifact is present.

### Step B2: Composite subject onto template

Hero text passed to the script must be 6 words or fewer. Derive a shortened hero text from the post title by dropping articles, conjunctions, and lesser nouns. The render script fails fast with a `ValueError` if the title exceeds 6 words.

```bash
python3 x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py \
  "<original_image_url from B1>" \
  "<hero text, max 6 words>" \
  "/tmp/blog_hero_final_<post-slug>.png"
```

Then run every Post-Generation QA criterion from `image-system.md` against the output PNG. Use the Read tool to view the file before stamping any verdict. The `no_impossible_person_prop_geometry` note must identify the physical object and explain why its construction is plausible. Re-run B1 + B2 if any hard-fail trips or two FAILs accumulate.

### Step C: Tag image

```
update_industry_tags(feed_id: "<feed_id from B1>", industry_tags: "<industry tags>")
```

### Step D: Return values

Return to the workflow: local path `/tmp/blog_hero_final_<post-slug>.png`, `feed_id` from B1, `alt_text`.

---

## Inline Image Generation (Mandatory for New Blog Posts)

Every new blog post ships with at least 2 inline images in addition to the hero. Long guides (1,500+ words) default to 3-4 inline images. This is creation-time minimum, not refresh count preservation.

Inline images for blog posts follow the unified rules at `yourcompany/references/image-system.md` Inline Images section. That file owns the image type registry, anchor commitment table, fully-generated rule, aspect ratio, logo policy, clean UI text policy, physical plausibility, listicle Tool-Visual Rule, the in-chrome transparent logo overlay pattern, and the Post-Generation QA matrix.

This section keeps only the lane-specific placement, slot plan, upload mechanics, and working-document tracking.

### Where inline images go (lane-specific)

Default placement for a hero + 2 inline image post:
- Hero (already at top per Step 10)
- Inline image 1: after the second H2 section. Anchors the first major argument visually.
- Inline image 2: roughly 2/3 through the post. Supports the strongest concrete example or the section that translates the thesis into operational detail.

For 3-4 inline images, distribute evenly: roughly one per 300-400 words after the second H2. Never stack two inline images back-to-back without prose between them.

### Slot plan (lane-specific)

Before generating the inline set, write a slot plan in the working document showing each slot's section H2, anchor commitment, and what makes it different from sibling images. Use the anchor commitment table schema from `image-system.md`.

```yaml
inline-images:
  - slot: 1
    placement: after H2 #2
    section_h2: <H2 text>
    image_type: <one of the 6 inline contracts>
    named_anchor: <anchor>
    anchor_type: <one of the unified anchor types>
    feed-id: <yourco-illustrations feed_id>
    wp-attachment-id: <id>
    wp-url: <source_url>
    alt: <alt text>
  - slot: 2
    placement: 2/3 through, after H2 #4
    section_h2: <H2 text>
    image_type: <one of the 6 inline contracts>
    named_anchor: <different anchor>
    anchor_type: <unified anchor type>
    feed-id: <yourco-illustrations feed_id>
    wp-attachment-id: <id>
    wp-url: <source_url>
    alt: <alt text>
```

If two image concepts collapse to the same anchor archetype, rewrite one before generating.

### Write each inline prompt

For each inline slot:

1. Write `/tmp/<post-slug>-inline-<slot>.brief.json` using the brief schema for the chosen image_type.
2. Write the prompt from that brief and the contract for its image_type in `image-contracts.md`.
3. Pass the prompt to `x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py` at 1792x1024 (closest native to 16:9). Inline images do not go through B2; they render at 16:9 directly.
4. Run the Post-Generation QA matrix from `image-system.md` against each inline image. Re-generate on any hard-fail.

### Inline Logo Policy

Inline images use `logo_strategy: no_logo`. Do not insert, patch, overlay, paint over, mask, or composite a YourCompany logo, chevron, wordmark, UI chrome, panel, or text after generation. If the generated image contains a model-generated logo, fake wordmark, malformed UI chrome, or a reserved logo slot, reject the whole image and regenerate or replace the whole slot with an approved source visual.

### Upload pattern (lane-specific)

Upload each inline image via direct WP REST API:

```python
import requests, subprocess
GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
APP_PASSWORD = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()

with open("/tmp/<post-slug>-inline-<slot>-final.png", "rb") as f:
    img_data = f.read()

resp = requests.post(
    "https://company.example/wp-json/wp/v2/media",
    auth=("owner", APP_PASSWORD),
    headers={
        "Content-Disposition": 'attachment; filename="<post-slug>-inline-<slot>.png"',
        "Content-Type": "image/png",
    },
    data=img_data,
    timeout=60,
)
assert resp.ok
attachment_id = resp.json()["id"]
inline_url = resp.json()["source_url"]
```

Inject into `content_html` at the planned slot:

```html
<img src="<inline_url>" alt="<descriptive alt with primary or secondary keyword>" style="width:100%;height:auto;margin:30px 0;" />
```

Use `margin:30px 0;` (not the hero's `margin-bottom:20px;`) so inline images breathe between paragraphs.

### Pre-flight checklist entry

```
[ ] Step 9.6: Inline images generated (2 minimum, each prompt written from its contract in image-contracts.md, QA matrix per image, slot plan documented, all uploaded via direct WP REST API)
```

---

## P0: Clear the floated image before a table or embed

The company.example theme floats every content image left (`.content-post img { float: left }`). An image figure followed directly by a table block (`figure.wp-block-table`, which has `overflow-x: auto`) or a responsive video wrapper (`div style="position:relative;padding-bottom:56.25%..."`) gets squeezed to 0px wide beside the float. The table or video disappears and leaves a 500 to 900px blank gap. Seen on multiple published posts where a table or video followed an image.

When the block right after an image is a table or a video/iframe wrapper, add `clear:both` to that block's opening tag: `<figure class="wp-block-table" style="clear:both">` or `<div style="clear:both;position:relative;...">`. Post-Publish QA: confirm no direct child of `.content-post .content` renders under 40% of the column width. Route theme changes through the designated site manager.

## Iframe Embeds

### Standard

Every `company.example/templates/{slug}/` iframe MUST use:

```html
<iframe src="https://company.example/templates/{slug}/" width="100%" height="600" frameborder="0"></iframe>
```

Verify that the embed matches the site's configured standard.

### Why height=600

- 500 clips most templates and creates visible "extra space underneath" because the iframe's wrapper is shorter than the visual rhythm of the surrounding content.
- 700 or 800 introduces unnecessary vertical scrolling on most templates without surfacing more content.
- 600 hits the visual sweet spot that matches the rest of the site's iframe rendering.

### Verification gate

After every update that includes a company.example/templates iframe:

```python
import re
heights = re.findall(r'<iframe[^>]*height\s*=\s*["\']?(\d+)["\']?', raw_content)
assert all(h == "600" for h in heights), f"Non-standard iframe heights found: {heights}"
```

If any iframe has a height other than 600, fix it before reporting the draft complete.

## P0: X (Twitter) post embeds are centered at 550px

Every X embed should be centered at the widest supported width by default across all future posts.

What is at stake: a bare X URL renders 500px wide and pinned to the left edge of the 900px article column, with a 400px empty strip on the right. It looks broken on desktop.

X imposes the width cap: X's oEmbed API answers `maxwidth=900` with `data-width="550"`, and the widget draws a 550px card even inside a 900px iframe (`twitter-tweet` and the video-only `twitter-video` form both). So 550px, centered, is the widest real result.

Exact markup for every X embed in a company.example post body (`content_html`):

```html
<figure class="wp-block-embed is-type-rich is-provider-twitter wp-block-embed-twitter x-embed-centered" style="margin:8px auto 56px;width:100%;max-width:550px"><div class="wp-block-embed__wrapper" style="display:flex;justify-content:center">
[embed width="550"]https://twitter.com/<handle>/status/<id>[/embed]
</div></figure>
```

- Use the `twitter.com` address inside `[embed]`. This WordPress install does not know `x.com` as an embed source and prints a plain link instead.
- Never paste X's raw `<blockquote class="twitter-tweet">` plus `<script>` code. The content endpoint strips the `<script>` tag, the page then never loads X's widget and the post shows as plain text.
- On a phone the card shrinks to the column (350px on a 390px screen), still edge to edge.
- Gate after publish or update: load the live page headless at 1440px and 390px wide. The embed's iframe is 550px at desktop with equal left and right gaps (175px each in the 900px column), and fills the column on mobile. Screenshot both for the report.

When using the same markup on another WordPress site, run the same live check there.

---

## SEO/GEO Pre-Publish Checklist

Run all items before surfacing the draft. This checklist is self-contained; no cross-file lookup required.

### SEO

- [ ] **Title**: Primary keyword present. Under 70 characters.
- [ ] **First paragraph**: Primary keyword appears naturally in the opening paragraph.
- [ ] **H2s**: Primary keyword in at least one H2 heading. (Manifestos with no headings are exempt.)
- [ ] **Meta description**: Present. Under 155 characters. Includes primary keyword. Ends with a value statement.
- [ ] **URL slug**: Must contain the target keyword or close variant. Lowercase, hyphens only, no stop words. If the title differs from the keyword (e.g. thought leadership hook), the slug still includes the keyword. Example: title "Agents Do Not Improvise Well" with keyword "workflow automation AI" uses slug `<short-keyword-slug>`. **EVERGREEN RULE (mandatory):** Slugs must NEVER include a year (`2026`), month (`april`, `q2`), or "current/latest/now/today" tokens. The URL is permanent; the post date is in frontmatter, not the slug. Bad: `agent-gate-2026`, `linkedin-best-practices-2026`. Good: `agent-gate`, `what-is-an-agent-gate`, `linkedin-best-practices`. See `~/.claude/projects/-harness/memory/feedback_evergreen_slugs.md`.
- [ ] **Categories**: Exactly 2, picked from the post's topic (Step 2). `yourcompany-2` only when the post is about YourCompany itself. No Uncategorized.
- [ ] **Excerpt**: Plain text, 1-2 sentences, includes primary keyword or close variant.
- [ ] **Hero image**: Present. Alt text is descriptive and includes primary keyword naturally.
- [ ] **Internal links**: Exactly 5 internal links (1 blog post, 1 demand page, 1 landing page, 1 help article, 1 public template). See Step 11.5.
- [ ] **Target keyword in body**: The primary keyword (or close variant) must appear at least 2-3 times naturally in the body text. If the title pivoted from the original keyword for editorial reasons, the keyword still needs to appear in the body for SEO.
- [ ] **No keyword stuffing**: Keyword density feels natural. Keyword not forced into every paragraph.

### GEO / AI Citability

- [ ] **Answers a question directly**: The post's core question or thesis is answered clearly within the first 2 paragraphs. AI engines cite content that answers directly.
- [ ] **Key terms defined**: Any specialized term (e.g., "compliance operations", "MCP", "agentic automation") is defined explicitly in the post body.
- [ ] **First-hand evidence**: Post includes at least one specific, concrete example (real product feature, named customer use case, or specific data point). No purely generic claims.
- [ ] **Author authority**: Byline is set. the owner for thought leadership and manifestos. YourCompany Team for how-to guides and product posts.
- [ ] **Minimum word count**: Manifesto: 350+. Guide/how-to: 1,500+. Case study: 800+. Announcement: 500+.
- [ ] **Freshness**: Post date reflects actual publish date. No stale dates.

### YourCompany Content Rules

- [ ] **No sensitive data**: No ARR, MRR, revenue figures, churn rates, customer counts, deal sizes, or internal metrics.
- [ ] **No founding year**: No "since 2013", "13 years", "over a decade" in any copy.
- [ ] **No em dashes**: Zero em dashes anywhere in the post.
- [ ] **Voice match**: Post voice matches the archetype (manifesto: declarative; guide: educational; announcement: CEO narrative).
- [ ] **Quote verification**: Every external quote must be verified verbatim against the source URL. Open the source, find the exact text, confirm it matches word for word. Paraphrases must be clearly marked as paraphrases, not presented in quotation marks.
- [ ] **Quote-card person images**: Every quote card has a 71x71 circular image for the named person. The working document records the image source search result and WP media URL. If no real image was found, the card uses a generated generic faceless avatar and documents the failed search.
- [ ] **Filler phrase tightening**: Search the post for weak filler phrases: "This is where", "That is what", "It is important to note", "In order to", "The fact that", "There is/are". Replace or remove each instance. Zero tolerance for filler in manifestos.

**Gate**: 3 or more failures = fix all before presenting. 1-2 failures = flag to user with proposed fixes when presenting.

---

## Working Document (Mandatory)

Create this document when the draft is created in Step 8. Update it at each milestone.

**Path**: `Efforts/Work/Create/blog/YYYY-MM-DD {Title}.md`

**Required frontmatter**:

```yaml
date: YYYY-MM-DD
status: draft        # draft | review | published
wp-post-id: 
wp-preview: https://company.example/?p={id}&preview=true
wp-edit: https://company.example/wp-admin/post.php?post={id}&action=edit
platform: Blog
archetype:           # manifesto | case-study | announcement | guide
target-keyword: 
secondary-keywords: 
byline: 
meta-description: 
url-slug: 
hero-image:          # original_image_url from B1 (Supabase)
hero-image-feed-id:  # feed_id from B1
hero-image-alt: 
hero-image-local-final:  # /tmp/blog_hero_final_<slug>.png (B2 script output)
hero-image-template:     # e.g. T1-variant3 (logged by B2 script)
publication-url:     # add when published
approval-source:     # link to the owner's explicit publish approval (required by the full-skill gate)
```

**Body**: Full post copy, SEO checklist results, any checklist flags.

When published: update `status: published` and add `publication-url`.
If a non-canonical staging draft was deleted after publish, record its post ID under the Notes section of the working document.

---

## Post-Publish QA

After `publish_ai_post` succeeds:
1. `WebFetch` the live URL
2. Verify content renders correctly and has no formatting errors
3. Verify hero image loads
4. Report the live URL to the user
5. Update working document with `publication-url`
6. Re-run `blog-sheet-upsert.py` (see "Master Database Sync" below) so the row's status, published_url, and published_date reflect the live state.

---

## Master Database Sync

The Google Sheet "YourCompany Website Master Content Database" tab "Blog Posts" (https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit) is the source of truth for content metadata across the website. Every blog post must have a row in that sheet. The cron's refresh queue, the SEO audit pipeline, and the content tracker all read from it.

This skill is responsible for keeping the row in sync as the post moves through draft, scheduled, and published states. The helper script `x_System/Skills/marketing/websites/yourcompany/scripts/blog-sheet-upsert.py` does the read-WP-then-upsert-sheet operation; it is idempotent (keyed by `content_key = BLOG-<slug>`).

### When to call

Call the upsert helper at three points in the lifecycle:

1. **Step 8S - after `create_ai_post_draft` succeeds** (status=draft). Pass the agent's chosen primary_keyword, secondary_keywords, topic_cluster, search_intent, funnel_stage, priority. Subtype defaults to `blog`; pass `--subtype case-study` for case studies.

2. **Step 12S - after every meaningful draft edit** (e.g., after Step 10 hero swap, Step 11.5 SEO/internal-link pass). The row reflects the latest WP state. Idempotent, safe to call repeatedly.

3. **Step 13 - after `publish_ai_post`**. Final upsert; row now shows status=published, current_or_future=current, populated published_url and published_date.

### Required arguments

```bash
python3 x_System/Skills/marketing/websites/yourcompany/scripts/blog-sheet-upsert.py \
  --wp-post-id <id> \
  --primary-keyword "<keyword>" \
  --secondary-keywords "<csv list>" \
  --topic-cluster "<cluster name>" \
  --search-intent <informational|commercial|navigational|transactional> \
  --funnel-stage <tofu|mofu|bofu> \
  --priority <P0|P1|P2|P3> \
  --apply
```

Defaults to `--dry-run`; agents should ALWAYS pass `--apply` in the live workflow.

### Field rules

- `content_key` is auto-derived from slug as `BLOG-<slug>`.
- WP-derived fields (`title`, `status`, `current_or_future`, `canonical_url`, `target_slug`, `wp_object_id`, `published_url`, `published_date`, `scheduled_publish_date`, `wp_draft_url`, `owner`) are pulled live from the WP REST API; the agent does not pass them.
- Keyword/topic/intent/funnel/priority are agent-supplied and reflect the SEO step's decisions.
- Refresh-related columns (`refresh_status`, `refresh_reason`, `refresh_priority`, `refresh_due_date`, `refresh_completed_on`) are NEVER touched by this helper. They are owned by the refresh cron.
- `source_sheet_id` and `source_tab` are set to `blog-skill-creation` / `blog` only on first append; preserved on update.

### Hard rule

ALWAYS upsert the Master Database row on draft creation, on every meaningful edit, and on publish. A blog post that does not have a sheet row is invisible to the refresh cron, the SEO audit pipeline, and the content tracker.

---

## Hard Rules (moved from CLAUDE.md)

### WordPress API field preservation

Every `update_ai_*_draft` call must include ALL previously set fields (categories, featured_media, seo). The WP API replaces omitted fields with empty values. Use term IDs (integers) for categories, not slugs. Never call an update endpoint with only the fields you are changing.

### Hero image upload (P0)

Always use the WP REST API directly (curl or Python `requests`) for YourCompany blog hero images. Never use the `upload_media_image` MCP tool for large images: it requires base64 encoding which truncates the payload. See Step 9 above for the exact upload script.

### Slack `#marketing-blog-refresh` notification exception

Automatic Slack posting is off until the owner enables it for a designated channel. This permission covers only the blog-refresh publish notification (root post + thread report) generated by this skill. Mechanical safeguards still apply:

- Use `x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py` (this channel is on its allowlist), never MCP Slack tools.
- Outbound-consistency gate JSON must produce `internal_only` intent (auto-PASS).
- sha256 verification, dedupe window, single-root window.
- Em-dash hard rule.
- 3500-character message ceiling.

The exception covers only this specific channel for this specific skill's publish notifications. Other Slack channels still require explicit approval per the global outbound rule in `CLAUDE.md`.

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/SKILL.md`
- Shared image parameters: parent SKILL.md
- Archetype patterns: `x_System/Skills/marketing/create/blog/SKILL.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`
- YourCompany website pages: `Efforts/YourCompany/Marketing/yourco-website-pages.md`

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

The failsafe/restore trap is a second line of defence, never the primary
mechanism. The only permitted unpublish is brand-new content the same run just
created (guarded to content first published within the last 24 hours).
