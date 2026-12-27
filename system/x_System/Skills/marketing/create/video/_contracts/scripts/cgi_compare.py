#!/usr/bin/env python3
"""Labeled side-by-side (hstack) before/after visual diff + SSIM delta for 3D realism passes.

Standalone helper for comparing 3D renders.
Pairs with reference/3d-realism-pass.md so every 3D polish round isolates ONE flaw at a time
(light and shadows first, then materials, camera, secondary motion/contacts, color/atmosphere)
and checks the result side by side.

Features:
  - Accepts either PNG/image pairs or MP4/video pairs (or extracts frames at --at for image mode).
  - Builds a labeled side-by-side composite via FFmpeg hstack + PIL header banner (zero dependency
    on FFmpeg drawtext, which is absent in some Homebrew FFmpeg builds).
  - Computes FFmpeg SSIM, SSIM delta (1 - SSIM), PSNR, and changed-pixel percentage.
  - Enforces the vault zero-binaries-in-git boundary: defaults to ~/VideoWork/scratch/cgi-compare/
    (or caller path outside git / inside gitignored x_System/Attachments, x_System/Screenshots,
    or videos/*/renders). Refuses tracked vault repo paths unless --allow-repo-path is passed.

Usage:
  cgi_compare.py --before pass0.png --after pass1.png --label "Pass 1: add ground contact shadow"
  cgi_compare.py --before pass0.mp4 --after pass1.mp4 --label "Pass 2: break uniform floor gloss" --out ~/VideoWork/scratch/diff.mp4
  cgi_compare.py --before pass0.mp4 --after pass1.mp4 --mode image --at 1.5 --label "Pass 1 frame 1.5s" --json

Exit codes:
  0  Success
  2  Usage, path safety, or FFmpeg error
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from loop_kinematics_qa import (  # noqa: E402
    IMAGE_EXTS,
    VIDEO_EXTS,
    extract_frame_png,
    ffmpeg_ssim_psnr,
    ffprobe_video,
    load_rgb_array,
)

PASS_STAGES = (
    "block-out",
    "light-shadows",
    "materials",
    "camera",
    "motion-contact",
    "color-atmosphere",
)

GITIGNORED_VAULT_PREFIXES = (
    "x_System/Attachments/",
    "x_System/Screenshots/",
    "x_System/Assistant/tmp/",
)


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text.strip().lower()).strip("-")
    return s[:48] or "compare"


def _find_vault_root(path: Path) -> Path | None:
    for parent in [path, *path.parents]:
        if (parent / "CLAUDE.md").exists() and (parent / "x_System").is_dir():
            return parent
    return None


def validate_output_path(out_path: Path, *, allow_repo_path: bool = False) -> Path:
    """Prevent accidental binary writes into tracked git directories inside the vault."""
    resolved = out_path.expanduser().resolve()
    if allow_repo_path:
        return resolved
    vault_root = _find_vault_root(resolved.parent)
    if vault_root is None:
        return resolved
    rel = resolved.relative_to(vault_root).as_posix()
    for prefix in GITIGNORED_VAULT_PREFIXES:
        if rel.startswith(prefix):
            return resolved
    parts = rel.split("/")
    if len(parts) >= 3 and parts[0] == "videos" and parts[2] == "renders":
        return resolved
    raise ValueError(
        f"Refusing to write binary diff inside tracked vault folder ({rel}). "
        f"Save under ~/VideoWork/scratch/, x_System/Attachments/, videos/<proj>/renders/, "
        f"or an external path (or pass --allow-repo-path to override)."
    )


def default_output_path(label: str, ext: str) -> Path:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    base = Path.home() / "VideoWork" / "scratch" / "cgi-compare"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{stamp}-{_slug(label)}{ext}"


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/Library/Fonts/Arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_header_banner(
    total_width: int,
    *,
    label: str,
    before_label: str,
    after_label: str,
    metrics_line: str,
    pass_stage: str | None = None,
    height: int = 64,
) -> Image.Image:
    """Render a crisp dark comparison header banner with PIL (no FFmpeg drawtext required)."""
    w = max(2, (total_width // 2) * 2)
    h = max(48, (height // 2) * 2)
    banner = Image.new("RGB", (w, h), (18, 22, 28))
    draw = ImageDraw.Draw(banner)

    title_font = _load_font(18 if w >= 900 else 14)
    sub_font = _load_font(14 if w >= 900 else 12)
    tag_font = _load_font(13 if w >= 900 else 11)

    # Bottom hairline and center divider
    draw.line([(0, h - 1), (w, h - 1)], fill=(58, 66, 80), width=1)
    mid = w // 2
    draw.line([(mid, h - 24), (mid, h)], fill=(70, 80, 96), width=2)

    stage_prefix = f"[{pass_stage}] " if pass_stage else ""
    top_text = f"{stage_prefix}{label}"
    draw.text((14, 8), top_text, fill=(244, 246, 248), font=title_font)

    # Right-aligned metrics on top row
    bbox = draw.textbbox((0, 0), metrics_line, font=sub_font)
    mw = bbox[2] - bbox[0]
    if mw + 28 < w:
        draw.text((w - mw - 14, 10), metrics_line, fill=(140, 220, 190), font=sub_font)

    # Bottom row: BEFORE (left half) and AFTER (right half)
    draw.text((14, h - 22), before_label, fill=(235, 175, 120), font=tag_font)
    draw.text((mid + 14, h - 22), after_label, fill=(125, 225, 165), font=tag_font)
    return banner


def _detect_mode(before: Path, after: Path, requested: str) -> str:
    if requested in ("image", "video"):
        return requested
    b_ext, a_ext = before.suffix.lower(), after.suffix.lower()
    if b_ext in VIDEO_EXTS and a_ext in VIDEO_EXTS:
        return "video"
    return "image"


def _normalize_image_pair(
    before_png: Path, after_png: Path, norm_a: Path, norm_b: Path
) -> tuple[int, int]:
    """Ensure both frames share identical even dimensions for FFmpeg hstack and SSIM."""
    with Image.open(before_png) as im_a, Image.open(after_png) as im_b:
        w = max(2, (im_a.width // 2) * 2)
        h = max(2, (im_a.height // 2) * 2)
        im_a.convert("RGB").resize((w, h), Image.Resampling.LANCZOS).save(norm_a, format="PNG")
        im_b.convert("RGB").resize((w, h), Image.Resampling.LANCZOS).save(norm_b, format="PNG")
    return w, h


def compare_images(
    *,
    before: Path,
    after: Path,
    out_png: Path,
    label: str,
    before_label: str = "BEFORE",
    after_label: str = "AFTER",
    pass_stage: str | None = None,
    at_s: float = 0.0,
) -> dict[str, Any]:
    """Build labeled hstack PNG diff and compute SSIM delta and changed pixel share."""
    with tempfile.TemporaryDirectory(prefix="cgi_cmp_img_") as tmp:
        tmp_p = Path(tmp)
        raw_a = tmp_p / "raw_a.png"
        raw_b = tmp_p / "raw_b.png"
        norm_a = tmp_p / "norm_a.png"
        norm_b = tmp_p / "norm_b.png"
        banner_p = tmp_p / "banner.png"

        extract_frame_png(before, raw_a, at_s=at_s)
        extract_frame_png(after, raw_b, at_s=at_s)
        w, h = _normalize_image_pair(raw_a, raw_b, norm_a, norm_b)

        metrics = ffmpeg_ssim_psnr(norm_a, norm_b)
        arr_a = load_rgb_array(norm_a).astype(np.int16)
        arr_b = load_rgb_array(norm_b).astype(np.int16)
        diff = np.abs(arr_a - arr_b)
        changed_px_pct = float((diff.max(axis=2) > 8).mean() * 100.0)
        mean_abs_diff = float(diff.mean())
        ssim_delta = round(1.0 - metrics["ssim_all"], 6)

        psnr_str = "inf" if metrics["psnr_is_inf"] else f"{metrics['psnr_avg']:.2f}dB"
        metrics_line = (
            f"SSIM {metrics['ssim_all']:.4f} | Delta {ssim_delta:.4f} | "
            f"PSNR {psnr_str} | {changed_px_pct:.1f}% px changed"
        )
        divider_w = 4
        total_w = w * 2 + divider_w
        banner = render_header_banner(
            total_w,
            label=label,
            before_label=before_label,
            after_label=after_label,
            metrics_line=metrics_line,
            pass_stage=pass_stage,
        )
        banner.save(banner_p, format="PNG")

        out_png.parent.mkdir(parents=True, exist_ok=True)
        # Use FFmpeg hstack + pad divider + vstack with header banner
        filter_complex = (
            f"[0:v]pad=iw+{divider_w}:ih:0:0:color=#3a4250[left];"
            f"[left][1:v]hstack=inputs=2[side];"
            f"[2:v][side]vstack=inputs=2[out]"
        )
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(norm_a),
                "-i",
                str(norm_b),
                "-i",
                str(banner_p),
                "-filter_complex",
                filter_complex,
                "-map",
                "[out]",
                "-frames:v",
                "1",
                str(out_png),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not out_png.exists():
            raise RuntimeError(f"FFmpeg hstack image build failed: {proc.stderr.strip()}")

        with Image.open(out_png) as out_im:
            out_w, out_h = out_im.size
        return {
            "mode": "image",
            "before": str(before),
            "after": str(after),
            "out": str(out_png),
            "label": label,
            "pass_stage": pass_stage,
            "at_s": at_s,
            "panel_width": w,
            "panel_height": h,
            "output_width": out_w,
            "output_height": out_h,
            "metrics": {
                **metrics,
                "ssim_delta": ssim_delta,
                "changed_pixel_pct": round(changed_px_pct, 4),
                "mean_abs_diff": round(mean_abs_diff, 4),
            },
        }


def compare_videos(
    *,
    before: Path,
    after: Path,
    out_mp4: Path,
    label: str,
    before_label: str = "BEFORE",
    after_label: str = "AFTER",
    pass_stage: str | None = None,
) -> dict[str, Any]:
    """Build labeled hstack MP4 diff and compute full-stream SSIM delta and PSNR."""
    info_a = ffprobe_video(before)
    info_b = ffprobe_video(after)
    w = max(2, (info_a["width"] // 2) * 2)
    h = max(2, (info_a["height"] // 2) * 2)

    with tempfile.TemporaryDirectory(prefix="cgi_cmp_vid_") as tmp:
        tmp_p = Path(tmp)
        scaled_b = tmp_p / "after_scaled.mp4"
        cmp_b = after
        if info_b["width"] != w or info_b["height"] != h:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(after),
                    "-vf",
                    f"scale={w}:{h}",
                    "-c:v",
                    "libx264",
                    "-crf",
                    "14",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(scaled_b),
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Failed to normalize after video size: {proc.stderr.strip()}")
            cmp_b = scaled_b

        metrics = ffmpeg_ssim_psnr(before, cmp_b)
        ssim_delta = round(1.0 - metrics["ssim_all"], 6)

        # Sample midpoint frame for changed-pixel %
        mid_t = min(info_a["duration_s"], info_b["duration_s"]) * 0.5
        mid_a = tmp_p / "mid_a.png"
        mid_b = tmp_p / "mid_b.png"
        extract_frame_png(before, mid_a, at_s=mid_t)
        extract_frame_png(cmp_b, mid_b, at_s=mid_t)
        arr_a = load_rgb_array(mid_a).astype(np.int16)
        arr_b = load_rgb_array(mid_b).astype(np.int16)
        diff = np.abs(arr_a - arr_b)
        changed_px_pct = float((diff.max(axis=2) > 8).mean() * 100.0)
        mean_abs_diff = float(diff.mean())

        psnr_str = "inf" if metrics["psnr_is_inf"] else f"{metrics['psnr_avg']:.2f}dB"
        metrics_line = (
            f"SSIM {metrics['ssim_all']:.4f} | Delta {ssim_delta:.4f} | "
            f"PSNR {psnr_str}"
        )
        divider_w = 4
        total_w = w * 2 + divider_w
        banner_p = tmp_p / "banner.png"
        banner = render_header_banner(
            total_w,
            label=label,
            before_label=before_label,
            after_label=after_label,
            metrics_line=metrics_line,
            pass_stage=pass_stage,
        )
        banner.save(banner_p, format="PNG")

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        filter_complex = (
            f"[0:v]scale={w}:{h},setsar=1,pad=iw+{divider_w}:ih:0:0:color=#3a4250[left];"
            f"[1:v]scale={w}:{h},setsar=1[right];"
            f"[left][right]hstack=inputs=2:shortest=1[side];"
            f"[2:v]format=yuv420p[hdr];"
            f"[hdr][side]vstack=inputs=2:shortest=1[out]"
        )
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(before),
                "-i",
                str(after),
                "-loop",
                "1",
                "-i",
                str(banner_p),
                "-filter_complex",
                filter_complex,
                "-map",
                "[out]",
                "-shortest",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-an",
                str(out_mp4),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0 or not out_mp4.exists():
            raise RuntimeError(f"FFmpeg hstack video build failed: {proc.stderr.strip()}")

        out_info = ffprobe_video(out_mp4)
        return {
            "mode": "video",
            "before": str(before),
            "after": str(after),
            "out": str(out_mp4),
            "label": label,
            "pass_stage": pass_stage,
            "panel_width": w,
            "panel_height": h,
            "output_width": out_info["width"],
            "output_height": out_info["height"],
            "duration_s": round(out_info["duration_s"], 4),
            "metrics": {
                **metrics,
                "ssim_delta": ssim_delta,
                "changed_pixel_pct_mid": round(changed_px_pct, 4),
                "mean_abs_diff_mid": round(mean_abs_diff, 4),
            },
        }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Generate a labeled side-by-side (hstack) before/after 3D polish diff + SSIM delta."
    )
    p.add_argument("--before", required=True, help="Before PNG or MP4 path")
    p.add_argument("--after", required=True, help="After PNG or MP4 path")
    p.add_argument("--label", required=True, help="Single flaw targeted in this pass")
    p.add_argument("--out", help="Output PNG or MP4 path (default: ~/VideoWork/scratch/cgi-compare/...)")
    p.add_argument("--mode", choices=("auto", "image", "video"), default="auto")
    p.add_argument("--at", type=float, default=0.0, help="Timestamp (s) when comparing MP4s in image mode")
    p.add_argument("--before-label", default="BEFORE", help="Left panel header label")
    p.add_argument("--after-label", default="AFTER", help="Right panel header label")
    p.add_argument("--pass-stage", choices=PASS_STAGES, default=None, help="3D realism pass stage")
    p.add_argument("--allow-repo-path", action="store_true", help="Allow writing inside tracked vault dirs")
    p.add_argument("--json", action="store_true", help="Print JSON summary to stdout")
    p.add_argument("--json-out", help="Write JSON summary to file")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    before = Path(args.before)
    after = Path(args.after)
    try:
        if not before.exists():
            raise FileNotFoundError(f"Before file not found: {before}")
        if not after.exists():
            raise FileNotFoundError(f"After file not found: {after}")

        mode = _detect_mode(before, after, args.mode)
        default_ext = ".mp4" if mode == "video" else ".png"
        out_path = Path(args.out) if args.out else default_output_path(args.label, default_ext)
        out_path = validate_output_path(out_path, allow_repo_path=args.allow_repo_path)

        if mode == "video":
            report = compare_videos(
                before=before,
                after=after,
                out_mp4=out_path,
                label=args.label,
                before_label=args.before_label,
                after_label=args.after_label,
                pass_stage=args.pass_stage,
            )
        else:
            report = compare_images(
                before=before,
                after=after,
                out_png=out_path,
                label=args.label,
                before_label=args.before_label,
                after_label=args.after_label,
                pass_stage=args.pass_stage,
                at_s=args.at,
            )
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json_out:
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        m = report["metrics"]
        psnr_s = "inf dB" if m["psnr_is_inf"] else f"{m['psnr_avg']:.2f} dB"
        print(f"cgi_compare: {report['mode']} saved -> {report['out']}")
        print(f"  label:      {report['label']}")
        if report["pass_stage"]:
            print(f"  stage:      {report['pass_stage']}")
        print(
            f"  SSIM:       {m['ssim_all']:.6f} (delta {m['ssim_delta']:.6f}, PSNR {psnr_s})"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
