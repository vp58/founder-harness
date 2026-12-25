#!/usr/bin/env python3
"""Check a finished video against every platform it can be posted to.

Reads _contracts/platform-rules.json (the one source of truth) and ffprobes the
master. For each destination that takes this aspect ratio it prints OK, WARN or
SKIP with the reason and the fix, so a too-long or too-large cut is found at
render time and not by the posting task days later.

Design goal: encode the technical rules of all target video platforms so
videos are produced to match them from the start.

Usage:
  platform_fit_qa.py MASTER.mp4 [MASTER2.mp4 ...] [--json] [--strict]
                     [--only linkedin,x] [--all-destinations]

Exit code: 0 unless --strict is passed and a destination in the weekly posting
task would be skipped. Report-only by default, so it never blocks a render
until it is wired into final_delivery_gate.py on purpose.
"""
import argparse
import datetime
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = os.path.join(HERE, "..", "platform-rules.json")


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,profile,width,height,pix_fmt,r_frame_rate,sample_rate,channels,bit_rate"
         ":format=duration,size,bit_rate,format_name",
         "-of", "json", path], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError("ffprobe failed on %s: %s" % (path, out.stderr.strip()))
    j = json.loads(out.stdout)
    v = next((s for s in j["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in j["streams"] if s.get("codec_type") == "audio"), None)
    if not v:
        raise RuntimeError("no video stream in %s" % path)
    num, _, den = (v.get("r_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    fmt = j["format"]
    dur = float(fmt.get("duration") or 0)
    size = int(fmt.get("size") or os.path.getsize(path))
    vkbps = int(v.get("bit_rate") or 0) / 1000 or (size * 8 / dur / 1000 if dur else 0)
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return {
        "path": path, "duration_s": dur, "size_mb": size / 1048576.0,
        "width": int(v["width"]), "height": int(v["height"]), "fps": fps,
        "vcodec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"), "video_kbps": vkbps,
        "acodec": a.get("codec_name") if a else None,
        "audio_rate": int(a.get("sample_rate") or 0) if a else 0,
        "container": "mp4" if ext in ("mp4", "m4v") else ext,
    }


def aspect_of(w, h):
    r = w / float(h)
    for name, val in (("16:9", 16 / 9.0), ("9:16", 9 / 16.0), ("1:1", 1.0), ("4:5", 0.8)):
        if abs(r - val) / val < 0.02:
            return name
    return "%d:%d" % (w, h)


def mmss(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60)


def check(m, d, relay):
    """Return (status, [reasons]) for one master against one destination."""
    skip, warn = [], []
    dur, size = m["duration_s"], m["size_mb"]
    if d.get("min_duration_s") and dur < d["min_duration_s"]:
        skip.append("runs %s, minimum is %ss" % (mmss(dur), d["min_duration_s"]))
    split = []
    if d.get("split_ok") and dur > d["max_duration_s"]:
        # Stories may spill over multiple videos. story_split.py cuts
        # the master losslessly into parts; judge the size on the largest part, not the whole file.
        n = int(math.ceil(dur / d.get("split_part_max_s", d["max_duration_s"])))
        part_mb = size * d.get("split_part_max_s", d["max_duration_s"]) / dur
        split.append("posts as %d parts of 60 seconds or less: run story_split.py (lossless, no new render)" % n)
        size = part_mb  # the size check below then judges one part
    elif dur > d["max_duration_s"]:
        skip.append("runs %s, limit is %s: cut it to %s or shorter" % (mmss(dur), mmss(d["max_duration_s"]), mmss(d["max_duration_s"])))
    elif d.get("relay_max_duration_s") and dur > d["relay_max_duration_s"]:
        skip.append("runs %s, the posting relay lists %s (the platform itself allows %s): the posting task skips it today" % (
            mmss(dur), mmss(d["relay_max_duration_s"]), mmss(d["max_duration_s"])))
    elif d.get("warn_duration_s") and dur > d["warn_duration_s"]:
        warn.append("runs %s, over %s: %s" % (mmss(dur), mmss(d["warn_duration_s"]), d.get("warn_duration_note", "check the account")))
    limit = min(x for x in (d.get("max_file_mb"), d.get("relay_max_file_mb"), relay.get("max_file_mb")) if x)
    if size > limit:
        whose = "platform" if limit == d.get("max_file_mb") else "posting relay"
        kbps = int(limit * 0.97 * 8192 / dur) if dur else 0
        skip.append("file is %.0f MB, %s limit is %d MB: the master predates the platform-safe finalize encode (platform_master_args.py); encode it once at %d kbps total or lower, never a new render" % (size, whose, limit, kbps))
    needs_convert = []
    if d.get("containers") and m["container"] not in d["containers"]:
        needs_convert.append("container %s (wants %s)" % (m["container"], "/".join(d["containers"])))
    if d.get("video_codecs") and m["vcodec"] not in d["video_codecs"]:
        needs_convert.append("video codec %s (wants %s)" % (m["vcodec"], "/".join(d["video_codecs"])))
    if d.get("audio_codecs") and m["acodec"] and m["acodec"] not in d["audio_codecs"]:
        needs_convert.append("audio codec %s (wants %s)" % (m["acodec"], "/".join(d["audio_codecs"])))
    if d.get("pix_fmts") and m["pix_fmt"] not in d["pix_fmts"]:
        needs_convert.append("pixel format %s (wants %s)" % (m["pix_fmt"], "/".join(d["pix_fmts"])))
    if d.get("max_fps") and m["fps"] > d["max_fps"] + 0.01:
        needs_convert.append("%.0f frames a second (limit %s)" % (m["fps"], d["max_fps"]))
    if d.get("min_fps") and m["fps"] < d["min_fps"] - 0.01:
        needs_convert.append("%.0f frames a second (minimum %s)" % (m["fps"], d["min_fps"]))
    if d.get("max_width_px") and m["width"] > d["max_width_px"]:
        needs_convert.append("width %d (limit %d)" % (m["width"], d["max_width_px"]))
    if d.get("min_width_px") and m["width"] < d["min_width_px"]:
        needs_convert.append("width %d (minimum %d)" % (m["width"], d["min_width_px"]))
    if d.get("max_video_kbps") and m["video_kbps"] > d["max_video_kbps"]:
        needs_convert.append("video bitrate %d kbps (limit %d)" % (m["video_kbps"], d["max_video_kbps"]))
    if d.get("max_audio_rate_hz") and m["audio_rate"] > d["max_audio_rate_hz"]:
        needs_convert.append("audio rate %d Hz (limit %d)" % (m["audio_rate"], d["max_audio_rate_hz"]))
    if needs_convert:
        msg = "needs a re-export: " + ", ".join(needs_convert)
        # the relay only converts videos up to auto_convert_max_s
        (skip if dur > relay.get("auto_convert_max_s", 0) else warn).append(msg)
    if skip:
        return "SKIP", skip + split + warn
    if split:
        return "SPLIT", split + warn
    if warn:
        return "WARN", warn
    return "OK", []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("masters", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any posting-task destination would be skipped")
    ap.add_argument("--only", help="comma-separated destination keys")
    ap.add_argument("--all-destinations", action="store_true",
                    help="check every destination that accepts this aspect, not only the ones the weekly posting task sends it to")
    ap.add_argument("--rules", default=RULES)
    args = ap.parse_args()

    rules = json.load(open(args.rules))
    relay = rules["relay"]
    age = (datetime.date.today() - datetime.date.fromisoformat(rules["verified_at"])).days
    stale = age > rules.get("reverify_after_days", 90)
    only = set(args.only.split(",")) if args.only else None
    results, failed = [], False
    for path in args.masters:
        m = probe(path)
        asp = aspect_of(m["width"], m["height"])
        rows = []
        for key, d in rules["destinations"].items():
            if only and key not in only:
                continue
            if not only and not args.all_destinations and d.get("task_aspect") != asp:
                continue
            if asp not in d["aspects"]:
                continue
            status, reasons = check(m, d, relay)
            rows.append({"destination": key, "label": d["label"], "status": status, "reasons": reasons})
            if status == "SKIP" and d.get("task_aspect") == asp:
                failed = True
        results.append({"master": path, "aspect": asp, "duration": mmss(m["duration_s"]),
                        "size_mb": round(m["size_mb"], 1), "video_kbps": int(m["video_kbps"]), "rows": rows})
    if args.json:
        print(json.dumps({"rules_verified_at": rules["verified_at"], "rules_stale": stale, "results": results}, indent=2))
    else:
        if stale:
            print("NOTE: platform rules were last checked %d days ago. Re-read the sources in reference/platform-rules.md." % age)
        for r in results:
            print("%s  [%s, %s, %.1f MB, %d kbps]" % (os.path.basename(r["master"]), r["aspect"], r["duration"], r["size_mb"], r["video_kbps"]))
            if not r["rows"]:
                print("  no posting destination takes %s" % r["aspect"])
            for row in r["rows"]:
                print("  %-4s %s%s" % (row["status"], row["label"], "" if not row["reasons"] else ": " + "; ".join(row["reasons"])))
    return 1 if (args.strict and failed) else 0


if __name__ == "__main__":
    sys.exit(main())
