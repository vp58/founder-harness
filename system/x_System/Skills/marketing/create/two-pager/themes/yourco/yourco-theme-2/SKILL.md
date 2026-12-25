---
name: yourco-theme-2
description: yourco-theme-2, Blue header. Brand Blue top third with white headline text, white cards below. White logo composited on colored background. Bold brand presence. Best for trade shows and cold outreach leave-behinds.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-04
---

# YourCompany Theme 2, Blue Header

Solid Brand Blue top third. White headline and subhead inside the blue zone. Clean white card grid below. The logo composites in white on the blue background, zero collision risk because the top zone is a flat color with no generated text in the top-right corner.

## Logo Handling

**Zone background:** Brand Blue (#2F6FED)
**Logo asset:** `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png`
**Compositing position:** Top-right of the blue zone, margin 65px from top and right
**Logo width:** 230px
**Clearance:** Keep clear visual breathing room around the wordmark
**Never mention "logo" in the generation prompt.**
**Never allow generated "company.example"/"yourcompany" wordmarks in final output.**
**Never add any patch, rectangle, mask, or background fill behind the logo.**

## Document Identity Block Values

- **art_direction**: Bold enterprise handout with a solid Brand Blue header zone occupying the top 32% of the page. White headline and subhead inside the blue zone. Clean transition to white below. 2x2 card grid in the white zone. The blue header is the brand statement, confident, direct, sales-forward. Inspired by Salesforce and HubSpot event collateral. The logo composites into the blue zone post-generation.

- **palette**:
  - header_bg: #2F6FED (Brand Blue, full top zone)
  - header_text: #FFFFFF (white, all header text)
  - header_subtext: rgba(255,255,255,0.85) (slightly dimmed for subhead)
  - body_bg: #FFFFFF (white, card zone and page bg)
  - primary: #1F2937 (Ink, section labels and card titles)
  - body: #374151 (Charcoal, card descriptions)
  - accent: #2F6FED (Brand Blue, card accent lines, separators)
  - card_fills: #F1F5F9 (Smoke)
  - card_borders: #E5E7EB (Fog)

- **typography_direction**: Manrope font ONLY. Manrope Bold for headline and card titles. Manrope Regular for subhead and descriptions. Headline is white and large inside the blue zone. Subhead is white at reduced opacity. No other fonts.

- **layout_grammar**: Portrait US Letter 8.5x11". Page has two zones. TOP ZONE (top 32%): solid Brand Blue header, full page width, headline in Manrope Bold white, subhead in Manrope Regular white, optional small white chevron accent top-right. BOTTOM ZONE (68%): white background. Section intro strip at top of white zone, then 2x2 capability card grid filling the rest. No visible divider line between zones, the color contrast is the separator.

- **motifs**: Solid Brand Blue header band is the defining visual. Optional small white right-pointing chevron in top-right of blue zone. Card grid in white zone uses same brand color accent lines as theme 1 (Blue, Green, Purple, Yellow). B&W photo cutouts inside each card.

- **logo**: White logo composited post-generation into the top-right of the blue zone. Asset: `logos/white/logo-white.png`. No logo instruction in the generation prompt.

- **constraints**: Manrope font only. White text in blue zone. No serif fonts. All four capability cards must be fully visible in the white zone.

## Page-Specific Prompt Enrichment

### Front Page (Page 1)

```
TOP ZONE (top 32% of page): A solid rectangle filled with #2F6FED (Brand Blue) spanning the full
page width. This zone contains:
- Headline: Manrope Bold, white (#FFFFFF), left-aligned, large.
- Subhead: Manrope Regular, white at 85% opacity, left-aligned, medium size, below headline.
- Optional: small white right-pointing angular chevron in top-right corner of the blue zone.

BOTTOM ZONE (68%): White (#FFFFFF) background containing:
- Section intro strip: label in Manrope Bold #1F2937, description in Manrope Regular #374151, left-aligned.
- 2x2 capability card grid: each card has colored top accent line (Blue/Green/Purple/Yellow),
  Manrope Bold title, Manrope Regular category label, B&W photo cutout (15-20% of card),
  Manrope Regular description. Cards have #E5E7EB borders.

Manrope font only. All four cards fully visible. White background for bottom zone.
```

### Back Page (Page 2)

Use the same blue header band for consistency. The header on page 2 contains only the section title (e.g., "Proven in Healthcare Compliance") in white Manrope Bold.

```
TOP ZONE (top 10%): Solid #2F6FED band, full width.
- Section title: Manrope Bold, white, large.

BOTTOM ZONE (90%): White (#FFFFFF). Proof cards, metrics, differentiators, CTA footer, same layout as theme 1 page 2.
```

## Imagery Guidance

Same personalization hierarchy as theme 1. B&W cutouts only in card zone (white background). Header zone contains no photo cutouts, only text on solid blue.

[[Work]]
