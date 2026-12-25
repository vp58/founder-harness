# Style Presets (Visual DNA)

Generic visual identities for non-branded decks. For product-specific styling (YourCompany, etc.), use the product's deck theme at `marketing/create/pitch-deck/themes/{slug}/SKILL.md` instead.

Each preset provides all values needed to populate the Deck Identity Block. The identity block is prepended to every deck render prompt to ensure visual consistency across slides.

## clean-editorial (default)

### Identity Block Values

- **art_direction**: Magazine editorial aesthetic. Think Monocle, Kinfolk, or Cereal magazine. Warm, sophisticated, quietly confident. Layouts that breathe. The design should feel like a premium print publication, not a corporate PowerPoint. Natural textures are welcome as subtle background elements (linen, laid paper, warm concrete) but never busy or patterned.

- **palette**:
  - bg: #FAF6F1 (warm cream, like high-quality uncoated paper)
  - primary: #2D2926 (near-black warm charcoal for headlines)
  - body: #6B6560 (muted warm gray for body text)
  - accent: #C4652A (burnt orange/terra cotta, used sparingly for emphasis)

- **typography_direction**: Elegant serif headlines with substance (think Georgia Bold or Playfair Display). Clean sans-serif body text (Inter or similar) at light to regular weight. Large size contrast between headline and body. Headlines command attention; body text recedes respectfully.

- **layout_grammar**: Generous margins on all sides (at least 8% of frame width). Text left-aligned or centered, never justified. Vertical centering for sparse slides. Content lives in the central 70% of the frame. Whitespace is intentional and abundant.

- **motifs**: Thin horizontal accent lines in burnt orange as subtle separators. No geometric shapes, icons, or illustrations. The typography and whitespace ARE the design. Occasional subtle paper texture in the background.

- **constraints**: No stock photography. No clip art. No gradients. No drop shadows. No busy patterns. No blue tones. The entire palette is warm. If a slide feels busy, it needs fewer elements, not more styling.

**Best for**: Board decks, strategy presentations, thought leadership, investor updates

## bold-tech

### Identity Block Values

- **art_direction**: Dark-mode tech aesthetic. High contrast, sharp edges, confident negative space. Think Linear's website, Vercel's marketing, or a premium developer conference keynote. The dark background creates dramatic focus on content. Subtle luminous glow effects are acceptable on accent elements.

- **palette**:
  - bg: #1A1A2E (deep dark navy, almost black)
  - primary: #FFFFFF (pure white for headlines)
  - body: #B0B0C0 (cool light gray for body text)
  - accent: #00D4FF (electric cyan for emphasis, data, CTAs)

- **typography_direction**: Bold sans-serif headlines with strong weight (Helvetica Bold, Inter Bold, or similar geometric sans). Medium-weight sans-serif body. Tight tracking on headlines. Clean, technical precision in all letterforms. All caps for section dividers is acceptable.

- **layout_grammar**: Structured grid feel. Content left-aligned with strong vertical axis. Generous top/bottom margins. Headlines close to body text (tight vertical rhythm). Data and metrics can use card-like containers with subtle borders.

- **motifs**: Subtle grid lines or dot patterns in very low opacity (#FFFFFF at 5-8%). Thin cyan accent lines. Rounded-corner cards with subtle glow borders for data. No organic shapes. Everything is geometric and precise.

- **constraints**: No warm tones. No serif fonts. No paper textures. No organic or handmade aesthetics. No gradients except very subtle dark-to-darker background variations. Strictly cool palette.

**Best for**: Product demos, tech talks, SaaS pitches, engineering presentations

## minimal

### Identity Block Values

- **art_direction**: Extreme minimalism. Think minimalist industrial design or a pared-back product catalog. Nothing decorative. Every element is functional. The design is so restrained it borders on stark. Black text on white background. Let the content speak entirely for itself.

- **palette**:
  - bg: #FFFFFF (pure white)
  - primary: #000000 (pure black for all text)
  - body: #555555 (medium gray for secondary text)
  - accent: #000000 (monochrome, accent is just bolder black or a thin rule)

- **typography_direction**: Thin to regular weight sans-serif throughout (Helvetica Light, Inter Light). Headlines distinguished by size alone, not weight or color. Very large size differential between headline and body. Precise, clinical typesetting.

- **layout_grammar**: Maximum whitespace. Content occupies at most 50% of the slide area. Text can be positioned asymmetrically (lower-left, upper-right) for visual interest despite minimal styling. Large empty expanses are intentional.

- **motifs**: Thin black horizontal rules. Nothing else. No shapes, no color, no texture. The slide is white space, black type, and thin lines.

- **constraints**: Absolutely no color. No imagery. No textures. No shapes beyond thin horizontal rules. No bold weights. If any element feels decorative, remove it.

**Best for**: Data-heavy decks, investor updates, financial reviews, quarterly reports

## Domain-Specific Templates

For richer, more detailed visual identities tailored to specific industries and use cases, see the templates folder:

`marketing/create/pitch-deck/templates/`

| Template | Domain | Vibe |
|----------|--------|------|
| `neural-dark` | AI, deep tech, developer tools | Dark mode, gradient mesh, electric blue/violet accents |
| `web3-neon` | Crypto, blockchain, Web3, DeFi | Near-black, glassmorphism, purple-to-cyan gradient |
| `studio-mono` | Design agencies, creative studios | Monochrome, typography-first, alternating light/dark |
| `founder-clean` | Startups, seed/Series A fundraising | Clean white, single accent color, YC-inspired clarity |
| `dtc-editorial` | Ecommerce, DTC, consumer brands | Warm earth tones, serif headlines, magazine-style |
| `executive-slate` | Enterprise SaaS, B2B, consulting | Navy/slate, structured grids, consulting authority |
| `bold-gradient` | Creative campaigns, product launches | Vibrant gradients, oversized type, high energy |
| `warm-minimal` | Board decks, strategy, thought leadership | Warm cream, extreme restraint, functional simplicity |
| `columbia` | Vision pitches, moonshots, creative/luxury | Gilded Age Art Nouveau, sky blue & gold, BioShock Infinite-inspired |

Each template file contains full Deck Identity Block values (art_direction, palette, typography_direction, layout_grammar, motifs, constraints) plus per-slide prompt enrichment blocks. Load the template file and use its values the same way you would use a product theme.

**Template vs. preset:** Templates are more detailed than the inline presets above. They include slide-specific prompt enrichment, palette reference tables, and domain-specific constraints. Prefer templates over presets when the deck's domain clearly matches a template.

**Template vs. product theme:** Templates are generic visual identities. Product themes (at `themes/{slug}/SKILL.md`) encode a specific brand's colors, logo, and identity. Product themes always take precedence when a branded deck is requested.

## Custom Palettes

Users can skip presets/templates and pass hex values directly in the brief. When custom values are provided, assemble an identity block using the custom colors with clean-editorial as the structural template (layout grammar, motifs pattern) unless the user specifies otherwise.
