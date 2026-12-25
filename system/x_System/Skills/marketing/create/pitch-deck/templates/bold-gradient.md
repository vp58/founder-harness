---
name: bold-gradient
description: High-energy gradient theme for modern and creative presentations. Vibrant color transitions, oversized typography, and confident visual drama. Inspired by Spotify Wrapped, Apple keynotes, and contemporary brand campaigns.
domain: Creative campaigns, product launches, brand presentations, marketing decks, conference keynotes
version: 1.0
last_updated: 2026-03-06
---

# Bold Gradient Theme

A high-energy theme for presentations that need to captivate and excite. Vibrant gradient backgrounds, oversized typography, and confident visual drama. Think Spotify Wrapped's boldness, Apple keynote's polish, and contemporary brand campaigns. For moments when restraint is not the goal -- impact is.

## Deck Identity Block Values

- **art_direction**: Bold, vibrant, and unapologetically dramatic. Full-slide gradient backgrounds in rich, saturated color transitions. Oversized typography that fills the frame. The deck should feel like a brand campaign, not a business report. Each slide is a visual statement. The gradients are smooth, cinematic, and intentional -- not rainbow chaos. Pick one gradient direction per deck and commit. White or near-white text on gradient backgrounds for maximum contrast. When alternating with white slides, the contrast creates powerful rhythm.

- **palette**:
  - gradient_start: #6366F1 (indigo, the dominant gradient origin)
  - gradient_end: #EC4899 (pink, the gradient destination)
  - gradient_alt_start: #8B5CF6 (violet, alternative gradient)
  - gradient_alt_end: #06B6D4 (cyan, alternative gradient destination)
  - bg_light: #FFFFFF (pure white for contrast slides)
  - primary_on_gradient: #FFFFFF (white text on gradient backgrounds)
  - primary_on_light: #111111 (near-black text on white slides)
  - body_on_gradient: rgba(255, 255, 255, 0.85) (slightly transparent white for body on gradients)
  - body_on_light: #6B7280 (gray for body text on white slides)
  - Palette notes: The indigo-to-pink gradient is the signature. Use it on 40-60% of slides. Alternate with pure white slides for rhythm and contrast. The violet-to-cyan variant provides variety for section breaks. Gradients should be smooth diagonal or radial transitions, never banded or harsh. On white slides, use near-black text with indigo as the accent color.

- **typography_direction**: Oversized bold sans-serif headlines that dominate the frame. 80-140pt on gradient slides, filling 40-60% of the slide area. Inter Black, Plus Jakarta Sans ExtraBold, or a similarly heavy geometric sans. Body text in medium weight, 22-28pt. On gradient slides, all text is white. On white slides, headlines in near-black with indigo accent. Use uppercase sparingly for maximum-impact statement slides. The type should feel like it belongs on a billboard.

- **layout_grammar**: Two alternating slide modes: (1) GRADIENT slides where the gradient fills the entire background and large white text dominates, and (2) WHITE slides with structured content, charts, and detailed information. Gradient slides are for statements, hooks, and big numbers. White slides are for evidence and detail. Content centered or left-aligned with generous margins. On gradient slides, text occupies the central 60-70% of the frame. On white slides, standard structured layout with left axis.

- **motifs**: Full-slide gradient backgrounds as the primary visual element. Subtle noise/grain texture (2-4% opacity) on gradients to add depth and reduce banding. Rounded pill shapes for tags and labels on white slides. Large geometric shapes (circles, rounded rectangles) in gradient fills as accent elements on white slides. No thin lines or delicate elements -- everything should feel bold and substantial. Data visualizations on white slides use gradient fills on the highlighted data points.

- **logo**: No default logo. Composite after generation. On gradient slides, use a white version. On white slides, use the standard color version. Position top-right or top-left.

- **constraints**: Gradients must be smooth and cinematic, never banded, striped, or rainbow. Maximum two gradient color pairs per deck. On gradient backgrounds, text must always be white for legibility. No dark mode (the gradients ARE the color). No serif fonts. No paper textures. No photography on gradient slides (the gradient is the visual). Photography only on white slides if needed. No more than 6-8 words per line on gradient slides. If a gradient slide has body text longer than 2 lines, move the content to a white slide instead.

## Palette Reference

| Role | Hex | Name |
|------|-----|------|
| Gradient start | #6366F1 | Indigo |
| Gradient end | #EC4899 | Pink |
| Alt gradient start | #8B5CF6 | Violet |
| Alt gradient end | #06B6D4 | Cyan |
| Light background | #FFFFFF | White |
| Text on gradient | #FFFFFF | White |
| Text on light | #111111 | Near-black |
| Body on light | #6B7280 | Gray |

## Gradient Variants

Swap the default gradient pair to match the brand or mood:

| Variant | Start | End | Mood |
|---------|-------|-----|------|
| Indigo-Pink (default) | #6366F1 | #EC4899 | Creative, energetic |
| Violet-Cyan | #8B5CF6 | #06B6D4 | Tech, innovative |
| Orange-Rose | #F97316 | #E11D48 | Bold, urgent |
| Emerald-Teal | #059669 | #06B6D4 | Growth, sustainability |
| Blue-Purple | #2563EB | #7C3AED | Professional, premium |

## Slide-Specific Prompt Enrichment

### Title Slide (Gradient)
"Full-slide smooth diagonal gradient from indigo (#6366F1) to pink (#EC4899) with subtle grain texture at 2-3% opacity. Oversized white headline text, 100-140pt, bold geometric sans-serif, centered or left-positioned. Subtitle in slightly transparent white (rgba 255,255,255,0.85), much smaller. The gradient and the typography ARE the design. No imagery, no shapes, no decoration beyond the gradient itself. Keep the top area clear for optional logo compositing."

### Content Slide (White)
"Pure white background. Bold headline in near-black (#111111). Body text in gray (#6B7280), left-aligned. Indigo (#6366F1) circle markers for bullet items. Content can use rounded pill-shaped tags or subtle indigo-tinted cards. Clean and structured to contrast with the gradient slides. Keep top area clear for logo compositing."

### Data Slide (Gradient)
"Full-slide gradient background (indigo to pink). Single massive metric in white, 120-160pt, bold, centered. Context text in transparent white below. The number fills the slide. Grain texture at 2-3% opacity. Nothing else competes for attention."

### Data Slide (White)
"White background. Hero metric in indigo (#6366F1), very large. Supporting chart or context below using gradient-colored data points (indigo-to-pink on the highlighted series). Clean, structured, evidence-focused."

### Metrics Slide (White)
"White background. 3-4 metric cards with subtle rounded borders. Featured metrics can have small gradient accent elements (a gradient bar, a gradient-filled circle). Large bold numbers in near-black with small gray labels. Clean and structured."

### Section Slide (Gradient)
"Full-slide gradient (use the violet-cyan variant #8B5CF6 to #06B6D4 for variety from the main gradient). Single bold statement in white, very large, centered. Grain texture. Maximum negative space. This slide is a visual punctuation mark between sections."

### Closing Slide (Gradient)
"Full-slide gradient (indigo to pink). Bold CTA in white, large and centered. Contact info in transparent white below. The gradient energy carries through to the final impression. Keep top area clear for logo compositing."

## Best For

Product launch keynotes, creative campaign presentations, brand reveal decks, marketing strategy presentations, conference talks, company all-hands, annual review presentations with high-energy delivery.
