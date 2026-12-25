# Style Presets (Visual DNA)

Generic visual identities for non-branded two-pagers. For product-specific styling (YourCompany, etc.), use the product's theme at `two-pager/themes/{slug}/SKILL.md` instead.

Each preset provides all values needed to populate the Document Identity Block. The identity block is prepended to every two-pager render prompt to ensure visual consistency across both pages.

## clean-editorial (default)

### Identity Block Values

- **art_direction**: Magazine editorial aesthetic. Draw inspiration from premium independent lifestyle magazines. Warm, sophisticated, quietly confident. Layouts that breathe. The design should feel like a premium print publication, not a corporate Word document. Natural textures are welcome as subtle background elements (linen, laid paper, warm concrete) but never busy or patterned. For a two-pager, density is higher than a slide deck but the editorial feel remains. Content zones are clearly delineated with generous spacing between them.

- **palette**:
  - bg: #FAF6F1 (warm cream, like high-quality uncoated paper)
  - primary: #2D2926 (near-black warm charcoal for headlines)
  - body: #6B6560 (muted warm gray for body text)
  - accent: #C4652A (burnt orange/terra cotta, used sparingly for emphasis)

- **typography_direction**: Elegant serif headlines with substance (think Georgia Bold or Playfair Display). Clean sans-serif body text (Inter or similar) at light to regular weight. Large size contrast between headline and body. Headlines command attention; body text recedes respectfully. On a two-pager, body text is smaller than on a slide but remains fully legible at print size.

- **layout_grammar**: Portrait orientation (US Letter 8.5x11"). Generous margins (10% on all sides). Content organized in clear zones with whitespace separating each zone. Header zone at top (8-10% of page). Primary content zone (65-70%). Footer/CTA zone on page 2 (10-12%). Two-column layouts permitted for the body zone when content warrants it (e.g., features left, metrics right). Whitespace between zones is intentional and abundant.

- **motifs**: Thin horizontal accent lines in burnt orange as subtle zone separators. No geometric shapes, icons, or illustrations. The typography and whitespace ARE the design. Occasional subtle paper texture in the background.

- **constraints**: No stock photography. No clip art. No gradients. No drop shadows. No busy patterns. No blue tones. The entire palette is warm. If a zone feels busy, it needs fewer elements, not more styling.

**Best for**: Executive summaries, board materials, thought leadership briefs, high-touch sales collateral

## bold-tech

### Identity Block Values

- **art_direction**: Dark-mode tech aesthetic. High contrast, sharp edges, confident negative space. Draw inspiration from contemporary developer tools and premium technology conference handouts. The dark background creates dramatic focus on content. Subtle luminous glow effects are acceptable on accent elements. For a two-pager, the dark background makes content zones pop against the page. Information density works well in dark mode when zones are clearly bordered.

- **palette**:
  - bg: #1A1A2E (deep dark navy, almost black)
  - primary: #FFFFFF (pure white for headlines)
  - body: #B0B0C0 (cool light gray for body text)
  - accent: #00D4FF (electric cyan for emphasis, data, CTAs)

- **typography_direction**: Bold sans-serif headlines with strong weight (Helvetica Bold, Inter Bold, or similar geometric sans). Medium-weight sans-serif body. Tight tracking on headlines. Clean, technical precision in all letterforms. All caps for zone headers is acceptable.

- **layout_grammar**: Portrait orientation (US Letter 8.5x11"). Structured grid feel with clear vertical and horizontal axes. Generous margins (8% on all sides). Content zones defined by subtle borders or background tint variations (slightly lighter/darker navy). Header zone at top. Body zones in a clean grid. CTA footer with high contrast.

- **motifs**: Subtle grid lines or dot patterns in very low opacity (#FFFFFF at 5-8%). Thin cyan accent lines between zones. Rounded-corner cards with subtle glow borders for metrics and proof points. No organic shapes. Everything is geometric and precise.

- **constraints**: No warm tones. No serif fonts. No paper textures. No organic or handmade aesthetics. No gradients except very subtle dark-to-darker background variations. Strictly cool palette.

**Best for**: Product briefs, developer-facing collateral, tech partnership materials, SaaS feature sheets

## minimal

### Identity Block Values

- **art_direction**: Extreme minimalism. Draw inspiration from functional industrial design and minimalist product catalogs. Nothing decorative. Every element is functional. The design is so restrained it borders on stark. Black text on white background. Let the content speak entirely for itself. For a two-pager, this preset creates maximum scanability through extreme typographic hierarchy and whitespace.

- **palette**:
  - bg: #FFFFFF (pure white)
  - primary: #000000 (pure black for all text)
  - body: #555555 (medium gray for secondary text)
  - accent: #000000 (monochrome; accent is just bolder black or a thin rule)

- **typography_direction**: Thin to regular weight sans-serif throughout (Helvetica Light, Inter Light). Headlines distinguished by size alone, not weight or color. Very large size differential between headline and body. Precise, clinical typesetting.

- **layout_grammar**: Portrait orientation (US Letter 8.5x11"). Maximum whitespace. Content occupies at most 65% of the page area. Margins at 12% on all sides. Zones separated by generous whitespace, no visible dividers except occasional thin black rules. Text can be positioned asymmetrically for visual interest despite minimal styling.

- **motifs**: Thin black horizontal rules. Nothing else. No shapes, no color, no texture. The page is white space, black type, and thin lines.

- **constraints**: Absolutely no color. No imagery. No textures. No shapes beyond thin horizontal rules. No bold weights. If any element feels decorative, remove it.

**Best for**: Data-heavy briefs, financial summaries, investor one-pagers, internal reports

## Custom Palettes

Users can skip presets and pass hex values directly. When custom values are provided, assemble an identity block using the custom colors with clean-editorial as the structural template (layout grammar, motifs pattern) unless the user specifies otherwise.
