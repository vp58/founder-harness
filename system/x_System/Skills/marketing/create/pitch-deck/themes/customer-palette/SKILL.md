---
name: customer-palette-deck-theme
description: Runtime-generated customer-led deck theme. Resolves the target from raw deck input, extracts brand signals from the customer website, and emits a deck-ready theme bundle with identity block, theme contract, and slide-specific prompt enrichments. Every slide is rendered full-bleed with text overlaid directly on the customer-world photograph; the YourCompany logo is composited afterward, with its variant (light or dark) selected automatically from local brightness.
user-invocable: false
allowed-tools: Read, Bash
version: 1.1
last_updated: 2026-04-23
---

# Customer Palette Deck Theme

Use this theme when the deck should be visually branded toward the customer, partner, or target account rather than primarily toward YourCompany.

This theme is not a static palette file. It is a runtime-generated theme built from the target company's public website and any trustworthy signals present in the input context.

**Every slide is a single full-bleed photographic customer-world image that fills the entire 1920x1080 frame edge to edge.** There is no white text column, no split between a text half and an image half, no empty margin band, no flat scrim rectangle, and no caption bar. Typography is overlaid directly on the image, with legibility carried by natural contrast within the scene (darker/lighter regions of the photograph, vignette, backlight falloff, depth of field, atmospheric haze). The YourCompany logo is not rendered by the model; it is composited on top after generation, and its variant is selected automatically from the local brightness under the logo footprint.

## Theme Position

- Customer-owned visual system
- YourCompany should influence the deck only through the composited top logo
- Runtime-generated per deck
- Stored in the deck workdir for regeneration and audit

## Required Runtime Artifacts

Before the OUTLINE step, generate these files in the deck workdir:

- `target_resolution.json`
- `customer_theme.json`
- `theme_proof.json`

Use the helper script:

```bash
python3 x_System/Skills/marketing/create/pitch-deck/themes/customer-palette/scripts/build_theme.py \
  --input "raw deck brief or event text" \
  --work-dir /tmp/marketing/create/pitch-deck/<slug>
```

You may pass multiple `--input` values and/or `--input-file` paths. The script should be given the raw prompt, event text, attendee emails, CRM links, Slack snippets, or other notes available for the deck.

## Rules

- Do not stop to ask for company name or domain if those can be resolved from the provided input.
- Resolve the target automatically from company names, attendee email domains, non-generic URLs, and surrounding context.
- Prefer the customer's own domain as the primary brand source.
- Normalize weak or noisy website branding into a premium deck-ready system. Do not mirror low-quality website styling literally.
- The output must not look like the YourCompany theme with customer colors substituted in.
- **Every slide is full-bleed photographic.** A single customer-world image fills the entire 2048x1152 frame edge to edge (native 16:9 from gpt-image-2). Typography is overlaid directly on the image. No white text columns, no split text/image halves, no empty margin bands, no flat overlay rectangles, no solid scrims, no caption bars, no white cards behind the text.
- Legibility is achieved by placing text over a deliberately darker or lighter region of the scene, or by letting cinematic gradients inside the photograph itself (vignette, backlight falloff, depth of field, atmospheric haze) carry the contrast behind the text.
- Customer brand leads completely. YourCompany does not visually dominate the deck.
- The YourCompany logo remains a real composited asset after generation, not an in-image render. The render engine samples the patch under the logo footprint (top-right by default) and selects the light-background (dark logo) or dark-background (white logo) variant automatically. Model prompts must not ask for a logo, wordmark, or "Logo" placeholder anywhere in the frame.

## Output Contract

`customer_theme.json` must contain:

- target identity: name, domain, website, source urls, confidence
- logo asset urls and usage notes
- palette: bg, headline, body, muted, accent_primary, accent_secondary, brand_colors
- typography_direction
- art_direction
- layout_grammar
- motifs
- constraints
- yourco_brand_role
- fallback_mode
- slide_enrichment for title, closing, and content
- `identity_block`
- `theme_contract`

## Title And Closing Expectations

The title and closing slides are the most important outputs of this theme. Both are full-bleed.

Title slide:
- single full-bleed photographic customer-world image, edge to edge
- headline and subtitle overlaid directly on the image, placed over a region with natural contrast
- visual cues tied to the customer's real industry, environment, and materials
- richer, more bespoke, more intricate than the standard YourCompany opening slide
- no default black-and-white cutout plus simple shape formula unless the customer brand truly supports it
- no white text column, no flat scrim rectangle, no caption bar behind the text

Closing slide:
- single full-bleed photographic customer-world image, edge to edge
- CTA and URL overlaid directly on the image, placed over a region with natural contrast
- calmer and more distilled than the title slide
- still fully customer-branded
- resolved and premium, not a smaller repeat of the title or a default YourCompany closing slide
- no white text column, no flat scrim rectangle, no caption bar behind the text

## Default Fallback

If the customer site is asset-poor or visually weak, use `derived_hybrid` fallback:

- preserve available customer colors and logo cues
- fill structural gaps with a premium customer-owned system
- keep the result customer-led, not YourCompany-led
- full-bleed rule still applies; do not revert to a split text/image layout just because the brand signals are weak

## YourCompany Logo Variant Selection

The render engine handles logo compositing in [`x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py`](../../scripts/render_engine.py). `composite_logo()` reads `light_bg` and `dark_bg` variants from the deck contract, samples a 1-pixel average of the patch under the logo footprint, and picks the `dark_bg` variant (white YourCompany wordmark) when local brightness is below ~128, otherwise the `light_bg` variant (dark YourCompany wordmark). For YourCompany the asset paths are:

- `light_bg`: `Efforts/YourCompany/Marketing/Brand/logos/logo-yourcompany-current.png`
- `dark_bg`: `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png`

This selection happens automatically at compositing time; slide outlines and prompts do not need to specify a variant.

## Related

- `x_System/Skills/marketing/create/pitch-deck/SKILL.md`
- `x_System/Skills/marketing/create/pitch-deck/reference/style-presets.md`
- `x_System/Skills/marketing/create/pitch-deck/themes/yourcompany/SKILL.md`

[[Work]]
