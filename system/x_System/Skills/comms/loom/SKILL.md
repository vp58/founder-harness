---
name: loom
description: Process a Loom video into a structured vault note with transcript, screenshots, and chunked reusable sections. ALWAYS invoke this skill when the user mentions "loom" together with a URL or a verb like watch, process, transcript, transcribe, analyze, run, do, fetch, summarize. Triggers on phrases like "watch this loom", "process this loom", "loom URL", "run loom", "do a loom transcript", "analyze this loom", "loom video", "loom recording", "loom share link". Output is a markdown note in `Efforts/Work/Loom/YYYY-MM-DD - Title.md` with embedded screenshots and a collapsed full transcript.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
argument-hint: [Loom URL]
version: 1.1
last_updated: 2026-05-14
exportable: true
---

# Loom Video Processing

Takes a Loom video URL and produces a structured vault note with the full transcript, key screenshots, takeaways, and reusable chunked sections. Each section is self-contained and can be independently used in Slack messages, emails, or other vault notes.

Invoke: `/loom [URL]` where URL is a Loom share link (e.g., `https://www.loom.com/share/abc123`).

## Dependencies

- `x_System/Skills/comms/loom/reference/output-template.md` - vault note template
- `x_System/Skills/comms/loom/reference/ffmpeg-commands.md` - ffmpeg command patterns
- `x_System/Skills/vault-ace/SKILL.md` - filing, tagging, linking conventions

## Tools

- **yt-dlp**: Native Loom extractor. Downloads video + subtitles.
- **ffmpeg**: Scene detection, frame extraction, audio extraction.
- **ffprobe**: Video metadata (duration, resolution).
- **Claude vision**: Reads extracted PNG frames for analysis and filtering.

## Vault Root

`__HARNESS_HOME__/`

## Safety Tiers

**Tier 1 (no confirmation):** Download video, extract subtitles, probe metadata, extract screenshots, analyze frames, read vault notes for context.

**Tier 2 (no confirmation, write directly):** Write the final vault note to `Efforts/Work/Loom/`, save screenshots to `x_System/Attachments/`. Do NOT present a draft or wait for approval. Write the note immediately after building the document.

## Workflow

### Step 1: VALIDATE

Parse the Loom URL. Accept these formats:
- `https://www.loom.com/share/{id}`
- `https://www.loom.com/share/{id}?sid={sid}`
- `https://loom.com/share/{id}`

Extract the video ID (path segment after `/share/`, before any `?`).

Check state file (`x_System/Assistant/loom/_state.json`) for duplicates. If already processed, inform the user and offer to reprocess or open the existing note.

### Step 2: DOWNLOAD

Working directory: `/tmp/loom/{video-id}/`

```bash
mkdir -p /tmp/loom/{video-id}

yt-dlp \
  -f 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best' \
  --write-auto-subs --sub-lang en --sub-format vtt \
  -o '/tmp/loom/{video-id}/video.%(ext)s' \
  '{loom_url}'
```

Probe for metadata:
```bash
ffprobe -v quiet -print_format json -show_format -show_streams /tmp/loom/{video-id}/video.mp4
```

Extract: title (from yt-dlp JSON or ffprobe), duration, resolution.

If duration exceeds 30 minutes, warn the user about processing time before continuing.

### Step 3: TRANSCRIPT

Loom generates transcripts natively. Download the transcript from Loom rather than processing audio locally. The full transcript must include every spoken word with timestamps.

**Attempt 1: Loom CDN VTT captions (preferred, finest granularity)**

Scrape the Loom share page HTML and extract the signed `captions_source_url` (pattern: `https://cdn.loom.com/mediametadata/captions/{id}-2.vtt?...`). Fetch the VTT file. Parse it: strip VTT headers, `<v>` tags, and cue numbers. Merge consecutive cues that are within ~5 seconds of each other into flowing sentences. This gives the finest word-level granularity.

**Attempt 2: Loom CDN JSON transcript (coarser, paragraph-level)**

From the same page scrape, extract the signed `source_url` for the transcription JSON (pattern: `https://cdn.loom.com/mediametadata/transcription/{id}-2.json?...`). This returns `phrases[]` with `ts` and `value` fields. These are paragraph-level chunks, not word-level. Only use this if VTT is unavailable.

**Attempt 3: yt-dlp subtitles**

yt-dlp downloads Loom's auto-generated captions alongside the video (via `--write-auto-subs`). Check if a `.vtt` file exists after download. If yes, parse VTT into timestamped segments.

**Attempt 4: bStyler/loom-transcript-mcp**

If the `loom-transcript` MCP server is configured in `.mcp.json`, use `getLoomTranscript` with the Loom URL.

Do NOT fall back to Whisper/audio transcription. If all attempts fail, inform the user that the transcript could not be retrieved and ask them to check that the video has captions enabled in Loom.

Record which transcript source was used.

### Step 4: SCREENSHOTS

Read `reference/ffmpeg-commands.md` for exact commands.

**Phase A: Scene detection**

Extract frames at scene changes with threshold 0.3 (tuned for screen recordings, which have subtler transitions than cinema). Record the timestamp of each detected scene change.

**Phase B: Gap filling**

After scene detection, identify gaps longer than 60 seconds. For each gap, extract a single frame at the midpoint.

**Phase C: Spacing and cap**

Remove frames within 20 seconds of each other (prefer scene-detected over gap-fill). Cap at 20 frames maximum. If over 20, increase minimum spacing until under the cap.

**Phase D: Visual filtering**

Read all extracted PNGs with Claude vision. Drop frames that are:
- Blank, solid color, or loading/spinner screens
- Transition artifacts (half-rendered frames)
- Near-duplicates of the previous kept frame

Keep frames that show distinct content: UI states, code, documents, slides, dashboards, demo actions.

Target: 5-15 final screenshots.

### Step 5: CHUNK AND ANALYZE

Divide the video into logical sections:

1. Sort kept screenshot timestamps chronologically
2. Each screenshot becomes a section boundary
3. Map transcript segments to sections by timestamp overlap
4. For each section, determine:
   - Timestamp range (start of section to start of next)
   - Screenshot(s) within the range
   - Transcript text for that range
   - A descriptive section title based on content (e.g., "Dashboard Overview", "API Setup")
   - A one-sentence key point summary

Write a 2-3 paragraph overall summary and 3-5 key takeaways from the full transcript.

### Step 6: BUILD DOCUMENT

Save screenshots to vault:
```
x_System/Attachments/loom-{slug}-01.png
x_System/Attachments/loom-{slug}-02.png
```

Where `{slug}` is derived from the video title (lowercase, hyphens, max 40 chars).

Build the vault note using the template in `reference/output-template.md`.

Write the note directly. Do not present a draft or wait for approval.

### Step 7: SAVE AND LINK

1. Write the note to `Efforts/Work/Loom/YYYY-MM-DD - {Video Title}.md`
2. Search the vault for related notes (people mentioned, projects referenced, keywords from transcript). Add wiki links on first mention.
3. Update state file with processing record.
4. Clean up `/tmp/loom/{video-id}/` working directory.
5. Open the note in Obsidian:
```bash
ABS_PATH="__HARNESS_HOME__/Efforts/Work/Loom/YYYY-MM-DD - {Video Title}.md"
encoded_abs_path=$(echo "$ABS_PATH" | sed 's/ /%20/g' | sed 's/\//%2F/g')
open "obsidian://open?path=${encoded_abs_path}"
```

## State

File: `x_System/Assistant/loom/_state.json`

```json
{
  "processed": [
    {
      "url": "https://www.loom.com/share/abc123",
      "video_id": "abc123",
      "title": "Q1 Product Demo",
      "processed_date": "2026-02-28",
      "output_file": "Efforts/Work/Loom/2026-02-28 - Q1 Product Demo.md",
      "screenshot_count": 8,
      "transcript_source": "yt-dlp-vtt",
      "duration_seconds": 342
    }
  ]
}
```

## Rules

- ALWAYS probe with ffprobe before any ffmpeg operation
- NEVER overwrite source video files
- NEVER delete vault files without explicit confirmation
- Files saved to vault MUST use vault root path, never worktree path
- Never use em dashes in any output
- All tags in YAML list format in frontmatter
- Wiki links on first mention of known people/entities
- Always include Sources section with the Loom URL
- Clean up `/tmp/loom/` working directories after successful save
- Screenshots must be PNG format
- Cap screenshots at 20 maximum per video
- If video exceeds 30 minutes, warn user before proceeding
- Record which transcript source was used in the output note frontmatter

## Related

- [[video]] - shares ffmpeg/yt-dlp patterns
- `x_System/Skills/utilities/transcribe/SKILL.md` - canonical local transcription, if you ever have the raw media rather than Loom captions
- [[youtube-transcript]] - transcript extraction reference
- [[vault-ace]] - filing and tagging conventions
- [[research]] - similar enrichment workflow pattern

[[Work]]
