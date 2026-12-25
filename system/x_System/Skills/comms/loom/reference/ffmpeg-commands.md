# FFmpeg Commands for Loom Processing

All commands tested on FFmpeg 8.0.1, macOS Apple Silicon.

## Scene Detection + Frame Extraction

### Extract frames at scene changes (threshold 0.3)

```bash
ffmpeg -i /tmp/loom/{id}/video.mp4 \
  -vf "select=gt(scene\,0.3),scale=1280:-1" \
  -vsync vfr \
  /tmp/loom/{id}/scene_%04d.png 2>&1
```

Notes:
- Threshold 0.3 is optimized for screen recordings (subtler transitions than cinema)
- `scale=1280:-1` downscales to 1280px wide, maintains aspect ratio, reduces file size
- `-vsync vfr` ensures variable frame rate output (one frame per detection)

### Get scene change timestamps

```bash
ffmpeg -i /tmp/loom/{id}/video.mp4 \
  -vf "select=gt(scene\,0.3),showinfo" \
  -vsync vfr -f null - 2>&1 | grep "showinfo" | grep -oP 'pts_time:\K[0-9.]+'
```

Outputs the PTS timestamp (in seconds) of each detected scene change.

macOS alternative (no `-oP`):

```bash
ffmpeg -i /tmp/loom/{id}/video.mp4 \
  -vf "select=gt(scene\,0.3),showinfo" \
  -vsync vfr -f null - 2>&1 | grep "showinfo" | sed -n 's/.*pts_time:\([0-9.]*\).*/\1/p'
```

### Extract single frame at specific time

```bash
ffmpeg -ss {seconds} -i /tmp/loom/{id}/video.mp4 \
  -frames:v 1 -vf "scale=1280:-1" -q:v 2 \
  /tmp/loom/{id}/frame_{nn}.png
```

Place `-ss` before `-i` for faster seeking (uses keyframes).

### Gap-fill: extract frame at midpoint of a gap

```bash
ffmpeg -ss {midpoint_seconds} -i /tmp/loom/{id}/video.mp4 \
  -frames:v 1 -vf "scale=1280:-1" -q:v 2 \
  /tmp/loom/{id}/gap_{nn}.png
```

### Interval extraction (fallback if scene detection yields 0)

```bash
ffmpeg -i /tmp/loom/{id}/video.mp4 \
  -vf "fps=1/30,scale=1280:-1" \
  /tmp/loom/{id}/interval_%04d.png
```

Extracts one frame every 30 seconds.

## Probing

### Full metadata (JSON)

```bash
ffprobe -v quiet -print_format json -show_format -show_streams \
  /tmp/loom/{id}/video.mp4
```

### Duration only (seconds)

```bash
ffprobe -v error -show_entries format=duration \
  -of default=noprint_wrappers=1:nokey=1 \
  /tmp/loom/{id}/video.mp4
```

### Resolution only

```bash
ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height \
  -of csv=s=x:p=0 \
  /tmp/loom/{id}/video.mp4
```

## Workflow Summary

1. Probe video (duration, resolution)
2. Run scene detection to extract frames + timestamps
3. Check for gaps > 60s, fill with midpoint frames
4. Enforce 20s minimum spacing, cap at 20 frames
5. Claude vision filters out blank/loading/duplicate frames
6. Rename final frames to `loom-{slug}-NN.png` and copy to `x_System/Attachments/`
