# Workflow Templates

## Working Directory Structure

```
/tmp/marketing/create/video/{project-id}/
  edit-plan.json              # The edit plan (central artifact)
  source/
    original.mp4              # Source file (or downloaded)
    audio.wav                 # Extracted audio (16kHz mono)
    chunk_000.wav             # Audio chunks (if source > 25MB)
  transcript/
    transcript.srt            # SRT subtitles
    transcript.vtt            # WebVTT subtitles
    transcript.json           # Verbose JSON with word timestamps
    transcript.txt            # Plain text transcript
  output/
    youtube.mp4               # YouTube long-form render
    shorts.mp4                # YouTube Shorts render
    tiktok.mp4                # TikTok render
    reels.mp4                 # Instagram Reels render
    thumbnail.png             # YouTube thumbnail (if applicable)
  temp/
    master_clean.mp4          # Trimmed + normalized master (intermediate)
    subtitle_frames/          # Pillow-rendered subtitle PNGs
    clips/                    # Extracted segments for short-form
```

Project ID format: `vid-YYYYMMDD-HHMMSS`

## Edit Plan Schema (edit-plan.json)

```json
{
  "project_id": "vid-20260228-143000",
  "mode": "white-glove",
  "status": "analyzing",

  "source": {
    "type": "loom",
    "url": "https://www.loom.com/share/abc123",
    "path": "/tmp/marketing/create/video/vid-20260228-143000/source/original.mp4",
    "duration_s": 324.5,
    "resolution": "1920x1080",
    "fps": 30,
    "codec": "h264",
    "audio_channels": 1,
    "audio_sample_rate": 48000,
    "file_size_mb": 45.2
  },

  "analysis": {
    "dead_air_start_s": 4.2,
    "dead_air_end_s": 2.1,
    "speaking_time_s": 298.5,
    "silence_ratio": 0.08,
    "segment_boundaries": [
      {"time_s": 0, "topic": "Intro"},
      {"time_s": 45, "topic": "Feature walkthrough"},
      {"time_s": 180, "topic": "Demo"},
      {"time_s": 290, "topic": "Wrap up"}
    ],
    "hook_candidates": [
      {"start_s": 48, "end_s": 55, "text": "Watch what happens when I click this...", "score": 0.9},
      {"start_s": 185, "end_s": 195, "text": "This is the part that blew my mind.", "score": 0.85}
    ]
  },

  "transcript": {
    "srt_path": "/tmp/marketing/create/video/vid-20260228-143000/transcript/transcript.srt",
    "text_path": "/tmp/marketing/create/video/vid-20260228-143000/transcript/transcript.txt",
    "word_count": 1250,
    "language": "en"
  },

  "targets": [
    {
      "platform": "youtube",
      "status": "pending",
      "output_path": "/tmp/marketing/create/video/vid-20260228-143000/output/youtube.mp4"
    },
    {
      "platform": "shorts",
      "status": "pending",
      "output_path": "/tmp/marketing/create/video/vid-20260228-143000/output/shorts.mp4",
      "segment": {"start_s": 45, "end_s": 100, "reason": "Best hook + feature demo"}
    }
  ],

  "edits": [
    {
      "id": 1,
      "type": "trim",
      "description": "Remove dead air at start",
      "params": {"start_s": 4.2},
      "applied": false
    },
    {
      "id": 2,
      "type": "trim",
      "description": "Remove dead air at end",
      "params": {"end_s": -2.1},
      "applied": false
    },
    {
      "id": 3,
      "type": "audio-normalize",
      "description": "Normalize to -16 LUFS",
      "params": {"target_lufs": -16},
      "applied": false
    },
    {
      "id": 4,
      "type": "reframe",
      "description": "Center crop to 9:16 for Shorts",
      "params": {"method": "center-crop", "target": "shorts"},
      "applied": false
    },
    {
      "id": 5,
      "type": "subtitle",
      "description": "Burn captions for Shorts",
      "params": {"style": "short-form", "target": "shorts"},
      "applied": false
    }
  ],

  "style": {
    "subtitle_style": "short-form",
    "caption_position": "center",
    "brand": "yourco"
  },

  "created": "2026-02-28T14:30:00Z",
  "updated": "2026-02-28T14:35:00Z"
}
```

### Status Values
- `analyzing` - probing source, extracting audio, transcribing
- `plan-review` - edit plan built, awaiting user approval (White Glove)
- `approved` - user approved plan, ready to render
- `rendering` - FFmpeg commands executing
- `verifying` - checking output specs
- `complete` - all targets rendered and verified
- `delivered` - uploaded to Google Drive

### Edit Types
- `trim` - remove time from start/end or extract segment
- `reframe` - change aspect ratio (center-crop, letterbox, blur-bg)
- `audio-normalize` - loudnorm to target LUFS
- `speed` - change playback speed
- `fade` - fade in/out (video + audio)
- `subtitle` - burn captions into video
- `overlay` - add image overlay (logo, watermark)
- `concat` - join multiple clips
- `audio-replace` - swap audio track

## State File Schema

File: `x_System/Assistant/marketing/create/video/_state.json`

```json
{
  "total_projects": 0,
  "last_project": null,
  "projects": [],
  "auto_patterns": {
    "youtube": [],
    "shorts": [],
    "tiktok": [],
    "reels": []
  }
}
```

### Project Entry (in projects array)
```json
{
  "id": "vid-20260228-143000",
  "source_desc": "Product agent demo Loom recording",
  "source_type": "loom",
  "status": "delivered",
  "targets": ["youtube", "shorts"],
  "created": "2026-02-28",
  "delivered": "2026-02-28",
  "drive_folder": "drive-folder-id",
  "drive_links": {
    "youtube": "https://drive.google.com/...",
    "shorts": "https://drive.google.com/..."
  },
  "edit_plan_archived": true
}
```

### Auto Pattern Entry (per platform, in auto_patterns)
```json
{
  "name": "loom-screen-recording-to-shorts",
  "source_type": "loom",
  "source_resolution": "1920x1080",
  "duration_range": [120, 600],
  "edits": ["trim-dead-air", "audio-normalize", "extract-best-segment", "reframe-center-crop", "burn-subtitles"],
  "reframe_method": "center-crop",
  "subtitle_style": "short-form",
  "times_used": 0,
  "created_from": "vid-20260228-143000"
}
```
