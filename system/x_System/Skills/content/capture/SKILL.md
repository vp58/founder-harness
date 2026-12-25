---
name: content-capture
description: Universal content idea capture. Handles all input modes (text, voice note, task file, screenshot, URL, batch). Assigns property from registry, requires hook angle, writes to _master.md inbox.
argument-hint: "[idea text]" | --voice [path] | --task [path] | --screenshot [path|latest] | --url [url] | --from [vault note path]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
version: 1.0
last_updated: 2026-04-05
exportable: true
---

# Sub-skill: Content Capture

Handles all idea capture modes. Entry point for both manual and automated idea ingestion. Every captured idea must have a property assignment and a hook angle before being written to `_master.md`.

## Before Running

Load:
- `x_System/Skills/marketing/reference/registry.md` -- active product slugs
- `x_System/Skills/marketing/reference/content-types.md` -- valid type/format tags
- `x_System/Skills/marketing/reference/channels.md` -- valid channel tags
- `x_System/Assistant/content/_master.md` -- to check existing ideas for dedup
- If the idea is or may be `property:[owner]`: `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`

Read: `x_System/Assistant/content/_state.json`

Swipe file: every ad, video, post or campaign the owner flags as a good example goes in the one unified swipe file, [[Marketing Swipe File]] (`Atlas/Reference/Marketing Swipe File.md`), under its section (YourCompany, YourProduct or General) with the next entry number. Tag every entry with a `**Tags:**` line of nested tags (`#swipe/for/`, `/format/`, `/channel/`, `/technique/`, `/goal/`, `/source/`, at least one per facet, reuse existing values) and add its row to the file's Index table. Never start a new swipe file in a skill folder, effort folder, Drive or Doc. Capture the content idea here as usual and add the example itself to the swipe file.

## Input Modes

Detect the input mode from arguments:

| Mode | Argument pattern | Signal |
|------|-----------------|--------|
| Text | Quoted string or plain text | Direct idea input |
| Voice note | `--voice [path]` or path ends in `.md` and "Voice Note" in filename | Vault voice transcript |
| Task file | `--task [path]` or path is in `Efforts/Tasks/` | Task note with content signals |
| Screenshot | `--screenshot [path]` or `--screenshot latest` | Image file |
| URL | `--url [url]` or arg starts with `https://` | External page |
| Batch | `--from [vault note path]` | Extract multiple ideas from any note |
| Unstructured | No flag, ambiguous | Run property and mode detection, then ask |

## Capture Workflow

### Step 1: Extract Content

**Text mode**: The input IS the idea. If the text includes or refers to a specific article, post, newsletter item, report, or URL, preserve that artifact as `source_post:{title/url}` or `trend_post:{title/url}` before proceeding to Step 2.

**Voice note mode**:
1. Read the vault note at the path
2. Scan for content signals: decisions made, surprising insights, real numbers, contrarian observations, customer quotes, specific events
3. Extract 1-5 candidate ideas. Present list for user selection (or auto-capture all in automation context).
4. Each candidate becomes a separate idea through the rest of the workflow.

**Task file mode**:
1. Read the task file
2. Identify the core challenge, action, or outcome being addressed
3. Extract content angle: "what's the insight here that others could learn from?"
4. Proceed with extracted angle.

**Screenshot mode**:
1. If `--screenshot latest`, find the most recent file in `x_System/Screenshots/` sorted by mtime
2. Read the image using the Read tool
3. Extract the content signal: what is the visual showing, what's the insight or noteworthy observation?
4. Proceed with extracted angle.

**URL mode**:
1. Fetch the URL using WebFetch
2. Extract the core idea, data point, or insight that's content-worthy
3. Frame as "what would the owner say about this that's non-obvious?"
4. Preserve the exact URL and page/post title as `source_post:{title/url}` or `trend_post:{title/url}` when the URL is a trending post, social post, article, newsletter item, report, or public source. This metadata must be appended to the `_master.md` idea line, not only mentioned in conversation.
5. If calling the source trending, capture `trend_metrics:{likes/reposts/comments/views/upvotes/shares/rank/date_checked}` or equivalent visible evidence. If the metrics are unavailable, label it as a related/current source rather than a trending source.
6. Proceed.

**Batch mode**:
1. Read the vault note at the path
2. Scan the full content for content-worthy signals
3. Generate 3-10 candidate ideas with hook angles
4. Present table for approval (or auto-capture all in automation context). Include `trend/source post` for each candidate, using the specific post/article/story if attached, or `none` if not. For anything labeled trending, include visible trend evidence such as likes, reposts, comments, views, upvotes, shares, rank, or the reason metrics could not be verified.
5. Each approved idea goes through Steps 2-5 independently

### Step 2: Detect Property

For each candidate idea, identify which property (product) it belongs to.

1. Load all active products from `registry.md`
2. For each product, load `{reference_path}/{slug}-facts.md` (and `{reference_path}/{slug}-positioning.md` only if it exists; positioning is optional and its absence is not a gap)
3. Run signal-word matching: does the idea mention the product name, core features, target audience, or use cases?
4. Scoring:
   - Strong match (product explicitly named): assign that property
   - Multiple matches: assign multi-property `[slug1,slug2]`
   - No match, personal story/experience: assign `[owner]`
   - Ambiguous: ask the user

**Never default silently.** Either auto-assign with confidence or ask.

### Step 3: Require Hook Angle

Every idea needs a hook, not just a topic.

**Weak (topic only)**: "Why compliance automation matters for healthcare"
**Strong (hook)**: "A hospital cut their audit prep from 3 weeks to 2 days with one workflow change, and their CISO didn't know it was possible"

If the captured idea has no specific hook:
- In manual capture: ask "What's the specific experience, number, or contrarian take that makes this yours?"
- In automation context (morning pulse, nightly): generate a suggested hook based on available context and append it as `hook:suggested - {hook text}`. The `suggested` prefix marks it for sharpening during inbox triage.

### Step 4: Classify

Determine:
- `type`: `written`, `video`, `audio`, `image`, `other` -- infer from the idea's nature
- `format`: infer from type and channel fit (a personal story is usually `linkedin` `text post`, data-rich insight could be `carousel` or `thread`)
- `channel`: infer from format
- `pillar`: match to the product's active content pillars (from `{reference_path}/{slug}-content-themes.md` if it exists, else leave blank)

In automation context, auto-classify and note confidence: `format:linkedin (suggested)`.

#### The owner personal-brand classification

If `property:[owner]` is assigned or included:

1. Load `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`.
2. Map the idea to one of the pillars in `x_System/Assistant/content/pillars.md`. If the file holds none, help the owner choose them first.
3. Assign one `angle_type`:
   - `contrarian`
   - `mistake`
   - `framework`
   - `before-after`
   - `warning`
   - `prediction`
   - `teardown`
   - `personal-scar`
   - `operational-detail`
   - `enemy`
4. Score the idea 1-5 on Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
5. Set:
   - `idea_score:{sum}`
   - `score_breakdown:Pain{n}/Urgency{n}/Authority{n}/Novelty{n}/Depth{n}/Fit{n}`
   - `quality_gate:pass` for 24+
   - `quality_gate:revise` for 20-23
   - `quality_gate:fail` below 20

Manual capture rule: if an owner idea cannot be mapped to one of the owner's pillars or lacks a specific hook/story/number/enemy/reveal, ask for sharpening instead of writing a weak idea.

Automation rule: if the idea cannot be confidently scored, write `idea_score:unscored | quality_gate:needs-review`, but do not let downstream automation promote it to `next-14-days`.

### Step 5: Dedup Check

Before writing, search `_master.md` for overlapping ideas:
- Lex search via qmd: `query [{type:'lex', query: '{first 5 words of title}'}]`
- If a near-match exists, flag: "Near-duplicate found: {ID} -- {title}. Still capture? (y/n)"
- In automation context: capture anyway but add `| note:near-duplicate:{id}` for triage review

### Step 6: Generate ID and Write

1. Determine next available ID: `IDEA-{YYYY}-{MM}-{DD}-{###}` where `###` is the next sequential number for today
   - Scan `_master.md` for existing `IDEA-{today}` IDs to find the highest number, then increment
2. Construct the full idea line:
   ```
   - [ ] IDEA-{date}-{###} | {title} | property:[{slug}] | type:{type} | format:{format} | channel:{channel} | pillar:{pillar} | source:{source-id} | hook:{hook} | status:inbox
   ```
   For `property:[owner]`, append:
   ```
   | angle_type:{angle_type} | idea_score:{score} | score_breakdown:Pain{n}/Urgency{n}/Authority{n}/Novelty{n}/Depth{n}/Fit{n} | quality_gate:{pass|revise|fail|needs-review}
   ```
   If the idea is attached to a specific trending post, social post, article, newsletter item, report, or public source, append one of:
   ```
   | trend_post:{title/author/date/url}
   | source_post:{title/publication/date/url}
   ```
3. Append to `## Inbox` section in `_master.md`
4. Update `_state.json`: increment `total_ideas`, update `ideas_by_property` and `ideas_by_status` counts

### Step 7: Confirm

In manual context: confirm with the user: "Captured: {ID} -- {title} [property:{slug}]"

In automation context: log capture to Discord `#content` as part of the batch mining summary (do not post per-idea noise).

## Source ID for Manual Captures

Use `source:manual` for direct user input. Use `source:voice-note` for voice note captures. Use `source:screenshot` for screenshot captures. Use `source:url` for URL captures. These are distinct from the automated source IDs in `_sources.json`.

## Legacy CI- IDs

Existing ideas with `CI-YYYY-MM-DD-##` IDs are valid. When adding derivatives or follow-ups to legacy ideas, use the new `IDEA-` format. Never rename existing CI- IDs.

## Related

- Parent router: `content/SKILL.md`
- `content/mine/SKILL.md` -- automated capture from configured sources
- `personal/content-ideas/SKILL.md` -- delegates here with property:owner filter

[[Work]]
