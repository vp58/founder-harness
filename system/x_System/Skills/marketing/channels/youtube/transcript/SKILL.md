---
name: youtube-transcript
description: Pull transcripts from YouTube videos for summarization and note-taking. Works with any public video that has captions.
user-invocable: false
allowed-tools: Bash
version: 1.1
last_updated: 2026-03-01
exportable: true
---

# YouTube Transcript

Uses `youtube-transcript-api` (v1.2+) to pull captions from any public YouTube video. No API key needed.

## Dependencies

- `youtube-transcript-api` Python package (installed)
- `x_System/Skills/vault-ace/SKILL.md`: note creation standards (when saving transcripts to vault)

## Get Transcript

```python
from youtube_transcript_api import YouTubeTranscriptApi
import warnings
warnings.filterwarnings('ignore')

api = YouTubeTranscriptApi()

# From a full URL or video ID
# URL: https://www.youtube.com/watch?v=VIDEO_ID
# Short: https://youtu.be/VIDEO_ID
video_id = 'VIDEO_ID'

transcript = api.fetch(video_id)

# Full text (most useful for summarization)
full_text = ' '.join(seg.text for seg in transcript)

# With timestamps
for seg in transcript:
    print(f'[{seg.start:.1f}s] {seg.text}')
```

## List Available Languages

```python
transcript_list = api.list(video_id)
for t in transcript_list:
    print(f'{t.language} ({t.language_code}) - generated: {t.is_generated}')
```

## Fetch Specific Language

```python
# Falls back through languages in order
transcript = api.fetch(video_id, languages=['es', 'en'])
```

## Extract Video ID

```python
import re

def extract_video_id(url):
    """Extract video ID from various YouTube URL formats."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$'  # bare video ID
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None
```

## Output Format

When saving a transcript to the vault (for research skill, loom skill, or triage), use this structure:

```markdown
## Transcript

**Video:** [Title](https://www.youtube.com/watch?v=VIDEO_ID)
**Channel:** Channel Name
**Duration:** Xm Ys
**Language:** en (auto-generated)

[Full transcript text here]
```

For long videos (>30 minutes), chunk the transcript into sections by topic and add section headers.

## Long Video Handling

Videos over 60 minutes may produce very large transcripts. For these:
1. Fetch the full transcript
2. Chunk into ~5 minute segments using timestamps
3. Summarize each chunk before presenting
4. Preserve the full text in the vault note but present summaries to the user

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Transcripts disabled | `TranscriptsDisabled` exception | Note "No transcript available" in output, use title and description only |
| Video unavailable | `VideoUnavailable` exception | Verify URL is correct, report to user |
| No captions in requested language | `NoTranscriptFound` exception | Try fetching without language filter (get any available language) |
| Network error | `ConnectionError` or timeout | Retry once, then inform user |
| Age-restricted video | `VideoUnavailable` with age gate message | Cannot fetch transcript, inform user |

## Notes

- Works with any public video that has captions (auto-generated or manual)
- No API key needed
- Auto-generated captions are available on most English videos
- Some videos have both manual and auto-generated captions. Manual is preferred when available.
- Transcript quality varies: auto-generated captions may have errors, especially with technical terms

## Related

- `x_System/Skills/comms/research/SKILL.md`: uses this skill to process YouTube R&D items
- `x_System/Skills/comms/loom/SKILL.md`: uses this skill for Loom video transcripts
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md`: may reference transcripts for content repurposing

[[Work]]
