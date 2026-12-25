#!/usr/bin/env python3
"""
Process a YourCompany blog hero image: crop to 1920x1080 then composite the real company.example logo.

Mirrors the crop_and_resize + composite_logo pattern in the pitch-deck render_engine.

Usage:
    python composite_blog_logo.py <image_url_or_path> <output_path>

Input can be a local file path or an https:// URL (downloaded automatically).
Output is a 1920x1080 PNG with the company.example logo composited top-left.
"""

import sys
import urllib.request
from io import BytesIO
from pathlib import Path
from PIL import Image

VAULT = Path('__HARNESS_HOME__')
# Current logo sourced from company.example/wp-content/themes/yourcompany/images/logo-yourcompany.svg
# The original-logo.png in /original/ is an outdated version with two overlapping parallelograms.
LOGO_PATH = VAULT / 'Efforts/YourCompany/Marketing/Brand/logos/logo-yourcompany-current.png'

# Target blog hero dimensions (16:9, matching pitch-deck standard width)
TARGET_W, TARGET_H = 1920, 1080

# Logo placement (bottom-left, matching live company.example blog posts)
LOGO_HEIGHT   = 45    # px - bottom-left, matching live posts
MARGIN_X      = 40    # px from left edge
MARGIN_Y      = 40    # px from bottom edge


def load_image(source: str) -> Image.Image:
    """Load image from URL or local path, return as RGBA."""
    if source.startswith('http://') or source.startswith('https://'):
        resp = urllib.request.urlopen(source)
        return Image.open(BytesIO(resp.read())).convert('RGBA')
    return Image.open(source).convert('RGBA')


def crop_and_resize(img: Image.Image, target_w: int = TARGET_W, target_h: int = TARGET_H) -> Image.Image:
    """Scale to fill target dimensions then center-crop to exact size.

    Mirrors render_engine.crop_and_resize. For 2528x1696 source to 1920x1080:
      - scale = max(1920/2528, 1080/1696) = max(0.760, 0.637) = 0.760
      - scaled: 1921x1289, then crop 104px top+bottom.
    """
    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    img_scaled = img.resize((new_w, new_h), Image.LANCZOS)

    x_offset = (new_w - target_w) // 2
    y_offset = (new_h - target_h) // 2
    return img_scaled.crop((x_offset, y_offset, x_offset + target_w, y_offset + target_h))


def composite_logo(img: Image.Image) -> Image.Image:
    """Composite the real company.example logo onto the bottom-left of the image.

    Matches live company.example blog post placement.
    Uses PIL alpha_composite for clean transparency handling.
    """
    if not LOGO_PATH.exists():
        raise FileNotFoundError(f'Logo not found: {LOGO_PATH}')

    logo = Image.open(LOGO_PATH).convert('RGBA')
    aspect = logo.width / logo.height
    target_w = int(LOGO_HEIGHT * aspect)
    logo_resized = logo.resize((target_w, LOGO_HEIGHT), Image.LANCZOS)

    x = MARGIN_X
    y = img.height - LOGO_HEIGHT - MARGIN_Y

    result = img.copy()
    result.alpha_composite(logo_resized, (x, y))
    return result


def process_blog_hero(source: str, output_path: str) -> str:
    """Full pipeline: load, crop to 1920x1080, composite logo, save."""
    print(f'Loading: {source}')
    img = load_image(source)
    print(f'Source size: {img.size}')

    print(f'Cropping to {TARGET_W}x{TARGET_H}...')
    img = crop_and_resize(img)
    print(f'Cropped size: {img.size}')

    print('Compositing logo...')
    img = composite_logo(img)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), 'PNG')
    print(f'Saved: {out}')
    return str(out)


def main():
    if len(sys.argv) != 3:
        print('Usage: composite_blog_logo.py <image_url_or_path> <output_path>')
        sys.exit(1)
    process_blog_hero(sys.argv[1], sys.argv[2])


if __name__ == '__main__':
    main()
