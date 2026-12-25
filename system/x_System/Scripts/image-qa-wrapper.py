#!/usr/bin/env python3
"""
Image QA Wrapper - generates an image, cleans background, runs QA, writes report.
The image is only saved to its final path if all QA checks pass.

Usage:
    python3 image-qa-wrapper.py <prompt> <output_path> [size] [--scale]
    python3 image-qa-wrapper.py --qa-only <image_path>   # QA an existing file
    python3 image-qa-wrapper.py --qa-only --scene <img> [<img> ...]   # full illustrated scenes
    python3 image-qa-wrapper.py --qa-only --share-card <img> [<img> ...]   # 1200x630 photo share cards

Transparent PNG/WEBP (corners alpha 0) get alpha-aware checks instead of the
white-background checks: transparent borders, no clipping, thin alpha fringe.

Outputs:
    - The image at <output_path> (only if QA passes)
    - /tmp/image-qa-report.json with check results and timestamp
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import sys, os, json, subprocess, time
from pathlib import Path

# Ensure generate_image.py exists
GENERATE_SCRIPT = (_HARNESS + "/x_System/Scripts/generate_image.py")
QA_REPORT_PATH = "/tmp/image-qa-report.json"


def clean_background(img_path):
    """Force near-white pixels to pure white. Mandatory for all generated images."""
    from PIL import Image
    import numpy as np

    img = Image.open(img_path)
    if img.mode == 'RGBA':
        white_bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white_bg, img)
        img = img.convert('RGB')
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    arr = np.array(img)

    # Threshold: anything > 220 in all channels -> pure white
    mask = np.all(arr > 220, axis=2)
    arr[mask] = [255, 255, 255]

    # Aggressive edge cleanup
    h, w = arr.shape[:2]
    edge_px = max(30, int(h * 0.04))
    side_px = max(50, int(w * 0.04))
    for region, thresh in [
        (arr[:edge_px, :, :], 200),
        (arr[-edge_px:, :, :], 200),
        (arr[:, :side_px, :], 200),
        (arr[:, -side_px:, :], 200),
    ]:
        bg = np.all(region > thresh, axis=2, keepdims=True)
        region[bg.squeeze(axis=2)] = [255, 255, 255]

    Image.fromarray(arr).save(img_path, "PNG", optimize=True)
    return True


def run_qa(img_path):
    """Run background purity and clipping QA. Returns dict of results."""
    from PIL import Image
    import numpy as np

    src = Image.open(img_path)
    if src.mode in ('RGBA', 'LA') or (src.mode == 'P' and 'transparency' in src.info):
        alpha = np.array(src.convert('RGBA'))[:, :, 3]
        if int(alpha[0:20, 0:20].max()) == 0 and int(alpha[-20:, -20:].max()) == 0:
            return run_qa_alpha(img_path, alpha)
    img = src.convert('RGB')
    arr = np.array(img)
    h, w = arr.shape[:2]

    results = {
        "image": img_path,
        "dimensions": f"{w}x{h}",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checks": {}
    }

    # 1. Background purity (corners and edges)
    corners = [arr[0:20, 0:20], arr[0:20, w-20:w], arr[h-20:h, 0:20], arr[h-20:h, w-20:w]]
    edges = [arr[0:10, :], arr[h-10:h, :], arr[:, 0:10], arr[:, w-10:w]]

    bg_pass = True
    bg_details = []
    for i, c in enumerate(corners):
        mv = int(c.min())
        ok = mv >= 250
        if not ok:
            bg_pass = False
        bg_details.append(f"corner{i}:min={mv}")
    for i, e in enumerate(edges):
        mv = int(e.min())
        ok = mv >= 250
        if not ok:
            bg_pass = False
        bg_details.append(f"edge{i}:min={mv}")

    results["checks"]["background_purity"] = {
        "result": "PASS" if bg_pass else "FAIL",
        "details": bg_details
    }

    # 2. Clipping check
    is_subject = arr.min(axis=2) < 245
    edge_strips = {
        'top': is_subject[0:15, :],
        'bottom': is_subject[h-15:h, :],
        'left': is_subject[:, 0:15],
        'right': is_subject[:, w-15:w]
    }

    clip_pass = True
    clip_details = []
    for name, strip in edge_strips.items():
        pct = float(strip.sum()) / strip.size * 100
        ok = pct <= 2.0
        if not ok:
            clip_pass = False
        clip_details.append(f"{name}:{pct:.1f}%")

    results["checks"]["clipping"] = {
        "result": "PASS" if clip_pass else "FAIL",
        "details": clip_details
    }

    # Overall
    results["overall"] = "PASS" if bg_pass and clip_pass else "FAIL"

    return results


def run_qa_alpha(img_path, alpha):
    """Alpha-aware QA for transparent web assets (logos, emblems, seals).

    A transparent asset has no white background, so the white-background checks
    do not apply. Instead it must have: fully transparent corners and borders,
    an opaque subject that does not touch the canvas edge (no clipping), and a
    thin antialias fringe (semi-transparent pixels a small share of the subject).
    """
    import numpy as np
    h, w = alpha.shape
    results = {"image": img_path, "dimensions": f"{w}x{h}", "mode": "alpha",
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}}

    borders = {'top': alpha[0:10, :], 'bottom': alpha[h-10:h, :],
               'left': alpha[:, 0:10], 'right': alpha[:, w-10:w]}
    bg_details = [f"{n}:max_alpha={int(b.max())}" for n, b in borders.items()]
    bg_pass = all(int(b.max()) == 0 for b in borders.values())
    results["checks"]["alpha_background"] = {"result": "PASS" if bg_pass else "FAIL", "details": bg_details}

    clip_details, clip_pass = [], True
    for n, strip in {'top': alpha[0:15, :], 'bottom': alpha[h-15:h, :],
                     'left': alpha[:, 0:15], 'right': alpha[:, w-15:w]}.items():
        pct = float((strip > 16).sum()) / strip.size * 100
        clip_pass &= pct <= 2.0
        clip_details.append(f"{n}:{pct:.1f}%")
    results["checks"]["clipping"] = {"result": "PASS" if clip_pass else "FAIL", "details": clip_details}

    opaque = int((alpha == 255).sum())
    semi = int(((alpha > 0) & (alpha < 255)).sum())
    ratio = semi / max(1, opaque + semi)
    subj_pass = opaque > 0 and ratio <= 0.10
    results["checks"]["alpha_fringe"] = {"result": "PASS" if subj_pass else "FAIL",
                                         "details": [f"opaque={opaque}", f"semi={semi}", f"semi_ratio={ratio:.3f}"]}

    results["overall"] = "PASS" if bg_pass and clip_pass and subj_pass else "FAIL"
    return results


def run_qa_scene(img_path):
    """QA for full illustrated scenes when the brand guidelines call for edge-to-edge artwork.

    The white-background checks would fail every correct scene, so a scene is checked
    for the opposite: art reaches every edge (no plain white, cream or empty border),
    the frame is not blank or flat, and the long side is at least 1024 px.
    """
    from PIL import Image
    import numpy as np
    arr = np.array(Image.open(img_path).convert('RGB')).astype(int)
    h, w = arr.shape[:2]
    results = {"image": img_path, "dimensions": f"{w}x{h}", "mode": "scene",
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}}

    size_pass = max(w, h) >= 1024 and min(w, h) >= 512
    results["checks"]["size"] = {"result": "PASS" if size_pass else "FAIL", "details": [f"{w}x{h}"]}

    edge_details, edge_pass = [], True
    for n, strip in {'top': arr[0:24, :], 'bottom': arr[h-24:h, :],
                     'left': arr[:, 0:24], 'right': arr[:, w-24:w]}.items():
        near_white = float((strip.min(axis=2) >= 235).mean())
        detail = float(strip.std())
        ok = near_white <= 0.85 and detail >= 6.0
        edge_pass &= ok
        edge_details.append(f"{n}:near_white={near_white:.2f},std={detail:.1f}")
    results["checks"]["full_bleed"] = {"result": "PASS" if edge_pass else "FAIL", "details": edge_details}

    std = float(arr.std())
    content_pass = std >= 20.0
    results["checks"]["not_blank"] = {"result": "PASS" if content_pass else "FAIL", "details": [f"std={std:.1f}"]}

    results["overall"] = "PASS" if size_pass and edge_pass and content_pass else "FAIL"
    return results


def run_qa_share_card(img_path):
    """QA for photo share cards (1200x630, one side of the photo left plain for the text).

    Scene mode fails these because a plain wall or dark room at the edge has little detail.
    Here a border is a flat, empty band along an edge that ends in a straight seam where the
    picture jumps. A plain photo edge has no seam, and a door or window frame near the edge
    has picture outside its line, so neither is a border. White edges still fail.
    """
    from PIL import Image
    import numpy as np
    arr = np.array(Image.open(img_path).convert('RGB')).astype(float)
    h, w = arr.shape[:2]
    results = {"image": img_path, "dimensions": f"{w}x{h}", "mode": "share-card",
               "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}}
    results["checks"]["size"] = {"result": "PASS" if (w, h) == (1200, 630) else "FAIL", "details": [f"{w}x{h}"]}

    details, ok = [], True
    for n, a in {'top': arr, 'bottom': arr[::-1], 'left': arr.transpose(1, 0, 2),
                 'right': arr.transpose(1, 0, 2)[::-1]}.items():
        near_white = float((a[:24].min(axis=2) >= 235).mean())
        # Step between neighbouring lines over the outer 80 px, median along the side,
        # so a few objects cannot make a seam but a border along the side does.
        step = np.median(np.abs(np.diff(a[:81], axis=0)).max(axis=2), axis=1)
        border = [i + 1 for i in np.flatnonzero(step >= 10)
                  if a[:max(1, i)].std(axis=(0, 1)).max() < 3]
        ok &= near_white <= 0.85 and not border
        details.append(f"{n}:near_white={near_white:.2f},border_px={border[0] if border else 0}")
    results["checks"]["no_border"] = {"result": "PASS" if ok else "FAIL", "details": details}
    std = float(arr.std())
    results["checks"]["not_blank"] = {"result": "PASS" if std >= 20 else "FAIL", "details": [f"std={std:.1f}"]}
    results["overall"] = "PASS" if all(c["result"] == "PASS" for c in results["checks"].values()) else "FAIL"
    return results


def main():
    # Scene mode for full illustrated scenes (one or more files, one combined report):
    #   python3 image-qa-wrapper.py --qa-only --scene <image_path> [<image_path> ...]
    if len(sys.argv) > 3 and sys.argv[1] == "--qa-only" and sys.argv[2] in ("--scene", "--share-card"):
        check = run_qa_scene if sys.argv[2] == "--scene" else run_qa_share_card
        per = [check(p) for p in sys.argv[3:]]
        report = {"mode": sys.argv[2][2:], "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                  "overall": "PASS" if all(r["overall"] == "PASS" for r in per) else "FAIL",
                  "images": per}
        Path(QA_REPORT_PATH).write_text(json.dumps(report, indent=2))
        for r in per:
            print(f"{r['overall']}  {r['image']}  " + "; ".join(
                f"{k}={v['result']}" for k, v in r["checks"].items()))
        print(f"OVERALL: {report['overall']}")
        sys.exit(0 if report["overall"] == "PASS" else 1)
    # QA-only mode for an existing image (e.g. a transparent web asset):
    #   python3 image-qa-wrapper.py --qa-only <image_path>
    if len(sys.argv) > 2 and sys.argv[1] == "--qa-only":
        results = run_qa(sys.argv[2])
        Path(QA_REPORT_PATH).write_text(json.dumps(results, indent=2))
        print(json.dumps(results, indent=2))
        sys.exit(0 if results["overall"] == "PASS" else 1)
    prompt = sys.argv[1]
    output_path = sys.argv[2]
    size = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "2048x1152"
    do_scale = "--scale" in sys.argv

    # Step 1: Generate
    tmp_path = output_path + ".tmp.png"
    cmd = ["python3", GENERATE_SCRIPT, prompt, tmp_path, size]
    if do_scale:
        cmd.append("--scale")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    print(r.stdout.strip())
    if r.returncode != 0:
        print(f"Generation failed: {r.stderr.strip()}")
        report = {
            "image": output_path,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "overall": "FAIL",
            "checks": {"generation": {"result": "FAIL", "details": r.stderr.strip()[:200]}}
        }
        Path(QA_REPORT_PATH).write_text(json.dumps(report, indent=2))
        sys.exit(1)

    # Step 2: Clean background
    print("Cleaning background...")
    clean_background(tmp_path)

    # Step 3: Run QA
    print("Running QA...")
    results = run_qa(tmp_path)

    # Step 4: Write report
    Path(QA_REPORT_PATH).write_text(json.dumps(results, indent=2))

    # Step 5: Print results
    for check_name, check_data in results["checks"].items():
        print(f"  {check_name}: {check_data['result']} ({', '.join(check_data['details'][:4])})")
    print(f"OVERALL: {results['overall']}")

    # Step 6: Only move to final path if PASS
    if results["overall"] == "PASS":
        os.rename(tmp_path, output_path)
        print(f"QA PASSED: {output_path}")
        sys.exit(0)
    else:
        print(f"QA FAILED: image NOT saved to {output_path}")
        print(f"Temp file at: {tmp_path}")
        sys.exit(1)


if __name__ == "__main__":
    main()
