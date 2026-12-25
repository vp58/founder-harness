#!/usr/bin/env python3
"""QA gate for a cinematic live-action cut (ffmpeg edit of generated shots, no overlays).

final_delivery_gate.py reads HyperFrames and Remotion sources, so it cannot gate a film that has no composition.
This runs the file-level checks that still apply and writes the same <master>.gate.json stamp, engine "film",
so video_delivery_gate.py and add_video_lab_entry.py can read it.

usage: film_qa.py <project-dir> <master.mp4> --expect 9:16|4:5 --seconds 30 --frames-reviewed "<who, what was checked>"
Gates: geometry, full_bleed, duration, loudness, silence, frame_review (a person or vision model read the frame
sheet for overlay text, garbled in-scene text, faces, hands and continuity; pass the note or the gate fails),
no_paper (a two-sample vision judge, ad_grader.py paper: any paper checklist, clipboard, printed list or paper
form in frame fails, and a judge error fails. Owner rule: "don't show paper checklist, it makes the product look
low tech")."""
import argparse, hashlib, json, re, subprocess, sys, time
SIZES = {"9:16": (1080, 1920), "4:5": (1080, 1350), "16:9": (1920, 1080), "1:1": (1080, 1080)}
ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("master"); ap.add_argument("--expect", required=True, choices=list(SIZES))
ap.add_argument("--seconds", type=float, required=True); ap.add_argument("--frames-reviewed", default=""); a = ap.parse_args()
def md5(p): return hashlib.md5(open(p, "rb").read()).hexdigest()
def sh(c): return subprocess.run(c, capture_output=True, text=True)
gates = []
def gate(name, ok, note): gates.append({"gate": name, "rc": 0 if ok else 1, "secs": 0, "tail": [note]})
pr = json.loads(sh(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", a.master]).stdout)
v = [s for s in pr["streams"] if s["codec_type"] == "video"][0]; au = [s for s in pr["streams"] if s["codec_type"] == "audio"]
W, H = SIZES[a.expect]
gate("geometry", (v["width"], v["height"]) == (W, H) and v.get("sample_aspect_ratio", "1:1") in ("1:1", "0:1") and v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p" and bool(au),
     "%dx%d %s %s audio=%d" % (v["width"], v["height"], v["codec_name"], v["pix_fmt"], len(au)))
dur = float(pr["format"]["duration"]); gate("duration", abs(dur - a.seconds) <= 0.25, "%.2fs, expected %.2fs" % (dur, a.seconds))
cd = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", a.master, "-vf", "fps=2,cropdetect=limit=16:round=2:reset=0", "-f", "null", "-"]).stderr
crops = re.findall(r"crop=(\d+):(\d+):", cd); last = crops[-1] if crops else None
gate("full_bleed", bool(last) and int(last[0]) >= W - 8 and int(last[1]) >= H - 8, "cropdetect %s" % (last,))
lo = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", a.master, "-af", "silencedetect=noise=-55dB:d=1.5,ebur128", "-f", "null", "-"]).stderr
m = re.findall(r"I:\s+(-?[\d.]+) LUFS", lo); I = float(m[-1]) if m else None
gate("loudness", I is not None and -18.5 <= I <= -13.5, "integrated %s LUFS (target -16)" % I)
sil = re.findall(r"silence_start: ([\d.]+)", lo); gate("silence", not sil, "silent gaps at %s" % sil if sil else "no gap over 1.5 s")
gate("frame_review", bool(a.frames_reviewed.strip()), a.frames_reviewed or "no frame review recorded")
import os
GRADER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "meta-ads", "scripts", "ad_grader.py")
try:
    pc = subprocess.run([sys.executable, GRADER, "paper", "--video", a.master], capture_output=True, text=True, timeout=1200)
    pj = json.loads((pc.stdout.strip().splitlines() or ["{}"])[-1])
    gate("no_paper", pc.returncode == 0 and pj.get("pass") is True,
         "no paper checklist or clipboard seen" if pj.get("pass") else "paper seen: %s %s" % (pj.get("low_tech"), pj.get("errors") or ""))
except Exception as e:
    gate("no_paper", False, "paper judge did not answer: %s" % e)
# Device screens (owner decision to integrate the new screen system for computer and phone):
# every phone or laptop screen is the real app at real size, composited like a filmed object. Rule 29.
DSQ = os.path.join(os.path.dirname(GRADER), "..", "..", "create", "video", "_contracts", "scripts", "device_screen_qa.py")
try:
    dq = subprocess.run([sys.executable, DSQ, a.master], capture_output=True, text=True, timeout=1200)
    gate("device_screens", dq.returncode == 0, (dq.stdout.strip().splitlines() or [dq.stderr.strip()[-200:]])[-1])
except Exception as e:
    gate("device_screens", False, "device screen judge did not answer: %s" % e)
ok = all(g["rc"] == 0 for g in gates)
s = {"pass": ok, "project": a.project, "engine": "film", "composition": None, "aspect": a.expect, "size": [W, H], "master": a.master, "master_md5": md5(a.master),
     "discord": None, "copy_md5": None, "gates": gates, "errors": [g["gate"] + ": " + g["tail"][0] for g in gates if g["rc"]], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
json.dump(s, open(a.master + ".gate.json", "w"), indent=1)
print("PASS" if ok else "FAIL", a.master)
for g in gates: print("  %-13s rc=%d %s" % (g["gate"], g["rc"], g["tail"][0]))
sys.exit(0 if ok else 1)
