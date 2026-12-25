---
name: yourco-deck-theme
description: YourCompany deck theme for image-skill deck generation with YourCompany visual identity. White backgrounds, B&W photo cutouts, geometric shapes in brand colors, Apple-inspired simplicity.
user-invocable: false
allowed-tools: Read
version: 1.4
last_updated: 2026-04-24
---

# YourCompany Deck Theme

Load this theme when generating decks for YourCompany. Source of truth: https://internal.company.example/

## Deck Identity Block Values

Use these values to populate the Deck Identity Block in the outline.

- **art_direction**: Modern mixed-media editorial inspired by Apple's product marketing. Pure white backgrounds with generous white space. Visual elements combine two signature layers: (1) a high-contrast black-and-white photo cutout of a person, object, or scene relevant to the specific audience and topic of the deck, and (2) 1-2 simple flat geometric shapes (circles, triangles, squares) in bold solid colors from the brand palette layered behind the cutout. The B&W cutout is the visual anchor of most slides, taking up 30-40% of the slide area. Every slide should include at least one visual element (cutout, shape, or both). The cutout subject should be personalized to the deck's audience, not generic. If the deck targets a university, show that university's campus, students, and culture. If it targets healthcare, show hospitals, clinicians, and medical settings. The combination of realistic monochrome photography with abstract vector minimalism creates a clean, premium, trustworthy look. Apple meets Stripe. Calm, confident, enterprise-grade. The Golden Rule: if a design feels busy, simplify the cutout or reduce shapes, but do not remove imagery entirely. Text-only slides are the rare exception, not the default.

- **palette**:
  - bg: #FFFFFF (pure white, always)
  - primary: #1F2937 (Ink, headlines)
  - body: #374151 (Charcoal, body text)
  - subtitle: #4B5563 (Slate, subtitles and secondary text)
  - accent: #2F6FED (Brand Blue, primary accent)
  - brand_colors: #2F6FED (Blue), #16A34A (Green), #F59E0B (Yellow), #DC2626 (Red), #7C3AED (Purple), #EA580C (Orange)
  - Each brand color has a full shade range (pastel, light, disabled, default, hover) available for use. See Palette Reference tables below.
  - card_fills: #F1F5F9 (Smoke)
  - card_borders: #E5E7EB (Fog)
  - Palette notes: Cool-toned neutrals (blue-gray family). Full shade range available for shapes, backgrounds, and accents. Metric cards typically use pastel or light tint fills.

- **typography_direction**: CRITICAL: Use Manrope font for ALL text on every single slide. Manrope Bold for headlines. Manrope Regular for body text. Manrope is a rounded, friendly sans-serif with soft terminals. Never use any other font. Never use Inter, Helvetica, Arial, or any serif font. The entire deck uses one font family: Manrope. Headlines are bold weight, body is regular weight. Strong size contrast between headline and body. Numbers on metric cards use Manrope Bold, large and prominent.

- **layout_grammar**: Generous margins on all sides. Content left-aligned with a strong left axis. Text occupies the left 55-60% of the slide. The right 40-45% is reserved for visual elements (B&W photo cutouts layered with geometric shapes). When a cutout is present, it should be prominent and not squeezed into a corner. Geometric shape accents sit behind or beside the cutout, never overlapping text. One idea per slide. Maximum breathing room. White space is a design choice, not empty space.

- **motifs**: The primary visual motif is a B&W photo cutout (person, object, or environment relevant to the slide content and the deck's specific audience) layered with 1-2 flat geometric shapes (circle, triangle, or square) in brand colors. The cutout is the hero visual element; the shapes frame and accent it. Cutouts are positioned in the right third or right half of the slide. Shapes sit behind or partially overlap the cutout. Both cutout and shapes are simple, solid-fill, no gradients, no outlines. This cutout-plus-shape layering should appear on the majority of slides. Metric card slides are the one exception where pastel card layouts may replace the cutout motif. Vary the cutout subject and shape color across slides to maintain visual variety.

- **logo**: YourCompany logo on every slide, but it must NOT be generated in-render. Composite the real transparent logo asset after generation.
  - **Standard (White BG)**: Use `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` (1000x160px RGBA).
  - **Dark/Color Elements**: Use `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png` (1000x160px RGBA) when compositing over a dark B&W photo, a brand-colored shape, or any colored field (Brand Blue, Orange, etc.).
  - **Regular slides** (content, data, metrics, section): Use a small, subtle logo (~45px height after compositing) at top-right of the white background.
  - **Title slide**: Default to the standard dark-text logo variant, composited at the TOP-RIGHT on clean white background. Keep this corner explicitly empty in the generated image. Do not depend on a bottom-corner blue field for logo visibility.
  - **Closing slide**: Default to the standard dark-text logo variant, composited at the TOP-RIGHT on clean white background. Keep this corner explicitly empty in the generated image. Do not depend on a bottom-right blue field for logo visibility.
  - Never add any patch, rectangle, mask, wipe, or background fill behind the logo. Use true alpha compositing only.

- **constraints**: B&W photo cutouts are encouraged on most slides (they are core to the visual identity, not decoration). White backgrounds only (#FFFFFF). No colored slide backgrounds. No clip art, color stock photos, or generic illustrations. B&W cutouts must be high-contrast, cleanly separated from the white background, with no borders or drop shadows. No busy patterns or decorative elements. If a design feels busy, simplify the cutout or reduce shapes, but do not remove imagery entirely. FONT CONSISTENCY IS MANDATORY: Manrope font for ALL text on EVERY slide. Manrope Bold for headlines, Manrope Regular for body. No other fonts. Never use serif fonts. One idea per slide. 3-5 bullet items max.
  - **generation integrity**: Never repair a rendered slide with post-production image edits. No crop, resize, patch, cleanup, paint-out, background extension, clone, or margin correction is allowed after generation. The only permitted post-generation operation is compositing the official YourCompany logo asset with true alpha transparency. If any image defect remains after render, regenerate the slide with a better prompt.

## Logo Note

The renderer must not generate the YourCompany logo for YourCompany-branded decks. The actual logo asset (`Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` for standard white backgrounds or `logos/white/logo-white.png` for dark backgrounds) is mandatory and should be composited onto each slide after generation using alpha compositing.

Audit rule: inspect the top-right logo anchor corner on every slide before and after compositing. If the render inserted any partial logo, wordmark fragment, icon, or watermark near that anchor, regenerate the slide with stricter instructions forbidding logos or branding marks.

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

## Slide-Specific Prompt Enrichment

Append these notes to the per-slide prompt (via `visual_notes`) for YourCompany-branded decks. Every enrichment block includes B&W photo cutout direction and font reminders. The cutout subject MUST be personalized to the deck's specific audience and topic. Do not use generic imagery.

### Title Slide

**The title slide INTENTIONALLY OVERRIDES the standard left-text/right-cutout content-slide grammar.** It should feel like an asymmetric editorial cover with a strong left text block and a larger, integrated right-side environment. The title slide no longer depends on a bottom-corner colored field for logo placement; the top-right corner must stay clean for the composited logo.

"This is an asymmetric magazine-cover title slide. The slide is split vertically into two fields: a Brand Blue color field on the LEFT (55 percent of slide width, edge to edge, pure flat #2F6FED, no gradient, no texture) and a pure white field on the RIGHT (45 percent). A high-contrast black-and-white photographic cutout deeply personalized to the deck's target (a chef in a commercial kitchen for catering; a nurse at a patient bedside for healthcare; an analyst at a trading desk for financial services; the target's actual HQ exterior for an enterprise pitch, pull from the imagery_pool) is anchored on the right white field with the subject BLEEDING ACROSS the vertical seam, body and arms extending slightly into the blue field on the left. The cutout is the visual hero; the bleed across the seam is the editorial moment.

CRITICAL TYPOGRAPHY MARGIN RULE, THIS IS THE MOST IMPORTANT INSTRUCTION: Every piece of text on the blue field must be DEEPLY INDENTED from the slide's left edge with very generous breathing room. THE LEFT 10 PERCENT of the total slide width must be COMPLETELY EMPTY PROCESS BLUE SPACE with NO text. THE TOP 10 PERCENT of the slide height must also be EMPTY. AI image models render text too close to edges as a known bias, compensate aggressively, push text MUCH further from the left edge than feels natural. The headline should sit with the kind of confident breathing room you would see on a Pentagram-designed magazine cover or an Apple keynote slide. If text appears anywhere within the leftmost 10 percent of the slide, the slide is WRONG and must be regenerated, never pixel-fixed.

TYPOGRAPHY: Headline in Manrope Bold, very large display scale, pure white #FFFFFF, left-aligned, deeply indented. Subtitle in Manrope Regular, medium scale, soft white, directly beneath the headline at the SAME indented axis. Date in Manrope Regular, small scale, soft white, beneath the subtitle at the SAME indented axis. Multi-line headline for visual rhythm.

LOGO RESERVE SPACE: Reserve a clean empty area at the TOP-RIGHT of the slide on white background, with generous breathing room from both the top edge and the right edge of the slide. Composite the standard dark YourCompany logo here after generation. Do NOT render any YourCompany logo, wordmark, icon, or placeholder text anywhere in the generated image.

REGENERATION RULE: If the cutout bleeds into the logo reserve area, the white field feels cramped, or the title composition looks clipped or margin-cut, regenerate the slide. Never patch, erase, extend, or otherwise edit the rendered image after generation.

If this deck targets a specific company, also include that company's logo in its actual brand colors at moderate size positioned on the white right field where it best balances with the cutout, signaling 'this deck was made for you.'

HARD CONSTRAINTS: Pure flat #2F6FED for the left 55 percent, edge to edge, no gradient. Pure white #FFFFFF for the right 45 percent. High-contrast B&W cutout bleeding across the seam. Pure white text only on the blue field. NO em dashes anywhere. NO YourCompany branding rendered. FONTS: Manrope Bold for headline, Manrope Regular for subtitle and date. No other fonts."

### Content Slide
"Include a high-contrast black-and-white photo cutout of a person, object, or scene that illustrates the slide topic and is specific to the deck's target audience (e.g., for a university compliance slide: an administrator reviewing documents in a collegiate office; for an onboarding slide: a new employee at a desk with a welcome packet) ideally relevant to that specific company, positioned on the right. Layer 1-2 geometric shape (circle, triangle, or square) in a brand color behind the cutout. Text occupies the left, left-aligned. Numbered items should have the number rendered in Brand Blue (#2F6FED). Bullet items should have small blue circle markers. White background. FONTS: Manrope Bold for headline, Manrope Regular for body text. No other fonts. HARD CONSTRAINT: Do NOT render a YourCompany logo, wordmark, icon, or any 'company.example' / 'YourCompany' text anywhere on the slide, including in the top-right corner, on the laptop screen inside the cutout, on a mug in the cutout, or on any prop. The real logo is composited in a separate post-generation step; any rendered logo creates a duplicate-logo failure."

### Data Slide (single metric)
"The hero metric should be rendered very large in brand colors, positioned in the left half or center-left. Include a high-contrast black-and-white photo cutout of a person or object that contextualizes the metric and is specific to the deck's audience (e.g., for a research spending stat: a scientist in a lab; for a cost-saving stat: a team celebrating; for an efficiency stat: a clock or a streamlined production line), positioned in the right at moderate scale. Layer 1 geometric shape in a brand color behind the cutout. The metric remains the dominant element; the cutout adds visual richness without competing for attention. White background. FONTS: Manrope Bold for the metric number, Manrope Regular for context text. No other fonts. HARD CONSTRAINT: Do NOT render a YourCompany logo, wordmark, or any brand text anywhere. The real logo is composited post-generation; any rendered logo is a duplicate-logo failure."

### Metrics Slide (multiple metrics)
"Arrange metrics in rounded-rectangle cards with pastel tint fills (use different pastels: #EFF6FF blue, #F0FDF4 green, #FFFBEB yellow, #FEF2F2 pink, #F5F3FF purple). Each card has a large bold number and a small label beneath it. Cards have equal sizing and spacing. Optionally include a small B&W photo cutout or a single geometric shape accent above or beside the headline to add visual context. White background. FONTS: Manrope Bold for headline and metric numbers, Manrope Regular for labels. No other fonts. HARD CONSTRAINT: Do NOT render a YourCompany logo, wordmark, or any brand text anywhere. The real logo is composited post-generation; any rendered logo is a duplicate-logo failure."

### Section Slide
"Include a high-contrast black-and-white photo cutout of a person or scene that previews the upcoming section topic and is specific to the deck's audience (e.g., for a 'Solution' section: someone using technology confidently; for a 'Why Now' section: a forward-looking image like a sunrise over a campus or a person walking toward a building), positioned to one side, partially cropped by the slide edge for dramatic effect. Layer 1 large geometric shape (circle or triangle) in a brand color behind the cutout. The section text is positioned on the opposite side, bold and prominent. White background. FONTS: Manrope Bold for section text. No other fonts. HARD CONSTRAINT: Do NOT render a YourCompany logo, wordmark, or any brand text anywhere. The real logo is composited post-generation; any rendered logo is a duplicate-logo failure."

### Closing Slide

**The closing slide should bookend the title slide, but it does NOT need to mirror a rigid split-field layout.** It should feel integrated and atmospheric while preserving a clean top-right white area for the composited logo.

"This is the BOOKEND closing slide that intentionally MIRRORS the title slide layout. The slide is split vertically into two fields: a pure white field on the LEFT (45 percent of slide width, edge to edge) and a Brand Blue color field on the RIGHT (55 percent, pure flat #2F6FED, no gradient, no texture). The mirror of the title creates a closing parenthesis around the deck.

A high-contrast TRUE black-and-white photographic cutout (NOT color, NOT sepia, NOT a blue-tinted photograph, pure monochromatic B&W with deep blacks and bright whites) of a warm inviting scene specific to the deck's audience (a confident team, a handshake, a welcoming campus entrance, people collaborating, pull from the imagery_pool) is anchored on the left white field with the subjects BLEEDING ACROSS the vertical seam, bodies and arms extending into the blue field on the right.

CUTOUT COMPOSITIONAL ANCHOR (SCOPED TO THE CUTOUT ONLY, NOT THE SLIDE): Compose the cutout so its subjects sit grounded in the lower two-thirds of the left white field. The cutout is anchored toward the bottom of the left white field, not the top. Subjects' heads sit roughly at vertical center of the left white field, with torsos and hands extending downward. This keeps clean white space above the cutout's heads inside the left white field only. It does NOT introduce a top margin on the slide as a whole and does NOT shrink or inset the blue field on the right.

CRITICAL TYPOGRAPHY MARGIN RULE, THIS IS THE MOST IMPORTANT INSTRUCTION: All text on the blue field must be DEEPLY INDENTED from BOTH the seam (the blue field's left edge) AND the slide's right edge with very generous breathing room. The leftmost 5 percent of the blue field (immediately to the right of the seam) must be EMPTY breathing room before any text begins. THE RIGHT 5 PERCENT of the total slide width must also be EMPTY. THE TOP 10 PERCENT of the slide height must be EMPTY. AI image models render text too close to edges, compensate aggressively, push text MUCH further from the seam edge and the right edge than feels natural. If text appears within those forbidden zones, the slide is WRONG and must be regenerated, never pixel-fixed.

TYPOGRAPHY: CTA headline in Manrope Bold, very large display scale, pure white #FFFFFF, left-aligned with deep indent from the seam. Always include 'company.example' as the URL beneath the headline, in soft white Manrope Regular at the SAME indented axis. Multi-line headline for visual rhythm.

LOGO RESERVE SPACE: Reserve a clean empty area at the TOP-RIGHT of the slide on white background, with generous breathing room from both the top edge and the right edge of the slide. Composite the standard dark YourCompany logo here after generation. Do NOT render any YourCompany logo, wordmark, icon, or placeholder text anywhere in the generated image.

REGENERATION RULE: If the closing scene crowds the logo reserve, feels clipped at the top or bottom, or loses the intended integrated look, regenerate the slide. Do not repair the image in post.

If this deck targets a specific company (not an industry), include that company's logo in its actual brand colors at small size on the white left field, positioned where it best balances with the team cutout, signaling partnership. Do not include a target logo on industry-targeted decks where there is no single company recipient.

HARD CONSTRAINTS: Pure white #FFFFFF for the left 45 percent, edge to edge. Pure flat #2F6FED for the right 55 percent, edge to edge, no gradient. TRUE high-contrast pure B&W team cutout (no color tints, no sepia, no desaturated color). Pure white text only on the blue field. NO em dashes anywhere. NO YourCompany branding rendered. FONTS: Manrope Bold for CTA headline, Manrope Regular for URL. No other fonts."

### Visual/Mixed Content Slide
(Note: With the updated enrichment blocks above, B&W photo cutouts now appear on all slide types by default. Use this type when the image is the co-equal focus alongside text, not just an accent. For example, a product screenshot, a detailed diagram, or a portrait-style image that dominates the slide.)

"Render the subject as a high-contrast black-and-white photo cutout on the white background. The cutout takes up 45-50% of the slide (larger than on standard slides). Layer 1-2 geometric shapes (circle, triangle, or square) behind the subject in brand colors. No borders around the subject. Split layout: image on one side, text on the other. FONTS: Manrope Bold for headline, Manrope Regular for body text. No other fonts."

## Imagery Guidance (for outline visual_notes)

When writing the `visual_notes` field for each slide in the outline, describe a specific B&W photo cutout subject that is deeply personalized to the deck's target audience. Be concrete and specific. The more precise the cutout description, the better the rendered output will be. Never use generic "person at laptop" imagery. Every cutout should make someone look at the slide and think wow this is beautiful and "this was made specifically for us."

### Personalization dimensions

| Dimension | What to Include | Examples |
|-----------|----------------|----------|
| Iconic landmarks/buildings | Famous structures, campuses, headquarters, skylines specific to the target company or city | A company's HQ building, a city skyline, a famous campus building, a recognizable factory or facility |
| Industry environments | Workspaces where the audience operates daily | Trading floors, hospital wards, factory lines, law offices, construction sites, retail stores, server rooms, labs, warehouses, classrooms |
| Cultural symbols | Mascots, traditions, team imagery, institutional symbols, company artifacts | University crests, sports mascots, industry-specific awards, company logos as physical objects |
| People in context | Real-world scenes of the audience doing their actual work | Nurse at a patient's bedside, welder in a hard hat, analyst reviewing screens, teacher in a classroom, chef in a kitchen, pilot in a cockpit |
| Objects and tools | Physical items tied to the audience's industry | Stethoscopes, wrenches, legal gavels, shipping containers, circuit boards, microscopes, hard hats, test tubes, blueprints, barcode scanners |
| Architectural style | Building styles that evoke the target's world | Glass corporate towers, Gothic university spires, industrial warehouses, hospital corridors, modern open-plan offices, historic government buildings |
| Regional/seasonal touches | Location-specific imagery that grounds the deck in the target's geography | New England autumn, London skyline, Texas ranch landscape, Tokyo neon, Australian outback, tropical coastline |
| Audience-role specifics | Tailored to the actual recipient's title and daily work | For a CIO: server racks and dashboards; for HR: onboarding scenes and welcome kits; for a COO: operations control room; for a CFO: financial reports on a desk |

### Industry-specific imagery library

Use these as starting ideas when building the imagery pool for a deck. Mix and match across categories. Each deck should pull from 3-4 of these lists depending on the target.

**Financial services:** Trading floor with multiple screens, banker at a mahogany desk, vault door, stock exchange exterior, financial district skyline, hands signing documents, calculator and spreadsheets, marble bank lobby, security guard at a bank entrance, safe deposit boxes

**Real estate:** Property exterior with "For Sale" sign, real estate agent showing a home, blueprints spread on a table, keys being handed over, construction crane over a development, apartment building facade, home inspection scene, open house walkthrough, aerial view of a housing development, property management office

**Manufacturing:** Factory floor with assembly line, worker in safety gear operating machinery, quality inspector with a clipboard, warehouse with stacked inventory, forklift in a distribution center, robotic arm on a production line, industrial control panel, steel beams and welding sparks, shipping dock with trucks, clean room with gowned technicians

**Healthcare:** Doctor consulting with a patient, nurse at a hospital station, surgical team in an operating room, medical records on a clipboard, laboratory with test equipment, hospital corridor, ambulance exterior, pharmacy shelves, x-ray or scan image, medical device close-up, waiting room with patients

**Professional services:** Consultant presenting to a client, law office with bookshelves, accounting firm meeting room, architect reviewing blueprints, team in a glass conference room, whiteboard strategy session, client handshake, briefcase and documents, polished office reception, partners around a table

**Technology:** Developer at multiple monitors, server room with blinking lights, modern open-plan tech office, circuit board close-up, data center corridor, startup whiteboard with diagrams, product launch event, pair programming scene, API documentation on screen, network cables and switches

**IT & security:** Security operations center with screens, lock and shield imagery, fingerprint scanner, cybersecurity analyst reviewing alerts, firewall diagram, badge access system, camera surveillance room, incident response team at workstations, encrypted data visualization, network topology display

**Education:** Lecture hall with students, professor at a podium, library with tall bookshelves, graduation ceremony caps thrown, research lab with equipment, campus quad with trees, dormitory building, student studying at a desk, university administration office, athletic field or arena

**Government/public sector:** Capitol or government building exterior, public servant at a desk with files, city hall meeting room, municipal worker in the field, courtroom interior, public records office, community meeting hall, emergency services dispatcher, park ranger in uniform, civic event gathering

**Hospitality/food service:** Hotel lobby, chef in a commercial kitchen, restaurant dining room setup, hotel room turnover, front desk check-in, conference event space, catering preparation, housekeeping cart in a hallway, concierge at a reception desk, outdoor dining terrace

**Construction/engineering:** Hard hat worker reviewing plans on site, crane and scaffolding, surveyor with equipment, architectural model, building under construction, concrete pour, safety briefing on a job site, excavation machinery, bridge or infrastructure project, project manager at a construction trailer

**Logistics/supply chain:** Container ship at port, warehouse worker scanning packages, delivery truck on a highway, air cargo loading, distribution center conveyor belt, customs inspection, freight train cars, loading dock activity, supply chain dashboard on a monitor, last-mile delivery handoff

**Nonprofits/NGOs:** Volunteer team at work, community outreach event, donation collection, program manager meeting with beneficiaries, field office in a remote area, awareness campaign materials, gala fundraising event, board meeting, impact report presentation, community garden project

**Use case imagery (cross-industry):**

| Use Case | Imagery Ideas |
|----------|--------------|
| Employee onboarding | New hire at a desk with a welcome packet, team greeting a new member, orientation session in a training room, badge being handed over, first-day desk setup with a laptop and notebook |
| Client onboarding | Handshake in a meeting room, welcome email on a screen, client receiving a welcome kit, joint kickoff meeting, signed contract on a desk |
| ISO compliance | Auditor reviewing documents, compliance checklist on a clipboard, certification badge/seal, quality manual on a shelf, inspection in progress |
| Quality tracking | Inspector with a magnifying glass, quality control station on a factory line, defect tracking board, measurement tools (calipers, gauges), pass/fail sticker on a product |
| Document control | Filing cabinet with organized folders, person reviewing a policy document, version control comparison on screen, digital signature on a tablet, approved stamp on a document |
| HR workflows | Interview panel in a conference room, performance review meeting, benefits enrollment form, training session classroom, exit interview scene |
| Finance/accounting | Accountant at a desk with reports, invoice approval workflow, expense report with receipts, financial audit documents, budget review meeting |
| Operations | Operations dashboard on a large screen, shift handoff briefing, standard operating procedure manual, workflow board (kanban style), team standup meeting |

### Imagery prioritization (CRITICAL)

Always choose the most specific, unique imagery possible. Work down this hierarchy and use the highest tier available for each slide:

| Priority | Tier | Description | Example |
|----------|------|-------------|---------|
| 1 | **Company-unique** | Something only THIS company has. Their actual HQ building, their specific product, their mascot, a landmark on their campus, their branded environment. If it exists, use it. | "B&W cutout of [University]'s iconic Gothic stone clock tower" or "B&W cutout of [Company]'s flagship glass-and-steel headquarters tower" |
| 2 | **Person/role-unique** | Something specific to the recipient's exact role or department. Not just "an executive" but the specific work context of a VP of Compliance vs. a Head of Onboarding. | "B&W cutout of a compliance officer reviewing audit findings at a desk with regulatory binders" |
| 3 | **Use-case-specific** | Imagery tied to the exact workflow or problem being discussed on that slide. Not "operations" broadly, but the specific process. | "B&W cutout of hands sorting through a stack of paper employee onboarding forms" or "B&W cutout of a quality inspector measuring a part with calipers on a factory line" |
| 4 | **Industry-specific** | A recognizable scene from the target's industry. Use the industry imagery library above. | "B&W cutout of a hospital corridor with medical equipment" |
| 5 | **Generic professional** | AVOID. A "person at a laptop" or "team in a meeting" adds nothing. Only use if no higher-tier option exists (rare). | Never default here. Push harder on tiers 1-4. |

**The rule:** If you can replace the cutout description with "person at a laptop" and it means the same thing, the description is too generic. Go back and find something from tier 1-3.

During the OUTLINE step, research the target company/person to find tier 1 imagery and company assets. Look for: their HQ building name and architecture, their campus, their city skyline, their products, their mascot or logo as a physical object, famous spaces within their organization (e.g., a university's landmark library, a company's flagship auditorium, a hospital's famous wing). The 2 minutes spent researching pays off in a deck that feels bespoke.

### Target company assets (logo and product imagery)

During the OUTLINE step, research the target company to find:

1. **Their logo.** Search the web for the company's logo. Describe it precisely in the prompt so the renderer can produce a recognizable version (shape, colors, wordmark style). The target company's logo should appear on 1-2 key slides (typically the title slide and/or a "built for [Company]" slide) rendered in its actual brand colors, not B&W. This is the one exception to the B&W-only imagery rule: the target company's logo stays in color to feel personal and respectful.

2. **Their product or service imagery.** Find what the company makes, sells, or is known for. This could be their software UI, physical products, storefronts, vehicles, packaging, or flagship services. Describe these concretely in the slide prompts. Product imagery can be rendered as B&W cutouts (consistent with the YourCompany visual identity) or, for recognizable branded products, in muted/desaturated color to maintain visual identity while being identifiable.

3. **Their brand colors.** Note the target company's primary brand colors. Use these to inform which YourCompany shape_colors to pair with their imagery (complementary, not clashing). If the target's brand color is close to a YourCompany brand color, lean into that one.

**How to integrate target company assets into slides:**

| Slide | Integration |
|-------|-------------|
| Title slide | Target company logo (in color, moderate size) near the subtitle or lower-left, plus reserved space for the YourCompany logo that will be composited later. Plus a hyper-personalized B&W cutout. The title slide should immediately signal "this was made specifically for you." |
| Problem/context slides | B&W cutouts of the target's actual environment, products, or facilities. Shows you understand their world. |
| Solution slides | B&W cutouts of their people using technology or workflows relevant to the pitch. |
| Social proof / "Built for you" slide | Target company logo (in color) alongside a tailored value statement. Optional: show their product or HQ as a B&W cutout with YourCompany geometric shapes framing it. |
| Closing slide | Only include target company logo if the deck targets a specific company (not an industry). If included, show it small beside the reserved YourCompany logo area, signaling partnership. The YourCompany logo itself is composited later from the real asset. |

**Logo rendering guidance for image-skill prompts:**
- Describe the logo precisely: "The [Company] logo, which is [description of the mark: a blue swoosh, a red bullseye, a green tree icon, etc.] followed by '[Company Name]' in [font style] text in [color]"
- Specify size relative to the slide: "moderate size, approximately 80-100px height"
- Specify position: "centered below the headline" or "positioned in the lower-left"
- Always note: "Render the [Company] logo in its actual brand colors, not in black and white"

### Rules for cutout descriptions in visual_notes
- Always describe the specific subject, pose/action, and setting in one sentence
- Use "high-contrast black-and-white photo cutout of..." as the standard phrasing
- Specify positioning: "positioned in the right third" is the default
- Always pair with at least 1 geometric shape and specify the brand color(s)
- Vary the subjects across slides: no two consecutive slides should use the same type of cutout (e.g., don't put a person at a desk on slides 2, 3, and 4)
- Vary the shape colors across slides (cycle through the 6 brand colors)
- Mix people, objects, environments, and architecture across the deck for visual variety
- Aim for at least 3-4 slides with tier 1 (company-unique) imagery in every deck

## Brand File

Full brand system: https://internal.company.example/
Voice and messaging: `Efforts/YourCompany/Marketing/yourco-brand.md`
