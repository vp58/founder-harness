# Subtitle Generation and Burning

## Transcription via local whisper.cpp (canonical)

P0: transcription is always local. Never the OpenAI Whisper API, never AssemblyAI or Deepgram. Full contract: `x_System/Skills/utilities/transcribe/SKILL.md`.

```python
import subprocess, tempfile, os
from pathlib import Path

WHISPER = "/opt/homebrew/bin/whisper-cli"
MODEL = str(Path.home() / ".cache/hyperframes/whisper/models/ggml-small.en.bin")


def _to_wav(media_path, wav_path):
    """16 kHz mono WAV. -vn means the same call works for audio and video."""
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(media_path),
         "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)],
        capture_output=True,
    )
    if r.returncode != 0 or not os.path.getsize(wav_path):
        raise RuntimeError("ffmpeg could not decode the media container")


def transcribe_text(media_path):
    """Plain prose transcript, no timestamps."""
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "audio.wav"
        _to_wav(media_path, wav)
        out = subprocess.run([WHISPER, "-m", MODEL, "-f", str(wav), "-nt"],
                             capture_output=True, text=True)
        text = out.stdout.strip()
        if out.returncode != 0 or not text:
            raise RuntimeError("local transcription returned no text")
        return text


def transcribe_to_srt(media_path, output_srt):
    """SRT subtitles. Use -ovtt for WebVTT, -oj for segment JSON."""
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "audio.wav"
        _to_wav(media_path, wav)
        subprocess.run([WHISPER, "-m", MODEL, "-f", str(wav), "-osrt"],
                       capture_output=True, text=True, check=True)
        produced = Path(str(wav) + ".srt")
        if not produced.exists() or not produced.stat().st_size:
            raise RuntimeError("whisper produced no SRT")
        Path(output_srt).write_text(produced.read_text())
        return output_srt
```

There is no 25 MB upload limit and no chunking requirement, because nothing is uploaded. Long files just take longer; run them in the background.

## Audio Extraction (Pre-Transcription)

```bash
# Extract 16kHz mono WAV (required by whisper.cpp, smallest file)
ffmpeg -i input.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 audio.wav

# No size limit and no chunking needed: transcription runs on this machine.
```

When chunking, transcribe each chunk separately and merge SRT files, adjusting timestamps by chunk offset.

## Subtitle Burning

### Current Method: Pillow Overlay

FFmpeg's current build lacks `drawtext` and `subtitles` filters. Use Pillow to render subtitle frames as transparent PNGs, then overlay on video.

```python
from PIL import Image, ImageDraw, ImageFont
import re

# Brand fonts (auto-installed if missing)
import sys
sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
import ensure_brand_fonts
FONT_BOLD = ensure_brand_fonts.inter_bold()
FONT_REGULAR = ensure_brand_fonts.inter_regular()

def render_subtitle_frame(text, width, height, style="short-form"):
    """Render a single subtitle frame as transparent PNG."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if style == "short-form":
        # Large, bold, centered, with shadow
        font = ImageFont.truetype(FONT_BOLD, 64, index=1)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (width - tw) // 2
        y = int(height * 0.65)
        # Shadow
        draw.text((x + 3, y + 3), text, font=font, fill=(0, 0, 0, 180))
        # Main text
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))
    else:
        # Long-form: smaller, lower-third, with background bar
        font = ImageFont.truetype(FONT_REGULAR, 36)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (width - tw) // 2
        y = height - 120
        draw.rectangle([x - 20, y - 10, x + tw + 20, y + th + 10], fill=(0, 0, 0, 160))
        draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))

    return img

def parse_srt(srt_path):
    """Parse SRT file into list of (start_s, end_s, text) tuples."""
    with open(srt_path) as f:
        content = f.read()
    blocks = content.strip().split("\n\n")
    subtitles = []
    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) >= 3:
            times = lines[1]
            start, end = times.split(" --> ")
            text = " ".join(lines[2:])
            subtitles.append((srt_to_seconds(start), srt_to_seconds(end), text))
    return subtitles

def srt_to_seconds(ts):
    """Convert SRT timestamp (HH:MM:SS,mmm) to seconds."""
    ts = ts.replace(",", ".")
    parts = ts.split(":")
    return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
```

### Pillow Overlay Pipeline

1. Parse SRT into timed subtitle entries
2. For each entry, render a transparent PNG at the video's resolution
3. Use FFmpeg to overlay the PNGs at the correct timestamps:

```bash
# Overlay a single subtitle PNG for a time range
ffmpeg -i video.mp4 -i subtitle_001.png -filter_complex "[1:v]format=rgba[sub];[0:v][sub]overlay=0:0:enable='between(t,START,END)'" -c:a copy output.mp4

# Multiple subtitles (chain overlays)
# Generate a complex filter string programmatically for all subtitle entries
```

For many subtitles, generate a single complex filtergraph or use the ASS subtitle format with a custom renderer.

### Future: FFmpeg Native (if drawtext/subtitles become available)

```bash
# Reinstall FFmpeg with freetype support
brew reinstall ffmpeg

# Then burn SRT directly
ffmpeg -i input.mp4 -vf "subtitles=subs.srt:force_style='FontSize=24,PrimaryColour=&H00FFFFFF,BorderStyle=3,BackColour=&H80000000'" output.mp4

# Or use drawtext for styled text
ffmpeg -i input.mp4 -vf "drawtext=text='Hello':fontsize=48:fontcolor=white:x=(w-text_w)/2:y=h-100:fontfile=/path/to/font.ttf" output.mp4
```
