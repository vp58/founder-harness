#!/usr/bin/env python3
"""still_space_qa.py <master.mp4> [--json-out f] [--out-dir d] [--no-judge] : still, empty scenes on the RENDERED video.

Added after reviewing two frames of a sample review video: "avoid there being
long periods of time where there's no movement and there's a large blank space ... a single object in the middle
is okay but having blank space in other areas ... doesn't look great"). Principles: SKILL.md "Every second earns
the frame" and reference/motion-polish-checklist.md section 6.

How it works, on the master file itself (any engine: HyperFrames, Remotion, footage):
  1. Decode at 4 samples a second, 320x180. Per sample, find the background colour (the dominant colour of the frame's edge ring) and
     mark every 10x10 tile that is almost all background as empty.
  2. Split into scenes at big layout changes. A scene is a candidate when it sits mostly empty (60% or more of the
     frame) for more than 2.5 s in total, even if small pieces arrive one at a time, or when its layout stays
     unchanged for more than 2 s while 45% or more of the frame is empty.
  3. A vision judge (Claude on the subscription, Codex on its subscription as fallback, never paid credits) looks
     at each candidate as first, middle and last frame and rules: leftover (fails) or deliberate (passes, for
     example one hero object centred and balanced, a full-colour beat under a spoken line, a title card under 2 s).
     The pixel rule only finds candidates. The judge decides, so a deliberate centred object passes.
Exit 0 pass, 1 at least one leftover scene, 2 tool error (judge unavailable fails closed)."""
import argparse, json, os, subprocess, sys
import numpy as np

W, H, TILE, FPS = 320, 180, 10, 4.0
GX, GY = W // TILE, H // TILE

PRINCIPLES = """You are judging still, empty moments in a finished marketing video, from the owner's rule:
"avoid there being long periods of time where there's no movement and there's a large blank space. A quick flash
to one colour as a transition is fine. A single object in the middle can be fine. Blank space in other areas while
only text or one element carries the scene does not look great."

Principles:
1. Every second earns the frame: something on screen is worth looking at, and something is changing (a new
   element, a change of scale or position, a reveal, a swap).
2. Empty space is either brief (a beat of about a second, a transition) or clearly composed (one hero object
   centred and balanced, symmetric framing, a deliberate full-colour beat). A large empty area left over beside
   content that sits in one corner or one side, for seconds, is a defect.
3. The frame builds on the beat: elements arrive in sequence with the narration, so the viewer never waits on a
   half-filled frame.
4. A scene's composition can change over its length: the same space is used differently over time (big then
   smaller, one element swapped for the next), instead of parking elements in fixed slots with empty slots waiting.
5. A still frame's welcome depends on what the viewer is doing: reading a short line needs about 1.5 s, a quiet
   frame under narration that adds nothing visual wears out after about 2 s.

Bad: a title "Product review" on the left and a small figure in a circle at the right, nothing else, nothing moving
for 4 s on a white field. Bad: a heading "Review steps" and one person at the far left, with two thirds of a
yellow field empty for 3 s while two more roles have not arrived yet.
Good: one large hero object centred on a colour field for 1.5 s while the narrator names it, then the frame
builds. Good: a full-colour flash of under a second between scenes. Good: a centred end card lockup that holds
1 to 1.5 s.

For each candidate below you see one image holding four separate moments of the scene, left to right in time, each
inside its own black border (early, one third, two thirds, end). Judge the scene as it plays over its time range,
how much of the frame was empty on average, how long it sat mostly empty and how long it sat fully still.
Rule each one:
  "leftover": the empty space reads as unused, unbalanced, or waiting; it fails.
  "deliberate": the emptiness is composed and balanced, or brief enough that it reads as a beat; it passes.
Name the scene in a few plain words (what is on screen). Give one short fix idea in principle form that changes the
composition or the timing (what fills the frame first, how it re-flows, what arrives when, a shorter hold); adding
drift, grain or a pulse to an empty frame is never the fix.
Return ONLY JSON: {"candidates":[{"id":1,"verdict":"leftover|deliberate","scene":"...","why":"...","fix":"..."}]}"""


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "fps=%g,scale=%d:%d:flags=area,format=rgb24" % (FPS, W, H),
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(np.int16)


def background(fr):
    """The background is the dominant colour of the frame's outer ring: a field touches the edges, while a large
    card or panel sitting on it does not, so a frame-filling card never reads as empty space."""
    b = max(4, H // 16)
    ring = np.concatenate([fr[:b].reshape(-1, 3), fr[-b:].reshape(-1, 3), fr[:, :b].reshape(-1, 3), fr[:, -b:].reshape(-1, 3)])
    q = (ring // 16)
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    vals, counts = np.unique(key, return_counts=True)
    k = vals[counts.argmax()]
    sel = ring[key == k]
    return np.median(sel, axis=0), counts.max() / key.size


def empty_tiles(fr, bg, tol=14):
    near = (np.abs(fr - bg).max(axis=2) <= tol)
    t = near.reshape(GY, TILE, GX, TILE).mean((1, 3))
    return t >= 0.97


def largest_rect(mask):
    best, hist = (0, None), np.zeros(GX, int)
    for y in range(GY):
        hist = np.where(mask[y], hist + 1, 0)
        stack = []
        for x in range(GX + 1):
            h = hist[x] if x < GX else 0
            start = x
            while stack and stack[-1][1] >= h:
                sx, sh = stack.pop()
                area = sh * (x - sx)
                if area > best[0]:
                    best = (area, (sx, y - sh + 1, x - sx, sh))
                start = sx
            stack.append((start, h))
    return best[0] / float(GX * GY), best[1]


def analyse(v, min_empty=0.6, grace=2.5, still_empty=0.45, still_grace=2.0, cut=0.25):
    """Split into scenes at big layout changes. In each scene, flag it when the frame sits mostly empty for longer
    than `grace` seconds in total (small additions do not reset the clock: a frame that builds one small piece at a
    time while most of it stays empty still reads as empty), or when it sits still (layout unchanged over 1 s) with a
    large empty share for longer than `still_grace`."""
    rows, masks = [], []
    for i, fr in enumerate(v):
        bg, share = background(fr)
        mask = empty_tiles(fr, bg)
        frac, rect = largest_rect(mask)
        masks.append(mask)
        jump = float(np.logical_xor(mask, masks[i - 1]).mean()) if i else 1.0
        if i and np.abs(bg - rows[-1]["bg"]).max() > 40:   # the background colour changed: a new scene
            jump = 1.0
        win = float(np.logical_xor(mask, masks[i - int(FPS)]).mean()) if i >= FPS else 1.0
        rows.append({"t": round(i / FPS, 2), "empty": round(float(mask.mean()), 3), "rect": round(frac, 3),
                     "cut": jump > cut, "still": win < 0.04, "bg": bg})
    scenes, cur = [], []
    for r in rows:
        if r["cut"] and cur:
            scenes.append(cur); cur = []
        cur.append(r)
    if cur:
        scenes.append(cur)
    cands = []
    for sc in scenes:
        if len(sc) < 2:
            continue
        dwell = sum(1 for r in sc if r["empty"] >= min_empty) / FPS
        best, run = 0.0, 0
        for r in sc:
            run = run + 1 if (r["still"] and r["empty"] >= still_empty) else 0
            best = max(best, (run + FPS - 1) / FPS if run else 0)   # still over a 1 s window: the run began 1 s earlier
        if dwell >= grace or best >= still_grace:
            cands.append({"start": sc[0]["t"], "end": round(sc[-1]["t"] + 1 / FPS, 2), "secs": round(len(sc) / FPS, 2),
                          "empty_secs": round(dwell, 2), "still_secs": round(best, 2),
                          "largest_empty": round(float(np.mean([r["empty"] for r in sc])), 3),
                          "largest_rect": max(r["rect"] for r in sc)})
    return rows, cands


def strip(path, c, out_png):
    span = c["end"] - c["start"]
    ts = [c["start"] + min(0.7, span / 4), c["start"] + span / 3, c["start"] + 2 * span / 3, max(c["start"], c["end"] - 0.3)]
    tiles = []
    for j, t in enumerate(ts):
        p = out_png.replace(".png", "-%d.png" % j)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", path, "-frames:v", "1", "-vf", "scale=600:-2,pad=iw+24:ih+24:12:12:color=black", p], check=True)
        tiles.append(p)
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + sum([["-i", p] for p in tiles], []) +
                   ["-filter_complex", "hstack=inputs=%d" % len(tiles), out_png], check=True)
    for p in tiles:
        os.remove(p)
    return out_png


def judge(cands, out_dir):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ai_account import run_claude, hit_limit, run_codex_judge
    lines = [PRINCIPLES, "", "Candidates (open each image with the Read tool):"]
    for i, c in enumerate(cands, 1):
        lines.append("%d. %.1fs to %.1fs, longest fully still stretch %.1fs, on average %d%% of the frame empty, frames: %s" % (
            i, c["start"], c["end"], c["still_secs"], round(c["largest_empty"] * 100), c["png"]) +
            " (mostly empty for %.1fs of a %.1fs scene)" % (c["empty_secs"], c["secs"]))
    prompt = "\n".join(lines)
    cmd = ["claude", "-p", "--model", os.environ.get("STILL_SPACE_MODEL", "opus"), "--allowedTools", "Read",
           "--add-dir", out_dir, "--output-format", "text"]
    txt, limited = "", False
    if os.environ.get("VIDEO_JUDGE_ENGINE", "auto") != "codex":
        r = run_claude(cmd, input=prompt, capture_output=True, text=True, cwd=out_dir, timeout=900)
        txt = (r.stdout or "").strip()
        limited = r.returncode != 0 and hit_limit(("%s\n%s" % (r.stdout or "", r.stderr or ""))[-4000:])
    if limited or not txt or os.environ.get("VIDEO_JUDGE_ENGINE") == "codex":
        rc, ctxt = run_codex_judge(prompt, out_dir)
        if rc is None:
            return None, "judge unavailable: %s" % ctxt
        txt = ctxt
    import re
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None, "no JSON from the judge: %s" % txt[-400:]
    try:
        return json.loads(m.group(0)), None
    except Exception as e:  # noqa: BLE001
        return None, "bad JSON from the judge: %r" % e


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("master")
    ap.add_argument("--project", help="accepted for gate symmetry; not needed")
    ap.add_argument("--json-out")
    ap.add_argument("--out-dir", default=os.path.join(os.environ.get("TMPDIR", "/tmp"), "still-space"))
    ap.add_argument("--min-empty", type=float, default=0.6, help="empty share of the frame that counts as mostly empty (default 0.6)")
    ap.add_argument("--grace", type=float, default=2.5, help="seconds a scene may sit mostly empty in total (default 2.5)")
    ap.add_argument("--no-judge", action="store_true", help="pixel candidates only (exploration, never a pass)")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    try:
        v = decode(a.master)
    except Exception as e:  # noqa: BLE001
        print("TOOL ERROR:", e); sys.exit(2)
    rows, cands = analyse(v, a.min_empty, a.grace)
    base = os.path.splitext(os.path.basename(a.master))[0].replace(" ", "_")
    for i, c in enumerate(cands, 1):
        c["png"] = strip(a.master, c, os.path.join(a.out_dir, "%s-still-%02d.png" % (base, i)))
    verdicts, err = ({"candidates": []}, None)
    if cands and not a.no_judge:
        verdicts, err = judge(cands, a.out_dir)
    findings = []
    if verdicts:
        by = {int(x.get("id", 0)): x for x in verdicts.get("candidates", [])}
        for i, c in enumerate(cands, 1):
            j = by.get(i, {})
            c.update({k: j.get(k) for k in ("verdict", "scene", "why", "fix")})
            if a.no_judge or c.get("verdict") != "deliberate":
                findings.append(c)
    out = {"master": a.master, "candidates": cands, "findings": [] if a.no_judge else findings, "judge_error": err,
           "settings": {"min_empty": a.min_empty, "grace": a.grace, "fps": FPS}}
    if a.json_out:
        json.dump(out, open(a.json_out, "w"), indent=1)
    for c in cands:
        print("%-10s %5.1fs-%5.1fs mostly empty %.1fs, still %.1fs, avg empty %d%%  %s%s" % (
            (c.get("verdict") or "candidate").upper(), c["start"], c["end"], c["empty_secs"], c["still_secs"], round(c["largest_empty"] * 100),
            c.get("scene") or "", (" | fix: " + c["fix"]) if c.get("fix") else ""))
    if err:
        print("TOOL ERROR:", err); sys.exit(2)
    if a.no_judge:
        sys.exit(0)
    if findings:
        print("FAIL: %d still, empty stretch(es) read as leftover space" % len(findings)); sys.exit(1)
    print("PASS: no leftover still, empty stretches (%d candidate(s) judged deliberate)" % len(cands))
    sys.exit(0)


if __name__ == "__main__":
    main()
