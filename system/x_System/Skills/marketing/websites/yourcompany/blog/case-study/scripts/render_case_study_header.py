#!/usr/bin/env python3
"""
YourCompany Case Study Featured Image Renderer - B2 step (deterministic PIL compositing).

This renderer is intentionally data-driven:
- template geometry lives in `template_metadata.json`
- composition behavior lives in named `profiles`
- QA emits both hard checks and soft composition heuristics

Usage:
    python3 render_case_study_header.py <subject_url_or_path> <customer_name> <customer_logo_path> <output_path>
    python3 render_case_study_header.py <subject_url_or_path> <customer_name> <customer_logo_path> <output_path> [template_num]
    python3 render_case_study_header.py <subject_url_or_path> <customer_name> <customer_logo_path> <output_path> [template_num] [profile_name]

If <customer_logo_path> is the literal string "missing", the customer name is
rendered as text in the logo slot as a fallback.
"""

import json
import random
import sys
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = Path(__file__).parent.resolve()
TEMPLATES_DIR = SCRIPT_DIR.parents[6] / "Attachments" / "yourcompany-case-study-templates"
METADATA_PATH = SCRIPT_DIR / "template_metadata.json"
TEMPLATE_NUMBERS = [1, 2, 3, 4, 5, 6]

sys.path.insert(0, str(SCRIPT_DIR.parent.parent.parent.parent.parent.parent / "Scripts"))
try:
    import ensure_brand_fonts
except ImportError:
    sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
    import ensure_brand_fonts


def load_metadata() -> dict:
    if not METADATA_PATH.exists():
        raise RuntimeError(f"missing template metadata: {METADATA_PATH}")
    return json.loads(METADATA_PATH.read_text())


def load_font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(ensure_brand_fonts.manrope_bold(), size)


def load_image(source: str) -> Image.Image:
    if source.startswith(("http://", "https://")):
        req = urllib.request.Request(
            source,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
        )
        with urllib.request.urlopen(req) as resp:
            return Image.open(BytesIO(resp.read())).convert("RGBA")
    return Image.open(source).convert("RGBA")


def remove_white_background(img: Image.Image, threshold: int = 235) -> Image.Image:
    img = img.convert("RGBA")
    data = img.load()
    width, height = img.size

    alpha_img = Image.new("L", (width, height), 255)
    alpha_data = alpha_img.load()

    for y in range(height):
        for x in range(width):
            r, g, b, a = data[x, y]
            if r > threshold and g > threshold and b > threshold:
                alpha_data[x, y] = 0
            else:
                alpha_data[x, y] = a

    alpha_img = alpha_img.filter(ImageFilter.SMOOTH)
    img.putalpha(alpha_img)
    return img


def crop_to_subject(img: Image.Image) -> Image.Image:
    alpha = img.split()[3]
    bbox = alpha.getbbox()
    return img.crop(bbox) if bbox else img


def scale_subject(subject: Image.Image, radius: int, fill_fraction: float) -> Image.Image:
    target_dim = int(2 * radius * fill_fraction)
    sw, sh = subject.size
    if sw >= sh:
        new_w = target_dim
        new_h = int(sh * (new_w / sw))
    else:
        new_h = target_dim
        new_w = int(sw * (new_h / sh))
    return subject.resize((new_w, new_h), Image.Resampling.LANCZOS)


def compute_subject_dest(
    subject: Image.Image,
    circle_center: tuple[int, int],
    circle_radius: int,
    profile: dict,
) -> tuple[int, int]:
    sw, sh = subject.size
    cx, cy = circle_center
    x_bias = int(circle_radius * profile["subject_x_bias_fraction"])
    y_bias = int(circle_radius * profile["subject_y_bias_fraction"])
    paste_x = cx - sw // 2 + x_bias
    paste_y = cy - sh // 2 + y_bias

    top_limit = cy - circle_radius + profile.get("subject_top_padding_px", 8)
    bottom_limit = cy + circle_radius - sh - profile.get("subject_bottom_padding_px", 8)
    paste_y = max(top_limit, min(paste_y, bottom_limit))
    return paste_x, paste_y


def alpha_bbox_at_dest(subject: Image.Image, dest: tuple[int, int]) -> tuple[int, int, int, int] | None:
    bbox = subject.split()[3].getbbox()
    if not bbox:
        return None
    return (
        dest[0] + bbox[0],
        dest[1] + bbox[1],
        dest[0] + bbox[2],
        dest[1] + bbox[3],
    )


def build_qa_overlay(
    template: Image.Image,
    circle_center: tuple[int, int],
    circle_radius: int,
    logo_slot_box: tuple[int, int, int, int],
    rendered_logo_box: tuple[int, int, int, int] | None,
    fallback_text_box: tuple[int, int, int, int] | None,
    subject_box: tuple[int, int, int, int] | None,
) -> Image.Image:
    overlay = template.copy().convert("RGBA")
    draw = ImageDraw.Draw(overlay)

    cx, cy = circle_center
    r = circle_radius
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#ff3b30", width=6)
    draw.rectangle(logo_slot_box, outline="#2f6fed", width=6)

    if rendered_logo_box is not None:
        draw.rectangle(rendered_logo_box, outline="#34c759", width=6)
    if fallback_text_box is not None:
        draw.rectangle(fallback_text_box, outline="#ff9500", width=4)
    if subject_box is not None:
        draw.rectangle(subject_box, outline="#af52de", width=5)

    return overlay


def fit_logo_in_slot(
    logo: Image.Image,
    slot_box: tuple[int, int, int, int],
    profile: dict,
    process_st_logo_width_px: int | None,
) -> tuple[Image.Image, tuple[int, int]]:
    logo = crop_to_subject(logo)
    L, T, R, B = slot_box
    slot_w = R - L
    slot_h = B - T
    lw, lh = logo.size

    scale = min(slot_w / lw, slot_h / lh)
    new_w = max(1, int(lw * scale))
    new_h = max(1, int(lh * scale))

    if process_st_logo_width_px:
        target_w = int(process_st_logo_width_px * profile["logo_target_vs_process_st_logo"])
        target_w = min(target_w, slot_w)
    else:
        target_w = int(slot_w * 0.9)

    if new_w < target_w:
        grow_scale = target_w / lw
        grown_h = int(lh * grow_scale)
        if grown_h <= slot_h:
            new_w = target_w
            new_h = grown_h
    elif new_w > target_w:
        shrink_scale = target_w / lw
        shrunken_h = int(lh * shrink_scale)
        if shrunken_h <= slot_h:
            new_w = int(lw * shrink_scale)
            new_h = shrunken_h

    scaled = logo.resize((new_w, new_h), Image.Resampling.LANCZOS)
    paste_x = L
    paste_y = min(T + profile.get("logo_top_padding_px", 18), B - new_h)
    return scaled, (paste_x, paste_y)


def render_customer_name_fallback(
    canvas: Image.Image,
    customer_name: str,
    logo_slot_box: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    L, T, R, B = logo_slot_box
    slot_w = R - L
    slot_h = B - T

    size = 56
    while size > 24:
        font = load_font(size)
        bbox = font.getbbox(customer_name)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        if text_w <= slot_w and text_h <= slot_h:
            break
        size -= 4

    font = load_font(size)
    bbox = font.getbbox(customer_name)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    text_x = L
    text_y = T + (slot_h - text_h) // 2 - bbox[1]

    draw = ImageDraw.Draw(canvas)
    draw.text((text_x, text_y), customer_name, font=font, fill="#1f2d3d")
    return (text_x, text_y + bbox[1], text_x + text_w, text_y + bbox[3])


def pick_template(template_num: int | None) -> tuple[Path, int]:
    if template_num is not None:
        path = TEMPLATES_DIR / f"t{template_num}.png"
        if path.exists():
            return path, template_num
        print(f"WARN: requested t{template_num}.png not found; falling back to random", file=sys.stderr)

    available = [n for n in TEMPLATE_NUMBERS if (TEMPLATES_DIR / f"t{n}.png").exists()]
    if not available:
        raise RuntimeError(f"no templates found in {TEMPLATES_DIR}")
    chosen = random.choice(available)
    return TEMPLATES_DIR / f"t{chosen}.png", chosen


def compute_circle_margins(
    subject_box: tuple[int, int, int, int] | None,
    circle_center: tuple[int, int],
    circle_radius: int,
) -> dict | None:
    if subject_box is None:
        return None
    left, top, right, bottom = subject_box
    cx, cy = circle_center
    return {
        "left": left - (cx - circle_radius),
        "right": (cx + circle_radius) - right,
        "top": top - (cy - circle_radius),
        "bottom": (cy + circle_radius) - bottom,
    }


def circle_coverage(subject_box: tuple[int, int, int, int] | None, circle_radius: int) -> float | None:
    if subject_box is None:
        return None
    left, top, right, bottom = subject_box
    area = max(0, right - left) * max(0, bottom - top)
    circle_area = 3.14159 * circle_radius * circle_radius
    return area / circle_area


def soft_checks(
    subject_box: tuple[int, int, int, int] | None,
    circle_center: tuple[int, int],
    circle_radius: int,
    profile: dict,
) -> dict:
    margins = compute_circle_margins(subject_box, circle_center, circle_radius)
    coverage = circle_coverage(subject_box, circle_radius)
    if margins is None or coverage is None:
        return {
            "subject_detected": False,
            "coverage_ok": False,
            "left_right_balance_ok": False,
            "edge_clearance_ok": False,
        }

    balance_delta = abs(margins["left"] - margins["right"])
    min_edge = min(margins["left"], margins["right"], margins["top"], margins["bottom"])
    return {
        "subject_detected": True,
        "coverage_ok": coverage >= profile["min_circle_coverage_ratio"],
        "left_right_balance_ok": balance_delta <= profile["max_left_right_balance_delta_px"],
        "edge_clearance_ok": min_edge >= profile["min_edge_clearance_px"],
        "margins": margins,
        "coverage_ratio": round(coverage, 4),
        "left_right_balance_delta_px": balance_delta,
        "min_edge_clearance_px": min_edge,
    }


def main() -> None:
    if len(sys.argv) < 5:
        print(
            "Usage: render_case_study_header.py <subject_url_or_path> <customer_name> "
            "<customer_logo_path_or_'missing'> <output_path> [template_num] [profile_name]",
            file=sys.stderr,
        )
        sys.exit(2)

    subject_src = sys.argv[1]
    customer_name = sys.argv[2]
    logo_arg = sys.argv[3]
    output_path = Path(sys.argv[4])
    template_num = int(sys.argv[5]) if len(sys.argv) > 5 else None
    metadata = load_metadata()
    profile_name = sys.argv[6] if len(sys.argv) > 6 else metadata["default_profile"]
    profile = metadata["profiles"][profile_name]

    template_path, template_used = pick_template(template_num)
    print(f"[render] using template t{template_used}.png")
    print(f"[render] using profile {profile_name}")

    geometry = metadata["geometry"]
    canvas_w = geometry["canvas"]["width"]
    canvas_h = geometry["canvas"]["height"]
    circle_center = (geometry["circle"]["center_x"], geometry["circle"]["center_y"])
    circle_radius = geometry["circle"]["radius"]
    process_st_logo_width_px = geometry.get("process_st_logo", {}).get("width_px")
    logo_slot_box = (
        geometry["logo_slot_box"]["left"],
        geometry["logo_slot_box"]["top"],
        geometry["logo_slot_box"]["right"],
        geometry["logo_slot_box"]["bottom"],
    )

    template = Image.open(template_path).convert("RGBA")
    if template.size != (canvas_w, canvas_h):
        raise RuntimeError(
            f"template {template_path.name} has size {template.size}, expected {(canvas_w, canvas_h)}"
        )

    canvas = template.copy()
    rendered_logo_box: tuple[int, int, int, int] | None = None
    fallback_text_box: tuple[int, int, int, int] | None = None

    print(f"[render] loading B1 subject: {subject_src}")
    subject = load_image(subject_src)
    subject = remove_white_background(subject)
    subject = crop_to_subject(subject)
    print(f"[render]   subject cropped to {subject.size}")
    subject = scale_subject(subject, circle_radius, profile["subject_fill_fraction"])
    print(f"[render]   subject scaled to {subject.size}")
    subject_dest = compute_subject_dest(subject, circle_center, circle_radius, profile)
    subject_box = alpha_bbox_at_dest(subject, subject_dest)
    canvas.alpha_composite(subject, dest=subject_dest)

    if logo_arg == "missing":
        print(f"[render] no logo provided; rendering customer name '{customer_name}' as fallback text")
        fallback_text_box = render_customer_name_fallback(canvas, customer_name, logo_slot_box)
    else:
        print(f"[render] loading customer logo: {logo_arg}")
        logo = load_image(logo_arg)
        scaled_logo, paste_xy = fit_logo_in_slot(logo, logo_slot_box, profile, process_st_logo_width_px)
        print(f"[render]   logo scaled to {scaled_logo.size}, paste at {paste_xy}")
        canvas.alpha_composite(scaled_logo, dest=paste_xy)
        rendered_logo_box = (
            paste_xy[0],
            paste_xy[1],
            paste_xy[0] + scaled_logo.size[0],
            paste_xy[1] + scaled_logo.size[1],
        )

    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    print(f"[render] saved {output_path} ({canvas_w}x{canvas_h})")

    qa_overlay = build_qa_overlay(
        template=template,
        circle_center=circle_center,
        circle_radius=circle_radius,
        logo_slot_box=logo_slot_box,
        rendered_logo_box=rendered_logo_box,
        fallback_text_box=fallback_text_box,
        subject_box=subject_box,
    )
    qa_overlay_path = output_path.with_suffix(".qa.png")
    qa_overlay.convert("RGB").save(qa_overlay_path, "PNG", optimize=True)
    print(f"[render] qa_overlay={qa_overlay_path}")

    hard_checks = {
        "logo_within_slot": (
            rendered_logo_box is None
            or (
                rendered_logo_box[0] >= logo_slot_box[0]
                and rendered_logo_box[1] >= logo_slot_box[1]
                and rendered_logo_box[2] <= logo_slot_box[2]
                and rendered_logo_box[3] <= logo_slot_box[3]
            )
        ),
        "template_size_matches_expected": template.size == (canvas_w, canvas_h),
    }
    soft = soft_checks(subject_box, circle_center, circle_radius, profile)
    hard_all_pass = all(hard_checks.values())
    soft_all_pass = all(
        value for key, value in soft.items() if isinstance(value, bool) and key != "subject_detected"
    )

    qa_payload = {
        "template_used": f"t{template_used}",
        "profile_used": profile_name,
        "canvas_size": {"width": canvas_w, "height": canvas_h},
        "circle": {"center_x": circle_center[0], "center_y": circle_center[1], "radius": circle_radius},
        "logo_slot_box": {
            "left": logo_slot_box[0],
            "top": logo_slot_box[1],
            "right": logo_slot_box[2],
            "bottom": logo_slot_box[3],
        },
        "subject_box": (
            None
            if subject_box is None
            else {
                "left": subject_box[0],
                "top": subject_box[1],
                "right": subject_box[2],
                "bottom": subject_box[3],
            }
        ),
        "rendered_logo_box": (
            None
            if rendered_logo_box is None
            else {
                "left": rendered_logo_box[0],
                "top": rendered_logo_box[1],
                "right": rendered_logo_box[2],
                "bottom": rendered_logo_box[3],
            }
        ),
        "fallback_text_box": (
            None
            if fallback_text_box is None
            else {
                "left": fallback_text_box[0],
                "top": fallback_text_box[1],
                "right": fallback_text_box[2],
                "bottom": fallback_text_box[3],
            }
        ),
        "checks": {
            "hard_all_pass": hard_all_pass,
            "soft_all_pass": soft_all_pass,
            "hard": hard_checks,
            "soft": soft,
        },
    }
    qa_json_path = output_path.with_suffix(".qa.json")
    qa_json_path.write_text(json.dumps(qa_payload, indent=2) + "\n")
    print(f"[render] qa_report={qa_json_path}")
    print(f"[render] template_used=t{template_used}")


if __name__ == "__main__":
    main()
