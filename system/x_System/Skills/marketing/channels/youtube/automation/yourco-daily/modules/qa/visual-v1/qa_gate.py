#!/usr/bin/env python3
"""YourCompany daily video QA gate (visual-v1).

PURPOSE
  A required, FAIL-CLOSED pre-publish check for every generated YourCompany video. It exists
  because two feature videos shipped with visible defects (a headline rendered on top
  of a diagram so the text was unreadable, and an approval flow-line struck straight
  through the APPROVED badge while the result card was clipped at the frame edge).
  The gate samples frames across the timeline and tries to catch that class of defect
  BEFORE the video is saved to Drive / sent for approval.

CONTRACT
  in:  --video <mp4>  --out-dir <dir for sampled frames + report>
       [--samples N] [--manifest <layout manifest json>] [--strict]
  out: writes <out-dir>/qa_report.json and sampled frames; exits 0 on PASS, non-zero
       on FAIL. Prints a JSON summary to stdout. The runner MUST treat non-zero as a
       hard block on Drive-save / approval-post.

WHAT THIS CATCHES AUTOMATICALLY (reliable, pixel-driven, no manifest needed)
  1. EDGE_CLIP / TITLE_SAFE: the bounding box of all non-background (inked) content on
     a frame must stay inside the title-safe inset (default 4 percent). If inked
     content touches or crosses the outer margin, an element is clipped or jammed
     against the frame edge. This is exactly the "card jammed against the right edge,
     partly clipped" defect, and it is robust because it only needs the page
     background color (which the YourCompany theme fixes at snow #F9FAFB / white #FFFFFF).
  2. BLANK_FRAME: a sampled frame that is essentially all background (no inked
     content) in the middle of the timeline is flagged (dropped/!rendered scene).

WHAT THIS CATCHES AS A VISUAL-REVIEW SIGNAL (heuristic, NOT a hard pass on its own)
  3. STROKE_THROUGH_TEXT: a thin, strongly-saturated horizontal or vertical run
     (a connector / rule / flow-line in a brand accent color) that passes through a
     cluster of dark text pixels. Pixel heuristics cannot perfectly separate "line
     through unrelated text" (a defect) from "underline / strike that is part of the
     design" (intended, e.g. the Approvals hook strikes through the word "waiting").
     So this is reported as a WARNING that routes the frame to the visual spot-check,
     not an automatic FAIL, UNLESS a manifest is supplied (see below).

WHAT A MANIFEST UPGRADES TO A HARD, EXACT CHECK (optional, fully reliable when present)
  If --manifest points at a layout manifest for this composition (see
  qa/manifests/README.md), the gate ALSO runs exact geometry asserts off the declared
  element boxes per scene window: every declared text/card box must sit inside the
  title-safe inset, and no declared text box may intersect another labeled element box
  that is not its declared parent, and no declared connector segment may cross a
  declared text box. Manifest checks are deterministic and are HARD FAILs. Compositions
  without a manifest fall back to the pixel layer above (honest: lower coverage).

HONESTY NOTE
  The pixel layer reliably catches clipping/edge defects and blank frames. It does NOT
  reliably catch text-on-text overlap in the frame interior (two readable elements
  colliding away from the edge) without a manifest, because from pixels alone a dense
  text+diagram cluster is hard to distinguish from a legitimately dense-but-clean
  layout. That is why every QA run ALSO emits a contact sheet of sampled frames for a
  human / vision-model spot-check, and the runner's gate requires that spot-check to be
  acknowledged (see yourco_video_daily.py: --qa-visual-ack) before publish. Fail-closed.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image


# YourCompany theme page backgrounds. Any pixel within tolerance of these is "background".
BG_COLORS = [
    (0xF9, 0xFA, 0xFB),  # snow
    (0xFF, 0xFF, 0xFF),  # white
    (0xF3, 0xF4, 0xF6),  # ash (section bg)
]
BG_TOL = 10            # per-channel tolerance for "is background"
GRID_TOL = 26          # the faint grid lines are within ~this of bg; ignore them
TITLE_SAFE = 0.040     # 4 percent inset; inked content must stay inside this
DARK_TEXT_MAX = 90     # max channel value to count a pixel as "dark text-like"
SAT_MIN = 70           # min (max-min) channel spread to count a pixel as "saturated accent"


def probe_duration(video: Path) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(video)],
        capture_output=True, text=True,
    )
    try:
        return float(p.stdout.strip())
    except ValueError:
        return 0.0


def extract_frame(video: Path, t: float, out: Path) -> bool:
    p = subprocess.run(
        ["ffmpeg", "-nostats", "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(out)],
        capture_output=True, text=True,
    )
    return p.returncode == 0 and out.exists() and out.stat().st_size > 0


# Transition handling: evenly spaced samples previously landed mid-wipe in a vertical
# render, where the wipe shape itself touches the frame edge and reads as an edge clip. Scene
# changes are judged by transition_qa.py and flicker_qa.py; this gate judges SETTLED frames. So the timeline is scanned
# for transition windows (large frame-to-frame change), and every sample inside one moves to the nearest settled
# frame, plus one sample at the midpoint of every settled scene. A sample with no settled frame within 1.5 s is
# recorded as skipped (never silently passed). The window list goes in the report.
MOTION_FPS = 10
MOTION_PIX_DIFF = 24      # per-pixel luma change that counts as "changed"
MOTION_FRAC = 0.12        # fraction of changed pixels between two frames that marks a transition
MOTION_PAD = 0.12         # seconds added on each side of a transition window


def transition_windows(video: Path, dur: float):
    w, h = 96, 96
    p = subprocess.run(["ffmpeg", "-nostats", "-hide_banner", "-loglevel", "error", "-i", str(video),
                        "-vf", f"fps={MOTION_FPS},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    fr = np.frombuffer(p.stdout, dtype=np.uint8)
    n = fr.size // (w * h)
    if n < 2:
        return []
    fr = fr[: n * w * h].reshape(n, h, w).astype(np.int16)
    frac = (np.abs(np.diff(fr, axis=0)) > MOTION_PIX_DIFF).mean(axis=(1, 2))
    wins, cur = [], None
    for i, f in enumerate(frac):
        t0, t1 = i / MOTION_FPS, (i + 1) / MOTION_FPS
        if f >= MOTION_FRAC:
            cur = [t0, t1] if cur is None else [cur[0], t1]
        elif cur is not None:
            wins.append(cur); cur = None
    if cur is not None:
        wins.append(cur)
    return [[max(0.0, a - MOTION_PAD), min(dur, b + MOTION_PAD)] for a, b in wins]


def settled_times(times, wins, dur):
    """Move samples out of transition windows; add one sample per settled scene midpoint."""
    def inside(t):
        return any(a <= t <= b for a, b in wins)
    out, moved, skipped = [], [], []
    for t in times:
        if not inside(t):
            out.append(t); continue
        best = None
        for k in range(1, 16):
            for c in (t - 0.1 * k, t + 0.1 * k):
                if 0.4 <= c <= dur - 0.4 and not inside(c):
                    best = round(c, 3); break
            if best is not None:
                break
        if best is None:
            skipped.append(t)
        else:
            out.append(best); moved.append([t, best])
    edges = [0.4] + [x for w in wins for x in w] + [dur - 0.4]
    for a, b in zip(edges[0::2], edges[1::2]):
        if b - a >= 0.6:
            out.append(round((a + b) / 2, 3))
    return sorted(set(out)), moved, skipped


def inked_mask(arr: np.ndarray) -> np.ndarray:
    """Boolean mask of 'inked' (non-background, non-grid) pixels.

    A pixel is background if it is within BG_TOL of any theme background color, or
    within GRID_TOL of snow/white (faint grid). Everything else is inked content:
    text, cards, accent strokes, logos.
    """
    h, w, _ = arr.shape
    a = arr[:, :, :3].astype(np.int16)
    is_bg = np.zeros((h, w), dtype=bool)
    for (r, g, b) in BG_COLORS:
        near = (np.abs(a[:, :, 0] - r) <= BG_TOL) & \
               (np.abs(a[:, :, 1] - g) <= BG_TOL) & \
               (np.abs(a[:, :, 2] - b) <= BG_TOL)
        is_bg |= near
    # also treat faint near-white grid pixels as background
    near_white = (a[:, :, 0] >= 255 - GRID_TOL) & \
                 (a[:, :, 1] >= 255 - GRID_TOL) & \
                 (a[:, :, 2] >= 255 - GRID_TOL)
    is_bg |= near_white
    return ~is_bg


def content_bbox(mask: np.ndarray, min_run: int = 6):
    """Bounding box of inked content, ignoring isolated speckle.

    Collapses to row/col profiles and keeps rows/cols whose inked-pixel count clears
    a small threshold, so a few stray antialiased pixels do not blow up the bbox.
    Returns (x0, y0, x1, y1) in pixels, or None if effectively empty.
    """
    h, w = mask.shape
    col_counts = mask.sum(axis=0)
    row_counts = mask.sum(axis=1)
    cols = np.where(col_counts >= min_run)[0]
    rows = np.where(row_counts >= min_run)[0]
    if cols.size == 0 or rows.size == 0:
        return None
    return int(cols[0]), int(rows[0]), int(cols[-1]), int(rows[-1])


def edge_strip_is_bg_bleed(arr: np.ndarray, side: str, depth: int = 12,
                           strong: int = 60, max_strong_frac: float = 0.005) -> bool:
    """True if the outer edge strip is a faint full-bleed page background, not a clip.

    A full-bleed page background reaching the frame edge (a flat fill or the soft
    lavender/blue gradient wash) stays CLOSE to a theme background color: every edge
    pixel is only a faint tint off snow/white/ash. A discrete element clipped at the
    edge (a card border, text glyphs, a colored badge) contains pixels FAR from any
    background color. So the test is color contrast, not just smoothness: if almost no
    pixel in the edge strip is strongly off-background, the edge is an intended
    background bleed (allowed); if a real cluster of strongly-off-background pixels
    touches the edge, an element is clipped there (a real defect). Chebyshev distance
    (max abs channel diff) to the nearest theme background color is used.
    """
    a = arr[:, :, :3].astype(np.int16)
    h, w, _ = a.shape
    depth = max(2, min(depth, h // 2, w // 2))
    if side == "top":
        strip = a[0:depth, :, :]
    elif side == "bottom":
        strip = a[h - depth:h, :, :]
    elif side == "left":
        strip = a[:, 0:depth, :]
    else:  # right
        strip = a[:, w - depth:w, :]
    dist = None
    for (r, g, b) in BG_COLORS:
        d = np.maximum.reduce([
            np.abs(strip[:, :, 0] - r),
            np.abs(strip[:, :, 1] - g),
            np.abs(strip[:, :, 2] - b),
        ])
        dist = d if dist is None else np.minimum(dist, d)
    if dist is None or dist.size == 0:
        return True
    return float((dist >= strong).mean()) < max_strong_frac


def check_frame_fill(arr: np.ndarray, mask: np.ndarray) -> dict:
    """FAIL if the composition is boxed inside an inset window (floating margin).

    Catches the inset-window layout defect: the app UI floating inside
    a bordered window with a uniform snow margin all around it, so the background did
    NOT stretch to the frame edges and the UI looked squished inside the frame. The
    signature of that inset-window look is three things at once:
      1. a uniform-width background margin on ALL FOUR sides (a symmetric inset), and
      2. a rectangular BORDER SEAM: a near-continuous inked line along all four inner
         margin boundaries (the window card's border), and
      3. a busy interior inside that border (an app UI that should be full screen).
    A legitimately centered title card fails this because its margins are not uniform
    on all four sides and it has no rectangular border seam. A true full-bleed app
    scene fails it because its background bleeds to the edges, so its margins are ~0.
    Only a scaled-into-a-window composition trips all three.
    """
    h, w = mask.shape
    col_empty = mask.sum(axis=0) < (h * 0.002)
    row_empty = mask.sum(axis=1) < (w * 0.002)

    def lead(a: np.ndarray) -> int:
        i = 0
        while i < len(a) and a[i]:
            i += 1
        return i

    ml = lead(col_empty)
    mr = lead(col_empty[::-1])
    mt = lead(row_empty)
    mb = lead(row_empty[::-1])
    x0, x1, y0, y1 = ml, w - mr, mt, h - mb
    if x1 - x0 < 80 or y1 - y0 < 80:
        return {"check": "frame_fill", "status": "pass",
                "reason": "no meaningful interior", "margins_px": [ml, mr, mt, mb]}
    interior_density = float(mask[y0:y1, x0:x1].mean())
    margins = [ml, mr, mt, mb]
    uniform = (max(margins) - min(margins) <= 40) and \
              min(ml, mr) > w * 0.02 and min(mt, mb) > h * 0.02
    # rectangular border seam: inked coverage along each inner margin boundary
    top_seam = float(mask[min(y0, h - 1), x0:x1].mean())
    bot_seam = float(mask[max(0, y1 - 1), x0:x1].mean())
    left_seam = float(mask[y0:y1, min(x0, w - 1)].mean())
    right_seam = float(mask[y0:y1, max(0, x1 - 1)].mean())
    seam = (top_seam > 0.8 and bot_seam > 0.8 and
            left_seam > 0.8 and right_seam > 0.8)
    fired = uniform and seam and interior_density > 0.02
    return {
        "check": "frame_fill",
        "status": "fail" if fired else "pass",
        "margins_px": margins,
        "uniform_margins": bool(uniform),
        "border_seam": bool(seam),
        "seam_coverage": [round(top_seam, 2), round(bot_seam, 2),
                          round(left_seam, 2), round(right_seam, 2)],
        "interior_density": round(interior_density, 3),
        "note": ("FAIL: composition is boxed inside an inset window; the background "
                 "does not reach the frame edges (floating margin, squished UI). "
                 "Render full-bleed so the background stretches edge to edge."
                 if fired else "background reaches the frame edges (full-bleed)"),
    }


def check_edge_clip(arr: np.ndarray, mask: np.ndarray) -> dict:
    """FAIL if inked content crosses the title-safe inset (clipped / edge-jammed).

    A full-bleed page background (a flat fill or a soft gradient wash) reaching the
    frame edge is intended design, NOT a clip: those edge pixels are smooth. Only a
    sharp discrete element jammed at the edge is a real clip. So when the content
    bbox reaches a hard margin, the edge strip is inspected: a smooth edge is treated
    as background bleed (allowed), a sharp edge stays a hard fail.
    """
    h, w = mask.shape
    inset_x = int(w * TITLE_SAFE)
    inset_y = int(h * TITLE_SAFE)
    bbox = content_bbox(mask)
    if bbox is None:
        return {"check": "edge_clip", "status": "skip", "reason": "no content"}
    # Full-bleed media scenes (e.g. a Veo clip that fills the frame edge-to-edge) are
    # intended design, not a clipped element. Distinguish them: an edge-clip DEFECT is
    # a discrete card/text element jammed at the edge while most of the frame is still
    # background. A full-bleed background covers a large fraction of the frame. If the
    # inked fraction is high, this is a media background; skip the hard edge check and
    # route to the visual spot-check instead (warn), do not FAIL.
    inked_frac = float(mask.mean())
    if inked_frac > 0.45:
        return {"check": "edge_clip", "status": "warn",
                "reason": "full-bleed media scene (high inked fraction); "
                          "edge-safety not asserted, confirm visually",
                "inked_fraction": round(inked_frac, 3)}
    # Two bands. HARD margin (1 percent) = the element is genuinely at/over the frame
    # edge, i.e. clipped or cut off -> FAIL. SOFT title-safe band (1..4 percent) = the
    # element pokes into the safe margin but is not cut off -> WARN (route to visual).
    # This makes a card jammed flush to the edge (x reaching ~1910/1920) a hard FAIL
    # while a Veo media card whose bottom bleeds a few px into the safe band is a warn,
    # not a false failure.
    x0, y0, x1, y1 = bbox
    hard_x = int(w * 0.010)
    hard_y = int(h * 0.010)
    hard = []
    soft = []
    bg_bleed = []

    def edge_is_bg_bleed(side: str) -> bool:
        # a faint page-background wash reaching the edge is full-bleed background, not
        # a clipped element; a real card/text at the edge is far from any bg color.
        return edge_strip_is_bg_bleed(arr, side)

    if x0 < hard_x:
        (bg_bleed if edge_is_bg_bleed("left") else hard).append(
            f"left x={x0} < hard {hard_x}")
    elif x0 < inset_x:
        soft.append(f"left x={x0} in safe band")
    if y0 < hard_y:
        (bg_bleed if edge_is_bg_bleed("top") else hard).append(
            f"top y={y0} < hard {hard_y}")
    elif y0 < inset_y:
        soft.append(f"top y={y0} in safe band")
    if x1 > w - hard_x:
        (bg_bleed if edge_is_bg_bleed("right") else hard).append(
            f"right x={x1} > hard {w - hard_x}")
    elif x1 > w - inset_x:
        soft.append(f"right x={x1} in safe band")
    if y1 > h - hard_y:
        (bg_bleed if edge_is_bg_bleed("bottom") else hard).append(
            f"bottom y={y1} > hard {h - hard_y}")
    elif y1 > h - inset_y:
        soft.append(f"bottom y={y1} in safe band")
    status = "fail" if hard else ("warn" if soft else "pass")
    return {
        "check": "edge_clip",
        "status": status,
        "bbox": [x0, y0, x1, y1],
        "safe_inset": [inset_x, inset_y],
        "inked_fraction": round(inked_frac, 3),
        "hard_violations": hard,
        "soft_violations": soft,
        "bg_bleed_edges": bg_bleed,
    }


def check_blank(arr: np.ndarray, mask: np.ndarray) -> dict:
    """FAIL if a mid-timeline frame has essentially no inked content."""
    frac = float(mask.mean())
    return {
        "check": "blank_frame",
        "status": "fail" if frac < 0.0008 else "pass",
        "inked_fraction": round(frac, 5),
    }


def check_stroke_through_text(arr: np.ndarray) -> dict:
    """WARNING heuristic: a saturated thin run crossing a dark-text cluster.

    Builds two masks: dark-text pixels and saturated-accent pixels. Looks for image
    rows (and columns) where a saturated accent run spans a region that also contains
    a dense cluster of dark-text pixels on the SAME row band. This is a candidate for
    "line through text". It is intentionally a WARNING (routed to visual review), not
    a hard fail, because design underlines/strikes look identical at the pixel level.
    """
    a = arr[:, :, :3].astype(np.int16)
    h, w, _ = a.shape
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    dark = (mx <= DARK_TEXT_MAX)
    sat = ((mx - mn) >= SAT_MIN) & (mx > 110)  # colored, not near-black, not near-white
    candidates = []
    # scan horizontal bands; a thin accent run (few rows tall) overlapping a text band
    band = 8
    for y in range(0, h - band, band):
        sat_row = sat[y:y + band].sum(axis=0)  # per-x saturated count in this band
        dark_row = dark[y:y + band].sum(axis=0)
        sat_xs = np.where(sat_row >= band * 0.5)[0]
        dark_xs = np.where(dark_row >= band * 0.5)[0]
        if sat_xs.size < w * 0.08 or dark_xs.size < 30:
            continue
        # do the saturated run and the dark-text cluster share an x-interval?
        s0, s1 = sat_xs.min(), sat_xs.max()
        overlap = dark_xs[(dark_xs >= s0) & (dark_xs <= s1)]
        if overlap.size >= 30:
            candidates.append({"y_band": int(y), "x_range": [int(s0), int(s1)],
                                "text_overlap_px": int(overlap.size)})
    return {
        "check": "stroke_through_text",
        "status": "warn" if candidates else "pass",
        "candidates": candidates[:8],
        "note": "WARNING only: routes frame to visual spot-check. Design "
                "underlines/strikes can trigger this; confirm visually.",
    }


def accent_line_through_box(arr: np.ndarray, box_px: list) -> bool:
    """Pixel check: is there a saturated accent line running across this text box?

    Reads the ACTUAL rendered pixels inside the declared text box and looks for a
    near-full-width (or near-full-height) row/column of saturated accent color that is
    NOT the dark text itself. This catches a connector / flow-line struck through a
    label even when the manifest geometry is self-consistent, because it inspects the
    real frame. Anti-aliased text edges are not full-width runs, so they do not trip it.
    """
    x0, y0, x1, y1 = [int(round(v)) for v in box_px]
    x0 = max(0, x0); y0 = max(0, y0)
    x1 = min(arr.shape[1], x1); y1 = min(arr.shape[0], y1)
    if x1 - x0 < 12 or y1 - y0 < 8:
        return False
    sub = arr[y0:y1, x0:x1, :3].astype(np.int16)
    mx = sub.max(axis=2)
    mn = sub.min(axis=2)
    sat = ((mx - mn) >= SAT_MIN) & (mx > 110)  # colored accent, not near-black/near-white
    bw = x1 - x0
    bh = y1 - y0
    # a horizontal accent rule: some row is saturated across most of the box width
    row_frac = sat.sum(axis=1) / bw
    if (row_frac >= 0.65).any():
        return True
    # a vertical accent rule: some column is saturated across most of the box height
    col_frac = sat.sum(axis=0) / bh
    if (col_frac >= 0.65).any():
        return True
    return False


def run_manifest_checks(manifest: dict, t: float, w: int, h: int,
                        arr: np.ndarray | None = None) -> list[dict]:
    """Exact geometry asserts off a declared layout manifest for the scene at time t.

    Manifest schema (fractions of frame, 0..1):
      {"composition": "...", "fps": 30,
       "scenes": [{"name": "hub", "t0": 16.0, "t1": 21.5,
                   "elements": [{"id":"headline","kind":"text","box":[x0,y0,x1,y1],"parent":null},
                                {"id":"hub","kind":"card","box":[...],"parent":null}],
                   "connectors": [{"id":"spoke_up","from":"hub","to":"renewals",
                                   "seg":[x0,y0,x1,y1]}]}]}
    Returns a list of check dicts. Any 'fail' is a HARD fail.
    """
    out = []
    scene = next((s for s in manifest.get("scenes", []) if s["t0"] <= t <= s["t1"]), None)
    if scene is None:
        return out
    inset = TITLE_SAFE
    els = scene.get("elements", [])

    def px(box):
        return [box[0] * w, box[1] * h, box[2] * w, box[3] * h]

    def intersects(a, b):
        return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])

    def seg_crosses_box(seg, box):
        # treat the connector segment as a thin rect; reuse box intersection
        sx0, sy0, sx1, sy1 = seg
        srect = [min(sx0, sx1), min(sy0, sy1), max(sx0, sx1), max(sy0, sy1)]
        # pad 1px so a perfectly horizontal/vertical segment has area
        srect = [srect[0] - 2, srect[1] - 2, srect[2] + 2, srect[3] + 2]
        return intersects(srect, box)

    # title-safe for every element
    for e in els:
        b = e["box"]
        viol = []
        if b[0] < inset:
            viol.append("left")
        if b[1] < inset:
            viol.append("top")
        if b[2] > 1 - inset:
            viol.append("right")
        if b[3] > 1 - inset:
            viol.append("bottom")
        out.append({"check": "manifest_title_safe", "scene": scene["name"],
                    "element": e["id"], "status": "fail" if viol else "pass",
                    "edges": viol})

    # text must not intersect any non-parent labeled element
    text_els = [e for e in els if e.get("kind") == "text"]
    for te in text_els:
        for oe in els:
            if oe["id"] == te["id"] or oe["id"] == te.get("parent"):
                continue
            if intersects(px(te["box"]), px(oe["box"])):
                out.append({"check": "manifest_text_overlap", "scene": scene["name"],
                            "element": te["id"], "collides_with": oe["id"],
                            "status": "fail"})

    # connectors must not cross any UNRELATED text box. A connector is allowed to
    # touch/terminate at the elements it declares as 'from' and 'to' (that is the
    # intended hub-and-spoke wiring); it is a defect only when it strikes through a
    # text box it is not connecting (e.g. a flow line through the APPROVED badge).
    for c in scene.get("connectors", []):
        seg = px(c["seg"])
        related = {c.get("from"), c.get("to")}
        for te in text_els:
            if te["id"] in related or te.get("parent") in related:
                continue
            if seg_crosses_box(seg, px(te["box"])):
                out.append({"check": "manifest_line_through_text", "scene": scene["name"],
                            "connector": c["id"], "text": te["id"], "status": "fail"})

    # PIXEL-ANCHORED: for each declared text label, read the real rendered pixels and
    # fail if a saturated accent line actually runs across the label. This catches the
    # defect in the RENDER even if the declared geometry happens to be self-consistent
    # (the Approvals flow-line struck through the APPROVED badge). Skips labels that are
    # connector endpoints (they are wired into the diagram, so accent contact is
    # intended) and labels with kind != "text". The inspection box is inset 12 percent
    # so a label's own colored CARD BORDER is not mistaken for a line through the text.
    endpoint_ids = set()
    for c in scene.get("connectors", []):
        endpoint_ids.add(c.get("from"))
        endpoint_ids.add(c.get("to"))
    if arr is not None:
        for te in text_els:
            if te["id"] in endpoint_ids or te.get("parent") in endpoint_ids:
                continue
            bx = px(te["box"])
            iw = (bx[2] - bx[0]) * 0.12
            ih = (bx[3] - bx[1]) * 0.12
            inner = [bx[0] + iw, bx[1] + ih, bx[2] - iw, bx[3] - ih]
            if accent_line_through_box(arr, inner):
                out.append({"check": "manifest_accent_through_label_pixels",
                            "scene": scene["name"], "element": te["id"],
                            "status": "fail",
                            "note": "saturated accent line runs across this label in the render"})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--strict", action="store_true",
                    help="treat stroke_through_text warnings as failures too")
    args = ap.parse_args()

    video = Path(args.video)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not video.exists() or video.stat().st_size == 0:
        print(json.dumps({"result": "FAIL", "reason": "video missing or zero-byte"}))
        return 2

    manifest = None
    if args.manifest and Path(args.manifest).exists():
        manifest = json.loads(Path(args.manifest).read_text())

    dur = probe_duration(video)
    if dur <= 0:
        print(json.dumps({"result": "FAIL", "reason": "could not probe duration"}))
        return 2

    # sample interior of the timeline (skip the very first/last 0.4s of fade)
    n = max(6, args.samples)
    times = [round(0.4 + (dur - 0.8) * i / (n - 1), 3) for i in range(n)]
    wins = transition_windows(video, dur)
    moved, skipped = [], []
    if wins is None:
        wins = []  # motion scan failed: fall back to the even grid, recorded in the report
        motion_scan = "failed"
    else:
        motion_scan = "ok"
        times, moved, skipped = settled_times(times, wins, dur)

    frames_report = []
    hard_fail = False
    warns = 0
    contact = []
    for i, t in enumerate(times):
        fpath = out_dir / f"frame_{i:02d}_{t:.2f}.png"
        if not extract_frame(video, t, fpath):
            frames_report.append({"t": t, "result": "FAIL", "reason": "extract failed"})
            hard_fail = True
            continue
        arr = np.asarray(Image.open(fpath).convert("RGB"))
        h, w, _ = arr.shape
        mask = inked_mask(arr)
        checks = [check_edge_clip(arr, mask), check_frame_fill(arr, mask),
                  check_blank(arr, mask), check_stroke_through_text(arr)]
        if manifest is not None:
            checks += run_manifest_checks(manifest, t, w, h, arr)
        fr = {"t": t, "frame": fpath.name, "checks": checks}
        for c in checks:
            if c["status"] == "fail":
                hard_fail = True
            if c["status"] == "warn":
                warns += 1
                if args.strict:
                    hard_fail = True
        fr["result"] = "FAIL" if any(c["status"] == "fail" for c in checks) else "PASS"
        if args.strict and any(c["status"] == "warn" for c in checks):
            fr["result"] = "FAIL"
        frames_report.append(fr)
        contact.append(fpath.name)

    result = "FAIL" if hard_fail else "PASS"
    report = {
        "result": result,
        "video": str(video),
        "duration_sec": round(dur, 2),
        "samples": len(times),
        "motion_scan": motion_scan,
        "transition_windows": [[round(a, 2), round(b, 2)] for a, b in wins],
        "moved_out_of_transition": moved,
        "skipped_no_settled_frame": skipped,
        "manifest_used": manifest is not None,
        "strict": args.strict,
        "warnings": warns,
        "frames": frames_report,
        "contact_sheet_frames": contact,
        "visual_spotcheck_required": True,
        "visual_spotcheck_note": (
            "Pixel checks caught edge-clip/blank/stroke candidates. Interior "
            "text-on-text overlap without a manifest needs a human/vision spot-check "
            "of the sampled frames in this out-dir before publish."
        ),
    }
    (out_dir / "qa_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in
                      ("result", "warnings", "manifest_used", "visual_spotcheck_required")}))
    return 0 if result == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
