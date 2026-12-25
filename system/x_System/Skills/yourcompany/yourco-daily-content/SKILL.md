---
name: yourco-daily-content
description: Daily YourCompany website content factory. Two-phase system. Phase 1 runs remotely nightly (generate + commit drafts + Slack preview). Phase 2 runs locally each morning (publish committed drafts to WordPress via yourco-wordpress MCP + Discord notify).
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch, ToolSearch
version: 1.2
last_updated: 2026-04-04
---

## P0: WordPress Access and Publishing Scope

Use the scoped `yourco-wordpress` MCP tools for content operations. Route administrative changes to the designated site administrator.

- Use only the CMS operations the owner has approved. If using the `yourco-wordpress` MCP tools, limit access to the approved subset of these operations (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Refer these changes to the person who administers the website and never attempt them yourself: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify permissions separately for each CMS installation and route changes outside the granted scope to its administrator.
- Scope every job up front into "within approved permissions" vs "needs the website administrator" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Elevated or admin-level CMS credentials must NOT be used to route around this policy. Respecting the scoped boundary is a deliberate governance rule, not a technical limit.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# Skill: YourCompany Daily Content

Two-phase daily content system for company.example.

**Phase 1, Remote (nightly, automated):** Reads the queue, generates content, saves drafts to `Efforts/Work/Create/yourco-website/`, commits to GitHub, Slacks a preview.

**Phase 2, Local (morning, manual trigger):** Run `/yourco-daily-content publish` after reviewing Slack. Reads the committed drafts, pushes both to WordPress as WP drafts via yourco-wordpress MCP, posts links to Discord #review. You then publish from WordPress UI.

## Trigger

- `/yourco-daily-content`, runs Phase 1 locally (generate + save drafts)
- `/yourco-daily-content publish`, runs Phase 2 locally (push saved drafts to WordPress)
- Nightly remote trigger at 3 AM UTC runs Phase 1 automatically
- "Generate today's YourCompany content", "publish today's YourCompany drafts to WordPress"

## Dependencies

- `x_System/Skills/marketing/create/blog/SKILL.md` - blog post archetypes and writing rules
- `Efforts/YourCompany/Marketing/yourco-voice.md` - brand voice and writing rules
- `Efforts/YourCompany/Marketing/yourco-positioning.md` - positioning and value propositions
- `Efforts/YourCompany/Marketing/yourco-facts.md` - accurate product facts
- `Efforts/YourCompany/Marketing/yourco-customer-stories.md` - proof points
- `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md` - canonical integration positioning. Lead with YourCompany's primary integration positioning rather than third-party automation connectors. Help-content and how-to drafts that TEACH a specific integration keep their existing framing.
- **Google Sheet (source of truth for queue):** `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID`
  - Tabs: Blog Posts, Demand Pages, Landing Pages, Competitive Pages, Use Case Pages
  - Located: Marketing shared drive > Marketing Campaigns > Content Marketing
  - CSV export (for remote reads): `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/gviz/tq?tqx=out:csv&sheet=Blog+Posts`
  - Local updates use gws CLI (work account)
- `yourco-wordpress` MCP - WordPress draft creation (local Phase 2 only)
- Discord API - `x_System/Skills/utilities/api/discord-api/SKILL.md`

## Execution Flow

### Phase 1, Generate (remote nightly or local)

```
Step 1: LOAD QUEUE → pick next demand page + blog post
Step 2: PRE-FLIGHT → verify slugs don't exist on company.example
Step 3: LOAD REFERENCES → voice, positioning, facts
Step 4: GENERATE → write demand page + blog post content
Step 5: SAVE DRAFTS → write to Efforts/Work/Create/yourco-website/YYYY-MM-DD-*.md
Step 6: UPDATE QUEUE → mark items "drafted" with draft file paths
Step 7: COMMIT + PUSH → git commit and push to GitHub
Step 8: NOTIFY → Slack preview with titles + first paragraph of each
```

### Phase 2, Publish (local only, run after morning review)

```
Step 1: FIND DRAFTS → glob Efforts/Work/Create/yourco-website/ for today's files
Step 2: READ DRAFTS → load content_html and metadata from each file
Step 3: PUSH TO WP → create WP drafts via yourco-wordpress MCP
Step 4: UPDATE QUEUE → mark items "in-review" with WP draft URLs
Step 5: NOTIFY → Discord #review with WP draft URLs for final review
```

---

## Phase 1: Load Queue

**Source of truth: Google Sheet** (not the markdown file)
Sheet ID: `GOOGLE_FILE_ID`

**Reading the queue (local):** Use gws CLI:
```bash
x_System/Scripts/gws-acct work sheets +read \
  --params '{"spreadsheetId": "GOOGLE_FILE_ID", "range": "Demand Pages!A:Z"}'
```

**Reading the queue (remote CCR):** Use WebFetch on the CSV export URL:
- Demand Pages: `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/gviz/tq?tqx=out:csv&sheet=Demand+Pages`
- Blog Posts: `https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/gviz/tq?tqx=out:csv&sheet=Blog+Posts`

Parse the CSV. The `Status` column contains the current state. Pick the **lowest-priority-number item with `Status: idea`** from each tab:
- One item from **Demand Pages**
- One item from **Blog Posts**

If either queue is empty (no `idea` items), report that section is exhausted and skip it.

**Updating the queue (local Phase 2 only):** Use gws to write back updated Status, WP Draft URL, Published URL, Published Date. Find the row by ID (column A), then use `spreadsheets values update` to set the relevant cells.

The markdown file `x_System/Assistant/marketing/yourco-content-pipeline.md` is now a pointer, it redirects to the Sheet. Do not treat it as a queue.

---

## Phase 2: Pre-flight URL Check

For each selected item, verify the target slug does not already exist on company.example.

```bash
# Check via WebFetch - a 200 response means it exists
curl -s -o /dev/null -w "%{http_code}" "https://company.example{slug}"
```

If slug returns 200: mark item `exists` in pipeline, pick the next `idea` item and re-check. Repeat until a free slug is found.

Also run a quick WebSearch to catch any near-duplicate content that would cannibalize the new page.

---

## Phase 3: Load Reference Files

Load in parallel:
- `Efforts/YourCompany/Marketing/yourco-voice.md`
- `Efforts/YourCompany/Marketing/yourco-positioning.md`
- `Efforts/YourCompany/Marketing/yourco-facts.md`
- `Efforts/YourCompany/Marketing/yourco-customer-stories.md` (for proof points)

These are mandatory before writing. Do not write from memory.

---

## Phase 4A: Generate Demand Page

**Format rules:**
- 1,500-2,500 words total
- Gutenberg block markup (`<!-- wp:paragraph -->`, `<!-- wp:heading -->`, `<!-- wp:list -->`)
- Exactly 5 FAQ blocks with unique `schemaBlockId` using pattern `aioseo-faq-{slug}-{n}`
- Follow the owner's brand voice throughout, including their preferences for first-person singular or plural
- Active YourProduct offerings woven in as the solution in the final 20% of content (never include sunset or retired products)
- Follow the owner's punctuation preferences. No sensitive business data.
- One clear CTA in the final section

**Structure:**
```
Intro paragraph (2-3 sentences, define the topic, state what this guide covers)
H2: What is [Topic]? (definition, 150-250 words)
H2: Why [Topic] Matters (business case, 200-300 words)
H2: [Core section 1] (300-400 words, practical)
H2: [Core section 2] (300-400 words, practical)
H2: [Core section 3 OR How-to] (300-400 words)
H2: How YourCompany Helps (product integration, 150-200 words + CTA)
H2: FAQ (5 AIOSEO FAQ blocks)
```

**SEO fields:**
- `seo.title`: `{Primary Keyword} | YourCompany` (under 60 chars)
- `seo.description`: 140-155 chars, includes primary keyword, states the value

**MCP call:**
```
mcp__yourco-wordpress__create_ai_demand_page_draft({
  title: "...",
  slug: "{target-slug-without-slashes}",
  status: "draft",
  seo: { title: "...", description: "..." },
  content_html: "<!-- wp:paragraph -->...",
  requested_by: "yourco-daily-content skill",
  source: "nightly run {YYYY-MM-DD}"
})
```

---

## Phase 4B: Generate Blog Post

**Read `marketing/create/blog/SKILL.md` first.** Select the archetype recorded in the pipeline for this item (A: Manifesto, B: Case Study, C: Announcement, D: Long-form Guide). Follow that archetype's structure exactly.

**Format rules:**
- Standard HTML (no Gutenberg block delimiters)
- Author: assign the byline during editorial review based on actual authorship and the publication's AI disclosure policy.
- Length per archetype (A: 300-600w, B: 800-1,100w, C: 800-1,400w, D: 2,000-4,000w)
- No em dashes. No sensitive data (ARR, MRR, churn, customer counts).
- Opening: bold declarative statement. Never a question or stat hook.
- Max 3 sentences per paragraph.

**SEO fields:**
- `seo.title`: keyword-rich, under 70 chars, append `| YourCompany`
- `seo.description`: 140-155 chars

**Diagram generation:**

After writing the blog post content, call `marketing/websites/yourcompany/blog/diagram/SKILL.md` before creating the WP draft:
- `post_title`: the blog post title
- `post_content`: the `content_html` just written
- `post_archetype`: the archetype for this item (A/B/C/D)
- `wp_post_id`: leave blank (draft not yet created); the diagram sub-skill will upload to WP media without a post association, or fall back to Drive

Use the returned `content_html_with_diagram` in the MCP call below. If `diagram_skipped: true`, use the original `content_html`.

**MCP call:**
```
mcp__yourco-wordpress__create_ai_post_draft({
  title: "...",
  slug: "...",
  status: "draft",
  excerpt: "...",
  seo: { title: "...", description: "..." },
  content_html: "<content_html_with_diagram>",
  categories: ["compliance", "workflow-automation"],
  requested_by: "yourco-daily-content skill",
  source: "nightly run {YYYY-MM-DD}"
})
```

---

## Phase 5: Update Queue

After both drafts are created, edit `yourco-content-pipeline.md`:
- Change status from `idea` to `in-review`
- Add the WP draft URL returned by the MCP to the `WP Draft URL` column
- Add today's date to a `Generated` field if present

---

## Phase 6: Notify via Discord

Post to `#review`. @mention @owner (user ID `000000000000000000`).

Use the Discord API skill send script:
```bash
python3 x_System/Scripts/notify.py \
  --the owner's channel \
  --message "..."
```

**Message format:**
```
@owner YourCompany content drafts for {date} are ready for review.

**Demand Page**
{title}
WP Draft: {draft-url}
Target URL: https://company.example{slug}
Keyword: {primary keyword}

**Blog Post**
{title}
WP Draft: {draft-url}
Archetype: {archetype}
Keyword: {primary keyword}

Review in WordPress → approve → publish. Both are drafts only.
```

---

## Error Handling

| Failure | Recovery |
|---------|---------|
| Slug already exists | Mark `exists`, pick next `idea` item, re-run pre-flight |
| MCP draft creation fails | Log error, skip that type for today, notify in Discord with error |
| Queue empty (one type) | Run the other type only, note queue exhausted in Discord message |
| Discord send fails | Log to `x_System/Assistant/daily/YYYY-MM-DD.md`, do not retry |
| Reference file missing | Halt and report, do not write without voice/positioning loaded |

---

## Rules

- NEVER publish. Draft-only through this skill. Publishing is always manual.
- NEVER include sensitive business data in content: ARR, MRR, churn, customer counts.
- NEVER use em dashes.
- ALWAYS load reference files before writing. Never write from memory.
- ALWAYS verify slug does not exist before creating draft.
- ALWAYS post to Discord after creating drafts, this is the owner's review trigger.
- One demand page + one blog post per run. No more, no less (unless queue is empty).
- If Ahrefs units are available, run `keywords-explorer-overview` on the primary keyword before writing to confirm search intent and refine angle. Skip if units are 0.

---

## Queue Management

When the demand page queue falls below 7 items: run `marketing/seo/content-ideas/SKILL.md` for YourCompany to replenish ideas. Same threshold for blog posts (below 5 items).

To manually add items to the queue: edit `yourco-content-pipeline.md` directly, following the existing format.

---

## Related

- `x_System/Assistant/marketing/yourco-content-pipeline.md` - the content queue
- `x_System/Skills/marketing/create/blog/SKILL.md` - blog archetypes
- `x_System/Skills/marketing/seo/content-ideas/SKILL.md` - replenish queue
- `x_System/Skills/yourcompany/yourco-daily-content/SKILL.md` (this file)
- Discord: `#review` for draft review notifications

[[Work]]
