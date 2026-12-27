---
name: content
description: Universal content system. Unified capture, automated mining, performance tracking, validation, migration, and pipeline management across all properties. Use for idea capture, analytics, weekly learning, triage, selection, pipeline moves, and status checks.
argument-hint: capture "[idea]" | mine | performance [collect|backfill|summary|test] | review-performance | lsd [judge|generate|substrate] | inbox | weekly | validate | surface [property] | move [id] [status] | publish [id] [url] | repurpose [id] | status
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch, ToolSearch
version: 1.5
last_updated: 2026-12-22
exportable: true
---

# Skill: Universal Content System

Single entry point for all content operations across all products and channels. Registry-driven: properties are never hardcoded. Source-pluggable: mining sources are defined in `_sources.json`, not in skill code. Content types are read from `marketing/reference/content-types.md`.

## Canonical Files

- **Idea store**: `x_System/Assistant/content/_master.md` (single source of truth for ALL ideas)
- **Source registry**: `x_System/Assistant/content/_sources.json`
- **State**: `x_System/Assistant/content/_state.json`
- **Analytics access registry**: `x_System/Assistant/content/_analytics_access.json`
- **Product registry**: `x_System/Skills/marketing/reference/registry.md`
- **Content types**: `x_System/Skills/marketing/reference/content-types.md`
- **Channels**: `x_System/Skills/marketing/reference/channels.md`, one list for every skill
- **The owner's pillars**: `x_System/Assistant/content/pillars.md`, chosen with the owner in a first conversation

## Routing

Parse `$ARGUMENTS` for action (first word) and remaining args.

| Action | Sub-skill | Description |
|--------|-----------|-------------|
| `capture` | `content/capture/SKILL.md` | Manual idea capture: text, voice note, URL, task, screenshot |
| `mine` | `content/mine/SKILL.md` | Automated extraction across all configured sources |
| `lsd` | `content/lsd/SKILL.md` | Lateral Synaptic Drift: far-field collisions, assumption inversion, novelty judge (judge / generate / substrate) |
| `performance` | `content/track-performance/SKILL.md` | Collect, backfill, test, and summarize published-post metrics |
| `review-performance` | `content/weekly-performance-review/SKILL.md` | Review top and bottom outcomes and update bounded selection guidance |
| `inbox` | Inline (see below) | Triage inbox: sharpen angles, assign properties, dedup |
| `weekly` | `content/organize/SKILL.md` | Full weekly maintenance pass |
| `validate` | Inline/script (see below) | Validate Markdown schema, state drift, source freshness, and selection gates |
| `migrate-owner-playbook` | Inline/script (see below) | Backfill pillars and playbook metadata onto legacy owner ideas |
| `repair-integrity` | Inline/script (see below) | Reconcile Markdown sections/statuses, duplicate IDs, and invalid selected ideas |
| `surface` | Inline (see below) | Show ranked ready-to-draft ideas for a property |
| `move` | Inline (see below) | Move idea to new pipeline status |
| `publish` | Inline (see below) | Mark idea as published with URL |
| `repurpose` | Inline (see below) | Generate 2-3 derivative ideas from a published piece |
| `status` | Inline (see below) | Health dashboard |

## Idea Format Spec

Every idea in `_master.md` follows this format:

```
- [ ] {ID} | {title} | property:[{slug}] | type:{type} | format:{format} | channel:{channel} | pillar:{pillar} | source:{source-id} | hook:{hook} | status:{status}
```

For `property:[owner]` personal-brand ideas, also apply the idea-quality playbook at:

`x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`

The owner ideas should include these additional fields whenever generated, captured, triaged, surfaced, or selected:

```
| angle_type:{contrarian|mistake|framework|before-after|warning|prediction|teardown|personal-scar|operational-detail|enemy}
| idea_score:{0-30}
| score_breakdown:Pain{n}/Urgency{n}/Authority{n}/Novelty{n}/Depth{n}/Fit{n}
| quality_gate:{pass|revise|fail|needs-review}
```

`quality_gate:pass` requires `idea_score >= 24`. `quality_gate:revise` is for scores 20-23. `quality_gate:fail` is for scores below 20. `quality_gate:needs-review` is allowed only when automation cannot confidently score an idea, and such ideas must not be selected for `next-14-days`.

Field definitions:

| Field | Values | Notes |
|-------|--------|-------|
| `ID` | `IDEA-YYYY-MM-DD-###` or legacy `CI-YYYY-MM-DD-##` | Both formats accepted |
| `property` | `[slug]` or `[slug,slug]` | From registry.md; multi-property allowed |
| `type` | `written`, `video`, `audio`, `image`, `other` | Content medium; extensible via content-types.md |
| `format` | `blog`, `linkedin`, `tweet`, `thread`, `youtube`, `tiktok`, `reel`, `podcast`, `deck`, `carousel`, `artifact-post`, `other` | Output format (`artifact-post`: one real artifact image plus open-loop hook, spec `marketing/create/reference/artifact-post.md`; carries `artifact:<Artifact Bank id>`) |
| `channel` | `website`, `linkedin`, `youtube`, `twitter`, `instagram`, `tiktok`, `email`, `other` | Distribution channel |
| `pillar` | text | For the owner, a name from `x_System/Assistant/content/pillars.md`. For a product, a theme from its content-themes file |
| `source` | source-id from _sources.json, or free text for manual captures | Origin of the idea |
| `hook` | text | The specific experience, number, or contrarian take that makes this idea worth writing |
| `status` | `inbox`, `backlog`, `next-14-days`, `drafting`, `published`, `archive` | Pipeline stage |
| `trend_post` / `source_post` | optional title, URL, or post identifier | The specific trending post, social post, article, newsletter item, or public source the idea riffs on |
| `angle_type` | the owner only | One of the 10 angle types in the idea-quality playbook |
| `idea_score` | the owner only | 0-30 score from Pain, Urgency, Authority, Novelty, Depth, Commercial Fit |
| `score_breakdown` | the owner only | Compact six-dimension score explanation |
| `quality_gate` | the owner only | `pass`, `revise`, `fail`, or `needs-review` |

For `published` status, append: `| published:YYYY-MM-DD | url:https://...`. The performance collector may add compact latest-state fields; historical measurements live in `_performance_snapshots.jsonl`.

Every publisher must record its verified live receipt through `scripts/record_publication.py`. Directly editing a status or adding only a working-document URL is not a completed publish. The recorder preserves multiple destination URLs, moves the item into `## Published`, validates the platform host, runs the content validator, and reads the saved URL back.

## Markdown Schema Discipline

Markdown remains the source of truth. Treat each idea line as a structured Markdown record, not prose.

Rules:
- One idea per checklist line. Do not wrap idea records across lines.
- Every field is pipe-delimited as `| key:value`.
- `_master.md` is canonical; mirror files and daily idea notes are views or generation artifacts only.
- `_state.json` is derived from `_master.md` and must be repairable from Markdown at any time.
- Legacy `CI-` IDs are valid, but old pillar names are not valid for new owner selection.
- Do not promote an owner idea to `backlog`, `next-14-days`, or `drafting` unless the line already passes validation.

Validation and migration are implemented by:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
python3 x_System/Skills/content/scripts/content_markdown_tools.py migrate-owner-playbook
python3 x_System/Skills/content/scripts/content_markdown_tools.py repair-integrity
python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
```

Run `validate` before and after any bulk edit, weekly maintenance pass, migration, or drafting batch.

Audit analytics coverage with:

```bash
python3 x_System/Skills/content/scripts/audit_analytics_access.py
```

This registry distinguishes publishing access from analytics access and names the
exact missing grant for every blocked system. A connected Blotato account is never
evidence that engagement metrics are readable.

### Source Artifact Preservation

When an idea is discovered from a trending article, social post, newsletter item, benchmark report, external URL, or other public source, the idea record must preserve the exact source artifact on the same checklist line.

Use these fields:
- `trend_post:{title/author/date/platform/url}` for a social or trending post being riffed on
- `source_post:{title/publication/date/url}` for an article, newsletter item, report, or source page
- `trend_metrics:{likes/reposts/comments/views/upvotes/saves/shares/source/date_checked}` when calling the artifact trending
- `story:{named actor + event}`, `trend:{broader pattern}`, and `tension:{why it matters}` when available

Do not capture a trend-derived idea into `_master.md` with only `source:industry-scan-output`, `source:url`, or a broad trend label. The source artifact must be recoverable from the idea line itself.

Only call a source "trending" when there is evidence. Preferred evidence is visible platform data: likes, reposts, comments, views, upvotes, saves, shares, rank on a public trending list, or repeated high-engagement discussion across multiple sources. If exact metrics are unavailable, label the source `relevant/current` rather than `trending` and say the engagement data could not be verified.

## Pipeline Sections in `_master.md`

```
## Inbox          <- raw captures; unprocessed
## Backlog        <- validated, not yet scheduled
## Next 14 Days   <- selected for this cycle
## Drafting       <- actively in production
## Published      <- shipped (all properties)
## Archive        <- stale, retired, or superseded
```

## Inline Operations

### `inbox`

1. Load `_master.md`, extract all ideas from `## Inbox`
2. For each inbox idea, check:
   - Does it have a `hook:`? If not, prompt for one.
   - Does it have a `property:` assigned? If `[unknown]` or missing, use registry signal-word matching to suggest a property. Ask if ambiguous.
   - Is it a near-duplicate of an existing backlog/next-14-days idea? Flag it.
   - If `property:[owner]`, does it have pillar, `angle_type`, `idea_score`, `score_breakdown`, and `quality_gate`?
   - If `property:[owner]`, is `quality_gate:pass` with `idea_score >= 24`? Only those can move to Backlog.
   - If the idea is trend/news/source-derived, does it preserve `trend_post:` or `source_post:` plus any available `story:`, `trend:`, and `tension:` fields? If not, recover the source artifact from the source note before promoting.
3. Present triage summary: N ideas reviewed, M hooks sharpened, P duplicates flagged
4. On approval, update the ideas in place.
5. Move other people's complete ideas to `## Backlog`.
6. Move the owner ideas to `## Backlog` only when `quality_gate:pass` and `idea_score >= 24`; keep `revise` and `needs-review` in Inbox; archive `fail` with a reason unless the owner overrides.
7. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state`
8. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`

### `validate`

Run:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
```

Report:
- schema errors in `_master.md`
- section/status mismatches
- duplicate IDs
- The owner ideas missing pillars, angle types, scores, or quality gates
- selected the owner ideas that do not pass the quality gate
- `_state.json` drift from the Markdown source
- enabled sources with missing freshness timestamps

Validation errors block Backlog promotion, drafting, and selection. Warnings should be handled during the next `weekly` or `migrate-owner-playbook` pass.

### `migrate-owner-playbook`

Run:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py migrate-owner-playbook
python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
```

This is an idempotent Markdown migration. It:
- checks each pillar name against `pillars.md`, and marks a name that is not there `pillar:needs-review` for a person to sort. It never guesses
- keeps the old name in `legacy_pillar:{old value}`
- adds a best-effort `angle_type` when missing
- adds `idea_score:unscored`, `score_breakdown:needs-review`, and `quality_gate:needs-review` for legacy ideas that have not been scored yet
- leaves unscored ideas out of `next-14-days` and `drafting` selection until a human or weekly maintenance pass scores them

### `repair-integrity`

Run:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py repair-integrity
python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
```

This is an idempotent Markdown repair pass. It:
- moves records into the section matching their `status:`
- demotes the owner records from `backlog`, `next-14-days`, or `drafting` to `inbox` if they do not pass the quality gate
- marks demoted records with `selection_hold:needs-scoring`
- renames duplicate IDs while preserving `legacy_duplicate_id:{old id}`
- preserves the activity log

Use this after a migration, failed manual edit, or validation run with section/status errors.

### `surface [property]`

1. Load registry.md, confirm `property` is a valid active slug (or "all")
2. Load `_master.md`, filter to `status:next-14-days` and `status:backlog` for the given property
3. If `property` is `owner`, load `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`
4. For `property:[owner]`, exclude ideas unless they have `quality_gate:pass` and `idea_score >= 24`, or an explicit `quality_exception:` reason. If an idea is otherwise attractive but unscored, keep it out of the surfaced list and return it under "Needs scoring."
5. Sort by priority: idea score first for the owner, then personal experience/real numbers, timely/news-hooked, multi-property, pillar alignment, and format diversity. Among equal-scored pass-gated ideas, prefer higher `lsd_score` (see `content/lsd/SKILL.md`); when surfacing an idea marked `lsd_verdict:obvious` that carries an `lsd_twist`, show the twist beside the original hook
6. Present top 10 as a ranked table with ID, title, hook, pillar, angle_type, idea_score, quality_gate, format, trend/source post, and suggested creation skill path
7. For each idea, populate `trend/source post` from `trend_post:`, `source_post:`, `story:`, `raw_signal:`, `source:` note/link, URL fields, or any attached trending-post metadata. If no specific external/trending post is attached, write `none`. Do not hide this context in prose or omit the column.

### `move [id] [status]`

1. Find the idea in `_master.md` by ID
2. Validate new status is one of: `inbox`, `backlog`, `next-14-days`, `drafting`, `published`, `archive`
3. If moving a `property:[owner]` idea to `next-14-days` or `drafting`, require `quality_gate:pass`, numeric `idea_score >= 24`, pillar, and `angle_type`; otherwise stop and run scoring first.
4. Move the line to the correct section header
5. Update `status:` tag inline
6. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state`
7. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`
8. Post Discord `#content` notification:
   - `next-14-days`: "QUEUED: {title} -- selected for next 14 days"
   - `drafting`: "DRAFTING: {title}"
   - `archive`: "ARCHIVED: {title}"

### `publish [id] [url]`

1. Find the idea by ID and verify the real live destination.
2. Run `scripts/record_publication.py` with idea ID, platform, verified URL, timestamp, publisher, and account identity.
3. Read back the Published record and confirm the exact URL is present.
5. Post Discord `#content`: "PUBLISHED: {title} -- {url}"
6. Trigger repurpose prompt: "Generate 2-3 derivative ideas for other formats?"
7. Performance tracking is automatic through the daily LaunchAgent. A manual measurement can be run with `performance collect`.

**IMPORTANT:** Any skill or workflow that marks an idea as published (creation sub-skills, cross-post workflows, manual publishes) MUST also move the line to `## Published`. Marking `status:published` without moving to the Published section creates a data integrity bug where automated systems report stale publishing gaps.

**Post-publish verification (mandatory):** After publishing to any platform, verify the content is actually live and rendering correctly. Platform-specific verification rules live in the creation sub-skills. Key gotchas:
- **X/Twitter threads:** Logged-out browser views only show tweet 1. Thread replies (tweets 2-N) are hidden behind login. Use `blotato_get_post_status` and the reply count as the authoritative check, not the logged-out page.
- **LinkedIn:** the owner's personal posts are text only: verify the full text is live and no image is attached. On company pages, verify the image loaded. Check via logged-out public URL.
- **WordPress (YourCompany blog):** Load the live URL in Playwright, verify hero image renders, categories are correct, and content is not "Uncategorized."
- **Astro sites (owner-blog):** Verify the build succeeded, the post appears at the expected URL, and the featured image loads.

### `repurpose [id]`

1. Read the published idea's title, hook, pillar, and property
2. Generate 2-3 derivative ideas for other channels (e.g., LinkedIn post as X thread, carousel, short video script)
3. Each derivative gets a new `IDEA-` ID, `source:{original-id}` tag, and same `property:` and `pillar:`
4. Present for approval, then write to `## Inbox` on approval

### `status`

Read `_master.md` and `_state.json`, then run the validator. Output:

```
Content System Status ({date})

Ideas by property:
  owner: {inbox} inbox | {backlog} backlog | {next-14} next-14-days | {drafting} drafting
  company: {inbox} inbox | ...
  (one row per active property in registry.md)

Published last 30 days: {N} (across all properties)
Last mine run: {timestamp} from {sources}
Last weekly maintenance: {timestamp}
Mining freshness: {source-id}: {hours} ago ...
Validation: {error_count} errors, {warning_count} warnings
```

## Discord Notifications

All pipeline-stage transitions post to the owner's channel via `send_message.py`.

```bash
python3 x_System/Scripts/notify.py \
  --channel-id content \
  --message "MESSAGE_HERE"
```

## State Updates

After any write operation, update `_state.json`:
- `last_updated`: current timestamp
- Recalculate `total_ideas`, `ideas_by_property`, `ideas_by_status`

Preferred command:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
```

## Rules

- NEVER hardcode property slugs. Always read from `registry.md`.
- NEVER hardcode source IDs. Always read from `_sources.json`.
- NEVER hardcode content types or channels. Always read from `content-types.md` and `channels.md`.
- `_master.md` is the single source of truth. All other idea files are views or mirrors.
- Migrated legacy CI- IDs are valid. Do not rename them.
- Every idea must have a hook before moving from inbox to backlog.
- Multi-property ideas ([company,owner]) are higher leverage. Bias toward them in surface and weekly.
- Run `validate` before selecting ideas for drafting and after every bulk write.
- Do not manually edit `_state.json` except through a state reconciliation pass derived from `_master.md`.
- Once a product leaves stealth, its ideas may be surfaced, selected, drafted and scheduled for every destination, social included, and ideas tagged `stealth_hold:<product>` are released. Publishing gates still apply: nothing posts under the owner's name without their approval of the exact post.

## Product launch release

Once YourProduct is publicly launched, name it on every surface: AEO and SEO pages, organic social, blog posts, press, video, email, decks and talks.

- Ideas tagged `stealth_hold:<product>` are released for every destination once launched.
- Existing approved paid ad campaigns stay cleared. Agents still may not raise ad budgets.
- Never invent a YourProduct feature, number, customer or price. Beyond factual accuracy, evaluate marketing copy on clarity and conversion performance.

Canonical claims source: `Efforts/YourProduct/Handbook/What We Can and Cannot Claim.md`.

## Idea Presentation Rule

Before suggesting or drafting a post, read the last 5 live posts on that platform through Blotato. Vault drafts do not show what was published.

Whenever presenting, listing, ranking, surfacing, or generating content ideas for the owner, include a visible `trend/source post` field for every idea. If the idea is attached to a particular trending post, social post, newsletter item, article, or public source, show the title/handle/date/URL or the best available identifier directly in the table or bullet. Use `none` only when there is no specific external post or trend artifact attached.

If the owner explicitly asks for a trending post, trending article, or related trending sources, you must prove the trend claim in the response itself. Include the observable metrics you used, such as likes, reposts, comments, views, upvotes, shares, rank, and the date checked. If you cannot provide that data, do not call it trending.

For trend-derived ideas, do not present only the abstract idea. Show both:
- the content idea/hook the owner would write
- the original post or story being riffed on
- the trend evidence: likes, reposts, comments, views, upvotes, rank, or other observable data
- why it was selected as trend evidence

If the evidence is only topical relevance, recency, or search-result appearance, do not present it as trending. Present it as `related source, not verified trending`.

## Integrity Gates

Four mandatory checks that prevent bad ideas from surfacing. Run these during `surface`, `inbox` triage, and `weekly` maintenance.

### 0. The owner Idea Quality Gate

For `property:[owner]`, load `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` and enforce the full playbook:

- Idea must map to one of the owner's pillars defined in your idea-quality playbook.
- Idea must include one `angle_type` from the 10-angle matrix.
- Idea must have an `idea_score` from 0-30 using Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
- Ideas scoring 24+ get `quality_gate:pass`.
- Ideas scoring 20-23 get `quality_gate:revise` and must stay in Inbox until sharpened.
- Ideas scoring below 20 get `quality_gate:fail` and should be archived unless the owner overrides.
- Ideas with `quality_gate:needs-review` must not surface or move to `next-14-days`.

The gate question is:

> Why is this idea worth attention now, from the owner specifically?

If the idea cannot answer that, do not surface it.

### 1. Dedup against published content

Before surfacing any idea, check if the same topic has already been published. Search:
- The `## Published` section in `_master.md` for matching titles or hooks
- Recent LinkedIn posts (search the owner's LinkedIn activity via vault or Blotato)
- Recent blog posts (`Efforts/Work/Create/blog/` and `src/content/blog/` in owner-blog)
- Any idea with `status:published` or `[x]` checkbox

If a backlog idea matches a published piece on the same core argument, move it to `## Archive` with `note:Already published as [title/URL]`. Do not surface it.

### 2. Source verification gate

Every idea based on a business event (deal, metric, customer, proposal) must have its source verified before surfacing. Check:
- Was this a real event or a test/demo/internal exercise?
- Is the deal/metric still current, or has it changed since capture?
- Is the customer/company name publishable (not under NDA, not a test account)?

Tag unverified ideas with `verified:false`. Never surface an unverified idea. During `inbox` triage, verify each business-event idea and tag `verified:true` or archive with `note:Source was test/internal/stale`.

Ideas from external sources (news articles, web research, conference observations) do not need verification. Only ideas sourced from internal business events (deals, metrics, customer interactions, proposals) need it.

### 3. Staleness check

Ideas older than 60 days in backlog without being selected for next-14-days are candidates for archive. During `weekly` maintenance, flag any idea older than 60 days and ask: is the hook still timely? If the hook depends on a specific event or metric that is no longer current, archive it.

## Personal Brand Integration

When `personal/content-ideas/SKILL.md` is invoked, it delegates here with a `property:[owner]` filter. The user experience is identical; the storage backend is now `_master.md`.

## SEO Content Ideas Integration

`marketing/seo/content-ideas/SKILL.md` remains a separate research-driven discovery tool (Ahrefs-based). When it produces ideas, they should be captured via `/content capture` or added to `## Inbox` in `_master.md` with `source:seo-content-ideas`.

## Creation Routing

When an idea moves to `drafting`, route to the appropriate creation skill based on `type:` and `format:`:

| type | format | Creation skill |
|------|--------|----------------|
| written | linkedin | `marketing/create/linkedin/SKILL.md` |
| image | artifact-post | `marketing/create/linkedin/SKILL.md` template A, with `marketing/create/reference/artifact-post.md` (sharing check first; drafts only until the owner approves the image for that post) |
| written | blog | `marketing/create/blog/SKILL.md` |
| written | tweet | `marketing/create/tweet/SKILL.md` |
| written | thread | `marketing/create/twitter-thread/SKILL.md` |
| video | youtube | `marketing/create/video/planning/youtube-script/SKILL.md` |
| video | tiktok | `marketing/create/tiktok/SKILL.md` |
| video | reel | `marketing/create/video/formats/editing-router/reels/SKILL.md` |

For new formats not yet in this table, check `marketing/reference/channels.md` and `marketing/reference/content-types.md`.

## Related

- `content/capture/SKILL.md` -- all capture modes
- `content/mine/SKILL.md` -- automated extraction
- `content/lsd/SKILL.md` -- Lateral Synaptic Drift collision/inversion layer (GBrain-inspired)
- `content/organize/SKILL.md` -- weekly maintenance
- `personal/content-ideas/SKILL.md` -- thin wrapper for property:owner
- `marketing/seo/content-ideas/SKILL.md` -- SEO research engine (separate, feeds this system)
- `marketing/SKILL.md` -- parent marketing orchestrator

[[Work]]
