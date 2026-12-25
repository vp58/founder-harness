---
name: personal-brand
description: Personal brand and content strategy for the owner. Social media posting, speaking engagements, narrative building, and thought leadership across LinkedIn, X, YouTube, and conferences.
argument-hint: plan, post "[topic]", speaking, audit, narrative
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
version: 1.1
last_updated: 2026-12-22
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin|x|blog --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Skill: Personal Brand

Manages the owner's personal brand, content strategy, and public presence. Distinct from the marketing skill (which handles products). This skill handles the owner as a founder, thought leader, and public figure across social platforms and speaking engagements.

## Dependencies

- `x_System/Skills/comms/SKILL.md` - shared voice and outreach cadence
- `x_System/Skills/comms/email/SKILL.md` and `x_System/Skills/comms/linkedin/SKILL.md` - channel-specific outbound formatting
- `x_System/Skills/vault-ace/SKILL.md` - filing and tagging
- `x_System/Skills/task-management/SKILL.md` - content tasks
- `x_System/Skills/marketing/SKILL.md` - product positioning, loading protocol, reference files
- `x_System/Skills/marketing/create/image/SKILL.md` - visual content generation
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md` - video production orchestrator
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md` - presentation decks for speaking engagements
- `x_System/Skills/comms/loom/SKILL.md` - process video recordings into vault notes
- `x_System/Skills/marketing/channels/youtube/transcript/SKILL.md` - transcript extraction for research
- `x_System/Skills/yourcompany/l-and-d/SKILL.md` - when content overlaps with internal training
- `x_System/Skills/personal/content-ideas/SKILL.md` - canonical personal-brand content idea tracking
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` - content wedge, pillars, angle matrix, and quality gate
- `Atlas/Reference/Writing as Owner.md` - voice guide (MUST read before writing as the owner)

## Loading Protocol

**STOP. Before producing any content, load the required skills in order.**

### Step 1: Always load (every command)
1. Read `Atlas/Reference/Writing as Owner.md` (the owner's voice)
2. Read `x_System/Skills/comms/SKILL.md` (shared policy, follow-up rule) and route to channel rules as needed (`comms/email`, `comms/slack`, `comms/linkedin`)
3. For any content ideation, selection, or drafting: read `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`

### Step 2: Load by content type

| Content type | Load these skills |
|-------------|------------------|
| **LinkedIn/X post** | marketing/create/linkedin OR marketing/create/tweet / twitter-thread / x-article (each carries the default post-writing system: marketing/create/reference/post-writing-system.md) + comms (shared policy) + marketing/create/image (only where the surface allows images; LinkedIn is text-only) |
| **Video script (YouTube)** | video + marketing/create/video/formats/editing-router/youtube (specs, creative direction) |
| **YouTube Short** | video + marketing/create/video/formats/editing-router/shorts (specs, hooks, pacing) |
| **TikTok** | video + marketing/create/video/formats/editing-router/tiktok (specs, trends, format) |
| **Instagram Reel** | video + marketing/create/video/formats/editing-router/reels (specs, aspect ratio, music) |
| **X/Twitter video** | video + marketing/create/video/formats/editing-router/x (specs, autoplay, silent-first) |
| **LinkedIn video** | video + marketing/create/video/formats/editing-router/linkedin (specs, professional tone) |
| **Presentation/talk** | pitch-deck (slide generation) + marketing/create/image (visuals) |
| **Image/graphic** | marketing/create/image (prompt crafting, aspect ratio, rendering pipeline) |
| **Loom recording** | loom (transcript, screenshots, chunking) |
| **Product-related content** | marketing (load full marketing protocol: registry.md, product voice, positioning, facts) |
| **Content about retired products** | Do not create. Follow the current product lineup in the positioning doc. |
| **Content about YourCompany** | marketing + load yourco-voice.md, yourco-positioning.md, yourco-facts.md |
| **Internal training crossover** | l-and-d (training programs, presenter notes, scripts) |

### Step 3: Task creation
Any content task (draft, publish, repurpose) that can't be completed now: create via task-management skill.

## Vault Locations

- `Atlas/Reference/Writing as Owner.md` - canonical voice reference
- `Atlas/Stories/` - personal narratives and experiences
- Retired product folders in `Efforts/` (if you have any) - historical product narrative, background reference only
- `Efforts/Tasks/Active/` - content and brand tasks
- `x_System/Assistant/content/_master.md` - canonical content idea backlog, filtered to `property:[owner]`
- `Efforts/Personal/Brand/Content Ideas - Master.md` - legacy mirror/reference view
- `Efforts/Personal/Brand/Personal Brand Content System - Strategy.md` - operating model and cadence

## Commands

### /personal/personal-brand plan
Create or review the content strategy:
1. Audit current platform presence (LinkedIn, X, YouTube)
2. Review active content tasks
3. Propose a 2-week content calendar with topics mapped to platforms
4. Identify stories from Atlas/Stories/ that could become content
5. Save plan to `Efforts/Personal/Brand/Personal Brand Content System - Strategy.md` and update `x_System/Assistant/content/_master.md` through the content ideas skill

### /personal/personal-brand post "[topic or platform]"
Draft a social media post:
1. Read `Atlas/Reference/Writing as Owner.md` for voice
2. Read comms skill for platform-specific rules
3. Draft post optimized for the target platform
4. Present for review (never auto-post)

Platform guidance:
- **LinkedIn:** What the owner has learned from the work. 1200-1500 chars. Personal hook, insight, takeaway structure.
- **X/Twitter:** Sharper, more casual. Observations, hot takes, threads. <280 chars for singles, 3-7 tweets for threads.
- **YouTube:** Script outlines for talking-head or screen-share content. Hook in first 5 seconds.

### /personal/personal-brand speaking
Manage speaking engagement pipeline:
1. Review upcoming conferences and events
2. Track submissions, acceptances, prep status
3. Generate speaker prep materials (bio, headshot links, talk abstract)
4. Post-event: content extraction (clips, key quotes, takeaway posts)

### /personal/personal-brand audit
Audit current public presence:
1. Search web for recent mentions of the owner
2. Review LinkedIn profile and recent activity
3. Check consistency of bio, headshot, messaging across platforms
4. Identify gaps or stale content
5. Present findings with action items

### /personal/personal-brand narrative
Surface stories from the vault that could become content:
1. Search Atlas/Stories/ (personal narratives)
2. Cross-reference with current themes (the owner's pillars and interests)
3. Propose 5-10 stories mapped to content formats (post, thread, video, talk)

### /personal/personal-brand idea "[raw idea]"
Capture and catalog a new idea in the canonical system:
1. Invoke `x_System/Skills/personal/content-ideas/SKILL.md`
2. Add the idea to `x_System/Assistant/content/_master.md` under `Inbox`
3. Assign ID, status, channel/format/pillar placeholders if unknown
4. Apply the idea-quality playbook and run the content Markdown validator
5. Return the created idea ID

## The owner's pillars

The pillars are the few arguments the owner wants to be known for. They live in `x_System/Assistant/content/pillars.md`, and every content skill reads them there.

First time, or when the file holds none: ask the owner the questions at the top of the file, one at a time, propose three to five pillars in their own words, and save what they approve. A pillar is an argument someone could disagree with, not a topic. The file shows an invented example from a freight company.

Look at the list again every few months, or when several good ideas do not fit any pillar. The owner decides every change.

## Idea Quality System

The personal brand system prioritizes the underlying idea before format or distribution.

Use the full playbook in `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`:

- Content wedge: The owner's unusual knowledge, audience urgency, market attention, sharper-than-market take.
- Angle matrix: contrarian, mistake, framework, before-after, warning, prediction, teardown, personal-scar, operational-detail, enemy.
- Score: Pain, Urgency, Authority, Novelty, Depth, Commercial Fit.
- Gate: 24+ passes, 20-23 needs revision, below 20 fails.

Drafting rule:

> Every post makes one of the owner's pillar arguments clearer or easier to remember.

## Speaking Engagement Tracker

Track in `Efforts/Work/Speaking Engagements.md` (create if doesn't exist):

```markdown
# Speaking Engagements

## Upcoming
| Event | Date | Location | Topic | Status | Prep |
|-------|------|----------|-------|--------|------|

## Past
| Event | Date | Location | Topic | Recording |
|-------|------|----------|-------|-----------|

## Standing Bio
[Current bio for event submissions]

## Talk Abstracts
[Reusable abstracts by topic]
```

Known events: list the relevant industry conferences here.

## Content Workflow

### 1. Ideation
- Capture all new ideas in `x_System/Assistant/content/_master.md` first
- If user says "add this to content ideas" or similar, route through `content-ideas` skill immediately
- If an idea is based on a trending article, social post, newsletter item, report, or external URL, preserve the exact source artifact in `_master.md` as `trend_post:` or `source_post:` on the same idea line
- Scan `Atlas/Stories/` (personal narratives) for raw material
- Check `Atlas/R&D/` for trending topics the owner has bookmarked
- Review recent daily logs for conversation-worthy moments
- Use `youtube-transcript` skill to pull transcripts from relevant videos for inspiration
- Cross-reference with entity Marketing folders (`Efforts/YourCompany/Marketing/`) for product themes that overlap

### 2. Draft
- Load comms skill (Step 1 of Loading Protocol, every time)
- For written posts: draft using comms voice rules + Writing as Owner.md
- For every X draft: run the Social Image Gate below before the draft is complete. LinkedIn is text only: no image is made for it
- For video scripts: load video skill + platform-specific spec skill (marketing/create/video/formats/editing-router/youtube, marketing/create/video/formats/editing-router/shorts, marketing/create/video/formats/editing-router/tiktok, marketing/create/video/formats/editing-router/reels, marketing/create/video/formats/editing-router/x, marketing/create/video/formats/editing-router/linkedin)
- For visual content: load marketing/create/image (correct aspect ratio per platform)
- For presentations: load pitch-deck skill (Pillow or Hybrid rendering mode)
- If content references YourCompany: load marketing skill's full loading protocol for that product

#### Social Image Gate (Mandatory)

This gate applies to every X post draft, never to LinkedIn, even when the user asks only to "write a draft" or when an older draft file used `image-format: none`.

1. Load `x_System/Skills/marketing/create/image/SKILL.md`.
2. Generate at least one native platform image unless the owner explicitly says `text-only`, `no image`, or `copy only`.
3. Use platform-native dimensions: X/Twitter is 1600x900, 16:9 landscape.
4. If the same post is drafted for both LinkedIn and X, only the X version carries the image. The LinkedIn draft says `image-format: none`.
5. The X draft frontmatter must not say `image-format: none` or `images: none` unless the owner explicitly requested text-only output. Use `image-format: single`, `image-format: 3 singles`, or the actual planned format.
6. Record generated assets in the draft with local paths, Drive links when available, prompts, and QA results.
7. Completion is blocked until one of these is true:
   - the image exists, passed the image skill QA gates, and is referenced in the draft; or
   - an explicit blocker is documented in the draft and in the response to the owner.

Do not infer "no image required" for X from old draft templates or previous content files. Existing drafts are examples, not authority. The skill's current gate wins.

### 3. Review
Present to the owner for approval (never auto-publish). Show full draft with platform, format, and any attached visuals.

### 4. Publish
The owner posts manually or delegates to an assistant via a task channel. If EA handles: create task via task-management skill with exact copy, platform, and timing.

### 5. Repurpose
Long-form content breaks into short-form using the cascade:
- YouTube video: load loom or video skill to extract clips
- Clips: video renders to platform specs (marketing/create/video/formats/editing-router/shorts, marketing/create/video/formats/editing-router/reels, marketing/create/video/formats/editing-router/tiktok, marketing/create/video/formats/editing-router/x)
- Key quotes: become LinkedIn posts or X threads (drafted via comms rules)
- Slides: pitch-deck can extract individual slides as social images

### 6. Track
Log published content in vault (vault-ace rules) with source links, platform, date, and performance notes.
Also update the corresponding idea entry in `x_System/Assistant/content/_master.md` to `published` with URL/date and performance metadata when available.

### 7. Weekly Maintenance
Run weekly content-system hygiene (usually during weekly review):
- triage `Inbox` ideas -> `Backlog`
- select top 5 into `Next-14-Days`
- move completed items to `Published` with URLs
- archive stale ideas

## Platform Strategy

| Platform | Frequency | Type | Audience |
|----------|-----------|------|----------|
| LinkedIn | set with the owner | What the work has taught them | The people named in `pillars.md` |
| X | set with the owner | Short observations and threads | People who follow the field |
| YouTube | set with the owner | How-to videos and talks | People searching for an answer |
| Events | set with the owner | Talks and panels | One industry at a time |

## Rules

- ALWAYS read `Atlas/Reference/Writing as Owner.md` before drafting anything as the owner
- Never auto-publish. Every post requires explicit approval.
- Personal brand content is separate from YourCompany marketing (though they can overlap)
- Never share confidential business details (M&A, fundraising, investor activity) in public content
- Stories from Atlas/Stories/ are personal. Ask before using specific stories publicly.
- Use comms skill voice rules for tone calibration
- No em dashes in any content. No hype language. No corporate buzzwords.
- Authenticity over polish. Real experiences over abstract frameworks.

## Related

- [[marketing]] - product marketing (YourCompany)
- [[comms]] - voice and outbound rules
- [[video]] - video content production
- [[marketing/create/image]] - visual content for posts
- [[pitch-deck]] - presentation decks for speaking
- [[l-and-d]] - internal training content (may overlap)
