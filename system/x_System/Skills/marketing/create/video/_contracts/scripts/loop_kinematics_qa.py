#!/usr/bin/env python3
"""Determinism, seamless loop-seam, and kinematics QA for 3D, Three.js, and looping web video.

Standalone opt-in QA tool for loop kinematics.
Leaves the existing 2D pure-UI YourCompany final_delivery_gate.py pipeline untouched.

Three check modes (run individually or combined):
  --repeat      Verify same-frame repeatability (exact MD5 / pixel determinism across two renders,
                a seek-away-and-back HTML scene, or a repeatable render command).
  --loop        Verify seamless looping by comparing first vs last frame (or explicit --first/--last
                frames) using FFmpeg SSIM and PSNR plus seam-step motion continuity.
  --kinematics  Verify smooth motion math from a trajectory probe JSON (--probe: velocity jumps,
                jerk spikes, planted contact-point slide drift, and loop wrap continuity) or
                directly from an MP4 (--video: frame-diff and optical-flow speed spikes or
                dropped frames outside declared --hits timestamps).

Usage examples:
  loop_kinematics_qa.py --repeat --a render1.mp4 --b render2.mp4 --at 1.5
  loop_kinematics_qa.py --repeat --render-cmd "python3 render_frame.py --t {t} --out {out}" --at 2.0 --away 0.5
  loop_kinematics_qa.py --repeat --html scene/index.html --at 1.0 --away 2.5
  loop_kinematics_qa.py --loop --video hero_loop.mp4 --min-ssim 0.99
  loop_kinematics_qa.py --loop --first frame_0.png --last frame_end.png --min-ssim 0.999
  loop_kinematics_qa.py --kinematics --probe probe.json
  loop_kinematics_qa.py --loop --kinematics --video hero_loop.mp4 --probe probe.json --json

Exit codes:
  0  PASS
  1  FAIL (one or more checks failed)
  2  USAGE / TOOL ERROR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}

SSIM_RE = re.compile(
    r"SSIM\s+[YR]:([0-9.]+).*?[UG]:([0-9.]+).*?[VB]:([0-9.]+).*?All:([0-9.]+)"
)
PSNR_RE = re.compile(
    r"PSNR\s+[yr]:(inf|[0-9.]+)\s+[ug]:(inf|[0-9.]+)\s+[vb]:(inf|[0-9.]+)\s+"
    r"average:(inf|[0-9.]+)\s+min:(inf|[0-9.]+)\s+max:(inf|[0-9.]+)"
)


def _is_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTS


def _safe_float(val: str) -> float:
    return float("inf") if val.lower() == "inf" else float(val)


def _json_num(val: float | None) -> float | None:
    if val is None or math.isnan(val) or math.isinf(val):
        return None
    return round(float(val), 6)


def ffprobe_video(path: str | Path) -> dict[str, Any]:
    """Probe video geometry, fps, duration, and exact frame count."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-count_frames",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,nb_read_frames,nb_frames:format=duration",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = data.get("streams") or []
    if not streams:
        raise RuntimeError(f"No video stream found in {path}")
    s = streams[0]
    num, _, den = (s.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    nb_raw = s.get("nb_read_frames") or s.get("nb_frames")
    nb_frames = int(nb_raw) if nb_raw and str(nb_raw).isdigit() else 0
    dur = float((data.get("format") or {}).get("duration") or 0.0)
    if nb_frames == 0 and dur > 0 and fps > 0:
        nb_frames = max(1, int(round(dur * fps)))
    return {
        "width": int(s["width"]),
        "height": int(s["height"]),
        "fps": fps,
        "nb_frames": nb_frames,
        "duration_s": dur,
    }


def extract_frame_png(
    src: str | Path,
    out_png: str | Path,
    *,
    at_s: float | None = None,
    frame_index: int | None = None,
    fast_seek: bool = False,
) -> Path:
    """Extract a single lossless PNG frame from an image or video."""
    src_p = Path(src)
    out_p = Path(out_png)
    if not src_p.exists():
        raise FileNotFoundError(f"Input file not found: {src_p}")
    if _is_image(src_p):
        with Image.open(src_p) as im:
            im.convert("RGB").save(out_p, format="PNG")
        return out_p

    cmd = ["ffmpeg", "-v", "error", "-y"]
    if frame_index is not None:
        cmd += [
            "-i",
            str(src_p),
            "-vf",
            f"select=eq(n\\,{frame_index})",
            "-fps_mode",
            "passthrough",
            "-frames:v",
            "1",
            "-pix_fmt",
            "rgb24",
            str(out_p),
        ]
    else:
        t = max(0.0, float(at_s or 0.0))
        if fast_seek:
            cmd += ["-ss", f"{t:.6f}", "-i", str(src_p)]
        else:
            cmd += ["-i", str(src_p), "-ss", f"{t:.6f}"]
        cmd += ["-vframes", "1", "-pix_fmt", "rgb24", str(out_p)]

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_p.exists() or out_p.stat().st_size == 0:
        raise RuntimeError(
            f"Failed to extract frame from {src_p} "
            f"(frame_index={frame_index}, at_s={at_s}): {proc.stderr.strip()}"
        )
    return out_p


def load_rgb_array(png_path: str | Path) -> np.ndarray:
    with Image.open(png_path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.uint8)


def frame_md5_and_diff(
    png_a: str | Path, png_b: str | Path
) -> dict[str, Any]:
    """Compare two PNG frames by exact raw RGB24 MD5 and pixel-level diffs."""
    arr_a = load_rgb_array(png_a)
    arr_b = load_rgb_array(png_b)
    md5_a = hashlib.md5(arr_a.tobytes()).hexdigest()
    md5_b = hashlib.md5(arr_b.tobytes()).hexdigest()
    if arr_a.shape != arr_b.shape:
        return {
            "shape_a": list(arr_a.shape),
            "shape_b": list(arr_b.shape),
            "shape_match": False,
            "md5_a": md5_a,
            "md5_b": md5_b,
            "exact_match": False,
            "max_abs_diff": 255,
            "mean_abs_diff": 255.0,
            "diff_pixel_pct": 100.0,
        }
    diff = np.abs(arr_a.astype(np.int16) - arr_b.astype(np.int16))
    max_diff = int(diff.max()) if diff.size else 0
    mean_diff = float(diff.mean()) if diff.size else 0.0
    changed_pixels = np.any(diff > 0, axis=2)
    diff_pct = float(changed_pixels.mean() * 100.0) if changed_pixels.size else 0.0
    return {
        "shape_a": list(arr_a.shape),
        "shape_b": list(arr_b.shape),
        "shape_match": True,
        "md5_a": md5_a,
        "md5_b": md5_b,
        "exact_match": md5_a == md5_b and max_diff == 0,
        "max_abs_diff": max_diff,
        "mean_abs_diff": round(mean_diff, 6),
        "diff_pixel_pct": round(diff_pct, 6),
    }


def ffmpeg_ssim_psnr(path_a: str | Path, path_b: str | Path) -> dict[str, Any]:
    """Compute FFmpeg SSIM and PSNR between two aligned frames or videos."""
    ssim_proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(path_a),
            "-i",
            str(path_b),
            "-lavfi",
            "[0:v][1:v]ssim",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    if ssim_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg SSIM failed: {ssim_proc.stderr.strip()}")
    sm = SSIM_RE.search(ssim_proc.stderr)
    if not sm:
        raise RuntimeError(f"Could not parse FFmpeg SSIM output:\n{ssim_proc.stderr[-600:]}")

    psnr_proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(path_a),
            "-i",
            str(path_b),
            "-lavfi",
            "[0:v][1:v]psnr",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    if psnr_proc.returncode != 0:
        raise RuntimeError(f"FFmpeg PSNR failed: {psnr_proc.stderr.strip()}")
    pm = PSNR_RE.search(psnr_proc.stderr)
    if not pm:
        raise RuntimeError(f"Could not parse FFmpeg PSNR output:\n{psnr_proc.stderr[-600:]}")

    psnr_avg = _safe_float(pm.group(4))
    psnr_min = _safe_float(pm.group(5))
    return {
        "ssim_y": round(float(sm.group(1)), 6),
        "ssim_u": round(float(sm.group(2)), 6),
        "ssim_v": round(float(sm.group(3)), 6),
        "ssim_all": round(float(sm.group(4)), 6),
        "psnr_avg": _json_num(psnr_avg),
        "psnr_min": _json_num(psnr_min),
        "psnr_is_inf": math.isinf(psnr_avg),
    }


def _capture_html_repeat(
    html_src: str,
    at_s: float,
    away_s: float,
    out_a: Path,
    out_b: Path,
    viewport: tuple[int, int] = (1280, 720),
) -> None:
    """Capture same timestamp before and after seeking away in a browser scene."""
    from playwright.sync_api import sync_playwright

    url = html_src
    if not (url.startswith("http://") or url.startswith("https://") or url.startswith("file://")):
        url = Path(html_src).resolve().as_uri()

    seek_js = """async (t) => {
        if (window.studio && typeof window.studio.seek === 'function') {
            await window.studio.seek(t);
            return 'studio';
        }
        if (Array.isArray(window.__timelines) && window.__timelines.length) {
            for (const tl of window.__timelines) {
                if (typeof tl.pause === 'function') tl.pause(t, false);
                else if (typeof tl.time === 'function') tl.time(t);
            }
            return 'timelines';
        }
        throw new Error('Scene exposes neither window.studio.seek(t) nor window.__timelines');
    }"""

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]})
            page.goto(url, wait_until="load", timeout=30000)
            page.evaluate(
                """async () => {
                    if (window.studio && window.studio.ready) {
                        await window.studio.ready;
                    }
                }"""
            )
            page.evaluate(seek_js, at_s)
            page.wait_for_timeout(50)
            page.screenshot(path=str(out_a), type="png")

            page.evaluate(seek_js, away_s)
            page.wait_for_timeout(50)

            page.evaluate(seek_js, at_s)
            page.wait_for_timeout(50)
            page.screenshot(path=str(out_b), type="png")
        finally:
            browser.close()


def check_repeatability(
    *,
    a_path: str | None = None,
    b_path: str | None = None,
    video_path: str | None = None,
    render_cmd: str | None = None,
    html_src: str | None = None,
    at_s: float = 0.0,
    away_s: float | None = None,
    max_pixel_diff: int = 0,
    viewport: tuple[int, int] = (1280, 720),
) -> dict[str, Any]:
    """Run same-frame repeatability / determinism check."""
    with tempfile.TemporaryDirectory(prefix="lkqa_repeat_") as tmp:
        tmp_p = Path(tmp)
        png_a = tmp_p / "repeat_a.png"
        png_b = tmp_p / "repeat_b.png"
        mode = ""
        notes: list[str] = []

        if a_path and b_path:
            mode = "pair"
            extract_frame_png(a_path, png_a, at_s=at_s)
            extract_frame_png(b_path, png_b, at_s=at_s)
        elif render_cmd:
            mode = "render_cmd"
            t_away = away_s if away_s is not None else at_s + 1.0
            for idx, (t_val, dest) in enumerate(
                [(at_s, png_a), (t_away, tmp_p / "away.png"), (at_s, png_b)]
            ):
                formatted = render_cmd.format(t=f"{t_val:.6f}", out=str(dest), run=idx)
                proc = subprocess.run(formatted, shell=True, capture_output=True, text=True)
                if proc.returncode != 0:
                    raise RuntimeError(
                        f"render-cmd failed at step {idx} (t={t_val}): {proc.stderr.strip()}"
                    )
                if idx in (0, 2) and (not dest.exists() or dest.stat().st_size == 0):
                    raise RuntimeError(f"render-cmd did not produce output file: {dest}")
        elif html_src:
            mode = "html_seek"
            t_away = away_s if away_s is not None else at_s + 1.0
            _capture_html_repeat(html_src, at_s, t_away, png_a, png_b, viewport=viewport)
        elif video_path:
            mode = "single_video_reseek"
            extract_frame_png(video_path, png_a, at_s=at_s, fast_seek=False)
            extract_frame_png(video_path, png_b, at_s=at_s, fast_seek=True)
            notes.append(
                "Single MP4 checked via accurate vs fast seek; pass --a and --b (two renders), "
                "--render-cmd, or --html to prove generator determinism."
            )
        else:
            raise ValueError(
                "--repeat requires --a and --b, --render-cmd, --html, or --video"
            )

        diff = frame_md5_and_diff(png_a, png_b)
        passed = bool(diff["shape_match"] and diff["max_abs_diff"] <= max_pixel_diff)
        if max_pixel_diff == 0:
            passed = passed and bool(diff["exact_match"])

        findings: list[str] = []
        if not diff["shape_match"]:
            findings.append(
                f"Frame dimensions differ: {diff['shape_a']} vs {diff['shape_b']}"
            )
        elif not passed:
            findings.append(
                f"Non-deterministic frame at t={at_s:.3f}s: MD5 {diff['md5_a']} != {diff['md5_b']} "
                f"(max_abs_diff={diff['max_abs_diff']}, diff_pixels={diff['diff_pixel_pct']:.3f}%, "
                f"allowed max_pixel_diff={max_pixel_diff})"
            )

        return {
            "check": "repeat",
            "mode": mode,
            "at_s": at_s,
            "max_pixel_diff_allowed": max_pixel_diff,
            "passed": passed,
            "metrics": diff,
            "findings": findings,
            "notes": notes,
        }


def check_loop_seam(
    *,
    video_path: str | None = None,
    first_path: str | None = None,
    last_path: str | None = None,
    min_ssim: float = 0.99,
    min_psnr: float | None = None,
    max_seam_step_ratio: float | None = None,
    loop_end_s: float | None = None,
    strict_ssim: bool = False,
) -> dict[str, Any]:
    """Compare first vs last frame via FFmpeg SSIM and PSNR to verify seamless looping.

    For exported looping MP4s where frame N-1 sits one dt before frame 0 during continuous
    motion (e.g., a spinning 3D turntable), comparing the seam against the clip's own
    adjacent-frame step (frame 0 vs frame 1) prevents false failures while still catching
    jump cuts. Pass strict_ssim=True to require raw SSIM >= min_ssim unconditionally.
    """
    with tempfile.TemporaryDirectory(prefix="lkqa_loop_") as tmp:
        tmp_p = Path(tmp)
        f_first = tmp_p / "first.png"
        f_last = tmp_p / "last.png"
        step_metrics: dict[str, Any] = {}

        if first_path and last_path:
            mode = "explicit_pair"
            extract_frame_png(first_path, f_first)
            extract_frame_png(last_path, f_last)
        elif video_path:
            mode = "video_endpoints"
            info = ffprobe_video(video_path)
            nb = info["nb_frames"]
            if nb < 2:
                raise RuntimeError(f"Video {video_path} has fewer than 2 frames ({nb})")
            extract_frame_png(video_path, f_first, frame_index=0)
            if loop_end_s is not None:
                extract_frame_png(video_path, f_last, at_s=loop_end_s)
            else:
                extract_frame_png(video_path, f_last, frame_index=nb - 1)

            # Adjacent-frame step reference for continuous-motion wrap and seam-jump ratio
            if nb >= 3:
                f_second = tmp_p / "second.png"
                extract_frame_png(video_path, f_second, frame_index=1)
                step_quality = ffmpeg_ssim_psnr(f_first, f_second)
                arr_0 = load_rgb_array(f_first).astype(np.float32)
                arr_1 = load_rgb_array(f_second).astype(np.float32)
                arr_last = load_rgb_array(f_last).astype(np.float32)
                step_mad = float(np.abs(arr_1 - arr_0).mean())
                seam_mad = float(np.abs(arr_last - arr_0).mean())
                step_ratio = seam_mad / max(step_mad, 0.5)
                step_metrics = {
                    "nb_frames": nb,
                    "fps": round(info["fps"], 4),
                    "first_step_ssim": step_quality["ssim_all"],
                    "first_step_mad": round(step_mad, 4),
                    "seam_mad": round(seam_mad, 4),
                    "seam_to_step_ratio": round(step_ratio, 4),
                }
        else:
            raise ValueError("--loop requires --video or both --first and --last")

        quality = ffmpeg_ssim_psnr(f_first, f_last)
        pixel_diff = frame_md5_and_diff(f_first, f_last)

        # In continuous-motion MP4 loops (e.g., constant-speed orbit), frame N-1 is 1 frame
        # behind frame 0, so seam SSIM matches the clip's own 1-frame step SSIM.
        continuous_motion_wrap = False
        if (
            mode == "video_endpoints"
            and not strict_ssim
            and loop_end_s is None
            and "first_step_ssim" in step_metrics
        ):
            step_ssim = step_metrics["first_step_ssim"]
            step_ratio = step_metrics["seam_to_step_ratio"]
            ssim_drop_vs_step = step_ssim - quality["ssim_all"]
            if (
                quality["ssim_all"] >= 0.90
                and ssim_drop_vs_step <= 0.015
                and step_ratio <= 1.6
            ):
                continuous_motion_wrap = True

        findings: list[str] = []
        if not pixel_diff["shape_match"]:
            findings.append(
                f"Loop endpoints have different dimensions: {pixel_diff['shape_a']} vs {pixel_diff['shape_b']}"
            )
        if quality["ssim_all"] < min_ssim and not continuous_motion_wrap:
            findings.append(
                f"Loop seam SSIM {quality['ssim_all']:.6f} is below threshold {min_ssim:.6f} "
                f"(possible jump cut between last and first frame)"
            )
        if min_psnr is not None and not quality["psnr_is_inf"]:
            if quality["psnr_avg"] is not None and quality["psnr_avg"] < min_psnr:
                findings.append(
                    f"Loop seam PSNR {quality['psnr_avg']:.2f} dB is below threshold {min_psnr:.2f} dB"
                )
        if (
            max_seam_step_ratio is not None
            and "seam_to_step_ratio" in step_metrics
            and step_metrics["seam_mad"] > 1.0
            and step_metrics["seam_to_step_ratio"] > max_seam_step_ratio
        ):
            findings.append(
                f"Loop seam pixel delta ({step_metrics['seam_mad']:.2f}) is "
                f"{step_metrics['seam_to_step_ratio']:.2f}x the normal inter-frame step "
                f"(limit {max_seam_step_ratio:.2f}x)"
            )

        return {
            "check": "loop",
            "mode": mode,
            "thresholds": {
                "min_ssim": min_ssim,
                "min_psnr": min_psnr,
                "max_seam_step_ratio": max_seam_step_ratio,
                "strict_ssim": strict_ssim,
            },
            "passed": len(findings) == 0,
            "metrics": {
                **quality,
                "max_abs_diff": pixel_diff["max_abs_diff"],
                "mean_abs_diff": pixel_diff["mean_abs_diff"],
                "strict_0999_met": quality["ssim_all"] >= 0.999,
                "continuous_motion_wrap": continuous_motion_wrap,
                **step_metrics,
            },
            "findings": findings,
        }


def _parse_track_samples(
    raw_samples: list[Any], fps: float
) -> tuple[np.ndarray, np.ndarray]:
    """Normalize a track sample list into (times[N], positions[N, D])."""
    if not raw_samples:
        return np.zeros((0,), dtype=np.float64), np.zeros((0, 3), dtype=np.float64)
    times: list[float] = []
    coords: list[list[float]] = []
    for idx, item in enumerate(raw_samples):
        if isinstance(item, dict):
            t = float(item.get("t", idx / fps))
            if "pos" in item:
                vec = [float(v) for v in item["pos"]]
            else:
                vec = [float(item.get("x", 0.0)), float(item.get("y", 0.0))]
                if "z" in item:
                    vec.append(float(item["z"]))
            times.append(t)
            coords.append(vec)
        elif isinstance(item, (list, tuple)):
            times.append(idx / fps)
            coords.append([float(v) for v in item])
        else:
            raise ValueError(f"Unsupported track sample at index {idx}: {item!r}")
    dims = max(len(c) for c in coords)
    padded = [c + [0.0] * (dims - len(c)) for c in coords]
    return np.asarray(times, dtype=np.float64), np.asarray(padded, dtype=np.float64)


def _in_hit_window(t: float, hits: list[float], tol_s: float) -> bool:
    return any(abs(t - h) <= tol_s for h in hits)


def check_probe_kinematics(
    probe_path: str | Path,
    *,
    speed_jump_ratio: float = 0.25,
    jerk_spike_factor: float = 8.0,
    max_jerk: float | None = None,
    contact_slide_ratio: float = 0.01,
    max_contact_slide: float | None = None,
    check_loop_wrap: bool = False,
) -> dict[str, Any]:
    """Check sampled trajectory JSON for speed jumps, jerk spikes, and sliding contacts."""
    data = json.loads(Path(probe_path).read_text(encoding="utf-8"))
    fps = float(data.get("fps", 30.0))
    if fps <= 0:
        raise ValueError(f"probe fps must be positive, got {fps}")
    hero_size = float(data.get("hero_size", 1.0))
    if hero_size <= 0:
        raise ValueError(f"probe hero_size must be positive, got {hero_size}")
    hits = [float(h) for h in data.get("hits", [])]
    hit_window_frames = int(data.get("hit_window_frames", 2))
    hit_tol_s = (hit_window_frames + 0.5) / fps
    tracks_raw = data.get("tracks") or {}
    if not isinstance(tracks_raw, dict) or not tracks_raw:
        raise ValueError("probe JSON must include a non-empty 'tracks' object")
    contacts_raw = data.get("contacts") or []

    findings: list[dict[str, Any]] = []
    track_reports: dict[str, Any] = {}
    parsed_tracks: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    for name, raw_samples in tracks_raw.items():
        times, pos = _parse_track_samples(raw_samples, fps)
        parsed_tracks[name] = (times, pos)
        n = len(pos)
        if n < 3:
            track_reports[name] = {
                "samples": n,
                "top_speed": 0.0,
                "peak_jerk": 0.0,
                "speed_jumps": [],
                "jerk_spikes": [],
            }
            continue

        dt = np.diff(times)
        dt = np.where(dt > 1e-9, dt, 1.0 / fps)
        vel = np.diff(pos, axis=0) / dt[:, None]  # shape (N-1, D)
        speeds = np.linalg.norm(vel, axis=1)  # shape (N-1,)
        top_speed = float(speeds.max()) if speeds.size else 0.0

        dt_acc = 0.5 * (dt[1:] + dt[:-1])
        acc = np.diff(vel, axis=0) / dt_acc[:, None]  # shape (N-2, D)
        acc_mag = np.linalg.norm(acc, axis=1)

        jerk_mag = np.zeros((0,), dtype=np.float64)
        if len(acc) >= 2:
            dt_jerk = 0.5 * (dt_acc[1:] + dt_acc[:-1])
            jerk = np.diff(acc, axis=0) / dt_jerk[:, None]  # shape (N-3, D)
            jerk_mag = np.linalg.norm(jerk, axis=1)
        peak_jerk = float(jerk_mag.max()) if jerk_mag.size else 0.0

        # 1. Velocity / speed jump detection (outside declared hits)
        speed_jumps: list[dict[str, Any]] = []
        if top_speed > 1e-4:
            dv_vec = np.linalg.norm(np.diff(vel, axis=0), axis=1)
            ds_abs = np.abs(np.diff(speeds))
            jump_mag = np.maximum(dv_vec, ds_abs)
            limit = speed_jump_ratio * top_speed
            for idx, val in enumerate(jump_mag):
                frame_idx = idx + 1  # transition between segment idx and idx+1
                t_val = float(times[frame_idx])
                if val > limit and not _in_hit_window(t_val, hits, hit_tol_s):
                    entry = {
                        "type": "speed_jump",
                        "track": name,
                        "frame": frame_idx,
                        "t_s": round(t_val, 4),
                        "delta_v": round(float(val), 6),
                        "ratio_of_top_speed": round(float(val / top_speed), 4),
                        "limit_ratio": speed_jump_ratio,
                    }
                    speed_jumps.append(entry)
                    findings.append(entry)

        # 2. Jerk discontinuity detection (outside declared hits)
        jerk_spikes: list[dict[str, Any]] = []
        if jerk_mag.size:
            nonzero = jerk_mag[jerk_mag > 1e-6]
            med_jerk = float(np.median(nonzero)) if nonzero.size else 0.0
            scale_floor = 0.15 * top_speed * fps * fps
            for idx, jv in enumerate(jerk_mag):
                frame_idx = idx + 2
                t_val = float(times[frame_idx])
                if _in_hit_window(t_val, hits, hit_tol_s):
                    continue
                hit_abs = max_jerk is not None and jv > max_jerk
                hit_rel = (
                    jerk_mag.size >= 5
                    and med_jerk > 1e-6
                    and jv > jerk_spike_factor * med_jerk
                    and jv > scale_floor
                )
                if hit_abs or hit_rel:
                    entry = {
                        "type": "jerk_spike",
                        "track": name,
                        "frame": frame_idx,
                        "t_s": round(t_val, 4),
                        "jerk": round(float(jv), 4),
                        "median_jerk": round(med_jerk, 4),
                        "factor": round(float(jv / med_jerk), 3) if med_jerk > 1e-6 else None,
                    }
                    jerk_spikes.append(entry)
                    findings.append(entry)

        # 3. Optional loop wrap continuity (position + velocity)
        loop_wrap: dict[str, Any] | None = None
        if check_loop_wrap and top_speed > 1e-4:
            dt_end = float(dt[-1])
            gap_direct = float(np.linalg.norm(pos[-1] - pos[0]))
            gap_extrap = float(np.linalg.norm((pos[-1] + vel[-1] * dt_end) - pos[0]))
            pos_gap = min(gap_direct, gap_extrap)
            vel_gap = float(np.linalg.norm(vel[-1] - vel[0]))
            pos_tol = max(contact_slide_ratio * hero_size * 2.0, 1e-4)
            vel_tol = speed_jump_ratio * top_speed
            loop_wrap = {
                "pos_gap": round(pos_gap, 6),
                "pos_tol": round(pos_tol, 6),
                "vel_gap": round(vel_gap, 6),
                "vel_tol": round(vel_tol, 6),
            }
            if pos_gap > pos_tol:
                findings.append(
                    {
                        "type": "loop_position_jump",
                        "track": name,
                        "pos_gap": round(pos_gap, 6),
                        "limit": round(pos_tol, 6),
                    }
                )
            if vel_gap > vel_tol:
                findings.append(
                    {
                        "type": "loop_velocity_jump",
                        "track": name,
                        "vel_gap": round(vel_gap, 6),
                        "limit": round(vel_tol, 6),
                    }
                )

        track_reports[name] = {
            "samples": n,
            "top_speed": round(top_speed, 6),
            "peak_accel": round(float(acc_mag.max()) if acc_mag.size else 0.0, 6),
            "peak_jerk": round(peak_jerk, 6),
            "speed_jumps": speed_jumps,
            "jerk_spikes": jerk_spikes,
            **({"loop_wrap": loop_wrap} if loop_wrap is not None else {}),
        }

    # 4. Contact-point slide check
    slide_limit = (
        float(max_contact_slide)
        if max_contact_slide is not None
        else contact_slide_ratio * hero_size
    )
    contact_reports: list[dict[str, Any]] = []
    for c_idx, c in enumerate(contacts_raw):
        track_name = c.get("track")
        if track_name not in parsed_tracks:
            raise ValueError(f"Contact #{c_idx} references unknown track {track_name!r}")
        times, pos = parsed_tracks[track_name]
        n = len(pos)
        if "start_frame" in c and "end_frame" in c:
            sf = max(0, int(c["start_frame"]))
            ef = min(n - 1, int(c["end_frame"]))
        elif "start_t" in c and "end_t" in c:
            sf = int(np.searchsorted(times, float(c["start_t"]), side="left"))
            ef = int(np.searchsorted(times, float(c["end_t"]), side="right")) - 1
            sf = max(0, min(n - 1, sf))
            ef = max(sf, min(n - 1, ef))
        else:
            raise ValueError(
                f"Contact #{c_idx} must specify start_frame/end_frame or start_t/end_t"
            )
        seg = pos[sf : ef + 1]
        if len(seg) < 2:
            continue
        anchor = seg[0]
        dists = np.linalg.norm(seg - anchor, axis=1)
        worst_rel = int(np.argmax(dists))
        max_drift = float(dists[worst_rel])
        arc_len = float(np.linalg.norm(np.diff(seg, axis=0), axis=1).sum())
        drift_pct_hero = (max_drift / hero_size) * 100.0
        slid = max_drift > slide_limit or arc_len > (slide_limit * 2.0)
        rep = {
            "track": track_name,
            "label": c.get("label", f"contact_{c_idx}"),
            "start_frame": sf,
            "end_frame": ef,
            "worst_frame": sf + worst_rel,
            "max_drift": round(max_drift, 6),
            "arc_length": round(arc_len, 6),
            "drift_pct_hero": round(drift_pct_hero, 4),
            "limit": round(slide_limit, 6),
            "passed": not slid,
        }
        contact_reports.append(rep)
        if slid:
            findings.append({"type": "contact_slide", **rep})

    return {
        "check": "kinematics",
        "mode": "probe_json",
        "fps": fps,
        "hero_size": hero_size,
        "hits": hits,
        "thresholds": {
            "speed_jump_ratio": speed_jump_ratio,
            "jerk_spike_factor": jerk_spike_factor,
            "max_jerk": max_jerk,
            "contact_slide_limit": round(slide_limit, 6),
        },
        "passed": len(findings) == 0,
        "tracks": track_reports,
        "contacts": contact_reports,
        "findings": findings,
    }


def check_video_kinematics(
    video_path: str | Path,
    *,
    hits: list[float] | None = None,
    spike_factor: float = 4.0,
    min_mad_jump: float = 4.0,
    min_flow_px: float = 2.5,
    max_width: int = 320,
    sample_fps: float | None = None,
) -> dict[str, Any]:
    """Detect velocity pops, sudden frame jumps, and dropped frames directly on an MP4."""
    info = ffprobe_video(video_path)
    fps = float(sample_fps or info["fps"])
    w = min(info["width"], max_width)
    h = max(2, int(round(info["height"] * (w / float(info["width"])))) // 2 * 2)
    w = max(2, (w // 2) * 2)

    vf = f"scale={w}:{h}:flags=area,format=gray"
    if sample_fps:
        vf = f"fps={sample_fps:g}," + vf

    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w)
    n = len(frames)
    if n < 4:
        raise RuntimeError(f"Need at least 4 frames for video kinematics check, got {n}")

    hit_list = list(hits or [])
    hit_tol_s = 2.5 / fps

    mads = np.abs(
        frames[1:].astype(np.float32) - frames[:-1].astype(np.float32)
    ).mean(axis=(1, 2))

    # Use OpenCV Farneback optical flow when installed for true pixel velocity
    flow_speeds: list[float] | None = None
    try:
        import cv2  # type: ignore

        flow_speeds = []
        for i in range(n - 1):
            flow = cv2.calcOpticalFlowFarneback(
                frames[i], frames[i + 1], None, 0.5, 2, 11, 2, 5, 1.1, 0
            )
            mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
            # 90th percentile tracks moving hero objects even on static backgrounds
            flow_speeds.append(float(np.percentile(mag, 90)))
    except Exception:
        flow_speeds = None

    findings: list[dict[str, Any]] = []
    win = 5
    for i in range(len(mads)):
        t_val = (i + 1) / fps
        if _in_hit_window(t_val, hit_list, hit_tol_s):
            continue

        lo = max(0, i - win)
        hi = min(len(mads), i + win + 1)
        neighbors = [float(mads[k]) for k in range(lo, hi) if k != i]
        med_mad = float(np.median(neighbors)) if neighbors else 0.0
        jump_delta = abs(float(mads[i]) - med_mad)
        ratio = float(mads[i]) / max(med_mad, 0.5)

        if ratio > spike_factor and jump_delta >= min_mad_jump:
            findings.append(
                {
                    "type": "frame_diff_spike",
                    "frame": i + 1,
                    "t_s": round(t_val, 4),
                    "mad": round(float(mads[i]), 4),
                    "local_median_mad": round(med_mad, 4),
                    "ratio": round(ratio, 3),
                }
            )
            continue

        # Frozen / dropped frame in the middle of continuous motion
        if (
            0 < i < len(mads) - 1
            and float(mads[i]) < 0.05
            and float(mads[i - 1]) > 0.5
            and float(mads[i + 1]) > 0.5
        ):
            findings.append(
                {
                    "type": "dropped_or_frozen_frame",
                    "frame": i + 1,
                    "t_s": round(t_val, 4),
                    "mad": round(float(mads[i]), 4),
                    "prev_mad": round(float(mads[i - 1]), 4),
                    "next_mad": round(float(mads[i + 1]), 4),
                }
            )
            continue

        if flow_speeds is not None:
            f_neighbors = [flow_speeds[k] for k in range(lo, hi) if k != i]
            med_flow = float(np.median(f_neighbors)) if f_neighbors else 0.0
            f_ratio = flow_speeds[i] / max(med_flow, 0.4)
            if f_ratio > spike_factor and flow_speeds[i] >= min_flow_px:
                findings.append(
                    {
                        "type": "optical_flow_spike",
                        "frame": i + 1,
                        "t_s": round(t_val, 4),
                        "flow_p90_px": round(flow_speeds[i], 4),
                        "local_median_px": round(med_flow, 4),
                        "ratio": round(f_ratio, 3),
                    }
                )

    return {
        "check": "kinematics",
        "mode": "video_motion",
        "fps": round(fps, 4),
        "frames_analyzed": n,
        "optical_flow_enabled": flow_speeds is not None,
        "hits": hit_list,
        "thresholds": {
            "spike_factor": spike_factor,
            "min_mad_jump": min_mad_jump,
            "min_flow_px": min_flow_px,
        },
        "metrics": {
            "max_mad": round(float(mads.max()), 4),
            "median_mad": round(float(np.median(mads)), 4),
            "max_flow_p90_px": round(max(flow_speeds), 4) if flow_speeds else None,
        },
        "passed": len(findings) == 0,
        "findings": findings,
    }


def _parse_viewport(spec: str) -> tuple[int, int]:
    w_s, _, h_s = spec.lower().partition("x")
    return int(w_s), int(h_s)


def _format_human(report: dict[str, Any]) -> str:
    status = "PASS" if report["passed"] else "FAIL"
    lines = [f"loop_kinematics_qa: {status}"]
    for res in report["results"]:
        chk = res["check"]
        st = "PASS" if res["passed"] else "FAIL"
        lines.append(f"  [{st}] {chk} ({res.get('mode', 'default')})")
        if chk == "repeat":
            m = res["metrics"]
            lines.append(
                f"         at={res['at_s']:.3f}s md5_a={m['md5_a']} md5_b={m['md5_b']} "
                f"max_diff={m['max_abs_diff']} diff_px={m['diff_pixel_pct']:.3f}%"
            )
        elif chk == "loop":
            m = res["metrics"]
            psnr_str = "inf dB" if m["psnr_is_inf"] else f"{m['psnr_avg']:.2f} dB"
            lines.append(
                f"         SSIM={m['ssim_all']:.6f} (min {res['thresholds']['min_ssim']}) "
                f"PSNR={psnr_str} max_diff={m['max_abs_diff']}"
            )
        elif chk == "kinematics":
            if res["mode"] == "probe_json":
                lines.append(
                    f"         tracks={len(res['tracks'])} contacts={len(res['contacts'])} "
                    f"findings={len(res['findings'])}"
                )
            else:
                m = res["metrics"]
                lines.append(
                    f"         frames={res['frames_analyzed']} max_mad={m['max_mad']} "
                    f"flow={res['optical_flow_enabled']} findings={len(res['findings'])}"
                )
        for f in res.get("findings", []):
            lines.append(f"         - {f}")
        for n in res.get("notes", []):
            lines.append(f"         note: {n}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Determinism, seamless loop-seam, and kinematics QA for 3D and looping animations."
    )
    p.add_argument("--repeat", action="store_true", help="Run same-frame repeatability check")
    p.add_argument("--loop", action="store_true", help="Run seamless loop-seam SSIM/PSNR check")
    p.add_argument("--kinematics", action="store_true", help="Run kinematics / contact-slide check")

    # Shared / repeat inputs
    p.add_argument("--video", help="Primary video MP4/MOV path")
    p.add_argument("--a", help="First render (MP4 or PNG) for --repeat")
    p.add_argument("--b", help="Second render (MP4 or PNG) for --repeat")
    p.add_argument(
        "--render-cmd",
        help="Repeatable frame command with {t} and {out} placeholders for --repeat",
    )
    p.add_argument("--html", help="HTML file or URL exposing window.studio.seek(t) for --repeat")
    p.add_argument("--viewport", default="1280x720", help="Viewport WxH for --html (default 1280x720)")
    p.add_argument("--at", type=float, default=0.0, help="Timestamp in seconds for --repeat")
    p.add_argument("--away", type=float, default=None, help="Seek-away timestamp for --repeat")
    p.add_argument(
        "--max-pixel-diff",
        type=int,
        default=0,
        help="Allowed max RGB channel delta for --repeat (default 0 = exact MD5 match)",
    )

    # Loop inputs and thresholds
    p.add_argument("--first", help="Explicit first-frame PNG for --loop")
    p.add_argument("--last", help="Explicit last-frame PNG for --loop")
    p.add_argument("--loop-end", type=float, default=None, help="Explicit loop-end timestamp in seconds")
    p.add_argument("--min-ssim", type=float, default=0.99, help="Minimum SSIM for --loop (default 0.99)")
    p.add_argument("--min-psnr", type=float, default=None, help="Optional minimum PSNR dB for --loop")
    p.add_argument(
        "--max-seam-step-ratio",
        type=float,
        default=None,
        help="Optional max seam MAD / adjacent-frame step MAD ratio for --loop",
    )
    p.add_argument(
        "--strict-ssim",
        action="store_true",
        help="Require raw endpoint SSIM >= --min-ssim without continuous-motion wrap allowance",
    )

    # Kinematics inputs and thresholds
    p.add_argument("--probe", help="Trajectory/contact probe JSON path for --kinematics")
    p.add_argument(
        "--hits",
        default="",
        help="Comma-separated intentional hit timestamps in seconds (e.g. 0.5,1.25) for MP4 --kinematics",
    )
    p.add_argument(
        "--speed-jump-ratio",
        type=float,
        default=0.25,
        help="Max single-frame velocity delta / top speed outside hits (default 0.25)",
    )
    p.add_argument(
        "--jerk-spike-factor",
        type=float,
        default=8.0,
        help="Flag jerk > factor * median nonzero jerk outside hits (default 8.0)",
    )
    p.add_argument("--max-jerk", type=float, default=None, help="Optional absolute peak jerk ceiling")
    p.add_argument(
        "--contact-slide-ratio",
        type=float,
        default=0.01,
        help="Max planted contact drift as fraction of hero_size (default 0.01 = 1%%)",
    )
    p.add_argument(
        "--max-contact-slide",
        type=float,
        default=None,
        help="Optional absolute contact slide ceiling in world units",
    )
    p.add_argument(
        "--spike-factor",
        type=float,
        default=4.0,
        help="Frame-diff / optical-flow spike multiplier for MP4 --kinematics (default 4.0)",
    )
    p.add_argument("--sample-fps", type=float, default=None, help="Optional decode fps for MP4 --kinematics")

    # Output
    p.add_argument("--json", action="store_true", help="Print full JSON report to stdout")
    p.add_argument("--json-out", help="Write JSON report to path")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not (args.repeat or args.loop or args.kinematics):
        parser.error("Select at least one check mode: --repeat, --loop, or --kinematics")

    results: list[dict[str, Any]] = []
    try:
        if args.repeat:
            results.append(
                check_repeatability(
                    a_path=args.a,
                    b_path=args.b,
                    video_path=args.video,
                    render_cmd=args.render_cmd,
                    html_src=args.html,
                    at_s=args.at,
                    away_s=args.away,
                    max_pixel_diff=args.max_pixel_diff,
                    viewport=_parse_viewport(args.viewport),
                )
            )
        if args.loop:
            results.append(
                check_loop_seam(
                    video_path=args.video,
                    first_path=args.first,
                    last_path=args.last,
                    min_ssim=args.min_ssim,
                    min_psnr=args.min_psnr,
                    max_seam_step_ratio=args.max_seam_step_ratio,
                    loop_end_s=args.loop_end,
                    strict_ssim=args.strict_ssim,
                )
            )
        if args.kinematics:
            if args.probe:
                results.append(
                    check_probe_kinematics(
                        args.probe,
                        speed_jump_ratio=args.speed_jump_ratio,
                        jerk_spike_factor=args.jerk_spike_factor,
                        max_jerk=args.max_jerk,
                        contact_slide_ratio=args.contact_slide_ratio,
                        max_contact_slide=args.max_contact_slide,
                        check_loop_wrap=args.loop,
                    )
                )
            elif args.video:
                hit_vals = [
                    float(tok.strip())
                    for tok in args.hits.split(",")
                    if tok.strip()
                ]
                results.append(
                    check_video_kinematics(
                        args.video,
                        hits=hit_vals,
                        spike_factor=args.spike_factor,
                        sample_fps=args.sample_fps,
                    )
                )
            else:
                raise ValueError("--kinematics requires --probe <probe.json> or --video <clip.mp4>")
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    passed = all(r["passed"] for r in results)
    report = {"passed": passed, "results": results}

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        print(_format_human(report))

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
