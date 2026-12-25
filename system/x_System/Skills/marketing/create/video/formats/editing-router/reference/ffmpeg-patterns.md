# FFmpeg Command Patterns

Tested against FFmpeg 8.0.1 on macOS Apple Silicon.
Binary: `/opt/homebrew/bin/ffmpeg`
Probe: `/opt/homebrew/bin/ffprobe`

**Note:** Current build lacks `drawtext` and `subtitles` filters. See `subtitle-patterns.md` for workaround.

## Probing (Always First)

```bash
# Full media info (JSON)
ffprobe -v quiet -print_format json -show_format -show_streams input.mp4

# Duration only
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 input.mp4

# Resolution only
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=s=x:p=0 input.mp4

# Frame rate
ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of default=noprint_wrappers=1:nokey=1 input.mp4

# Audio sample rate + channels
ffprobe -v error -select_streams a:0 -show_entries stream=sample_rate,channels -of default=noprint_wrappers=1 input.mp4
```

## Trimming

```bash
# Fast trim (keyframe-aligned, no re-encode)
ffmpeg -ss 00:01:30 -to 00:02:45 -i input.mp4 -c copy -avoid_negative_ts make_zero output.mp4

# Frame-accurate trim (re-encode, use for short clips)
ffmpeg -ss 00:01:30 -to 00:02:45 -i input.mp4 -c:v libx264 -crf 18 -c:a aac -b:a 192k output.mp4

# Trim dead air from start (detect silence first)
ffmpeg -i input.mp4 -af silencedetect=noise=-30dB:d=1 -f null - 2>&1 | grep silence_end
# Then trim using the first silence_end timestamp as -ss value
```

## Reframing (Aspect Ratio Conversion)

```bash
# 16:9 to 9:16: center crop (default, simplest)
ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih" -c:v libx264 -crf 20 -c:a copy output.mp4

# 16:9 to 9:16: pad with black bars (preserves all content)
ffmpeg -i input.mp4 -vf "scale=1080:-2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black" -c:v libx264 -crf 20 -c:a copy output.mp4

# 16:9 to 9:16: blur background (premium feel)
ffmpeg -i input.mp4 -filter_complex "[0:v]scale=1080:1920,boxblur=20:20[bg];[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2" -c:v libx264 -crf 20 -c:a copy output.mp4

# 16:9 to 1:1: center crop (Instagram feed)
ffmpeg -i input.mp4 -vf "crop=ih:ih" -c:v libx264 -crf 20 -c:a copy output.mp4

# Crop to specific region (x, y, width, height)
ffmpeg -i input.mp4 -vf "crop=800:600:100:50" -c:v libx264 -crf 20 -c:a copy output.mp4
```

## Audio

```bash
# Extract audio for Whisper (16kHz mono WAV)
ffmpeg -i input.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 audio.wav

# Extract as MP3
ffmpeg -i input.mp4 -vn -c:a libmp3lame -q:a 2 output.mp3

# Replace audio track
ffmpeg -i video.mp4 -i new_audio.wav -c:v copy -c:a aac -b:a 192k -map 0:v:0 -map 1:a:0 output.mp4

# Normalize audio (loudnorm, -16 LUFS for YouTube)
ffmpeg -i input.mp4 -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:v copy output.mp4

# Normalize audio (-14 LUFS for social short-form)
ffmpeg -i input.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11 -c:v copy output.mp4

# Chunk audio for Whisper (>25MB files, 10-min segments)
ffmpeg -i audio.wav -f segment -segment_time 600 -c copy chunk_%03d.wav
```

## Concatenation

```bash
# Same codec, no re-encode (create filelist.txt first)
# filelist.txt contains: file 'clip1.mp4' (one per line)
ffmpeg -f concat -safe 0 -i filelist.txt -c copy output.mp4

# With crossfade (2 clips, 0.5s fade)
# Replace OFFSET with (clip1_duration - 0.5)
ffmpeg -i clip1.mp4 -i clip2.mp4 -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=OFFSET[v];[0:a][1:a]acrossfade=d=0.5[a]" -map "[v]" -map "[a]" output.mp4
```

## Speed

```bash
# 2x speed (with audio pitch correction)
ffmpeg -i input.mp4 -filter_complex "[0:v]setpts=0.5*PTS[v];[0:a]atempo=2.0[a]" -map "[v]" -map "[a]" output.mp4

# 0.5x slow motion
ffmpeg -i input.mp4 -filter_complex "[0:v]setpts=2.0*PTS[v];[0:a]atempo=0.5[a]" -map "[v]" -map "[a]" output.mp4

# 1.5x speed
ffmpeg -i input.mp4 -filter_complex "[0:v]setpts=0.667*PTS[v];[0:a]atempo=1.5[a]" -map "[v]" -map "[a]" output.mp4
```

## Fades

```bash
# Fade in first 1s + fade out last 1s (replace DURATION_MINUS_1 with actual value)
ffmpeg -i input.mp4 -vf "fade=t=in:st=0:d=1,fade=t=out:st=DURATION_MINUS_1:d=1" -af "afade=t=in:st=0:d=1,afade=t=out:st=DURATION_MINUS_1:d=1" output.mp4
```

## Image Overlay

```bash
# Overlay logo bottom-right with 20px margin
ffmpeg -i video.mp4 -i logo.png -filter_complex "overlay=W-w-20:H-h-20" -c:a copy output.mp4

# Overlay with opacity
ffmpeg -i video.mp4 -i logo.png -filter_complex "[1:v]format=rgba,colorchannelmixer=aa=0.5[logo];[0:v][logo]overlay=W-w-20:H-h-20" -c:a copy output.mp4
```

## Zoom/Pan (Ken Burns for Screen Recordings)

```bash
# Slow zoom into center
ffmpeg -i input.mp4 -vf "zoompan=z='min(zoom+0.002,1.5)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=75:fps=30:s=1920x1080" output.mp4

# Pan left to right
ffmpeg -i input.mp4 -vf "zoompan=z=1.3:x='if(gte(on,1),x+1,0)':y='ih/2-(ih/zoom/2)':d=150:fps=30:s=1080x1920" output.mp4
```

## Platform Output Presets

```bash
# YouTube 1080p
ffmpeg -i input.mp4 -c:v libx264 -preset slow -crf 18 -c:a aac -b:a 192k -ar 48000 -movflags +faststart output.mp4

# YouTube Shorts / TikTok / Reels (9:16 vertical)
ffmpeg -i input.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" -c:v libx264 -preset slow -crf 20 -c:a aac -b:a 128k -ar 48000 -movflags +faststart output.mp4

# Hardware accelerated encode (Apple Silicon VideoToolbox)
ffmpeg -i input.mp4 -c:v h264_videotoolbox -b:v 8M -c:a aac -b:a 192k -movflags +faststart output.mp4
```

## Screenshot / Frame Extraction

```bash
# Extract single frame at timestamp
ffmpeg -ss 00:00:05 -i input.mp4 -frames:v 1 -q:v 2 frame.jpg

# Extract frame as PNG (lossless, for thumbnails)
ffmpeg -ss 00:00:05 -i input.mp4 -frames:v 1 frame.png

# Extract frames every N seconds (for preview strip)
ffmpeg -i input.mp4 -vf "fps=1/5" frame_%04d.png
```
