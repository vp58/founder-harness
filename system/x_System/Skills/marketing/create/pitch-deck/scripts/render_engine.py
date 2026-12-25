"""
Pitch-Deck Render Engine - canonical reusable module for deck generation.

All deck generation scripts should import from this module instead of
reimplementing image generation, cropping, logo compositing, PDF assembly,
or Drive upload. This is the single source of truth for these operations.

Usage:
    from render_engine import (
        load_api_key, generate_image, crop_and_resize,
        composite_logo, assemble_pdf, upload_to_drive,
        sample_bg_color, check_slide_qa, run_qa_gate,
        format_content_items, format_metrics, count_items,
        build_slide_prompt, PROMPT_TEMPLATES,
    )

    # run_qa_gate checks (7 total):
    #   1. Black slide detection (generation failure)
    #   2. Dimensions (1920x1080)
    #   3. Theme-contract background consistency
    #   4. Theme-contract image-style enforcement
    #   5. Top margin >= 120px
    #   6. Bottom margin >= 60px (text zone only)
    #   7. Left margin >= 80px
"""

import base64
import json
import os
import re
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import requests
from PIL import Image

VAULT = Path('__HARNESS_HOME__')

# Logo asset paths by product
LOGO_ASSETS = {
    'yourco': {
        'light_bg': VAULT / 'Efforts/YourCompany/Marketing/Brand/logos/logo-yourcompany-current.png',
        'dark_bg': VAULT / 'Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png',
    },
    'service': {
        'light_bg': VAULT / 'Efforts/OldProduct/Marketing/Brand/logos/original/original-logo.png',
        'dark_bg': VAULT / 'Efforts/OldProduct/Marketing/Brand/logos/original/original-logo-white.png',
    },
}

# Logo placement by product and slide class.
# Title and closing slides may override the default anchor per theme grammar.
# For YourCompany, title and closing slides now default to the same reliable top-right
# anchor as body slides. Older bookend-specific bottom-corner anchors assumed a
# dedicated dark color field that is no longer guaranteed once the theme allows
# more integrated photographic compositions.
LOGO_PLACEMENT = {
    'yourco': {
        'anchor': 'top-right',
        'title_anchor': 'top-right',
        'closing_anchor': 'top-right',
        'title_height': 72,
        'body_height': 48,
        'edge_margin': 51,
        'text_clearance': 34,
    },
    'service': {
        'anchor': 'top-right',
        'title_height': 51,
        'body_height': 32,
        'edge_margin': 51,
        'text_clearance': 34,
    },
}

# Model daisy chain, priority order.
# The deck needs a model that supports the custom 2048x1152 native size. That
# constraint is expressed in the image skill config, not here. These names are
# kept only so old call sites that pass a chain keep importing; generate_image
# ignores them.
DECK_MODEL_CHAIN = []
MODEL_CHAIN = []

# The deck model supports custom resolutions with these constraints:
#   both edges multiples of 16, max edge 3840, aspect ratio max 3:1,
#   total pixels between 655,360 and 8,294,400 (2K+ is flagged experimental).
# 2048x1152 is exact 16:9, both edges multiples of 16 (128 and 72),
# total 2,359,296 pixels (under the 2K experimental flag), and native
# landscape for presentation decks.
#
# HARD RULE: no post-production manipulation of slide images is permitted
# beyond the logo composite. If an error appears in an image, the image is
# regenerated from scratch. Never cropped, resized, padded, filtered,
# or otherwise post-processed to hide a generation defect.
DECK_W, DECK_H = 2048, 1152

# ---------------------------------------------------------------------------
# Margin Rule, prepended to every slide prompt automatically
# ---------------------------------------------------------------------------
# Rationale: slides are generated at native 2048x1152 by the image skill with
# zero post-production beyond the logo composite. These margin rules exist
# for two reasons only: (1) professional breathing room as a design
# preference, and (2) compensating for the model's documented edge-bias
# (it tends to render text flush to the top and left edges even on
# presentation layouts). They are NOT defensive buffer against a crop;
# there is no crop. Uses design language, not pixel coordinates, because
# image models do not reason about canvas coordinates.

DEFAULT_MARGIN_RULE = """\
PRESENTATION SLIDE LAYOUT, PROFESSIONAL DESIGN STANDARDS

This is a premium 16:9 landscape professional presentation slide \
rendered at 2048 by 1152 pixels native. Apply these design rules without \
exception:

TOP BREATHING ROOM: The top of the slide has deliberate, generous empty \
background space. No headline, text, or visual element appears in the top \
strip. Think of it as a matte border. Content floats beneath a clear band \
of background color. The headline begins approximately one-fifth of the \
way down from the top edge, never at or near the top.

BOTTOM BREATHING ROOM: The bottom of the slide is equally clear. All \
content ends before the bottom strip. The slide never looks cut off at \
the bottom. There is always visible empty background below the last item.

SIDE MARGINS: Content has substantial left and right margins. Nothing \
crowds the edges. The slide breathes generously on all four sides.

FONT SIZING: If this slide has several content items, use a conservative \
font size so every item fits comfortably without approaching the bottom \
edge. Smaller text that is fully visible is always better than larger \
text that is clipped.\
"""

# Backward-compatibility alias for older deck scripts and docs that still
# import/use MARGIN_RULE directly.
MARGIN_RULE = DEFAULT_MARGIN_RULE


def _default_logo_contract(product=None):
    if not product:
        return {'enabled': False}

    assets = LOGO_ASSETS.get(product)
    placement = LOGO_PLACEMENT.get(product)
    if not assets or not placement:
        raise ValueError(f'Unknown product for logo compositing: {product}')

    return {
        'enabled': True,
        'light_bg': str(assets['light_bg']),
        'dark_bg': str(assets.get('dark_bg', assets['light_bg'])),
        'anchor': placement.get('anchor', 'top-right'),
        'title_anchor': placement.get('title_anchor', placement.get('anchor', 'top-right')),
        'closing_anchor': placement.get('closing_anchor', placement.get('anchor', 'top-right')),
        'title_height': placement.get('title_height', 80),
        'body_height': placement.get('body_height', 45),
        'edge_margin': placement.get('edge_margin', 48),
        'text_clearance': placement.get('text_clearance', 32),
    }


def _default_qa_contract(product=None):
    if product == 'yourco':
        return {
            'background_mode': 'light_corners',
            'background_corner_min_rgb': 240,
            'enforce_monochrome_image_zone': True,
            'image_zone_saturation_threshold': 0.15,
            'allow_full_bleed': True,
            'top_margin_min': 128,
            'bottom_margin_min': 64,
            'left_margin_min': 85,
            'content_threshold': 45,
        }

    return {
        'background_mode': 'none',
        'background_corner_min_rgb': 200,
        'enforce_monochrome_image_zone': False,
        'image_zone_saturation_threshold': 0.15,
        'allow_full_bleed': True,
        'top_margin_min': 120,
        'bottom_margin_min': 60,
        'left_margin_min': 80,
        'content_threshold': 45,
    }


def resolve_deck_contract(outline=None, product=None):
    """Resolve the structural deck contract from outline + product defaults."""
    outline = outline or {}
    theme_contract = outline.get('theme_contract') or {}
    prompt_rules = theme_contract.get('prompt_rules') or {}

    contract = {
        'logo': _default_logo_contract(product),
        'qa': _default_qa_contract(product),
        'prompt_rules': {
            'margin_rule': prompt_rules.get('margin_rule', DEFAULT_MARGIN_RULE),
            'templates': prompt_rules.get('templates', {}),
        },
    }

    for section in ('logo', 'qa'):
        overrides = theme_contract.get(section) or {}
        if overrides:
            contract[section].update(overrides)

    return contract


# ---------------------------------------------------------------------------
# API Key Loading
# ---------------------------------------------------------------------------

def load_api_key(provider=None):
    """Deprecated preflight shim.

    Credentials belong to THE image generation skill. This only confirms that
    some configured provider is usable, so the old deck renderers that called it
    as a preflight keep working. It never returns or handles a key.
    """
    sys.path.insert(0, str(VAULT / 'x_System/Skills/marketing/create/image/scripts'))
    import image_provider
    status = image_provider.check()
    if not any(v.get('credentials') == 'present'
               for v in status['providers'].values()):
        raise RuntimeError(
            'No image provider has usable credentials. Fix them via the image '
            'skill config and the Keychain names it lists.'
        )
    return True


# ---------------------------------------------------------------------------
# Image Generation (Daisy Chain)
# ---------------------------------------------------------------------------

def generate_image(prompt, models=None, size=None, quality='high',
                   timeout=240, retry_delay=3):
    """Generate a deck image through THE image generation skill.

    Provider, model and fallback order live in the image skill config at
    x_System/Skills/marketing/create/image/config/image_config.json. This engine
    names none of them. `models` is accepted for call-site compatibility and is
    ignored.

    Returns (raw_bytes, provider). Raises RuntimeError if the chain fails.
    """
    if size is None:
        size = f'{DECK_W}x{DECK_H}'
    sys.path.insert(0, str(VAULT / 'x_System/Skills/marketing/create/image/scripts'))
    from image_provider import generate_bytes
    raw, provider = generate_bytes(prompt, size=size, quality=quality,
                                   timeout=timeout, assert_size=False,
                                   caller='render_engine.py')
    return raw, provider


# ---------------------------------------------------------------------------
# Load Generated Image (NO post-production beyond logo composite)
# ---------------------------------------------------------------------------
#
# HARD RULE: raw API output is loaded as-is. No crop, no resize, no pad.
# If the returned image is not at the native deck dimensions, it is
# regenerated, never scaled. The only permitted post-production is the
# logo composite in composite_logo().

def load_generated_image(raw_bytes, expected_w=DECK_W, expected_h=DECK_H):
    """Load raw API bytes into a PIL image without any post-production.

    Raises RuntimeError if the image is not at the expected native
    dimensions. The caller is expected to regenerate the slide in that
    case, not scale or crop.

    Args:
        raw_bytes: Raw image bytes from the image-generation API.
        expected_w: Expected width in pixels (default DECK_W).
        expected_h: Expected height in pixels (default DECK_H).

    Returns:
        PIL.Image.Image in RGBA mode at exactly expected_w x expected_h.
    """
    img = Image.open(BytesIO(raw_bytes)).convert('RGBA')
    src_w, src_h = img.size
    if src_w != expected_w or src_h != expected_h:
        raise RuntimeError(
            f'Generated image dimensions {src_w}x{src_h} do not match the '
            f'expected native deck dimensions {expected_w}x{expected_h}. '
            f'Post-production crop/resize is forbidden; regenerate the slide.'
        )
    return img


def crop_and_resize(raw_bytes, target_w=DECK_W, target_h=DECK_H):
    """Deprecated. Post-production crop/resize is forbidden.

    Retained only as a hard-failing shim so legacy callers fail loudly
    instead of silently cropping slide content. Any caller that needs to
    produce slide images must switch to load_generated_image() and
    regenerate on dimension mismatch.
    """
    raise RuntimeError(
        'crop_and_resize() is forbidden. Use load_generated_image(). '
        'If the API returned an image at a different size than the deck '
        'native target (2048x1152), regenerate the slide. Do not crop or '
        'resize generated slide content.'
    )


# ---------------------------------------------------------------------------
# Logo Compositing
# ---------------------------------------------------------------------------

def composite_logo(img, product='yourco', slide_type='content', deck_contract=None):
    """Composite the real brand logo onto a slide image.

    Args:
        img: PIL.Image.Image (RGBA) of the slide.
        product: configured product slug (e.g. 'yourcompany' or 'yourproduct').
        slide_type: 'title', 'closing', or 'content' (anything else = body).

    Returns:
        PIL.Image.Image with logo composited.
    """
    contract = deck_contract or resolve_deck_contract(product=product)
    logo_contract = contract.get('logo', {})
    if not logo_contract.get('enabled', True):
        return img.copy()

    is_title = slide_type in ('title', 'closing')
    target_h = logo_contract['title_height'] if is_title else logo_contract['body_height']

    light_path = Path(logo_contract.get('light_bg', ''))
    dark_path_raw = logo_contract.get('dark_bg')
    dark_path = Path(dark_path_raw) if dark_path_raw else None

    # Provisional size with the light asset to know the logo footprint
    if not light_path.exists():
        raise FileNotFoundError(f'Logo asset not found: {light_path}')
    probe = Image.open(light_path).convert('RGBA')
    aspect = probe.width / probe.height
    target_w = int(target_h * aspect)
    margin = logo_contract['edge_margin']

    # Resolve the anchor per slide type. Themes may override title/closing
    # anchor separately from body slides, but the default YourCompany behavior is now
    # top-right across all slide classes because it is more robust when title
    # and closing artwork becomes integrated and atmospheric.
    if slide_type == 'title':
        anchor = logo_contract.get('title_anchor', logo_contract.get('anchor', 'top-right'))
    elif slide_type == 'closing':
        anchor = logo_contract.get('closing_anchor', logo_contract.get('anchor', 'top-right'))
    else:
        anchor = logo_contract.get('anchor', 'top-right')

    if anchor == 'top-right':
        x = img.width - target_w - margin
        y = margin
    elif anchor == 'top-left':
        x = margin
        y = margin
    elif anchor == 'bottom-right':
        x = img.width - target_w - margin
        y = img.height - target_h - margin
    elif anchor == 'bottom-left':
        x = margin
        y = img.height - target_h - margin
    else:
        x = margin
        y = margin

    # Sample the patch under the logo footprint and choose variant by brightness.
    # Themes can tune the threshold via logo_contract['variant_threshold'] (default
    # 128). Photographic customer-world themes like customer-palette raise this to
    # ~160 so medium-dark scenes (dusk, overcast, interiors) get the legible white
    # logo instead of a dark logo that fades into the scene. Themes can also force
    # a specific variant via logo_contract['force_variant'] = 'white' | 'dark'.
    rgb = img.convert('RGB')
    patch = rgb.crop((x, y, x + target_w, y + target_h))
    px = patch.resize((1, 1), Image.LANCZOS).getpixel((0, 0))
    brightness = (px[0] + px[1] + px[2]) / 3.0
    forced = (logo_contract.get('force_variant') or '').strip().lower()
    variant_threshold = float(logo_contract.get('variant_threshold', 128))
    if forced in ('dark', 'light', 'white'):
        use_dark_bg_variant = (forced in ('dark', 'white')) and dark_path is not None and dark_path.exists()
    else:
        use_dark_bg_variant = brightness < variant_threshold and dark_path is not None and dark_path.exists()
    chosen_path = dark_path if use_dark_bg_variant else light_path

    logo = Image.open(chosen_path).convert('RGBA')
    logo_resized = logo.resize((target_w, target_h), Image.LANCZOS)

    img = img.copy()
    img.alpha_composite(logo_resized, (x, y))
    return img


# ---------------------------------------------------------------------------
# Slide Versioning
# ---------------------------------------------------------------------------
# Policy: NEVER overwrite an existing slide PNG. Every generation creates a
# new versioned file. Rollback = point current.json to an older version.
#
# Naming convention:
#   slide-01.png        \u2014 first generation (revision 1)
#   slide-01-r2.png     \u2014 second generation (revision 2)
#   slide-01-r3.png     \u2014 third generation (revision 3)
#   ...
#
# current.json tracks which version of each slide is "active" for PDF assembly.

CURRENT_MANIFEST = 'current.json'


def get_next_slide_path(slides_dir, slide_num):
    """Return the next available versioned path for a slide (never overwrites).

    If slide-01.png doesn't exist → returns slide-01.png (first generation).
    If slide-01.png exists → returns slide-01-r2.png (second generation).
    If slide-01-r2.png exists → returns slide-01-r3.png, etc.

    Args:
        slides_dir: Path to the slides directory.
        slide_num: Integer slide number (1-based).

    Returns:
        Path object for the next available versioned file.
    """
    slides_dir = Path(slides_dir)
    base = slides_dir / f'slide-{slide_num:02d}.png'
    if not base.exists():
        return base
    rev = 2
    while True:
        candidate = slides_dir / f'slide-{slide_num:02d}-r{rev}.png'
        if not candidate.exists():
            return candidate
        rev += 1


def set_current_slide(slides_dir, slide_num, path):
    """Update current.json to mark a slide version as the active one.

    Args:
        slides_dir: Path to the slides directory.
        slide_num: Integer slide number (1-based).
        path: Path or str pointing to the slide PNG to make current.
    """
    slides_dir = Path(slides_dir)
    manifest_path = slides_dir / CURRENT_MANIFEST
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path) as f:
            manifest = json.load(f)
    key = f'slide-{slide_num:02d}'
    manifest[key] = Path(path).name  # store filename only, not full path
    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2, sort_keys=True)


def get_current_slide(slides_dir, slide_num):
    """Return the current active path for a slide number from current.json.

    Falls back to slide-NN.png if manifest doesn't exist or key is missing.

    Args:
        slides_dir: Path to the slides directory.
        slide_num: Integer slide number (1-based).

    Returns:
        Path object to the active slide PNG.
    """
    slides_dir = Path(slides_dir)
    manifest_path = slides_dir / CURRENT_MANIFEST
    key = f'slide-{slide_num:02d}'
    if manifest_path.exists():
        with open(manifest_path) as f:
            manifest = json.load(f)
        if key in manifest:
            return slides_dir / manifest[key]
    return slides_dir / f'{key}.png'


def get_all_current_slides(slides_dir):
    """Return an ordered list of current slide paths from current.json.

    Falls back to glob of slide-NN.png (base versions only, no revisions)
    if no manifest exists, for backward compatibility with existing decks.

    Args:
        slides_dir: Path to the slides directory.

    Returns:
        Sorted list of Path objects, one per slide in deck order.
    """
    slides_dir = Path(slides_dir)
    manifest_path = slides_dir / CURRENT_MANIFEST
    if manifest_path.exists():
        with open(manifest_path) as f:
            manifest = json.load(f)
        # Sort by key (slide-01, slide-02, ...) and resolve to full paths
        return [slides_dir / manifest[k] for k in sorted(manifest.keys())]
    # Backward compat: glob base versions only (slide-NN.png, not slide-NN-rX.png)
    import re
    base_pattern = re.compile(r'^slide-\d{2}\.png$')
    return sorted(
        p for p in slides_dir.glob('slide-*.png')
        if base_pattern.match(p.name)
    )


# ---------------------------------------------------------------------------
# PDF Assembly
# ---------------------------------------------------------------------------

def assemble_pdf(slides_dir, output_path):
    """Combine slide PNGs into a single PDF using the current.json manifest.

    Always assembles from the versions tracked in current.json (active versions).
    Falls back to base slide-NN.png files if no manifest exists (backward compat).

    Args:
        slides_dir: Path to directory containing slide PNGs and current.json.
        output_path: Path for the output PDF.

    Returns:
        Number of slides assembled.
    """
    slide_files = get_all_current_slides(slides_dir)
    if not slide_files:
        raise FileNotFoundError(f'No slide PNGs found in {slides_dir}')

    images = [Image.open(f).convert('RGB') for f in slide_files]
    images[0].save(
        str(output_path), 'PDF', resolution=96.0,
        save_all=True, append_images=images[1:],
    )
    size_kb = os.path.getsize(output_path) // 1024

    # HARD GATE: refuse to assemble if QA has unresolved failures
    qa_report_path = Path(slides_dir) / 'qa-report.json'
    if not qa_report_path.exists():
        raise RuntimeError(
            'QA gate has not been run. Run run_qa_gate() before assembling PDF.'
        )
    with open(qa_report_path) as _qf:
        qa_data = json.load(_qf)
    failing = [
        name for name, info in qa_data.get('slides', {}).items()
        if info.get('status') == 'FAIL'
    ]
    if failing:
        raise RuntimeError(
            f'Cannot assemble PDF: {len(failing)} slide(s) failed QA and '
            f'have not been regenerated: {", ".join(sorted(failing))}. '
            f'Regenerate these slides, re-run run_qa_gate(), then assemble.'
        )

    return len(images), size_kb


# ---------------------------------------------------------------------------
# QA Gate
# ---------------------------------------------------------------------------

def _check_background_purity(arr, qa_contract):
    """Check that slide background matches the active theme contract.

    Samples a 20x20 patch from each corner for noise resistance.

    Returns:
        (passed: bool, detail: str, corner_values: dict)
    """
    h, w = arr.shape[:2]
    patch_size = 20
    corners = {
        'top_left': arr[:patch_size, :patch_size],
        'top_right': arr[:patch_size, w - patch_size:],
        'bottom_left': arr[h - patch_size:, :patch_size],
        'bottom_right': arr[h - patch_size:, w - patch_size:],
    }

    min_val = int(qa_contract.get('background_corner_min_rgb', 200))

    corner_medians = {}
    failed_corners = []
    for name, patch in corners.items():
        median = tuple(int(v) for v in np.median(patch.reshape(-1, 3), axis=0))
        corner_medians[name] = median
        if any(v < min_val for v in median):
            failed_corners.append(f'{name}=RGB{median}')

    if failed_corners:
        return False, f'Non-white corners: {", ".join(failed_corners)}', corner_medians
    return True, 'All corners near-white', corner_medians


def _check_color_saturation(arr, qa_contract):
    """Detect disallowed color imagery in the image zone (right 40% of slide).

    Themes that require monochrome cutouts can enforce that here. Measures
    saturation in HSV space across the right portion of the slide where hero
    imagery often lives. High saturation pixels (S > 40 in 0-255 scale)
    indicate color imagery.

    Geometric shapes in brand colors are expected and excluded by checking
    that high-saturation regions are not large solid blocks. Small accent
    shapes (< 8% of image zone) are tolerated.

    Returns:
        (passed: bool, detail: str, saturation_ratio: float)
    """
    if not qa_contract.get('enforce_monochrome_image_zone'):
        return True, 'Color imagery allowed by theme contract', 0.0

    h, w = arr.shape[:2]
    # Image zone: right 40% of slide, excluding logo zone (top 140px)
    image_zone = arr[140:, int(w * 0.60):]
    if image_zone.size == 0:
        return True, 'No image zone to check', 0.0

    # Convert to HSV via PIL for the image zone
    zone_img = Image.fromarray(image_zone).convert('HSV')
    zone_hsv = np.array(zone_img)
    saturation = zone_hsv[:, :, 1]  # S channel, 0-255

    # High-saturation pixels (S > 40 out of 255)
    high_sat_mask = saturation > 40

    # Also exclude near-white and near-black pixels (they can have noisy saturation)
    zone_brightness = image_zone.mean(axis=2)
    non_extreme = (zone_brightness > 30) & (zone_brightness < 240)
    meaningful_sat = high_sat_mask & non_extreme

    sat_ratio = float(meaningful_sat.sum()) / max(meaningful_sat.size, 1)

    # Threshold: > 15% high-saturation pixels in image zone = color photo detected
    # (geometric shapes are typically < 8% of the image zone)
    sat_threshold = float(qa_contract.get('image_zone_saturation_threshold', 0.15))
    if sat_ratio > sat_threshold:
        return False, f'Color imagery detected ({sat_ratio:.1%} high-saturation pixels in image zone)', sat_ratio
    return True, f'B&W compliant ({sat_ratio:.1%} saturation)', sat_ratio


def _check_ai_rendered_logo(arr, logo_zone_h, logo_zone_w):
    """Check if the AI rendered a logo/text in the logo zone BEFORE compositing.

    This should be run on the raw generated slide (before composite_logo).
    If run after compositing, it will always find content (the real logo).
    For post-composite slides, we skip this check and note it in the report.

    Detects content in the top-right logo zone by comparing against sampled
    background color.

    Returns:
        (passed: bool, detail: str, content_density: float)
    """
    h, w = arr.shape[:2]
    # Logo zone: top-right corner
    zone = arr[:logo_zone_h, w - logo_zone_w:]
    if zone.size == 0:
        return True, 'No logo zone to check', 0.0

    # Sample background from the zone's own corners (top-left of zone, bottom-left of zone)
    bg_samples = [
        zone[2, 2],
        zone[min(logo_zone_h - 3, zone.shape[0] - 1), 2],
    ]
    bg = np.mean(bg_samples, axis=0)

    diff = np.abs(zone.astype(np.float64) - bg)
    content_pixels = np.max(diff, axis=2) > 35
    density = float(content_pixels.sum()) / max(content_pixels.size, 1)

    # > 5% content in logo zone suggests AI rendered something there
    if density > 0.05:
        return False, f'Content in logo zone ({density:.1%} density) \u2014 possible AI-rendered logo', density
    return True, f'Logo zone clean ({density:.1%})', density


def _check_dimensions(img):
    """Verify slide is exactly DECK_W x DECK_H (native API output).

    Returns:
        (passed: bool, detail: str)
    """
    w, h = img.size
    if w == DECK_W and h == DECK_H:
        return True, f'{w}x{h}'
    return False, f'Wrong dimensions: {w}x{h} (expected {DECK_W}x{DECK_H})'


def run_qa_gate(slides_dir, outline_json_path, product='yourco', deck_contract=None):
    """Run automated QA checks on rendered slide PNGs.

    Checks performed on each slide:
      1. Black slide detection (generation failure)
      2. Dimensions (must be 1920x1080)
      3. Theme-contract background consistency
      4. Theme-contract image-style enforcement
      5. Top margin >= 120px
      6. Bottom margin >= 60px (text zone only)
      7. Left margin >= 80px

    Content is detected by comparing pixel RGB values against the sampled
    background color, using a threshold of 45 RGB units (ignores subtle
    gradients and textures while catching text/illustrations). The logo
    zone is excluded from content detection \u2014 its size is computed from
    LOGO_PLACEMENT to cover the actual composited logo area on every slide.

    Full-bleed backgrounds (photographic title slides, section slides with
    desk photos) are auto-exempted: if detected "content" covers >80% of
    the slide area, the slide is marked EXEMPT (full-bleed) instead of FAIL.

    The left margin check scans only the vertical middle portion of the
    slide (rows first_row+50 to last_row-50) to avoid decorative elements
    at the top and bottom edges.

    Args:
        slides_dir: Path to directory containing slide-NN.png files.
        outline_json_path: Path to outline.json (for context/reference).
        product: Optional product slug used as a source of default logo/theme
                 behavior when outline.json does not provide a theme contract.

    Returns:
        (n_pass, n_fail, report_path) tuple.
    """
    slides_dir = Path(slides_dir)
    outline_json_path = Path(outline_json_path)

    # Load outline to get per-slide bg mode (light/dark) for dual-mode themes
    _slide_bg_mode = {}
    _outline_data = {}
    try:
        with open(outline_json_path) as _of:
            _outline_data = json.load(_of)
        for _s in _outline_data.get('slides', []):
            _slide_bg_mode[_s['number']] = _s.get('bg', 'light')
    except Exception:
        pass  # graceful degradation \u2014 treat all slides as light

    contract = deck_contract or resolve_deck_contract(_outline_data, product=product)
    qa_contract = contract.get('qa', {})
    logo_contract = contract.get('logo', {})
    CONTENT_THRESHOLD = int(qa_contract.get('content_threshold', 45))
    TOP_MARGIN_MIN = int(qa_contract.get('top_margin_min', 120))
    BOTTOM_MARGIN_MIN = int(qa_contract.get('bottom_margin_min', 60))
    LEFT_MARGIN_MIN = int(qa_contract.get('left_margin_min', 80))

    # Compute logo zone from LOGO_PLACEMENT + actual logo asset dimensions.
    # The zone must cover the composited logo on every slide type (body AND title/closing).
    # Formula: logo_w = title_height * (logo_asset_width / logo_asset_height) + edge_margin
    logo_path = logo_contract.get('light_bg')
    try:
        _logo = Image.open(logo_path)
        _aspect = _logo.width / _logo.height
    except Exception:
        _aspect = 6.25  # fallback: YourCompany logo is 1000x160

    _edge_margin = int(logo_contract.get('edge_margin', 48))
    _title_h = int(logo_contract.get('title_height', 80))
    _title_w = int(_title_h * _aspect)
    if logo_contract.get('enabled', True):
        LOGO_ZONE_H = _title_h + _edge_margin + 10
        LOGO_ZONE_W = _title_w + _edge_margin + 20
    else:
        LOGO_ZONE_H = 0
        LOGO_ZONE_W = 0

    # Only check current slide versions (exclude -r1, -r2 backups unless
    # they are the active version via current.json).
    slide_files = get_all_current_slides(slides_dir)
    if not slide_files:
        raise FileNotFoundError(f'No slide PNGs found in {slides_dir}')

    report = {
        'outline': str(outline_json_path),
        'slides': {},
    }
    n_pass = 0
    n_fail = 0
    failing_slides = []

    for slide_path in slide_files:
        img = Image.open(slide_path).convert('RGB')
        arr = np.array(img)  # shape: (H, W, 3)
        h, w = arr.shape[:2]
        slide_name = slide_path.name

        # Extract slide number for bg mode lookup
        _num_match = re.match(r'slide-(\d+)', slide_name)
        _slide_num = int(_num_match.group(1)) if _num_match else 0
        _is_dark = _slide_bg_mode.get(_slide_num) == 'dark'

        checks = {}
        all_ok = True

        # ── CHECK 1: BLACK SLIDE ─────────────────────────────────────────
        # Skip for intentionally dark slides (bg: "dark" in outline)
        mean_brightness = float(arr.mean())
        dark_pixel_ratio = float((arr.mean(axis=2) < 30).mean())
        if not _is_dark and mean_brightness < 50 and dark_pixel_ratio > 0.70:
            report['slides'][slide_name] = {
                'status': 'FAIL',
                'reason': 'black_slide',
                'checks': {
                    'black_slide': (
                        f'FAIL (mean_brightness={mean_brightness:.1f} < 50, '
                        f'dark_pixel_ratio={dark_pixel_ratio:.1%} > 70%)'
                    )
                },
            }
            n_fail += 1
            failing_slides.append(slide_name)
            continue

        # ── CHECK 2: DIMENSIONS ──────────────────────────────────────────
        dim_ok, dim_detail = _check_dimensions(img)
        if not dim_ok:
            checks['dimensions'] = f'FAIL ({dim_detail})'
            all_ok = False
        else:
            checks['dimensions'] = f'PASS ({dim_detail})'

        # ── CHECK 3: BACKGROUND PURITY ───────────────────────────────────
        # Skip for intentionally dark slides \u2014 dark charcoal corners are expected
        if _is_dark:
            checks['background_purity'] = 'SKIP (dark slide per outline)'
        else:
            bg_mode = qa_contract.get('background_mode', 'none')
            if bg_mode == 'none':
                checks['background_purity'] = 'SKIP (theme contract does not require light corners)'
            else:
                bg_ok, bg_detail, corner_vals = _check_background_purity(arr, qa_contract)
                if not bg_ok:
                    checks['background_purity'] = f'FAIL ({bg_detail})'
                    all_ok = False
                else:
                    checks['background_purity'] = f'PASS ({bg_detail})'

        # ── CHECK 4: B&W CUTOUT ENFORCEMENT ──────────────────────────────
        bw_ok, bw_detail, sat_ratio = _check_color_saturation(arr, qa_contract)
        if not bw_ok:
            checks['bw_cutout'] = f'FAIL ({bw_detail})'
            all_ok = False
        else:
            checks['bw_cutout'] = f'PASS ({bw_detail})'

        # ── CONTENT DETECTION (shared by margin checks) ──────────────────
        # Sample background from 3 corners (skip top-right for logo)
        corners = [
            arr[5, 5],              # top-left
            arr[h - 6, 5],          # bottom-left
            arr[h - 6, w - 6],      # bottom-right
        ]
        bg_color = np.mean(corners, axis=0)

        # Build a mask of content pixels (excluding logo zone)
        diff = np.abs(arr.astype(np.float64) - bg_color)
        content_mask = np.max(diff, axis=2) > CONTENT_THRESHOLD

        # Blank out the logo zone (top-right)
        if LOGO_ZONE_H > 0 and LOGO_ZONE_W > 0:
            content_mask[:LOGO_ZONE_H, w - LOGO_ZONE_W:] = False

        # Find content boundaries
        row_has_content = np.any(content_mask, axis=1)
        col_has_content = np.any(content_mask, axis=0)

        content_rows = np.where(row_has_content)[0]
        content_cols = np.where(col_has_content)[0]

        if len(content_rows) == 0 or len(content_cols) == 0:
            # No content detected \u2014 still report non-margin checks
            checks['top_margin'] = 'PASS (no content detected)'
            checks['bottom_margin'] = 'PASS (no content detected)'
            checks['left_margin'] = 'PASS (no content detected)'
            status = 'PASS' if all_ok else 'FAIL'
            report['slides'][slide_name] = {
                'status': status,
                'checks': checks,
                'note': 'No content detected for margin checks',
            }
            if all_ok:
                n_pass += 1
            else:
                n_fail += 1
                failing_slides.append(slide_name)
            continue

        first_content_row = int(content_rows[0])
        last_content_row = int(content_rows[-1])
        first_content_col = int(content_cols[0])

        # Full-bleed detection: a slide is full-bleed when content covers
        # >80% of the slide area, OR when detected content touches all four
        # edges of the frame (the image spans edge to edge).
        content_area_ratio = float(np.sum(content_mask)) / (h * w)
        last_content_col = int(content_cols[-1])
        touches_all_edges = (
            first_content_row == 0
            and last_content_row == h - 1
            and first_content_col == 0
            and last_content_col == w - 1
        )
        if qa_contract.get('allow_full_bleed', True) and (
            content_area_ratio > 0.80 or touches_all_edges
        ):
            checks['top_margin'] = 'EXEMPT (full-bleed)'
            checks['bottom_margin'] = 'EXEMPT (full-bleed)'
            checks['left_margin'] = 'EXEMPT (full-bleed)'

            # Full-bleed top-edge text check: in photographic full-bleed
            # layouts the margin checks above fire EXEMPT because the photo
            # fills the frame. We still want to catch slides where the
            # title text is rendered too close to the top edge. Look for
            # text-like edge density in the top TOP_MARGIN_MIN band and
            # fail if it exceeds the density in a control band lower in
            # the frame, which indicates a headline is crowded at the top.
            if qa_contract.get('allow_full_bleed_top_text_check', False):
                _arr_gray = np.asarray(img.convert('L')).astype(np.float32)
                _h_img, _w_img = _arr_gray.shape
                _top_band = _arr_gray[:TOP_MARGIN_MIN, :]
                _mid_start = int(_h_img * 0.45)
                _mid_band = _arr_gray[_mid_start:_mid_start + TOP_MARGIN_MIN, :]
                # Edge density via horizontal absolute difference.
                _top_edges = np.abs(np.diff(_top_band, axis=1))
                _mid_edges = np.abs(np.diff(_mid_band, axis=1))
                _top_density = float((_top_edges > 40).mean())
                _mid_density = float((_mid_edges > 40).mean())
                # Fail when top band is significantly busier than mid band,
                # which correlates with crowded headline text at the top.
                if _top_density > 0.02 and _top_density > _mid_density * 1.5:
                    checks['top_text_proximity'] = (
                        f'FAIL (top-band edge density {_top_density:.3f} > '
                        f'{_mid_density:.3f} x1.5 in mid band; headline likely '
                        f'too close to top edge)'
                    )
                    all_ok = False
                else:
                    checks['top_text_proximity'] = (
                        f'PASS (top-band edge density {_top_density:.3f}, '
                        f'mid-band {_mid_density:.3f})'
                    )

            status = 'PASS' if all_ok else 'FAIL'
            report['slides'][slide_name] = {
                'status': status if all_ok else 'FAIL',
                'checks': checks,
                'note': f'Full-bleed background ({content_area_ratio:.1%} coverage)',
                'content_area_ratio': round(content_area_ratio, 3),
            }
            if all_ok:
                n_pass += 1
            else:
                n_fail += 1
                failing_slides.append(slide_name)
            continue

        # ── CHECK 5: TOP MARGIN ──────────────────────────────────────────
        top_margin = first_content_row
        if top_margin < TOP_MARGIN_MIN:
            checks['top_margin'] = f'FAIL ({top_margin}px < {TOP_MARGIN_MIN}px)'
            all_ok = False
        else:
            checks['top_margin'] = f'PASS ({top_margin}px)'

        # ── CHECK 6: BOTTOM MARGIN ───────────────────────────────────────
        # Only check the LEFT 60% of the slide (text zone).
        # Photo cutouts live in the right 40-45% and are allowed to touch
        # the bottom edge.
        text_zone_w = int(w * 0.60)
        text_zone_mask = content_mask.copy()
        text_zone_mask[:, text_zone_w:] = False  # blank out right side (image zone)
        text_zone_rows = np.where(np.any(text_zone_mask, axis=1))[0]
        if len(text_zone_rows) > 0:
            last_text_row = int(text_zone_rows[-1])
            bottom_margin = h - 1 - last_text_row
        else:
            bottom_margin = h  # no text content in left zone \u2014 pass by default

        if bottom_margin < BOTTOM_MARGIN_MIN:
            checks['bottom_margin'] = f'FAIL (text zone: {bottom_margin}px < {BOTTOM_MARGIN_MIN}px)'
            all_ok = False
        else:
            checks['bottom_margin'] = f'PASS (text zone: {bottom_margin}px)'

        # ── CHECK 7: LEFT MARGIN ─────────────────────────────────────────
        # Scan only the vertical middle portion (first_row+50 to last_row-50)
        # to skip decorative top/bottom elements.
        mid_top = min(first_content_row + 50, last_content_row)
        mid_bot = max(last_content_row - 50, first_content_row)
        if mid_top < mid_bot:
            mid_col_has_content = np.any(content_mask[mid_top:mid_bot, :], axis=0)
            mid_content_cols = np.where(mid_col_has_content)[0]
            left_margin = int(mid_content_cols[0]) if len(mid_content_cols) > 0 else w
        else:
            left_margin = first_content_col

        if left_margin < LEFT_MARGIN_MIN:
            checks['left_margin'] = f'FAIL ({left_margin}px < {LEFT_MARGIN_MIN}px)'
            all_ok = False
        else:
            checks['left_margin'] = f'PASS ({left_margin}px)'

        # ── ASSEMBLE RESULT ──────────────────────────────────────────────
        status = 'PASS' if all_ok else 'FAIL'
        report['slides'][slide_name] = {
            'status': status,
            'checks': checks,
            'content_bounds': {
                'first_row': first_content_row,
                'last_row': last_content_row,
                'first_col': first_content_col,
            },
        }

        if all_ok:
            n_pass += 1
        else:
            n_fail += 1
            failing_slides.append(slide_name)

    report['summary'] = {'pass': n_pass, 'fail': n_fail}

    report_path = slides_dir / 'qa-report.json'
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2)

    if failing_slides:
        print(f"⚠️ WARNING: {n_fail} slide(s) failed QA: {', '.join(failing_slides)}")

    return n_pass, n_fail, str(report_path)


# ---------------------------------------------------------------------------
# Logo Zone Helpers (used by deck generation scripts)
# ---------------------------------------------------------------------------
# These are the canonical implementations. Deck scripts must import from here,
# not define their own copies. Rule: no custom post-processing functions in deck scripts.

def sample_bg_color(arr):
    """Sample background color from 3 corners, skipping top-right (logo zone).

    Uses numpy median over corner patches to get a stable, noise-resistant
    estimate of the slide background color. Never hardcodes hex values.

    Args:
        arr: numpy array of shape (H, W, 3), dtype uint8.

    Returns:
        tuple (R, G, B) of uint8 values.
    """
    h, w, _ = arr.shape
    patches = [
        arr[0:20, 0:20],          # top-left
        arr[h - 20:h, 0:20],      # bottom-left
        arr[h - 20:h, w - 20:w],  # bottom-right
        # top-right excluded: reserved for logo zone
    ]
    all_pixels = np.concatenate([p.reshape(-1, 3) for p in patches], axis=0)
    return tuple(np.median(all_pixels, axis=0).astype(np.uint8))



# clear_logo_zone REMOVED \u2014 never alter generated slide pixels.
# If GPT generates artifacts in the logo zone, regenerate the slide
# with stronger prompt instructions instead of painting over them.
def clear_logo_zone(slide_path, zone_w=240, zone_h=110):
    """Deprecated compatibility shim.

    Older deck scripts still import/call clear_logo_zone(), but pixel editing
    is no longer allowed. Keep those scripts importable while preserving the
    current no-pixel-alteration policy by returning the original slide path
    unchanged.
    """
    return Path(slide_path)


def check_slide_qa(slide_path, expected_dark=False):
    """QA check for a single slide. Read-only \u2014 never modifies the slide.

    Checks:
    - Background color matches expected theme (dark vs light)
    - Top margin band (top 120px must be clear per skill minimum)
    - Bottom margin band (bottom 60px must be clear per skill minimum)

    Logo zone (top-right 240px wide) is excluded from the top margin check.
    Diff threshold of 30 RGB units ignores subtle textures while catching content.

    Args:
        slide_path: Path to the slide PNG.
        expected_dark: True for dark-background theme slides, False for light.

    Returns:
        dict with keys: bg_ok, top_ok, bottom_ok, brightness, pass, failures.
    """
    img = Image.open(slide_path).convert('RGB')
    arr = np.array(img)
    h, w, _ = arr.shape

    bg = sample_bg_color(arr)
    brightness = float(int(bg[0]) + int(bg[1]) + int(bg[2])) / 3.0
    bg_ok = brightness < 80 if expected_dark else brightness > 150

    DIFF_THRESHOLD = 30
    LOGO_W = 240

    # Top band: exclude logo zone (top-right 240px wide, top 120px)
    top_band = arr[0:120, 0:w - LOGO_W]
    top_diff = np.abs(top_band.astype(int) - np.array(bg)).max(axis=2)
    top_ok = int(top_diff.max()) <= DIFF_THRESHOLD

    # Bottom band: full width
    bottom_band = arr[h - 60:h, :]
    bottom_diff = np.abs(bottom_band.astype(int) - np.array(bg)).max(axis=2)
    bottom_ok = int(bottom_diff.max()) <= DIFF_THRESHOLD

    failures = []
    if not bg_ok:
        bg_type = 'dark' if expected_dark else 'light'
        failures.append(f'WRONG_BG(expected {bg_type}, brightness={brightness:.0f})')
    if not top_ok:
        failures.append('TOP_MARGIN(content in top 120px band)')
    if not bottom_ok:
        failures.append('BOTTOM_MARGIN(content in bottom 60px band)')

    return {
        'bg_ok': bg_ok,
        'top_ok': top_ok,
        'bottom_ok': bottom_ok,
        'brightness': brightness,
        'pass': bg_ok and top_ok and bottom_ok,
        'failures': failures,
    }


# ---------------------------------------------------------------------------
# Upload with QA Gate
# ---------------------------------------------------------------------------

def upload_with_qa_gate(pdf_path, filename, work_dir, folder_id=''):
    """Upload a PDF to Drive only if QA gate has passed.

    Args:
        pdf_path: Path to the PDF file.
        filename: Display name for the uploaded file.
        work_dir: Working directory where qa-report.json should exist.
        folder_id: Drive folder to put it in (default: the top of My Drive).

    Returns:
        (file_id, share_link) from upload_to_drive.

    Raises:
        RuntimeError: If QA report is missing or has failures.
    """
    qa_report_path = Path(work_dir) / 'qa-report.json'

    if not qa_report_path.exists():
        raise RuntimeError("Cannot upload: QA report not found. Run run_qa_gate() first.")

    with open(qa_report_path) as f:
        report = json.load(f)

    n_fail = report.get('summary', {}).get('fail', 0)
    if n_fail > 0:
        raise RuntimeError(f"Cannot upload: {n_fail} slides failed QA. Fix failures before uploading.")

    return upload_to_drive(pdf_path, filename, folder_id)


# ---------------------------------------------------------------------------
# Google Drive Upload
# ---------------------------------------------------------------------------

def upload_to_drive(pdf_path, filename, folder_id='', account='work'):
    """Put the PDF in the owner's Google Drive and return (file_id, link).

    The file stays private. Every upload is a new file with the time in its name, so an
    older version that somebody already has never changes. Sharing it is a separate step
    that needs the owner's yes: x_System/Scripts/share_gate.py share.
    """
    from datetime import datetime

    sys.path.insert(0, str(VAULT / 'x_System/Skills/utilities/api/google-drive-api/scripts'))
    from drive_upload import upload

    name = f"{Path(filename or pdf_path).stem} ({datetime.now().strftime('%Y-%m-%d %H%M')}).pdf"
    made = upload(account, Path(pdf_path), name=name, parent=folder_id)
    return made['id'], made.get('webViewLink') or f"https://drive.google.com/file/d/{made['id']}/view"


# ---------------------------------------------------------------------------
# Prompt Formatting Helpers
# ---------------------------------------------------------------------------

def format_content_items(content):
    """Strip formatting prefixes (- and N.) from content lines for prompts.

    Replaces them with clean descriptive text so the renderer creates its own
    visual markers instead of doubling up with literal dashes.
    """
    if not content:
        return ''
    lines = content.strip().split('\n')
    out = []
    has_bullets = any(l.strip().startswith('- ') for l in lines)
    has_numbers = any(re.match(r'^\d+\.', l.strip()) for l in lines)

    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith('- '):
            out.append(line[2:])
        elif re.match(r'^(\d+)\.\s*', line):
            out.append(line)
        else:
            out.append(line)

    result = '\n'.join(out)
    if has_bullets:
        result += (
            '\n\n(Render each line above as a bullet point with a small '
            'accent-colored circle marker. Do NOT include dashes or hyphens '
            'before items. CRITICAL LAYOUT REQUIREMENT: Indent all text deeply '
            'from the left edge. Leave a massive, generous empty white space on '
            'the left side of the slide so bullets are far away from the edge.)'
        )
    return result


def format_metrics(content):
    """Convert 'number | label' lines into card descriptions for prompts."""
    if not content:
        return ''
    lines = []
    for line in content.strip().split('\n'):
        if '|' in line:
            parts = line.split('|')
            num = parts[0].strip()
            label = parts[1].strip()
            lines.append(f'Card: {num} (large, bold) with label "{label}" (small, below)')
    return '\n'.join(lines)


def count_items(content):
    """Count non-empty lines in content."""
    if not content:
        return 0
    return len([l for l in content.strip().split('\n') if l.strip()])


def count_metrics(content):
    """Count metric lines (containing |) in content."""
    if not content:
        return 0
    return len([l for l in content.strip().split('\n') if '|' in l])


# ---------------------------------------------------------------------------
# Prompt Templates
# ---------------------------------------------------------------------------

PROMPT_TEMPLATES = {
    'title': (
        'SLIDE TYPE: Title slide (opening slide of the deck)\n\n'
        'COMPOSITION: The title is the dominant visual element, rendered large and prominently. '
        'It floats in the vertical center of the slide \u2014 NOT near the top. There is substantial '
        'empty background above the title text: at least a quarter of the slide height is clear '
        'space above the headline. The subtitle sits below with clear visual separation. '
        'The top of the slide is intentionally empty \u2014 do not place any text near the top edge. '
        'The overall composition feels bold, confident, and centered in the frame.\n\n'
        'HEADLINE TEXT (render this text exactly as written, large and prominent):\n'
        '"{title}"\n\n'
        'SUBTITLE TEXT (render this text exactly as written, smaller, in the body or accent color):\n'
        '"{content}"\n\n'
        'Render all text with perfect spelling and clarity. The text must be fully legible and '
        'sharp. Make the typography beautiful and intentional.\n\n'
        '{visual_notes}'
    ),
    'content': (
        'SLIDE TYPE: Content slide with headline and supporting points\n\n'
        'COMPOSITION: There is generous empty background at the top of the slide \u2014 the headline '
        'begins about one-fifth to one-quarter of the way down from the top, never at or near '
        'the top edge. The headline is bold and clear. Below it, body content is arranged as a '
        'structured list or flowing text with clear visual separation between items. '
        'If items are numbered, numbers are prominent in the accent color. If bulleted, use small '
        'accent-colored markers. Strong visual hierarchy between headline and body. '
        'The last content item ends well before the bottom edge \u2014 there is visible empty '
        'background below the final item. The slide feels organized, breathable, and easy to scan. '
        'Content does NOT crowd either the top or bottom of the frame.\n\n'
        'HEADLINE TEXT (render exactly):\n'
        '"{title}"\n\n'
        'BODY CONTENT (render each line exactly as a separate item, preserving numbering):\n'
        '{formatted_content}\n\n'
        'There are {n_items} items. Each must be fully legible. Render all text with perfect '
        'spelling. Every word must match exactly what is specified above.\n\n'
        '{visual_notes}'
    ),
    'data': (
        'SLIDE TYPE: Data callout slide with one hero metric\n\n'
        'COMPOSITION: The metric and context text are centered vertically in the slide with '
        'substantial breathing room above and below \u2014 the top quarter and bottom quarter of '
        'the slide are empty background. The metric is the dominant visual element, displayed '
        'very large in the accent color \u2014 impactful and impossible to miss. The context sentence '
        'sits below in body text color, smaller and lighter. Nothing appears near the top or '
        'bottom edges of the frame.\n\n'
        'HERO METRIC (render exactly, very large, in the accent color):\n'
        '"{title}"\n\n'
        'CONTEXT TEXT (render exactly, moderate size, in body color):\n'
        '"{content}"\n\n'
        'The metric must be rendered with absolute precision. Every digit, symbol, and unit must '
        'be exactly correct.\n\n'
        '{visual_notes}'
    ),
    'metrics': (
        'SLIDE TYPE: Multi-metric comparison slide with card layout\n\n'
        'COMPOSITION: The headline sits below the top \u2014 there is empty background above it, '
        'not touching the top edge. Below the headline, {n_metrics} metric cards are arranged '
        'in a horizontal row in the middle of the slide. Each card is a rounded rectangle with '
        'a subtle tinted background. Inside each card: a large bold number and a small label '
        'beneath it. Cards have equal sizing and spacing. The bottom of the cards clears the '
        'bottom edge with visible empty space below \u2014 no card or text touches the bottom.\n\n'
        'HEADLINE TEXT (render exactly):\n'
        '"{title}"\n\n'
        'METRIC CARDS (render each exactly):\n'
        '{formatted_metrics}\n\n'
        'All numbers and labels must be rendered with perfect accuracy.\n\n'
        '{visual_notes}'
    ),
    'section': (
        'SLIDE TYPE: Section divider / transition slide\n\n'
        'COMPOSITION: A single bold phrase centered vertically and horizontally in the middle '
        'of the slide. The phrase floats in the center of the frame with wide empty margins on '
        'all sides \u2014 top, bottom, left, and right. Nothing appears near any edge. '
        'Maximum whitespace. The phrase IS the entire slide.\n\n'
        'SECTION TEXT (render exactly, bold and prominent, centered):\n'
        '"{title}"\n\n'
        '{visual_notes}'
    ),
    'closing': (
        'SLIDE TYPE: Closing slide (final slide, call to action)\n\n'
        'COMPOSITION: The CTA headline and contact line are centered both vertically and '
        'horizontally in the frame \u2014 floating in the middle of the slide with generous empty '
        'background above and below. The top and bottom strips of the slide are intentionally '
        'empty. The CTA headline is bold and prominent; the contact info or URL sits below it '
        'in the accent color. The design feels clean, confident, and memorable.\n\n'
        'CTA TEXT (render exactly, bold, centered):\n'
        '"{title}"\n\n'
        'CONTACT / URL (render exactly, in accent color):\n'
        '"{content}"\n\n'
        '{visual_notes}'
    ),
}


def build_slide_prompt(slide, identity_block, deck_contract=None):
    """Assemble the full prompt for a slide.

    Args:
        slide: Dict with keys: type, title, content, visual_notes.
        identity_block: The pre-assembled deck identity block string.

    Returns:
        Full prompt string ready for the image generation API.
    """
    slide_type = slide.get('type', 'content')
    prompt_rules = (deck_contract or {}).get('prompt_rules', {})
    templates = dict(PROMPT_TEMPLATES)
    templates.update(prompt_rules.get('templates', {}))
    template = templates.get(slide_type, templates['content'])

    n_items = count_items(slide.get('content', ''))

    formatted = template.format(
        title=slide.get('title', ''),
        content=slide.get('content', ''),
        formatted_content=format_content_items(slide.get('content', '')),
        formatted_metrics=format_metrics(slide.get('content', '')),
        n_items=n_items,
        n_metrics=count_metrics(slide.get('content', '')),
        visual_notes=slide.get('visual_notes', ''),
    )

    # Auto-inject compact layout modifier for dense slides (5+ items)
    if slide_type in ('content', 'metrics') and n_items >= 5:
        formatted += (
            f'\n\nCOMPACT LAYOUT REQUIRED: This slide has {n_items} content items. '
            'Use a smaller font size and tighter line spacing to ensure ALL items fit '
            'comfortably within the safe zone. Do NOT let any content approach the '
            'bottom edge. Every item must be fully visible. Keep clear breathing room '
            'above the bottom quarter of the slide.'
        )

    margin_rule = prompt_rules.get('margin_rule', DEFAULT_MARGIN_RULE)

    # Global anti-duplicate-logo guard. The pipeline composites the real
    # brand logo asset after generation. If the image model also renders a
    # brand wordmark, the final slide has two logos stacked. Inject an
    # unambiguous negative constraint into every prompt so the model does
    # not render brand marks into the logo-composite zone.
    #
    # This is global (not YourCompany-specific) because the composite step runs for
    # every product. Themes can add their own anti-logo language on top.
    logo_contract = (deck_contract or {}).get('logo', {})
    if logo_contract.get('enabled', True):
        no_logo_guard = (
            'CRITICAL BRAND CONSTRAINT, READ CAREFULLY. '
            'DO NOT RENDER ANY BRAND LOGO, WORDMARK, COMPANY NAME TEXT, '
            'OR WATERMARK ANYWHERE ON THIS SLIDE. The real brand logo is '
            'composited onto the slide by a separate pipeline step after '
            'generation. If you also render a logo, the final slide will '
            'show two logos stacked on top of each other, which is a hard '
            'failure. DO NOT render "company.example", "YourCompany", "product.example", '
            '"YourProduct", or any brand wordmark or icon in the corners, in the '
            'header area, on a mug, on a laptop screen, on a tablet, on a '
            'sign, or anywhere else in the image. The top-right corner must '
            'be empty background. The bottom corners must be empty '
            'background. If the slide composition calls for a screen, a UI, '
            'a mug, or a prop, those props must NOT carry any brand mark or '
            'product name text. Render the slide as if you had never heard '
            'of the brand that is about to be composited on top.'
        )
        formatted = f'{formatted}\n\n{no_logo_guard}'

    return f'{margin_rule}\n\n{identity_block}\n\n{formatted}'
