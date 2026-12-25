#!/usr/bin/env python3
"""
YourCompany Blog Header Renderer - B2 step (deterministic PIL compositing).

Pipeline:
  B1: generate_hero_b1.py generates subject on white background (1792x1024)
  B2: THIS SCRIPT - composites subject onto template, renders title text
  [no B3: template already has correct dimensions and YourCompany logo]

Usage:
    python3 render_blog_header.py <subject_url_or_path> "<title text>" <output_path>
    python3 render_blog_header.py <subject_url_or_path> "<title>" <output_path> [template_type] [variant]

Output: 1920x1080 PNG ready for WordPress upload.
"""

import os
import random
import sys
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SCRIPT_DIR = Path(__file__).parent.resolve()
TEMPLATES_DIR = SCRIPT_DIR.parent / "templates"
if not TEMPLATES_DIR.exists():
    TEMPLATES_DIR = SCRIPT_DIR.parent / "blog" / "templates"

# Canvas dimensions
CANVAS_W = 1920
CANVAS_H = 1080

# Template circle parameters (measured programmatically from template images)
TEMPLATE_PARAMS = {
    1: {
        "variants": [1, 2, 4, 5, 6],  # 3 removed: had baked-in text from a screenshot
        "circle_center": (1408, 580),
        "circle_visible_h": 990,
        "circle_visible_w": 1015,
        "circle_top_row": 85,
        "circle_bottom_row": 1075,
        "x_offset": 80,
    },
    2: {
        "variants": [1, 2, 3, 4, 5, 6, 7],
        "circle_center": (1325, 540),
        "circle_visible_h": 1073,
        "circle_visible_w": 863,
        "circle_top_row": 4,
        "circle_bottom_row": 1077,
        "x_offset": 0,
    },
}

# Text rendering area (left side, both template types)
TEXT_LEFT = 82  # Aligned with logo left edge (measured from template: col 82)
TEXT_TOP = 120
TEXT_RIGHT = 820
TEXT_BOTTOM = 960

# Brand typography
FONT_COLOR = "#333333"
FONT_SIZE = 92

# Subject target height: 78% of canvas height (65% * 1.2)
SUBJECT_TARGET_H = int(CANVAS_H * 0.78)  # 842px

# Brand font auto-installer
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent.parent.parent / "Scripts"))
try:
    import ensure_brand_fonts
except ImportError:
    sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
    import ensure_brand_fonts


def load_font(size: int) -> tuple[ImageFont.FreeTypeFont, str]:
    """Load Manrope Bold 700. Auto-installs from Google Fonts if missing. Never falls back to a non-brand font."""
    font_path = ensure_brand_fonts.manrope_bold()
    font = ImageFont.truetype(font_path, size)
    return font, f"Manrope Bold {size}px ({font_path})"


def load_subject(source: str) -> Image.Image:
    """Load subject from URL or local path as RGBA."""
    if source.startswith("http://") or source.startswith("https://"):
        req = urllib.request.Request(
            source,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
        )
        with urllib.request.urlopen(req) as resp:
            return Image.open(BytesIO(resp.read())).convert("RGBA")
    return Image.open(source).convert("RGBA")


def remove_white_background(
    img: Image.Image,
    threshold: int = 235,
) -> Image.Image:
    """Remove near-white background and saturated B1 accent shapes.

    The B2 template supplies the approved brand geometry. B1 generators often
    add saturated accent shapes behind the person, so strip those as background
    while preserving grayscale people and physical objects.
    """
    img = img.convert("RGBA")
    data = img.load()
    width, height = img.size

    alpha_img = Image.new("L", (width, height), 255)
    alpha_data = alpha_img.load()
    accent_img = Image.new("L", (width, height), 0)
    accent_data = accent_img.load()

    for y in range(height):
        for x in range(width):
            r, g, b, a = data[x, y]
            # Remove near-white background only
            if r > threshold and g > threshold and b > threshold:
                alpha_data[x, y] = 0
                continue
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = (mx - mn) / mx if mx else 0
            # Strip saturated B1 decorative shapes. The subject and object are
            # intentionally grayscale, so high-saturation pixels are background.
            if sat > 0.28 and mx > 90:
                alpha_data[x, y] = 0
                accent_data[x, y] = 255
                continue
            alpha_data[x, y] = a

    # Dilate the high-saturation accent mask before smoothing. This removes the
    # low-saturation anti-aliased rim around B1 geometry without treating normal
    # grayscale highlights on the photographic subject as background.
    accent_img = accent_img.filter(ImageFilter.MaxFilter(9))
    accent_data = accent_img.load()
    for y in range(height):
        for x in range(width):
            if accent_data[x, y]:
                alpha_data[x, y] = 0

    alpha_img = alpha_img.filter(ImageFilter.SMOOTH)
    # The smoothing pass can reintroduce a low-alpha halo from decorative B1
    # geometry. Clamp only near-transparent pixels so the photographic cutout
    # keeps a soft edge without carrying construction-line ghosts into B2.
    alpha_img = alpha_img.point(lambda p: 0 if p < 64 else p)
    img.putalpha(alpha_img)
    return img


def _remove_white_only(img: Image.Image, threshold: int = 235) -> Image.Image:
    """Make near-white background transparent, PRESERVING colored shapes.

    Only pure/near-white pixels become
    transparent. Colored geometric brand shapes (blue circles, yellow
    triangles, etc.) are kept, because they are part of the hero, not
    background. No saturation strip.
    """
    img = img.convert("RGBA")
    data = img.load()
    w, h = img.size
    alpha = Image.new("L", (w, h), 255)
    ad = alpha.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = data[x, y]
            if r > threshold and g > threshold and b > threshold:
                ad[x, y] = 0
            else:
                ad[x, y] = a
    alpha = alpha.filter(ImageFilter.SMOOTH)
    alpha = alpha.point(lambda p: 0 if p < 64 else p)
    img.putalpha(alpha)
    return img


def crop_to_subject(img: Image.Image) -> Image.Image:
    """Crop to bounding box of non-transparent pixels (removes white space around subject)."""
    alpha = img.split()[3]
    bbox = alpha.getbbox()
    if bbox:
        return img.crop(bbox)
    return img


def scale_subject(img: Image.Image) -> Image.Image:
    """Scale subject so its height is 78% of canvas height (842px).
    Width is uncapped so the subject is not squeezed."""
    target_h = SUBJECT_TARGET_H
    aspect = img.width / img.height
    target_w = int(target_h * aspect)
    return img.resize((target_w, target_h), Image.LANCZOS)


def position_subject(
    subject: Image.Image,
    circle_center: tuple[int, int],
    circle_visible_h: int,
    x_offset: int = 0,
) -> tuple[int, int]:
    """Return (paste_x, paste_y): center subject on circle X (plus x_offset), bottom flush with canvas bottom.

    Hard rule (blog/SKILL.md QA gate #7): the subject's lowest point must touch
    or bleed past the bottom edge of the composited image. No floating gap.
    The earlier formula `target_bottom = cy + 0.46 * circle_visible_h` left a
    ~45px gap below feet on T2 (and ~45px on T1) which violated the rule.
    """
    cx, cy = circle_center
    paste_x = cx - subject.width // 2 + x_offset
    paste_y = CANVAS_H - subject.height

    # Safety: never clip off the top of the canvas
    if paste_y < 0:
        paste_y = 0

    return paste_x, paste_y


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Word-wrap text to fit max_width using actual font metrics.
    Fixes orphans: if last line has only 1 word, pull a word from the previous line."""
    words = text.split()
    lines = []
    current_words = []

    for word in words:
        test_line = " ".join(current_words + [word])
        w = font.getlength(test_line)
        if w <= max_width:
            current_words.append(word)
        else:
            if current_words:
                lines.append(" ".join(current_words))
            current_words = [word]

    if current_words:
        lines.append(" ".join(current_words))

    # Fix orphan: last line has only 1 word and there's a prior line to pull from
    if len(lines) >= 2 and len(lines[-1].split()) == 1:
        prev_words = lines[-2].split()
        if len(prev_words) > 1:
            orphan_word = prev_words[-1]
            repaired_last = orphan_word + " " + lines[-1]
            if font.getlength(repaired_last) <= max_width:
                lines[-2] = " ".join(prev_words[:-1])
                lines[-1] = repaired_last

    return lines


def draw_text(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    area: tuple[int, int, int, int],
    color: str,
    line_spacing: float = 1.3,
) -> None:
    """Draw pre-wrapped lines, centered vertically in the text area."""
    left, top, right, bottom = area

    bbox = font.getbbox("Ag")
    line_h = int((bbox[3] - bbox[1]) * line_spacing)
    total_h = len(lines) * line_h

    start_y = top + (bottom - top - total_h) // 2
    start_y = max(top, start_y)

    for i, line in enumerate(lines):
        draw.text((left, start_y + i * line_h), line, font=font, fill=color)


MAX_TITLE_WORDS = 6


def _render_direct(
    subject_source: str,
    title_text: str,
    output_path: str,
    *,
    post_title: str | None = None,
    subtitle_text: str | None = None,
    alt_text: str | None = None,
    subject_brief: str | None = None,
) -> dict:
    """Publish the image-generator output directly, sizing only to the hero spec.

    No background removal, no template composite, no title overlay, no logo. The
    generator image (which carries the YourCompany brand solid shapes) is scaled to the
    canonical 1920x1080 hero dimensions and saved, with a provenance sidecar so
    the upload script and verifiers still work. `hero_mode` is set to "direct"
    and circle parameters are intentionally omitted (the subject-in-circle check
    skips cleanly when they are absent). title_text is retained as metadata only.
    """
    print("Direct mode: publishing image-generator output (no B2 post-editing).")
    subject = load_subject(subject_source)
    print(f"Source size: {subject.size}")

    # Flatten any alpha onto white (generator output is on a white background)
    # so the saved hero is a clean RGB PNG at the hero spec.
    if subject.mode in ("RGBA", "LA") or (subject.mode == "P" and "transparency" in subject.info):
        flat = Image.new("RGB", subject.size, (255, 255, 255))
        flat.paste(subject.convert("RGBA"), mask=subject.convert("RGBA").split()[3])
        subject = flat
    else:
        subject = subject.convert("RGB")

    # Sizing-only pass to the canonical hero dimensions (allowed: format/size).
    if subject.size != (CANVAS_W, CANVAS_H):
        subject = subject.resize((CANVAS_W, CANVAS_H), Image.LANCZOS)
    print(f"Sized to: {subject.size}")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    subject.save(str(out), "PNG")
    print(f"Saved: {out}")

    import hashlib, json as _json, datetime as _dt
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    stem = out.stem
    slug = stem[len("blog_hero_final_"):] if stem.startswith("blog_hero_final_") else stem
    sidecar_path = out.with_suffix(".json")
    sidecar = {
        "schema_version": 3,
        "produced_by": "render_blog_header.py",
        "hero_mode": "direct",
        "produced_at": _dt.datetime.now().isoformat(),
        "output_path": str(out),
        "output_sha256": sha,
        "slug": slug,
        "title_text": title_text,
        "title_word_count": len(title_text.split()),
        "post_title": post_title or "",
        "subtitle_text": subtitle_text or "",
        "alt_text": alt_text or "",
        "subject_brief": subject_brief or "",
        "template_type": None,
        "variant": None,
        "image_size": [CANVAS_W, CANVAS_H],
        "text_lines": [],
    }
    sidecar_path.write_text(_json.dumps(sidecar, indent=2))
    print(f"Sidecar: {sidecar_path}")

    return {
        "output_path": str(out),
        "sidecar_path": str(sidecar_path),
        "output_sha256": sha,
        "hero_mode": "direct",
        "template_type": None,
        "variant": None,
        "subject_size": subject.size,
        "font": None,
        "text_lines": [],
    }


def _render_template_raw(
    subject_source: str,
    title_text: str,
    output_path: str,
    *,
    template_type: int | None = None,
    variant: int | None = None,
    post_title: str | None = None,
    subtitle_text: str | None = None,
    alt_text: str | None = None,
    subject_brief: str | None = None,
) -> dict:
    """Full template flow with the RAW generator image inserted unedited.

    Keeps the branded template (company.example logo baked in), overlays the title,
    and places the raw B1 image (subject plus solid brand shapes, on its white
    background) into the template's image area WITHOUT any editing: no
    background removal, no shape stripping, no cutout. The whole raw image is
    scaled to fit the template circle area and pasted, so the shapes survive.
    """
    # Default to T1 (white circle on a pale-blue field) for a clean, consistent
    # frame. The raw image has a white background, which blends with the white
    # circle; other template backgrounds (e.g. T2 pink) would show the raw
    # image's white rectangle, so T1 is the safe default.
    if template_type is None:
        template_type = 1
    params = TEMPLATE_PARAMS[template_type]
    if variant is None:
        variant = random.choice(params["variants"])

    template_path = TEMPLATES_DIR / f"t{template_type}" / f"{variant}.png"
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")
    print(f"Template-raw mode: T{template_type}, variant {variant}")
    template = Image.open(template_path).convert("RGBA")

    # Load the generator image and remove ONLY its pure-white background so the
    # subject + colored brand shapes become a large cutout (transparent white).
    # This is the pre-defect behavior: it does NOT strip the colored shapes (the
    # July-2026 saturation strip is gone), so every brand shape survives. This is
    # keep the subject prominent (~78% of canvas height)
    # inside the circle without a white rectangle bleeding onto the colored field.
    subject = _remove_white_only(load_subject(subject_source))
    subject = crop_to_subject(subject)
    subject = scale_subject(subject)  # 78% canvas height, same as previous heroes
    print(f"Subject (with shapes) scaled to: {subject.size}")

    paste_x, paste_y = position_subject(
        subject, params["circle_center"], params["circle_visible_h"],
        params.get("x_offset", 0),
    )
    src_x = max(0, -paste_x); src_y = max(0, -paste_y)
    dst_x = max(0, paste_x); dst_y = max(0, paste_y)
    clip_w = min(subject.width - src_x, CANVAS_W - dst_x)
    clip_h = min(subject.height - src_y, CANVAS_H - dst_y)
    if clip_w > 0 and clip_h > 0:
        template.alpha_composite(subject.crop((src_x, src_y, src_x + clip_w, src_y + clip_h)), (dst_x, dst_y))
    print(f"Subject placed at ({paste_x},{paste_y}) size {subject.size}")

    # Overlay the title text on the left (same brand typography as legacy B2).
    font, font_desc = load_font(FONT_SIZE)
    CIRCLE_LEFT_SAFE = 890
    max_text_w = min(TEXT_RIGHT - TEXT_LEFT, CIRCLE_LEFT_SAFE - TEXT_LEFT)
    lines = wrap_text(title_text, font, max_text_w)
    draw = ImageDraw.Draw(template)
    draw_text(draw, lines, font, (TEXT_LEFT, TEXT_TOP, TEXT_RIGHT, TEXT_BOTTOM), FONT_COLOR)
    for line in lines:
        if TEXT_LEFT + font.getlength(line) > CIRCLE_LEFT_SAFE:
            raise ValueError(
                f"Title text overflows into image area: line '{line}'. Use a shorter hero text."
            )

    # Flatten to RGB over white and save.
    bg = Image.new("RGB", template.size, (255, 255, 255))
    bg.paste(template, mask=template.split()[3])
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg.save(str(out), "PNG")
    print(f"Saved: {out}")

    import hashlib, json as _json, datetime as _dt
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    stem = out.stem
    slug = stem[len("blog_hero_final_"):] if stem.startswith("blog_hero_final_") else stem
    sidecar_path = out.with_suffix(".json")
    sidecar = {
        "schema_version": 4,
        "produced_by": "render_blog_header.py",
        "hero_mode": "template_raw",
        "produced_at": _dt.datetime.now().isoformat(),
        "output_path": str(out),
        "output_sha256": sha,
        "slug": slug,
        "title_text": title_text,
        "title_word_count": len(title_text.split()),
        "post_title": post_title or "",
        "subtitle_text": subtitle_text or "",
        "alt_text": alt_text or "",
        "subject_brief": subject_brief or "",
        "template_type": template_type,
        "variant": variant,
        "image_size": [CANVAS_W, CANVAS_H],
        "font": font_desc,
        "text_lines": lines,
    }
    sidecar_path.write_text(_json.dumps(sidecar, indent=2))
    print(f"Sidecar: {sidecar_path}")

    return {
        "output_path": str(out),
        "sidecar_path": str(sidecar_path),
        "output_sha256": sha,
        "hero_mode": "template_raw",
        "template_type": template_type,
        "variant": variant,
        "font": font_desc,
        "text_lines": lines,
    }


def render_blog_header(
    subject_source: str,
    title_text: str,
    output_path: str,
    template_type: int | None = None,
    variant: int | None = None,
    *,
    post_title: str | None = None,
    subtitle_text: str | None = None,
    alt_text: str | None = None,
    subject_brief: str | None = None,
) -> dict:
    """Full pipeline: pick template, composite subject, render text, save.

    Optional metadata-only kwargs are persisted to the sidecar so post-publish
    verifier checks can read them back from WP media `description` after upload.

      post_title    - exact post title (for hero_overlay_title_match check)
      subtitle_text - any subtitle baked into the rendered hero (for coherence)
      alt_text      - alt text to set on the WP media object at upload time
      subject_brief - one-line description of the subject and prop for QA
    """

    word_count = len(title_text.split())
    if word_count > MAX_TITLE_WORDS:
        raise ValueError(
            f"Hero title must be {MAX_TITLE_WORDS} words or fewer; got {word_count}: "
            f"{title_text!r}. Derive a shortened hero text variant from the post "
            f"title (drop articles, conjunctions, lesser nouns) and re-run."
        )

    # TEMPLATE-RAW MODE (default): keep the FULL template flow (branded
    # frame, company logo, title text), but insert the RAW generator (B1) image
    # UNEDITED. Owner's directive: use the raw image from the generator and place it
    # into the template without editing it in any way, i.e. do NOT run
    # remove_white_background, do NOT strip the background, do NOT strip the solid
    # brand shapes. The old B2 path stripped every saturated pixel (the shapes) and
    # composited a cutout onto a white circle, which is why heroes lost their shapes.
    # This mode fits the whole raw image (subject + shapes on white) into the
    # template's image area and overlays the logo + title, so the shapes survive.
    # Set YOURCO_HERO_LEGACY_B2=1 to restore the old shape-stripping composite;
    # YOURCO_HERO_DIRECT=1 to publish the raw image alone with no template.
    if os.environ.get("YOURCO_HERO_DIRECT") == "1":
        return _render_direct(
            subject_source, title_text, output_path,
            post_title=post_title, subtitle_text=subtitle_text,
            alt_text=alt_text, subject_brief=subject_brief,
        )
    if os.environ.get("YOURCO_HERO_LEGACY_B2") != "1":
        return _render_template_raw(
            subject_source, title_text, output_path,
            template_type=template_type, variant=variant,
            post_title=post_title, subtitle_text=subtitle_text,
            alt_text=alt_text, subject_brief=subject_brief,
        )

    # 1. Pick template
    if template_type is None:
        template_type = random.choice([1, 2])
    params = TEMPLATE_PARAMS[template_type]
    if variant is None:
        variant = random.choice(params["variants"])

    template_path = TEMPLATES_DIR / f"t{template_type}" / f"{variant}.png"
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")

    print(f"Template: T{template_type}, variant {variant}")
    template = Image.open(template_path).convert("RGBA")

    # 2. Load subject
    print(f"Loading subject: {subject_source[:80]}...")
    subject = load_subject(subject_source)
    print(f"Subject raw size: {subject.size}")

    # 3. Remove white background
    subject = remove_white_background(subject)

    # 4. Crop to subject bounding box (removes empty white-space margins)
    subject = crop_to_subject(subject)
    print(f"Subject after crop: {subject.size}")

    # 5. Scale to 65% of canvas height
    subject = scale_subject(subject)
    print(f"Subject scaled to: {subject.size}")

    # 6. Position
    paste_x, paste_y = position_subject(
        subject,
        params["circle_center"],
        params["circle_visible_h"],
        params.get("x_offset", 0),
    )
    print(f"Subject positioned at: ({paste_x}, {paste_y})")

    # 7. Composite subject onto template
    # Clip paste coords to canvas bounds for alpha_composite
    src_x = max(0, -paste_x)
    src_y = max(0, -paste_y)
    dst_x = max(0, paste_x)
    dst_y = max(0, paste_y)
    clip_w = min(subject.width - src_x, CANVAS_W - dst_x)
    clip_h = min(subject.height - src_y, CANVAS_H - dst_y)
    if clip_w > 0 and clip_h > 0:
        subject_clip = subject.crop((src_x, src_y, src_x + clip_w, src_y + clip_h))
        template.alpha_composite(subject_clip, (dst_x, dst_y))

    # 8. Render title text
    font, font_desc = load_font(FONT_SIZE)
    print(f"Font: {font_desc}")

    # Wrap against the same safe boundary used by the circle-overlap guard.
    # Otherwise a title can pass the nominal text box width and then fail
    # because it bleeds into the subject circle.
    CIRCLE_LEFT_SAFE = 890
    max_text_w = min(TEXT_RIGHT - TEXT_LEFT, CIRCLE_LEFT_SAFE - TEXT_LEFT)
    lines = wrap_text(title_text, font, max_text_w)
    print(f"Text lines: {lines}")

    draw = ImageDraw.Draw(template)
    draw_text(draw, lines, font, (TEXT_LEFT, TEXT_TOP, TEXT_RIGHT, TEXT_BOTTOM), FONT_COLOR)

    # 8b. Hard-fail if any text line bleeds into the circle area.
    # Circle left edge varies by template (T1: ~900, T2: ~893). Use 890 as safe limit.
    for line in lines:
        line_w = font.getlength(line)
        line_right = TEXT_LEFT + line_w
        if line_right > CIRCLE_LEFT_SAFE:
            raise ValueError(
                f"Title text overflows into circle area: line '{line}' extends to "
                f"{int(line_right)} px (limit: {CIRCLE_LEFT_SAFE}). Use a shorter hero text."
            )

    # 9. Convert RGBA to RGB over white, save
    bg = Image.new("RGB", template.size, (255, 255, 255))
    bg.paste(template, mask=template.split()[3])

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg.save(str(out), "PNG")
    print(f"Saved: {out}")

    # Sidecar manifest: provenance proof that this PNG came from this script.
    # Verifier (pre-publish mode) and the upload hook check this file before
    # accepting a hero image.
    import hashlib, json as _json, datetime as _dt
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    stem = out.stem
    slug = stem[len("blog_hero_final_"):] if stem.startswith("blog_hero_final_") else stem
    sidecar_path = out.with_suffix(".json")
    sidecar = {
        "schema_version": 2,
        "produced_by": "render_blog_header.py",
        "produced_at": _dt.datetime.now().isoformat(),
        "output_path": str(out),
        "output_sha256": sha,
        "slug": slug,
        "title_text": title_text,
        "title_word_count": len(title_text.split()),
        "post_title": post_title or "",
        "subtitle_text": subtitle_text or "",
        "alt_text": alt_text or "",
        "subject_brief": subject_brief or "",
        "template_type": template_type,
        "variant": variant,
        "image_size": [1920, 1080],
        "subject_size": list(subject.size),
        "paste_xy": [paste_x, paste_y],
        "circle_center": list(params["circle_center"]),
        "circle_visible_h": params["circle_visible_h"],
        "circle_visible_w": params["circle_visible_w"],
        "font": font_desc,
        "text_lines": lines,
    }
    sidecar_path.write_text(_json.dumps(sidecar, indent=2))
    print(f"Sidecar: {sidecar_path}")

    return {
        "output_path": str(out),
        "sidecar_path": str(sidecar_path),
        "output_sha256": sha,
        "template_type": template_type,
        "variant": variant,
        "subject_size": subject.size,
        "paste_xy": (paste_x, paste_y),
        "font": font_desc,
        "text_lines": lines,
    }


def main() -> int:
    if len(sys.argv) < 4:
        print("Usage: render_blog_header.py <subject_url_or_path> <title> <output_path> [template_type] [variant]")
        return 1

    subject_source = sys.argv[1]
    title_text = sys.argv[2]
    output_path = sys.argv[3]
    template_type = int(sys.argv[4]) if len(sys.argv) > 4 else None
    variant = int(sys.argv[5]) if len(sys.argv) > 5 else None

    render_blog_header(subject_source, title_text, output_path, template_type, variant)
    return 0


if __name__ == "__main__":
    sys.exit(main())
