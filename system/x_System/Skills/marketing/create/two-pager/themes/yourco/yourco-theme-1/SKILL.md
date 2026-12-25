---
name: yourco-theme-1
description: yourco-theme-1, Classic white. White background, Brand Blue accent, top-right logo on white. The default YourCompany two-pager theme. White backgrounds, B&W photo cutouts, geometric shapes in brand colors, Manrope font, Apple-inspired simplicity. Adapted for portrait document format.
user-invocable: false
allowed-tools: Read
version: 1.0
last_updated: 2026-03-01
---

# YourCompany Two-Pager Theme

Load this theme when generating two-pagers for YourCompany. Source of truth: https://internal.company.example/

## Document Identity Block Values

Use these values to populate the Document Identity Block.

- **art_direction**: Modern enterprise product handout inspired by PwC/McKinsey event collateral and Apple's product marketing. Pure white backgrounds with generous white space. The KEY layout pattern is a 2x2 CARD GRID on page 1 where each capability gets its own card with a B&W photo cutout, bold title, category label, and short description. Cards use different brand color accent lines for visual distinction. Header has a geometric accent shape (angular chevron or triangle) in Brand Blue. Page 2 uses side-by-side proof cards with pastel tints. The design should feel like a premium conference handout or booth leave-behind. Apple meets Stripe meets McKinsey. Calm, confident, enterprise-grade. The card grid is the defining visual of the document.

- **palette**:
  - bg: #FFFFFF (pure white, always)
  - primary: #1F2937 (Ink, headlines)
  - body: #374151 (Charcoal, body text)
  - subtitle: #4B5563 (Slate, subtitles and secondary text)
  - accent: #2F6FED (Brand Blue, primary accent)
  - brand_colors: #2F6FED (Blue), #16A34A (Green), #F59E0B (Yellow), #DC2626 (Red), #7C3AED (Purple), #EA580C (Orange)
  - Each brand color has a full shade range (pastel, light, disabled, default, hover) available. See Palette Reference tables below.
  - card_fills: #F1F5F9 (Smoke)
  - card_borders: #E5E7EB (Fog)
  - Palette notes: Cool-toned neutrals (blue-gray family). Full shade range available for shapes, metric cards, and accent backgrounds.

- **typography_direction**: CRITICAL: Use Manrope font for ALL text on every page. Manrope Bold for headlines and zone headers. Manrope Regular for body text. Manrope is a rounded, friendly sans-serif with soft terminals. Never use any other font. Never use Inter, Helvetica, Arial, or any serif font. The entire document uses one font family: Manrope. Headlines are bold weight, body is regular weight. Strong size contrast between headline and body. Numbers on metric displays use Manrope Bold, large and prominent.

- **layout_grammar**: Portrait orientation (US Letter 8.5x11"). Generous margins on all sides (8-10%). Top-right corner remains clear for post-composite brand anchor on every page. Page 1 has three stacked zones: (1) Header (18-20%): headline, subhead, geometric accent shape in top-right. (2) Section intro strip (~5%): thin accent line, platform label, one-line description. (3) 2x2 Card Grid (65-70%): four equal capability cards, each with colored accent line at top, bold title, category, B&W photo cutout, 2-sentence description. Page 2: proof cards side-by-side (35-40%), differentiators + metrics two-column (25-30%), CTA footer (10-12%). Text left-aligned with strong left axis.

- **motifs**: B&W photo cutouts INSIDE capability cards on page 1 (one per card, 15-20% of card area, showing audience-specific scenes). Geometric accent shape (angular chevron or triangular motif) in Brand Blue in the page 1 header area. Different brand color accent lines at the top of each card (Blue, Green, Purple, Yellow). Proof cards on page 2 use pastel tint backgrounds from the brand palette. Metric displays use large bold numbers. Zone separators use subtle whitespace, not lines.

- **logo**: YourCompany logo is composited post-generation at top-right on every page:
  - **Both pages**: Top-right corner, positioned deep in the corner with tight margins (2-3%), small and consistent (~45px height). The logo is a quiet brand anchor and requires whitespace clearance above, below and to the left to avoid overlaps.
  - Use `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` for this white-background theme.
  - Never instruct the model to render, approximate, or describe the YourCompany logo in-page.
  - Never allow generated "company.example"/"yourcompany" wordmarks to remain after compositing.
  - Never add any patch, rectangle, mask, or background fill behind the composited logo.

- **constraints**: Page 1 has FOUR B&W photo cutouts (one per capability card), each 15-20% of the card area, personalized to the capability and target audience. Page 2 proof cards should include small customer logo images. White backgrounds only (#FFFFFF). No colored page backgrounds. No clip art, color stock photos, or generic illustrations. B&W cutouts must be high-contrast, cleanly separated from the white background, with no borders or drop shadows. No busy patterns or decorative elements. FONT CONSISTENCY IS MANDATORY: Manrope font for ALL text on EVERY page. No other fonts. No serif fonts.

## Palette Reference

### Primary Colors (shape accents)
| Name | Hex |
|------|-----|
| Brand Blue | #2F6FED |
| Green | #16A34A |
| Yellow | #F59E0B |
| Red | #DC2626 |
| Purple | #7C3AED |
| Orange | #EA580C |

### Color Tints and Shades (full range)
| Color | Pastel | Light | Disabled | Default | Hover |
|-------|--------|-------|----------|---------|-------|
| Blue | #EFF6FF | #DBEAFE | #A0CAED | #2F6FED | #3970A5 |
| Green | #F0FDF4 | #DCFCE7 | #AEE4D2 | #16A34A | #50987C |
| Yellow | #FFFBEB | #FEF3C7 | #FFDE7F | #F59E0B | #C89600 |
| Red | #FEF2F2 | #FEE2E2 | #F1B1BC | #DC2626 | #AE4E5B |
| Purple | #F5F3FF | #EDE9FE | #B6A4F3 | #7C3AED | #5238AF |
| Orange | #FFF7ED | #FFEDD5 | #FFC98C | #EA580C | #BF6E13 |

### Neutrals
| Name | Hex | Role |
|------|-----|------|
| Ink | #1F2937 | Headlines |
| Charcoal | #374151 | Body text |
| Slate | #4B5563 | Subtitles |
| Stone | #94A3B8 | Captions |
| Mist | #CBD5E1 | Borders |
| Fog | #E5E7EB | Card borders |
| Smoke | #F1F5F9 | Card fills |
| Ash | #F3F4F6 | Subtle bg |
| Snow | #F9FAFB | Page bg alternative |
| White | #FFFFFF | Default bg |

## Page-Specific Prompt Enrichment

Append these notes to the per-page prompt (via `visual_notes`) for YourCompany-branded two-pagers. Every enrichment block includes B&W photo cutout direction and font reminders. The cutout subject MUST be personalized to the target audience and topic.

### Front Page (Page 1)

"White (#FFFFFF) background. Keep the top-right corner clean for post-generation brand compositing. Large headline in Manrope Bold, left-aligned, in Ink (#1F2937). Subhead below in Manrope Regular, Slate (#4B5563). A geometric angular accent shape (chevron or triangular motif) in Brand Blue (#2F6FED) in the top-right area of the header for visual energy. Below the header, a thin Brand Blue horizontal line, then a platform label in Manrope Bold and one-line description in Manrope Regular. The main body is a 2x2 CARD GRID of four equal capability cards. Each card has: a thin colored accent line at the top (using different brand colors: Blue #2F6FED, Green #16A34A, Purple #7C3AED, Yellow #F59E0B), a bold title in Manrope Bold, a category label in parentheses in Slate, a small high-contrast B&W photo cutout (15-20% of card area) showing a hyper-personalized scene specific to the target audience and that capability, and a 2-sentence description in Manrope Regular Charcoal. Cards have subtle borders (#E5E7EB) or light background fills. The card grid IS the visual. FONTS: Manrope Bold for titles and labels, Manrope Regular for descriptions. No other fonts."

### Back Page (Page 2)

"White (#FFFFFF) background. Keep the top-right corner clean for post-generation brand compositing. Section title in Manrope Bold Ink (e.g., 'Proven in Healthcare'). Two customer proof cards side-by-side: each card has subtle border (#E5E7EB), pastel tint background (#EFF6FF blue or #F0FDF4 green), company/person name in Manrope Bold, industry tag in Slate, key metric rendered LARGE in Brand Blue (#2F6FED) Manrope Bold, supporting context in Manrope Regular Charcoal, optional quote in italics. These top proof cards must be two real customer case studies, not a platform proof card. Keep customer-count, integrations, certifications, and generic trust stats out of the proof cards and down in the metrics area. Below the proof cards: two-column layout. Left column has 2 differentiator bullets with Brand Blue circle markers, Manrope Bold labels, Manrope Regular descriptions. Right column has a 2x2 mini-grid of 4 key metrics: large numbers in Brand Blue Manrope Bold with small Manrope Regular labels beneath. CTA footer at bottom: keep it compact and clearly smaller than the rest of the page. Use a thin Brand Blue separator line, smaller action text in Manrope Bold centered, and three small icon-style compliance badges (SOC 2 Type II, HIPAA, ISO 27001) in Stone (#94A3B8) displayed as tight compact badges with reduced vertical padding. FONTS: Manrope Bold for headlines, labels, metrics. Manrope Regular for body. No other fonts."

## Imagery Guidance

When writing `visual_notes` for each page, describe a specific B&W photo cutout subject personalized to the target audience. Be concrete and specific. Two-pagers get fewer cutouts than decks (max 1 per page) so each one must count.

### Personalization Hierarchy (same as deck theme)

| Priority | Tier | Description |
|----------|------|-------------|
| 1 | **Company-unique** | Their actual HQ, campus, product, mascot |
| 2 | **Person/role-unique** | Recipient's exact work context |
| 3 | **Use-case-specific** | The exact workflow or problem being discussed |
| 4 | **Industry-specific** | Recognizable industry scene |
| 5 | **Generic professional** | AVOID |

For a two-pager with the card grid layout, page 1 needs FOUR cutout subjects (one per card), each personalized to the capability and target audience. Aim for tier-3 or tier-4 at minimum; tier-1 or tier-2 when possible. Page 2 proof cards may optionally include small cutouts but can skip them if content density is high.

### Industry Imagery Library

Reference `pitch-deck/themes/yourco/SKILL.md` for the full industry-specific imagery library (financial services, healthcare, manufacturing, real estate, technology, etc.). The same imagery ideas apply but scaled down for document format.

## Brand File

Full brand system: https://internal.company.example/
Voice and messaging: `Efforts/YourCompany/Marketing/yourco-brand.md`

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.
