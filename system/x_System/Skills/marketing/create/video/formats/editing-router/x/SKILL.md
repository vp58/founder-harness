---
name: x
description: X (Twitter) video specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# X (Twitter) Video

Platform skill for X video posts. Loaded by `video` when X is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1920x1080 (16:9) or 1080x1920 (9:16) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 128kbps |
| CRF | 20 |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Frame rate | 30 or 60fps |
| Audio level | -14 LUFS |

### FFmpeg Presets

```bash
# Landscape (16:9) - default for screen recordings, demos
ffmpeg -i input.mp4 -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -t 140 -movflags +faststart output.mp4

# Vertical (9:16) - for mobile-first content
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -t 140 -movflags +faststart output.mp4
```

## Creative Direction

### X Video vs Other Platforms

X video lives in a feed of text posts. Key differences:
- Video competes with text, not other video. Must justify being a video over a tweet.
- Landscape (16:9) is more common on X than other platforms. Vertical works but isn't native.
- Short is better. 30-60s outperforms longer content. The 140s limit enforces discipline.
- The tweet text IS part of the content. Strong tweet copy + video is the format.
- Quote-tweet loops drive massive reach. Make content people want to QT with their take.

### When to Use Video on X

- **Screen recordings**: showing a product, demo, or workflow (X audience loves "watch me build this")
- **Hot takes with proof**: "Everyone says X. Here's why that's wrong." + video evidence
- **Before/after**: transformation content, visual proof
- **Tutorials under 60s**: fast, dense, no fluff
- **Reaction/commentary**: face-to-cam response to trending topic

### Aspect Ratio Decision

| Content Type | Recommended | Why |
|-------------|-------------|-----|
| Screen recording / demo | 16:9 landscape | Native format, no reframe needed, X displays well |
| Talking head | 16:9 or 1:1 | X feed favors wider formats |
| Repurposed Short/Reel | 9:16 vertical | Acceptable but not optimal on X |
| Product showcase | 16:9 or 1:1 | Clean, professional feel |

### Hook Patterns

- **Tweet IS the hook**: "I automated my entire video pipeline. Here's the 60-second walkthrough." The video doesn't need its own hook if the tweet does the job.
- **Start with the result**: First frame shows the finished product, then walk through how
- **Pattern interrupt**: Unexpected visual in first 2 seconds (before autoplay captures attention)
- **No intros, no logos**: Get to the content immediately

### Captions

**Strongly recommended.** X autoplay is muted by default.

- Style: clean, readable, not as large as TikTok
- Position: lower-third or center
- Background: subtle semi-transparent bar
- Keep it professional. X audience skews toward tech/business.
- SRT upload is supported (preferred over burn-in for 16:9 content)

For 16:9 content: SRT sidecar preferred (X supports uploaded captions)
For 9:16 content: burn-in recommended (vertical autoplay is muted)

### Pacing

- Dense information delivery. X users are scanners.
- 30-60s sweet spot. Under 30s can feel rushed. Over 90s loses most viewers.
- Jump cuts between key moments. No transitions, no filler.
- If screen recording: zoom into relevant areas, don't show full screen for long
- Speed up boring parts to 1.5-2x rather than cutting them

### Tweet Copy Pairing

The tweet text is critical. Video performs based on the tweet as much as the content.

- Lead with outcome or insight, not "I made a video about..."
- Use line breaks for readability
- End with a question or prompt that drives replies
- Thread format works: tweet 1 = hook + video, tweet 2-N = context/details
- For live posting after approval, use `x_System/Skills/utilities/api/x-api/SKILL.md` (official X API, OAuth 1.0a static keys, dry run default)

## Loom-to-X Pipeline

1. Select best 30-60s segment (or compress full demo to < 140s)
2. Keep 16:9 for screen recordings (no reframe needed)
3. Trim dead air, speed up slow sections
4. Normalize audio to -14 LUFS
5. Add captions (SRT sidecar for 16:9, burn-in for 9:16)
6. Export at CRF 20 with faststart
7. Draft tweet copy to pair with the video

## QA Checklist

Before approving an X video export, verify:
- [ ] Runtime checked with `platform_fit_qa.py`: the posting relay still lists 140 seconds for X, so a longer video skips X until a test post settles it (never cut a new version for X)
- [ ] File size, codec, frame rate, and audio level fit X upload constraints
- [ ] The first seconds show the payoff immediately and do not bury the hook in setup
- [ ] Caption delivery matches the format (SRT for 16:9, burn-in for 9:16) and remains readable on mobile
- [ ] The paired tweet text leads with the outcome and is strong enough to carry the video's distribution

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/shorts]] - if repurposing same clip for YouTube

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.



## Optional video catalog

Cataloging is off until the owner enables it. When enabled, catalog each new video in the same turn it is delivered. Save the master in the owner's designated storage (never git or owner-pages hosting), add a record to the video catalog, and include the skill, model, tools, what changed and the session link. Publish entries or post the video and links to the designated channel only with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
