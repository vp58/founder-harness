#!/usr/bin/env python3
"""device_screen_qa.py <master.mp4> [--json-out f.json] [--model sonnet] [--frames 16]

Device screen gate. Review UI mockups
on laptops and phones using consistent standards for realistic
screen rendering. See cinematic-live-action-ad SKILL.md rule 29.

What is at stake: a fake-looking phone or laptop screen tells a viewer the product is fake. Every screen a video
shows must look like the real app at real size, filmed or placed like a real object.

Two independent vision samples read a frame sheet of the rendered master. A frame fails when a phone, laptop,
monitor or tablet screen shows any of: an invented UI drawn box by box with no real app chrome, type clearly bigger
than that app really uses (toy phone), a screen pasted flat with no screen light or glass on a filmed device, a
box fit that ignores the device's real corners, a green or magenta fringe, or a message the viewer is meant to read
that is too small to read at phone size. A video with no device screen passes. One sample flagging is a fail. A
judge error is a fail (fail closed). Exit 0 pass, 1 fail, 2 tool error.

The judge runs through ai_account.run_claude.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RULE = """A device screen FAILS when any of these is visible:
- invented UI drawn box by box with no real app chrome (it looks like a slide, not Messages, Gmail, Slack or Teams)
- type clearly bigger than the real app uses, so the phone or laptop looks like a toy
- on a filmed device: the screen is pasted flat and sharper or brighter than its room, with no screen glow or glass
- the screen ignores the device's real corners (a rectangle over a tilted device, corners cut off or spilling out)
- a green or magenta fringe around the screen
- a message the viewer is clearly meant to read is too small or too blurry to read on a phone
A real-app screen at real size, pushed in by the camera until it reads, PASSES. A flat real-app card floating in a
motion-graphics video PASSES if it looks like the real app. Frames with no device screen are ignored."""


def dur(v):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def probe_size(v):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "csv=p=0", v],
                       capture_output=True, text=True)
    parts = [p.strip() for p in (r.stdout or "").strip().split(",") if p.strip()]
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]), int(parts[1])
    return 1920, 1080


def tile_spec(video_w, video_h, n, tile_width=None):
    """Choose contact-sheet tile width and columns so 16:9 cards stay readable.

    Scaling 16:9 frames to 360px wide produces 360x202 tiles
    (about a third of the pixels in a 360x640 portrait tile), making UI cards
    hard to judge and increasing false failures. Landscape frames
    now use 640px tiles in a 4-column grid (640x360 per tile, 2560x1440 for 16 frames).
    """
    landscape = (video_w or 0) > (video_h or 0)
    if tile_width is not None and tile_width > 0:
        tw = int(tile_width)
    else:
        tw = 640 if landscape else 360
    if landscape:
        cols = 4 if n > 4 else max(1, n)
    else:
        cols = 8 if n > 8 else max(1, n)
    return tw, cols


def sheet(video, n, out, tile_width=None):
    from PIL import Image, ImageDraw
    d = dur(video)
    vw, vh = probe_size(video)
    tw, cols = tile_spec(vw, vh, n, tile_width=tile_width)
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for i in range(n):
            p = os.path.join(td, f"f{i}.jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{d * (i + 0.5) / n:.2f}", "-i", video,
                            "-frames:v", "1", "-vf", f"scale={tw}:-2:flags=lanczos", p], check=False)
            if os.path.exists(p):
                tiles.append(Image.open(p).copy())
    if not tiles:
        raise RuntimeError("no frames read from " + video)
    w, h = tiles[0].size
    rows = (len(tiles) + cols - 1) // cols
    s = Image.new("RGB", (cols * w, rows * h), "white")
    draw = ImageDraw.Draw(s)
    for i, im in enumerate(tiles):
        x0, y0 = (i % cols) * w, (i // cols) * h
        s.paste(im.resize((w, h)), (x0, y0))
        draw.rectangle([x0 + 4, y0 + 4, x0 + 42, y0 + 24], fill="black")
        draw.text((x0 + 9, y0 + 8), f"#{i + 1}", fill="white")
    s.save(out, quality=88)
    return out


def judge(sheet_path, n, model, workdir):
    from ai_account import run_claude
    prompt = f"""Read this frame sheet with the Read tool ({n} frames of one video, left to right, top to bottom):
{sheet_path}

You are a strict art director checking phone and laptop screens.
{RULE}

Reply with JSON only:
{{"device_frames": [frame numbers that show any device screen], "fails": [{{"frame": n, "what": "which fault, in plain words"}}]}}"""
    r = run_claude(["claude", "-p", "--model", model, "--allowedTools", "Read", "--add-dir", workdir,
                    "--output-format", "text"], input=prompt, capture_output=True, text=True, timeout=900)
    import re
    m = re.search(r"\{.*\}", r.stdout or "", re.S)
    if not m:
        raise RuntimeError(f"no JSON from judge (rc {r.returncode}): {((r.stderr or '') + (r.stdout or ''))[-300:]}")
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("master")
    ap.add_argument("--json-out")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--frames", type=int, default=16)
    ap.add_argument("--tile-width", type=int, default=None, help="override contact-sheet tile width (default: 640 landscape, 360 portrait)")
    ap.add_argument("--workdir", default=os.path.expanduser("~/VideoWork/scratch/device-screen-qa"))
    a = ap.parse_args()
    os.makedirs(a.workdir, exist_ok=True)
    try:
        sp = sheet(a.master, a.frames, os.path.join(a.workdir, os.path.splitext(os.path.basename(a.master))[0] + "-screens.jpg"),
                   tile_width=a.tile_width)
    except Exception as e:  # noqa: BLE001
        print("TOOL ERROR:", e)
        return 2
    fails, errors, device = [], [], set()
    for _ in range(2):
        try:
            j = judge(sp, a.frames, a.model, a.workdir)
            device |= {str(x) for x in (j.get("device_frames") or [])}
            fails += [f"frame {f.get('frame')}: {f.get('what')}" if isinstance(f, dict) else str(f) for f in (j.get("fails") or [])]
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    ok = not fails and not errors
    res = {"master": a.master, "pass": ok, "device_frames": sorted(device), "fails": sorted(set(fails)),
           "errors": errors, "sheet": sp}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    if ok:
        print("PASS device screens: %s" % ("no device screen seen" if not device else "%d frame(s) with a screen, all real-app" % len(device)))
    else:
        print("FAIL device screens: " + "; ".join(res["fails"] or ["judge error: " + " | ".join(errors)]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
