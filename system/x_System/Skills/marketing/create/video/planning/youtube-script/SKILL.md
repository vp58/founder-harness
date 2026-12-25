---
name: youtube
description: YouTube video planning, scripting, and metadata for YourCompany and the owner's channels. Enforces hard character caps (title 100, description 5,000, Shorts caption 100, community post 1,400) at compose time per marketing/create/reference/character-limits.md.
argument-hint: [product] [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.1
last_updated: 2026-04-25
exportable: true
---

# Sub-skill: YouTube Videos

Plan, script, and prepare metadata for YouTube videos. Covers agent demos, product walkthroughs, founder vlogs, and educational content.

## Hard Character Cap (Compose-Time Enforcement)

Each YouTube surface has a different cap. Treat each as its own write.

| Surface | Hard cap | Compose to | Visibility |
|---|---|---|---|
| **Video title** | **100** | **95** (5% buffer) | 60-70 visible in search results; aim for 60-70 best practice |
| **Video description** | **5,000** | 4,950 | First 157 chars desktop / 100 chars mobile before "Show more" |
| **Shorts caption** | **100** | **95** | hard truncation, no "more" |
| Community post | 1,400 | 1,350 | n/a |
| Comment | 10,000 | 9,950 | n/a |
| Channel description | 1,000 | 950 | n/a |

### After every draft (initial AND every revision):

1. Run exact byte count for each metadata field separately:
   - `echo -n "$TITLE" | wc -c`
   - `echo -n "$DESCRIPTION" | wc -c`
   - `echo -n "$SHORTS_CAPTION" | wc -c` (if applicable)
2. If any count exceeds its "compose to" buffer, redraft that field. Do NOT present over-cap metadata.
3. Title: optimize for the 60-70 visible in search, not for the 100 hard cap. Front-load keyword.
4. Description: ensure the first 157 chars (desktop fold) and first 100 chars (mobile fold) carry the hook, since the rest is hidden under "Show more."
5. Record verified counts in working doc YAML frontmatter:
   ```yaml
   title-char-count: N
   title-char-cap: 100
   title-visible-target: 60-70
   description-char-count: N
   description-char-cap: 5000
   description-mobile-fold: 100
   description-desktop-fold: 157
   shorts-caption-char-count: N    # only if Shorts
   shorts-caption-char-cap: 100
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-04-25)
   ```

### Failure mode

A title over 95 chars is too long for SEO regardless of the 100 cap. Tighten. A description over 5,000 chars is invalid. Trim the second-half "links and resources" block, not the hook.

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/youtube/` for the last 10 days of posts. Read them. Note topics, formats, and angles to avoid repeating.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `{reference_path}/{slug}-voice.md`
- `{reference_path}/{slug}-facts.md` (for metrics and proof points)
- `reference/channels.md` > YouTube section (for strategy and existing assets)

## Video Types

| Type | Length | Style | Purpose |
|------|--------|-------|---------|
| Agent demo | 3-10 min | Screen recording + voiceover | Show AI agents doing real work |
| Product walkthrough | 5-15 min | Screen recording + talking head | Deep dive into YourCompany features |
| Founder vlog | 5-20 min | Talking head + b-roll | Building in public, behind the scenes |
| Explainer | 5-15 min | Screen recording + diagrams | Teach a concept or workflow |
| Customer story | 3-8 min | Interview or narrated case study | Social proof |
| Conference talk | 20-45 min | Repurposed stage recording | Authority building |

## Script Template

```markdown
# [Video Title]

**Type:** [agent demo / walkthrough / vlog / explainer / customer story]
**Target length:** [X minutes]
**Product:** [YourCompany / Personal]

## Hook (0:00-0:15)

[First 3 seconds must grab attention. State the outcome, the surprising fact, or the problem being solved. No intros, no logos, no "hey guys."]

## Setup (0:15-1:00)

[Context. What are we looking at? Why does it matter? Who is this for? Keep it tight.]

## Main Content (1:00-X:00)

### Segment 1: [Title]
[What to show/say. Include screen directions if demo.]

### Segment 2: [Title]
[What to show/say.]

### Segment 3: [Title]
[What to show/say.]

## Results / Proof (near end)

[Concrete numbers. Before/after. Time saved. Cost comparison.]

## CTA (last 15-30 seconds)

[One clear ask: subscribe, try the product, watch the next video. Not all three.]

## End Screen

[Subscribe button + related video card]
```

## Metadata Template

```
Title: [60-70 chars best practice, 100 hard cap. Keyword-rich. No clickbait. See Hard Character Cap section above.]
Description:
  [First 2 lines: the hook. Visible before fold.]

  [Timestamps:]
  0:00 - Intro
  0:15 - [Section 1]
  X:XX - [Section 2]
  ...

  [Links:]
  Try YourCompany: https://company.example

  [About:]
  [1-2 sentences about the channel]

Tags: [5-10 relevant keywords, comma-separated]
Thumbnail text: [2-4 words max, bold, readable at small size]
```

## Thumbnail Rules

- 1280x720 pixels
- Bold text overlay: 2-4 words max
- Face or product screenshot (faces get more clicks)
- High contrast, readable at small sizes
- Brand colors (YourCompany blue)
- No clutter. One focal point.

## Sensitive Data Rule

- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.

## Scripting Voice

- Talk like you're explaining to a smart colleague, not presenting to an audience
- No "welcome back to the channel" or "don't forget to like and subscribe" mid-content
- Lead with the outcome ("Here's what this agent does in 30 seconds") not the setup
- Show, don't tell. If you can screen-record it, don't describe it.
- Cut anything that doesn't add information. YouTube viewers skip aggressively.

## Repurposing

Every YouTube video should produce:
- 2-3 short clips (30-90s) for TikTok/Reels/Shorts
- 1 LinkedIn post summarizing the key insight
- 1-2 tweets or a thread with the highlights
- Blog post version if the content is substantial enough

## QA Checklist

Before handing off a YouTube package, verify:
- [ ] The first 15-30 seconds deliver the promise immediately and do not waste time on intro fluff
- [ ] The title, thumbnail text, and opening hook all point to the same payoff
- [ ] The script is built around showing the thing, not narrating what should have been shown
- [ ] Metadata is complete: title, description, timestamps, tags, and thumbnail direction
- [ ] The CTA is singular and placed near the end instead of stacking multiple asks
- [ ] Repurposing opportunities are called out when the source material supports clips or written derivatives

## Working Document (Mandatory)

Every YouTube video must be saved as a working document at:

`Efforts/Work/Create/youtube/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/scripted/filmed/published), `platform: YouTube`, `type` (video type), `content-idea` (if linked)
- Full script using the script template
- Metadata (title, description, timestamps, tags, thumbnail direction)
- Repurposing notes and asset links

Create this document when scripting begins. Update `status` through the pipeline as production progresses.

## Publishing

When the user wants to publish, hand off to `x_System/Skills/marketing/post/SKILL.md` for posting via Blotato.

## Related

- `reference/channels.md` > YouTube + Video
- `marketing/create/tiktok/SKILL.md` (for short clips)
- Parent skill: `marketing/SKILL.md`

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.



## Optional Video Lab catalog

Cataloging and posting are off until the owner enables them. On delivery, use the approved storage and catalog to save the master (never in git or on page hosting), add a video row and record the skill, model, tools, changes and session link. Post the video and links only to an owner-approved destination with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
