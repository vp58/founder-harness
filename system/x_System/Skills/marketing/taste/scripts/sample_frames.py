#!/usr/bin/env python3
"""Sample frames from a video for the taste gate.

Writes first.png, last.png, one frame every --every seconds (f_0000.png ...)
and contact-sheet.png into --out. Requires ffmpeg and ffprobe on PATH.
Output belongs in the session scratch dir or x_System/Attachments/, never git.

Usage:
  sample_frames.py VIDEO --out DIR [--every 2] [--cols 4] [--width 480]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd[:3])}...\n{res.stderr.strip()[-800:]}")
    return res.stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("video")
    ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=float, default=2.0)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--width", type=int, default=480)
    a = ap.parse_args()

    src = Path(a.video)
    if not src.is_file() or src.stat().st_size == 0:
        sys.exit(f"video missing or empty: {src}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=nw=1:nk=1", str(src)]).strip())
    run(["ffmpeg", "-y", "-v", "error", "-ss", "0", "-i", str(src), "-frames:v", "1", str(out / "first.png")])
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(dur - 0.05, 0):.3f}", "-i", str(src),
         "-frames:v", "1", str(out / "last.png")])
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", f"fps=1/{a.every}",
         str(out / "f_%04d.png")])
    frames = sorted(out.glob("f_*.png"))
    sheet_every = max(a.every, dur / 48)  # cap the contact sheet at about 48 tiles
    rows = max(1, -(-int(dur // sheet_every + 1) // a.cols))
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf",
         f"fps=1/{sheet_every:.3f},scale={a.width}:-1,tile={a.cols}x{rows}:padding=6:color=white",
         "-frames:v", "1", str(out / "contact-sheet.png")])
    print(f"duration {dur:.1f}s, {len(frames)} sampled frames, first.png, last.png, contact-sheet.png in {out}")


if __name__ == "__main__":
    main()
