---
name: studio-mono
description: Monochrome design agency theme. Typography-first, alternating black and white backgrounds, radical whitespace, asymmetric layouts. Inspired by Pentagram, COLLINS, and Base Design.
domain: Design agencies, creative studios, brand consultancies, architecture firms, creative professionals
version: 1.0
last_updated: 2026-03-06
---

# Studio Mono Theme

A typography-first monochrome theme for design agencies, creative studios, and brand presentations. The deck itself is the portfolio piece. Inspired by Pentagram's restraint, COLLINS' confidence, and Base Design's Swiss precision.

## Deck Identity Block Values

- **art_direction**: Typography IS the design. Monochrome frame with radical restraint. Every slide should look excellent with zero imagery. Headlines at extreme scale become the visual element. Alternate between light and dark slide backgrounds to create rhythm and prevent fatigue. The aesthetic is editorial, not corporate. Think designed publication, not business template. Generous negative space everywhere. Content is deliberately placed in open space, not centered by default. Asymmetric compositions where text sits in one quadrant of the slide. The Golden Rule: if it looks like PowerPoint, strip it back further.

- **palette**:
  - bg_light: #F5F4F2 (warm white, like high-quality uncoated paper)
  - bg_dark: #1A1A1A (ink black, for alternating dark slides)
  - primary_on_light: #1A1A1A (ink black text on light backgrounds)
  - primary_on_dark: #F5F4F2 (warm white text on dark backgrounds)
  - secondary: #6B6B6B (graphite gray for captions, rules, secondary text)
  - accent: #E63B2E (vermillion red, used on maximum one element per slide, sparingly)
  - rule: #6B6B6B at 40% opacity (thin horizontal rules as separators)
  - Palette notes: 95% monochrome. The vermillion accent appears on at most 2-3 slides across the entire deck. It is a punctuation mark, not a color scheme. The alternation between warm white and ink black backgrounds is the primary visual rhythm.

- **typography_direction**: Typography-first. Headlines at extreme scale: 110-200pt on the 2048x1152 canvas. One word per line is acceptable. Display sans-serif for headlines (Neue Montreal, Sohne, or a clean grotesque). Light to regular weight sans-serif for body (Graphik, Inter Light). Use mixed weight within headlines for emphasis: "We design **systems**" where the key word is Black weight and surrounding words are Light. Tight tracking (-20 to -40) on uppercase headlines for density and tension. Stacked uppercase is a signature move. Type is the hero on every slide.

- **layout_grammar**: Establish a Swiss grid on the opening slides, then deliberately break it for visual energy. Content lives asymmetrically: text in the bottom-left quadrant, or the upper-right, or spanning the full width but pushed to one edge. Never default-center everything. Massive margins (minimum 100px on all sides). Content occupies at most 50% of the slide area. 40-60% of each slide is empty space. "Breathing slides" between sections: a single word, a section number, or just a color field.

- **motifs**: Thin horizontal rules (1px, graphite gray) to separate content zones. Oversized section numbers (200-400pt) at 8-12% opacity as background wayfinding. No shapes, no icons, no illustrations. Monochrome photography if imagery is needed (B&W, high-contrast, full-bleed). Subtle grain/noise texture overlay (3-5% opacity) on solid backgrounds for tactile depth. Registration marks or crop marks in corners as a subtle "designed artifact" touch.

- **logo**: No default logo. If needed, composite a monochrome (black or white) version after generation. On light slides, use black logo. On dark slides, use white logo. Keep it small and positioned top-right or bottom-left.

- **constraints**: No color photography. No icons or illustrations. No gradients. No drop shadows. No decorative elements of any kind. If an element is decorative rather than functional, remove it. No more than 2 fonts. Body text should never be centered. The monochrome discipline is non-negotiable. The vermillion accent is the only non-grayscale color allowed, and it must be used with extreme restraint. If every slide has red on it, the red means nothing.

## Palette Reference

| Role | Hex | Name |
|------|-----|------|
| Light background | #F5F4F2 | Warm white |
| Dark background | #1A1A1A | Ink black |
| Text on light | #1A1A1A | Ink black |
| Text on dark | #F5F4F2 | Warm white |
| Secondary text | #6B6B6B | Graphite |
| Accent | #E63B2E | Vermillion |

## Slide-Specific Prompt Enrichment

### Title Slide (Dark)
"Ink black (#1A1A1A) background with subtle grain texture at 3% opacity. Oversized headline in warm white (#F5F4F2), display sans-serif, stacked with one word per line. Extremely tight tracking. Subtitle in graphite (#6B6B6B), small, positioned away from the headline with deliberate asymmetry. Maximum negative space. The typography IS the design. No imagery, no shapes, no decoration."

### Title Slide (Light)
"Warm white (#F5F4F2) background. Oversized headline in ink black (#1A1A1A), display sans-serif, asymmetrically positioned (bottom-left quadrant or spanning the lower half). One word per line. Subtitle small and offset. 60% of the slide is empty space. Grain texture at 3% opacity."

### Content Slide (Light)
"Warm white background. Bold headline in ink black, left-aligned with strong vertical axis. Body text in graphite (#6B6B6B), light weight, positioned below with generous spacing. If using bullet items, use thin horizontal rules or em dashes as markers, not dots. Maximum 3-4 items. Thin 1px graphite rule below the headline. Content in the left 50-60% of the slide, right side empty."

### Content Slide (Dark)
"Ink black background with grain texture. Headline in warm white, left-aligned. Body text in a lighter gray (#9A9A9A). Thin rules as content dividers. Content pushed to one side with generous negative space on the other."

### Data Slide
"Ink black background. Single massive number in warm white, 150pt+, centered or left-positioned. Context text in graphite, small, below the number. Optional thin vermillion (#E63B2E) underline beneath the number as the one accent on this slide. The number fills the slide."

### Section Slide
"Alternating background (dark if previous was light, light if previous was dark). Single word or short phrase at extreme scale (150-200pt), bold display sans-serif. Positioned asymmetrically. Optional: oversized section number at 8-10% opacity in the background. Nothing else."

### Closing Slide (Dark)
"Ink black background. CTA in warm white, bold, large but not as oversized as section slides. Contact information in graphite below. Optional thin vermillion accent line. Clean, confident, editorial."

## Best For

Design agency capabilities decks, brand identity presentations, creative studio pitches, architecture firm proposals, portfolio reviews, design conference talks, art direction presentations.
