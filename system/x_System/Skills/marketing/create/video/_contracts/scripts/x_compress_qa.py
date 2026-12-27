#!/usr/bin/env python3
"""X-upload 3M compressed survival test for thin lines, hairlines, and fine typography.

Standalone opt-in QA tool for checking how fine lines hold up under platform re-encoding.
Transcodes a candidate master MP4 through an X-realistic compressed H.264 profile
(-b:v 3M -maxrate 3.5M -bufsize 6M, High profile, yuv420p), then measures:
  1. Full-stream FFmpeg SSIM and PSNR against the master.
  2. Sampled thin-line / edge-energy preservation (Sobel gradient energy retention, edge
     correlation, and 1-2px hairline contrast retention) so thin strokes or small labels that
     smear or disappear under X's aggressive re-encode fail or warn before publishing.
  3. Optional zoomed side-by-side crop (--crop-out) stacked via FFmpeg hstack showing
     MASTER vs X 3M COMPRESSED at 3x nearest-neighbor magnification on the worst or chosen patch.

Usage:
  x_compress_qa.py MASTER.mp4
  x_compress_qa.py MASTER.mp4 --crop-out ~/VideoWork/scratch/x-crop.png --zoom 3 --json
  x_compress_qa.py MASTER.mp4 --bitrate 3M --maxrate 3.5M --bufsize 6M --strict

Exit codes:
  0  PASS (or WARN unless --strict)
  1  FAIL (SSIM, PSNR, or thin-line edge retention below threshold; or WARN with --strict)
  2  USAGE, path safety, or FFmpeg error
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from cgi_compare import render_header_banner, validate_output_path  # noqa: E402
from loop_kinematics_qa import (  # noqa: E402
    extract_frame_png,
    ffmpeg_ssim_psnr,
    ffprobe_video,
    load_rgb_array,
)


def _has_audio_stream(video_path: Path) -> bool:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    return bool(proc.stdout.strip())


def transcode_x_profile(
    master_mp4: Path,
    out_mp4: Path,
    *,
    bitrate: str = "3M",
    maxrate: str = "3.5M",
    bufsize: str = "6M",
    preset: str = "medium",
) -> Path:
    """Transcode candidate video through X-realistic 3M H.264 High yuv420p profile."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        str(master_mp4),
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        preset,
        "-b:v",
        bitrate,
        "-maxrate",
        maxrate,
        "-bufsize",
        bufsize,
        "-movflags",
        "+faststart",
    ]
    if _has_audio_stream(master_mp4):
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-an"]
    cmd.append(str(out_mp4))

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size == 0:
        raise RuntimeError(f"X compressed transcode failed: {proc.stderr.strip()}")
    return out_mp4


def _rgb_to_luma(arr: np.ndarray) -> np.ndarray:
    f = arr.astype(np.float32)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def _sobel_magnitude(y: np.ndarray) -> np.ndarray:
    """Compute Sobel gradient magnitude on a 2D float32 luma plane (pure numpy)."""
    p = np.pad(y, 1, mode="edge")
    gx = (
        -p[:-2, :-2]
        + p[:-2, 2:]
        - 2.0 * p[1:-1, :-2]
        + 2.0 * p[1:-1, 2:]
        - p[2:, :-2]
        + p[2:, 2:]
    )
    gy = (
        -p[:-2, :-2]
        - 2.0 * p[:-2, 1:-1]
        - p[:-2, 2:]
        + p[2:, :-2]
        + 2.0 * p[2:, 1:-1]
        + p[2:, 2:]
    )
    return np.sqrt(gx * gx + gy * gy) / 4.0


def _laplacian_abs(y: np.ndarray) -> np.ndarray:
    """Compute discrete 4-neighbor Laplacian magnitude for 1-2px hairline detection."""
    p = np.pad(y, 1, mode="edge")
    lap = (
        p[:-2, 1:-1]
        + p[2:, 1:-1]
        + p[1:-1, :-2]
        + p[1:-1, 2:]
        - 4.0 * p[1:-1, 1:-1]
    )
    return np.abs(lap)


def measure_frame_edge_preservation(
    master_rgb: np.ndarray, comp_rgb: np.ndarray, edge_thresh: float = 25.0
) -> dict[str, Any]:
    """Measure edge-energy retention, edge correlation, and hairline retention on one frame."""
    y_m = _rgb_to_luma(master_rgb)
    y_c = _rgb_to_luma(comp_rgb)

    g_m = _sobel_magnitude(y_m)
    g_c = _sobel_magnitude(y_c)
    lap_m = _laplacian_abs(y_m)
    lap_c = _laplacian_abs(y_c)

    edge_mask = g_m >= edge_thresh
    edge_px = int(edge_mask.sum())
    if edge_px < 16:
        return {
            "has_edges": False,
            "edge_pixel_count": edge_px,
            "edge_energy_retention": 1.0,
            "edge_correlation": 1.0,
            "hairline_retention": 1.0,
            "combined_edge_score": 1.0,
            "loss_map": np.zeros_like(g_m),
        }

    em_vals = g_m[edge_mask]
    ec_vals = g_c[edge_mask]
    energy_ratio = float(ec_vals.mean() / max(float(em_vals.mean()), 1e-6))
    # Cap above 1.0 so ringing/overshoot does not inflate retention above 1.0
    energy_retention = min(1.0, max(0.0, energy_ratio))

    # Pearson correlation on edge neighborhood (catches ringing/smear distortion)
    if float(em_vals.std()) > 1e-5 and float(ec_vals.std()) > 1e-5:
        corr = float(np.corrcoef(em_vals, ec_vals)[0, 1])
    else:
        corr = 1.0 if abs(energy_ratio - 1.0) < 0.05 else max(0.0, energy_retention)
    corr = min(1.0, max(0.0, corr))

    # Thin-line / hairline pixels: strong 1-2px Laplacian response
    hair_thresh = max(30.0, float(np.percentile(lap_m[edge_mask], 60)))
    hair_mask = lap_m >= hair_thresh
    if int(hair_mask.sum()) >= 8:
        hair_ratio = float(lap_c[hair_mask].mean() / max(float(lap_m[hair_mask].mean()), 1e-6))
        hairline_retention = min(1.0, max(0.0, hair_ratio))
    else:
        hairline_retention = energy_retention

    # Combined score prioritizes true hairline contrast and gradient energy without ringing
    combined = min(energy_retention, 0.5 * energy_retention + 0.5 * hairline_retention) * (
        0.5 + 0.5 * corr
    )

    # Pixel loss map used to auto-locate the worst thin-line crop patch
    loss_map = np.maximum(0.0, g_m - g_c) * edge_mask.astype(np.float32) + (
        0.5 * np.maximum(0.0, lap_m - lap_c) * hair_mask.astype(np.float32)
    )
    return {
        "has_edges": True,
        "edge_pixel_count": edge_px,
        "edge_energy_retention": round(energy_retention, 6),
        "edge_correlation": round(corr, 6),
        "hairline_retention": round(hairline_retention, 6),
        "combined_edge_score": round(float(combined), 6),
        "loss_map": loss_map,
    }


def auto_pick_crop_box(
    loss_map: np.ndarray,
    master_rgb: np.ndarray,
    box_w: int = 160,
    box_h: int = 160,
) -> tuple[int, int, int, int]:
    """Select the region with highest thin-line loss (or highest hairline density if lossless)."""
    h, w = loss_map.shape
    cw = min(box_w, w)
    ch = min(box_h, h)
    cw = max(16, (cw // 2) * 2)
    ch = max(16, (ch // 2) * 2)

    score_map = loss_map
    if float(score_map.max()) <= 1e-3:
        score_map = _laplacian_abs(_rgb_to_luma(master_rgb))

    # Integral image for exact O(H*W) sliding-window sum
    integ = np.pad(score_map.astype(np.float64), ((1, 0), (1, 0)), mode="constant")
    integ = integ.cumsum(axis=0).cumsum(axis=1)
    win_sums = (
        integ[ch:, cw:]
        - integ[:-ch, cw:]
        - integ[ch:, :-cw]
        + integ[:-ch, :-cw]
    )
    best_flat = int(np.argmax(win_sums))
    by, bx = divmod(best_flat, win_sums.shape[1])
    return int(bx), int(by), int(cw), int(ch)


def export_zoomed_crop_compare(
    master_png: Path,
    comp_png: Path,
    out_png: Path,
    *,
    crop_box: tuple[int, int, int, int],
    zoom: int,
    label: str,
    metrics_line: str,
) -> dict[str, Any]:
    """Export zoomed side-by-side hstack PNG of thin lines (MASTER vs X 3M COMPRESSED)."""
    bx, by, cw, ch = crop_box
    z = max(1, int(zoom))
    with tempfile.TemporaryDirectory(prefix="x_cmp_crop_") as tmp:
        tmp_p = Path(tmp)
        crop_m = tmp_p / "crop_m.png"
        crop_c = tmp_p / "crop_c.png"
        banner_p = tmp_p / "banner.png"

        with Image.open(master_png) as im_m, Image.open(comp_png) as im_c:
            im_m = im_m.convert("RGB")
            im_c = im_c.convert("RGB")
            bx = max(0, min(bx, im_m.width - cw))
            by = max(0, min(by, im_m.height - ch))
            box = (bx, by, bx + cw, by + ch)
            zm_w, zm_h = (cw * z // 2) * 2, (ch * z // 2) * 2
            im_m.crop(box).resize((zm_w, zm_h), Image.Resampling.NEAREST).save(crop_m)
            im_c.crop(box).resize((zm_w, zm_h), Image.Resampling.NEAREST).save(crop_c)

        divider_w = 4
        total_w = zm_w * 2 + divider_w
        banner = render_header_banner(
            total_w,
            label=label,
            before_label=f"MASTER ({z}x crop {bx},{by} {cw}x{ch})",
            after_label=f"X 3M COMPRESSED ({z}x)",
            metrics_line=metrics_line,
            pass_stage=None,
        )
        banner.save(banner_p, format="PNG")

        out_png.parent.mkdir(parents=True, exist_ok=True)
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
                str(crop_m),
                "-i",
                str(crop_c),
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
            raise RuntimeError(f"FFmpeg zoomed crop hstack failed: {proc.stderr.strip()}")

        return {
            "crop_out": str(out_png),
            "crop_box": [bx, by, cw, ch],
            "zoom": z,
        }


def run_x_compress_qa(
    master_mp4: Path,
    *,
    out_mp4: Path | None = None,
    keep_encoded: bool = False,
    crop_out: Path | None = None,
    crop_time: float | None = None,
    crop_box: tuple[int, int, int, int] | None = None,
    zoom: int = 3,
    bitrate: str = "3M",
    maxrate: str = "3.5M",
    bufsize: str = "6M",
    preset: str = "medium",
    samples: int = 8,
    min_ssim: float = 0.94,
    warn_ssim: float = 0.96,
    min_psnr: float = 32.0,
    min_edge_retention: float = 0.80,
    warn_edge_retention: float = 0.88,
    allow_repo_path: bool = False,
) -> dict[str, Any]:
    """Run X-upload 3M compressed survival test end-to-end."""
    if not master_mp4.exists():
        raise FileNotFoundError(f"Master video not found: {master_mp4}")

    master_info = ffprobe_video(master_mp4)
    master_bytes = master_mp4.stat().st_size

    validated_crop_out = (
        validate_output_path(crop_out, allow_repo_path=allow_repo_path)
        if crop_out
        else None
    )

    with tempfile.TemporaryDirectory(prefix="x_compress_qa_") as tmp:
        tmp_p = Path(tmp)
        if out_mp4 is not None:
            enc_path = validate_output_path(out_mp4, allow_repo_path=allow_repo_path)
        elif keep_encoded:
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            scratch = Path.home() / "VideoWork" / "scratch" / "x-compress-qa"
            scratch.mkdir(parents=True, exist_ok=True)
            enc_path = scratch / f"{stamp}-{master_mp4.stem}-x3m.mp4"
        else:
            enc_path = tmp_p / "x_3m_test.mp4"

        transcode_x_profile(
            master_mp4,
            enc_path,
            bitrate=bitrate,
            maxrate=maxrate,
            bufsize=bufsize,
            preset=preset,
        )
        comp_bytes = enc_path.stat().st_size
        global_metrics = ffmpeg_ssim_psnr(master_mp4, enc_path)

        dur = max(0.0, master_info["duration_s"])
        fps = max(1.0, master_info["fps"])
        max_seek_t = max(0.0, dur - (1.5 / fps))
        n_samples = max(1, int(samples))
        if max_seek_t <= 0.02 or n_samples == 1:
            timestamps = [0.0]
        else:
            margin = min(0.05, max_seek_t * 0.05)
            hi_t = max(margin, max_seek_t)
            timestamps = [
                round(margin + (hi_t - margin) * (i / max(1, n_samples - 1)), 4)
                for i in range(n_samples)
            ]
        if crop_time is not None:
            clamped_ct = round(max(0.0, min(max_seek_t, float(crop_time))), 4)
            if clamped_ct not in timestamps:
                timestamps.append(clamped_ct)
                timestamps.sort()

        sample_rows: list[dict[str, Any]] = []
        worst_idx = 0
        worst_score = 2.0
        cached_frames: dict[int, tuple[Path, Path, np.ndarray, np.ndarray]] = {}

        for idx, t_s in enumerate(timestamps):
            pm = tmp_p / f"m_{idx}.png"
            pc = tmp_p / f"c_{idx}.png"
            extract_frame_png(master_mp4, pm, at_s=t_s)
            extract_frame_png(enc_path, pc, at_s=t_s)
            arr_m = load_rgb_array(pm)
            arr_c = load_rgb_array(pc)
            edge = measure_frame_edge_preservation(arr_m, arr_c)
            row = {
                "t_s": t_s,
                "has_edges": edge["has_edges"],
                "edge_pixel_count": edge["edge_pixel_count"],
                "edge_energy_retention": edge["edge_energy_retention"],
                "edge_correlation": edge["edge_correlation"],
                "hairline_retention": edge["hairline_retention"],
                "combined_edge_score": edge["combined_edge_score"],
            }
            sample_rows.append(row)
            if edge["has_edges"] and edge["combined_edge_score"] < worst_score:
                worst_score = edge["combined_edge_score"]
                worst_idx = idx
            if validated_crop_out is not None:
                cached_frames[idx] = (pm, pc, arr_m, edge["loss_map"])

        edged_rows = [r for r in sample_rows if r["has_edges"]]
        has_edges = len(edged_rows) > 0
        if has_edges:
            mean_edge_ret = float(np.mean([r["edge_energy_retention"] for r in edged_rows]))
            min_edge_ret = float(np.min([r["edge_energy_retention"] for r in edged_rows]))
            mean_hair_ret = float(np.mean([r["hairline_retention"] for r in edged_rows]))
            min_hair_ret = float(np.min([r["hairline_retention"] for r in edged_rows]))
            mean_corr = float(np.mean([r["edge_correlation"] for r in edged_rows]))
            mean_combined = float(np.mean([r["combined_edge_score"] for r in edged_rows]))
            min_combined = float(np.min([r["combined_edge_score"] for r in edged_rows]))
        else:
            mean_edge_ret = min_edge_ret = mean_hair_ret = min_hair_ret = 1.0
            mean_corr = mean_combined = min_combined = 1.0

        crop_info: dict[str, Any] | None = None
        if validated_crop_out is not None and cached_frames:
            if crop_time is not None:
                chosen_idx = min(
                    range(len(timestamps)),
                    key=lambda k: abs(timestamps[k] - crop_time),
                )
            else:
                chosen_idx = worst_idx
            pm, pc, arr_m, lmap = cached_frames[chosen_idx]
            chosen_box = crop_box or auto_pick_crop_box(lmap, arr_m)
            psnr_s = (
                "inf"
                if global_metrics["psnr_is_inf"]
                else f"{global_metrics['psnr_avg']:.1f}dB"
            )
            crop_info = export_zoomed_crop_compare(
                pm,
                pc,
                validated_crop_out,
                crop_box=chosen_box,
                zoom=zoom,
                label=f"X 3M Survival Test @ {timestamps[chosen_idx]:.2f}s",
                metrics_line=(
                    f"SSIM {global_metrics['ssim_all']:.4f} | PSNR {psnr_s} | "
                    f"Edge {mean_combined:.3f}"
                ),
            )
            crop_info["crop_time_s"] = timestamps[chosen_idx]

        failures: list[str] = []
        warnings: list[str] = []
        fixes: list[str] = []

        if global_metrics["ssim_all"] < min_ssim:
            failures.append(
                f"Compressed SSIM {global_metrics['ssim_all']:.4f} is below fail floor {min_ssim:.4f}"
            )
        elif global_metrics["ssim_all"] < warn_ssim:
            warnings.append(
                f"Compressed SSIM {global_metrics['ssim_all']:.4f} is below warn target {warn_ssim:.4f}"
            )

        if not global_metrics["psnr_is_inf"] and global_metrics["psnr_avg"] is not None:
            if global_metrics["psnr_avg"] < min_psnr:
                failures.append(
                    f"Compressed PSNR {global_metrics['psnr_avg']:.2f} dB is below fail floor {min_psnr:.2f} dB"
                )

        if has_edges:
            if min_combined < min_edge_retention:
                failures.append(
                    f"Thin-line edge preservation dropped to {min_combined:.3f} "
                    f"(mean {mean_combined:.3f}, floor {min_edge_retention:.3f}; "
                    f"worst frame t={timestamps[worst_idx]:.2f}s)"
                )
                fixes.append(
                    "Thicken 1px hairlines to >= 2px, raise contrast on fine text/strokes, "
                    "or reduce high-frequency background grain competing for the 3M bit budget."
                )
            elif min_combined < warn_edge_retention:
                warnings.append(
                    f"Thin-line edge preservation dipped to {min_combined:.3f} "
                    f"(warn target {warn_edge_retention:.3f} at t={timestamps[worst_idx]:.2f}s)"
                )
                fixes.append(
                    "Inspect zoomed crop (--crop-out) to confirm fine strokes stay crisp after X re-encode."
                )

        if failures:
            verdict = "FAIL"
        elif warnings:
            verdict = "WARN"
        else:
            verdict = "PASS"

        return {
            "verdict": verdict,
            "passed": verdict != "FAIL",
            "master": str(master_mp4),
            "encoded_out": str(enc_path) if (out_mp4 or keep_encoded) else None,
            "profile": {
                "codec": "libx264",
                "profile": "high",
                "pix_fmt": "yuv420p",
                "bitrate": bitrate,
                "maxrate": maxrate,
                "bufsize": bufsize,
                "preset": preset,
            },
            "sizes": {
                "master_mb": round(master_bytes / 1048576.0, 4),
                "compressed_mb": round(comp_bytes / 1048576.0, 4),
                "size_ratio": round(comp_bytes / max(master_bytes, 1), 4),
            },
            "thresholds": {
                "min_ssim": min_ssim,
                "warn_ssim": warn_ssim,
                "min_psnr": min_psnr,
                "min_edge_retention": min_edge_retention,
                "warn_edge_retention": warn_edge_retention,
            },
            "metrics": {
                **global_metrics,
                "has_edges": has_edges,
                "mean_edge_energy_retention": round(mean_edge_ret, 6),
                "min_edge_energy_retention": round(min_edge_ret, 6),
                "mean_hairline_retention": round(mean_hair_ret, 6),
                "min_hairline_retention": round(min_hair_ret, 6),
                "mean_edge_correlation": round(mean_corr, 6),
                "mean_combined_edge_score": round(mean_combined, 6),
                "min_combined_edge_score": round(min_combined, 6),
                "worst_sample_t_s": timestamps[worst_idx],
            },
            "samples": sample_rows,
            "crop": crop_info,
            "failures": failures,
            "warnings": warnings,
            "fixes": fixes,
        }


def _parse_crop_box(spec: str) -> tuple[int, int, int, int]:
    parts = [int(p.strip()) for p in spec.split(",")]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError(f"Invalid --crop-box {spec!r}; expected x,y,w,h with positive w and h")
    return parts[0], parts[1], parts[2], parts[3]


def _format_human(report: dict[str, Any]) -> str:
    m = report["metrics"]
    psnr_s = "inf dB" if m["psnr_is_inf"] else f"{m['psnr_avg']:.2f} dB"
    lines = [
        f"x_compress_qa: {report['verdict']} ({report['master']})",
        f"  profile:  H.264 High yuv420p {report['profile']['bitrate']} "
        f"(maxrate {report['profile']['maxrate']}, bufsize {report['profile']['bufsize']})",
        f"  size:     {report['sizes']['master_mb']:.2f} MB -> {report['sizes']['compressed_mb']:.2f} MB",
        f"  quality:  SSIM={m['ssim_all']:.4f}  PSNR={psnr_s}",
        f"  edges:    has_edges={m['has_edges']}  combined={m['min_combined_edge_score']:.3f} "
        f"(mean {m['mean_combined_edge_score']:.3f}, hairline min {m['min_hairline_retention']:.3f})",
    ]
    if report["encoded_out"]:
        lines.append(f"  encoded:  {report['encoded_out']}")
    if report["crop"]:
        c = report["crop"]
        lines.append(
            f"  crop:     {c['crop_out']} (t={c['crop_time_s']:.2f}s, box={c['crop_box']}, {c['zoom']}x)"
        )
    for f in report["failures"]:
        lines.append(f"  FAIL: {f}")
    for w in report["warnings"]:
        lines.append(f"  WARN: {w}")
    for fx in report["fixes"]:
        lines.append(f"  FIX:  {fx}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="X-upload 3M compressed survival test for thin lines and hairlines."
    )
    p.add_argument("master", help="Candidate master MP4 path")
    p.add_argument("--out-mp4", help="Optional path to keep the 3M compressed MP4")
    p.add_argument(
        "--keep-encoded",
        action="store_true",
        help="Keep encoded MP4 under ~/VideoWork/scratch/x-compress-qa/",
    )
    p.add_argument("--crop-out", help="Optional PNG path for zoomed side-by-side hstack hairline crop")
    p.add_argument("--crop-time", type=float, default=None, help="Timestamp (s) for zoomed crop")
    p.add_argument("--crop-box", default=None, help="Explicit crop box x,y,w,h (default: auto worst patch)")
    p.add_argument("--zoom", type=int, default=3, help="Zoom factor for --crop-out (default 3)")
    p.add_argument("--bitrate", default="3M", help="Target video bitrate (default 3M)")
    p.add_argument("--maxrate", default="3.5M", help="Max video bitrate (default 3.5M)")
    p.add_argument("--bufsize", default="6M", help="VBV buffer size (default 6M)")
    p.add_argument("--preset", default="medium", help="x264 preset (default medium)")
    p.add_argument("--samples", type=int, default=8, help="Frames sampled for edge retention (default 8)")
    p.add_argument("--min-ssim", type=float, default=0.94, help="Fail SSIM floor (default 0.94)")
    p.add_argument("--warn-ssim", type=float, default=0.96, help="Warn SSIM floor (default 0.96)")
    p.add_argument("--min-psnr", type=float, default=32.0, help="Fail PSNR dB floor (default 32.0)")
    p.add_argument(
        "--min-edge-retention",
        type=float,
        default=0.80,
        help="Fail thin-line combined edge retention floor (default 0.80)",
    )
    p.add_argument(
        "--warn-edge-retention",
        type=float,
        default=0.88,
        help="Warn thin-line combined edge retention floor (default 0.88)",
    )
    p.add_argument("--strict", action="store_true", help="Exit 1 on WARN as well as FAIL")
    p.add_argument("--allow-repo-path", action="store_true", help="Allow writing binaries inside vault dirs")
    p.add_argument("--json", action="store_true", help="Print full JSON report to stdout")
    p.add_argument("--json-out", help="Write JSON report to path")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        crop_box = _parse_crop_box(args.crop_box) if args.crop_box else None
        report = run_x_compress_qa(
            Path(args.master),
            out_mp4=Path(args.out_mp4) if args.out_mp4 else None,
            keep_encoded=args.keep_encoded,
            crop_out=Path(args.crop_out) if args.crop_out else None,
            crop_time=args.crop_time,
            crop_box=crop_box,
            zoom=args.zoom,
            bitrate=args.bitrate,
            maxrate=args.maxrate,
            bufsize=args.bufsize,
            preset=args.preset,
            samples=args.samples,
            min_ssim=args.min_ssim,
            warn_ssim=args.warn_ssim,
            min_psnr=args.min_psnr,
            min_edge_retention=args.min_edge_retention,
            warn_edge_retention=args.warn_edge_retention,
            allow_repo_path=args.allow_repo_path,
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
        print(_format_human(report))

    if report["verdict"] == "FAIL":
        return 1
    if report["verdict"] == "WARN" and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
