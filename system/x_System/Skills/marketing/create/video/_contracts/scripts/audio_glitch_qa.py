#!/usr/bin/env python3
"""audio_glitch_qa.py <master.mp4> [--json-out f] : P0 audio glitch detector on the RENDERED mix.

Check the rendered mix for brief glitches that average loudness measurements can miss.
For example, a mid-program dropout can occur when a short break in the music bed lands
in a pause between two voiceover lines, causing the whole mix to fall silent before a drum hit
returns abruptly. audio_qa.py checks the bed against the voice on average and can miss this.

Checks (all on the final mix, every finding has a timestamp; any finding exits 1):
  click     : sample-level discontinuity (second difference > 40x its local 50 ms average and > 0.05)
  clipping  : 3+ consecutive samples at or above 0.999 full scale on either channel
  dropout   : mix below -60 dBFS for 40 ms or more between 1.0 s and the last 2.0 s (the bed should never let the
              program fall silent mid-video)
  jump      : level rises 20 dB or more within 40 ms out of a dead floor (< -60 dBFS); the "slam back in"
  gap       : mix below -45 dBFS for more than 1.2 s mid-program
  sfx_onset : (with --project) a sound effect that slams in: the mix rises 12 dB or more within 30 ms of a designed
              sound effect's start, out of a quiet floor (< -38 dBFS). For example, an effect can cause an
              audible glitch when a swoosh starts at full level with no attack and the composition places
              it in a pause between voice lines, where it can sound like a burst of static.
Usage from final_delivery_gate.py as the "audio_glitch" gate."""
import argparse, json, subprocess, sys
import numpy as np

SR = 48000


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    st = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return st.mean(1), np.abs(st).max(1)   # mono mix for levels and clicks, per-sample peak for clipping


def runs(mask):
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        if not m and start is not None:
            out.append((start, i)); start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def analyse(x, pk, sfx_starts=(), vo_db=None, vo_start=0.0):
    f = []
    dur = len(x) / SR
    # click
    h = np.abs(x[2:] - 2 * x[1:-1] + x[:-2])
    env = np.convolve(h, np.ones(2400) / 2400, "same") + 1e-5
    last = -1.0
    for i in np.where((h / env > 40) & (h > 0.05))[0]:
        t = i / SR
        if 1.0 <= t <= dur - 2.0 and t - last > 0.25 and not any(0 <= t - s0 <= 0.4 for s0 in sfx_starts):
            f.append({"kind": "click", "t": round(t, 3), "detail": "discontinuity %.3f" % h[i]}); last = t
    # clipping
    for a, b in runs(pk >= 0.999):
        if b - a >= 3:
            f.append({"kind": "clipping", "t": round(a / SR, 3), "detail": "%d samples at full scale" % (b - a)})
    # levels in 20 ms windows
    w = SR // 50
    n = len(x) // w
    db = 20 * np.log10(np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9)
    lo, hi = 50, n - 100  # skip first 1.0 s and last 2.0 s (fade in / out)
    for a, b in runs(db < -60):
        if a >= lo and b <= hi and b - a >= 2:
            f.append({"kind": "dropout", "t": round(a * 0.02, 2), "detail": "mix at %.1f dBFS for %d ms" % (db[a:b].min(), (b - a) * 20)})
    for i in range(lo, hi - 2):
        if db[i] < -60 and db[i + 2] - db[i] >= 20:
            f.append({"kind": "jump", "t": round(i * 0.02, 2), "detail": "%.1f to %.1f dBFS in 40 ms" % (db[i], db[i + 2])})
    for a, b in runs(db < -45):
        if a >= lo and b <= hi and (b - a) * 0.02 > 1.2:
            f.append({"kind": "gap", "t": round(a * 0.02, 2), "detail": "%.1f s of near silence" % ((b - a) * 0.02)})
    for s0 in sfx_starts:
        i = int(round(s0 / 0.02))
        if lo <= i < hi - 2:
            pre = float(np.mean(db[max(0, i - 3):i - 1])) if i > 3 else db[i]
            post = float(np.max(db[i:i + 2]))
            if vo_db is not None:   # the voice is talking over it: a masked effect is not a glitch
                k = int(round((s0 - vo_start) / 0.02))
                if 0 <= k < len(vo_db) and float(np.max(vo_db[k:k + 2])) > -45:
                    continue
            if pre < -38 and post - pre >= 12:
                f.append({"kind": "sfx_onset", "t": round(s0, 2), "detail": "effect slams in: %.1f to %.1f dBFS within 30 ms" % (pre, post)})
    # collapse jump findings that sit right after a dropout into the same event
    f.sort(key=lambda d: d["t"])
    return {"duration": round(dur, 2), "findings": f}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("--json-out")
    ap.add_argument("--project", help="project dir: designed sound effects in src/audio.json are not reported as clicks")
    a = ap.parse_args()
    sfx, vdb, vstart = [], None, 0.0
    if a.project:
        import os
        pj = os.path.join(a.project, "src", "audio.json")
        if os.path.exists(pj):
            cfg = json.load(open(pj))
            try:
                sfx = [float(x[1]) for x in cfg.get("sfx", [])]
            except (TypeError, ValueError):
                # cue expressions (e.g. "hook@monday-0.15"): read the resolved starts the
                # builder wrote into index.html to avoid crashing the gate
                import re
                html = open(os.path.join(a.project, "index.html")).read()
                sfx = [float(m) for m in re.findall(r'<audio id="sfx-\d+"[^>]*data-start="([0-9.]+)"', html)]
            vstart = float(cfg.get("vo", {}).get("start", 0))
        narr = os.path.join(a.project, "assets", "vo", "narration.mp3")
        if os.path.exists(narr):
            v, _ = load(narr); w = SR // 50; n = len(v) // w
            vdb = 20 * np.log10(np.sqrt((v[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9)
    r = analyse(*load(a.master), sfx_starts=sfx, vo_db=vdb, vo_start=vstart)
    r["pass"] = not r["findings"]
    if a.json_out:
        json.dump(r, open(a.json_out, "w"), indent=1)
    for d in r["findings"]:
        print("GLITCH %-8s %7.2fs  %s" % (d["kind"], d["t"], d["detail"]))
    print("audio_glitch_qa: %s (%d finding(s))" % ("PASS" if r["pass"] else "FAIL", len(r["findings"])))
    sys.exit(0 if r["pass"] else 1)


if __name__ == "__main__":
    main()
