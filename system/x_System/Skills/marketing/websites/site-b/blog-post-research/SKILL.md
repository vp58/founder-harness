---
name: site-b-blog-post-research
description: Weekly keyword-research and topic-pipeline skill for site-b.example. Mines Ahrefs and site-explorer data, deduplicates against existing site-b posts, detects archetype, proposes evergreen slugs, suggests internal/external link targets, and writes ready-to-publish candidate rows to the Blog Posts tab of the site-b Master Content Database. Feeds the blog-post-publish skill.
argument-hint: [seed keyword or topic, optional]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Bash, mcp__site-b-wordpress__*
deps: [marketing/websites/site-b, marketing/websites/site-b/blog-post-publish]
version: 1.0
last_updated: 2026-09-05
---

# site-b Blog Post Research Sub-Skill

Generates candidate blog post ideas for site-b.example and writes them to the Blog Posts queue so the `blog-post-publish` skill has fresh work every day.

This skill is the upstream feeder of a two-skill pattern:
- `blog-post-research` (this skill): weekly cron, mines candidates, fills the pipeline tab
- `blog-post-publish`: 3x/day cron, picks from the pipeline tab, drafts, generates images, publishes

## Mandatory shared context

Before any research run, read in order:

1. `x_System/Skills/marketing/websites/site-b/SKILL.md` (parent site-b skill, MCP source of truth)
2. `x_System/Skills/marketing/websites/site-b/reference/editorial.md` (voice direction, archetype guidance, FAQ requirements, external citation policy)
3. `x_System/Skills/marketing/websites/site-b/blog-post-publish/SKILL.md` (downstream consumer; understand the schema this skill writes to)
4. `Efforts/YourCompany/Marketing/site-b-voice.md` (current site-b voice brief, helps with topic adjacency judgment)

## Core rule

Every row written to the Blog Posts tab is publish-ready as far as research goes. The publish skill should be able to pick the next planned row and start drafting immediately, with no extra research step needed beyond SERP re-check at draft time.

A row is publish-ready when:
- The buyer/task/offering/contribution/existing-coverage/demand/business-goal/action brief is complete in the candidate payload
- The primary keyword has measured volume/difficulty when available, or documented alternative demand evidence
- The SERP top 5 has been audited for archetype and structural pattern
- The candidate does not duplicate any existing live site-b post (slug overlap + title overlap + topical overlap)
- An evergreen slug has been proposed (no year, no month, no current/latest/now/today/this/best/new tokens)
- The category assignment is in the site-b allowlist
- The lane (standard vs specialized) has been determined
- 3-5 site-b internal link targets have been identified
- Material factual claims and primary source targets have been identified

If any of these is missing for a candidate, the candidate is dropped (NOT written) and logged in the Discord summary. The unified-tab design keeps the Blog Posts table clean: every row is either a real live post or a publish-ready plan.

## Queue source of truth: Google Sheet

Use the `Blog Posts` tab of the Google Sheet configured as `GOOGLE_FILE_ID` for the queue. This is the SAME tab the refresh skill uses for its inventory. Research writes planned rows (`current_or_future=future`, empty `post_id`) into this unified table; publish picker promotes them to `current` after publish.

Slug is the primary key. The duplicate-check pipeline ensures every research-written slug is unique against all existing live posts before it lands.

Columns written by research on each new planned row (31-col Blog Posts schema):

| Col | Field | Written by research |
|---|---|---|
| B | `slug` | yes (evergreen, kebab-case; primary key) |
| D | `title` | yes (working title, becomes H1) |
| H | `categories` | yes (allowlist value, suggested) |
| I | `tags` | yes (suggested, comma-separated) |
| Q | `notes` | yes (research provenance: stream, ahrefs date) |
| R | `primary_keyword` | yes |
| S | `secondary_keywords` | yes (comma-separated, top 10 related) |
| T | `archetype` | yes (definition / listicle / guide / how-to / framework) |
| U | `lane` | yes (standard / specialized) |
| V | `search_volume` | yes (Ahrefs US volume) |
| W | `keyword_difficulty` | yes (Ahrefs KD) |
| X | `serp_archetype` | yes (top 5 SERP archetype) |
| Y | `gsc_existing_queries` | yes only for actual GSC queries; Ahrefs queries go in notes with source label |
| Z | `internal_link_targets` | yes (3-5 site-b URLs, comma-separated) |
| AA | `external_citation_targets` | yes (source URLs supporting planned claims, comma-separated) |
| AB | `duplicate_check` | yes (PASS / REVIEW / FAIL) |
| AC | `priority` | yes (P0-P3) |
| AD | `scheduled_publish_date` | optional (publish picker filters by this) |
| AE | `current_or_future` | yes (always `future` from this skill) |

Columns left empty by research, filled by publish on success:
post_id (A), url (C), status (E, gets `publish`), published_date (F), modified_date (G), featured_media (J), word_count_est (K), last_audit_date (P).

Columns left empty by research, refresh-only:
refresh_status (L), refresh_priority (M), refresh_due_date (N), refresh_completed_on (O).

## Hard rules

- NEVER write a row with `duplicate_check != PASS` to the Blog Posts tab. If the slug or title near-matches an existing post, drop the candidate. The unified-tab design has no "blocked" status; instead, the candidate simply doesn't get written and the slug is logged as a duplicate in the Discord summary.
- NEVER propose a slug that contains a year (`2026`), month name, ordinal date, or a current/latest/now/today/this/best/new token. Evergreen slugs only. A best-of post keeps "Best" in the title and drops it from the slug.
- NEVER propose a category outside the site-b allowlist (`site-b/blog-refresh/verifier/site-b-categories-allowlist.json`). Skip the candidate if no allowlist category fits and log the gap in the Discord summary.
- Missing Ahrefs volume/KD is permitted for a specialist high-intent task with documented customer, GSC or product demand. Leave unavailable metrics empty, never invent zero or a score.
- NEVER overwrite existing rows. Append only. The unique slug is the join key. Existing rows are updated only by `blog-post-publish` (publish lifecycle columns) or by manual edit (the owner).
- ALWAYS run the duplicate check against both: (a) the `Blog Posts` tab (all existing live posts AND any prior planned rows) AND (b) WP REST `search_ai_content` against the live site. If either surfaces a hit, the candidate is dropped.
- ALWAYS set `current_or_future=future` on every research-written row. The publish picker uses this to distinguish planned candidates from live posts.

## How to call Ahrefs (canonical, the ONLY supported way)

There is NO Ahrefs MCP. Every Ahrefs call in this skill goes through the shared API
client `x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py`, which handles
API requests, retries on transient errors, and response caching for your configured
Ahrefs account. Keys come from
Keychain; nothing is hard-coded. Call it from Bash:

```
python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call \
  <endpoint-path> --params '<json params incl. a "select" field>'
```

The `<endpoint-path>` is the Ahrefs v3 REST path, e.g. `keywords-explorer/overview`,
`keywords-explorer/related-terms`, `keywords-explorer/matching-terms`,
`keywords-explorer/search-suggestions`, `site-explorer/organic-keywords`,
`site-explorer/top-pages`, `serp-overview/serp-overview`. It prints Ahrefs JSON to stdout and
exits non-zero with a clear message if the API call fails. Results are disk-cached ~21 days.

## Inputs

The skill takes three input streams in order of priority:

### Stream 1: Ahrefs gap mining (highest leverage)

Pull keywords where site-b.example already ranks 4-30 but has no dedicated post:

```
python3 .../ahrefs-api/scripts/ahrefs_client.py call site-explorer/organic-keywords \
  --params '{"target":"site-b.example","country":"us","position_from":4,"position_to":30,
             "limit":200,
             "select":"keyword,volume,keyword_difficulty,best_position,best_position_url"}'
```

For each returned keyword:
1. Fetch the URL site-b.example currently ranks for it on.
2. If the URL is a tag, category, author, or shop archive (`/tag/*`, `/category/*`, `/author/*`, `/shop`, `/product-category/*`), the keyword is a gap (no dedicated post). Add to candidate list.
3. If the URL is a blog post and the keyword is the post's primary target, skip (already covered).
4. If the URL is a blog post but the keyword is tangential to that post's title, the keyword is a near-gap. Add to candidate list with `notes: existing_post_ranks_for_tangential_query: <url>`.

### Stream 2: Ahrefs topic adjacency

For each of the top 20 traffic-driving site-b blog posts (get them via `ahrefs_client.py call
site-explorer/top-pages --params '{"target":"site-b.example","country":"us","limit":20,"select":"url,sum_traffic,keywords"}'`):

```
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/related-terms \
  --params '{"keywords":"<the post primary keyword>","country":"us","limit":25,
             "select":"keyword,volume,keyword_difficulty"}'
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/matching-terms \
  --params '{"keywords":"<the post primary keyword>","country":"us","limit":25,
             "select":"keyword,volume,keyword_difficulty"}'
```

Filter the merged result to:
- KD < 25
- relevant buyer/task and useful contribution; no minimum volume
- not present in the existing `Blog Posts` tab (slug or title match)

### Stream 3: Manual seeds

If the skill is invoked with a seed keyword or topic (`/skill blog-post-research <seed>`), expand the seed:

```
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/overview \
  --params '{"keywords":"<seed>","country":"us","select":"keyword,volume,difficulty"}'
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/related-terms \
  --params '{"keywords":"<seed>","country":"us","limit":25,"select":"keyword,volume,keyword_difficulty"}'
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/search-suggestions \
  --params '{"keywords":"<seed>","country":"us","select":"keyword,volume,difficulty"}'
```

Treat all returned candidates the same as Stream 1 results.

## Per-candidate enrichment

For each candidate keyword, run:

### 1. Volume + KD

```
python3 .../ahrefs-api/scripts/ahrefs_client.py call keywords-explorer/overview \
  --params '{"keywords":"<keyword>","country":"us","select":"keyword,volume,difficulty"}'
```

Capture `search_volume` and `keyword_difficulty`. Record source date and availability. Low volume is not a rejection rule; weigh intent, useful original contribution and realistic ability to compete.

### 2. SERP analysis

```
python3 .../ahrefs-api/scripts/ahrefs_client.py call serp-overview/serp-overview \
  --params '{"keyword":"<keyword>","country":"us","select":"title,url,position"}'
```

Inspect the top 5 results. Classify the SERP archetype:
- **definition**: top results are definitional explainers ("What is X?")
- **listicle**: top results are best-of / top-N lists
- **guide**: top results are comprehensive multi-section guides
- **how-to**: top results are step-by-step procedural articles
- **framework**: top results explain a specific regulatory or methodology framework
- **mixed**: top results span 2+ archetypes; default to comprehensive guide

Set `archetype` to match the SERP archetype, NOT what feels right in isolation.

### 3. Duplicate check

Three-pass dedup:

**Pass 1: slug-style match against `Blog Posts` tab.** Read all existing slugs. If the proposed slug (or close variant) is already taken, set `duplicate_check=FAIL` and stop.

**Pass 2: title overlap against `Blog Posts` tab.** Compute trigram overlap between the proposed working title and all existing titles. If max overlap > 0.6, set `duplicate_check=REVIEW` and note the matched URL.

**Pass 3: WP live search.**

```
mcp__site-b-wordpress__search_ai_content(
  query=<primary keyword>,
  type="post",
  status="publish",
  per_page=10
)
```

If any returned post has a title that is a near-match, set `duplicate_check=REVIEW` and note the URL.

Only `PASS` survives to a future row. Route overlapping intent into an existing URL refresh/consolidation brief instead of creating a second page.

### 4. Slug proposal

Generate from primary keyword:
- Lowercase, hyphens only
- No stop words (`a`, `the`, `for`, `of`, `to`, `in`, `on`)
- No year, no month, no current/latest/now/today/this/best
- Noun-led
- Target 3-5 words

Verify against existing slugs and against the live site (`HEAD https://site-b.example/<slug>/`). If taken, inspect intent overlap and route to refresh/consolidate. Never append a suffix just to evade duplicate detection.

### 5. Category + lane

Read `site-b/blog-refresh/verifier/site-b-categories-allowlist.json`. Match the candidate's topic to the closest existing category. If the topic matches a specialized vertical lane, set the matching allowlist category AND `lane=specialized`. Otherwise `lane=standard`.

If no allowlist category fits naturally, exclude the new row and record the category gap in research output.

### 6. Internal link targets

Find 3-5 existing site-b posts that the new post should link to. Use:

```
mcp__site-b-wordpress__search_ai_content(query=<secondary keyword>, type="post", status="publish", per_page=5)
```

Per secondary keyword (top 3-5 secondary keywords). Pick the most topically relevant published site-b post per query. Record as a comma-separated list of URLs in `internal_link_targets`.

### 7. External citation targets

Match the topic against the citation domain map in `site-b/reference/editorial.md` External citation rule section:
- Compliance/legal topics: `irs.gov`, `dol.gov`, `osha.gov`, `sec.gov`, `ftc.gov`, `federalregister.gov`
- Quality/standards: `iso.org`, `ansi.org`, `nist.gov`
- HR/people topics: `dol.gov`, `bls.gov`, `eeoc.gov`
- Finance/accounting: `sba.gov`, `sec.gov`, `aicpa.org`, `gao.gov`
- Healthcare: `cdc.gov`, `fda.gov`, `hhs.gov`, `ihi.org`
- Education: `ed.gov`, `harvard.edu`, `mit.edu`
- Generic business: `hbr.org`, `mckinsey.com`, `deloitte.com`

Record exact primary source targets for planned factual claims in `external_citation_targets`; the publisher verifies claim support during drafting. No fixed citation quota.

### 8. Buyer-task brief and priority

Include these brief fields directly on each candidate object in the `--candidates` JSON array: `buyer`, `task`, `offering`, `contribution`, `existing_coverage`, `demand_evidence`, `business_goal`, and `action` (`new`, `refresh`, or `consolidate`). Include the evidence source and date, original asset specification, competing URLs, and the intended conversion. The writer saves immutable brief sidecars automatically under `x_System/Attachments/site-b-performance/briefs/<timestamp>-<uuid>.json` after appending. Do not add undocumented Sheet columns. `demand_evidence` is an array of source/observation objects; `business_goal` is `site-b_sales`, `yourcompany_referrals` or `yourproduct_referrals`. Refresh/consolidate requires `existing_url` and is saved as a research decision, not a competing new URL. Example:

```json
{"buyer":"Small-business operations manager","task":"Define purchase approval responsibilities","offering":"Relevant verified purchasing manual or sample URL","contribution":"Editable approval matrix and worked purchase example","existing_coverage":"Reviewed matching posts/pages; record URLs and intent decision","demand_evidence":[{"source":"GSC/customer/Ahrefs with actual source URL and date","observation":"Actual demand observation"}],"business_goal":"site-b_sales","action":"new"}
```

Prioritize actionable technical defects and material relevant losses first, then near-winning relevant queries and strong buyer-task opportunities, then evidenced specialist gaps. Use expected task/commercial value, demand evidence, original contribution, existing coverage, fixability and effort; volume/KD is supporting information rather than the ranking formula. Record the reasoning for P0-P3. Prioritize refresh/consolidate when the existing URL can satisfy the intent; only `action=new` enters new-post publication.

Outlier siblings follow `reference/editorial.md`: minimum 100 clicks in a complete 28-day window, at least 10 comparable pages at similar age, 2x cohort median and commercial relevance. No automatic boost with unavailable GSC data, no causal claim and no copying headings as a success formula. Record the cohort and original contribution.

### 9. Working title

Generate a question-shaped title in Title Case matching the archetype:
- definition: "What Is <Topic>?"
- listicle: "<N> <Topic> Examples (And How To Apply Them)" / "Best <Topic> Tools"
- guide: "The Complete Guide To <Topic>"
- how-to: "How To <Action> (Step-By-Step)"
- framework: "<Framework Name>: A Plain-English Guide"

The title is a seed; the publish skill can refine at draft time. Working title becomes the H1 unless changed.

### 10. Append to pipeline

Write eligible new candidates to `Blog Posts!A:AE` through `pipeline_writer.py`, `current_or_future=future`, empty post_id and `duplicate_check=PASS`. Route refresh/consolidation briefs to existing URL work rather than append duplicate new-post rows.

## Workflow

Follow these steps in order.

### Step 1: Read existing planned state

Pull all `Blog Posts` rows where `current_or_future=future` AND `post_id` is empty. These are the already-queued planned candidates. If count >= 50, skip the run; the queue is full.

### Step 2: Read the rest of the Blog Posts tab for dedup

Pull all rows from `Blog Posts!A:AE`. Build in-memory sets of:
- existing slugs (B column, every row, regardless of current_or_future)
- existing title trigrams (D column)
- existing primary keywords (derived from slug)

These are the dedup foundation. Includes both live posts and any planned candidates from prior research runs.

### Step 3: Mine candidates

Run Stream 1 (Ahrefs gap mining). Then Stream 2 (topic adjacency on top pages). Then Stream 3 (manual seeds) if invoked with a seed argument.

Merge candidates, deduplicate by keyword (case-insensitive, leading-article-stripped). Cap at 40 per run to keep the pipeline manageable.

### Step 4: Per-candidate enrichment

For each candidate, run the 10-step enrichment pipeline above. This is parallelizable: spawn up to 8 sub-agents at once, each handling 5 candidates, to keep wall-clock time under 20 minutes per weekly run.

### Step 5: Write rows

Append to `Blog Posts!A:AE` via `pipeline_writer.py`. Use `slug` as the join key. Every row is `current_or_future=future`. The publish picker will pick up these rows on its next cron fire.

### Step 6: Discord report

Post a summary to Discord `#content` (channel id `100000000001057723`) via `x_System/Scripts/notify.py`:

```
**site-b Blog Post Research run complete** (week of <YYYY-MM-DD>)

**Mined**: <N> raw candidates
**Enriched**: <M>
**Written as future rows**: <K>
**Dropped (dedup / category gap / insufficient demand evidence)**: <D>
**Planned queue depth (future rows, no post_id)**: <total_planned>
**Days of scheduled content**: <total_planned / daily_publish_target>

Top 5 priority candidates this run:
1. <primary_keyword> (vol <v>, KD <k>, <archetype>)
...
```

### Step 7: Pipeline depth check

If post-run `future`-row count is still < 15, log a warning to Discord that next week's run needs more aggressive mining or that the easy gaps are exhausted.

## Automation

If the owner enables weekly research on macOS, use the following LaunchAgent:

- LaunchAgent: `com.harness.site-b-blog-post-research.plist`
- Runner: `x_System/Skills/marketing/websites/site-b/blog-post-research/scripts/run-site-b-blog-post-research.sh`
- Schedule: <configured weekly research time>
- Size each research batch from the daily publishing target and desired queue buffer.

## Scripts

- `scripts/run-site-b-blog-post-research.sh` (LaunchAgent runner; wraps Claude exec with `Mode: auto-publish`-style prompt)
- `scripts/dedup.py` (slug + title trigram + WP live-search dedup against `Blog Posts` tab; reusable by publish skill at draft-time re-validation). CLI: `python3 dedup.py check --slug X --title "Y"` returns JSON `{verdict, reasons, matches, passes}`.
- `scripts/pipeline_writer.py` (batch-append researched candidates to the unified `Blog Posts` tab from a JSON array; slug is the unique join key and existing rows are preserved). CLI: `python3 pipeline_writer.py --candidates /tmp/candidates.json`.

The Ahrefs calls (gap mining, adjacency, SERP analysis, keyword overview) go through the shared API client `x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py` (see "How to call Ahrefs" above). There is no Ahrefs MCP. The deterministic helpers above cover the dedup and sheet-write steps. The orchestration (which candidates to mine, when to enrich, how to score priority) lives in the workflow steps below.

## Hard rules summary

Critical invariants:

- Require a complete buyer/task/offering/contribution/demand brief; Ahrefs volume/KD may be unavailable
- NEVER write a row with `duplicate_check != PASS` to the Blog Posts tab
- NEVER propose a slug with year, month, or current/latest/now/today tokens
- NEVER propose a category outside the site-b allowlist
- NEVER overwrite an existing row from this skill; only append
- ALWAYS dedup against the entire `Blog Posts` tab (all rows: live + planned) AND the live WP site
- ALWAYS set `current_or_future=future` on every research-written row
- ALWAYS use slug as the join key (no idea_id; the unified tab uses slug as primary key)

## Allowed outcomes

- `research-pipeline-filled` (N new `future` rows written)
- `research-skipped-queue-full` (>= 50 `future` rows already in Blog Posts)
- `research-pipeline-depleted` (post-run `future`-row count < 15, needs the owner attention)

## Related

- Parent site-b skill: `marketing/websites/site-b/SKILL.md`
- Downstream publish skill: `marketing/websites/site-b/blog-post-publish/SKILL.md`
- Shared editorial: `marketing/websites/site-b/reference/editorial.md`
- site-b voice brief: `Efforts/YourCompany/Marketing/site-b-voice.md`
- Reference of the pattern this skill mirrors (keyword research approach): `marketing/websites/yourcompany/demand-page/SKILL.md` Step 2

[[Work]]
