---
name: pitch-deck-typed
description: Generate presentation decks with pixel-perfect typography. Two-pass architecture - AI generates visuals with reserved text regions, then real Manrope font is composited via Pillow. Produces consistent margins, font sizes, and spacing across all slides. Use when the user says "typed font deck", "pitch-deck-typed", or when font consistency is critical.
argument-hint: "[brief description of the deck]"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, ToolSearch, WebSearch, WebFetch
version: 1.0
last_updated: 2026-04-12
exportable: true
---

# Skill: Deck Generation (Typed Font)

Fork of `pitch-deck` with one architectural change: **text is rendered programmatically with real font files**, not by the AI image model. This produces pixel-perfect, consistent typography across all slides.

## Architecture: Two-Pass Rendering

**Pass 1 - Visual Generation:** The AI image model generates each slide's visual elements (B&W photo cutouts, geometric shapes, backgrounds, metric card shapes, decorative elements) with explicit blank/white regions reserved for text. The prompt instructs the model: "Leave the left 55% of the slide as clean white space for text overlay."

**Pass 2 - Text Compositing:** A Python engine reads the slide spec (headline, body text, bullets, metrics) and renders real text using Pillow with Manrope font files (.ttf). Text is placed precisely based on the slide type, content structure, and a consistent design system.

This means:
- Every slide uses the exact same Manrope font (not AI approximations)
- Margins, font sizes, and spacing are mathematically consistent across slides
- Text wrapping, bullet formatting, and metric card labels are pixel-perfect
- No text misspellings from AI generation

## Dependencies

### From parent pitch-deck skill
- `x_System/Skills/marketing/create/image/SKILL.md`: AI image generation (Pass 1)
- `x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py`: reuse generate_image(), crop_and_resize()
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md`: Drive upload
- Pillow (installed): text rendering + PDF assembly

### This skill's assets
- `fonts/Manrope-Regular.ttf`, `fonts/Manrope-Bold.ttf`: real font files
- `scripts/typed_render_engine.py`: text compositor + design system
- `themes/{theme}/SKILL.md`: visual themes (same as pitch-deck)

## Workflow

Same 10-step flow as pitch-deck, with modified GENERATE step:

```
1. BRIEF       -> Parse request (topic, audience, slide count, style, product)
2. GATHER      -> Collect source material (vault, CRM, recordings, user input)
3. OUTLINE     -> Structured outline with per-slide specs + text layout hints
4. SELF-CHECK  -> Review table, proceed unless real blocker
5. GENERATE    -> Two-pass: visual agents (parallel) then text compositor (sequential)
6. ASSEMBLE    -> All composited slides combined into PDF
7. TEXT REVIEW  -> Review text accuracy (no AI misspelling risk, but check wrapping)
8. BRAND COMPOSITE -> Overlay official logo/brand assets
9. UPLOAD      -> Upload PDF to Google Drive, get shareable link
10. ITERATE    -> User requests changes -> regenerate visuals and/or re-composite text
```

### Steps 1-4: Same as pitch-deck

Follow the parent `pitch-deck/SKILL.md` for BRIEF, GATHER, OUTLINE, and SELF-CHECK. The only difference is the outline.json schema includes `text_layout` hints per slide:

```json
{
  "slides": [
    {
      "number": 1,
      "type": "title",
      "title": "Slide Title",
      "content": "Subtitle or body text",
      "visual_notes": "B&W cutout description...",
      "text_layout": {
        "region": "left",
        "headline_align": "left",
        "body_align": "left",
        "content_type": "title_subtitle"
      },
      "status": "pending"
    }
  ]
}
```

**text_layout.region** values: `left` (text left 55%, visual right 45%), `center` (text centered, visual behind/around), `full` (text spans full width, no visual), `overlay` (text over visual with contrast)

**text_layout.content_type** values: `title_subtitle`, `numbered_list`, `bullet_list`, `hero_metric`, `metric_cards`, `quote`, `section_header`, `contact_info`, `before_after`

### Step 5: GENERATE (Modified - Two-Pass)

**Pass 1 - Visual Generation (parallel, 8 agents per batch):**

Each sub-agent generates ONLY the visual elements. The prompt is modified to include:
- "Leave the left 55% (or specified region) as CLEAN, EMPTY WHITE SPACE. Do not place any text, labels, or typography in this region. It will be filled programmatically."
- "Generate ONLY: B&W photo cutouts, geometric shapes, decorative elements, card/box shapes (with blank interiors for metric cards)"
- "For metric card slides: render the card shapes with correct pastel fills but leave the interior of each card BLANK (no numbers, no labels)"

The visual_notes from the outline still guide imagery selection, but with added "NO TEXT" instructions.

Save visual-only PNGs to `slides/visual-{NN}.png`

**Pass 2 - Text Compositing (sequential):**

Run the typed_render_engine.py compositor on each slide:

```python
from typed_render_engine import composite_all_text

composite_all_text(
    visual_path='slides/visual-01.png',
    output_path='slides/slide-01.png',
    slide_spec=outline['slides'][0],
    theme='default'
)
```

The compositor:
1. Opens the visual PNG
2. Reads the slide spec (type, title, content, text_layout)
3. Selects the appropriate layout handler based on content_type
4. Renders text using Pillow.ImageDraw with Manrope fonts
5. Handles wrapping, sizing, alignment, bullets, numbers, metrics
6. Saves the composited slide

### Steps 6-10: Same as pitch-deck

Follow the parent skill for ASSEMBLE, TEXT REVIEW, BRAND COMPOSITE, UPLOAD, and ITERATE.

## Design System (enforced by typed_render_engine.py)

All values are constants in the engine. Every slide uses the same system:

| Property | Value | Notes |
|----------|-------|-------|
| Slide dimensions | 1920x1080 | 16:9 |
| Left margin | 120px | All content starts here |
| Right text boundary | 1050px | Text stops here (55% of 1920) |
| Top margin | 180px | Headline starts here |
| Bottom margin | 80px | Nothing below this |
| Headline font | Manrope Bold, 54px | Ink #1F2937 |
| Body font | Manrope Regular, 28px | Charcoal #374151 |
| Subtitle font | Manrope Regular, 32px | Slate #4B5563 |
| Metric hero font | Manrope Bold, 120px | Primary Blue #2F6FED |
| Metric label font | Manrope Regular, 22px | Charcoal #374151 |
| Line height | 1.4x font size | Consistent spacing |
| Paragraph spacing | 24px | Between items |
| Bullet indent | 40px | From left margin |
| Number width | 36px | Fixed for alignment |

These can be overridden per-theme via the theme's config.

## File Structure

```
/tmp/marketing/create/pitch-deck-typed/{slug}/
  outline.json
  slides/
    visual-01.png    <- Pass 1 output (visual only, no text)
    slide-01.png     <- Pass 2 output (visual + text composited)
    visual-02.png
    slide-02.png
    ...
  deck.pdf
```

## When to use this skill vs pitch-deck

- **Use pitch-deck-typed** when: font consistency is critical, text accuracy matters, the deck will be presented on a large screen, brand guidelines require exact font matching
- **Use pitch-deck** when: speed matters more than font perfection, the visual quality of AI-rendered text is acceptable, quick iteration is the priority

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
