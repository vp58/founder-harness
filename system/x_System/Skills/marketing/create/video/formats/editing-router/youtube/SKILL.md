---
name: youtube
description: YouTube long-form video specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# YouTube Long-Form

Platform skill for YouTube long-form video. Loaded by `video` when YouTube is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1920x1080 (16:9) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 192kbps, 48kHz stereo |
| CRF | 18 (high quality) |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Frame rate | Match source (24/30/60fps) |
| Audio level | -16 LUFS |

### FFmpeg Preset

```bash
ffmpeg -i input.mp4 -c:v libx264 -preset slow -crf 18 -c:a aac -b:a 192k -ar 48000 -movflags +faststart output.mp4
```

## Creative Direction

### Editing Beats

| Section | % of Total | Purpose |
|---------|-----------|---------|
| Hook | 0-2% | Grab attention, state the promise. No logos, no intros. |
| Setup | 2-10% | Context, stakes, who this is for |
| Content blocks | 10-85% | 3-5 segments, each with its own mini-arc. New visual every 5-7s for screen recordings. |
| Proof | 85-93% | Numbers, before/after, demo result |
| CTA | 93-100% | One clear next step (subscribe, try it, watch next) |

### Pacing

- Talking head / screen recording: cut every 3-5 seconds of B-roll or zooms to maintain visual interest
- Remove all "ums", long pauses, false starts
- Speed up transitions between topics (jump cuts acceptable on YouTube)
- Total length sweet spot: 5-12 minutes for discoverability, 3-5 for tutorials

### Screen Recording Enhancements

- Zoom into UI elements being discussed (1.3-1.5x zoom, smooth pan)
- Highlight cursor area or click targets
- PIP webcam in corner when explaining concepts (toggle full-screen for demos)
- Add chapter markers via timestamps in description

### Captions

- NOT burned in (YouTube has auto-captions and allows SRT upload)
- Generate SRT file and include as sidecar for upload
- Exception: if video has music or multiple speakers, burn in for clarity

### Thumbnail

- 1280x720 PNG, separate file
- High contrast, readable at small size
- Face + emotion + 3-4 words of text
- Use image-gen skill or manual design

### SEO

- Title: front-load keyword, keep under 60 chars
- Description: first 2 lines visible above fold, include links
- Tags: 5-10 relevant tags
- Chapter timestamps in description (auto-creates chapters)

## Loom-to-YouTube Pipeline

Standard flow for turning a Loom screen recording into a YouTube video:

1. Trim dead air (start/end)
2. Normalize audio to -16 LUFS
3. Add zoom/pan effects on key UI moments
4. Generate SRT transcript (sidecar, not burned)
5. Extract thumbnail frame (or generate custom)
6. Export at CRF 18 with faststart
7. Package: MP4 + SRT + thumbnail PNG

## QA Checklist

Before approving a YouTube long-form export, verify:
- [ ] The hook starts immediately and no branded intro or logo animation delays the value
- [ ] The final package includes MP4, SRT, and thumbnail PNG as expected
- [ ] Audio, bitrate, and frame rate preserve source quality without unnecessary bloat
- [ ] The title, description, tags, and chapter timestamps are complete and aligned with the video's actual sections
- [ ] The thumbnail is readable at small size and visually matches the promise of the title

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/shorts]] - short-form derivative from same source

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.



## Video Lab catalog (optional)

Cataloging is off until the owner enables it. When enabled, archive the master in the approved storage location (never git or page hosting) at delivery. Record the skill, model, tools, changes and session link in the configured catalog. Upload, publish or share the video and links only with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
