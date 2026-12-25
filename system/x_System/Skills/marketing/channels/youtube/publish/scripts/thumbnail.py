#!/usr/bin/env python3
"""Thumbnail routing for the youtube-publish orchestrator.

Routes to the correct brand thumbnail skill based on channel (from channels.json
thumbnail_skill), generates the native 1536x1024 PNG, then finishes it to a true
1280x720 JPEG via the brand to_youtube_thumb.sh finisher. Returns the finished
JPEG path.

  yourcompany -> marketing/websites/yourcompany/youtube-thumbnail/scripts/gen_thumb.py
                finisher: channels/youtube/thumbnails/site-b/scripts/to_youtube_thumb.sh
                (YourCompany reuses the site-b finisher: same 1536x1024 -> 1280x720 crop+scale,
                 YourCompany skill ships gen_thumb.py only)
  site-b -> marketing/channels/youtube/thumbnails/site-b/scripts/gen_thumb.py
                finisher: same to_youtube_thumb.sh

Overlay words: --top (charcoal) and --bottom (brand-accent). YourCompany uses --device for
the on-screen workflow label; site-b uses --binder for the binder label.

Asset P0: hard-fails if the generated PNG or finished JPEG is missing or zero bytes.
No em dashes. Never prints secrets (the gen_thumb scripts read their own keys).

Usage (generate + finish):
  thumbnail.py --channel yourcompany --subject "<photo subject>" --device "<workflow label>" \
               --top AI --bottom WORKFLOWS --out-dir /tmp/yt

  thumbnail.py --channel site-b --subject "<photo subject>" --binder "<binder>" \
               --top CFO --bottom CONTROLS --out-dir /tmp/yt

  thumbnail.py --channel yourcompany --dry-run    # just resolve + report the routing
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

_VAULT = Path("__HARNESS_HOME__")
REGISTRY = Path(__file__).resolve().parent / "channels.json"

GEN = {
    "yourcompany": _VAULT / "x_System/Skills/marketing/websites/yourcompany/youtube-thumbnail/scripts/gen_thumb.py",
    "site-b": _VAULT / "x_System/Skills/marketing/channels/youtube/thumbnails/site-b/scripts/gen_thumb.py",
}
# Both brands finish via the site-b finisher (deterministic 1536x1024 -> 1280x720).
FINISHER = _VAULT / "x_System/Skills/marketing/channels/youtube/thumbnails/site-b/scripts/to_youtube_thumb.sh"


def load_channel(channel: str) -> dict:
    reg = json.loads(REGISTRY.read_text())
    if channel not in reg:
        raise SystemExit(f"unknown channel '{channel}'")
    return reg[channel]


def _nonzero(p: Path, what: str) -> None:
    if not p.is_file() or p.stat().st_size == 0:
        raise SystemExit(f"{what} missing or zero bytes: {p}")


def route(channel: str) -> tuple[str, Path]:
    cfg = load_channel(channel)
    skill = cfg["thumbnail_skill"]
    gen = GEN.get(skill)
    if gen is None:
        raise SystemExit(f"no thumbnail generator mapped for skill '{skill}'")
    if not gen.is_file():
        raise SystemExit("No thumbnail maker comes with this package. Make a 1280x720 picture and pass it to publish_video.py with --thumbnail.")
    return skill, gen


def generate(channel: str, args, out_dir: Path) -> dict:
    skill, gen = route(channel)
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / f"{channel}-thumb.png"

    cmd = [sys.executable, str(gen), "--out", str(png)]
    if args.prompt:
        cmd += ["--prompt", args.prompt]
    else:
        if args.subject:
            cmd += ["--subject", args.subject]
        if args.top:
            cmd += ["--top", args.top]
        if args.bottom:
            cmd += ["--bottom", args.bottom]
        if skill == "site-b" and args.binder:
            cmd += ["--binder", args.binder]
        if skill == "yourcompany" and args.device:
            cmd += ["--device", args.device]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise SystemExit(f"thumbnail generation failed: {proc.stderr.strip()[:400]}")
    _nonzero(png, "generated thumbnail PNG")

    jpg = out_dir / f"{channel}-thumb-1280x720.jpg"
    fin = subprocess.run(["bash", str(FINISHER), str(png), str(jpg)],
                         capture_output=True, text=True, timeout=120)
    if fin.returncode != 0:
        raise SystemExit(f"thumbnail finish failed: {fin.stderr.strip()[:400]}")
    _nonzero(jpg, "finished thumbnail JPEG")

    return {"skill": skill, "png": str(png), "thumbnail": str(jpg)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--subject", default="")
    ap.add_argument("--device", default="")
    ap.add_argument("--binder", default="")
    ap.add_argument("--top", default="")
    ap.add_argument("--bottom", default="")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out-dir", default="/tmp/yt-publish")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.dry_run:
        skill, gen = route(args.channel)
        print(json.dumps({
            "dry_run": True,
            "channel": args.channel,
            "thumbnail_skill": skill,
            "generator": str(gen),
            "generator_exists": gen.is_file(),
            "finisher": str(FINISHER),
            "finisher_exists": FINISHER.is_file(),
            "note": "routing resolved, no thumbnail generated",
        }, indent=2))
        return 0

    out = generate(args.channel, args, Path(args.out_dir))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
