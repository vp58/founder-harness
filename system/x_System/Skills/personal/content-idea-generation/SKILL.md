---
name: content-idea-generation
description: Generates daily content ideas by mining activity logs, vault notes, conversations, calls, current events, and trending topics. Writes a daily idea note as a research artifact; approved ideas are captured into the universal Markdown pipeline at x_System/Assistant/content/_master.md.
argument-hint: "[count]", "[pillar]", "[topic focus]"
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
deps: [personal/content-ideas, personal/personal-brand, vault-ace, slack-api, teams-api]
version: 2.6
last_updated: 2026-12-10
exportable: true
---

# Skill: Content Idea Generation

Generates fresh content ideas by mining the owner's actual activity, conversations, vault notes, and external signals. Output is a ranked idea note in `Efforts/Personal/Brand/Content Ideas/`; approved ideas are captured into `x_System/Assistant/content/_master.md`.

One file per day is kept for review and audit. The pipeline itself lives in `_master.md`, which remains the canonical Markdown source of truth.

This is distinct from `personal/content-ideas` (which manages the pipeline) and `personal/personal-brand` (which handles strategy and publishing). This skill is the idea engine.

## Dependencies

- `x_System/Skills/personal/content-ideas/SKILL.md` - pipeline management
- `x_System/Skills/personal/personal-brand/SKILL.md` - content pillars and platform strategy
- `x_System/Skills/vault-ace/SKILL.md` - vault conventions
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` - mandatory idea-quality system
- `x_System/Assistant/content/_master.md` - canonical Markdown pipeline
- `Efforts/Personal/Brand/Content Ideas/` - daily idea notes folder and generation archive
- `Efforts/Personal/Brand/Personal Brand Content System - Strategy.md` - pillars and operating model
- `Atlas/Reference/Writing as Owner.md` - voice (for validating idea tone)

## Trigger

- `/personal/content-idea-generation` (direct invocation)
- Called by morning pulse orchestrator
- "Generate content ideas", "what should I post about today"

## Inputs

- `$COUNT` (default: 10) - number of ideas to generate
- `$PILLAR` (optional) - focus on a specific content pillar
- `$TOPIC` (optional) - seed topic or theme to riff on

## Workflow

### Step 1: LOAD CONTEXT

Load in parallel:

1. **Idea quality playbook** from `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`
2. **The owner's pillars** from `x_System/Assistant/content/pillars.md`
3. **Existing ideas** from `x_System/Assistant/content/_master.md` plus `Efforts/Personal/Brand/Content Ideas/` - scan the universal master first, then daily idea files to avoid duplicate generation artifacts
4. **Voice reference** from `Atlas/Reference/Writing as Owner.md`
5. **Published performance feedback** from `x_System/Assistant/content/_performance_summary.md`. If the file is absent or reports insufficient samples, record that limitation and continue without inventing a performance preference.
6. **Published and drafted content surfaces** - scan these before ranking ideas so already-used material is excluded:
   - `Efforts/Work/Create/linkedin/`
   - `Efforts/Work/Create/tweet/`
   - `Efforts/Work/Create/twitter-thread/`
   - `Efforts/Work/Create/x-article/`
   - `Efforts/Work/Create/blog/`
   - `Efforts/Work/LinkedIn*.md`
   - `Efforts/Work/Blog*.md`
   - `Efforts/Personal/Brand/Social Media/`
   - `Efforts/Personal/Brand/owner-blog*.md`
   - `Efforts/Personal/Brand/*Publishing Slate*.md`
   - Any other file with `status: published`, `published:`, `published-url:`, `platform: LinkedIn`, `platform: X`, `platform: owner-blog`, or `type: blog`

The idea quality playbook is mandatory. If it cannot be loaded, stop and report the missing file instead of generating ideas with the old rubric.

### Step 2: MINE INTERNAL SOURCES

Scan these vault sources for raw material. Each source is a potential content angle. The goal is maximum context: cast the widest net across the vault and connected systems, then filter down to the best ideas.

#### Recent activity (time-windowed scans)

**2a. Recent activity logs** (last 3 days)
- Read `x_System/Assistant/daily/YYYY-MM-DD.md` for the last 3 days
- Extract: tools built, problems solved, workflows automated, decisions made, interesting conversations
- These are the highest-value ideas because they come from real work, not hypotheticals

**2b. Recent vault changes** (last 7 days)
- `Glob` for recently modified files across `Efforts/`, `Atlas/`, `Inbox/`
- Look for: new meeting notes, new company/person profiles, new tasks, strategy docs updated
- Each new artifact is a potential "here's what I learned" or "here's how I did it" post

**2c. Call recordings and meeting notes** (last 7 days)
- Grep `Efforts/Work/Meetings & Sessions/` for recent entries
- Check recent Wispr Flow background meeting notes: `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py list --days 7 --json` (and `notes` for scratchpad notes; plus `wispr-flow` MCP)
- Extract: interesting questions from prospects, customer challenges, industry insights, surprising reactions
- Customer conversations are gold for "the market is telling us X" posts

**2d. Triage artifacts** (last 3 days)
- Read recent daily briefs from `Inbox/Daily Briefs/`
- Extract: interesting emails, newsletter insights, industry news that landed in inbox
- What the owner is consuming signals what their audience cares about

**2e. Voice notes and captures**
- Search the owner's configured calendar or transcript archive for recent voice notes, if available.
- If the owner uses Just Press Record (JPR), read recent voice notes with: `python3 x_System/Skills/utilities/call-recordings/scripts/jpr_recordings.py peek` (no-mark dry run, so content mining does not consume Morning Pulse's task-pickup watermark)
- These often contain raw, unpolished ideas that are perfect for authentic content

**2f. Inbox raw captures** (last 7 days)
- Scan `Inbox/` for unprocessed notes dropped in the last 7 days
- Look for: voice memos, idea fragments, story drafts, article saves, screenshots with annotations, quick captures
- These are the freshest signal - things the owner thought were worth capturing but hasn't filed yet
- When called from morning pulse: also consume the triage preview output (Step 5) for email, Slack, and Microsoft Teams content signals: interesting threads, customer questions, and industry discussions landing in workplace channels or chats.

#### Connected systems (API-based scans)

**2g. Workplace communications: Slack + Microsoft Teams** (last 3 days)
- Search Slack and Microsoft Teams for interesting threads, chats, customer discussions, team debates, product feedback, shared links, and industry chatter. Load `utilities/api/slack-api/SKILL.md` and `utilities/api/teams-api/SKILL.md`; for Teams use the verified YourCompany tenant and resolve joined teams/channels live.
- Use the same three-day cutoff for both connectors. Focus on customer-facing, product/engineering, sales, leadership, and industry-news surfaces, plus relevant Teams chats.
- Extract surprising customer quotes, internal debates worth sharing publicly (anonymized), product insights, team wins, and operational lessons.
- Deduplicate the same event or link when cross-posted. Preserve both source references on the retained idea.
- Record connector coverage independently as `Slack=ok|empty|blocked` and `Teams=ok|empty|blocked`. One connector failing does not discard results from the other.
- Workplace communications are where the unfiltered reality of running a company shows up. These make the most authentic "here's what actually happens" posts.

**2h. Calendar and travel** (last 7 days + next 3 days)
- Pull recent and upcoming events from all three calendars via Google Calendar API skill: personal calendar, work calendar, and shared travel calendar
- Recent events (last 7 days): extract meeting topics, who the owner met with, themes across multiple meetings, patterns in what's being discussed
- Upcoming events (next 3 days): identify topics the owner is about to dive into, prep-worthy themes, timely angles
- Travel context from the travel calendar: conferences, trips, city context. Travel is content. Where the owner is, who they're meeting, what events they're attending all create timely, location-specific content angles.
- Also check Gmail (every connected mailbox) for event confirmations, agendas, side event invites, and dinner RSVPs that add detail beyond what the calendar shows.
- Meetings are content triggers. A week of investor calls means "fundraising lessons" content is timely. A cluster of customer demos means "what the market is asking for" content writes itself. A conference week means every session, conversation, and side event is a potential post.

#### Deep vault sweep (all-time archives)

These sources are not time-windowed. Scan the full archives every run to surface dormant material that could be relevant today.

**2i. Ideas library** (all time)
- Scan the entire `Atlas/Ideas/` folder (business ideas, content ideas, product ideas, book ideas, podcast ideas)
- Read each idea note title and contents. Every one of these is a potential content angle, even old or "bad" ideas, because the story of why an idea was good, bad, or ahead of its time is itself content.
- Cross-reference with existing published ideas and the Content Ideas - Master.md backlog to find untapped material
- Also grep vault-wide for notes tagged or titled with: `blog post idea`, `blog story idea`, `content idea`, `business idea`, `post idea`, `story idea`, `book idea`, `podcast idea`
- Check `Atlas/R&D/` for things the owner wanted to read, watch, try, or research. Unfinished R&D items are "here's what I'm exploring" content.

**2j. Stories library** (all time)
- Scan the entire `Atlas/Stories/` folder (spanning childhood, travel, founder journey, relationships, life milestones)
- Read story titles and contents. Every story is a potential post if paired with a business lesson, life insight, or timely hook.
- Cross-reference with existing published ideas and Content Ideas - Master.md to find stories never used in content
- Prioritize stories with clear business parallels: founder origin stories, failure moments, major pivots, travel-as-a-founder narratives, relationship lessons that map to leadership

**2k. Historical idea files** (all time)
- Scan the owner's existing idea archives for material missing from the master file, including any relevant:
  - marketing or LinkedIn idea files
  - idea notes in calendar archives
  - `Calendar/Past Years/2023/Content ideas.md`
  - `Inbox/Side Project Ideas.md`
  - Any other files matching `*idea*` or `*content*` in `Calendar/Past Years/` and `Inbox/`
- Grep `Efforts/Personal/Brand/` for voice memos and idea dumps (e.g. `Voice Memo - Second Brain Content Ideas`)
- Old ideas are not stale ideas. The question is always: "Is there a reason this is relevant right now?"

### Step 3: MINE EXTERNAL SOURCES

**3a. Trending topics in the owner's domains**
- Web search for trending AI/operations/SaaS topics in the last 48 hours
- Focus areas: topics the owner lists in their profile
- Look for specific stories the owner can riff off: company launches, customer failures, lawsuits, funding/M&A events, regulatory actions, public incidents, product releases, executive quotes, benchmark reports, viral posts, or community debates
- Do not treat a broad trend as an idea unless it is anchored in at least one concrete story with a named actor, date, source URL, and tension
- Do not call an item trending unless visible engagement or distribution evidence is captured: likes, reposts, comments, views, upvotes, saves, shares, public ranking, or repeated high-engagement discussion across sources. If metrics are unavailable, mark it as `related/current, not verified trending`.

**3b. Competitor and peer content**
- Check what other AI-first founders and operators are posting about
- Look for gaps: topics they're missing, angles they're getting wrong, conversations the owner can add to
- Record the exact post, article, launch or claim. "People are talking about delays" is too vague. "A port closed for two days and one carrier told its customers within the hour" is usable.

**3c. Industry news**
- Recent AI product launches, funding rounds, regulatory changes
- Target-vertical news (the owner's industry focus)
- SaaS industry metrics and trends

#### External story object requirement

Every external-source candidate must carry a story object:

| Field | Requirement |
|---|---|
| `story` | The specific thing that happened |
| `source_url` | Source link or vault note containing the source |
| `source_artifact` | Exact article/post/newsletter/report title, author or publication, date, platform, and URL |
| `trend_evidence` | Visible engagement or distribution data: likes, reposts, comments, views, upvotes, saves, shares, rank, or repeated high-engagement discussion; include date checked |
| `named_actors` | Companies, people, products, regulators, communities |
| `date` | Published or observed date |
| `trend` | The broader pattern the story represents |
| `tension` | The conflict, surprise, failure, controversy, or uncomfortable implication |
| `riff` | The specific argument the owner can make from the story |
| `the owner connection` | Why the owner has earned authority to comment |

Reject external candidates that are only trend labels. A good output says "riff off this story"; a weak output says "talk about this trend."

Reject or downgrade candidates labeled `trending` when they lack engagement data. A recent article with no comments, no visible shares, and no corroborating social traction can be a useful related source, but it is not a trending source.

When an external candidate is approved for capture into `_master.md`, convert `source_artifact` into `trend_post:` for social/trending posts or `source_post:` for articles, reports, newsletters, and source pages. The source artifact must be stored on the same idea line as the idea, not only in the daily note.

### Step 4: GENERATE IDEAS

**P0 balance gate.** Before ranking, apply `Portfolio Balance And
Source Mix` in the idea-quality playbook. Self-incident ideas (something the owner's own
system broke, missed, or faked) are capped at 20 percent of the presented list, no
single pillar exceeds 40 percent, no single `source:` class exceeds 35 percent, and
the run must draw from customer conversations, market movement, what is shipping and
working, decisions taken, and founder conviction before it is presented. Record the
count taken from each band. Do not read the pipeline newest-first and stop.

Generate candidates through the full idea-quality playbook. The sequence is:

1. Specific thing: what happened, who said it, what changed, or what was observed?
2. Misunderstanding: what does the market, buyer, founder, or operator usually get wrong about it?
3. Sharp sentence: what is the simplest strong version of the owner's take?
4. Content wedge: does the idea sit at the intersection of the owner's unusual knowledge, audience urgency, market attention, and a sharper-than-market take?
5. Pillar: map to one of the owner's pillars.
6. Angle type: assign one of the 10 angle matrix types.
7. Score: rate 1-5 across Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
8. Gate: pass, revise, or fail.

Do not compensate for a weak sharp sentence with more metadata. Keep the candidate in `revise` until the core thought is strong.

**Pillars:** read them from `x_System/Assistant/content/pillars.md` and use the names exactly. If the file holds none, stop and help the owner choose them with the questions at the top of that file.

**Angle types:**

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

**Scoring dimensions:**

| Dimension | Question |
|-----------|----------|
| Pain | Does the audience already feel this problem? |
| Urgency | Does this connect to something they care about now? |
| Authority | Does the owner have credibility or lived experience here? |
| Novelty | Is the angle meaningfully different? |
| Depth | Can this produce 10 or more posts without repeating itself? |
| Commercial Fit | Does this attract the kind of people the owner wants? |

Quality gate:

- 24-30: `quality_gate:pass`
- 20-23: `quality_gate:revise`
- below 20: `quality_gate:fail`

Only `quality_gate:pass` ideas count toward the requested `$COUNT`. If there are not enough passing ideas, output fewer ideas and include a "Rejected or Needs Sharpening" section instead of padding with weak ideas.

**Failure framing vs technique framing (consideration).** When an idea naturally lands in technique framing, like "how to do X," "best practices for Y," or "the right way to handle Z," also generate the failure-framed sibling: the specific story of when this went wrong, who screwed it up, what the wasted time looked like. Same insight, two angles. Failure-framed ideas usually hit harder because they read as a person, not a tutorial. This is not a rule that every idea must be failure-framed. It is a reframing move to consider on technique-shaped ideas before locking them in. If both versions are strong, prefer the failure-framed one or capture both as paired ideas (the technique version makes a good comment or follow-up post).

**Idea generation rules:**
- At least 3 ideas must come from internal sources (activity logs, meetings, vault)
- At least 2 ideas must have a contrarian or non-obvious angle
- At least 1 idea must be a personal story from Atlas/Stories/
- **Artifact post.** Every batch includes at least 1 `format:artifact-post` idea: one real artifact image plus a two-line open-loop hook, per `marketing/create/reference/artifact-post.md`. Take a `cleared` artifact from `Efforts/Personal/Brand/Artifact Bank.md`, or add a new `candidate` to the bank from this run's internal sources (Step 2) and capture it. Run `python3 x_System/Skills/content/scripts/artifact_share_check.py <image> --story "..."` before the artifact is shown or drafted; only `pass` may be presented. For every other passing idea where a real cleared artifact fits, also note it as an artifact-post variation. Real artifacts only: no AI images, no redrawing.
- No more than 3 ideas from any single pillar
- Each idea must specify: title, story or observed detail, misunderstanding, sharp_sentence, pillar, angle_type, idea_score, score_breakdown, quality_gate, best channel, format, and the specific source that inspired it
- For external or trend-based ideas, each idea must also specify the concrete story being riffed on, not just the trend.
- For external or trend-based ideas, each idea must include a source artifact: exact article/post/newsletter/report title, author or publication, date, platform, and URL when available. This source artifact must be captured later as `trend_post:` or `source_post:` in `_master.md`.
- Prioritize ideas where the owner has a unique, first-person perspective
- Reject ideas that are only topics, do not fit the content wedge, or could be written by any generic SaaS founder

### Step 5: RANK AND PRESENT

Rank passing ideas by `idea_score`, then by source strength and pillar diversity. Present the ranked table and idea details to the owner in conversation output. The same content is written to the daily note in Step 6.

### Step 6: WRITE DAILY IDEA NOTE

**Output path:** `Efforts/Personal/Brand/Content Ideas/Content Ideas YYYY-MM-DD.md`

Create the folder `Efforts/Personal/Brand/Content Ideas/` if it doesn't exist. Write one note per day. If a note already exists for today (e.g. re-run), overwrite it.

The daily note contains the full output from Steps 4-5: the ranked table and all idea details. No separate pipeline write needed. The folder *is* the pipeline.

After writing, if invoked manually (not from morning pulse), ask the owner which ideas should be captured into the canonical pipeline. Captured ideas must be written to `## Inbox` in `x_System/Assistant/content/_master.md` via the universal content capture format, then validated.

Do not treat the daily note as pipeline state. It is a generation artifact.

**Daily note format:**

```markdown
---
date: YYYY-MM-DD
tags:
  - Content/Ideas
type: daily-content-ideas
---

# Content Ideas YYYY-MM-DD

## Top 10

| # | Idea | Pillar | Angle Type | Channel | Format | Source Artifact | Source | Idea Score | Gate |
|---|------|--------|------------|---------|--------|-----------------|--------|------------|------|
| 1 | [Title] | [Pillar] | [angle_type] | LinkedIn | text post | [post/article/report title + URL or none] | [[source note]] | 27 | pass |
...

## Idea Details

### 1. [Title]
**Pillar:** [Pillar]
**Pillar argument:** [Argument this idea strengthens]
**Angle type:** [contrarian/mistake/framework/before-after/warning/prediction/teardown/personal-scar/operational-detail/enemy]
**Idea score:** [0-30]
**Score breakdown:** Pain[n] / Urgency[n] / Authority[n] / Novelty[n] / Depth[n] / Fit[n]
**Quality gate:** [pass/revise/fail/needs-review]
**Channel:** [Best channel]
**Format:** [Format]
**Angle:** [The specific take or hook in 1-2 sentences]
**Specific thing:** [What happened, who said it, what changed, or what was observed]
**Misunderstanding:** [What most people get wrong about it]
**Sharp sentence:** [The simplest strong version of the owner's take]
**Story to riff off:** [Specific external/internal story, named actors, date, and source URL. Required for trend-based ideas.]
**Source artifact:** [Exact post/article/newsletter/report title, author/publication, date, platform, and URL. Required for external or trend-based ideas; write "none" for internal-only ideas.]
**Underlying trend:** [The broader trend this story illustrates.]
**Tension:** [Why this story creates a real argument, not just a summary.]
**Why the owner:** [Why this is worth attention from the owner specifically]
**Why now:** [Why this is timely]
**Source:** [[vault note]] or [external link]
**Draft hook:** [Opening line or hook sentence]
**Artifact:** [Artifact Bank id, image path and sharing check result for `format:artifact-post` ideas or artifact variations; "none" otherwise]
**Status:** inbox

...
```

Also include:

```markdown
## Rejected or Needs Sharpening

| Candidate | Reason | Next step |
|---|---|---|
| [Weak topic] | topic only / score 19 / no the owner-specific authority | sharpen with story or archive |
```

**Dedup:** Before writing, scan `x_System/Assistant/content/_master.md` first, then all existing files in `Efforts/Personal/Brand/Content Ideas/`, then the published and drafted content surfaces listed in Step 1. Check title, hook, source, argument similarity, and already-used topic lanes. Flag near-duplicates in the note rather than silently dropping them.

**Already-used exclusion:** A "best ideas for this week" slate must exclude ideas that are already published, already drafted for the same channel, already captured in `_master.md`, or already represented by a heavily repeated recent topic lane unless the owner explicitly asks for repurposing. Treat `status: published`, `published-url:`, `published:`, and matching platform draft files as hard exclusion evidence. Do not rank excluded ideas as weekly recommendations.

## Error Handling

| Source | On failure |
|--------|-----------|
| Pillars file missing or empty | Ask the owner the questions in it. Do not make pillars up. |
| Idea quality playbook | Stop. Do not generate ideas without the playbook. |
| Activity logs | Skip source, compensate with more vault/external ideas. |
| Web search | Generate all 10 ideas from internal sources only. Note "External sources unavailable." |
| Content Ideas folder | Cannot deduplicate. Proceed but warn: "Dedup skipped - idea folder unreadable." |
| Daily note write | Present ideas inline, ask the owner to manually capture. Do not block generation on write failure. |
| Slack | Mark `Slack=blocked` with the reason, continue the Teams scan, and compensate with more vault/external ideas only if needed. |
| Microsoft Teams | Mark `Teams=blocked` with the reason, continue the Slack scan, and compensate with more vault/external ideas only if needed. |
| Calendar API | Skip calendar scan, compensate with more vault/external ideas. Log: "Calendar unavailable." |

## Rules

- Never generate generic, cookie-cutter ideas. Every idea must trace back to a specific source.
- Never let a candidate pass without a sharp sentence. A topic with metadata is still a topic.
- Never suggest ideas that contradict the owner's documented voice and style preferences.
- Never duplicate ideas already in any file in the `Content Ideas/` folder.
- Never duplicate ideas already in `x_System/Assistant/content/_master.md`.
- Never rank already-published, already-drafted, or recently overused topic lanes in a fresh weekly slate unless the request explicitly says to repurpose existing content.
- Never count `quality_gate:revise`, `quality_gate:fail`, or `quality_gate:needs-review` ideas toward the requested generation count.
- If invoked with a `$TOPIC`, at least 5 of the 10 ideas should relate to that topic.
- If invoked with a `$PILLAR`, at least 7 of the 10 ideas should align with that pillar.
- Web searches are best-effort. If external sources are unavailable, generate all ideas from internal sources.
- When called by morning pulse, write the daily note automatically only if the owner has enabled automatic note creation.
- One daily note per day. The folder is a generation archive, not the pipeline.
- Approved ideas must enter the pipeline through `x_System/Assistant/content/_master.md`.
- After any approved ideas are captured into `_master.md`, run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`.
- **X Article images:** an X Article idea gets ONE header image at the top and no inline images. "10 images" means 10 variations of that header for the owner to pick from, in the viral X cover design system (one real top X article cover per variation as a style reference, 2560x1024), never owner-blog or any other site look. Full rule: "Header Image: One Image, 10 Variations" in `marketing/create/x-article/SKILL.md`.

## Related

- `marketing/create/reference/artifact-post.md` - artifact post content type (real artifact image plus open-loop hook)
- `personal/content-ideas` - pipeline management
- `personal/personal-brand` - strategy and publishing
- `marketing/create/` - content production sub-skills
- `marketing/create/x-article` "Idea generation: reverse-engineer a winning post" - break a viral X post into its structure, then write titles and outlines in it
- `vault-ace` - vault filing standards

[[Work]]
