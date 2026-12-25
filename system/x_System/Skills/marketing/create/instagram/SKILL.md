---
name: instagram
description: Instagram post, carousel, and story creation. Enforces hard caption character cap (2,200) at compose time per marketing/create/reference/character-limits.md.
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

# Sub-skill: Instagram Posts

## P0: Build from researched winners, never agent judgment

Base each draft on researched examples of successful posts, including their frameworks, language patterns, structure and hooks. Adapt proven elements to the topic and the brand's voice.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Every element (hook, line two, body structure, list, CTA, length) traces to a named winner. No invented hooks, angles or elements.
- Match the winner's full length and structure (line count, paragraphs, lists, video, CTA, links), not a shortened version.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


Create Instagram feed posts, carousels, and stories. Use the appropriate brand or personal account according to the current channel strategy. Include only products in the approved active lineup and exclude retired products.

## Hard Character Cap (Compose-Time Enforcement)

| Surface | Hard cap | Compose to | Fold |
|---|---|---|---|
| **Feed caption** | **2,200** | **2,150** (50-char buffer) | ~125 chars before "more" |
| **Reels caption** | **2,200** | 2,150 | ~55 chars before truncation |
| Comment | 2,200 | 2,150 | n/a |
| Bio | 150 | 145 | n/a |

### After every draft (initial AND every revision):

1. Run exact byte count: `echo -n "$CAPTION" | wc -c`
2. If count > 2,150: redraft tighter. Do NOT present an over-cap caption.
3. Hashtags count toward the 2,200 limit. If using 5-15 hashtags, allocate ~250 chars for them and compose body to ~1,900 max.
4. Record verified count in working doc YAML frontmatter:
   ```yaml
   char-count: N
   char-cap: 2200
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-04-25)
   ```

### Failure mode

A caption that exceeds 2,200 chars is a research note, not a caption. Tighten or break into a carousel where each slide carries part of the load.

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/instagram/` for the last 10 days of posts. Read them. Note topics, hooks, and visual styles to avoid repeating.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-facts.md` (for brand colors, resolve from registry)

## Post Types

| Type | Format | Dimensions | Use for |
|------|--------|-----------|---------|
| Single image | Photo or graphic + caption | 1080x1080 | Announcements, quotes, behind-the-scenes |
| Carousel | 2-10 slides + caption | 1080x1080 per slide | Tutorials, listicles, deep dives, case studies |
| Reel | Short video | 1080x1920 | See `create/tiktok/SKILL.md` |
| Story | Ephemeral (24hr) | 1080x1920 | Polls, quick updates, link shares, event promotion |

## Single Image Post

### Caption Structure
```
[HOOK: First line. Must work before the "more" fold. 1 sentence.]

[BODY: 2-4 short paragraphs. The value, the insight, the context.]

[CTA: Question, invitation to save/share, or "Link in bio."]

.
.
.

#hashtag1 #hashtag2 #hashtag3 #hashtag4 #hashtag5
```

### Caption Rules
- Hook in first line (visible before "more" tap)
- 150-300 words (Instagram allows 2200 chars max)
- Line breaks between paragraphs
- Hashtags: 5-15, separated from caption by dot breaks
- Mix of broad (#AIautomation) and niche (#complianceops) hashtags
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- CTA: "Save this for later" performs well on educational content

## Carousel Post

### Slide Structure
```
Slide 1: [HOOK/TITLE: Bold statement or question. This is the thumbnail.]
Slide 2: [CONTEXT: Why this matters. Set up the problem.]
Slide 3-8: [CONTENT: One point per slide. Big text, minimal words.]
Slide 9: [SUMMARY: Key takeaway in one sentence.]
Slide 10: [CTA: Follow, save, share, or visit link in bio.]
```

### Carousel Design Rules
- One idea per slide
- Maximum 30-40 words per slide
- Use brand fonts (Cal Sans for headers, Poppins for body)
- Brand colors: YourCompany blue (#2962FF)
- Background: clean, high contrast, readable
- Consistent visual style across all slides
- Swipe indicator on slide 1 (arrow or "swipe" text)

## Story

### Types
| Type | Content | Interactive Element |
|------|---------|-------------------|
| Poll | Quick question about AI, ops, or tools | Poll sticker |
| This or That | Two options | Quiz sticker |
| Behind the scenes | Office, agent in action, WIP | None or question box |
| Link share | Blog post, YouTube video, product page | Link sticker |
| Event promo | Webinar, conference, launch | Countdown sticker |
| Testimonial | Customer quote card | None |

### Story Rules
- 1080x1920 vertical
- Text must fit within safe zone (not too close to edges)
- Branded templates for consistency
- Disappears in 24 hours (save important ones to Highlights)
- One clear message per story frame

## Visual Guidelines

- Product: YourCompany blue (#2962FF) primary, white backgrounds, product screenshots
- Personal: more casual, behind-the-scenes aesthetic
- No stock photos. Real screenshots, real workspaces, real people.
- Text on images: high contrast, readable at phone size

## Images

**No placeholders or editable elements.** Every generated image must be 100% complete and final. Never generate images with placeholder zones, empty areas for user-added content, or any element requiring manual editing. If a concept calls for a real photo, use a stylized abstract representation instead.

Generate all Instagram assets via the **image generation skill** (`marketing/create/image/SKILL.md`).

The `image` skill handles:
- Model selection
- API authentication
- Aspect ratio management (1:1 for feed, 9:16 for stories/reels)
- `crop_and_resize` (ensuring exact dimensions)

**Instagram-specific dimensions:**
- Feed post: **1080x1080** (1:1) or **1080x1350** (4:5 portrait for maximum feed space)
- Stories/Reels: **1080x1920** (9:16 vertical)

**Never reuse images from other platforms.** LinkedIn images (4:5 portrait) and X/Twitter images (16:9 landscape) have different compositions optimized for their feeds. Always generate Instagram-native images at the correct dimensions. See `marketing/post/SKILL.md` for the full platform dimension table.

**Prompting:**
When calling the image skill, use the [prompt structure](../image/SKILL.md#prompt-structure-for-editorial-brand-images) defined there.
- **Subject**: Specific scene description as if directing a photographer.
- **Style**: Clean editorial photography, flat design, or product mockup.
- **Aspect Ratio**: Always specify "1:1 aspect ratio" (feed) or "9:16 aspect ratio" (stories/reels) in both the prompt text and the `imageConfig` parameters.

**Storage:**
Generate to `/tmp/`, then upload to Google Drive via the `google-drive-api` skill under `Efforts/Work/Images/` if not for a specific web project. Do not save images to the vault.

### Media option: page scroll recording video

Alongside generated images, an Instagram post or Reel can be a **page scroll recording**: build a page for the idea locally or on an approved site, record a smooth scroll of it, and publish the recording as native video only with the owner's approval. Best when the idea is visual or long (gallery, progression, teardown, data page).

Instagram spec: feed 4:5 at 1080x1350, 15 to 60s. Reels and Stories 9:16 at 1080x1920, 15 to 30s, using `--mobile`. Silent autoplay, so the page must read without sound.

```
python3 x_System/Skills/marketing/create/video/formats/page-scroll-recording/record_page_scroll.py \
  --url <page url> --mobile --duration 15 --out <path>.mp4
```

Open question: the 9:16 vertical variant is untested. It needs a real mobile-viewport recording, not a crop of the desktop capture, and desktop-built pages reflow very long at 1080x1920.

Format note, specs and open questions: `Efforts/Personal/Brand/Page Scroll Recording - Social Video Format.md`. This adds a media type only. Posting approval gates are unchanged.

## What Works on Instagram

- Carousels (highest save rate, algorithm favors saves)
- Educational content that people bookmark
- Behind-the-scenes of building with AI
- Real screenshots of agents working
- Consistent posting cadence (3-5x/week)
- Stories for engagement (polls, questions)

## What Doesn't Work

- Text-heavy single images
- Corporate announcements without visual interest
- Posting without a caption strategy
- Inconsistent visual branding
- Ignoring stories (they drive engagement on feed posts)

## QA Checklist

Before shipping Instagram content, verify:
- [ ] The format matches the goal: feed post, carousel, story, or Reel handoff
- [ ] The first line of the caption works before the fold and the CTA matches Instagram behavior
- [ ] Carousel slides progress cleanly from hook to payoff without repetitive filler
- [ ] The asset is visually consistent with the brand and not too text-heavy for mobile
- [ ] Story text, captions, and overlays respect mobile safe zones and remain legible
- [ ] No em dashes (---) anywhere in captions, overlays, or on-image text. Zero exceptions.
- [ ] The post gives viewers a reason to save, share, reply, or DM instead of only passively liking
- [ ] Design audit passed on generated images (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit; no critical issues)
- [ ] Any screenshot, mockup, or device-based image keeps UI only on the actual visible screen area, never on lids, bezels, backs, keyboards, or other impossible surfaces

## Working Document (Mandatory)

Every Instagram post must be saved as a working document at:

`Efforts/Work/Create/instagram/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/published), `platform: Instagram`, `type` (feed/carousel/story/reel), `content-idea` (if linked), `images` (Drive links)
- Full caption copy
- Carousel slide content (if applicable)
- Image/asset links and notes

## Publishing

When the user wants to publish, hand off to `x_System/Skills/marketing/post/SKILL.md` for posting via Blotato.

Create this document when drafting begins. Update `status` to `published` with the post URL when confirmed live.

## Related

- `reference/channels.md`
- `marketing/create/tiktok/SKILL.md` (for Reels)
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
