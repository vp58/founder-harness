---
name: yourco-theme-4
description: yourco-theme-4, Diagonal split header. Brand Blue angled block in top-left of header, white headline zone top-right. Colored card headers (full card title bands). Modern, tech-forward. Best for startup and innovation-focused audiences.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-04
---

# YourCompany Theme 4, Diagonal Split

The header uses a bold colored diagonal block anchored to the top-left, with the headline text sitting in the white zone to its right. Cards use colored full-width title bands instead of thin accent lines, a more modern, contemporary feel. The logo composites in white in the top-right header zone.

## Logo Handling

**Zone background:** Brand Blue (#2F6FED) diagonal block
**Logo asset:** `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png`
**Compositing position:** Top-right of the header zone, margin 65px from top and right page edges
**Logo width:** 200px
**Clearance:** Keep clear visual breathing room around the wordmark
**Never mention "logo" in the generation prompt.**
**Never allow generated "company.example"/"yourcompany" wordmarks in final output.**
**Never add any patch, rectangle, mask, or background fill behind the logo.**

## Document Identity Block Values

- **art_direction**: Modern enterprise handout with a bold diagonal design element. A Brand Blue angled block anchors the top-left corner of the header. The headline sits in the white zone to the right of the diagonal. Below the header, cards use colored full-width title bands (not just thin accent lines) for a more contemporary, tech-forward look. Inspired by modern SaaS marketing collateral, Notion, Linear, Vercel. Confident, structured, visually distinctive.

- **palette**:
  - diagonal_block: #2F6FED (Brand Blue)
  - header_text_in_white: #1F2937 (Ink, headline in white zone)
  - header_subtext: #4B5563 (Slate)
  - body_bg: #FFFFFF
  - card_title_bands: Blue #2F6FED, Green #16A34A, Purple #7C3AED, Yellow #F59E0B (full-width colored title section per card)
  - card_title_text: #FFFFFF (white text inside colored card title bands)
  - card_body: #374151 (Charcoal)
  - card_borders: #E5E7EB

- **typography_direction**: Manrope font ONLY. Headline in Manrope Bold dark (#1F2937) in the white header zone. Card titles in Manrope Bold white inside colored bands. Card descriptions in Manrope Regular Charcoal. No other fonts.

- **layout_grammar**: Portrait US Letter 8.5x11". HEADER ZONE (top 28%): Split by a diagonal line. LEFT PORTION: solid Brand Blue parallelogram/wedge occupying roughly the left 40% of the header, with a right-leaning diagonal edge. RIGHT PORTION: white background. Headline and subhead in white portion, left-aligned near the diagonal boundary. CARD ZONE (72%): white background with 2x2 grid. Cards have full-width colored title bands (not thin lines) with white title text inside the band, category label below in body area, B&W cutout, description.

- **motifs**: Diagonal color block is the defining visual. Full-width colored title bands in cards (more impactful than thin accent lines). B&W cutouts inside cards below the title band. No decorative shapes beyond the diagonal block.

- **logo**: White logo composited post-generation into the top-right corner. Asset: `logos/white/logo-white.png`.

- **constraints**: No generated text in the diagonal block, it is purely a color element. Manrope font only. All four cards visible. White text in colored card title bands.

## Page-Specific Prompt Enrichment

### Front Page (Page 1)

```
HEADER ZONE (top 28%): Two portions separated by a diagonal line:

LEFT PORTION, solid #2F6FED (Brand Blue) angled block:
- Contains only flat #2F6FED, no text, no element inside the block.
- Right edge is a clean diagonal line angling from upper-right to lower-right of the block.

RIGHT PORTION, white (#FFFFFF):
- Headline: Manrope Bold, #1F2937, left-aligned, large, starting just right of the diagonal boundary.
- Subhead: Manrope Regular, #4B5563, below headline.

CARD ZONE (72%): White background. 2x2 grid of four capability cards. Each card has:
- Full-width colored title band at the top of the card (Blue, Green, Purple, Yellow respectively).
  Title band contains: title in Manrope Bold white, category in Manrope Regular white at 80% opacity.
- Below the title band: B&W photo cutout (20-25% of card body area).
- Description: Manrope Regular #374151.
- Card border: #E5E7EB.

CARD TOP-LEFT (band #2F6FED): "AI Policy Generation" | "(AI + Docs)"
CARD TOP-RIGHT (band #16A34A): "Enforced Compliance Workflows" | "(Ops)"
CARD BOTTOM-LEFT (band #7C3AED): "Real-Time Risk Detection" | "(AI)"
CARD BOTTOM-RIGHT (band #F59E0B): "Audit-Ready Evidence" | "(Docs + Ops)"

Manrope font only. All four cards fully visible.
```

### Back Page (Page 2)

```
HEADER ZONE (top 12%): Same diagonal block structure but narrower band.
- LEFT: Small solid #2F6FED diagonal block. Flat color only inside.
- RIGHT: White zone with section title in Manrope Bold #1F2937.

BOTTOM (88%): White. Proof cards (use full-width colored top bands matching front page card style),
metrics, differentiators, CTA footer.
```

## Imagery Guidance

B&W cutouts sit below the colored card title bands. The contrast between the colored band and the B&W image below it is a defining visual of this theme. Personalize cutout subjects to audience and capability as in theme 1.

[[Work]]
