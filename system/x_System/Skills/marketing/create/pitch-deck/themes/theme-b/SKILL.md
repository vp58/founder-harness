---
name: oldproduct-deck-theme
description: OldProduct deck theme for image-skill deck generation. Dual-mode design (warm cream content slides + dark charcoal section dividers with glowing brain imagery). Cal Sans + Poppins typography, warm geometric editorial illustration style, and signature proposal motifs featuring small desk computers and lobsters.
user-invocable: false
allowed-tools: Read
version: 2.7
last_updated: 2026-03-24
---

# OldProduct Deck Theme

> [!note] DEPRECATED THEME EXAMPLE
> Example deprecation banner: mark retired themes clearly so agents never select or load them for new content; preserve retired theme specs for reference only, and link to your active brand guidelines.

Use this retired theme only as an example or for explicitly requested archival regeneration. For new decks, use the owner's active brand guide.

## Dual-Mode Design (Default)

All OldProduct decks use a dual-mode visual system with two slide backgrounds:

1. **Light slides** (content, data, metrics, comparison, timeline, closing): Warm cream (#FAF6F1) background with rich, detailed, architectural mid-century editorial illustrations (brain-as-library, brain-tree, building cross-sections). Illustrations are co-equal with text, not subordinate. Used for slides that carry detailed content.
2. **Dark slides** (section dividers, bold statements, title): Deep warm charcoal (#1a1614) background with glowing amber/golden brain imagery. Used for narrative transitions, opening hooks, and dramatic punctuation.

The alternation between light and dark creates visual rhythm and pacing. Typically 60-70% of slides are light and 30-40% are dark. Section dividers and key statement slides should be dark. Content-heavy slides should be light.

Each slide in `outline.json` must include a `"bg": "light"` or `"bg": "dark"` field. The render script selects the matching identity block (LIGHT_IDENTITY or DARK_IDENTITY) based on this field.

### Dark Slide Identity Block

Dark slides use these overrides (all other values inherit from the light identity block):

- **bg**: #1a1614 (deep warm charcoal, NOT pure black)
- **headline text**: #F5F0EB (warm white/cream)
- **body text**: #C8BDB3 (warm light gray)
- **accent**: #C4652A (burnt orange, same as light slides)
- **layout**: Text positioned in the left 50-55%, vertically centered. Right side reserved for dramatic warm-toned illustration.
- **visual style**: Glowing warm amber, burnt orange, and golden tones against charcoal darkness. Neural constellations, luminous brain structures, warm particle effects. Think bioluminescent warmth, ethereal and awe-inspiring. Brain-as-building metaphors rendered as illuminated palaces. Growth sequences (seedling to tree) in warm amber.
- **logo**: Use the WHITE logo variant (`original-logo-white.png`) for dark slides. The standard dark-text logo is invisible on dark surfaces.

## Deck Identity Block Values

Use these values to populate the Deck Identity Block in the outline. See "Dark Slide Identity Block" above for dark slide overrides.

- **art_direction**: Ultra-premium editorial design inspired by top-tier agencies like Pentagram, Collins, and Ragged Edge. Every slide must feel like a high-end magazine spread. Dual-mode design: **light slides** use cream backgrounds (#FAF6F1) with warm mid-century editorial illustrations; **dark slides** use deep warm charcoal (#1a1614) with glowing amber/golden brain imagery (see Dual-Mode Design section above). No slide should be text-only unless it is a QA escalation fallback (attempt 3 pure text, see QA Escalation Path). The vibe is luxury consulting meets warm editorial design. Think McKinsey production quality with Kinfolk magazine warmth. Polished and human, not enterprise-blue. Premium service business with impeccable taste.

- **palette**:
  - **Light slides**: bg #FAF6F1 (warm cream parchment, never pure white), headlines #2D2926 (near-black warm brown), body #6B6560 (muted warm gray), muted #9a8e88, cards #FFFFFF with borders #f0e4d8.
  - **Dark slides**: bg #1a1614 (deep warm charcoal, never pure black), headlines #F5F0EB (warm white/cream), body #C8BDB3 (warm light gray), glow accents #D4A843 (amber) and #E8B84B (golden).
  - **Both modes**: accent #C4652A (burnt orange/terra cotta, max one focal element per slide). Entirely warm palette. No blue anywhere. No cool tones. Orange accent used sparingly.

- **typography_direction**: Cal Sans for all headings (clean, modern display sans, single weight). Poppins Light (300) for body text, Poppins Medium (500) for emphasis and buttons. Large numbers use Cal Sans in accent orange. Typography should feel crisp, friendly, and premium, with clear hierarchy. No serif fonts.

- **layout_grammar**: Generous margins on all sides. **Headlines must have at least 120px (~11% of slide height) of clear space from the top edge of the slide. Target 130px. No headline may sit close to the top edge.** Side margins at least 80px. Bottom margin at least 60px. One idea per slide. Maximum breathing room. Content centered or left-aligned. Vertical centering for statement slides. When using cards, use 2-3 side by side maximum. Cards should be white with warm borders, 16px-style rounded corners, and very subtle soft shadows or elevation only if needed. **Centering and balance (critical):** AI image models have a consistent left-bias when rendering card layouts, timeline rows, and multi-element compositions. All horizontally-arranged elements (card rows, timelines, comparison columns) MUST be perfectly horizontally centered with EQUAL margins on left and right sides. Include explicit centering instructions in visual_notes for every multi-element slide. **Safe zone for dense slides:** Slides with 6+ items, tables, or complex layouts must fit within Y=160 to Y=860 (700px vertical band) to prevent top margin violations and bottom content cutoff at generation time.

- **visual_richness**: Every slide MUST include a rich, detailed illustration that is co-equal with the text, not subordinate to it. **Light slides**: warm mid-century editorial illustrations occupying **35-45% of the slide area** on the right side. These must be detailed, architectural, and scene-based (brain cross-sections as libraries, buildings under construction with brain domes, trees with brain canopies, vault doors with brains inside). NOT flat icons, NOT clipart, NOT simple icon compositions. Think detailed editorial magazine illustrations with depth, layering, and warmth. The illustration quality is what makes the deck premium. **Dark slides**: dramatic glowing brain imagery, neural constellations, warm particle effects occupying the right 40-50% of the slide. Style is ethereal bioluminescent warmth against charcoal. **Both modes**: Text takes the left 50-55% of the slide. Headlines and body must remain legible. If an illustration would push the headline above the safe zone, reduce the illustration. Use specific visual concepts in visual_notes (e.g. "brain rendered as a grand library with arched bookshelves and a spiral staircase") not vague tone descriptions (e.g. "simple supplementary visual"). Specific prompts produce rich illustrations; vague prompts produce clipart.

- **motifs**: Rounded pills, soft card containers, warm icon badges, thin warm dividers, restrained orange bullets, and proposal-specific imagery with small desk computers and lobster elements. Avoid geometric shape compositions in this example theme. For OldProduct proposal decks, intentionally include small desk computer and lobster visuals across multiple slides, for example desk setups with small desk computer hardware, subtle lobster icon badges, lobster line-art callouts, or warm editorial cutouts. Keep these elements professional and brand-consistent, never cartoonish. Prefer simple UI-like structure over typographic theater. No paper texture by default.

- **logo**: OldProduct logo on every slide, but it should NOT be generated in-render. Keep the top-right area empty during generation, then composite the real logo asset afterward. Never allow placeholder text (for example `logo`, `brand`, `mark`) or pale placeholder boxes in that zone. Logo variant selection is automatic based on background brightness (see Logo Variant Selection below). Preferred sources:
  - Light backgrounds: `Efforts/OldProduct/Marketing/Brand/logos/original/original-logo.png`
  - Dark backgrounds: `Efforts/OldProduct/Marketing/Brand/logos/original/original-logo-white.png`
  - If neither exists, export from the approved source SVG.
  - **Regular slides** (content, data, metrics, section): reserve a subtle top-right logo area (~28-32px height after compositing)
  - **Opening and closing slides** (title, closing): default to a larger integrated top-right logo treatment (~40-52px height) when requested by the brief
  - For opening/closing integrated treatment, keep one logo only and maintain clear spacing from headline and contact text
  - Compositing method is non-negotiable: use true alpha compositing only (`RGBA` + alpha mask/`alpha_composite`). Never draw a background rectangle, wipe box, clone patch, or matte fill behind the logo.

- **constraints**: **Light slides**: Warm cream background (#FAF6F1), never pure white. No glowing brains, neural networks, or generic AI imagery. Mid-century editorial illustrations only. **Dark slides**: Deep warm charcoal (#1a1614), never pure black. Glowing brain structures and neural constellations ARE permitted (see Dark Slide Illustration Style). **Both modes**: Accent orange on maximum one focal element per slide. No bullet-heavy slides (3-5 bullets max with orange markers). No blue anywhere. The entire palette is warm. No gradients. No cold sci-fi aesthetics. No geometric shape compositions (circles, triangles, squares as accents). No dot patterns in backgrounds unless explicitly requested. For proposal decks, include small desk computer and lobster motifs in at least 3 slides total while keeping them subtle and premium. If it looks like a generic venture-backed SaaS pitch deck, it is wrong.

## Illustration Style

OldProduct decks use two distinct illustration styles depending on slide background mode.

### Light Slide Illustration Style (for `"bg": "light"` slides)

**Style:** Rich, detailed, warm editorial illustration inspired by mid-century poster design. Not photography. Not 3D renders. Not photorealistic. NOT flat icons or clipart. NOT simple icon compositions. The illustrations must feel expensive, intricate, and hand-crafted.

**Visual language:** Detailed architectural scenes with depth and layering. Brain cross-sections rendered as grand libraries with arched bookshelves, spiral staircases, and lanterns. Buildings under construction with scaffolding around brain-shaped domes. Trees with brain-shaped canopies and visible root systems. Vault doors revealing glowing brains inside. Multi-story building cross-sections showing different departments. Every illustration should tell a visual story, not just decorate. The level of detail and craftsmanship is what separates a $50K agency deck from a generic SaaS pitch.

**Illustration palette:**

| Color | Usage |
|-------|-------|
| Burnt orange | Primary accent, key shapes |
| Muted coral | Secondary accent, warm highlights |
| Deep forest green | Contrast, depth, environmental elements |
| Olive green | Supporting tone, vegetation, secondary shapes |
| Clay brown | Grounding elements, structure |
| Warm beige | Light areas, fills |
| Pale sand | Backgrounds, negative space |

**Rendering rules:**
- Soft gradient shading inside shapes
- Subtle risograph grain, screenprint noise, halftone stipple texture in shadows
- Clean vector-like edges with rich interior detail and architectural depth
- Matte poster finish with layered, intricate compositions
- Balanced layout, layered geometric environment, generous negative space
- Transparent background (PNG alpha channel) when used as standalone assets

**Do not (light slides):**
- Photorealistic rendering or photography
- Robots, humanoid AI, android faces
- Glowing brains, neural networks, circuit boards
- Blue anything
- Neon, sci-fi, or cyberpunk aesthetics
- Corporate stock photography
- Complex 3D renders
- Floating or glowing logos
- Gradients overlaid on images

### Dark Slide Illustration Style (for `"bg": "dark"` slides)

**Style:** Dramatic warm bioluminescent imagery against deep charcoal. Ethereal, expensive, awe-inspiring. Think luxury gallery wall or premium museum installation.

**Visual language:** Glowing warm brain structures rendered as architectural masterpieces (palaces, libraries, cathedrals). Neural constellations with warm amber nodes and golden pathways. Brain-tree growth sequences. Warm particle and ember effects. Cupped hands holding luminous brains. Shattering/exploding geometric forms with warm golden light.

**Dark slide illustration palette:**

| Color | Usage |
|-------|-------|
| Warm amber (#D4A843) | Primary glow, node highlights |
| Burnt orange (#C4652A) | Accent glow, secondary warmth |
| Golden (#E8B84B) | Light rays, particle effects |
| Deep charcoal (#1a1614) | Background, shadow areas |
| Warm brown (#3D2B1F) | Structure, grounding elements |

**Rendering rules (dark slides):**
- Glowing, luminous quality against dark background
- Warm particle effects (embers, sparks, floating golden dots)
- Dramatic lighting with warm amber/golden sources
- Rich detail in glowing elements, deep shadow in background
- Architectural and organic forms (brain-as-building, brain-as-tree)

**Do not (dark slides):**
- Blue, cyan, purple, or any cool-toned glow
- Sci-fi or cyberpunk aesthetics
- Robots, humanoid AI, android faces
- Corporate stock photography
- Pure black backgrounds (use warm charcoal #1a1614)
- Cold or clinical lighting

### Image Generation Framework (both modes)

1. Check the slide's `bg` field to determine light or dark mode
2. Apply the matching illustration style above
3. Request images at the native deck size from `gpt-image-2`. Never call `crop_and_resize()` (deprecated) or any other post-production helper. On dimension mismatch, regenerate.
4. Slide images: 2048x1152 (native 16:9 from gpt-image-2)

## Proposal Visual Directive (Mandatory for OldProduct Proposals)

When the deck is a proposal (sales proposal, transformation proposal, or scoped engagement proposal), apply this imagery contract:

- Include small desk computer visual presence on at least 2 slides.
- Include lobster visual presence on at least 2 slides.
- At least 1 slide should include both motifs together in a coherent scene or composition.
- Motifs must feel intentional and premium, for example product desk scenes, editorial cutouts, subtle iconography, or section-divider hero moments.
- Do not let motif usage reduce legibility of core text.

## Palette Reference

### Light Slides

| Role | Hex | Name |
|------|-----|------|
| Background | #FAF6F1 | Warm cream |
| Headlines | #2D2926 | Near-black warm brown |
| Body text | #6B6560 | Muted warm gray |
| Muted text | #9a8e88 | Warm muted |
| Accent | #C4652A | Burnt orange/terra cotta |
| Border | #f0e4d8 | Warm border |
| Cards | #FFFFFF | White |

### Dark Slides

| Role | Hex | Name |
|------|-----|------|
| Background | #1a1614 | Deep warm charcoal |
| Headlines | #F5F0EB | Warm white/cream |
| Body text | #C8BDB3 | Warm light gray |
| Accent | #C4652A | Burnt orange/terra cotta |
| Glow primary | #D4A843 | Warm amber |
| Glow secondary | #E8B84B | Golden |

## Logo Note

The renderer must not generate the OldProduct logo for OldProduct-branded decks. The logo should be composited after slide generation using a real brand asset.

### Logo Variant Selection (MANDATORY)

Two logo variants exist. Select based on background brightness:

| Variant | File | Use when |
|---------|------|----------|
| Standard (dark text) | `Efforts/OldProduct/Marketing/Brand/logos/original/original-logo.png` | Light/cream backgrounds (brightness > 150) |
| White (white text) | `Efforts/OldProduct/Marketing/Brand/logos/original/original-logo-white.png` | Dark backgrounds (brightness < 100) |

**Hard rule:** Never composite the standard (dark text) logo on a dark background. The navy "OldProduct" wordmark is invisible on dark surfaces. Always use the white variant for dark-mode decks.

To determine which variant to use, sample the slide background brightness from corner patches. If average brightness < 100, use the white variant.

### No Pixel Alteration

**Never alter generated slide pixels.** Do not run any function that fills, clears, shifts, or paints over areas of a generated slide. If GPT generates artifacts in the logo zone, regenerate the slide with stronger prompt instructions. Composite the real logo directly onto the raw slide via alpha compositing.

If the standard logo PNG is missing, create it from the approved source SVG before assembly.

## OldProduct Domain

Use the domain approved for the deck on closing slides, in contact information and in URLs.

## QA Escalation Path

When a slide fails QA 3+ times due to imagery crowding text, overlapping bullets, or pushing the headline above the safe zone, escalate:

1. **First attempt**: Standard prompt with detailed, specific illustration in visual_notes (e.g. "brain rendered as a grand library with arched bookshelves and spiral staircases")
2. **Second attempt**: Reduce illustration size to max 25% of slide but keep it detailed and scene-based, not clipart
3. **Third attempt (escalation)**: Pure text fallback. "PURE TEXT on #FFFBF7. NO images. NO illustrations. JUST TEXT." This always produces correct margins and legibility.

The illustration-rich version is always attempted first. Pure text is the last resort, not the default. But a pure text slide that passes QA is better than an illustrated slide that fails QA.

**HARD RULE, No pixel manipulation to fix margin failures.** Margin violations are a prompt compliance problem, not a pixel problem. Do NOT invent post-processing functions (fill strips, shift content, paint borders) to mask margin failures. These spread artifacts to passing slides and do not fix the underlying generation issue. The only approved fix for a margin-failing slide is to re-prompt it following the escalation path above.

**HARD RULE, Post-processing scope.** During iteration (fixing specific slides), post-processing MUST only run on the slides being regenerated. Never re-process slides that already passed QA. The post-processing loop must iterate `slides_to_generate`, never the full `SLIDES` list. PDF assembly is the only step that reads all slides (without modifying them). Violating this rule causes double logos and accumulated artifacts across the entire deck.

**HARD RULE, No custom functions in deck scripts.** All post-processing logic (logo compositing, background sampling, PDF assembly, Drive upload) lives in `x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py`. Do not add pixel manipulation, margin enforcement, or QA helper functions directly to a deck-specific script. If a new reusable function is needed, add it to `x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py` first and import it.

## OldProduct QA Addendum (Release Blockers)

Do not ship if any slide has:

- **Dark or black background (RELEASE BLOCKER, light slides only):** GPT Image 1.5 occasionally generates slides with dark/black backgrounds instead of warm cream (#FAF6F1). This must be caught programmatically before any other post-processing. Sample the four corner patches (20x20px each), compute median RGB brightness. If brightness < 100 AND the slide's `bg` field in outline.json is `"light"`, the slide is broken and must be regenerated. **Exception:** Slides with `"bg": "dark"` in the outline are intentionally dark section dividers. These should NOT be flagged as failures. The QA gate must check the outline's `bg` field before flagging dark backgrounds. For dark slides, use the white logo variant (`original-logo-white.png`) during compositing.
- **Headline too close to top edge** (must have at least 120px (~11% of slide height) from top edge. Target 130px). This is the most common failure mode with AI-generated slides (70%+ failure rate without MARGIN_RULE prefix). Check EVERY slide. If a slide fails, re-prompt using the escalation path, do not pixel-fix.
- **Text alignment mismatch**: If the prompt says "centered", the text must be at the exact horizontal center of the slide (equal space left and right). If "centered vertically", equal space above and below. AI image models frequently render text off-center. Check EVERY slide that should have centered content (statement slides, data slides, closing slides, metric grids, card layouts).
- **Card/timeline/grid layout not balanced**: Card rows, timeline rows, and multi-element horizontal compositions must have equal margins on left and right sides. AI models have a consistent left-bias that leaves more empty space on the right. Check EVERY slide with horizontally-arranged elements.
- **Bottom content cutoff**: If the generated slide has content running into the bottom edge, regenerate using the safe zone directive (all content within Y=160 to Y=860). Do not attempt to fix this with pixel shifting, regenerate.
- **Double logos**: GPT Image 1.5 generates logo-like elements in the top-right corner despite "empty" instructions. If a slide has a generated logo artifact, regenerate it with stronger no-logo prompt language. Never paint over artifacts. Composite the real logo directly onto the raw slide.
- Duplicate content items (AI models sometimes repeat bullet points)
- Stray top-margin punctuation or clipped title starts
- Duplicate headline fragments
- Placeholder residue in the top-right reserved zone
- Edge artifacts (dark bars or partial frame overlays)
- Any visible opaque box or patch behind the composited logo
- Insufficient side margins (text within 80px of left/right edges)
- Bottom content crowded against the bottom edge (less than 60px clearance)

### Mandatory Post-Processing Pipeline for OldProduct Decks

The following pipeline runs after slide generation and before PDF assembly. These are non-optional. When using parallel sub-agent generation (batches of 8), run the post-processing pipeline after ALL generation batches complete, not after each batch. Logo compositing and PDF assembly happen only after all slides are generated and post-processed.

**Iteration scoping rule:** During iteration (editing specific slides), run this pipeline ONLY on the regenerated slides. Never re-process slides that already passed QA. Re-running logo compositing on already-processed slides causes double logos. PDF assembly is the only step that touches all slides (it reads existing PNGs without modifying them). Post-processing scripts must iterate `slides_to_generate`, not the full `SLIDES` list.

1. **QA check** (read-only): background color, top margin band (top 120px clear), bottom margin band (bottom 60px clear). Flag failures, do not pixel-fix.
2. **For any QA failures**: regenerate using the escalation path (standard → reduce illustration → pure text). Never alter slide pixels.
3. **Logo compositing** (real brand asset via alpha compositing from `x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py`)
4. **PDF assembly** (reads all slides from disk without modifying them, always global)
5. **Drive upload**

When a slide fails OldProduct QA gates (headline margin, card centering, logo zones), regenerate by spawning a dedicated sub-agent (batched with other regen agents per the image skill's parallel architecture at `marketing/create/image/SKILL.md`). Prepend the OldProduct-specific enhanced prompt and MARGIN_RULE prefix.

**Deck directory pattern:** Each deck lives at `/tmp/marketing/create/pitch-deck/{slug}/` with a `slides/` subdirectory. The slug matches the vault working document filename (e.g. `oldproduct-overview-v2`).

**Triple prompt prefix (MARGIN_RULE):** Every OldProduct slide prompt must be prefixed with all three rules combined:
1. Safe zone (Y=160 to Y=860)
2. Centering (anti-bias compensation for GPT's left and top bias)
3. Top-right corner empty (for logo compositing)

This triple prefix is the minimum required to get acceptable first-pass results.

## Slide-Specific Prompt Enrichment

Append these notes to the per-slide prompt (via `visual_notes`) for OldProduct-branded decks:

### Title Slide
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. HERO COMPOSITION: Large Cal Sans headline (120pt+) in near-black (#2D2926), positioned in the left 45% of the slide. Subtitle in Poppins Light below in muted gray (#6B6560). On the RIGHT 50% of the slide, a BREATHTAKING, HIGHLY DETAILED warm editorial illustration that visually represents the deck's core concept. This must be the most impressive illustration in the deck: a brain rendered as a grand architectural masterpiece (a cathedral-library with arched bookshelves, spiral staircases, vaulted ceilings, lanterns, and a silhouette of a person standing inside looking up). The brain structure should have visible roots extending below like a tree. Rich, layered, intricate mid-century poster style with warm OldProduct tones (burnt orange, clay brown, deep forest green). The composition should feel like a premium brand launch. This illustration sets the visual standard for the entire deck. NO dot patterns in background, NO flat icons, NO clipart."

### Content Slide
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. DEFAULT SPLIT LAYOUT: Headline in Cal Sans (#2D2926), left side taking 50-55% width. Body content (bullet items with burnt orange #C4652A circle markers, max 3-5 items) below the headline on the left. On the RIGHT SIDE (35-45%), a RICH, DETAILED warm editorial illustration that is co-equal with the text. The illustration must be a detailed, layered, architectural scene, NOT flat icons or simple clipart. Examples of the quality level required: a brain rendered as a multi-story library with arched bookshelves and spiral staircases; a building under construction with scaffolding and a brain-shaped dome; a tree with a brain canopy and deep roots; a vault door opening to reveal a glowing brain. Mid-century poster style with depth, texture, and architectural detail. Warm OldProduct tones (burnt orange, clay brown, deep forest green, olive). The illustration quality is what makes the deck feel like a $50K agency produced it. White card containers with warm borders (#f0e4d8) are acceptable alternatives for structured data slides. When using cards, timelines, or any horizontally-arranged elements, they MUST be perfectly horizontally centered with EQUAL margins on left and right sides of the slide. For slides with 6+ items or complex layouts, all content must fit within the safe zone: Y=160 to Y=860. For proposal decks, prefer including either a small desk computer desk visual or a subtle lobster motif."

### Statement Slide (section divider) - Light variant
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. Cal Sans headline in near-black (#2D2926) positioned in the left 50-55% of the slide, vertically centered. On the RIGHT SIDE (35-45%), a rich, detailed warm editorial illustration that reinforces the statement. The illustration should be architectural and scene-based (brain-as-library, brain-tree, building cross-section), NOT a flat icon or simple composition. Mid-century poster style with depth and layering. Warm OldProduct tones. Must stay within the Y=160 to Y=860 safe zone. If decorative elements cause bottom-margin QA failures, reduce illustration size."

### Statement Slide (section divider) - Dark variant (DEFAULT for section dividers)
"Deep warm charcoal (#1a1614) background, NOT pure black. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. Cal Sans headline in warm white (#F5F0EB), positioned in the left 50-55% of the slide, vertically centered. Optional subtitle in warm light gray (#C8BDB3) Poppins Light below the headline. RIGHT SIDE (40-50%): A breathtaking warm-toned illustration that glows against the dark background. Glowing warm amber, burnt orange, and golden tones. Neural constellations, luminous brain structures rendered as architectural palaces, brain-trees with root systems, warm particle/ember effects floating upward. The imagery should feel ethereal, expensive, and awe-inspiring. Think bioluminescent warmth against charcoal darkness. No blue, no cyan, no cool tones. All glow effects in warm amber and golden. Headlines must have at least 120px of clear space from the top edge."

### Data Slide
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. Single large number in burnt orange (#C4652A) Cal Sans, centered both horizontally and vertically on the slide with EQUAL space on all sides. Supporting context sentence below in muted gray (#6B6560). The number dominates the slide. Optional small label pill above. For proposal decks, use an understated side visual with a small desk computer or lobster-themed badge."

### Comparison Slide
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. 2-3 white cards side by side. The row of cards MUST be perfectly horizontally centered with EQUAL margins on left and right sides of the slide. Each card has 16px-style rounded corners, subtle warm borders (#f0e4d8), and optional very soft shadow. Title at top of each card in Cal Sans, 3-5 items with burnt orange (#C4652A) bullet markers. One card can be highlighted with an orange border or orange title treatment to show the recommended option. For proposal decks, include a contextual small desk computer object or lobster accent in the surrounding layout."

### Closing Slide
"Warm cream (#FAF6F1) background. Keep the top-right area empty for post-processing; do NOT render any logo, wordmark, placeholder label, or placeholder box there. PREMIUM CLOSING: CTA headline in Cal Sans (#2D2926), centered, in the upper-center of the slide. Below, a white rounded card (#FFFFFF) with subtle warm shadow containing pricing or contact details. URL or contact in burnt orange (#C4652A) below the card. BACKGROUND: A large semi-transparent (20% opacity) warm-toned illustration (matching the title slide's visual) centered behind the text, creating visual continuity and bookending the deck. The illustration should be very faint, acting as a watermark. Clean, premium, memorable closing."

## Brand File

Full design system: `Efforts/OldProduct/Marketing/brand.md`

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
