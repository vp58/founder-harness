#!/usr/bin/env python3
"""Print the ffmpeg video arguments for a platform-safe master.

Design goal: produce a platform-safe master without rendering a new version.
So there is no second "social" render. Each kit's finalize step already
re-writes the raw render once (loudness pass). That one step now encodes the
video with these arguments instead of copying it, so the single master fits
every platform's size and bitrate rules from the start.

Rules come from ../platform-rules.json, section master_encode.

Usage (inside a finalize script):
  ffmpeg -i raw.mp4 $(python3 platform_master_args.py raw.mp4) -af ... out.mp4

Prints for example:
  -c:v libx264 -preset medium -profile:v high -pix_fmt yuv420p -b:v 9000k
  -maxrate 11250k -bufsize 18000k -g 120
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "..", "platform-rules.json")


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:format=duration", "-of", "json", path],
        capture_output=True, text=True, check=True)
    j = json.loads(out.stdout)
    s = j["streams"][0]
    return float(j["format"]["duration"]), int(s["width"]), int(s["height"])


def aspect(w, h):
    r = w / float(h)
    if abs(r - 9 / 16.0) < 0.02:
        return "9:16"
    if abs(r - 16 / 9.0) < 0.04:
        return "16:9"
    return "default"


def target_kbps(dur, w, h, rules, audio_kbps=256):
    m = rules["master_encode"]
    budget_mb = m["size_budget_mb"].get(aspect(w, h), m["size_budget_mb"]["default"])
    # 5% headroom for the container and VBR overshoot
    fit = int(budget_mb * 0.95 * 8 * 1048.576 / dur) - audio_kbps if dur > 0 else m["cap_video_kbps"]
    return max(m["floor_video_kbps"], min(m["cap_video_kbps"], fit))


def args_for(path, rules):
    dur, w, h = probe(path)
    m = rules["master_encode"]
    k = target_kbps(dur, w, h, rules)
    return ["-c:v", m["video_codec"], "-preset", m["preset"], "-profile:v", m["profile"],
            "-pix_fmt", m["pix_fmt"], "-b:v", "%dk" % k,
            "-maxrate", "%dk" % int(k * m["maxrate_ratio"]),
            "-bufsize", "%dk" % int(k * m["bufsize_ratio"]),
            "-g", str(m["keyint_frames"])]


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    rules = json.load(open(RULES))
    print(" ".join(args_for(sys.argv[1], rules)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
