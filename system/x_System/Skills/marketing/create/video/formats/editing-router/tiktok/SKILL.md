---
name: tiktok
description: TikTok video specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# TikTok

Platform skill for TikTok. Loaded by `video` when TikTok is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1920 (9:16) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 128kbps |
| CRF | 22 |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Frame rate | 30fps |
| Audio level | -14 LUFS |

### FFmpeg Preset

```bash
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -preset slow -crf 22 -c:a aac -b:a 128k -ar 48000 -movflags +faststart output.mp4
```

## Creative Direction

### TikTok vs Shorts/Reels

TikTok rewards content that feels **native and authentic**, not polished ads. Key differences:
- Less polished, more raw and personal
- Trend-aware (sounds, formats, memes matter)
- Conversational tone beats professional tone
- Engagement bait is expected and effective (comments, stitches, duets)
- Longer content is increasingly rewarded (60-90s performs well)

### Hook Patterns

- **"Wait for it"**: Build tension toward a reveal
- **"POV"**: Frame as a point-of-view scenario
- **Direct address**: "You need to see this." (eye contact, urgency)
- **Screen recording native**: Just start doing the thing, no intro. Viewers feel like they're watching over your shoulder.
- **Text overlay hook**: Big text on screen in first frame, before you start speaking

### Editing Style

- Quick cuts, minimal transitions (hard cuts preferred)
- Text overlays for emphasis (not just subtitles, but commentary text)
- Sound effects on key moments (whoosh, ding, etc.) if appropriate
- No intros, no outros, no logos
- Loop-friendly endings (last frame connects to first for replay)

### Captions

**Required.** Same rules as Shorts but with TikTok-specific styling:

- Style: bold, slightly larger than Shorts
- Color: white with heavy shadow, or highlighted words in accent color
- Position: center, avoiding TikTok's UI safe zones (bottom 15% has description/buttons, top 10% has following/search)
- Karaoke-style word highlighting is the current meta

### Safe Zones

TikTok's UI overlays cover parts of the frame:
- **Top 10%**: search, following tabs
- **Right side**: like, comment, share, music buttons
- **Bottom 15%**: username, description, music ticker
- Keep critical content (faces, text) in the center 70% of frame

### Engagement Optimization

- End with a question or prompt that drives comments
- "Stitch this if..." or "Duet this with your reaction"
- Pin a comment with additional context or CTA
- Reply to comments with video (separate content piece)

### Pacing

- First 1-2 seconds decide if viewer swipes
- New information or visual change every 2-3 seconds
- 30-60s is the sweet spot for most content
- 60-90s for tutorials/demos that need space

## Loom-to-TikTok Pipeline

1. Select most engaging 30-60s segment from transcript
2. Extract with frame-accurate trim
3. Reframe to 9:16 (center crop default, consider safe zones)
4. Normalize audio to -14 LUFS
5. Burn captions (bold, karaoke-style, respect safe zones)
6. No fade-in or fade-out (hard start, hard stop)
7. Consider loop: if possible, make last frame transition to first
8. Use the finalize step's platform-safe master as is (no second export), then run `platform_fit_qa.py` on it

## QA Checklist

Before approving a TikTok export, verify:
- [ ] The cut is truly vertical-first and framed safely for TikTok UI overlays
- [ ] The first 1-2 seconds are the strongest visual or line in the clip
- [ ] Burned captions are bold, readable, and timed tightly to speech
- [ ] The edit feels native, not like a polished ad awkwardly reposted to TikTok
- [ ] Export settings, file size, and hard-start / hard-stop behavior match the platform rules

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/shorts]] - similar format, different creative direction
- [[marketing/create/video/formats/editing-router/reels]] - similar format, different creative direction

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
