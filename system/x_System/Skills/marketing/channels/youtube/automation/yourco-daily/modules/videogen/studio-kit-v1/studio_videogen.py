#!/usr/bin/env python3
"""YourCompany daily videogen module: YourCompany Studio Kit (recipe hf-studio-cut), v1.

Contract (video_generation stage, studio-kit-v1):
  in:  --project <Studio Kit project name under videos/, or an absolute path>
       --out-dir <run dir>  --slug <slug>
  out: prints ONE JSON object
       {ok, engine, project, master, vertical, square, vertical_mode, square_mode,
        gates: {master: {...}, vertical: {...}}, warnings, error}
       exit 0 only when both native cuts rendered AND both final_delivery_gate runs passed.

What it does, in order:
  1. Resolve the project (videos/<name>) and its native 9:16 sibling (<name>-vertical).
  2. If the project has src/template.html + src/audio.json, rebuild index.html for both
     aspects with videos/yourco-studio-shared/build.py, so the render matches the template
     (the kit's template-drift gate fails a stale index.html anyway).
  3. Refuse a project whose narration is missing or silent, the same preflight the
     shared render.sh scripts run.
  4. Render native 16:9 and native 9:16 through the configured renderer
     (~/VideoWork/keyword-run-2026-10-24/render.py).

  5. Run final_delivery_gate.py on each cut (the full Studio Kit gate suite). Fail closed.
  6. Square 1:1 is still derived from the 16:9 master with the ffmpeg-reframe-v1 module,
     exactly as before the port (no native square cut exists in the kit yet).

Building a NEW project from a backlog topic (script, ElevenLabs take, storyboard, art)
is NOT done here; see the yourco-daily SKILL.md "YourCompany Studio Kit" section.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
VIDEOS = VAULT / "videos"
BUILD = VIDEOS / "yourco-studio-shared/build.py"
FLEET_RENDER = Path("__HOME__/VideoWork/keyword-run-2026-10-24/render.py")
GATE = VAULT / "x_System/Skills/marketing/create/video/_contracts/scripts/final_delivery_gate.py"
SQUARE_DERIVE = (VAULT / "x_System/Skills/marketing/channels/youtube/automation/yourco-daily"
                 "/modules/derive/ffmpeg-reframe-v1/derive_formats.py")
HF = "hyperframes@0.8.78"
RENDER_TIMEOUT = 5400


def resolve(project: str) -> Path:
    p = Path(project)
    return p if p.is_absolute() else VIDEOS / project


def is_studio_project(project: str) -> bool:
    p = resolve(project)
    return (p / "hyperframes.json").exists() and (
        (p / "src/template.html").exists() or (p / "index.html").exists())


def sh(cmd, timeout=None, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          cwd=str(cwd) if cwd else None,
                          env={**os.environ, "FFMPEG_ENCODE_TIMEOUT_MS": "5400000"})


def tail(p, n=600):
    return ((p.stderr or "") + "\n" + (p.stdout or "")).strip()[-n:]


def probe(path: Path) -> str:
    p = sh(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=width,height", "-of", "csv=p=0:s=x", str(path)])
    return (p.stdout or "").strip()


def narration_ok(proj: Path) -> str | None:
    vo = proj / "assets/vo/narration.mp3"
    if not vo.exists() or vo.stat().st_size == 0:
        return f"missing narration take {vo}"
    p = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(vo), "-af", "volumedetect",
            "-f", "null", "-"])
    for line in (p.stderr or "").splitlines():
        if "max_volume" in line:
            try:
                if float(line.split("max_volume:")[1].split()[0]) <= -30:
                    return f"narration {vo} is silent (not the ElevenLabs take)"
            except (IndexError, ValueError):
                pass
    return None


def render(proj: Path, out: Path, label: str) -> str | None:
    # The film that is there stays until the new one is finished.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".rendering-") as work:
        return _render(proj, Path(work) / out.name, out, label)


def _render(proj: Path, out: Path, final: Path, label: str) -> str | None:
    p = sh([sys.executable, str(FLEET_RENDER), "--label", label, "--",
            "npx", "--yes", HF, "render", str(proj), "-o", str(out),
            "--fps", "60", "--quality", "delivery", "--workers", "3"],
           timeout=RENDER_TIMEOUT, cwd=proj.parent)
    if p.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        return f"shared render of {proj.name} failed rc={p.returncode}: {tail(p)}"
    out.replace(final)
    return None


def gate(proj: Path, master: Path, expect: str) -> dict:
    try:
        p = sh([sys.executable, str(GATE), str(proj), str(master), "--expect", expect],
               timeout=7200)
    except subprocess.TimeoutExpired:
        return {"exit": 124, "expect": expect, "output_tail": "final_delivery_gate timed out after 7200s"}
    out = tail(p, 1500)
    if p.returncode < 0:
        out = f"final_delivery_gate was killed by signal {-p.returncode} (not a gate verdict). " + out
    return {"exit": p.returncode, "expect": expect, "output_tail": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--no-build", action="store_true",
                    help="render the existing index.html without rebuilding from src/")
    ap.add_argument("--plan-only", action="store_true",
                    help="resolve + preflight only; no build, render or gate")
    a = ap.parse_args()

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    proj = resolve(a.project)
    vert = proj.parent / (proj.name + "-vertical")
    res = {"ok": False, "engine": "studio-kit-v1", "project": str(proj),
           "vertical_project": str(vert), "warnings": [], "gates": {}}

    def done(err=None):
        res["error"] = err
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    if not is_studio_project(a.project):
        return done(f"{proj} is not a YourCompany Studio Kit project (needs hyperframes.json and "
                    f"src/template.html or index.html)")
    has_src = (proj / "src/template.html").exists() and (proj / "src/audio.json").exists()
    if has_src and not a.no_build and not a.plan_only:
        p = sh([sys.executable, str(BUILD), str(proj)], timeout=300)
        if p.returncode != 0:
            if not ((proj / "index.html").exists() and (vert / "index.html").exists()):
                return done(f"build.py failed for {proj.name}: {tail(p)}")
            # Older kit projects predate build.py's audio.json shape. Render their
            # existing built pages; the gate's template-drift check still applies.
            res["warnings"].append(f"build.py could not rebuild {proj.name} "
                                   f"({tail(p, 160)}); rendered the existing index.html")
        else:
            res["built"] = True
    if not (vert / "index.html").exists():
        return done(f"native 9:16 sibling missing: {vert}/index.html (run build.py, and "
                    f"make sure {vert.name}/assets links to the project assets)")
    err = narration_ok(proj)
    if err:
        return done(err)
    if a.plan_only:
        res["ok"] = True
        res["plan_only"] = True
        return done()

    master = out_dir / f"{a.slug}.mp4"
    vmaster = out_dir / f"{a.slug}-vertical.mp4"
    for pr, out, lab in ((proj, master, "16:9"), (vert, vmaster, "9:16")):
        err = render(pr, out, f"yourco-daily {proj.name} {lab}")
        if err:
            return done(err)
    res["master"], res["vertical"] = str(master), str(vmaster)
    res["vertical_mode"] = "native-studio"
    if probe(master) != "1920x1080":
        res["warnings"].append(f"master is {probe(master)}, expected 1920x1080")
    if probe(vmaster) != "1080x1920":
        res["warnings"].append(f"vertical is {probe(vmaster)}, expected 1080x1920")

    res["gates"]["master"] = gate(proj, master, "16:9")
    res["gates"]["vertical"] = gate(vert, vmaster, "9:16")

    # Square stays derived (same as before the port); keep the native vertical.
    sq_dir = out_dir / "_square"
    p = sh([sys.executable, str(SQUARE_DERIVE), "--master", str(master),
            "--out-dir", str(sq_dir), "--slug", a.slug], timeout=1800)
    try:
        sq = json.loads(p.stdout[p.stdout.index("{"):])["square"]
        final_sq = out_dir / f"{a.slug}-square.mp4"
        os.replace(sq, final_sq)
        res["square"], res["square_mode"] = str(final_sq), "derived"
    except (ValueError, KeyError, OSError) as e:
        return done(f"square derive failed: {e}: {tail(p)}")

    failed = [k for k, g in res["gates"].items() if g["exit"] != 0]
    if failed:
        return done("final_delivery_gate FAILED on " + ", ".join(
            f"{k}: {res['gates'][k]['output_tail'][-400:]}" for k in failed))
    res["ok"] = True
    return done()


if __name__ == "__main__":
    sys.exit(main())
