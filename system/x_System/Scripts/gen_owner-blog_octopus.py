#!/usr/bin/env python3
"""Generate an owner-blog style octopus image with landscape framing."""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import sys
import io
import os
from pathlib import Path

IMAGE_SKILL = (_HARNESS + "/x_System/Skills/marketing/create/image/scripts")
if IMAGE_SKILL not in sys.path:
    sys.path.insert(0, IMAGE_SKILL)
from image_provider import generate_bytes  # noqa: E402

output_path = Path((_HARNESS + "/x_System/Attachments/owner-blog-super-agent.png"))

PROMPT = """Create a minimal abstract editorial illustration. 16:9 aspect ratio.

Subject: A friendly octopus as a chunky 3D sculptural toy figurine, centered in the composition. The octopus has a round body, two small dot eyes (no other facial features), and eight arms spreading outward. Each arm is actively doing something different: one typing on a tiny keyboard, one holding a miniature envelope, one holding a tiny calendar, one writing in a small notebook, one holding a miniature phone. The octopus has a slightly self-satisfied posture, like it has everything under control. Chunky, friendly, loveable proportions. The arms create a circular spread pattern around the central body.

Material: Smooth sculptural orange material using color #EF6655. Tonal variations of this single orange; deeper orange for recessed details, grooves, and shadows, lighter orange for raised surfaces. Matte finish.

Style: Minimalist editorial illustration. Clean geometric forms. Modern abstract design. 3D sculptural rendering. THIS IS NOT A CARTOON CHARACTER. This is a physical sculptural object like a resin figurine or designer toy. It should look like you could pick it up and hold it. Heavy, solid, chunky, matte. Think collectible designer art toy with bold geometric proportions. Product photography aesthetic, as if photographing a physical toy on a white studio backdrop.

Composition: Single centered object. Pure white background (#FFFFFF). No environment. No text. No ground plane or surface. The entire octopus and all 8 arms must be fully visible with generous white space padding on all sides. No part of the subject should touch or extend beyond the frame edges. The subject should occupy no more than 55% of the image height. AI models consistently place subjects TOO HIGH and TOO LARGE; compensate by making the subject SMALLER and LOWER than you think is correct.

Rendering: Clean studio lighting. Soft shadows limited directly under the subject only. High contrast orange sculpture on pure white. NO facial features except two small dot eyes."""

def generate_image():
    """Generate through THE image skill using the legacy_hi_fidelity profile.

    That profile exists because this asset family is pinned to an older model
    for style continuity, and that model is not hosted on our primary provider.
    The pin lives in the image skill config, NOT in this file, so retiring or
    re-pointing it is a one-line config edit like every other image path.
    """
    raw, provider = generate_bytes(PROMPT, size="1024x1024",
                                   profile_name="legacy_hi_fidelity",
                                   caller="gen_owner-blog_octopus.py")
    print(f"generation successful via {provider}")
    return raw


def post_process(img_bytes):
    """Post-process the image: clean bg, content-aware crop, resize, QA."""
    from PIL import Image
    import numpy as np

    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    arr = np.array(img, dtype=np.uint8)

    print(f"Original size: {img.size}")

    # Step 1: Clean background; any pixel with min(R,G,B) > 230 becomes pure white
    min_channel = arr.min(axis=2)
    bg_mask = min_channel > 230
    arr[bg_mask] = [255, 255, 255]
    print(f"Background cleaned: {bg_mask.sum()} pixels set to white")

    # Step 2: Find subject bounding box (pixels with min channel < 250)
    subject_mask = min_channel < 250
    rows = np.any(subject_mask, axis=1)
    cols = np.any(subject_mask, axis=0)
    if not rows.any():
        print("WARNING: No subject found after background cleaning!")
        rmin, rmax = 0, arr.shape[0]
        cmin, cmax = 0, arr.shape[1]
    else:
        rmin, rmax = np.where(rows)[0][[0, -1]]
        cmin, cmax = np.where(cols)[0][[0, -1]]
    print(f"Subject bounding box: rows {rmin}-{rmax}, cols {cmin}-{cmax}")

    # Step 3: Content-aware crop with 60px padding, 16:9 ratio
    PAD = 60
    TARGET_RATIO = 16 / 9

    cx = (cmin + cmax) // 2
    cy = (rmin + rmax) // 2
    subj_w = cmax - cmin + 2 * PAD
    subj_h = rmax - rmin + 2 * PAD

    # Expand to 16:9
    if subj_w / subj_h > TARGET_RATIO:
        crop_w = subj_w
        crop_h = int(crop_w / TARGET_RATIO)
    else:
        crop_h = subj_h
        crop_w = int(crop_h * TARGET_RATIO)

    x1 = max(0, cx - crop_w // 2)
    x2 = x1 + crop_w
    y1 = max(0, cy - crop_h // 2)
    y2 = y1 + crop_h

    # Clamp to image bounds
    H, W = arr.shape[:2]
    if x2 > W:
        x2 = W
        x1 = max(0, x2 - crop_w)
    if y2 > H:
        y2 = H
        y1 = max(0, y2 - crop_h)

    cropped = arr[y1:y2, x1:x2]
    print(f"Cropped region: ({x1},{y1})-({x2},{y2}), size {x2-x1}x{y2-y1}")

    # Step 4: Resize to 1200x675
    cropped_img = Image.fromarray(cropped)
    final = cropped_img.resize((1200, 675), Image.LANCZOS)
    final_arr = np.array(final)
    print(f"Final size: {final.size}")

    # QA checks
    EDGE = 20

    # Check 1: corners/edges min value >= 250
    patches = [
        final_arr[:EDGE, :EDGE],
        final_arr[:EDGE, -EDGE:],
        final_arr[-EDGE:, :EDGE],
        final_arr[-EDGE:, -EDGE:],
        final_arr[:EDGE, :],
        final_arr[-EDGE:, :],
        final_arr[:, :EDGE],
        final_arr[:, -EDGE:],
    ]
    patch_names = ["TL corner", "TR corner", "BL corner", "BR corner",
                   "top edge", "bottom edge", "left edge", "right edge"]

    all_bg_pass = True
    for patch, name in zip(patches, patch_names):
        min_val = patch.min()
        if min_val < 250:
            print(f"  BG QA FAILED -- {name}: min pixel value = {min_val}")
            all_bg_pass = False
        else:
            print(f"  BG QA PASSED -- {name}: min = {min_val}")

    print(f"Background QA: {'PASSED' if all_bg_pass else 'FAILED'}")

    # Check 2: clipping QA; no edge strip (15px) should have >2% non-white pixels
    STRIP = 15
    strips = {
        "top": final_arr[:STRIP, :],
        "bottom": final_arr[-STRIP:, :],
        "left": final_arr[:, :STRIP],
        "right": final_arr[:, -STRIP:],
    }
    all_clip_pass = True
    for name, strip in strips.items():
        total = strip.shape[0] * strip.shape[1]
        non_white = (strip.min(axis=2) < 250).sum()
        pct = non_white / total * 100
        if pct > 2:
            print(f"  Clipping QA FAILED -- {name} strip: {pct:.1f}% non-white")
            all_clip_pass = False
        else:
            print(f"  Clipping QA PASSED -- {name} strip: {pct:.1f}% non-white")

    print(f"Clipping QA: {'PASSED' if all_clip_pass else 'FAILED'}")

    overall = all_bg_pass and all_clip_pass
    print(f"\nOverall QA: {'PASSED' if overall else 'FAILED'}")

    return final


def main():
    print("=== owner-blog Octopus Image Generator ===")

    # Generate
    img_bytes = generate_image()
    print(f"Image data received: {len(img_bytes)} bytes")

    # Post-process
    final_img = post_process(img_bytes)

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(str(output_path), "PNG")
    print(f"\nSaved to: {output_path}")
    print(f"Output size: {final_img.size}")


if __name__ == "__main__":
    main()
