---
name: content-ideas
description: Personal brand content idea system manager. Use when the owner says "content idea", "add this to content ideas", "log this idea", "mark as published", "list content ideas", "generate ideas", or asks to organize, track, catalog, and maintain personal-brand content ideas and publishing status.
argument-hint: add "[idea]" | move [id] [status] | publish [id] [url] | weekly | generate [N]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 3.2
last_updated: 2026-09-24
exportable: true
---

# Skill: Content Ideas System (Personal Brand)

**This skill is a property:owner filtered view of the universal content system.**

All reads and writes now go to `x_System/Assistant/content/_master.md` (filtered to `property:[owner]`).
The universal skill is `x_System/Skills/content/SKILL.md`.

The user experience is identical. Legacy CI- IDs continue to work. All triggers below still fire as before.

Canonical files:
- **Source of truth**: `x_System/Assistant/content/_master.md` (filter property:[owner])
- **Reference view**: `Efforts/Personal/Brand/Content Ideas - Master.md` (now a mirror; see migration note there)
- `Efforts/Personal/Brand/Personal Brand Content System - Strategy.md`
- **Idea quality playbook**: `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`
- **Measured outcomes**: `x_System/Assistant/content/_performance_summary.md`. Use only supported within-platform patterns; unavailable data is not negative performance.
- **Machine-readable guidance**: `x_System/Assistant/content/_performance_guidance.json`. Apply only active guidance matching the destination platform and format. Record `learning_applied:<id>` on selections, or `learning_applied:none-insufficient-evidence`.

## Triggers

Run this skill when the user says any of:
- "content idea"
- "add this to content ideas"
- "log this idea"
- "track this for personal brand"
- "mark this as published"
- "move this to backlog / drafting / published"
- "extract ideas from [note]"
- "mine this note for content"
- "repurpose this post"
- "generate ideas" / "list ideas" / "come up with ideas"
- "run weekly maintenance" / "triage ideas"

## Operations

### 1) Add idea

Input:
- raw idea text
- optional channel/format/pillar/source

Action:
- delegate to `content/capture/SKILL.md` with `property:[owner]` filter
- write to `## Inbox` in `x_System/Assistant/content/_master.md`
- assign next ID in format `CI-YYYY-MM-DD-##` (legacy) or `IDEA-YYYY-MM-DD-###` (new)
- default status: `inbox`

### 1b) Sharpen on capture

Every idea must have a **hook angle**, not just a topic. When an idea lands without one, prompt for it.

- **Too wide:** "Why communication matters in logistics"
- **An angle:** "Nobody was angry that the truck was late. They were angry that they found out from their own customer."

If the user provides a topic without an angle, ask: "What's the specific experience, number, or contrarian take that makes this yours?" Append the sharpened angle to the idea entry.

### 1c) Apply the owner idea-quality playbook

Every `property:[owner]` idea must also use the full idea-quality playbook:

1. Load `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`.
2. Map the idea to one of the owner's pillars, read from `x_System/Assistant/content/pillars.md`. If the file holds none, help the owner choose them first.
3. Assign one `angle_type` from the approved 10-angle matrix.
4. Score 1-5 on Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
5. Add `idea_score`, `score_breakdown`, and `quality_gate`.
6. Do not move the idea beyond Inbox unless `quality_gate:pass` and `idea_score >= 24`, unless the owner explicitly adds `quality_exception:{reason}`.

### 2) Move idea

Input:
- idea ID
- target status: `inbox`, `backlog`, `next-14-days`, `drafting`, `published`, `archive`

Action:
- move line item to matching section in the master file
- keep the original ID

Drafting handoff:
- When moving a `property:[owner]` idea into `drafting` for a LinkedIn or X post, the resulting draft must follow `x_System/Skills/personal/personal-brand/SKILL.md` and its mandatory Social Image Gate.
- Do not create or accept a social draft that uses `image-format: none` or `images: none` unless the owner explicitly requested `text-only`, `no image`, or `copy only`.

### 3) Mark published

Input:
- idea ID
- publish date
- platform URL
- optional performance note

Action:
- move item to `## Published`
- append URL and date
- include one-line outcome note if provided

### 4) Weekly maintenance

Action:
- review `Inbox` and `Backlog`
- ensure no duplicates
- ensure each idea has pillar, channel, format, source, status
- pick up to 5 items into `Next-14-Days`
- flag stale items to `Archive`

**Prioritization criteria** (bias in this order):
1. Ideas with `quality_gate:pass` and `idea_score >= 24`
2. Ideas that strengthen one of the owner's pillar arguments
3. Ideas with a specific first-person experience or real number
4. Ideas that are timely (news hook, trending topic, recent event)
5. Ideas with a sharp `angle_type`, especially contrarian, enemy, warning, personal-scar, or operational-detail
6. A maximum three-point boost from matching active guidance, calculated with `content/scripts/rank_with_guidance.py`. Guidance never overrides the quality gate.

**Staleness threshold:**
- 30 days in `inbox` without triage = archive candidate
- 60 days in `backlog` without selection = archive candidate
- When archiving, add a one-line reason (e.g., "stale - no longer timely")

## Format Contract

Each idea entry must follow:

`- [ ] CI-YYYY-MM-DD-## | <idea title> | property:[owner] | type:written | pillar:<a name from pillars.md> | channel:<channel> | format:<format> | source:[[note]] | hook:<specific hook> | angle_type:<angle> | idea_score:<0-30> | score_breakdown:Pain<n>/Urgency<n>/Authority<n>/Novelty<n>/Depth<n>/Fit<n> | quality_gate:<pass|revise|fail|needs-review> | status:<pipeline>`

For source-derived ideas, append source artifact metadata on the same line:

`| trend_post:<title/author/date/platform/url> | story:<named actor + event> | trend:<broader pattern> | tension:<why it matters>`

or:

`| source_post:<title/publication/date/url> | story:<named actor + event> | trend:<broader pattern> | tension:<why it matters>`

Never store a trend-based idea with only `source:industry-scan-output`, `source:url`, or a generic source label. The exact article/post/report must travel with the content idea.

For `Published`, append:

`| published:YYYY-MM-DD | url:<https://...> | note:<short outcome>`

### 5) Extract ideas from note

Input:
- a vault note path (voice transcript, meeting notes, daily log, call prep, etc.)

Action:
- Read the note
- Scan for content angles: lessons learned, surprising insights, real numbers, customer quotes, contrarian takes, decisions made
- Present candidate ideas with suggested hook angles
- On approval, write each to `## Inbox` via operation 1 + 1b

### 6) Generate ideas from recent context

Input:
- N = number of ideas to generate (default: 10)
- optional topic filter

Action:
1. Read the last 3-5 daily logs (`x_System/Assistant/daily/`)
2. Read the last 2-3 daily briefs (`Inbox/Daily Briefs/`)
3. Scan for content-worthy signals: specific numbers, decisions made, lessons learned, customer wins/losses, surprising observations, contrarian takes, systems built/broken, personal stories
4. Cross-reference existing ideas in `Content Ideas - Master.md` to avoid duplicates
5. Generate N ideas, each with a hook angle (not just a topic)
6. Apply the idea-quality playbook to each idea
7. Present ideas in a numbered table with: idea title, pillar, angle_type, idea_score, quality_gate, channel, format, and trend/source post
   - If an idea is attached to a particular trending post, social post, newsletter item, article, or public source, show the post title/handle/date/URL or best available identifier directly in the table.
   - Populate this from `trend_post:`, `source_post:`, `story:`, `raw_signal:`, `source:`, URL fields, or source note context.
   - Use `none` only when there is no specific external/trending post attached.
8. On approval, write to `## Inbox` via operation 1 + 1b + 1c
   - If the approved idea came from a trending article, public post, newsletter, report, or external source, write the `trend_post:` or `source_post:` metadata into `_master.md` on the same idea line.
   - Do not rely on the daily idea note as the only place where the source artifact exists.
9. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state`
10. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`

**Idea quality bar:**
- Every idea must answer: "Why is this idea worth attention now, from the owner specifically?"
- Must fit the content wedge from the playbook
- Must map to one of the owner's pillars or have an explicit exception
- Must have a specific first-person experience, real number, enemy, reveal, trend, story, or contrarian angle
- Must NOT be a generic topic that any founder could write about
- Prefer character + action + context pattern (e.g., "I did X and Y happened" not "Why X matters")
- Only `quality_gate:pass` ideas with `idea_score >= 24` should be promoted beyond Inbox

**Deduplication rule:** Before adding, check all existing ideas (inbox, backlog, next-14-days) for overlapping topics. If the new idea is a stronger angle on an existing topic, note which idea it supersedes. If it's weaker, skip it.

### 7) Clean-up after new ideas

Run this after a scheduled job added ideas. It prevents inbox bloat from daily auto-generation.

Action:
1. When new ideas are in the Inbox, immediately scan for duplicates against existing ideas
2. Archive any new idea that substantially overlaps an existing idea (append reason: "duplicate: overlaps CI-YYYY-MM-DD-##")
3. If a new idea has a stronger hook than an existing duplicate, replace the existing idea's title with the stronger hook and archive the new one
4. Apply the idea-quality playbook to each new owner idea. Keep `quality_gate:pass` ideas, leave `quality_gate:revise` ideas in Inbox, and archive `quality_gate:fail` ideas with reason `idea-quality-fail`.
5. Log the curation result in the Activity Log: "[CURATE] Deduplicated N of M new ideas; quality gates: P pass / R revise / F fail"

**Who calls it:** the job that writes the ideas, such as content idea generation. This skill owns the check for duplicates.

### 8) Repurpose after publish

Input:
- idea ID that was just published
- platform it was published on

Action:
- Read the published idea's title, angle, and pillar
- Generate 2-3 derivative ideas for other channels (e.g., LinkedIn post > X thread, carousel, short video script)
- Each derivative links back to the original ID as `source:CI-YYYY-MM-DD-##`
- Write derivatives to `## Inbox`

## Guardrails

- Do not create a second personal-brand idea file.
- Do not store new personal-brand ideas in `Calendar/Past Years/`.
- Keep `x_System/Assistant/content/_master.md` as the single source of truth.
- Treat `Efforts/Personal/Brand/Content Ideas - Master.md` as a legacy mirror/reference view only.
- Treat `Efforts/Personal/Brand/Content Ideas/Content Ideas YYYY-MM-DD.md` as generation output, not pipeline state.
- Run the content Markdown validator before selection and after bulk edits.
- If idea appears in another note, keep that note and add it as `source:[[...]]`.

## Discord #content Channel

All content pipeline activity posts to the owner's channel. When this skill moves ideas between pipeline stages, post an update:
- Moving to `next-14-days`: `📋 QUEUED: [idea title], selected for next 14 days`
- Moving to `drafting`: `📝 DRAFTING: [idea title], draft in progress`
- Moving to `published`: `✅ PUBLISHED: [idea title], [URL]`
- Weekly maintenance: `🔧 WEEKLY MAINTENANCE: [summary of changes]`

## Integration

- `personal/personal-brand`: use this skill for ideation capture and weekly catalog hygiene.
- `personal/daily-content-written`: daily content production orchestrator that reads pipeline state, selects ideas for drafting, and updates to published after posting.
- `comms/capture`: content-idea phrases route here.
- `marketing` and `marketing/create/*`: when output is for the owner personal brand, add/update idea entries here.
- `vault-ace/weekly-review`: weekly content-system checkpoint updates this file from Inbox captures.

[[Work]]
