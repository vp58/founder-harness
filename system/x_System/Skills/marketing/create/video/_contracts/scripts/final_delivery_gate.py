#!/usr/bin/env python3
"""Final delivery gate: the last check between a rendered video and anyone seeing it (fail closed).

Why this exists: early renders shipped with animation glitches, small transition defects, and incorrect
portrait dimensions because QA gates were only enforced by worker briefs. An audit found that earlier
feature cuts shipped with only two of
the six QA gates (motion and choreography): the polish, vision, on-screen URL and tool icon gates were added to
the contract while those jobs were already running, and the briefs said they applied "from your next
round". Nothing checked the delivered file's dimensions against the cut it claims to be. This gate closes both
holes in one place, AFTER the render, so a brief written before a gate existed can no longer skip it.

What it does, per project (run on the computer that rendered, after finalize.sh, before any Drive upload, Discord post or Video Lab
entry):
  1. Expected geometry comes from the SOURCE composition (#root data-width / data-height in index.html), never
     from the file. The aspect must be one of 16:9 1920x1080, 9:16 1080x1920, 4:5 1080x1350, 1:1 1080x1080.
     --expect 9:16 (etc.) additionally pins the cut, and the file name's "- 9x16" style tag is cross-checked.
  2. ffprobe on the master AND the Discord copy: exact width x height, square pixels (SAR 1:1), display aspect
     equal to the expected aspect, no rotation metadata, H.264 yuv420p video plus an audio stream, duration
     within 0.25 s of the composition's data-duration.
  3. Full bleed: cropdetect over the whole file must report the full frame (no letterbox or pillarbox bars).
  4. The full gate suite on the source, every one exit 0: motion_qa_gate, choreography_qa, polish_qa (0 HIGH),
     polish_vision (0 HIGH, claude -p), onscreen_url_qa, tool_icon_qa, audio_qa (checks SFX and
     intro music levels: music-to-VO gap at least 18 dB,
     a real fade-in on the bed, and per-sfx sanity/peak-position checks; skips cleanly on projects with no
     src/audio.json).
  5. On pass, writes <master>.gate.json (md5 of the master and the Discord copy, every gate's result). The
     upload and post helpers (drive_replace_in_place.py, the Video Lab catalog steps) refuse a file with no
     matching pass stamp.

Remotion projects (added after an onboarding video, built in a separate
Remotion repo, could not be delivered because this gate only understood HyperFrames and exited 2 on "no
index.html"). The engine is detected from the project directory: index.html with a #root composition is
HyperFrames (unchanged behavior, it wins when both are present); remotion.config.* or a package.json that depends
on remotion / @remotion/cli is Remotion. For Remotion:
  1. Expected geometry and duration come from the SOURCE composition, read through the project's own Remotion CLI
     (`npx remotion compositions <entry>`), never from the file. --composition <id> names it; without the flag the
     id is matched against the master's file name, or used when the project registers exactly one composition.
  2. and 3. The same ffprobe geometry and cropdetect full-bleed checks as HyperFrames, on the master and the copy.
  4. The HyperFrames source gates cannot run (they seek index.html in a browser), so the Remotion suite runs on the
     rendered file instead: remotion_visual (the yourco-daily visual-v1 frame gate: edge clip, frame fill, blank
     frames, stroke-through-text candidates) and remotion_audio (no silent stretch of 2 s or more anywhere in the
     timeline, integrated loudness between -30 and -8 LUFS). The UI/UX Expert Council in the Remotion skills is a
     judgment review on top of this, not replaced by it.
  5. Same pass stamp, with "engine": "remotion" and the composition id recorded.

There is no waiver flag. A failing cut is fixed in source, re-rendered and re-gated, or reported as blocked.

usage: final_delivery_gate.py <project-dir> <master.mp4> [--discord <copy.mp4>] [--expect 9:16]
                              [--engine auto|hyperframes|remotion] [--composition <RemotionId>] [--entry src/index.ts]
       final_delivery_gate.py --check-stamp <file.mp4>     (exit 0 only if a matching pass stamp exists)
exit 0 pass, 1 fail, 2 tool error.
"""
import argparse, concurrent.futures, hashlib, json, os, re, subprocess, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080)}
TAGS = {"16x9": "16:9", "9x16": "9:16", "4x5": "4:5", "1x1": "1:1"}

# Phase 4 tiered execution waves:
#   - Wave A: shared single-browser DOM pass (vertical_layout, text_clip, legibility, typography, transitions)
#     + independent fast deterministic checks in parallel.
#   - Wave B: heavy deterministic DOM/motion checks (motion, choreography, polish) in parallel.
#   - Wave C1: Sonnet vision checks (still_space, device_screens, surface_view) in parallel (skipped if Wave A/B failed).
#   - Wave C2: Opus vision checks (design, vision) in parallel ONLY after Waves A, B, and C1 pass.
SHARED_DOM_NAMES = {"vertical_layout", "text_clip", "legibility", "typography", "transitions"}
WAVE_B_NAMES = {"motion", "choreography", "polish"}
WAVE_C1_SONNET_NAMES = {"still_space", "device_screens", "surface_view"}
WAVE_C2_OPUS_NAMES = {"design", "vision"}


def plan_waves(gates):
    """Partition ordered HyperFrames gates into fail-fast parallel waves while preserving every gate."""
    shared_dom, wave_a, wave_b, wave_c1, wave_c2 = [], [], [], [], []
    for item in gates:
        name = item[0]
        if name in SHARED_DOM_NAMES:
            shared_dom.append(item)
        elif name in WAVE_B_NAMES:
            wave_b.append(item)
        elif name in WAVE_C1_SONNET_NAMES:
            wave_c1.append(item)
        elif name in WAVE_C2_OPUS_NAMES:
            wave_c2.append(item)
        else:
            wave_a.append(item)
    return shared_dom, wave_a, wave_b, wave_c1, wave_c2


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def stamp_path(p):
    return p + ".gate.json"


def check_stamp(p):
    sp = stamp_path(p)
    if not os.path.exists(sp):
        # a Discord copy is stamped inside its master's stamp
        for f in os.listdir(os.path.dirname(os.path.abspath(p)) or "."):
            if f.endswith(".gate.json"):
                try:
                    s = json.load(open(os.path.join(os.path.dirname(os.path.abspath(p)), f)))
                except Exception:
                    continue
                if s.get("pass") and (s.get("copy_md5") or s.get("discord_md5")) == md5(p):
                    return True, "discord copy covered by " + f
        return False, "no final delivery gate stamp for " + p
    s = json.load(open(sp))
    if not s.get("pass"):
        return False, "stamp says FAIL: " + sp
    if s.get("master_md5") != md5(p):
        return False, "file changed after it passed the gate (md5 mismatch): " + p
    return True, "ok"


def composition(project):
    html = open(os.path.join(project, "index.html"), encoding="utf-8").read()
    m = re.search(r'<div[^>]*id="root"[^>]*>', html) or re.search(r'<[^>]*data-composition-id="main"[^>]*>', html)
    if not m:
        raise RuntimeError("no #root composition in index.html")
    tag = m.group(0)
    g = lambda k: re.search(k + r'="([0-9.]+)"', tag)
    w, h, d = g("data-width"), g("data-height"), g("data-duration")
    if not (w and h):
        raise RuntimeError("#root has no data-width/data-height")
    return int(float(w.group(1))), int(float(h.group(1))), (float(d.group(1)) if d else None)


REMOTION_CONFIGS = ("remotion.config.ts", "remotion.config.js", "remotion.config.mjs", "remotion.config.cjs")
REMOTION_ENTRIES = ("src/index.ts", "src/index.tsx", "src/index.js", "src/index.jsx", "remotion/index.ts", "remotion/index.tsx")
VISUAL_GATE = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "channels", "youtube", "automation", "yourco-daily",
                                            "modules", "qa", "visual-v1", "qa_gate.py"))
COMP_LINE = re.compile(r"^(\S+)\s+([0-9.]+)\s+(\d+)x(\d+)\s+(\d+)\s+\(([0-9.]+) sec\)\s*$")


def is_hyperframes(project):
    f = os.path.join(project, "index.html")
    if not os.path.exists(f):
        return False
    html = open(f, encoding="utf-8", errors="replace").read()
    return bool(re.search(r'<div[^>]*id="root"', html) or 'data-composition-id="main"' in html)


def is_remotion(project):
    if any(os.path.exists(os.path.join(project, c)) for c in REMOTION_CONFIGS):
        return True
    try:
        pj = json.load(open(os.path.join(project, "package.json")))
    except Exception:
        return False
    deps = {}
    for k in ("dependencies", "devDependencies"):
        deps.update(pj.get(k) or {})
    return "remotion" in deps or "@remotion/cli" in deps


def detect_engine(project):
    if is_hyperframes(project):
        return "hyperframes"
    if is_remotion(project):
        return "remotion"
    raise RuntimeError("%s is neither a HyperFrames project (index.html with a #root composition) nor a Remotion project "
                       "(remotion.config.* or a package.json depending on remotion)" % project)


def remotion_entry(project, entry=None):
    if entry:
        if not os.path.exists(os.path.join(project, entry)):
            raise RuntimeError("Remotion entry point %s not found in %s" % (entry, project))
        return entry
    for c in REMOTION_CONFIGS:
        f = os.path.join(project, c)
        if os.path.exists(f):
            m = re.search(r"setEntryPoint\(\s*['\"]([^'\"]+)['\"]", open(f, encoding="utf-8").read())
            if m:
                return os.path.normpath(m.group(1))
    for e in REMOTION_ENTRIES:
        if os.path.exists(os.path.join(project, e)):
            return e
    raise RuntimeError("no Remotion entry point found in %s (tried %s); pass --entry" % (project, ", ".join(REMOTION_ENTRIES)))


def parse_remotion_compositions(text):
    """Parse the table `npx remotion compositions` prints: id, fps, WxH, frames (secs)."""
    comps = {}
    for line in text.splitlines():
        m = COMP_LINE.match(line.strip())
        if m:
            cid, fps, w, h, frames, _secs = m.groups()
            fps = float(fps)
            comps[cid] = {"id": cid, "fps": fps, "width": int(w), "height": int(h),
                          "frames": int(frames), "duration": int(frames) / fps if fps else None}
    return comps


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def pick_composition(comps, master, wanted=None):
    if not comps:
        raise RuntimeError("the Remotion CLI listed no compositions")
    if wanted:
        if wanted not in comps:
            raise RuntimeError("composition %s not registered; available: %s" % (wanted, ", ".join(sorted(comps))))
        return comps[wanted]
    if len(comps) == 1:
        return next(iter(comps.values()))
    base = _norm(os.path.splitext(os.path.basename(master))[0])
    # longest matching id wins, so YourCoApprovals30 beats YourCoApprovals for "YourCoApprovals30 9x16.mp4"
    hits = sorted((c for cid, c in comps.items() if _norm(cid) and _norm(cid) in base), key=lambda c: -len(_norm(c["id"])))
    if len(hits) == 1 or (len(hits) > 1 and len(_norm(hits[0]["id"])) > len(_norm(hits[1]["id"]))):
        return hits[0]
    raise RuntimeError("cannot tell which Remotion composition %s is; pass --composition <id> (available: %s)"
                       % (os.path.basename(master), ", ".join(sorted(comps))))


def remotion_composition(project, master, wanted=None, entry=None, runner=None):
    entry = remotion_entry(project, entry)
    if runner is None:
        r = subprocess.run(["npx", "--no-install", "remotion", "compositions", entry], cwd=project,
                           capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise RuntimeError("remotion compositions failed (rc %d): %s" % (r.returncode, (r.stderr or r.stdout).strip()[-400:]))
        text = r.stdout
    else:
        text = runner(project, entry)
    c = pick_composition(parse_remotion_compositions(text), master, wanted)
    return c["width"], c["height"], c["duration"], c["id"]


def remotion_audio(p):
    """File-level audio sanity for a Remotion render: no silent stretch of 2 s or more, sane integrated loudness."""
    t = time.time()
    errs, notes = [], []
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-vn", "-af",
                          "silencedetect=noise=-50dB:d=2,ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    for i, s0 in enumerate(starts):
        e0 = ends[i] if i < len(ends) else None
        errs.append("silent stretch from %.2fs to %s" % (max(s0, 0), ("%.2fs" % e0) if e0 is not None else "the end"))
    m = re.findall(r"I:\s+(-?[0-9.]+) LUFS", out)
    if not m:
        errs.append("could not measure integrated loudness")
    else:
        lufs = float(m[-1])
        notes.append("integrated %.1f LUFS" % lufs)
        if lufs < -30 or lufs > -8:
            errs.append("integrated loudness %.1f LUFS outside -30 to -8" % lufs)
    tail = errs + notes or ["ok"]
    return {"gate": "remotion_audio", "rc": 1 if errs else 0, "secs": round(time.time() - t), "tail": tail[-6:]}


def probe(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height,sample_aspect_ratio,display_aspect_ratio,pix_fmt:stream_side_data=rotation:stream_tags=rotate:format=duration",
                          "-of", "json", p], capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError("ffprobe failed on %s: %s" % (p, out.stderr.strip()))
    return json.loads(out.stdout)


def full_bleed(p, W, H):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-vf", "fps=4,cropdetect=limit=16:round=2:reset=0",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    crops = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", out)
    if not crops:
        return False, "cropdetect produced nothing"
    w, h, x, y = map(int, crops[-1])
    # reset=0 accumulates the union of non-black content over the whole file: it must be the full frame
    if w >= W - 4 and h >= H - 4:
        return True, "full frame %dx%d" % (w, h)
    return False, "content only fills %dx%d at %d,%d of %dx%d: bars" % (w, h, x, y, W, H)


def geometry(p, W, H, dur, label, errs):
    j = probe(p)
    v = [s for s in j["streams"] if s.get("codec_type") == "video"]
    a = [s for s in j["streams"] if s.get("codec_type") == "audio"]
    if not v:
        errs.append("%s: no video stream" % label); return
    v = v[0]
    if (v.get("width"), v.get("height")) != (W, H):
        errs.append("%s: %sx%s, expected %dx%d" % (label, v.get("width"), v.get("height"), W, H))
    sar = v.get("sample_aspect_ratio", "1:1")
    if sar not in ("1:1", "0:1", "N/A"):
        errs.append("%s: non-square pixels SAR %s (displays as a different shape)" % (label, sar))
    dar = v.get("display_aspect_ratio")
    if dar and dar not in ("0:1", "N/A"):
        n, d = map(int, dar.split(":"))
        if abs(n / d - W / H) > 0.005:
            errs.append("%s: display aspect %s, expected %d:%d" % (label, dar, W, H))
    rot = [sd.get("rotation") for sd in v.get("side_data_list", []) if "rotation" in sd] + ([v.get("tags", {}).get("rotate")] if v.get("tags", {}).get("rotate") else [])
    if any(r not in (0, "0", None) for r in rot):
        errs.append("%s: rotation metadata %s (players will turn it)" % (label, rot))
    if v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p":
        errs.append("%s: %s %s, expected h264 yuv420p" % (label, v.get("codec_name"), v.get("pix_fmt")))
    if not a:
        errs.append("%s: no audio stream" % label)
    fd = float(j.get("format", {}).get("duration", 0))
    if dur and abs(fd - dur) > 0.25:
        errs.append("%s: duration %.2fs, composition is %.2fs" % (label, fd, dur))
    ok, why = full_bleed(p, W, H)
    if not ok:
        errs.append("%s: not full bleed, %s" % (label, why))


def apply_choreography_rate(gates, fps):
    """Pass the master's frame rate to choreography_qa by gate name (never positional index).

    Identify gates by name because inserting a gate at gates[0] can change which gate
    gates[1] selects, potentially running motion_qa_gate.py
    at 60 samples/sec (7 to 50 min per cut) instead of its 10/s design rate.
    """
    if not fps or fps <= 0:
        return False
    for name, cmd in gates:
        if name == "choreography":
            if "--rate" not in cmd:
                cmd.extend(["--rate", "%g" % fps])
            return True
    return False


def run_gate(name, cmd, tmp):
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    tail = (r.stdout + r.stderr).strip().splitlines()[-6:]
    return {"gate": name, "rc": r.returncode, "secs": round(time.time() - t), "tail": tail}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?")
    ap.add_argument("master", nargs="?")
    ap.add_argument("--discord")
    ap.add_argument("--expect", choices=sorted(ASPECTS))
    ap.add_argument("--check-stamp")
    ap.add_argument("--engine", choices=("auto", "hyperframes", "remotion"), default="auto")
    ap.add_argument("--composition", help="Remotion composition id (default: matched from the master file name)")
    ap.add_argument("--entry", help="Remotion entry point relative to the project (default: from remotion.config or src/index.ts)")
    ap.add_argument("--tmp", default=os.environ.get("TMPDIR", "/tmp"))
    ap.add_argument("--no-fail-fast", action="store_true", help="run all vision gates even when deterministic checks already failed")
    ap.add_argument("--serial", action="store_true", help="disable parallel waves and shared single-browser DOM consolidation")
    a = ap.parse_args()
    if a.check_stamp:
        ok, why = check_stamp(a.check_stamp)
        print(why)
        sys.exit(0 if ok else 1)
    if not (a.project and a.master):
        ap.error("project and master are required")
    errs = []
    comp_id = None
    try:
        engine = detect_engine(a.project) if a.engine == "auto" else a.engine
        if engine == "hyperframes":
            W, H, dur = composition(a.project)
        else:
            W, H, dur, comp_id = remotion_composition(a.project, a.master, a.composition, a.entry)
    except Exception as e:
        print("TOOL ERROR:", e); sys.exit(2)
    asp = [k for k, v in ASPECTS.items() if v == (W, H)]
    if not asp:
        errs.append("composition is %dx%d, not a delivery size (%s)" % (W, H, ", ".join("%s %dx%d" % (k, *v) for k, v in ASPECTS.items())))
    if a.expect and ASPECTS[a.expect] != (W, H):
        errs.append("composition is %dx%d but this cut must be %s %dx%d" % (W, H, a.expect, *ASPECTS[a.expect]))
    for tag, k in TAGS.items():
        if re.search(r"\b" + tag + r"\b", os.path.basename(a.master)) and ASPECTS[k] != (W, H):
            errs.append("file is named %s but the composition is %dx%d" % (tag, W, H))
    try:
        geometry(a.master, W, H, dur, "master", errs)
        if a.discord:
            geometry(a.discord, W, H, dur, "discord copy", errs)
    except Exception as e:
        print("TOOL ERROR:", e); sys.exit(2)
    p = os.path.basename(os.path.normpath(a.project))
    t = a.tmp
    py = sys.executable
    # Use a unique evidence directory for each run to keep concurrent
    # projects on the same host from mixing vision evidence.
    # Include the run ID in evidence paths. Paths based only on the project name
    # are unique per PROJECT but not per RUN, so two concurrent
    # runs of gates for two DIFFERENT projects should not have collided on project basename alone, but the
    # underlying capture/ask pipeline showed cross-talk regardless (root cause inside the render/CLI layer not
    # fully isolated to its own out-dir). Closed at this layer by keying every path on project + master file
    # hash + a random run id, so no two runs, same project or different, ever share a directory or filename.
    run_id = "%s-%s-%d-%s" % (p, md5(a.master)[:10], os.getpid(), uuid.uuid4().hex[:8])
    gates = [
        # Vertical layout gate: most 9:16 gate failures happen on
        # layout a DOM check sees before render: copy in the Reels/Shorts/TikTok bands, cards past the frame, a
        # top-heavy unrecomposed frame, a static end hold. Zones: ../vertical-safe-zones.json. Skips 16:9.
        ("vertical_layout", [py, os.path.join(HERE, "vertical_layout_lint.py"), a.project, "--json-out", "%s/fg-vlayout-%s.json" % (t, run_id)]),
        ("motion", [py, os.path.join(HERE, "motion_qa_gate.py"), a.project, "--json-out", "%s/fg-motion-%s.json" % (t, run_id), "--quiet"]),
        ("choreography", [py, os.path.join(HERE, "choreography_qa.py"), a.project, "--json-out", "%s/fg-choreo-%s.json" % (t, run_id), "--quiet"]),
        ("polish", [py, os.path.join(HERE, "polish_qa.py"), a.project, "--out-dir", "%s/fg-polish-%s" % (t, run_id), "--json-out", "%s/fg-polish-%s.json" % (t, run_id), "--quiet"]),
        ("vision", [py, os.path.join(HERE, "polish_vision.py"), a.project, "--polish-json", "%s/fg-polish-%s.json" % (t, run_id), "--out-dir", "%s/fg-vision-%s" % (t, run_id), "--json-out", "%s/fg-vision-%s.json" % (t, run_id)]),
        ("onscreen_url", [py, os.path.join(HERE, "onscreen_url_qa.py"), a.project, "--quiet"]),
        # Design QA (Apple HIG spacing and layout standards across the video): checks
        # every UI mock in every settled frame, 8 pt grid, centring, row rhythm, type, contrast,
        # plus a HIG vision review of every mock.
        ("design", [py, os.path.join(HERE, "design_qa.py"), a.project, "--json-out", "%s/fg-design-%s.json" % (t, run_id), "--out-dir", "%s/fg-design-%s" % (t, run_id)]),
        ("tool_icon", [py, os.path.join(HERE, "tool_icon_qa.py"), a.project]),
        # UI variety gate (avoid repeating identical layouts): listicle tool scenes must be different, product-true interfaces
        ("ui_variety", [py, os.path.join(HERE, "ui_variety_qa.py"), a.project]),
        ("audio", [py, os.path.join(HERE, "audio_qa.py"), a.project, "--json-out", "%s/fg-audio-%s.json" % (t, run_id)]),
        # Audio glitch detection (catches mid-clip artifacts):
        # P0 glitch scan of the rendered mix: clicks, clipping, dropouts, slam-ins and silence gaps.
        # Audio source check (prevents mismatched narration across aspect cuts): every aspect cut must carry
        # its own video's narration and bed, byte-identical to the sibling cut, never another project's, and the
        # rendered mix must follow that narration.
        ("audio_source", [py, os.path.join(HERE, "audio_source_qa.py"), a.project, a.master, "--json-out", "%s/fg-audiosrc-%s.json" % (t, run_id)]),
        ("audio_glitch", [py, os.path.join(HERE, "audio_glitch_qa.py"), a.master, "--project", a.project, "--json-out", "%s/fg-glitch-%s.json" % (t, run_id)]),
        # Flicker and frame-integrity check: luma flashes, black frames, tile shimmer (scene text torn
        # into the next scene, moire on zoomed screenshots) and single frozen frames, on the rendered master.
        ("flicker", [py, os.path.join(HERE, "flicker_qa.py"), a.master, "--project", a.project, "--json-out", "%s/fg-flicker-%s.json" % (t, run_id)]),
        # Still-space check (avoid prolonged static periods with large blank canvas areas):
        # flags scenes that sit mostly empty or unchanged for seconds, found on the rendered frames, ruled by a judge
        # so a deliberate centred hero passes. Principles: SKILL.md "Every second earns the frame".
        ("still_space", [py, os.path.join(HERE, "still_space_qa.py"), a.master, "--out-dir", "%s/fg-still-%s" % (t, run_id), "--json-out", "%s/fg-still-%s.json" % (t, run_id)]),
        ("opener", [py, os.path.join(HERE, "vo_opener_qa.py"), a.project]),
        # Feature opener check (open directly on the feature rather than a problem hook): a YourCompany
        # feature video's title slide and first spoken line must name the feature plainly. Skips non yourco-feat projects.
        ("feature_opener", [py, os.path.join(HERE, "feature_opener_qa.py"), a.project]),
        # Surface consistency check (verify whether steps occur in the YourCompany UI or
        # another/multiple surfaces): SURFACES.json says which app each step happens in, and it
        # must agree with the script, the scenes and the page. surface_view below checks the rendered master.
        ("feature_surface", [py, os.path.join(HERE, "feature_surface_qa.py"), a.project]),
        # Number consistency and alignment checks (e.g., VO number mismatching on-screen counter, off-center badge icon):
        # nothing above checks that a NUMBER rendered on screen matches the VO, or that a glyph/icon sits
        # centered in its container. Both are classes of defect (any counter, any badge), not one-offs.
        ("number_consistency", [py, os.path.join(HERE, "number_consistency_qa.py"), a.project, "--json-out", "%s/fg-numbers-%s.json" % (t, run_id)]),
        ("alignment", [py, os.path.join(HERE, "alignment_qa.py"), a.project, "--json-out", "%s/fg-alignment-%s.json" % (t, run_id)]),
        # Deterministic preflight, legibility, and transition gates: every class
        # of defect surfaced in early review rounds now has its own deterministic gate.
        #   preflight: symbols typed into round badges, index.html vs template drift, missing assets (blank photo/logo)
        #   legibility: any text below 9 px at phone width (360 px wide frame), held for 1 s or more
        #   transitions: a plain crossfade where the storyboard says shape wipes only
        ("preflight", [py, os.path.join(HERE, "source_preflight_qa.py"), a.project, "--json-out", "%s/fg-preflight-%s.json" % (t, run_id)]),
        ("legibility", [py, os.path.join(HERE, "legibility_qa.py"), a.project, "--json-out", "%s/fg-legibility-%s.json" % (t, run_id)]),
        ("transitions", [py, os.path.join(HERE, "transition_qa.py"), a.project, "--json-out", "%s/fg-transitions-%s.json" % (t, run_id)]),
        # UI hierarchy check (prevent cramped layouts with uniform text sizing): app screens need one focus, few words and
        # real size contrast. System: videos/yourco-studio-shared/UI-SYSTEM.md. Skips non yourco-feat projects.
        ("ui_hierarchy", [py, os.path.join(HERE, "ui_hierarchy_qa.py"), a.project, "--json-out", "%s/fg-uihier-%s.json" % (t, run_id)]),
        # Brand system check (including animated end cards): enforces
        # brand tokens and brand headline typography all the way through,
        # and an end card with a black-and-white subject, flat shapes and at most two brand colours. Skips non yourco-feat projects.
        ("brand_system", [py, os.path.join(HERE, "brand_system_qa.py"), a.project]),
        # Text clipping check: glyph boxes
        # sampled 8x per second, checked against the frame, the safe area, their clipping container, and anything
        # opaque drawn over them. Runs on every aspect ratio the project builds.
        ("text_clip", [py, os.path.join(HERE, "text_clip_qa.py"), a.project, "--json-out", "%s/fg-textclip-%s.json" % (t, run_id)]),
        # Typography spacing check (Apple HIG-level font spacing): cap-relative
        # padding around text in every container, stacked-line gaps, optical centring in pills, tracking and leading.
        ("typography", [py, os.path.join(HERE, "typography_qa.py"), a.project, "--json-out", "%s/fg-typography-%s.json" % (t, run_id)]),
        # Limb animation guard (prevents distorted limb tweens): figures hold static poses;
        # any tween or CSS animation on an arm, hand or other limb fails. Gestures move the whole figure.
        ("limb_motion", [py, os.path.join(HERE, "limb_motion_qa.py"), a.project, "--json-out", "%s/fg-limb-%s.json" % (t, run_id)]),
        # Rendered-frame QA check (catches render-time glitches missed by DOM checks):
        # every source gate above reads the DOM; this one reads the RENDERED frames of the master, for HyperFrames too.
        ("rendered_visual", [py, VISUAL_GATE, "--video", a.master, "--out-dir", "%s/fg-rvisual-%s" % (t, run_id)]),
        # Device screen fidelity check: every phone or
        # laptop screen must be the real app at real size (cinematic format rule 29). Vision judge on the master.
        ("device_screens", [py, os.path.join(HERE, "device_screen_qa.py"), a.master, "--json-out", "%s/fg-devscreen-%s.json" % (t, run_id)]),
        # A viewer who is not told the answer names the app in each scene; it must be the declared one.
        ("surface_view", [py, os.path.join(HERE, "feature_surface_qa.py"), a.project, "--master", a.master, "--json-out", "%s/fg-surface-%s.json" % (t, run_id)]),
    ]
    # choreography samples at the master's real frame rate, so a one-frame pop at 60 fps cannot slip between samples
    try:
        _fr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                              "-of", "csv=p=0", a.master], capture_output=True, text=True).stdout.strip()
        _n, _d = (_fr.split("/") + ["1"])[:2]
        _fps = float(_n) / float(_d or 1)
        apply_choreography_rate(gates, _fps)
    except Exception:  # noqa: BLE001
        pass
    # The source gated must be the source rendered. index.html saved after the master = stale gate run.
    _idx = os.path.join(a.project, "index.html")
    if engine == "hyperframes" and os.path.exists(_idx) and os.path.getmtime(_idx) > os.path.getmtime(a.master) + 5:
        errs.append("source drift: %s was saved after the master was rendered, so the gates would check a different "
                    "source than the video. Re-render, then gate." % _idx)
    # A gate that prints "skipping" did not run. That fails unless the project declares it not applicable
    # in hyperframes.json as "qa_not_applicable": ["audio", ...].
    _na = []
    try:
        _na = json.load(open(os.path.join(a.project, "hyperframes.json"))).get("qa_not_applicable") or []
    except Exception:  # noqa: BLE001
        _na = []
    results = []
    if engine == "remotion":
        # The HyperFrames source gates seek index.html in a browser and cannot read a Remotion project, so the
        # Remotion suite runs on the rendered master instead (see the module docstring).
        gates = [("remotion_visual", [py, VISUAL_GATE, "--video", a.master, "--out-dir", "%s/fg-rvisual-%s" % (t, run_id)]),
                 ("still_space", [py, os.path.join(HERE, "still_space_qa.py"), a.master, "--out-dir", "%s/fg-still-%s" % (t, run_id), "--json-out", "%s/fg-still-%s.json" % (t, run_id)]),
                 ("device_screens", [py, os.path.join(HERE, "device_screen_qa.py"), a.master, "--json-out", "%s/fg-devscreen-%s.json" % (t, run_id)]),
                 ("surface_view", [py, os.path.join(HERE, "feature_surface_qa.py"), a.project, "--master", a.master, "--json-out", "%s/fg-surface-%s.json" % (t, run_id)])]
        results.append(remotion_audio(a.master))
        if results[-1]["rc"] != 0:
            errs.append("remotion_audio gate failed (rc 1): %s" % " | ".join(results[-1]["tail"]))
    def record_result(name, cmd, r):
        if r["rc"] == 0 and engine != "remotion" and name not in _na and any("skipping" in ln.lower() for ln in r["tail"]):
            r["rc"] = 1; r["tail"].append("gate skipped itself and the project does not declare it in qa_not_applicable")
        results.append(r)
        if r["rc"] != 0:
            json_out = next((arg for i, arg in enumerate(cmd) if i > 0 and cmd[i - 1] == "--json-out"), None)
            highs = None
            if name == "vision" and json_out and os.path.exists(json_out):
                try:
                    j = json.load(open(json_out))
                    defs = j.get("defects") or []
                    highs = [d for d in defs if d.get("severity") == "high"]
                except Exception:  # noqa: BLE001
                    highs = None
            if highs is not None:
                if highs:
                    errs.append("%s gate failed (rc %d), %d HIGH finding(s): %s" % (
                        name, r["rc"], len(highs),
                        " || ".join("%.2fs %s: %s" % (h.get("t") or 0, h.get("where") or h.get("category") or "?", h.get("issue") or "") for h in highs)))
                else:
                    errs.append("%s gate failed (rc %d) with no HIGH findings in its own report; treat as a tool "
                                 "problem, not a content problem: %s" % (name, r["rc"], " | ".join(r["tail"][-2:])))
            else:
                errs.append("%s gate %s (rc %d): %s" % (name, "tool error" if r["rc"] == 2 else "failed", r["rc"], " | ".join(r["tail"][-2:])))

    def run_wave(items, max_workers):
        if not items:
            return
        if len(items) == 1 or max_workers <= 1:
            for name, cmd in items:
                record_result(name, cmd, run_gate(name, cmd, t))
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [(name, cmd, pool.submit(run_gate, name, cmd, t)) for name, cmd in items]
            for name, cmd, fut in futs:
                record_result(name, cmd, fut.result())

    if engine == "remotion" or a.serial:
        for name, cmd in gates:
            record_result(name, cmd, run_gate(name, cmd, t))
    else:
        shared_dom, wave_a, wave_b, wave_c1, wave_c2 = plan_waves(gates)
        cmd_by_name = {name: cmd for name, cmd in gates}
        # Wave A: shared single-browser DOM pass + independent fast deterministic checks in parallel
        shared_json_outs = {}
        for name, cmd in shared_dom:
            jo = next((arg for i, arg in enumerate(cmd) if i > 0 and cmd[i - 1] == "--json-out"), None)
            if jo:
                shared_json_outs[name] = jo
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            dom_fut = None
            if shared_dom:
                import shared_dom_qa
                dom_fut = pool.submit(shared_dom_qa.run_shared_dom, a.project, shared_json_outs)
            a_futs = [(name, cmd, pool.submit(run_gate, name, cmd, t)) for name, cmd in wave_a]
            if dom_fut is not None:
                for dr in dom_fut.result():
                    if dr["gate"] in cmd_by_name:
                        record_result(dr["gate"], cmd_by_name[dr["gate"]], dr)
            for name, cmd, fut in a_futs:
                record_result(name, cmd, fut.result())

        # Wave B: heavy deterministic DOM/motion checks in parallel (motion, choreography, polish)
        run_wave(wave_b, max_workers=2)

        # Wave C1 (Sonnet Vision) & Wave C2 (Opus Vision): fail-fast if deterministic waves already failed
        if errs and not a.no_fail_fast:
            for name, _ in wave_c1 + wave_c2:
                results.append({"gate": name, "rc": 0, "secs": 0, "skipped_fail_fast": True,
                                "tail": ["skipped (fail-fast: earlier deterministic gate failed)"]})
        else:
            run_wave(wave_c1, max_workers=2)
            if errs and not a.no_fail_fast:
                for name, _ in wave_c2:
                    results.append({"gate": name, "rc": 0, "secs": 0, "skipped_fail_fast": True,
                                    "tail": ["skipped (fail-fast: earlier Sonnet vision gate failed)"]})
            else:
                run_wave(wave_c2, max_workers=2)
    # Defense in depth: a PASS stamp requires zero errors AND zero fail-fast skipped gates.
    ok = (not errs) and (not any(r.get("skipped_fail_fast") for r in results))
    s = {"pass": ok, "project": a.project, "engine": engine, "composition": comp_id, "aspect": asp[0] if asp else None, "size": [W, H],
         "master": a.master, "master_md5": md5(a.master), "discord": a.discord,
         "copy_md5": md5(a.discord) if a.discord else None, "gates": results, "errors": errs,
         "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    json.dump(s, open(stamp_path(a.master), "w"), indent=1)
    print(("PASS" if ok else "FAIL") + " %s%s %s %dx%d" % (p, (" " + comp_id) if comp_id else "", asp[0] if asp else "?", W, H))
    for r in results:
        print("  %-13s rc=%d %ss" % (r["gate"], r["rc"], r["secs"]))
    for e in errs:
        print("  ERROR", e)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
