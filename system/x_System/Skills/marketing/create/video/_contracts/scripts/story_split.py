#!/usr/bin/env python3
"""Split a 9:16 master into Story parts of 60 seconds or less, losslessly.

Design goals: Stories may spill over multiple videos, and
ideally without rendering a new version.

Neither the Instagram API, the Facebook Story API nor the posting relay
(Blotato) splits a long video: each Story post takes one video of 3 to 60
seconds. The Instagram app splits only manual uploads. So this script does the
split at posting time:

- Stream copy only (ffmpeg -c copy). No re-encode, no new render, same pixels.
- Cuts land on keyframes. Masters from the finalize step have a keyframe at
  least every 2 seconds, plus one at most scene changes.
- Prefers a keyframe inside a pause in the narration, so no part ends
  mid-word. Never leaves a last part under 3 seconds.
- Checks every part against the Story rules in ../platform-rules.json and
  writes a manifest the poster reads to publish the parts in order.

Usage:
  story_split.py MASTER_9x16.mp4 [--out-dir DIR] [--dest instagram_story]
                 [--part-max 59.5] [--dry-run] [--json]

Exit code: 0 when every part fits. 1 when a part breaks a Story rule (usually
an old master over 100 MB per minute: run it through the finalize encode once,
never a new render).
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "..", "platform-rules.json")
sys.path.insert(0, HERE)
from platform_fit_qa import check, probe, mmss  # noqa: E402


def keyframes(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
         "-show_entries", "frame=pts_time", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True)
    ks = sorted({round(float(x.strip(", ")), 3) for x in out.stdout.split() if x.strip(", ")})
    return [k for k in ks if k > 0]


def pauses(path):
    """Return (start, end) spans of near-silence in the audio."""
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
         "silencedetect=noise=-32dB:d=0.18", "-f", "null", "-"],
        capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out.stderr)]
    return list(zip(starts, ends))


def plan_cuts(dur, keys, quiet, part_max, part_min=3.0, look_back=20.0):
    cuts, start = [], 0.0
    while dur - start > part_max:
        hi = start + part_max
        lo = max(start + part_min, hi - look_back)
        cands = [k for k in keys if lo <= k <= hi and dur - k >= part_min]
        if not cands:
            cands = [k for k in keys if start + part_min <= k <= hi]
        if not cands:
            raise RuntimeError("no keyframe between %s and %s: the master needs the finalize encode (keyframe every 2 s)" % (mmss(start), mmss(hi)))
        in_pause = [k for k in cands if any(a - 0.05 <= k <= b + 0.05 for a, b in quiet)]
        cut = max(in_pause) if in_pause else max(cands)
        cuts.append(cut)
        start = cut
    return cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("master")
    ap.add_argument("--out-dir")
    ap.add_argument("--dest", default="instagram_story")
    ap.add_argument("--part-max", type=float)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    rules = json.load(open(RULES))
    d = rules["destinations"][a.dest]
    part_max = a.part_max or d.get("split_part_max_s", d["max_duration_s"] - 0.5)
    m = probe(a.master)
    dur = m["duration_s"]
    cuts = plan_cuts(dur, keyframes(a.master), pauses(a.master), part_max) if dur > part_max else []
    bounds = [0.0] + cuts + [dur]
    stem = os.path.splitext(os.path.basename(a.master))[0]
    out_dir = a.out_dir or os.path.join(os.path.dirname(os.path.abspath(a.master)), stem + " - Story parts")
    n = len(bounds) - 1
    parts, ok = [], True

    if n == 1:
        status, reasons = check(m, dict(d, max_duration_s=d["max_duration_s"]), rules["relay"])
        parts.append({"part": 1, "of": 1, "file": a.master, "start": 0.0, "end": round(dur, 3),
                      "status": status, "reasons": reasons})
        ok = status != "SKIP"
    else:
        if not a.dry_run:
            os.makedirs(out_dir, exist_ok=True)
            # One stream-copy extraction per part. Input seeking lands exactly on the planned keyframe.
            # (The segment muxer was tested and cut one keyframe late, which can push a part past 60 s.)
            for i in range(n):
                f = os.path.join(out_dir, stem + " - Story %02d.mp4" % (i + 1))
                cmd = ["ffmpeg", "-v", "error", "-y"]
                if bounds[i] > 0:
                    cmd += ["-ss", "%.3f" % bounds[i]]
                cmd += ["-i", a.master, "-t", "%.3f" % (bounds[i + 1] - bounds[i]), "-map", "0", "-c", "copy",
                        "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", f]
                subprocess.run(cmd, check=True)
        for i in range(n):
            f = os.path.join(out_dir, stem + " - Story %02d.mp4" % (i + 1))
            row = {"part": i + 1, "of": n, "file": f, "start": round(bounds[i], 3), "end": round(bounds[i + 1], 3)}
            if a.dry_run:
                est_mb = m["size_mb"] * (bounds[i + 1] - bounds[i]) / dur
                row["status"] = "SKIP" if est_mb > d["max_file_mb"] else "OK"
                row["reasons"] = ["about %.0f MB, limit %d MB" % (est_mb, d["max_file_mb"])] if row["status"] == "SKIP" else []
            else:
                pm = probe(f)
                row["status"], row["reasons"] = check(pm, d, rules["relay"])
                row["size_mb"] = round(pm["size_mb"], 1)
                row["duration"] = mmss(pm["duration_s"])
            ok = ok and row["status"] != "SKIP"
            parts.append(row)

    report = {"master": a.master, "destination": d["label"], "duration": mmss(dur), "parts": parts,
              "lossless": True, "fits": ok}
    if not a.dry_run and n > 1:
        json.dump(report, open(os.path.join(out_dir, "manifest.json"), "w"), indent=2)
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        print("%s: %s, %d %s part%s, lossless split" % (os.path.basename(a.master), mmss(dur), n, d["label"], "" if n == 1 else "s"))
        for p in parts:
            print("  %d/%d  %s to %s  %s%s" % (p["part"], p["of"], mmss(p["start"]), mmss(p["end"]), p["status"],
                                              "" if not p["reasons"] else ": " + "; ".join(p["reasons"])))
        if not ok:
            print("  FIX: a part breaks a Story rule. If it is file size, the master predates the platform-safe finalize encode: "
                  "run the finalize encode on this master once (same video, no new render), then split again.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
