"""
Typed Font Render Engine for pitch-deck-typed skill.

Two-pass slide generation:
  Pass 1: AI generates visuals (via parent pitch-deck render_engine)
  Pass 2: This engine composites real text using Pillow + Manrope TTF fonts

Design system constants ensure pixel-perfect consistency across all slides.
The text compositor is ADAPTIVE - it detects content type and applies the
appropriate layout handler automatically.

Usage:
    from typed_render_engine import (
        composite_text, composite_all_slides,
        DesignSystem, load_theme_config,
    )
"""

import json
import os
import re
import textwrap
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

SKILL_DIR = Path(__file__).resolve().parent.parent
FONTS_DIR = SKILL_DIR / 'fonts'
VAULT = Path('__HARNESS_HOME__')

# ---------------------------------------------------------------------------
# Font Loading
# ---------------------------------------------------------------------------

def _find_font(name: str) -> str:
    """Find a font file by name, checking skill fonts/ then system fonts."""
    # Check skill fonts directory
    candidates = [
        FONTS_DIR / name,
        FONTS_DIR / f'{name}.ttf',
        Path(os.path.expanduser(f'~/Library/Fonts/{name}')),
        Path(os.path.expanduser(f'~/Library/Fonts/{name}.ttf')),
        Path(f'/Library/Fonts/{name}'),
        Path(f'/Library/Fonts/{name}.ttf'),
    ]
    for p in candidates:
        if p.exists() and p.stat().st_size > 500:
            return str(p)
    raise FileNotFoundError(f'Font not found: {name}. Checked: {[str(c) for c in candidates]}')


def load_font(weight: str = 'regular', size: int = 28) -> ImageFont.FreeTypeFont:
    """Load Manrope font at the specified weight and size."""
    font_map = {
        'regular': 'Manrope-Regular',
        'bold': 'Manrope-Bold',
        '700': 'Manrope-700',
    }
    name = font_map.get(weight, font_map['regular'])
    path = _find_font(name)
    return ImageFont.truetype(path, size)


# ---------------------------------------------------------------------------
# Design System
# ---------------------------------------------------------------------------

class DesignSystem:
    """All layout constants for consistent slide typography.

    Every slide uses these values. Override per-theme by subclassing
    or passing a config dict to from_theme().
    """

    # Canvas
    SLIDE_W = 1920
    SLIDE_H = 1080

    # Margins (pixels from edge)
    LEFT_MARGIN = 120
    RIGHT_TEXT_BOUNDARY = 1050   # text stops here (visual zone starts)
    TOP_MARGIN = 180             # headline Y position
    BOTTOM_MARGIN = 80           # nothing below this Y
    CONTENT_TOP = 260            # minimum body start (overridden dynamically)
    HEADLINE_BODY_GAP = 24       # px gap between headline bottom and body start

    # For centered/full-width slides
    CENTER_LEFT = 200
    CENTER_RIGHT = 1720
    CENTER_TEXT_BOUNDARY = 1720

    # Font sizes (pixels) - calibrated for conference projection
    HEADLINE_SIZE = 60           # content slide headlines (title slide adds +28)
    BODY_SIZE = 38
    SUBTITLE_SIZE = 48
    METRIC_HERO_SIZE = 120
    METRIC_LABEL_SIZE = 28
    METRIC_CARD_NUMBER_SIZE = 56
    METRIC_CARD_LABEL_SIZE = 24
    QUOTE_SIZE = 30
    SMALL_SIZE = 28
    CONTACT_SIZE = 34

    # Spacing
    LINE_HEIGHT_MULT = 1.5       # multiplied by font size
    PARAGRAPH_SPACING = 32       # px between list items
    BULLET_INDENT = 40           # px from left margin for bullet text
    NUMBER_WIDTH = 44            # fixed width for number column
    SECTION_GAP = 20             # extra gap between sections

    # Colors (YourCompany theme defaults)
    COLOR_HEADLINE = '#1F2937'   # Ink
    COLOR_BODY = '#374151'       # Charcoal
    COLOR_SUBTITLE = '#4B5563'   # Slate
    COLOR_ACCENT = '#2F6FED'     # Brand Blue
    COLOR_QUOTE = '#4B5563'      # Slate (italic feel)
    COLOR_NUMBER = '#2F6FED'     # Brand Blue for numbered items
    COLOR_BULLET = '#2F6FED'     # Brand Blue bullet markers

    # Brand colors for metric cards
    BRAND_COLORS = ['#2F6FED', '#16A34A', '#C89600', '#7C3AED', '#EA580C']
    CARD_PASTELS = ['#EFF6FF', '#F0FDF4', '#FFFBEB', '#F5F3FF', '#FFF7ED']

    @classmethod
    def from_theme(cls, theme_config: dict) -> 'DesignSystem':
        """Create a DesignSystem with theme overrides."""
        ds = cls()
        for key, val in theme_config.items():
            attr = key.upper()
            if hasattr(ds, attr):
                setattr(ds, attr, val)
        return ds


def load_theme_config(theme: str = 'yourco') -> dict:
    """Load theme-specific config overrides."""
    # Extend here for themes that require custom settings.
    configs = {
        'yourco': {},  # YourCompany theme uses all defaults
        'alt': {
            'COLOR_HEADLINE': '#1A1A2E',
            'COLOR_ACCENT': '#6C63FF',
        },
    }
    return configs.get(theme, {})


# ---------------------------------------------------------------------------
# Text Rendering Utilities
# ---------------------------------------------------------------------------

def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Word-wrap text to fit within max_width pixels."""
    words = text.split()
    if not words:
        return []
    lines = []
    current_line = []

    for word in words:
        test_line = ' '.join(current_line + [word])
        bbox = font.getbbox(test_line)
        line_width = bbox[2] - bbox[0]
        if not current_line:
            # First word on this line -- always accept it
            current_line.append(word)
        elif line_width <= max_width:
            # Fits on the current line
            current_line.append(word)
        else:
            # Doesn't fit -- flush current line and start a new one
            lines.append(' '.join(current_line))
            current_line = [word]

    if current_line:
        lines.append(' '.join(current_line))
    return lines


def _text_height(text: str, font: ImageFont.FreeTypeFont) -> int:
    """Get the pixel height of a single line of text."""
    bbox = font.getbbox(text)
    return bbox[3] - bbox[1]


def _draw_text(draw: ImageDraw.ImageDraw, x: int, y: int, text: str,
               font: ImageFont.FreeTypeFont, color: str,
               anchor: str = 'la') -> int:
    """Draw text and return the Y position after the text."""
    draw.text((x, y), text, font=font, fill=color, anchor=anchor)
    h = _text_height(text, font)
    return y + int(h * 1.2)


# ---------------------------------------------------------------------------
# Helper: Auto-size font to fit width
# ---------------------------------------------------------------------------

def _auto_size_font(text: str, font_weight: str, max_size: int, min_size: int,
                    max_width: int) -> ImageFont.FreeTypeFont:
    """Return a font sized so that text fits within max_width.

    Starts at max_size and reduces by 2px per step. Never goes below min_size.
    """
    size = max_size
    while size >= min_size:
        font = load_font(font_weight, size)
        bbox = font.getbbox(text)
        text_w = bbox[2] - bbox[0]
        if text_w <= max_width:
            return font
        size -= 2
    # Return at min_size even if it still overflows
    return load_font(font_weight, min_size)


# ---------------------------------------------------------------------------
# Helper: Vertical centering
# ---------------------------------------------------------------------------

def _vertically_center(items_count: int, item_height: int, spacing: int,
                       content_top: int, bottom_margin: int,
                       slide_h: int) -> int:
    """Calculate a vertically centered start_y for a block of items.

    If the block uses less than 65% of available vertical space, centers it.
    Otherwise returns content_top unchanged.
    """
    available = slide_h - bottom_margin - content_top
    total_block = items_count * item_height + max(0, items_count - 1) * spacing
    if total_block < available * 0.65:
        new_start = content_top + (available - total_block) // 2
        return new_start
    return content_top


# ---------------------------------------------------------------------------
# Helper: Content-density font sizing
# ---------------------------------------------------------------------------

def _density_font_size(items: list, base_size: int, max_text_w: int = 900,
                       available_h: int = 700) -> int:
    """Pick the LARGEST font size that fits all items without overflow.

    Tries progressively larger sizes starting from base_size + 10, checking
    if all items fit within available_h. Falls back to smaller sizes only
    when items are genuinely too long or too numerous.
    """
    n = len(items)
    if n == 0:
        return base_size

    max_len = max(len(str(item)) for item in items)

    # Try sizes from largest to smallest
    candidates = [base_size + 10, base_size + 6, base_size + 2, base_size,
                  base_size - 2, base_size - 4]
    # Cap at 48px
    candidates = [min(s, 48) for s in candidates]

    for size in candidates:
        # Estimate total height at this size
        char_w = size * 0.55  # approximate character width
        chars_per_line = max_text_w / char_w if char_w > 0 else 40
        line_h = int(size * 1.5)
        spacing = 32

        total_h = 0
        for item in items:
            lines_needed = max(1, -(-len(str(item)) // int(chars_per_line)))  # ceiling division
            total_h += lines_needed * line_h + spacing

        # Does it fit with 5% margin?
        if total_h < available_h * 0.95:
            return size

    return base_size - 4  # absolute fallback


# ---------------------------------------------------------------------------
# Helper: White text-zone mask
# ---------------------------------------------------------------------------

def _apply_white_text_mask(img: Image.Image, ds: DesignSystem) -> None:
    """Paint a white rectangle with a feathered right edge over the text zone.

    Solid white from x=0 to RIGHT_TEXT_BOUNDARY, then a gradient fade from
    white to transparent over the next 60 pixels.  Modifies img in-place.
    """
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Solid white region
    draw.rectangle(
        [0, 0, ds.RIGHT_TEXT_BOUNDARY, ds.SLIDE_H],
        fill=(255, 255, 255, 255),
    )

    # Gradient fade region (60px wide)
    fade_start = ds.RIGHT_TEXT_BOUNDARY
    fade_end = ds.RIGHT_TEXT_BOUNDARY + 60
    for x in range(fade_start, min(fade_end, ds.SLIDE_W)):
        alpha = int(255 * (1.0 - (x - fade_start) / 60.0))
        alpha = max(0, min(255, alpha))
        draw.line([(x, 0), (x, ds.SLIDE_H)], fill=(255, 255, 255, alpha))

    img.paste(Image.alpha_composite(Image.new('RGBA', img.size, (0, 0, 0, 0)), overlay),
              (0, 0), overlay)


# ---------------------------------------------------------------------------
# Layout Handlers (one per content_type)
# ---------------------------------------------------------------------------

def _layout_title_subtitle(draw, slide_spec, ds):
    """Title slide: large headline + subtitle + speaker info."""
    headline_font = load_font('bold', ds.HEADLINE_SIZE + 28)  # title slide: 88px vs 60px content
    subtitle_font = load_font('regular', ds.SUBTITLE_SIZE)
    info_font = load_font('regular', ds.SMALL_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')
    lines = content.split('\n')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Count total items for vertical centering
    content_lines = [l.strip() for l in lines if l.strip()]
    # Estimate item heights: title wrapped lines + content lines
    title_wrapped = _wrap_text(title, headline_font, max_w)
    total_items = len(title_wrapped) + len(content_lines) + 1  # +1 for spacing
    avg_item_h = int(ds.SUBTITLE_SIZE * ds.LINE_HEIGHT_MULT) + ds.SECTION_GAP
    y = _vertically_center(total_items, avg_item_h, 0,
                           ds.TOP_MARGIN + 40, ds.BOTTOM_MARGIN, ds.SLIDE_H)

    # Title - tight line spacing for multi-line headlines
    line_h = int((ds.HEADLINE_SIZE + 28) * 1.15)
    for line in title_wrapped:
        draw.text((ds.LEFT_MARGIN, y), line, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += line_h

    y += ds.HEADLINE_BODY_GAP  # controlled gap, not excessive PARAGRAPH_SPACING

    # Subtitle and info lines
    for line in lines:
        line = line.strip()
        if not line:
            y += ds.SECTION_GAP
            continue
        if any(kw in line.lower() for kw in ['ceo', 'founder', 'director', 'vp', 'person_gdc']):
            font = info_font
            color = ds.COLOR_SUBTITLE
        else:
            font = subtitle_font
            color = ds.COLOR_SUBTITLE
        wrapped = _wrap_text(line, font, max_w)
        for wl in wrapped:
            draw.text((ds.LEFT_MARGIN, y), wl, font=font, fill=color)
            y += int(font.size * ds.LINE_HEIGHT_MULT)
        y += ds.SECTION_GAP


def _layout_numbered_list(draw, slide_spec, ds):
    """Content slide with numbered items."""
    headline_font = load_font('bold', ds.HEADLINE_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Headline - tight line spacing for multi-line headlines (1.2x, not 1.5x)
    y = ds.TOP_MARGIN
    wrapped_title = _wrap_text(title, headline_font, max_w)
    headline_line_h = int(ds.HEADLINE_SIZE * 1.2)
    for tl in wrapped_title:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += headline_line_h

    # Parse numbered items
    items = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        # Match "1. text" or "1) text" or just plain text
        m = re.match(r'^(\d+)[.)]\s*(.*)', line)
        if m:
            items.append((m.group(1), m.group(2)))
        else:
            items.append((None, line))

    # Content-density font sizing - uses available vertical space to decide
    text_x = ds.LEFT_MARGIN + ds.NUMBER_WIDTH + 8
    text_max_w = ds.RIGHT_TEXT_BOUNDARY - text_x - 20
    content_start_y = max(y + ds.HEADLINE_BODY_GAP, ds.CONTENT_TOP)
    available_h = ds.SLIDE_H - ds.BOTTOM_MARGIN - content_start_y

    item_texts = [t for _, t in items]
    body_size = _density_font_size(item_texts, ds.BODY_SIZE, text_max_w, available_h)
    body_font = load_font('regular', body_size)
    number_font = load_font('bold', body_size)

    # Content flows directly from headline - no vertical centering push
    y = max(y + ds.HEADLINE_BODY_GAP, ds.CONTENT_TOP)

    # Determine ONE font size for ALL items (based on longest item)
    # This prevents inconsistent sizing within a single list
    longest_item = max((t for _, t in items), key=len, default='')
    uniform_font = _auto_size_font(longest_item, 'regular', body_size, ds.BODY_SIZE - 6, text_max_w)
    number_font = load_font('bold', uniform_font.size)

    for num, text in items:
        # Number
        if num:
            draw.text((ds.LEFT_MARGIN, y), f'{num}.', font=number_font, fill=ds.COLOR_NUMBER)

        # Wrapped text - all items use the same font size
        wrapped = _wrap_text(text, uniform_font, text_max_w)
        for wl in wrapped:
            draw.text((text_x, y), wl, font=uniform_font, fill=ds.COLOR_BODY)
            y += int(uniform_font.size * ds.LINE_HEIGHT_MULT)

        y += ds.PARAGRAPH_SPACING


def _layout_bullet_list(draw, slide_spec, ds):
    """Content slide with bullet points."""
    headline_font = load_font('bold', ds.HEADLINE_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Headline - tight line spacing (1.2x)
    y = ds.TOP_MARGIN
    wrapped_title = _wrap_text(title, headline_font, max_w)
    headline_line_h = int(ds.HEADLINE_SIZE * 1.2)
    for tl in wrapped_title:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += headline_line_h

    # Parse bullets
    items = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        line = re.sub(r'^[*\-]\s*', '', line)
        line = re.sub(r'^[*]\s*', '', line)
        items.append(line)

    # Content-density font sizing - uses available space
    text_x = ds.LEFT_MARGIN + ds.BULLET_INDENT
    text_max_w = ds.RIGHT_TEXT_BOUNDARY - text_x - 20
    content_start_y = max(y + ds.HEADLINE_BODY_GAP, ds.CONTENT_TOP)
    available_h = ds.SLIDE_H - ds.BOTTOM_MARGIN - content_start_y

    body_size = _density_font_size(items, ds.BODY_SIZE, text_max_w, available_h)
    body_font = load_font('regular', body_size)
    bullet_x = ds.LEFT_MARGIN + 12
    bullet_r = 5

    # Content flows directly from headline - no vertical centering push
    y = max(y + ds.HEADLINE_BODY_GAP, ds.CONTENT_TOP)

    # Determine ONE font size for ALL items (based on longest)
    longest_item = max(items, key=len, default='')
    uniform_font = _auto_size_font(longest_item, 'regular', body_size, ds.BODY_SIZE - 6, text_max_w)

    # Centre the marker on the first text line rather than a fixed offset, so
    # the dot tracks the font size instead of drifting above the line.
    bullet_cy_offset = int(uniform_font.size * 0.55)

    for text in items:
        # Blue bullet circle
        draw.ellipse(
            [bullet_x - bullet_r, y + bullet_cy_offset - bullet_r,
             bullet_x + bullet_r, y + bullet_cy_offset + bullet_r],
            fill=ds.COLOR_BULLET
        )

        # Wrapped text - all items use same font size
        wrapped = _wrap_text(text, uniform_font, text_max_w)
        for wl in wrapped:
            draw.text((text_x, y), wl, font=uniform_font, fill=ds.COLOR_BODY)
            y += int(uniform_font.size * ds.LINE_HEIGHT_MULT)

        y += ds.PARAGRAPH_SPACING


def _layout_hero_metric(draw, slide_spec, ds):
    """Data slide with one large metric number."""
    metric_font = load_font('bold', ds.METRIC_HERO_SIZE)
    context_font = load_font('regular', ds.BODY_SIZE)
    headline_font = load_font('bold', ds.HEADLINE_SIZE - 8)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')
    lines = [l.strip() for l in content.split('\n') if l.strip()]

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Title (smaller, above metric)
    y = ds.TOP_MARGIN
    wrapped_title = _wrap_text(title, headline_font, max_w)
    for tl in wrapped_title:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_SUBTITLE)
        y += int(headline_font.size * ds.LINE_HEIGHT_MULT)
    y += int(headline_font.size * 0.3)

    # Hero metric (first line)
    metric_text = lines[0] if lines else ''
    draw.text((ds.LEFT_MARGIN, y), metric_text, font=metric_font, fill=ds.COLOR_ACCENT)
    y += int(metric_font.size * 1.3)

    # Context lines
    for line in lines[1:]:
        wrapped = _wrap_text(line, context_font, max_w)
        for wl in wrapped:
            draw.text((ds.LEFT_MARGIN, y), wl, font=context_font, fill=ds.COLOR_BODY)
            y += int(context_font.size * ds.LINE_HEIGHT_MULT)
        y += ds.SECTION_GAP


def _layout_metric_cards(draw, slide_spec, ds):
    """Metrics slide with multiple cards in a row.

    For metric cards, we draw everything programmatically (cards + text)
    on a white background. The AI visual is ignored for this slide type
    because card alignment is critical.
    """
    headline_font = load_font('bold', ds.HEADLINE_SIZE)
    label_font = load_font('regular', 18)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    # First, fill the entire image with white to override any AI visual
    draw.rectangle([0, 0, ds.SLIDE_W, ds.SLIDE_H], fill='#FFFFFF')

    # Headline (centered)
    bbox = headline_font.getbbox(title)
    title_w = bbox[2] - bbox[0]
    title_x = (ds.SLIDE_W - title_w) // 2
    y = ds.TOP_MARGIN
    draw.text((title_x, y), title, font=headline_font, fill=ds.COLOR_HEADLINE)

    # Thin accent line below headline
    line_y = y + int(ds.HEADLINE_SIZE * 1.3)
    line_half = 300
    cx = ds.SLIDE_W // 2
    draw.line([cx - line_half, line_y, cx + line_half, line_y], fill='#E5E7EB', width=2)

    # Parse metric items: "value | label" per line
    items = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        if '|' in line:
            parts = line.split('|', 1)
            items.append((parts[0].strip(), parts[1].strip()))
        else:
            items.append((line, ''))

    if not items:
        return

    # Card layout - 80% of slide width, 60% of slide height, centered
    n = len(items)
    gap = 28
    card_w = int((ds.SLIDE_W * 0.8 - (n - 1) * gap) / max(n, 1))
    card_h = 260  # much taller cards
    total_w = n * card_w + (n - 1) * gap
    start_x = (ds.SLIDE_W - total_w) // 2
    card_y = (ds.SLIDE_H // 2) - (card_h // 2) + 40  # vertically centered

    for i, (value, label) in enumerate(items):
        cx_card = start_x + i * (card_w + gap)
        color = ds.BRAND_COLORS[i % len(ds.BRAND_COLORS)]
        pastel = ds.CARD_PASTELS[i % len(ds.CARD_PASTELS)]

        # Card background (rounded rect)
        draw.rounded_rectangle(
            [cx_card, card_y, cx_card + card_w, card_y + card_h],
            radius=14, fill=pastel
        )

        # Bottom color accent bar
        bar_h = 4
        draw.rounded_rectangle(
            [cx_card, card_y + card_h - bar_h - 2, cx_card + card_w, card_y + card_h],
            radius=14, fill=color
        )

        # Auto-size value to fit card width - bigger base size for taller cards
        value_max_w = card_w - 32
        number_font = _auto_size_font(value, 'bold', 64, 32, value_max_w)

        # Value (centered horizontally and in upper portion of card)
        v_bbox = number_font.getbbox(value)
        v_w = v_bbox[2] - v_bbox[0]
        v_x = cx_card + (card_w - v_w) // 2
        v_y = card_y + 40
        draw.text((v_x, v_y), value, font=number_font, fill=color)

        # Separator line
        sep_y = card_y + 150
        draw.line([cx_card + 28, sep_y, cx_card + card_w - 28, sep_y], fill='#E5E7EB', width=2)

        # Label (centered, wrapped, bigger font)
        label_font_big = load_font('regular', 26)
        label_lines = _wrap_text(label, label_font_big, card_w - 40)
        ly = sep_y + 16
        for ll in label_lines:
            l_bbox = label_font_big.getbbox(ll)
            l_w = l_bbox[2] - l_bbox[0]
            l_x = cx_card + (card_w - l_w) // 2
            draw.text((l_x, ly), ll, font=label_font_big, fill=ds.COLOR_BODY)
            ly += int(label_font.size * ds.LINE_HEIGHT_MULT)


def _layout_section_header(draw, slide_spec, ds):
    """Section/transition slide with bold left-aligned text in the text zone.

    Uses the same white-masked text zone as content slides. Text is large
    and vertically centered in the left 55% - visual stays on the right.
    """
    headline_font = load_font('bold', ds.HEADLINE_SIZE + 28)  # big, like title slide
    subtitle_font = load_font('regular', ds.SUBTITLE_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Calculate total text height for vertical centering
    title_lines = _wrap_text(title, headline_font, max_w)
    title_line_h = int((ds.HEADLINE_SIZE + 28) * 1.15)
    total_h = len(title_lines) * title_line_h

    if content:
        total_h += ds.HEADLINE_BODY_GAP + int(subtitle_font.size * ds.LINE_HEIGHT_MULT)

    # Vertically center in the slide
    start_y = (ds.SLIDE_H - total_h) // 2

    # Title - left aligned in text zone
    y = start_y
    for tl in title_lines:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += title_line_h

    # Subtitle below
    if content:
        y += ds.HEADLINE_BODY_GAP
        sub_lines = _wrap_text(content, subtitle_font, max_w)
        for sl in sub_lines:
            draw.text((ds.LEFT_MARGIN, y), sl, font=subtitle_font, fill=ds.COLOR_SUBTITLE)
            y += int(subtitle_font.size * ds.LINE_HEIGHT_MULT)


def _layout_contact_info(draw, slide_spec, ds):
    """Closing slide with CTA + contact details."""
    headline_font = load_font('bold', ds.HEADLINE_SIZE + 28)  # big, like title
    body_font = load_font('regular', ds.CONTACT_SIZE)
    cta_font = load_font('regular', ds.SMALL_SIZE)
    url_font = load_font('bold', ds.BODY_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Headline
    y = ds.TOP_MARGIN + 40
    wrapped_title = _wrap_text(title, headline_font, max_w)
    for tl in wrapped_title:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += int(headline_font.size * ds.LINE_HEIGHT_MULT)
    y += int(headline_font.size * 0.4)

    # Contact lines
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            y += ds.SECTION_GAP
            continue
        if 'www.' in line or '.st' in line or '.com' in line:
            wrapped = _wrap_text(line, url_font, max_w)
            for wl in wrapped:
                draw.text((ds.LEFT_MARGIN, y), wl, font=url_font, fill=ds.COLOR_ACCENT)
                y += int(url_font.size * ds.LINE_HEIGHT_MULT)
        elif any(kw in line.lower() for kw in ['grab', 'find us', 'booth', 'door']):
            wrapped = _wrap_text(line, cta_font, max_w)
            for wl in wrapped:
                draw.text((ds.LEFT_MARGIN, y), wl, font=cta_font, fill=ds.COLOR_SUBTITLE)
                y += int(cta_font.size * ds.LINE_HEIGHT_MULT)
        else:
            wrapped = _wrap_text(line, body_font, max_w)
            for wl in wrapped:
                draw.text((ds.LEFT_MARGIN, y), wl, font=body_font, fill=ds.COLOR_BODY)
                y += int(body_font.size * ds.LINE_HEIGHT_MULT)


def _layout_before_after(draw, slide_spec, ds):
    """Transformation slide with Before/After columns using full text zone."""
    headline_font = load_font('bold', ds.HEADLINE_SIZE)
    label_font = load_font('bold', ds.BODY_SIZE)
    quote_font = load_font('regular', ds.QUOTE_SIZE)

    title = slide_spec.get('title', '')
    content = slide_spec.get('content', '')

    max_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN - 20

    # Headline - tight line spacing (1.2x)
    y = ds.TOP_MARGIN
    wrapped_title = _wrap_text(title, headline_font, max_w)
    headline_line_h = int(ds.HEADLINE_SIZE * 1.2)
    for tl in wrapped_title:
        draw.text((ds.LEFT_MARGIN, y), tl, font=headline_font, fill=ds.COLOR_HEADLINE)
        y += headline_line_h
    y = max(y + ds.HEADLINE_BODY_GAP, ds.CONTENT_TOP)

    # Parse before/after and quote
    before_items = []
    after_items = []
    quote = ''
    section = None
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith('before:'):
            section = 'before'
            line = line[7:].strip()
        elif line.lower().startswith('after:'):
            section = 'after'
            line = line[6:].strip()
        elif line.startswith('"') or line.startswith("'"):
            quote = line.strip('"\'')
            continue
        elif line.startswith('TODAY') or '-->' in line.upper():
            continue

        if section == 'before' and line:
            before_items.extend([i.strip() for i in line.split(',') if i.strip()])
        elif section == 'after' and line:
            after_items.extend([i.strip() for i in line.split(',') if i.strip()])

    # Box sizing: 43% of text zone width each
    text_zone_w = ds.RIGHT_TEXT_BOUNDARY - ds.LEFT_MARGIN
    box_w = int(text_zone_w * 0.43)
    arrow_gap = text_zone_w - 2 * box_w

    # Item font: bigger for readability
    item_font_size = 30
    body_font = load_font('regular', item_font_size)
    label_size = 34
    box_label_font = load_font('bold', label_size)

    # Calculate box height: generous, fills available space
    max_items = max(len(before_items), len(after_items), 1)
    item_line_h = int(item_font_size * 1.5)
    label_space = label_size + 24
    inner_padding = 32
    box_h = inner_padding + label_space + min(max_items, 6) * item_line_h + inner_padding
    # Minimum height to fill the slide
    box_h = max(box_h, 320)

    box_y = y + 10
    before_x = ds.LEFT_MARGIN
    after_x = ds.LEFT_MARGIN + box_w + arrow_gap

    # Before box
    draw.rounded_rectangle(
        [before_x, box_y, before_x + box_w, box_y + box_h],
        radius=12, fill='#FEF2F2'
    )
    draw.text((before_x + 24, box_y + inner_padding), 'Before', font=box_label_font, fill='#AE4E5B')
    by = box_y + inner_padding + label_space
    item_max_w = box_w - 48
    for item in before_items[:6]:
        wrapped = _wrap_text(f'- {item}', body_font, item_max_w)
        for wl in wrapped:
            draw.text((before_x + 24, by), wl, font=body_font, fill=ds.COLOR_BODY)
            by += item_line_h

    # Arrow between boxes
    arrow_cx = ds.LEFT_MARGIN + box_w + arrow_gap // 2
    arrow_cy = box_y + box_h // 2
    arrow_font = load_font('bold', 28)
    # "90 Days" text centered
    label_text = '90 Days'
    lbbox = arrow_font.getbbox(label_text)
    lw = lbbox[2] - lbbox[0]
    draw.text((arrow_cx - lw // 2, arrow_cy - 30), label_text, font=arrow_font, fill=ds.COLOR_ACCENT)
    # Arrow symbol
    arrow_sym = '-->'
    abbox = arrow_font.getbbox(arrow_sym)
    aw = abbox[2] - abbox[0]
    draw.text((arrow_cx - aw // 2, arrow_cy + 6), arrow_sym, font=arrow_font, fill=ds.COLOR_ACCENT)

    # After box
    draw.rounded_rectangle(
        [after_x, box_y, after_x + box_w, box_y + box_h],
        radius=12, fill='#F0FDF4'
    )
    draw.text((after_x + 24, box_y + inner_padding), 'After', font=box_label_font, fill='#50987C')
    ay = box_y + inner_padding + label_space
    for item in after_items[:6]:
        wrapped = _wrap_text(f'- {item}', body_font, item_max_w)
        for wl in wrapped:
            draw.text((after_x + 24, ay), wl, font=body_font, fill=ds.COLOR_BODY)
            ay += item_line_h

    # Quote with breathing room below boxes (at least 40px gap)
    if quote:
        qy = box_y + box_h + 40
        wrapped = _wrap_text(f'"{quote}"', quote_font, max_w)
        for wl in wrapped:
            draw.text((ds.LEFT_MARGIN, qy), wl, font=quote_font, fill=ds.COLOR_QUOTE)
            qy += int(quote_font.size * ds.LINE_HEIGHT_MULT)


def _layout_quote(draw, slide_spec, ds):
    """Content slide that includes a quote (detected from content)."""
    # Falls back to numbered_list but renders trailing quote in italic style
    _layout_numbered_list(draw, slide_spec, ds)


# ---------------------------------------------------------------------------
# Content Type Detection
# ---------------------------------------------------------------------------

LAYOUT_HANDLERS = {
    'title_subtitle': _layout_title_subtitle,
    'numbered_list': _layout_numbered_list,
    'bullet_list': _layout_bullet_list,
    'hero_metric': _layout_hero_metric,
    'metric_cards': _layout_metric_cards,
    'section_header': _layout_section_header,
    'contact_info': _layout_contact_info,
    'before_after': _layout_before_after,
    'quote': _layout_quote,
}


def detect_content_type(slide_spec: dict) -> str:
    """Auto-detect the content type from slide spec if not explicitly set."""
    # Check explicit text_layout
    text_layout = slide_spec.get('text_layout', {})
    if text_layout.get('content_type'):
        return text_layout['content_type']

    # Infer from slide type
    slide_type = slide_spec.get('type', 'content')
    content = slide_spec.get('content', '')

    if slide_type == 'title':
        return 'title_subtitle'
    elif slide_type == 'closing':
        return 'contact_info'
    elif slide_type == 'section':
        return 'section_header'
    elif slide_type == 'data':
        return 'hero_metric'
    elif slide_type == 'metrics':
        return 'metric_cards'

    # Infer from content patterns
    lines = [l.strip() for l in content.split('\n') if l.strip()]
    if any(l.lower().startswith('before:') for l in lines):
        return 'before_after'
    if any(re.match(r'^\d+[.)]\s', l) for l in lines):
        return 'numbered_list'
    if any(l.startswith(('- ', '* ', '\u2022 ')) for l in lines):
        return 'bullet_list'
    if '|' in content and len(lines) >= 3:
        return 'metric_cards'

    return 'numbered_list'  # safe default


# ---------------------------------------------------------------------------
# Main Compositor
# ---------------------------------------------------------------------------

def composite_text(visual_path: str, output_path: str, slide_spec: dict,
                   theme: str = 'yourco') -> str:
    """Composite typed text onto a visual-only slide image.

    Args:
        visual_path: Path to the visual-only PNG (Pass 1 output).
        output_path: Path to save the composited slide.
        slide_spec: Dict with title, content, type, text_layout.
        theme: A configured theme identifier.

    Returns:
        The output_path.
    """
    theme_config = load_theme_config(theme)
    ds = DesignSystem.from_theme(theme_config)

    img = Image.open(visual_path).convert('RGBA')

    content_type = detect_content_type(slide_spec)

    # Apply white text-zone mask for non-metrics slides
    # (metrics already draws on a white background)
    if content_type != 'metric_cards':
        _apply_white_text_mask(img, ds)

    draw = ImageDraw.Draw(img)
    handler = LAYOUT_HANDLERS.get(content_type, _layout_numbered_list)
    handler(draw, slide_spec, ds)

    img.convert('RGB').save(output_path)
    return output_path


def composite_all_slides(slides_dir: str, outline: dict, theme: str = 'yourco') -> list[str]:
    """Composite text on all slides in a deck.

    Expects visual-{NN}.png files in slides_dir. Produces slide-{NN}.png.

    Args:
        slides_dir: Path to the slides directory.
        outline: The full outline dict with 'slides' array.
        theme: A configured theme identifier.

    Returns:
        List of output paths.
    """
    slides_dir = Path(slides_dir)
    outputs = []
    for spec in outline.get('slides', []):
        num = spec['number']
        visual = slides_dir / f'visual-{num:02d}.png'
        output = slides_dir / f'slide-{num:02d}.png'
        if visual.exists():
            composite_text(str(visual), str(output), spec, theme)
            outputs.append(str(output))
        else:
            print(f'Warning: visual-{num:02d}.png not found, skipping')
    return outputs
