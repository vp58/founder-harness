#!/usr/bin/env python3
"""Record a smooth top-to-bottom scroll of a web page as an MP4.

The "page scroll recording" social video format: build a web page,
record a scroll of it and, with the owner's approval, post the recording as a
LinkedIn / X / Instagram native video.

Method: headless Chromium, one lazy-load warm pass down the full page, then
N still frames captured at even scroll offsets, assembled by ffmpeg at a fixed
fps so the output duration is exact.

Usage:
  python3 record_page_scroll.py --url https://pages.example/your-page/ \
      --duration 20 --out /path/out.mp4
  python3 record_page_scroll.py --url ... --mobile --duration 15   # 9:16 vertical

Requires: playwright (chromium installed), ffmpeg on PATH.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile


def build_parser():
    p = argparse.ArgumentParser(description="Record a smooth page scroll to MP4")
    p.add_argument("--url", required=True)
    p.add_argument("--duration", type=float, default=20.0, help="seconds, exact")
    p.add_argument("--out", required=True, help="output mp4 path")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--mobile", action="store_true",
                   help="shortcut for 1080x1920 vertical (9:16 IG Reels / Stories)")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--settle", type=float, default=2.0,
                   help="seconds to wait after load before the warm pass")
    p.add_argument("--hold-start", type=float, default=0.0,
                   help="seconds held on the top of the page before scrolling")
    p.add_argument("--hold-end", type=float, default=0.0,
                   help="seconds held on the bottom after scrolling")
    p.add_argument("--keep-frames", action="store_true")
    return p


def main():
    args = build_parser().parse_args()
    if args.mobile:
        args.width, args.height = 1080, 1920

    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg not found on PATH")

    from playwright.sync_api import sync_playwright

    total_frames = max(2, int(round(args.duration * args.fps)))
    hold_start_frames = int(round(args.hold_start * args.fps))
    hold_end_frames = int(round(args.hold_end * args.fps))
    scroll_frames = max(2, total_frames - hold_start_frames - hold_end_frames)

    frame_dir = tempfile.mkdtemp(prefix="pagescroll-")
    print(f"frames -> {frame_dir}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(
            viewport={"width": args.width, "height": args.height},
            device_scale_factor=1,
            is_mobile=args.mobile,
        )
        page.goto(args.url, wait_until="networkidle", timeout=120000)
        page.wait_for_timeout(int(args.settle * 1000))

        # Warm pass: scroll the whole page once so lazy-loaded media renders,
        # then return to the top and let it settle.
        doc_height = page.evaluate("document.body.scrollHeight")
        step = max(200, args.height // 2)
        y = 0
        while y < doc_height:
            page.evaluate(f"window.scrollTo(0, {y})")
            page.wait_for_timeout(120)
            y += step
            doc_height = page.evaluate("document.body.scrollHeight")
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1200)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(1200)

        max_scroll = max(0, page.evaluate("document.body.scrollHeight") - args.height)
        print(f"page height {max_scroll + args.height}px, scrollable {max_scroll}px, "
              f"{total_frames} frames @ {args.fps}fps")

        idx = 0
        for _ in range(hold_start_frames):
            page.screenshot(path=os.path.join(frame_dir, f"f{idx:06d}.png"))
            idx += 1
        for i in range(scroll_frames):
            offset = int(round(max_scroll * i / (scroll_frames - 1)))
            page.evaluate(f"window.scrollTo(0, {offset})")
            page.screenshot(path=os.path.join(frame_dir, f"f{idx:06d}.png"))
            idx += 1
        last = os.path.join(frame_dir, f"f{idx - 1:06d}.png")
        for _ in range(hold_end_frames):
            shutil.copyfile(last, os.path.join(frame_dir, f"f{idx:06d}.png"))
            idx += 1

        browser.close()

    cmd = [
        "ffmpeg", "-y", "-framerate", str(args.fps),
        "-i", os.path.join(frame_dir, "f%06d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-movflags", "+faststart", args.out,
    ]
    subprocess.run(cmd, check=True, capture_output=True)

    if not args.keep_frames:
        shutil.rmtree(frame_dir, ignore_errors=True)

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,nb_frames",
         "-show_entries", "format=duration",
         "-of", "default=nw=1", args.out],
        capture_output=True, text=True,
    )
    print(probe.stdout.strip())
    print(f"wrote {args.out} ({os.path.getsize(args.out) / 1e6:.1f}MB)")


if __name__ == "__main__":
    main()
