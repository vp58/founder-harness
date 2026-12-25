#!/usr/bin/env python3
"""Validate and upload an approved site-b refresh image.

This is the canonical guarded entry point for hero and inline media. It keeps
the generated pixels unchanged, verifies the native image contract, and then
delegates to the existing authenticated WordPress REST upload helpers.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image


SCRIPT_DIR = Path(__file__).resolve().parent
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-path", type=Path, required=True)
    parser.add_argument("--slot", choices=("hero", "inline"), required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--index", type=int)
    parser.add_argument("--alt-text", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--visual-qa", choices=("pass",), required=True)
    parser.add_argument(
        "--filename-suffix",
        default="",
        help="Optional evergreen suffix for a replacement hero filename",
    )
    args = parser.parse_args()

    if not args.image_path.is_file() or args.image_path.stat().st_size == 0:
        raise SystemExit(f"Image is missing or empty: {args.image_path}")
    if len(args.alt_text.strip()) < 10:
        raise SystemExit("Alt text must contain at least 10 characters")
    if YEAR_RE.search(" ".join((args.image_path.name, args.alt_text, args.title))):
        raise SystemExit("Image filename, alt text, and title must remain evergreen and contain no year")
    if args.slot == "inline" and (args.index is None or args.index < 1):
        raise SystemExit("Inline images require a positive --index")

    with Image.open(args.image_path) as image:
        if image.size != (1200, 672):
            raise SystemExit(f"Expected native 1200x672 image, got {image.size}")

    size_floor = 200_000 if args.slot == "hero" else 100_000
    if args.image_path.stat().st_size < size_floor:
        raise SystemExit(
            f"{args.slot} image is below the {size_floor}-byte photographic quality floor"
        )

    if args.slot == "hero":
        command = [
            sys.executable,
            str(SCRIPT_DIR / "upload_site_b_hero.py"),
            "--file", str(args.image_path),
            "--slug", args.slug,
            "--alt-text", args.alt_text,
            "--title", args.title,
        ]
        if args.filename_suffix:
            command.extend(["--filename-suffix", args.filename_suffix])
    else:
        command = [
            sys.executable,
            str(SCRIPT_DIR / "upload_site_b_inline.py"),
            "--file", str(args.image_path),
            "--slug", args.slug,
            "--index", str(args.index),
            "--alt-text", args.alt_text,
            "--title", args.title,
        ]

    completed = subprocess.run(command, text=True, capture_output=True)
    if completed.returncode:
        sys.stderr.write(completed.stdout)
        sys.stderr.write(completed.stderr)
        return completed.returncode

    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        raise SystemExit("Upload helper returned no output")
    result = json.loads(lines[-1])
    result.update(
        {
            "slot": args.slot,
            "visual_qa": args.visual_qa,
            "local_bytes": args.image_path.stat().st_size,
            "native_dimensions": [1200, 672],
        }
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
