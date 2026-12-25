# Taste Gate Rubric

Score every check PASS, FAIL or N/A against the captured screenshots, frames or rendered pages. Cite the frame, viewport or slide for every FAIL.

## A. The 10 anti AI-slop checks (core)

Distilled from the 10 skills in BenjaminUIX's post. Each check names the skill it comes from, so a hard case can open that skill for detail. They apply to every medium, read "screen" as page, frame, slide or image.

1. **Grounded in the subject, not a template** (Frontend Design, Anti UI Slop). The layout comes from this product, audience and job. Fail: a hero, three icon cards and a CTA band that could sell anything. The 3-column icon grid is the top slop tell.
2. **One clear point per screen** (Hallmark, Impeccable). Each screen has one main message and one main action, with a visible hierarchy. Fail: five equal-weight elements, or two CTAs fighting.
3. **No default palette or gradient** (Taste Skill, UI UX Pro Max). Colors come from the brand tokens. Fail: purple to blue gradients, neon glow, glassmorphism or rainbow accents that are not in the brand system. Taste Skill's rule: never violet unless the brand is violet.
4. **Type with intent** (Hallmark, Impeccable). Brand fonts at a real type scale, with a clear size jump between levels and sane line length. Fail: default system or Inter-everywhere where the brand uses something else, all text one size, centered paragraphs.
5. **Real content, no filler** (Impeccable `clarify`, Taste Skill copy-lint). Real product names, real numbers we can source, specific words. Fail: lorem ipsum, "Unlock the power of", "seamless", "elevate", "revolutionize", invented stats, placeholder logos.
6. **Real or real-looking product UI** (Stageshow). Any product screen looks like the real app in its real tokens, or a faithful mock. Fail: wireframe boxes, a checklist standing in for a product, fake window dots on a styled card, a UI that makes the product look cheap.
7. **Every state covered** (Anti UI Slop, Vercel guidelines). Empty, loading, error, hover, focus, active and mobile states exist and look designed. For video and decks: no dead frame, no empty card, no blank slot. Fail: an empty ground, a missing image, a clipped label.
8. **Spacing and detail polish** (Make Interfaces Feel Better). Consistent spacing rhythm, optical alignment, matched corner radii, real shadows, no orphan words in headlines, nothing touching an edge or another element. Fail: uneven gaps, text against a border, misaligned icons.
9. **Motion with purpose** (Emil Kowalski). Motion explains or gives feedback, uses the right easing and duration, and never stalls the eye. Fail: everything fades up the same way, bouncy easing on serious UI, motion slower than about 300 ms on interactions, specks that move too small to read.
10. **Remove what does not earn its place** (Impeccable `distill`, our De-Slop step 4). Agents add stuff. Fail: decorative icons with no meaning, emoji as icons, extra containers, badges, dividers and copy that survive no "do we need this?" test.

## B. Brand fit (from `brands.md`)

11. **Tokens:** colors, fonts, radii and spacing match the property's system. Pull the actual values from its sources.
12. **Character and imagery rules:** the property's mascot, photo and illustration rules hold (e.g., mascot on-model and consistent with the brand's character sheet).
13. **Voice on the visual:** headlines and captions follow the property's copy rules (e.g., approved product claims, banned phrases, and required brand disclosures).
14. **No cross-brand bleed:** no visual bleed between distinct company brands, and no internal or staging links on any public property.

## C. Medium checks

**Pages:** desktop 1440 and mobile 390 both read well, no horizontal scroll, first screen states the point, every interactive state customized and checked, images load at the right ratio.

**Video:** first frame works as a thumbnail and hook, every line legible at phone width (the route's `legibility_qa.py` floor), mobile interactions shown clearly in realistic context, real product screens, captions inside safe zones (`video/_contracts/vertical-safe-zones.json`), no dead or black frames, end card on brand.

**Images:** anatomy correct (hands, faces, mascot proportions), no garbled text, brand colors, the subject fills the frame on purpose, dimensions match the destination (asset dimensions rule).

**Decks and docs:** one idea per slide, theme from the deck skill's `themes/`, nothing overflowing its box, logos correct, charts per the `dataviz` skill.

**Ads and thumbnails:** reads in under a second at feed size, one message, brand mark visible, platform safe zones respected.
