#!/usr/bin/env python3
"""flicker_qa.py <master.mp4> [--json-out f] : P0 flicker and frame-jump check on the RENDERED video.

Added after a flicker was reported in a delivered video. Every finding has a timestamp and
any finding exits 1. The video is decoded once at 192x108 grey, every frame.
  luma_jump : whole-frame mean brightness changes by more than 12 levels (of 255) between two frames and then
              comes back within 3 frames (a flash), or by more than 25 levels in one frame (a hard jump) that is
              not on one of the project's scene cuts (pass --project)
  black     : a frame with mean brightness under 8 that is not the first or last half second
  shimmer   : a 12x12 tile whose brightness alternates up, down, up by more than 6 levels on 3 consecutive frame
              pairs, in 4 or more frames within one second (moire or sub-pixel crawl on dense detail, the usual
              cause being a slow zoom on a screenshot)
  freeze    : a single repeated frame in the middle of motion (frame t equals t-1 while t-1 and t+1 both move)
Wired into final_delivery_gate.py as the "flicker" gate."""
import argparse, json, subprocess, sys
import numpy as np

W, H = 192, 108


def frames(path):
    fps_s = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                            "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    n, d = fps_s.split("/")
    fps = float(n) / float(d or 1)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=%d:%d:flags=area,format=gray" % (W, H),
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32), fps


def analyse(v, fps, cuts=()):
    f, n = [], len(v)
    y = v.mean((1, 2))
    edge = int(0.5 * fps)
    dy = np.diff(y)
    for i in range(edge, n - edge - 3):
        at_cut = any(abs(i / fps - c) <= 2.5 / fps for c in cuts)
        if abs(dy[i]) > 25 and not at_cut:   # a designed hard cut between scenes may change brightness at once
            f.append({"kind": "luma_jump", "t": round(i / fps, 3), "detail": "brightness %+.1f in one frame" % dy[i]})
        elif abs(dy[i]) > 12 and any(abs(y[i + k] - y[i]) < 3 for k in (2, 3)):
            f.append({"kind": "luma_jump", "t": round(i / fps, 3), "detail": "flash: %+.1f and back" % dy[i]})
    for i in range(edge, n - edge):
        if y[i] < 8:
            f.append({"kind": "black", "t": round(i / fps, 3), "detail": "mean brightness %.1f" % y[i]})
    # shimmer: tile means alternating sign
    t = v.reshape(n, H // 12, 12, W // 12, 12).mean((2, 4))
    dt = np.diff(t, axis=0)
    alt = (dt[:-2] * dt[1:-1] < 0) & (dt[1:-1] * dt[2:] < 0) & (np.abs(dt[:-2]) > 6) & (np.abs(dt[1:-1]) > 6) & (np.abs(dt[2:]) > 6)
    per_frame = alt.any(axis=(1, 2))
    win = int(fps)
    last = -10.0
    for i in range(0, len(per_frame) - win):
        if per_frame[i] and per_frame[i:i + win].sum() >= 4 and i / fps - last > 1.0:
            yx = np.argwhere(alt[i])[0]
            f.append({"kind": "shimmer", "t": round(i / fps, 3), "detail": "tile at x=%d%%, y=%d%% alternates on %d frames in 1 s" % (
                yx[1] * 100 // (W // 12), yx[0] * 100 // (H // 12), int(per_frame[i:i + win].sum()))}); last = i / fps
    # freeze in motion
    md = np.abs(np.diff(v, axis=0)).mean((1, 2))
    for i in range(1, len(md) - 1):
        if md[i] < 0.02 and md[i - 1] > 1.0 and md[i + 1] > 1.0:
            f.append({"kind": "freeze", "t": round((i + 1) / fps, 3), "detail": "one repeated frame inside motion"})
    f.sort(key=lambda d: d["t"])
    return {"frames": n, "fps": fps, "luma": [round(float(a), 2) for a in y], "findings": f}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("--json-out")
    ap.add_argument("--plot", help="write a frame-luma graph PNG")
    ap.add_argument("--project", help="HyperFrames project: its scene cut times are allowed one-frame brightness changes")
    a = ap.parse_args()
    cuts = []
    if a.project:
        import os, re
        ip = os.path.join(a.project, "index.html")
        if os.path.exists(ip):
            m = re.search(r"var CUES = (\{.*?\});\n", open(ip).read())
            if m:
                cuts = [float(d["t0"]) for d in json.loads(m.group(1)).get("scenes", [])]
    v, fps = frames(a.master)
    r = analyse(v, fps, cuts)
    r["pass"] = not r["findings"]
    if a.plot:
        from PIL import Image, ImageDraw
        y = np.array(r["luma"]); G, Hh = 1600, 360
        im = Image.new("RGB", (G, Hh), (14, 14, 22)); d = ImageDraw.Draw(im)
        lo, hi = y.min() - 2, y.max() + 2
        pts = [(int(i * (G - 1) / (len(y) - 1)), int(Hh - 20 - (y[i] - lo) / (hi - lo) * (Hh - 40))) for i in range(len(y))]
        d.line(pts, fill=(90, 200, 255))
        for s in range(0, int(len(y) / fps) + 1, 10):
            x = int(s * fps * (G - 1) / (len(y) - 1)); d.line([(x, 0), (x, Hh)], fill=(50, 50, 70)); d.text((x + 3, Hh - 16), "%ds" % s, fill=(170, 170, 170))
        for fd in r["findings"]:
            x = int(fd["t"] * fps * (G - 1) / (len(y) - 1)); d.line([(x, 0), (x, Hh)], fill=(255, 80, 80))
        d.text((8, 6), "frame luma (mean brightness per frame); red = flicker/frame-jump finding. %s" % ("PASS" if r["pass"] else "FAIL"), fill=(255, 255, 255))
        im.save(a.plot)
    out = {k: r[k] for k in r if k != "luma"}
    if a.json_out:
        json.dump(out, open(a.json_out, "w"), indent=1)
    for fd in r["findings"][:40]:
        print("FLICKER %-9s %8.3fs  %s" % (fd["kind"], fd["t"], fd["detail"]))
    print("flicker_qa: %s (%d finding(s))" % ("PASS" if r["pass"] else "FAIL", len(r["findings"])))
    sys.exit(0 if r["pass"] else 1)


if __name__ == "__main__":
    main()
