---
name: yourco-theme-3
description: yourco-theme-3, Dark header. Ink (#1F2937) top 38% with white headline text, clean white card zone below. White logo composited on dark background. Premium, executive-grade. Best for CIO, CFO, board-level audiences.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-04
---

# YourCompany Theme 3, Dark Header

Solid Ink (#1F2937) top portion. White headline and subhead inside the dark zone. Sharp clean transition to white below. The logo composites in white on near-black, highest contrast, most premium result. Visually closest to McKinsey and BCG enterprise collateral.

## Logo Handling

**Zone background:** Ink (#1F2937)
**Logo asset:** `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png`
**Compositing position:** Top-right of the dark zone, margin 65px from each edge
**Logo width:** 230px
**Clearance:** Keep clear visual breathing room around the wordmark
**Accent:** A thin Brand Blue (#2F6FED) horizontal line near the very top of the dark zone (inside the top ~8%) adds a subtle brand accent without competing with the logo
**Never mention "logo" in the generation prompt.**
**Never allow generated "company.example"/"yourcompany" wordmarks in final output.**
**Never add any patch, rectangle, mask, or background fill behind the logo.**

## Document Identity Block Values

- **art_direction**: Premium executive handout. Bold dark top zone (Ink) with white text. Sharp clean break to white content zone below. 2x2 card grid with colored accents. Feels like McKinsey solution brief meets Stripe enterprise documentation. Confident, authoritative, zero noise. The dark header signals executive-grade content, this is not a product brochure, it is a business case document.

- **palette**:
  - header_bg: #1F2937 (Ink, full top zone)
  - header_text: #FFFFFF (white, headline)
  - header_subtext: #A0B4C0 (light blue-slate, subhead, softer than pure white)
  - header_accent_line: #2F6FED (thin Brand Blue line near top of dark zone)
  - body_bg: #FFFFFF (white, card zone)
  - primary: #1F2937 (Ink, section labels and card titles)
  - body: #374151 (Charcoal, descriptions)
  - accent: #2F6FED (Brand Blue, card lines, separators)
  - card_borders: #E5E7EB (Fog)

- **typography_direction**: Manrope font ONLY. Manrope Bold for headline (white, large) and card titles (dark, Ink). Manrope Regular for subhead (light slate) and card descriptions (Charcoal). Manrope Bold for section intro label. No other fonts.

- **layout_grammar**: Portrait US Letter 8.5x11". TOP ZONE (top 38%): solid Ink header, full page width, a thin Brand Blue horizontal line near the very top edge, headline in Manrope Bold white, subhead in Manrope Regular light-slate, optional small Brand Blue chevron accent at far right of the dark zone. BOTTOM ZONE (62%): white background. Section intro at top, then 2x2 card grid. No divider line between zones, the dark-to-white contrast is the separator.

- **motifs**: Dark header is the defining visual. Thin Brand Blue accent line just below the top edge of the dark zone (adds color without competing with logo space). Card grid in white zone uses standard brand color accent lines. B&W cutouts inside cards.

- **logo**: White logo composited post-generation into top-right of dark zone. Asset: `logos/white/logo-white.png`. No logo instruction in the generation prompt.

- **constraints**: Manrope font only. All four cards fully visible.

## Page-Specific Prompt Enrichment

### Front Page (Page 1)

```
TOP ZONE (top 38% of page): A solid rectangle filled with #1F2937 (dark navy Ink)
spanning the full page width. This zone contains:
- Thin horizontal line in #2F6FED (Brand Blue) running full width near the very top edge
  (approximately y=30 from top).
- Headline: Manrope Bold, white (#FFFFFF), left-aligned, very large.
- Subhead: Manrope Regular, #A0B4C0 (light slate), left-aligned, medium, below headline.
- Optional: small Brand Blue right-pointing chevron at far right of dark zone.

BOTTOM ZONE (62%): White (#FFFFFF) background:
- Section intro: label Manrope Bold #1F2937, description Manrope Regular #374151, left-aligned.
- 2x2 card grid: colored top accent lines (Blue/Green/Purple/Yellow), Manrope Bold titles,
  Manrope Regular category labels, B&W photo cutouts, Manrope Regular descriptions.
  Cards have #E5E7EB borders.

Manrope font only. Sharp clean edge between dark and white zones, no gradient.
All four cards fully visible.
```

### Back Page (Page 2)

```
TOP ZONE (top 10%): Solid #1F2937 band, full width. Thin #2F6FED line near very top.
- Section title: Manrope Bold, white, large.

BOTTOM ZONE (90%): White (#FFFFFF). Proof cards, metrics, differentiators, CTA footer.
```

## Imagery Guidance

B&W cutouts in cards only. Dark header contains no photo imagery, purely typographic with color. The stark contrast between the dark header and B&W cutouts in cards creates a strong visual rhythm.

[[Work]]
