---
name: video
description: Video editing and production. Raw footage to platform-optimized output for YouTube, Shorts, TikTok, Reels, X, LinkedIn. Caption text character caps come from the corresponding platform create skill, see marketing/create/reference/character-limits.md.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
argument-hint: [source URL or file path]
version: 1.1
last_updated: 2026-04-25
exportable: true
---

> **Credentials:** Use the configured secret store instead of reading plaintext files directly. If you use macOS Keychain (service `harness-secret`), read credentials via `x_System/Scripts/get-secret.sh <name>`. See [[Secrets Management]] for the canonical pattern.

# Video Editing

Takes raw source material and produces platform-optimized video. Routes to per-platform sub-skills for creative direction and specs.

## Caption Text Character Caps (Reference)

The video sub-skills (`video/{linkedin,reels,shorts,tiktok,x,youtube}`) cover technical specs (aspect ratio, frame rate, captions burned vs SRT). The **post caption text** that accompanies the video is governed by the platform create skill, not this video router.

Per-platform caption caps for accompanying video posts:

| Destination | Caption hard cap | Caption skill |
|---|---|---|
| LinkedIn | 3,000 | `marketing/create/linkedin` |
| X / Twitter | 280 free, 25,000 Premium | `marketing/create/tweet` |
| Instagram Reels | 2,200 | `marketing/create/instagram` |
| TikTok | 4,000 | `marketing/create/tiktok` |
| YouTube Shorts | 100 | `marketing/create/video/planning/youtube-script` (Shorts caption row) |
| YouTube long-form description | 5,000 | `marketing/create/video/planning/youtube-script` |

When publishing a video, the platform create skill enforces compose-time caption caps. The video sub-skill enforces video specs. Always verify both before handoff to `marketing/post`.

Source of truth: `marketing/create/reference/character-limits.md`.

Invoke: `/video-edit [source]` or triggered from marketing skill when video content is needed.

## Dependencies

- `x_System/Skills/marketing/create/video/formats/editing-router/youtube/SKILL.md` - YouTube long-form specs + creative direction
- `x_System/Skills/marketing/create/video/formats/editing-router/shorts/SKILL.md` - YouTube Shorts specs + creative direction
- `x_System/Skills/marketing/create/video/formats/editing-router/tiktok/SKILL.md` - TikTok specs + creative direction
- `x_System/Skills/marketing/create/video/formats/editing-router/reels/SKILL.md` - Instagram Reels specs + creative direction
- `x_System/Skills/marketing/create/video/formats/editing-router/x/SKILL.md` - X (Twitter) video specs + creative direction
- `x_System/Skills/marketing/create/video/formats/editing-router/linkedin/SKILL.md` - LinkedIn video specs + creative direction
- `x_System/Skills/comms/SKILL.md` - voice and tone for any copy/CTAs
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md` - delivery (upload finished videos)
- `x_System/Skills/utilities/transcribe/SKILL.md` - CANONICAL transcription. All audio and video transcription runs locally through whisper.cpp. Do not use the OpenAI Whisper API.

## Tools

- **FFmpeg**: `/opt/homebrew/bin/ffmpeg` (v8.0.1). All trimming, reframing, encoding, audio work.
- **FFprobe**: `/opt/homebrew/bin/ffprobe`. Metadata extraction. Always probe before editing.
- **yt-dlp**: `/opt/homebrew/bin/yt-dlp`. Download from Loom, YouTube, and other video hosts.
- **whisper.cpp**: `/opt/homebrew/bin/whisper-cli`, local on-device transcription. Produces plain text, SRT, VTT and JSON with timestamps. Follow `x_System/Skills/utilities/transcribe/SKILL.md`. Never a paid cloud speech API.
- **Pillow**: Subtitle frame rendering (FFmpeg lacks drawtext/subtitles filters in current build).

## Mode Selection

### White Glove (default)
Collaborative mode. Pauses at 3 decision points for user input:
1. **Post-Analyze**: present source metadata, transcript summary, suggested segments. Ask what platforms to target.
2. **Post-Plan**: present full edit plan (every cut, reframe, effect). User approves, modifies, or rejects.
3. **Post-Render**: present output verification (file sizes, dimensions, durations, sample frames). User confirms for delivery.

### Auto
Pattern-matched mode. Matches source characteristics against saved patterns from completed White Glove projects. Executes without pausing. Shows summary after completion. Only available after sufficient pattern data exists in state file.

## Workflow

### 1. INGEST
Accept source and normalize to local file(s) in working directory.

| Source Type | Method |
|-------------|--------|
| Local file | Copy to working dir |
| Loom URL | `yt-dlp -f 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]'` |
| YouTube URL | `yt-dlp -f 'bestvideo[height<=1080]+bestaudio/best'` |
| Google Drive | Download via Drive API skill |
| Multiple files | Catalog all in source/ subdirectory |
| Images/docs | Place in source/, flag as supplementary assets |

Working directory: `/tmp/marketing/create/video/{project-id}/` (project-id: `vid-YYYYMMDD-HHMMSS`)

### 2. ANALYZE
```bash
# Probe source
ffprobe -v quiet -print_format json -show_format -show_streams source/original.mp4

# Extract audio for Whisper
ffmpeg -i source/original.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 source/audio.wav

# If audio > 25MB, chunk into 10-min segments
ffmpeg -i source/audio.wav -f segment -segment_time 600 -c copy source/chunk_%03d.wav
```

Transcribe locally via whisper.cpp per `x_System/Skills/utilities/transcribe/SKILL.md` (see `reference/subtitle-patterns.md` for code). Analyze transcript for:
- Dead air at start/end (auto-trim candidates)
- Natural segment boundaries (topic shifts)
- High-energy moments (hook candidates for short-form)
- Total speaking time vs silence ratio

**White Glove**: Present analysis and ask which platforms to target.

### 3. PLAN
Load target platform sub-skill(s). Build edit plan (see `reference/workflow-templates.md` for schema).

For each target, determine: trim points, reframe strategy, subtitle approach, speed adjustments, audio normalization, fades. For short-form derivatives, identify best segments from transcript.

**White Glove**: Present edit plan for approval.

### 4. EDIT + RENDER
Execute FFmpeg commands (see `reference/ffmpeg-patterns.md`). Render order:
1. Apply universal edits (trim, normalize audio) to create clean master
2. Render long-form version first (YouTube)
3. Extract short-form segments
4. Reframe short segments to 9:16
5. Burn subtitles on short-form (see `reference/subtitle-patterns.md`)
6. Apply platform-specific encoding

### 5. VERIFY
```bash
# Verify each output matches platform specs
ffprobe -v error -show_entries stream=width,height,codec_name -show_entries format=duration,size -of json output/{platform}.mp4
```

Check resolution, duration limits, file size limits, audio presence.

**White Glove**: Present verification results.

### 6. DELIVER
Upload to Google Drive (personal account: you@personal.example) via google-drive-api skill. Use platform-specific subfolders:

| Platform | Drive folder |
|----------|-------------|
| YouTube (long-form) | `Efforts/Work/Video/YouTube/` |
| YouTube Shorts | `Efforts/Work/Video/YouTube Shorts/` |
| TikTok | `Efforts/Work/Video/TikTok/` |
| Instagram Reels | `Efforts/Work/Video/Reels/` |
| X (Twitter) | `Efforts/Work/Video/X/` |
| LinkedIn | `Efforts/Work/Video/LinkedIn/` |

Create the subfolder if it doesn't exist. Set sharing to "anyone with link can view". Return shareable links for each render. Update state file.

## State

File: `x_System/Assistant/marketing/create/video/_state.json`

Tracks completed projects (id, source description, status, platforms, dates) and auto-mode patterns. See `reference/workflow-templates.md` for schema.

## Rules

- ALWAYS probe with ffprobe before any FFmpeg operation
- ALWAYS transcribe before planning edits (transcript informs cut points)
- NEVER overwrite source files. All edits produce new output files.
- NEVER render without user approval in White Glove mode
- Use hardware acceleration (VideoToolbox) for large files when available
- Audio normalization target: -16 LUFS (YouTube), -14 LUFS (social short-form)
- All FFmpeg commands use `-movflags +faststart` for web-optimized MP4
- Clean up `/tmp/marketing/create/video/` working directories after delivery (keep edit plan JSON)

## QA Checklist

Before delivering edited video assets, verify:
- [ ] The source was probed with ffprobe and transcribed before editorial decisions were locked
- [ ] The correct platform sub-skill was applied for every requested output target
- [ ] No source file was overwritten and all outputs are versioned or clearly named derivatives
- [ ] Captions, audio normalization, aspect ratio, and duration match each platform spec
- [ ] The finished exports open cleanly, start fast, and are paired with the expected caption/thumbnail sidecars when applicable
- [ ] Delivery artifacts and `_state.json` were updated so the project can be resumed later without ambiguity
- [ ] Design audit passed on thumbnail and key frames (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit; no critical issues)
- [ ] Any generated thumbnail, frame mockup, or screen-based visual keeps UI only on the actual visible display surface, never on lids, bezels, backs, or other impossible surfaces
- [ ] For YourProduct content: Easter egg check passed. High-quality video ideally one per main scene, fast production at least one, count and locations named in the report. Canonical rule: `x_System/Skills/marketing/create/reference/product-easter-eggs.md`

## Related

- [[marketing]] - parent meta-skill, routes video actions here
- [[marketing/create/video/formats/editing-router/youtube]] - YouTube long-form platform skill
- [[marketing/create/video/formats/editing-router/shorts]] - YouTube Shorts platform skill
- [[marketing/create/video/formats/editing-router/tiktok]] - TikTok platform skill
- [[marketing/create/video/formats/editing-router/reels]] - Instagram Reels platform skill
- [[marketing/create/video/formats/editing-router/x]] - X (Twitter) platform skill
- [[marketing/create/video/formats/editing-router/linkedin]] - LinkedIn platform skill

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
