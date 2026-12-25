---
name: tiktok
description: TikTok/Reels/Shorts video planning and scripting. Enforces hard caption character caps per platform (TikTok 4,000, Reels 2,200, Shorts 100) at compose time per marketing/create/reference/character-limits.md.
argument-hint: [product] [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.1
last_updated: 2026-04-25
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel instagram --locked <file of the owner's own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

# Sub-skill: TikTok / Short-Form Video

## P0: Build from researched winners, never agent judgment

Core rule: research successful posts to identify effective patterns, then develop original scripts grounded in the owner's experience.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Use researched examples to inform the hook, pacing, structure and CTA. Write original language and angles.
- Study how successful examples use length and structure, then adapt those principles to the new material.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


Plan and script short-form video content for TikTok, Instagram Reels, and YouTube Shorts. Same content, adapted per platform.

## Hard Character Cap (Compose-Time Enforcement)

Each destination platform has a different caption cap. Adapt the caption per platform; do not reuse one caption across all three.

| Platform | Hard cap | Compose to | Truncation |
|---|---|---|---|
| **TikTok caption** | **4,000** (raised from 2,200 in 2026 SEO push) | **3,950** | ~80-100 chars before "more" |
| **Instagram Reels caption** | **2,200** | 2,150 | ~55 chars before truncation |
| **YouTube Shorts caption** | **100** | **95** (5% buffer) | hard truncation |
| TikTok comment | 150 | 142 | n/a |
| TikTok bio | 80 (160 rolling out) | 75 | n/a |

### After every draft (initial AND every revision):

1. Run exact byte count per destination platform caption: `echo -n "$CAPTION" | wc -c`
2. If count > the platform's "compose to" buffer, redraft tighter. Do NOT present an over-cap caption.
3. Shorts caption is the tightest at 100 chars. Treat it as a separate write, not a trim of the TikTok caption.
4. Record verified counts in working doc YAML frontmatter, one per destination:
   ```yaml
   captions:
     tiktok-char-count: N
     reels-char-count: N
     shorts-char-count: N
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-04-25)
   ```

### Failure mode

If the message cannot survive a 100-char Shorts caption, the Shorts version is wrong-sized for the platform. Either reframe the caption, or ship to TikTok and Reels only.

### 2026 change to flag

TikTok caption cap was raised from 2,200 to 4,000 in 2026 as part of an SEO push for in-app discovery. Compose long, descriptive captions for TikTok specifically. Reels and Shorts still use their old caps.

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/tiktok/` for the last 10 days of posts. Read them. Note topics, hooks, and formats to avoid repeating.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `reference/channels.md` > Video section (for vendors and strategy)

## Format Rules

- 30-90 seconds (sweet spot: 45-60s)
- Vertical: 1080x1920
- Hook in first 3 seconds or they scroll
- Captions required (80%+ watch muted)
- UGC style: authentic, not polished corporate
- One idea per video. If it needs more, make a series.
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in captions, not in on-screen text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.

## Video Types

| Type | Format | Best for |
|------|--------|----------|
| Screen recording | Record AI agent doing real work + voiceover | Agent demos, automation walkthroughs |
| Talking head | Founder on camera delivering one insight | Hot takes, lessons, reactions |
| Before/after | Split screen or transition showing transformation | Process automation results |
| Day in the life | POV of an AI agent's daily work | AI agent content |
| Reaction/stitch | Respond to trending AI content with expertise | Trend-jacking, reach |
| Tutorial | Step-by-step with on-screen text | How-to, educational |

## Script Template

```markdown
# [Video Concept]

**Type:** [screen recording / talking head / before-after / day in life / reaction / tutorial]
**Length:** [30-90 seconds]
**Platform:** [TikTok / Reels / Shorts / All]
**Product:** [YourCompany / Personal]

## Hook (0-3 seconds)

[The first thing they see/hear. Must create curiosity or pattern interrupt.]
Visual: [What's on screen]
Audio: [What's said]

## Body (3-60 seconds)

[The content. Keep it moving. No dead air. New visual or information every 3-5 seconds.]

Beat 1 (3-15s): [What happens]
Beat 2 (15-30s): [What happens]
Beat 3 (30-50s): [What happens]

## Payoff (last 5-10 seconds)

[The result, the punchline, or the CTA. End strong, not with a fade.]

## Caption

[1-2 sentences + hashtags for the platform]

## On-screen text

[Key phrases that appear as captions/overlays]
```

## Hook Formulas (First 3 Seconds)

Researched winners still come first, then this table. Openers with measured hit rates against a base rate live in `writing-systems` (`writing_systems.py hooks`); run `hookcheck` on the first line.

| Formula | Example |
|---------|---------|
| Outcome first | "This AI agent just did 8 hours of work in 12 minutes." |
| Challenge | "I bet you can't automate this. Watch." |
| Pattern interrupt | [Start mid-action, no intro. Agent already working on screen.] |
| Controversy | "AI employees are better than human VAs. Here's proof." |
| Specificity | "Day 47 of running my company with an AI employee." |

**Unproven shapes (leads only).** These five came from Volume's top 10 hook formats post (Dec 3, 2026): one week of organic reach data from one analytics vendor, likely consumer creators. Use one only after finding a named winning post in that shape in our niche and citing it the normal way. No example hooks here on purpose: never copy a hook from this skill. A shape moves up into the table above only after our own results back it. Do not apply these findings to Meta ads or YourProduct without evidence relevant to that use.

- "POV: You [relatable situation]"
- "If you [situation], know this"
- "Ranking every [choice] by tier"
- "Why do people [habit]?"
- "[Item] for under $[price]" (only with a real public price, never in customer emails)

## What Works

- Real screen recordings of AI agents in action (not mockups)
- Before/after with real numbers
- "I tried X so you don't have to" format
- Casual, slightly rough production (too polished = skipped)
- Series format ("Day N of..." builds returning viewers)
- Trending audio with relevant business content overlaid

## What Doesn't Work

- Corporate product videos repurposed as short-form
- No hook (starting with context before the interesting part)
- Text-only slides with no personality
- Trying to explain complex concepts in 30 seconds (make it a series)
- Asking for follows/likes (let the content earn it)

## Platform Differences

| Platform | Notes |
|----------|-------|
| TikTok | Most casual. Trending audio matters. Younger audience. Discovery-driven. |
| Instagram Reels | Slightly more polished. Hashtags matter. Existing audience + discovery. |
| YouTube Shorts | Feeds into YouTube subscriber funnel. Can reference longer videos. |

## Vendors

See `reference/channels.md` > Video section for current vendor contacts and rates.

## QA Checklist

Before approving a short-form video concept or script, verify:
- [ ] The hook lands in the first 1-3 seconds and the opening line is the most interesting part
- [ ] The script covers one idea only and fits the target runtime without rushing
- [ ] On-screen text and captions read cleanly on mobile and support muted viewing
- [ ] The beat list includes a visual change, cut, or new information every 2-3 seconds
- [ ] The CTA is native to the platform and not a forced "follow/like" ask
- [ ] No em dashes (---) anywhere in captions, on-screen text, or script. Zero exceptions.
- [ ] Platform-specific differences are called out when the same idea is reused on TikTok, Reels, and Shorts

## Working Document (Mandatory)

Every TikTok/Reels/Shorts script must be saved as a working document at:

`Efforts/Work/Create/tiktok/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/published), `platform` (TikTok/Reels/Shorts/All), `type` (video type), `content-idea` (if linked)
- Full script using the script template
- Hook, beats, payoff, caption, on-screen text
- Notes on production and assets

Create this document when drafting begins. Update `status` to `published` with the post URL when confirmed live.

## Publishing

When the user wants to publish, hand off to `x_System/Skills/marketing/post/SKILL.md` for posting via Blotato.

## Related

- `reference/channels.md` > Video
- `marketing/create/video/planning/youtube-script/SKILL.md` (for long-form source content)
- `marketing/create/instagram/SKILL.md` (for Reels specifically)
- `x_System/Skills/marketing/post/SKILL.md` (publishing)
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

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
