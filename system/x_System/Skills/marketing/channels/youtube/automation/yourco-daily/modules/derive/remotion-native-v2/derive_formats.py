#!/usr/bin/env python3
"""Multi-format derivation module (remotion-native-v2).

CONTRACT (superset of ffmpeg-reframe-v1, drop-in compatible)
  in:  --master <landscape 1920x1080 mp4> --out-dir <dir> --slug <slug>
       [--composition <landscape comp id>] [--render-repo <path>]
  out: {slug}-vertical.mp4 (1080x1920), {slug}-square.mp4 (1080x1080)
       prints JSON {master, vertical, square, vertical_mode, square_mode, warnings}

WHY THIS EXISTS
  v1 (ffmpeg-reframe-v1) produced the vertical by blurred-fill padding the 16:9
  master into a 9:16 frame. That is a letterboxed master, not a vertical video,
  and that look was rejected for product videos. This module
  renders the composition's NATIVE portrait sibling in Remotion instead, so the
  9:16 output is composed for portrait rather than padded into it.

RESOLUTION ORDER for the vertical
  1. explicit map: production.json stages.multi_format.native_vertical_comps
  2. convention:   "<Composition>Vertical" registered in src/Root.tsx
  3. FALLBACK:     ffmpeg blurred-fill reframe (v1 behaviour), recorded in
                   vertical_mode as "derived-fallback" with the reason in
                   warnings, so the run still ships and the gap is visible.

  Squares are still derived (no native square comps exist yet); a
  "<Composition>Square" comp is used natively if one is ever registered.

Every output is ffprobe-verified for real pixel dimensions before it is
reported (asset-dimensions P0). The blurred-fill path is never reported as
native.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_REPO = Path("__HOME__/Websites/side-project-videos")


def ff(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-loglevel",
                           "error", "-y"] + args, capture_output=True, text=True)


def probe_dims(path: Path) -> tuple[int, int]:
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x",
                        str(path)], capture_output=True, text=True)
    m = re.search(r"(\d+)x(\d+)", p.stdout or "")
    if not m:
        raise RuntimeError(f"ffprobe could not read dimensions of {path.name}")
    return int(m.group(1)), int(m.group(2))


def reframe(master: Path, out: Path, w: int, h: int) -> None:
    """v1 blurred-fill path. Retained ONLY as the failure fallback."""
    vf = (
        f"split[a][b];"
        f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},boxblur=40:8[bg];"
        f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )
    p = ff(["-i", str(master), "-filter_complex", vf,
            "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            "-c:a", "copy", str(out)])
    if p.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"reframe failed for {out.name}: {p.stderr[:300]}")


def registered_comps(repo: Path) -> set[str]:
    root = repo / "src/Root.tsx"
    if not root.exists():
        return set()
    return set(re.findall(r'id="([A-Za-z0-9_]+)"', root.read_text()))


def resolve_native(comp: str, suffix: str, explicit: dict, repo: Path) -> str | None:
    if not comp:
        return None
    cand = explicit.get(comp) or f"{comp}{suffix}"
    return cand if cand in registered_comps(repo) else None


def render_native(comp: str, repo: Path, out: Path, w: int, h: int) -> None:
    raw = out.with_name(out.stem + "-raw.mp4")
    p = subprocess.run(["npx", "remotion", "render", "src/index.ts", comp,
                        str(raw), "--log=error"], cwd=repo,
                       capture_output=True, text=True, timeout=1800)
    if p.returncode != 0 or not raw.exists() or raw.stat().st_size == 0:
        raise RuntimeError(f"native render {comp} failed: "
                           f"{(p.stderr or p.stdout)[-300:]}")
    gw, gh = probe_dims(raw)
    if (gw, gh) != (w, h):
        raise RuntimeError(f"native comp {comp} rendered {gw}x{gh}, expected {w}x{h}")
    # X/Reels-safe normalize (same encode contract as the hand-built verticals).
    n = ff(["-i", str(raw), "-c:v", "libx264", "-crf", "18", "-preset", "slow",
            "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", "-c:a", "aac", "-b:a", "128k", str(out)])
    if n.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"native normalize failed: {n.stderr[:300]}")
    raw.unlink(missing_ok=True)


def build(master: Path, out: Path, w: int, h: int, comp: str | None,
          suffix: str, explicit: dict, repo: Path, warnings: list) -> str:
    """Returns the mode used: 'native' or 'derived-fallback'."""
    native = resolve_native(comp or "", suffix, explicit, repo)
    if native:
        try:
            render_native(native, repo, out, w, h)
            return "native"
        except Exception as exc:  # noqa: BLE001 - never take the run down
            warnings.append(f"native {native} failed, fell back to reframe: {exc}")
    else:
        warnings.append(
            f"no native {suffix.lower()} comp registered for {comp or '(unknown)'}; "
            f"used blurred-fill reframe")
    reframe(master, out, w, h)
    return "derived-fallback"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--composition", default="")
    ap.add_argument("--render-repo", default=str(DEFAULT_REPO))
    ap.add_argument("--native-vertical-comps", default="{}",
                    help="JSON map {landscapeComp: verticalComp}")
    ap.add_argument("--native-square-comps", default="{}")
    args = ap.parse_args()

    master = Path(args.master)
    if not master.exists() or master.stat().st_size == 0:
        raise SystemExit(f"master missing or empty: {master}")
    repo = Path(args.render_repo)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    warnings: list = []

    vertical = out_dir / f"{args.slug}-vertical.mp4"
    square = out_dir / f"{args.slug}-square.mp4"

    v_mode = build(master, vertical, 1080, 1920, args.composition, "Vertical",
                   json.loads(args.native_vertical_comps), repo, warnings)
    s_mode = build(master, square, 1080, 1080, args.composition, "Square",
                   json.loads(args.native_square_comps), repo, warnings)

    # Asset-dimensions P0: verify the real pixels, not the requested config.
    for path, want in ((vertical, (1080, 1920)), (square, (1080, 1080))):
        got = probe_dims(path)
        if got != want or path.stat().st_size == 0:
            raise SystemExit(f"{path.name} is {got[0]}x{got[1]}, expected "
                             f"{want[0]}x{want[1]}")

    print(json.dumps({
        "master": str(master),
        "vertical": str(vertical),
        "square": str(square),
        "vertical_mode": v_mode,
        "square_mode": s_mode,
        "warnings": warnings,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
