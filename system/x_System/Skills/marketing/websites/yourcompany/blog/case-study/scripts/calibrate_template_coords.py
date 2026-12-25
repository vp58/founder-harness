#!/usr/bin/env python3
"""
One-time calibration helper for case-study templates.

Run when the template pack changes. The script detects the white-circle geometry
and emits a JSON-friendly fragment for `template_metadata.json`.

Usage:
    python3 calibrate_template_coords.py [template_path]

Defaults to the active template pack's `t1.png`.
"""

import sys
from pathlib import Path

from PIL import Image

SCRIPT_DIR = Path(__file__).parent.resolve()
# Templates live in x_System/Attachments/ per vault asset policy.
# parents[6] resolves to x_System.
DEFAULT_TEMPLATE = SCRIPT_DIR.parents[6] / "Attachments" / "yourcompany-case-study-templates" / "t1.png"


def find_white_circle(img: Image.Image) -> tuple[int, int, int]:
    """Scan the right half of the image for the largest pure-white region; return
    (center_x, center_y, radius_px). Pure white = R,G,B all >= 250."""
    w, h = img.size
    pixels = img.convert("RGB").load()

    right_half_x_start = w // 2
    white_rows: dict[int, list[tuple[int, int]]] = {}
    for y in range(h):
        run_start = None
        for x in range(right_half_x_start, w):
            r, g, b = pixels[x, y]
            if r >= 250 and g >= 250 and b >= 250:
                if run_start is None:
                    run_start = x
            else:
                if run_start is not None and x - run_start > 80:
                    white_rows.setdefault(y, []).append((run_start, x))
                run_start = None
        if run_start is not None and w - run_start > 80:
            white_rows.setdefault(y, []).append((run_start, w))

    if not white_rows:
        raise RuntimeError("no white region found in right half")

    widest_row = max(white_rows.items(), key=lambda kv: max(x2 - x1 for x1, x2 in kv[1]))
    y_widest = widest_row[0]
    runs = widest_row[1]
    longest_run = max(runs, key=lambda r: r[1] - r[0])
    radius_px = (longest_run[1] - longest_run[0]) // 2
    center_x = (longest_run[0] + longest_run[1]) // 2

    sorted_ys = sorted(white_rows.keys())
    top_y = sorted_ys[0]
    bottom_y = sorted_ys[-1]
    center_y = (top_y + bottom_y) // 2
    cropped_radius = (bottom_y - top_y) // 2
    radius = min(radius_px, cropped_radius)

    return center_x, center_y, radius


def find_client_label_band(img: Image.Image) -> tuple[int, int, int, int]:
    """Return a coarse left-column logo slot estimate.

    The active renderer uses a stacked customer-logo layout under `Client:`, so
    this is only a starting box for metadata. Final slot values should be
    validated with the QA overlay after a real render.
    """
    w, h = img.size
    pixels = img.convert("RGB").load()

    label_top = int(h * 0.42)
    label_bottom = int(h * 0.55)
    text_left = int(w * 0.04)

    text_right = text_left
    for x in range(text_left, w // 3):
        col_has_dark = False
        for y in range(label_top, label_bottom):
            r, g, b = pixels[x, y]
            if r < 100 and g < 130 and b < 160:
                col_has_dark = True
                break
        if col_has_dark:
            text_right = x

    logo_left = text_left
    logo_right = int(w * 0.31)
    logo_top = int(h * 0.57)
    logo_bottom = int(h * 0.73)

    return logo_left, logo_top, logo_right, logo_bottom


def main() -> None:
    template_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TEMPLATE
    if not template_path.exists():
        print(f"ERROR: template not found: {template_path}", file=sys.stderr)
        sys.exit(2)

    img = Image.open(template_path)
    w, h = img.size
    cx, cy, r = find_white_circle(img)
    L, T, R, B = find_client_label_band(img)
    print("{")
    print('  "geometry": {')
    print('    "canvas": {')
    print(f'      "width": {w},')
    print(f'      "height": {h}')
    print("    },")
    print('    "circle": {')
    print(f'      "center_x": {cx},')
    print(f'      "center_y": {cy},')
    print(f'      "radius": {r}')
    print("    },")
    print('    "logo_slot_box": {')
    print(f'      "left": {L},')
    print(f'      "top": {T},')
    print(f'      "right": {R},')
    print(f'      "bottom": {B}')
    print("    }")
    print("  }")
    print("}")


if __name__ == "__main__":
    main()
