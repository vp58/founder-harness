---
name: reels
description: Instagram Reels specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# Instagram Reels

Platform skill for Instagram Reels. Loaded by `video` when Reels is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1920 (9:16) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 128kbps |
| CRF | 20 |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Stories | A 9:16 cut longer than 60 seconds still posts as a Story: `_contracts/scripts/story_split.py` cuts it losslessly into parts of 60 seconds or less, posted in order. |
| Frame rate | 30fps |
| Audio level | -14 LUFS |

### FFmpeg Preset

```bash
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -t 90 -movflags +faststart output.mp4
```

## Creative Direction

### Reels vs TikTok vs Shorts

Reels sits between TikTok's rawness and YouTube's polish:
- More curated and visually polished than TikTok
- Instagram audience expects higher production quality
- Clean aesthetic matters (brand-consistent colors, fonts)
- Professional but not corporate
- Cover frame matters (appears on profile grid)

### Hook Patterns

- **Visual hook**: Start with the most visually striking moment
- **Before/after**: Transformation content performs exceptionally well
- **"How to" in text**: Big text overlay "How to [do X] in [time]"
- **Smooth start**: Unlike TikTok's jarring starts, Reels can have a brief (1s) visual intro beat

### Editing Style

- Smooth transitions preferred over hard jump cuts
- Consistent color grading (Instagram is a visual platform)
- Clean text overlays with brand-consistent fonts
- More "produced" feeling than TikTok, less than YouTube
- B-roll and cutaways add production value

### Captions

**Recommended** (not as critical as TikTok/Shorts since Instagram has built-in caption stickers).

- Style: clean, modern sans-serif
- Size: medium (not as large as TikTok)
- Position: center or lower-third
- Background: semi-transparent pill or subtle shadow
- Color: brand-consistent (white on dark content, dark on light)

### Safe Zones

Instagram's UI overlays:
- **Bottom 20%**: username, caption, music, buttons
- **Right side**: like, comment, share, save buttons
- Keep key content in the center-upper 75% of frame

### Cover Frame

Important for Instagram: the cover frame appears on the profile grid.
- Select a visually strong frame (or generate a custom thumbnail)
- Should look good as a 1080x1080 crop (grid view is square)
- Text on cover frame should be readable at thumbnail size
- Consistent style across Reels builds brand recognition

### CTA Patterns

- "Save this for later" (save is the highest-value engagement on IG)
- "Share with someone who needs this"
- "Link in bio" for external traffic
- "Follow for more [topic]"
- Avoid "like and comment" (lower value than saves/shares)

### Pacing

- 15-30s: quick tips, single idea
- 30-60s: tutorials, how-tos
- 60-90s: deeper content, multi-step processes
- Visual change every 3-4 seconds (slightly slower than TikTok)
- Smooth, intentional pacing over frenetic cuts

## Loom-to-Reels Pipeline

1. Select best 30-60s segment (or edit full video to < 90s)
2. Extract with frame-accurate trim
3. Reframe to 9:16 (center crop or blur-bg)
4. Normalize audio to -14 LUFS
5. Burn clean captions (modern style, respect safe zones)
6. Gentle fade-in (0.3s), clean ending
7. Select or generate cover frame
8. Export at CRF 20 with faststart

## QA Checklist

Before approving a Reels export, verify:
- [ ] The clip is framed for 9:16 with safe zones respected for captions and UI chrome
- [ ] The pacing feels polished and intentional without losing the quick-start energy Reels needs
- [ ] Burned captions are clean, readable, and visually more refined than the TikTok treatment
- [ ] A strong cover frame exists and still reads well in the grid view
- [ ] Runtime, audio, and export settings fit Instagram Reels constraints

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/shorts]] - similar format, rawer creative direction
- [[marketing/create/video/formats/editing-router/tiktok]] - similar format, most raw creative direction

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
