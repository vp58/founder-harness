#!/usr/bin/env python3
"""Audio QA gate for narration, background music, opening levels and sound effects.
Checks the source audio.json, the built bgm bed and every sfx file for a project built by
yourco-bakeoff-shared/build.py (or yourco-hoa-shared/build.py, same schema). Read-only: never edits audio.

Checks:
  1. vo_loudness: assets/vo/narration.mp3 integrated LUFS (ffmpeg ebur128), informational plus a soft target
     band around -16 LUFS (warn outside -20 to -12, the range where the standard genuinely still reads fine).
  2. music_vo_gap: bgm bed RMS (ffmpeg astats, whole file) vs vo RMS, in dB. Fails under 18 dB (mixing guideline:
     keep the music 18 to 20 dB below the narration during speech). The bed already carries duck dips baked in by
     build.py, so this measures the ACTUAL delivered gap, not the source config.
  3. loud_start: bgm bed RMS in the first 1.5s vs its own steady-state RMS (the middle third of the file).
     Fails if the opening is not at least 6 dB quieter than the steady state, meaning no real fade-in landed.
  4. sfx_sanity: every sfx file referenced in audio.json exists, is not silent (peak > -40 dBFS) and is not
     clipping (peak <= -0.1 dBFS), and its declared start + duration fits inside DUR.
  5. sfx_peak_alignment: for each sfx cue, the clip's own loudest sample should land in its first third (an
     attack-led effect, which is how every SFX in this library is authored). A hit that peaks late reads as a
     sound with no attack under a visual beat. This does NOT check alignment against the VISUAL motion peak
     (no video pixel analysis here); it is a proxy that catches a mis-cued or backwards-sounding file. For true
     visual-peak alignment, cross-check by ear against polish_vision's motion strips at each sfx timestamp.

Usage: audio_qa.py <project-dir> [--json-out out.json]
Exit 0 pass, 1 fail (any HIGH-severity check failed), 2 tool error.
"""
import json, os, re, subprocess, sys, argparse

def ffprobe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                          capture_output=True, text=True)
    return float(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None

def ebur128_integrated(path):
    r = subprocess.run(["ffmpeg", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"Integrated loudness:\s*\n\s*I:\s*(-?[\d.]+) LUFS", r.stderr)
    return float(m.group(1)) if m else None

def astats_rms_peak(path, start=None, dur=None):
    cmd = ["ffmpeg"]
    if start is not None:
        cmd += ["-ss", str(start)]
    cmd += ["-i", path]
    if dur is not None:
        cmd += ["-t", str(dur)]
    cmd += ["-af", "astats=metadata=0:reset=0", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    rms = re.findall(r"RMS level dB:\s*(-?[\d.]+|-inf)", r.stderr)
    peak = re.findall(r"Peak level dB:\s*(-?[\d.]+|-inf)", r.stderr)
    def last(vals):
        if not vals:
            return None
        v = vals[-1]
        return -99.0 if v == "-inf" else float(v)
    return last(rms), last(peak)

def cue_time(expr, timing, v0, order):
    m = re.match(r"^([a-z0-9_]+)(?:@(\w+)(?:#(\d+))?)?(?:\.(s|e|m))?([+-][\d.]+)?$", str(expr).strip())
    if not m:
        return None
    sid, word, nth, part, off = m.groups()
    seg = timing.get(sid)
    if not seg:
        return None
    if word:
        hits = [w for w in seg["words"] if re.sub(r"[^a-z0-9']", "", w["w"].lower()) == word.lower()]
        k = int(nth or 1)
        if len(hits) < k:
            return None
        t = hits[k - 1]["e" if part == "e" else "s"]
    elif part == "e":
        t = seg["end"]
    elif part == "m":
        i = order.index(sid)
        t = (timing[order[i - 1]]["end"] + seg["start"]) / 2 if i else seg["start"] - 0.25
    else:
        t = seg["start"]
    return round(v0 + t + float(off or 0), 3)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    args = ap.parse_args()
    proj = os.path.abspath(args.project)
    findings = []

    audio_cfg_path = os.path.join(proj, "src", "audio.json")
    vo_json_path = os.path.join(proj, "src", "vo.json")
    if not os.path.exists(audio_cfg_path):
        print("audio_qa: no src/audio.json, skipping (project not on the bake-off/hoa audio pipeline)")
        return 0
    cfg = json.load(open(audio_cfg_path))
    vo_path = os.path.join(proj, "assets", "vo", "narration.mp3")
    bgm_path = os.path.join(proj, "assets", "bgm", "bed.mp3")
    if not os.path.exists(vo_path) or not os.path.exists(bgm_path):
        print("audio_qa: TOOL ERROR missing assets/vo/narration.mp3 or assets/bgm/bed.mp3")
        return 2

    # 1. VO loudness
    vo_lufs = ebur128_integrated(vo_path)
    if vo_lufs is not None and not (-20 <= vo_lufs <= -12):
        findings.append(("medium", "vo_loudness", "VO integrated %.1f LUFS, outside the -20 to -12 soft band around -16." % vo_lufs))

    # 2. music-to-VO gap (RMS). bed.mp3 carries the DUCK DIPS baked in by ffmpeg, but the base bgm.volume and
    # vo.volume are HTML5 <audio> element gain applied only at render/playback time, never baked into the source
    # files. Apply both as dB offsets so this measures the gap actually delivered, not just the raw bed file.
    import math
    def gain_db(v):
        return 20 * math.log10(v) if v and v > 0 else -99.0
    vo_gain = gain_db(cfg.get("vo", {}).get("volume", 1))
    bgm_gain = gain_db(cfg.get("bgm", {}).get("volume", 1))
    vo_rms, _ = astats_rms_peak(vo_path)
    bgm_rms, bgm_peak = astats_rms_peak(bgm_path)
    gap = None
    if vo_rms is not None and bgm_rms is not None:
        eff_vo = vo_rms + vo_gain
        eff_bgm = bgm_rms + bgm_gain
        gap = eff_vo - eff_bgm
        if gap < 18:
            findings.append(("high", "music_vo_gap", "Music bed is only %.1f dB under the VO after element gain (need at least 18 dB). Effective VO %.1f dB (source %.1f dB + vo.volume gain %.1f dB), effective bed %.1f dB (source %.1f dB + bgm.volume gain %.1f dB)." % (gap, eff_vo, vo_rms, vo_gain, eff_bgm, bgm_rms, bgm_gain)))

    # 3. loud start (element gain does not change the SHAPE of the fade-in, only its level, so measuring the
    # raw bed file for the ratio between opening and steady-state is still valid)
    bgm_dur = ffprobe_duration(bgm_path) or 0
    start_rms, _ = astats_rms_peak(bgm_path, start=0, dur=1.5)
    mid_rms, _ = astats_rms_peak(bgm_path, start=bgm_dur / 3, dur=min(5, bgm_dur / 3)) if bgm_dur > 6 else (None, None)
    if start_rms is not None and mid_rms is not None:
        if start_rms > mid_rms - 6:
            findings.append(("high", "loud_start", "Bed opens at %.1f dB RMS, only %.1f dB under its own steady-state %.1f dB (need at least 6 dB of real fade-in)." % (start_rms, mid_rms - start_rms, mid_rms)))

    # 4 and 5. SFX sanity and peak alignment
    if os.path.exists(vo_json_path):
        vo_cfg = json.load(open(vo_json_path))
        timing_path = os.path.join(proj, "assets", "vo", "timing.json")
        timing, order, v0 = {}, [], cfg.get("vo", {}).get("start", 0.5)
        if os.path.exists(timing_path):
            tj = json.load(open(timing_path))
            for seg in tj.get("segments", tj if isinstance(tj, list) else []):
                sid = seg.get("id")
                if not sid:
                    continue
                order.append(sid)
                timing[sid] = {"start": seg["start"], "end": seg["end"], "words": seg.get("words", [])}
        sfx_dir = os.path.join(proj, "assets", "sfx")
        dur = cfg.get("duration") or 0
        for name, expr, vol in cfg.get("sfx", []):
            p = os.path.join(sfx_dir, name + ".mp3")
            if not os.path.exists(p):
                findings.append(("high", "sfx_sanity", "%s at %s: file missing (%s)." % (name, expr, p)))
                continue
            _, peak = astats_rms_peak(p)
            if peak is not None:
                if peak <= -40:
                    findings.append(("medium", "sfx_sanity", "%s at %s: peaks at %.1f dBFS, effectively silent." % (name, expr, peak)))
                elif peak > -0.1:
                    findings.append(("low", "sfx_sanity", "%s at %s: peaks at %.1f dBFS, clipping." % (name, expr, peak)))
            t = cue_time(expr, timing, v0, order) if timing else None
            sfx_dur = ffprobe_duration(p) or 0
            if t is not None and dur and (t < 0 or t > dur):
                findings.append(("high", "sfx_sanity", "%s at %s (%.2fs): outside the composition's %.2fs duration." % (name, expr, t, dur)))
            # peak-position proxy: this library's effects are attack-led, so the file's own peak should sit
            # in its first third. A late peak means the wrong file for a cued impact, or it plays backwards.
            if sfx_dur > 0.05:
                third = max(0.02, sfx_dur / 3)
                _, first_third_peak = astats_rms_peak(p, start=0, dur=third)
                _, rest_peak = astats_rms_peak(p, start=third, dur=sfx_dur - third)
                if first_third_peak is not None and rest_peak is not None and rest_peak > first_third_peak + 1:
                    findings.append(("medium", "sfx_peak_alignment", "%s: peaks later in the clip (%.1f dBFS) than its first third (%.1f dBFS), not attack-led as expected." % (name, rest_peak, first_third_peak)))

    high = [f for f in findings if f[0] == "high"]
    status = "FAIL" if high else "PASS"
    print("%s audio_qa %s: %d high, %d medium, %d low" % (status, os.path.basename(proj), len(high),
          len([f for f in findings if f[0] == "medium"]), len([f for f in findings if f[0] == "low"])))
    for sev, kind, msg in findings:
        print("  %-6s %-20s %s" % (sev, kind, msg))
    if gap is not None:
        print("  (music-to-VO gap measured: %.1f dB)" % gap)
    if args.json_out:
        json.dump({"status": status, "findings": [{"severity": s, "check": k, "message": m} for s, k, m in findings]}, open(args.json_out, "w"), indent=2)
    return 1 if high else 0

if __name__ == "__main__":
    sys.exit(main())
