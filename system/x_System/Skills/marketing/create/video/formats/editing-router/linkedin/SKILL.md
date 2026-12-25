---
name: linkedin
description: LinkedIn video specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# LinkedIn Video

Platform skill for LinkedIn video posts. Loaded by `video` when LinkedIn is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1920x1080 (16:9), 1080x1080 (1:1), or 1080x1920 (9:16) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 128-192kbps |
| CRF | 20 |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Frame rate | 30fps |
| Audio level | -16 LUFS |

### FFmpeg Presets

```bash
# Landscape (16:9) - professional default
ffmpeg -i input.mp4 -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 192k -ar 48000 -movflags +faststart output.mp4

# Square (1:1) - maximum feed real estate
ffmpeg -i input.mp4 -vf "crop=ih:ih" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 192k -ar 48000 -movflags +faststart output.mp4

# Vertical (9:16) - LinkedIn Shorts-style (newer format)
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -movflags +faststart output.mp4
```

## Creative Direction

### LinkedIn Video vs Other Platforms

LinkedIn is a professional network. Video here must deliver professional value:
- Audience expects substance. Thought leadership, tutorials, industry insights.
- Production quality should be higher than TikTok, but authentic beats overproduced.
- 1:1 square format takes up the most feed real estate and performs well.
- The post text matters as much as the video (LinkedIn's algorithm indexes text).
- Comments drive reach. Engagement-prompting content wins.
- LinkedIn recently added vertical video feed (similar to Shorts/Reels). Growing fast.

### Content Types That Work

| Type | Length | Format |
|------|--------|--------|
| Quick tip / insight | 30-60s | 1:1 or 9:16, face-to-cam or screen recording |
| Product demo | 1-3 min | 16:9, screen recording with narration |
| Thought leadership | 1-2 min | 1:1, talking head with text overlays |
| Behind the scenes | 30-90s | 1:1 or 9:16, casual/authentic feel |
| Tutorial / how-to | 2-5 min | 16:9, screen recording with zooms |
| Customer story | 1-3 min | 16:9, interview or narrative format |

### Aspect Ratio Decision

| Content Type | Recommended | Why |
|-------------|-------------|-----|
| Screen recording / demo | 16:9 or 1:1 | Professional, shows UI clearly |
| Talking head | 1:1 square | Maximum feed real estate on desktop + mobile |
| Quick tip | 9:16 vertical | LinkedIn's vertical feed is growing, mobile-first |
| Product showcase | 1:1 square | Stands out in feed, works on all devices |

### Hook Patterns

- **Expertise hook**: "After 10 years building SaaS, here's the one thing nobody tells you about..." (establishes credibility immediately)
- **Contrarian take**: "Unpopular opinion: [widely held belief] is wrong. Here's why."
- **Data hook**: "We analyzed 1,000 [things]. The results were surprising."
- **Story hook**: "Last week a customer called me with a problem..." (narrative format)
- **Direct value**: "3 things that will save you 10 hours this week" (promise up front)

### Editing Style

- Clean, professional, but not corporate. Authentic > polished.
- Text overlays for key points (large, clean sans-serif)
- Subtle transitions (dissolve or cut, no flashy effects)
- Include your name/title in first 3 seconds (text overlay) for new viewers
- End card with CTA (follow, comment, check link in comments)

### Captions

**Required.** LinkedIn autoplay is muted. Most viewing happens during work hours on desktop.

- Style: clean, professional, readable
- Font: sans-serif, medium weight
- Position: center or lower-third
- Background: semi-transparent dark bar
- Full sentences preferred over karaoke-style (professional audience)
- SRT upload is supported (use for 16:9 content)

### Post Copy Pairing

LinkedIn text is critical for reach:
- First 2 lines visible above "see more". Make them count.
- Use line breaks and white space liberally
- Include 3-5 relevant hashtags at the end
- Ask a question at the end to drive comments
- Tag relevant people or companies (sparingly)
- Add a comment with the link (LinkedIn deprioritizes posts with links in the body)

### Pacing

- Slower than TikTok/Shorts. LinkedIn audience will watch if the content is valuable.
- 60-90s is the sweet spot for most content
- 2-3 minutes for tutorials and demos
- Visual change every 4-5 seconds (less frenetic than social)
- Let key points breathe. Pause on important statements.

## Loom-to-LinkedIn Pipeline

1. Determine format: quick tip (60s, 1:1), demo (2-3 min, 16:9), or insight (90s, 1:1)
2. Extract relevant segment or trim full recording
3. Reframe to chosen aspect ratio
4. Add name/title text overlay in opening seconds
5. Normalize audio to -16 LUFS
6. Add captions (SRT sidecar for 16:9, burn-in for 1:1 and 9:16)
7. Export at CRF 20 with faststart
8. Draft post copy to pair with the video

## QA Checklist

Before approving a LinkedIn video export, verify:
- [ ] The chosen aspect ratio fits the use case (1:1 for feed real estate, 16:9 for demos, 9:16 only when intentional)
- [ ] Runtime, file size, codec, and audio level all fit LinkedIn's native upload limits
- [ ] Opening seconds include context or name/title framing without wasting the hook
- [ ] Captions are delivered in the correct form for the aspect ratio and remain easy to read on desktop and mobile
- [ ] The paired post copy uses LinkedIn-native formatting and keeps any link out of the post body

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/x]] - if cross-posting, adjust tone (LinkedIn is more professional)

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
