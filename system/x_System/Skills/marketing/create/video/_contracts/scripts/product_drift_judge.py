#!/usr/bin/env python3
"""YourProduct drift judge (P0 gate for every YourProduct Veo clip): sampled clip frames vs the Character Bible v2 sheet
+ the approved keyframe, routed through central vision QA (Claude video lane with Codex
fallback).

Usage: product_drift_judge.py <clip.mp4> <approved_keyframe.png> [n_frames=10]
Env: PRODUCT_BIBLE_SHEET overrides the sheet. Exit 0 pass, 1 reject (any off-model frame), 2 judge unavailable.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[6]
ROUTER = VAULT / "x_System/Assistant/router/route.py"
DEFAULT_BIBLE = VAULT / "x_System/Attachments/product-brand-refs/product-bible-v2-drift-sheet.jpg"

PROMPT_TEMPLATE = """You are a strict animation continuity judge. Read EVERY image file listed below using the Read tool (or the attached images in Codex):
- IMAGE A (Character Bible v2 for YourProduct, a mascot: turnaround, front, action pose): {bible}
- IMAGE B (approved on-model keyframe for this shot): {keyframe}
- Video frames F1..F{n}:
{frame_lines}

For each frame judge ONLY Character B (the mascot, not any human).
ON MODEL means:
- flat 2D ink cartoon matching A and B;
- the same body colour as A, not darker or shifted;
- the same nose, mouth and markings as A;
- the same head shape, ears and eyes as A;
- proportions like B (not a realistic muscular body, not a 3D plush costume);
- upright on two legs (NOT lying on the floor, NOT on all fours);
- NO on-screen text, captions or letters anywhere in the frame (any text = off model);
- the art style of the whole frame matches B;
- YourProduct never drinks or holds a mug or cup of coffee, tea or cocoa as his own (if he does = off model, issue "coffee"); people may.
Motion blur alone is fine. If YourProduct is not visible in a frame, mark on_model true with issue "not visible".

Return ONLY a JSON object: {{"frames":[{{"f":1,"on_model":true,"issue":""}}]}}
"""


def _router_claude_model():
    if ROUTER.exists():
        try:
            r = subprocess.run(
                [sys.executable, str(ROUTER), "model-for", "--launcher", "claude",
                 "--task-type", "video", "--job", "product-drift-judge"],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0].strip()
        except Exception:
            pass
    return None


def _parse_frames(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        frames = data.get("frames")
        return frames if isinstance(frames, list) else None
    except ValueError:
        return None


def _ask_subscription_judge(prompt, workdir):
    sys.path.insert(0, str(HERE))
    from ai_account import hit_limit, run_claude, run_codex_judge
    cmd = ["claude", "-p", "--allowedTools", "Read", "--output-format", "text"]
    model = _router_claude_model()
    if model:
        cmd[2:2] = ["--model", model]
    r = run_claude(cmd, scope="company", input=prompt, capture_output=True, text=True, timeout=600)
    parsed = _parse_frames(r.stdout) if r.returncode == 0 else None
    if parsed is not None:
        return parsed
    combined = "%s\n%s" % (r.stdout or "", r.stderr or "")
    if r.returncode == 78 or hit_limit(combined[-4000:]):
        rc, txt = run_codex_judge(prompt, workdir, timeout=600, job="product-drift-judge")
        if rc == 0:
            parsed = _parse_frames(txt)
            if parsed is not None:
                return parsed
        raise RuntimeError("vision judge failed on Claude (rc=%s) and Codex fallback (rc=%s)" % (r.returncode, rc))
    raise RuntimeError("vision judge failed rc=%s: %s" % (r.returncode, combined[-300:]))


def main():
    if len(sys.argv) < 3:
        print("usage: product_drift_judge.py <clip.mp4> <approved_keyframe.png> [n_frames=10]", file=sys.stderr)
        return 2
    clip, key = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    bible_src = os.environ.get("PRODUCT_BIBLE_SHEET", str(DEFAULT_BIBLE))
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", clip],
        capture_output=True, text=True, check=True,
    ).stdout)
    td = tempfile.mkdtemp(prefix="product-drift-")
    try:
        bible_png = os.path.join(td, "bible.png")
        key_png = os.path.join(td, "keyframe.png")
        Image.open(bible_src).convert("RGB").save(bible_png)
        Image.open(key).convert("RGB").save(key_png)
        frames = []
        for k in range(n):
            t = dur * (k + 0.5) / n
            p = os.path.join(td, f"f{k + 1}.png")
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", clip,
                 "-frames:v", "1", "-vf", "scale=640:-2", p],
                check=True,
            )
            frames.append((t, p))
        frame_lines = "\n".join(f"  - F{k + 1} (t={t:.1f}s): {p}" for k, (t, p) in enumerate(frames))
        prompt = PROMPT_TEMPLATE.format(bible=bible_png, keyframe=key_png, n=n, frame_lines=frame_lines)
        verdict_frames = _ask_subscription_judge(prompt, td)
    finally:
        shutil.rmtree(td, ignore_errors=True)

    bad = [x for x in verdict_frames if not x.get("on_model", True)]
    for x, (t, _) in zip(verdict_frames, frames):
        print(f"t={t:4.1f}s {'ok' if x.get('on_model') else 'OFF MODEL: ' + str(x.get('issue', ''))}")
    fail = len(bad) >= 1 or len(verdict_frames) < len(frames)
    print("JUDGE", "REJECT" if fail else "PASS", f"{len(bad)}/{len(verdict_frames)} off model")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
