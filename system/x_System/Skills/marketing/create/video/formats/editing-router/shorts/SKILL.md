---
name: shorts
description: YouTube Shorts specs, creative direction, and editing patterns.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# YouTube Shorts

Platform skill for YouTube Shorts. Loaded by `video` when Shorts is a target platform.

## Technical Specs

| Property | Value |
|----------|-------|
| Resolution | 1080x1920 (9:16) |
| Codec | H.264 (libx264) |
| Container | MP4 |
| Audio | AAC 128kbps, 48kHz |
| CRF | 20 |
| Limits | Length, file size and encoding come from `_contracts/platform-rules.json` (sources in `reference/platform-rules.md`). Never copy a limit here. Check a cut with `_contracts/scripts/platform_fit_qa.py`. |
| Frame rate | 30fps |
| Audio level | -14 LUFS |

### FFmpeg Preset

```bash
# Reframe + encode
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -t 60 -movflags +faststart output.mp4
```

## Creative Direction

### Editing Beats (30-60s)

| Beat | Time | Purpose |
|------|------|---------|
| Hook | 0-3s | Pattern interrupt. Outcome first, surprising claim, or mid-action start. |
| Setup | 3-8s | Quick context. What are we looking at, why care. |
| Payload | 8-45s | The content. New visual or info every 3-5 seconds. Keep moving. |
| Payoff | 45-55s | The result, the punchline, the proof. |
| CTA | 55-60s | One ask: subscribe, try it, watch the full video. |

### Hook Patterns

- **Outcome first**: "I just automated my entire video pipeline in 10 minutes." (then show how)
- **Question hook**: "What happens when you give Claude a video file?" (then demonstrate)
- **Mid-action**: Start in the middle of the demo, most exciting moment. Context after.
- **Contrast**: "Before: 3 hours in Premiere. After: one command." (split screen)

### Segment Selection

When deriving Shorts from a longer video, pick segments based on:
1. Highest-energy transcript moments (exclamations, revelations)
2. Visual "wow" moments (demo results, before/after)
3. Self-contained explanations (don't need prior context)
4. Strong natural hook at segment start

### Reframe Strategy

| Method | When to Use |
|--------|-------------|
| Center crop | Default. Works for talking head, simple screen recordings |
| Blur background | Screen recording where cropping loses important UI. Full video scaled down, blurred fill behind |
| Pan/follow | Active cursor movement. Pan the crop window to follow the action |

### Captions

**Required.** 80%+ of Shorts viewers watch with sound off.

- Style: large, bold, centered text
- Display: 2-3 words at a time (karaoke rhythm)
- Font: bold sans-serif, white with black outline or shadow
- Position: center of frame (not lower-third)
- Timing: match speech rhythm exactly, not ahead or behind
- Generate from Whisper word-level timestamps for precise timing

### Pacing

- No dead space. Every second counts in 60s.
- Jump cuts between sentences (remove all pauses)
- Speed up slow moments to 1.25-1.5x if needed
- Visual change every 2-3 seconds minimum

## Loom-to-Shorts Pipeline

1. Analyze transcript, identify best 45-55s segment
2. Extract segment with frame-accurate trim
3. Reframe to 9:16 (center crop or blur-bg based on content)
4. Speed up to fit 60s if segment is slightly over
5. Normalize audio to -14 LUFS
6. Burn captions (large, bold, karaoke-style)
7. Add 0.5s fade-in, hard cut at end (no fade-out on Shorts)
8. Export at CRF 20 with faststart

## QA Checklist

Before approving a Shorts export, verify:
- [ ] No dead space. A Short can run up to 3 minutes (rules file), but a Short over 1 minute with any copyright claim is blocked, so use only licensed music
- [ ] The selected segment reaches the core payoff quickly and keeps momentum throughout
- [ ] Captions are large, word-timed correctly, and readable against the footage
- [ ] Reframing keeps the primary subject centered and avoids awkward crops on key moments
- [ ] The export opens cleanly, matches 9:16 specs, and ends decisively without a soft fade-out

## Related

- [[video]] - parent engine skill
- [[marketing/create/video/formats/editing-router/youtube]] - long-form source, often derives Shorts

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
