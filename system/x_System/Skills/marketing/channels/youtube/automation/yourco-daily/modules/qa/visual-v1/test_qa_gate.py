#!/usr/bin/env python3
"""Self-test for the QA gate. Synthesizes clean and defective frames and asserts the
gate's reliable checks fire correctly. Run: python3 test_qa_gate.py

This locks the two pixel-reliable detectors plus the manifest pixel-anchored check:
  - edge_clip fails on a card jammed past the title-safe margin, passes when centered.
  - manifest_accent_through_label_pixels fails when an accent line crosses a label,
    passes on a clean label.
It does NOT claim to catch every defect; interior text-on-text without a manifest is
covered by the mandatory visual spot-check, not by these asserts.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_gate import inked_mask, check_edge_clip, accent_line_through_box, run_manifest_checks

W, H = 1920, 1080
SNOW = (249, 250, 251)
GREEN = (34, 197, 94)
DARK = (30, 40, 50)


def fail(msg):
    print("FAIL:", msg)
    sys.exit(1)


def test_edge_clip():
    img = Image.new("RGB", (W, H), SNOW)
    d = ImageDraw.Draw(img)
    d.rectangle([1700, 460, 1912, 620], outline=GREEN, width=4)  # past the hard margin
    arr = np.asarray(img)
    r = check_edge_clip(arr, inked_mask(arr))
    if r["status"] != "fail":
        fail(f"edge_clip should fail on a card jammed at the right edge, got {r}")

    img2 = Image.new("RGB", (W, H), SNOW)
    d2 = ImageDraw.Draw(img2)
    d2.rectangle([1360, 460, 1660, 620], outline=GREEN, width=4)  # centered
    arr2 = np.asarray(img2)
    if check_edge_clip(arr2, inked_mask(arr2))["status"] != "pass":
        fail("edge_clip should pass on a centered card")
    print("ok: edge_clip")


def test_accent_through_label():
    box = (1386, 588, 1578, 642)
    img = Image.new("RGB", (W, H), SNOW)
    d = ImageDraw.Draw(img)
    for i in range(8):
        d.text((box[0] + 8 + i * 22, box[1] + 14), "A", fill=DARK)
    arr_clean = np.asarray(img)
    if accent_line_through_box(arr_clean, list(box)):
        fail("accent_line_through_box false-positives on a clean label")

    d.line([(1200, 615), (1700, 615)], fill=GREEN, width=6)  # line through the badge
    arr_def = np.asarray(img)
    if not accent_line_through_box(arr_def, list(box)):
        fail("accent_line_through_box missed a line struck through the label")
    print("ok: accent_through_label")


def test_manifest_pixel_anchor():
    box = (1386, 588, 1578, 642)
    img = Image.new("RGB", (W, H), SNOW)
    d = ImageDraw.Draw(img)
    for i in range(8):
        d.text((box[0] + 8 + i * 22, box[1] + 14), "A", fill=DARK)
    d.line([(1200, 615), (1700, 615)], fill=GREEN, width=6)
    arr = np.asarray(img)
    man = json.loads((Path(__file__).resolve().parents[3]
                      / "qa/manifests/YourCoApprovalsFeat.json").read_text())
    res = run_manifest_checks(man, 14.0, W, H, arr)
    if not any(c["check"] == "manifest_accent_through_label_pixels"
               and c["element"] == "approved_badge" and c["status"] == "fail"
               for c in res):
        fail("manifest pixel-anchor should flag the line through APPROVED")
    print("ok: manifest_pixel_anchor")


if __name__ == "__main__":
    test_edge_clip()
    test_accent_through_label()
    test_manifest_pixel_anchor()
    print("ALL QA GATE SELF-TESTS PASSED")
