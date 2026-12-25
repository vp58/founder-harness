---
name: pitch-deck
description: Generate presentation decks as image-based PDFs. Full image-skill generation per slide. Prompt-first architecture for visually stunning, design-agency-quality decks.
argument-hint: "[brief description of the deck]"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, ToolSearch, WebSearch, WebFetch
version: 1.6
last_updated: 2026-12-22
exportable: true
---

# Skill: Deck Generation

Generates presentation decks where each slide is a 2048x1152 PNG image (native 16:9 from `gpt-image-2`) generated via the **image generation skill**, then assembled into a multi-page PDF. No post-production crop, resize, or pixel manipulation is permitted; the only allowed post-gen step is the brand logo composite. Any generation defect triggers a regeneration, never a patch.

The `image` skill (`marketing/create/image/SKILL.md`) is the single source of truth for model selection, API patterns, and rendering (crop-then-resize). The `pitch-deck` skill's core competency is writing prompts so precise that the image skill produces presentation-quality output with rich visuals, beautiful typography, and cohesive design across all slides.

Text accuracy tradeoff: image generation may occasionally misspell or drop words. A text review step catches and retries these. The visual quality gain far outweighs the occasional text imperfection.

Non-negotiable execution rule: if this skill applies, follow this workflow end-to-end. Always use the `image` skill for slide generation. Do not substitute a custom local renderer, a quick Pillow-only script, an ad hoc deck generator, or a custom `python-pptx` deck build path. Local helper scripts are allowed only when they call the `image` skill's functions, not when they bypass them. If the theme specifies an official logo asset, do not ask the render to generate that logo. Generate the slide without it, then composite the real asset afterward.

Default output contract: this skill produces image-based PDF decks with Google Drive links. Only produce local `.pptx` output when the user explicitly asks for `.pptx`.

Script location rule: any new deck-generation or deck-upload helper scripts must be created under:
`x_System/Skills/marketing/create/pitch-deck/scripts/`
Do not create these scripts at vault root.

## Dependencies

### Visual & Rendering
- `x_System/Skills/marketing/create/image/SKILL.md`: Core image generation, model selection, and native-size discipline. Deck slides MUST be requested at 2048x1152 via `gpt-image-2` with no post-generation crop or resize.
- `x_System/Skills/comms/SKILL.md`: voice pointer (for decks written as the owner)
- `x_System/Skills/marketing/create/pitch-deck/reference/style-presets.md`: visual DNA presets
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md`: Drive upload patterns
- Pillow (installed): PDF assembly + brand compositing
- requests (installed): API calls (managed via image skill patterns)

### Narrative & Content Strategy (Step 1: BRIEF)
- `x_System/Skills/marketing/create/presentation-narrative/SKILL.md`: Auto-invoked when no pre-existing content brief is found. Generates narrative framework, audience analysis, and structured content brief.

### Content & Research (Step 2: GATHER)
- `{reference_path}/{slug}-{purpose}.md`: content briefs (narrative arc, value props, proof; resolve reference_path from registry)
- `x_System/Skills/comms/person-research/SKILL.md`: deep research on target company/person (Apollo, web, CRM, vault)
- `x_System/Skills/comms/call-prep/SKILL.md`: pre-call research patterns (reusable for deck target research)
- `x_System/Skills/utilities/api/gmail-api/SKILL.md`: search email history with target
- `x_System/Skills/yourcompany/customer-research/SKILL.md`: YourCompany customer lookup for existing customer decks
- Attio MCP tools: CRM records, call recordings (`search-call-recordings-by-metadata`, `get-call-recording`, `semantic-search-notes`)
- `x_System/Skills/utilities/api/hubspot/SKILL.md`: HubSpot CRM call objects, Zoom/support call metadata, and recording review transcripts
- `x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py`: Wispr Flow background meeting notes and transcripts (plus `wispr-flow` MCP)

## Workflow

```
1. BRIEF       -> User describes the deck (topic, audience, slide count, style)
   1b. NARRATIVE -> If no content brief exists, auto-invoke presentation-narrative skill
                    (framework selection, content extraction, audience analysis, story arc)
2. GATHER      -> Collect source material (vault, CRM, recordings, emails, user input)
3. OUTLINE     -> Generate structured outline with per-slide specs + deck identity block
4. SELF-CHECK  -> Validate the outline internally and proceed unless there is a real blocker
5. GENERATE    -> One sub-agent per slide (parallel batches of 8) -> 2048x1152 PNG
6. ASSEMBLE    -> All slide PNGs combined into a single PDF
7. TEXT REVIEW  -> Review generated slides for text accuracy, auto-retry flagged slides
8. BRAND COMPOSITE -> Overlay official logo/brand assets after generation when the theme specifies them
9. UPLOAD      -> Upload the PDF to Google Drive and get its private link
10. ITERATE     -> User requests changes to specific slides -> regenerate only those -> reassemble -> re-composite -> re-upload
```

### Step 1: BRIEF

Parse the user's request. Extract or infer:
- **Topic/title** of the deck
- **Audience** (board, team, external, investors)
- **Slide count** (default: 8-12, aim for conciseness)
- **Style preset** or custom colors (default: `clean-editorial`)
- **Product** (if branded, load theme from `marketing/create/pitch-deck/themes/{slug}/SKILL.md`)
- **Purpose** (sales, partner, fundraising, onboarding, etc.)
- **Source material** (vault notes, URLs, pasted content)

If one or more of these are missing, infer the minimum viable assumptions from context and continue. Only ask the user a question when proceeding would create a material risk of generating the wrong deck (for example, two clearly different target companies fit the request, or required source material is missing for a target-specific claim).

**Content brief loading:**

If a product AND purpose are identified, check for a content brief at:
`{reference_path}/{slug}-{purpose}.md` (resolve reference_path from registry)

If found:
1. Load the brief
2. Use its `narrative_arc` to structure the outline (map arc sections to slide groups)
3. Use its curated value props, metrics, proof points, and audience adjustments as the content source
4. Apply its "Do Not Include" rules as hard exclusions
5. If the brief has an audience-specific adjustments table AND the user specified a target segment, apply the segment-specific overrides

When a brief is loaded, it replaces the need to separately load the full positioning, facts, and customer stories files. The brief's curated selections are sufficient.

If no brief found: **auto-invoke the presentation-narrative skill** (`marketing/create/presentation-narrative/SKILL.md`) to generate one. The narrative skill runs its full 7-step workflow (INTAKE, EXTRACT, ANALYZE, FRAMEWORK, ARCHITECT, VALIDATE, OUTPUT) and produces a content brief. Then load that brief and continue as above.

This means every deck now gets a narrative framework, audience analysis, and structured content strategy, even without a pre-existing brief. The narrative skill handles the thinking; this skill handles the rendering.

If the user explicitly says "skip narrative" or "quick deck" or provides a fully structured outline themselves, skip the narrative skill invocation and proceed with existing behavior (load positioning + facts + customer stories directly).

### Step 2: GATHER

Collect and structure all source material before building the outline. The brief (Step 1) provides the template content (which value props, proof points, narrative arc). GATHER provides the custom content: what we know about this specific target, their pain points, their context, and any direction from the owner.

**Source types (check in this order):**

1. **User-provided input.** Anything the owner shares directly: voice dumps, pasted text, bullet points, direction notes, "I want to emphasize X," links. This is highest priority. Capture it verbatim in the source material section, then extract key themes.

2. **Vault notes.** Search the vault for notes about the target company or person:
   - `Atlas/Companies/{company}.md` (company profile)
   - `Atlas/People/**/{person}.md` (person profile)
   - `Efforts/Work/Meetings & Sessions/` (meeting notes mentioning the target)
   - `Efforts/Work/Decks/` (previous decks for this target)
   - Glob/Grep for the company or person name across the vault

3. **CRM records and call transcripts (Attio + HubSpot).** If a company or person is identified:
   - `mcp__claude_ai_Attio__search-records` for the company/person
   - `mcp__claude_ai_Attio__search-call-recordings-by-metadata` for call recordings with the target
   - `mcp__claude_ai_Attio__semantic-search-call-recordings` with relevant keywords
   - `mcp__claude_ai_Attio__get-call-recording` to pull transcript/summary of relevant recordings
   - `mcp__claude_ai_Attio__semantic-search-notes` for CRM notes about the target
   - Search HubSpot contacts/companies/deals for associated call objects and Zoom/support call recordings.
   - For HubSpot calls with `hs_call_has_transcript=true`, load the full recording review transcript via the HubSpot API skill.
   - Search the Google Meet "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`): `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json`, match by title/time/attendee, and read the "Notes by Gemini" Doc via `docs_to_md.py <doc-id> --account work`. See `utilities/call-recordings` Phase F; canonical source list: `utilities/call-recordings/CALL_SOURCES.md`.
   - Search Wispr Flow background meeting notes: `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<company or person>" --json` (then `show <id>` for full summary, typed notes, and transcript; plus `wispr-flow` MCP).

4. **Email history (Gmail).** Search for relevant correspondence:
   - Search both personal and work inboxes for the company/person name
   - Look for discovery call notes, pain points mentioned, prior proposals sent
   - Extract key themes, not full emails

5. **Web research and enrichment.** If the target is external:
   - Company website, recent news, industry context
   - Person's LinkedIn profile, recent posts
   - Apollo enrichment via person-research skill if needed
   - Clearbit enrichment (`x_System/Skills/utilities/api/clearbit-api/SKILL.md`): company data by domain (industry, size, funding, tech stack), person data by email (title, bio, social), and company logo via `https://logo.clearbit.com/{domain}`

6. **Existing deck working documents.** Check `Efforts/Work/Decks/` for previous decks targeting this company or segment. Reuse content that worked, note what changed.

**Research triage (do this before gathering deeply):**

Explicitly decide whether this deck requires:

- **People research**: who the recipient is, their role, seniority, likely KPIs, and how they talk about the problem
- **Company research**: what the company does, its scale, current priorities, industry pressures, and what makes it unique
- **Customer research**: which proof points and analog customer stories are actually credible for this target

For a custom outbound or account-specific deck, the default answer is yes to all three. Do not skip this decision. The deck should reflect a deliberate research choice, not just whatever sources happen to be easiest to find.

**How research must be used:**

- **People research** shapes messaging: the pain points, language, tone, objections, and outcomes emphasized in the deck
- **Company research** shapes relevance: the strategic context, examples, headlines, and framing that make the deck feel specific to that organization
- **Customer research** shapes proof: the logos, stories, metrics, and analogs selected to make the pitch credible
- **People + company research** also shape imagery: the work environments, tools, locations, and scenes used on slides should match the recipient's world

Treat this as a hard requirement. Research is not decorative personalization. It is the source of truth for both content and visual direction.

**How deep to go:**

Not every source is needed for every deck. Scale the gather based on context:

| Deck type | Gather depth |
|-----------|-------------|
| Custom pitch for a specific company | Full gather: vault, CRM, recordings, email, web research |
| Generic sales deck (no specific target) | Brief only: content brief provides all the content needed |
| Internal team deck | Light: vault notes, user input |
| Iteration on an existing deck | Skip: source material already captured in the working document |

**Processing user voice dumps and freeform input:**

When the owner provides unstructured input (voice notes, stream of consciousness, bullet points), extract:
- Key messages they want to land
- Specific stories or anecdotes to include
- Things to emphasize or de-emphasize
- Audience-specific angles they're thinking about
- Any slides or content they're already envisioned

Structure the extracted points into the source material section. Preserve their original input too so nothing is lost.

**Output: Source Material section**

After gathering, present a summary of what was found:

```
## Sources Gathered

**User direction:**
- [Key points from the owner's input]

**Vault notes found:**
- [Company profile] - key details relevant to deck
- [Meeting note from {date}] - key takeaways
- [Previous deck] - what was used before

**CRM / Call recordings:**
- [Recording from {date}] - source: Attio, HubSpot, or Gong; key pain points mentioned
- [Attio/HubSpot notes] - deal stage, relationship context

**Email context:**
- [Email thread] - relevant prior communication

**Web research:**
- [Key facts about the target]
```

This summary feeds directly into the OUTLINE step. The outline should draw from both the content brief (template) and the gathered sources (custom).

### Step 3: OUTLINE

**Narrative structure:** Every deck follows a deliberate arc, not just a list of topics.
- Strong opening slide with a hook (a question, a surprising stat, a bold claim)
- Logical flow: problem/context -> solution/how -> evidence/results -> next steps/CTA
- Use progressive disclosure for complex topics (build up across slides, not all at once)
- Section divider slides to create rhythm and pacing between logical groups

**Per-slide content rules:**
- Slide title = the main message of that slide (benefit-oriented or question-driven, max 8 words). The title alone should tell the story if someone only reads titles.
- Maximum 4-5 items per content slide. Each item phrased as a complete idea, not a fragment.
- One key takeaway per slide. If a slide has two ideas, split it.
- Data slides: always include a clear takeaway sentence, not just the number.
- Suggest layout variety: mix content slides with data slides, section breaks, and metrics cards. Avoid 5 content slides in a row.

**Slide type selection guidance:**
- Open with `title` (hook + subtitle)
- Use `data` for a single striking statistic that anchors the narrative
- Use `content` for lists, explanations, features (with numbered or bullet items)
- Use `metrics` for multi-metric comparison cards
- Use `section` as a transition between logical groups (question or bold statement)
- Close with `closing` (CTA + URL/contact)

**Imagery personalization (IMPORTANT):**

Role and company research must directly guide the visual choices. Before brainstorming imagery, identify what the audience actually sees in their daily work and what environments or objects would immediately signal familiarity to them.

Before writing slide specs, brainstorm 8-12 specific visual imagery ideas that are deeply personalized to the deck's target audience. The goal is imagery so specific that the recipient thinks "this was made just for us." Think creatively across these dimensions:

- **Iconic landmarks/buildings**: The target company's HQ, their city skyline, a recognizable campus or facility. Research the specific organization.
- **Industry environments**: Workspaces where the audience operates daily (trading floors, hospital wards, factory lines, construction sites, server rooms, retail stores, law offices, classrooms, kitchens, warehouses)
- **Cultural symbols**: Mascots, traditions, team imagery, institutional artifacts. Every organization has unique cultural touchpoints.
- **People in context**: Real scenes of the audience doing their actual work (nurse at a patient bedside, welder in a hard hat, analyst reviewing multiple screens, teacher in a classroom, chef plating food, pilot in a cockpit)
- **Objects and tools**: Physical items tied to the audience's industry (stethoscopes, wrenches, legal gavels, shipping containers, circuit boards, microscopes, blueprints, barcode scanners)
- **Architectural style**: Building styles that evoke the target's world (glass towers, Gothic spires, industrial warehouses, hospital corridors, modern open-plan offices, historic government buildings)
- **Regional/seasonal touches**: Location-specific imagery that grounds the deck (New England autumn, London skyline, Texas landscape, Tokyo cityscape, tropical coast, desert sunset)
- **Audience-role specifics**: Tailored to the recipient's actual title (for a CIO: server racks; for HR: onboarding scenes; for a COO: operations control room; for a CFO: financial reports on a desk)

If the deck theme has an industry-specific imagery library (for example a product-specific or customer-specific theme), reference it for additional ideas. But always research the specific target to find unique imagery beyond the library.

**Imagery prioritization:** Always choose the most specific, unique imagery available. Prioritize in this order:

1. **Company-unique** (their actual HQ building, their mascot, their campus landmark, their specific product). This is the highest value. Research the target to find these.
2. **Person/role-unique** (the recipient's exact work context, not just "an executive" but the specific environment of a VP of Compliance vs. a Head of HR)
3. **Use-case-specific** (the exact workflow or problem on that slide, e.g., "hands sorting paper onboarding forms" not just "onboarding")
4. **Industry-specific** (recognizable industry scenes from the imagery library)
5. **Generic professional** (AVOID. "Person at a laptop" adds nothing. Push harder on tiers 1-4.)

**The rule:** If you can replace the imagery description with "person at a laptop" and it means the same thing, it's too generic. Go back and find something from tiers 1-3. Aim for at least 3-4 slides with tier 1 (company-unique) imagery in every deck when the chosen theme supports company-specific visuals.

Store these ideas in the outline as an `imagery_pool` array:

```json
{
  "imagery_pool": [
    "Target company's headquarters building exterior",
    "Industry-specific workspace scene",
    "Person in the target role doing their daily work",
    "Cultural symbol or landmark specific to the organization",
    "Tool or object closely tied to the audience's industry",
    "Regional/geographic imagery from the target's location",
    "Team or collaboration scene in the target's environment",
    "Object representing the use case (e.g., compliance checklist, onboarding welcome kit)"
  ]
}
```

Then assign specific imagery from the pool to each slide's `visual_notes`, varying subjects across slides. No two consecutive slides should use the same kind of primary visual treatment unless the theme intentionally calls for repetition. Mix people, objects, environments, and architecture. Let the active theme decide whether visual rhythm comes from colors, compositions, illustration styles, cards, or other motifs.

**Assembling the Deck Identity Block:**

During the OUTLINE step, assemble the identity block from the style preset or product theme. This block is prepended verbatim to every slide prompt. It is the mechanism that ensures visual consistency across all slides.

If a product theme exists at `marketing/create/pitch-deck/themes/{slug}/SKILL.md`, load it and use its Identity Block Values. Otherwise, load `reference/style-presets.md` and use the specified or default preset.

Special case: `themes/customer-palette/` is a runtime-generated theme, not a static palette. Before the OUTLINE step, run its helper to emit `target_resolution.json`, `customer_theme.json`, and `theme_proof.json` into the workdir, then build the deck `identity_block` and `theme_contract` from `customer_theme.json`.

**CRITICAL MARGIN RULE**: When defining the identity block, never use pixel values (like "80px") for margins, as image models often ignore them. Instead, use strong spatial, descriptive language: "Deeply indent all text", "Massive, generous empty white space on the left side", "Push all content significantly inwards from the edges".

Generate `outline.json` with this schema:

```json
{
  "title": "Deck Title",
  "slug": "deck-slug",
  "brief": "yourco-sales",
  "style": {
    "preset": "clean-editorial",
    "palette": {
      "primary": "#2D2926",
      "bg": "#FAF6F1",
      "body": "#6B6560",
      "accent": "#C4652A"
    },
    "art_direction": "Magazine editorial aesthetic...",
    "typography_direction": "Elegant serif headlines...",
    "layout_grammar": "Generous margins on all sides...",
    "visual_richness": "Every slide must include a significant visual element...",
    "motifs": "Thin horizontal accent lines in burnt orange...",
    "logo": "none",
    "constraints": "No stock photography..."
  },
  "identity_block": "[Pre-assembled deck identity block text]",
  "theme_contract": {
    "logo": {},
    "qa": {},
    "prompt_rules": {}
  },
  "imagery_pool": ["Audience-specific imagery idea 1", "Audience-specific imagery idea 2", "...8-12 total"],
  "slides": [
    {
      "number": 1,
      "type": "title|content|data|metrics|section|closing",
      "title": "Slide Title",
      "content": "Body text, data points, or items for this slide",
      "visual_notes": "REQUIRED per-slide visual direction (see visual_notes guidance below)",
      "status": "pending"
    }
  ]
}
```

**Slide types:**
- `title`: hero title + subtitle, the opening statement
- `content`: headline + structured body (numbered lists, bullets, paragraphs)
- `data`: single hero metric/number + context sentence
- `metrics`: multiple metric cards in a row (2-4 metrics with labels)
- `section`: single bold phrase, transition/divider
- `closing`: CTA + URL/contact info

**visual_notes guidance (CRITICAL for quality):**

The `visual_notes` field is NOT optional. It is the primary lever for visual quality. Every slide MUST have detailed visual_notes that describe:

1. **Specific illustration concept**: What exact visual represents this slide's content? Not "an illustration about AI" but "a stylized human head in profile with an architectural brain constructed from warm geometric shapes, with small tool icons orbiting it connected by golden lines." The more specific, the better the output.
2. **Layout composition**: Where does the illustration go relative to text? Default for content slides: text on left 50-55%, illustration on right 40-45%. Specify exact positioning.
3. **Visual metaphor**: What does the illustration communicate conceptually? "The contrast with slide 2's chaos should be immediately obvious: order vs. mess."
4. **Style reference**: Reinforce the illustration style (mid-century poster, flat shapes, warm tones, etc.)
5. **Centering/balance directives**: For multi-element slides (cards, timelines, grids), include explicit centering language.
6. **Safe zone**: For dense slides (6+ items), include a descriptive safe-zone instruction like "all content stays inside the middle 80 percent of the slide vertically, with a clear empty top strip and bottom strip on every slide." Do not use Y-coordinate or pixel values, image models ignore them.

Generic visual_notes like "warm cream background with illustration" produce generic slides. Detailed visual_notes produce premium slides. Write visual_notes as if briefing a designer at a $50K/deck agency.

**Prompt length and detail requirements (CRITICAL for quality):**

Each slide prompt (MARGIN_RULE + identity block + slide content + visual_notes) should be 500-1000 words total. Short prompts (~100-200 words) produce generic, low-quality output. Detailed prompts produce dramatically better results. Specifically:

- Specify exact hex color codes for every element (background, text, accents, borders, illustrations).
- Describe per-element positioning using compositional language ("headline in the upper-left quadrant with a wide left margin", "cards arranged in a horizontal row across the middle third") not Y-coordinates or pixel values. Image models ignore coordinate math.
- For multi-element slides (cards, timelines, tables), describe each element individually with its content, colors, and relative position.
- Use emphatic warnings for commonly omitted elements: "THIS LABEL IS FREQUENTLY MISSING. IT MUST BE VISIBLE." GPT responds to emphasis.
- Include explicit anti-bias compensation: "AI models consistently place text too HIGH. Compensate by placing the text LOWER than you think is center."
- For diagram slides with labels, list every label individually with its exact text and placement. GPT frequently omits labels on complex diagrams.

### Step 4: SELF-CHECK

Construct the outline as a formatted table showing slide number, type, title, and imagery summary. Include the identity block summary (preset name, palette, art direction one-liner). The imagery column should describe the primary visual treatment or hero element on each slide so the deck direction is explicit in the working document and easy to audit after generation.

Example review table:

| # | Type | Title | Imagery |
|---|------|-------|---------|
| 1 | title | Operational Excellence for Example University | Hero composition of a landmark campus tower with institutional blue accents |
| 2 | content | The Challenge at Scale | Administrator at desk with paper files and structured visual framing |
| 3 | data | $500 Million | Research lab scene with the figure and metric sharing focus |
| 4 | section | What if every process ran itself? | Student moving through a Gothic archway with strong transition energy |

Do not stop for approval by default. If the user's request is "make a deck" or equivalent, proceed directly into generation after this self-check. Only pause to ask a question when a genuine blocker remains that cannot be resolved from the vault, existing skills, or reasonable assumptions.

### Step 5: GENERATE

**Parallel sub-agent architecture (MANDATORY):** Every slide is generated by its own dedicated sub-agent. This is non-negotiable regardless of how many slides are being generated (1 slide = 1 agent, 40 slides = 40 agents).

Launch sub-agents in **parallel batches of 8** to maximize speed without hitting API rate limits. Each agent receives: the slide spec (from outline.json), the full prompt (MARGIN_RULE + identity block + template), and the output path. Each agent calls the image generation skill, saves the PNG, and returns.

Wait for each batch of 8 to complete before launching the next batch. This is ~5x faster than sequential generation.

If a batch experiences rate limiting (429s), the image skill's daisy chain handles fallback automatically per model. If an entire batch fails, wait 10 seconds and retry the batch. Prompts are assembled by the coordinator before spawning; each sub-agent receives the completed prompt, output path, and target dimensions. The sub-agent does not assemble the prompt.

The same rule applies for regeneration: if 18 slides need regeneration, launch 18 agents (in batches of 8). If 1 slide needs a fix, launch 1 agent.

Each agent invokes the **image generation skill** (`marketing/create/image/SKILL.md`). Each call uses the assembled prompt (identity block + slide type template + per-slide content). Save each result as a 2048x1152 PNG (the native 16:9 output from `gpt-image-2`). No post-production crop, resize, or pixel manipulation.

**Mandatory prompt prefix (MARGIN_RULE):** Every slide prompt MUST be prefixed with a margin enforcement block. The `render_engine.py` `build_slide_prompt()` function prepends this automatically, agents do not need to add it manually.

**Why design language, not pixel coordinates:** Previous versions used Y-coordinate instructions (Y=160, Y=920). Image models reliably ignore these, they don't have a "canvas coordinate" concept. Models do understand design and spatial composition language. The MARGIN_RULE is written in that vocabulary.

The current MARGIN_RULE (defined as `MARGIN_RULE` constant in `render_engine.py`) reads:

```
PRESENTATION SLIDE LAYOUT, PROFESSIONAL DESIGN STANDARDS

This is a premium 16:9 landscape professional presentation slide rendered
at 2048 by 1152 pixels native. Apply these design rules without exception:

TOP BREATHING ROOM: The top of the slide has deliberate, generous empty
background space. No headline, text, or visual element appears in the top
strip. Think of it as a matte border, content floats beneath a clear band
of background color. The headline begins approximately one-fifth of the way DOWN from the top edge, never at or near the top.

BOTTOM BREATHING ROOM: The bottom of the slide is equally clear. All
content, the last bullet point, the final metric card, any decorative
element, ends before the bottom strip. The slide never looks cut off at
the bottom. There is always visible empty background below the last item.

SIDE MARGINS: Content has substantial left and right margins. Nothing crowds
the edges. The slide breathes generously on all four sides.

FONT SIZING: If this slide has several content items, use a conservative,
compact font size so every item fits comfortably without anything being
pushed near the bottom edge. Smaller text that is fully visible is always
better than larger text that is clipped.

CRITICAL, DO NOT place any headline or body text near the very top of the
frame. The top portion of this slide must be clean, empty background.
If you are unsure, push all content further down and further up from the edges.
```

This prefix prevents both top margin violations AND bottom content loss.

Full prompt assembly order: `MARGIN_RULE + identity_block + slide_type_template`

**Centering and balance directives (MANDATORY for multi-element slides):** AI image models have a consistent left-bias and top-bias when rendering card layouts, timelines, grids, and multi-element compositions. For any slide containing cards, timeline rows, comparison columns, or any horizontally-arranged elements, the `visual_notes` MUST include explicit centering language:

- "MUST be perfectly horizontally centered with EQUAL margins on left and right sides"
- "Equal spacing between elements"
- "The entire composition must be centered on the slide"

Without these directives, expect content shifted left with noticeably more empty space on the right.

**Safe zone for dense slides (5+ items):** For slides with 5 or more content items, the render engine automatically injects a COMPACT LAYOUT REQUIRED modifier into the prompt (no manual action needed). For particularly dense slides (6+ content items, tables, complex layouts), additionally reinforce in `visual_notes` using design language: "COMPACT layout required. Use a smaller font size and tight line spacing. Every item must be fully visible above the bottom edge. The last item ends with clear empty space below it before the slide border."

**Quote slides.** Write the name, role and company of the person in words, under the quote. Never generate a face, a likeness or a logo of a real person or company: it would pass for something it is not. A quote needs its source: the exact words, who said them, and where, in the working document. A customer's words need that customer's permission.

The `image` skill handles:
- Model selection (deck requests are pinned to `gpt-image-2` because it is the only model that supports the native 2048x1152 size)
- API authentication and payload structure
- Raw-bytes load with a dimension assertion (no crop, no resize, no post-production)
- Aspect ratio consistency (native 16:9 at 2048x1152)

**File structure:**

Working files (generation temp):
```
/tmp/marketing/create/pitch-deck/{slug}/
  outline.json
  slides/
    current.json          ← manifest: maps each slide number to its active version
    slide-01.png          ← first generation of slide 1
    slide-01-r2.png       ← second generation (never overwrites the first)
    slide-01-r3.png       ← third generation, etc.
    slide-02.png
    slide-02-r2.png
    ...
  deck.pdf
```

**Slide versioning policy (MANDATORY, no exceptions):**

- **NEVER overwrite an existing slide PNG.** Every time a slide is regenerated, a new versioned file is created. The old file is always kept.
- Naming convention: `slide-NN.png` (first generation), `slide-NN-r2.png` (second), `slide-NN-r3.png` (third), and so on.
- Use `get_next_slide_path(slides_dir, slide_num)` from `render_engine.py` to get the correct new path. Never construct the path manually.
- After saving a new version, call `set_current_slide(slides_dir, slide_num, new_path)` to update `current.json`.
- `assemble_pdf()` reads from `current.json` to know which version of each slide to include in the PDF. It will never accidentally include stale revision files.
- **Rollback**: to revert a slide to a prior version, call `set_current_slide(slides_dir, slide_num, old_path)` and reassemble the PDF. No files need to be deleted.
- `run_qa_gate()` always checks all current slide versions (via `get_all_current_slides()`).

Vault working document (persistent):
```
Efforts/Work/Decks/{slug}.md
```

The vault working document is created at the start of generation and updated throughout. It contains the full outline, identity block, all slide text content, prompts used for each slide, text review results, Google Drive link, and iteration history. This is the persistent record of the deck. See "Vault Working Document" section below for the full template.

**Timing:** A 10-slide deck takes ~2-3 minutes (5-15 seconds per `image` skill call + 2-second gap between calls). Communicate expected time before starting.

### Step 6: ASSEMBLE

Combine all slide PNGs into a single PDF using Pillow.

### Step 7: TEXT REVIEW (MANDATORY)

After all slides are generated, you MUST explicitly open each PNG (e.g., using `read_file` on the image paths) and visually verify the rendered text:
1. Every word in the title matches the outline spec exactly
2. Every word in the body/content matches exactly
3. No misspellings, missing words, or hallucinated text
4. Numbers and data points are accurate
5. No duplicate content items (AI models sometimes repeat bullet points or list items)
6. **Background color check (MANDATORY, RELEASE BLOCKER):** Verify the slide background matches the theme's specified background color. GPT Image 1.5 occasionally generates slides with dark/black backgrounds instead of the specified color (e.g., cream #FAF6F1). This is a critical failure. Any slide with a dark or black background must be immediately flagged and regenerated. This check must also be run programmatically (see automated background check below).
7. **Edge safety check (MANDATORY):** no title/body/bullets/metrics may be crowded against or clipped by any edge (left, right, top, or bottom).
8. **Bottom-edge check (MANDATORY):** verify the last line of text and bullet markers have clear breathing room from the bottom edge and are fully visible.
9. **Top-margin check (MANDATORY):** verify that the headline/title on every slide has generous top margin (visually at least ~120px from the top edge). Headlines that sit too close to the top edge look cramped and unprofessional. If a headline is too close to the top, flag the slide for regeneration with an explicit top-margin instruction.
10. **Alignment and balance check (MANDATORY):** verify that text alignment matches the prompt intent. If a slide was prompted with "centered" text, verify the text block is actually horizontally centered on the slide (equal space left and right). If prompted with "centered vertically", verify equal space above and below. AI image models frequently render text off-center even when prompted otherwise. **Known bias patterns:** (a) text blocks and card layouts shifted left of center, leaving more empty space on the right side, (b) vertical centering biased toward the top third, (c) timeline/card rows not horizontally centered in available space, (d) multi-column layouts with unequal column widths. For any slide with card layouts, timelines, grids, or horizontally-arranged elements, explicitly check that left and right margins are visually equal. Flag any misaligned slide for regeneration with an explicit centering instruction.

Do not mark this step "OK" simply because the generation script ran successfully. You must actually inspect the output images.

For each slide, mark status:
- `reviewed` if text is accurate
- `flagged` if any text error detected

Flagged slides are regenerated using the same parallel sub-agent architecture: spawn one sub-agent per flagged slide (in batches of 8). Each agent invokes the image skill independently with the enhanced prompt prepended. ONE retry per slide. Prepend to the flagged slide's prompt:

```
CRITICAL TEXT ACCURACY INSTRUCTION: The following text must be rendered with EXACT
spelling and word-for-word accuracy. Do not paraphrase, abbreviate, or alter any text.
Every character must match precisely.
```

If a slide fails edge safety or top-margin check (crowded/clipped text near borders, or headline too close to top edge), prepend this instruction and regenerate:

```
CRITICAL LAYOUT SAFETY INSTRUCTION: Keep ALL text inside a strong safe area with generous margins on every side. The headline MUST have at least 120px of clear space from the top edge of the slide. Indent bullets and body text significantly from the left edge, keep headlines well below the top edge, and leave clear breathing room above the bottom edge. No text or bullet markers may touch or approach the slide borders.
```

11. **No pixel alteration.** Never shift, fill, clear, reposition, or otherwise alter generated slide pixels. If a slide has margin, alignment, or background issues, the only fix is regeneration with a stronger prompt. The only permitted post-processing is logo compositing (alpha-compositing the real brand asset on top of the raw slide).
12. **Automated QA gate (MANDATORY, RELEASE BLOCKER):** `run_qa_gate()` in `render_engine.py` runs 7 programmatic checks on every slide. All must pass before upload. Any failure triggers regeneration of the affected slide.

    | # | Check | What it catches | Fail action |
    |---|-------|----------------|-------------|
    | 1 | Black slide | Generation failure, content policy block | Regenerate |
    | 2 | Dimensions | Wrong size (must be 2048x1152 native 16:9) | Regenerate |
    | 3 | Background purity | Theme-contract background check, when the active theme requires corner or background consistency | Regenerate with explicit background instruction |
    | 4 | Image-style enforcement | Theme-contract image-style check, for example monochrome cutout enforcement on themes that require it | Regenerate with stronger theme-specific image-style instruction |
    | 5 | Top margin | Content starts < 120px from top edge | Regenerate with LAYOUT SAFETY prefix |
    | 6 | Bottom margin | Text zone content < 60px from bottom edge | Regenerate with LAYOUT SAFETY prefix |
    | 7 | Left margin | Content < 80px from left edge | Regenerate with LAYOUT SAFETY prefix |

    These checks are implemented as `_check_background_purity()`, `_check_color_saturation()`, `_check_dimensions()`, and margin logic inside `run_qa_gate()`. The background check in step 12 supersedes the old standalone `check_background()` snippet.

If a slide fails the alignment check (text not centered when it should be, or vertical centering is off), prepend this instruction and regenerate:

```
CRITICAL ALIGNMENT INSTRUCTION: All centered text must be placed at the EXACT horizontal center of the slide with precisely equal empty space on the left and right sides. If the text should also be vertically centered, place it at the EXACT vertical center with equal empty space above and below. Do not bias the text toward the left or top. The center of the text block must align with the center point of the slide.
```

If still incorrect after retry, note the error and move on. Present a summary table:

| Slide | Status | Notes |
|-------|--------|-------|
| 1 | OK | |
| 3 | Retried | "operations" rendered as "opertaions", fixed on retry |
| 7 | Manual | Metric "73%" rendered as "78%" after 2 attempts |

Include margin status in notes when relevant, for example:
- `Slide 3 | Retried | bullets too close to left edge on first render; fixed on retry`

Reassemble PDF after any retries.

### Step 7b: DESIGN AUDIT (MANDATORY)

After text review and before iteration, run a design audit on the assembled deck.

1. Look at the slides yourself, at full size.
2. Run a quick audit (typography, color, spacing, hierarchy, accessibility) on a representative sample of slides: the title slide, one content slide, one data/metrics slide, and the closing slide at minimum.
3. **Pass criteria:** No critical (red) issues. Warnings are acceptable but note them.
4. If critical issues are found, fix the affected slides (regenerate via image skill), reassemble the PDF, and re-audit.
5. Log audit results in the deck working document.

### Step 8: ITERATE

Iteration follows the same parallel sub-agent architecture as initial generation. However many slides need work, each gets its own agent. Never rebuild the entire deck for a one-slide change.

**Versioning on iteration (MANDATORY):**
- When iterating on a slide, ALWAYS use `get_next_slide_path(slides_dir, slide_num)` to determine the output path. Never write to `slide-NN.png` directly, that would overwrite the previous version.
- After the new version passes QA, call `set_current_slide(slides_dir, slide_num, new_path)` to make it active.
- The previous version(s) remain on disk for rollback. If the new version turns out worse, point `current.json` back to the old version, no regeneration needed.

**Per-slide QA gate (MANDATORY): Every regenerated slide must pass QA before being accepted.** After regenerating a slide:
1. Visually inspect the PNG (read the image file) to verify text accuracy, margins, spacing, and background.
2. Run the automated QA gate (`run_qa_gate(slides_dir, outline_json, product=...)`) which checks three things in order:
   - **Black slide**: mean brightness < 50 AND dark pixel ratio > 70% → FAIL immediately (generation failure, silent API error, or content policy block). This check runs first and blocks all other checks.
   - **Top margin**: first content row >= 120px (full slide width, excluding logo zone top-right corner). Never overridable for text content.
   - **Bottom margin (text zone only)**: last content row in the LEFT 60% of the slide must leave >= 60px clearance at the bottom. The right 40% (image/cutout zone) is excluded, photo cutouts are allowed to touch the bottom edge.
   - **Left margin**: first content column in the vertical middle band >= 80px.
3. If the slide fails either visual or automated QA, regenerate it again with a stronger prompt. Repeat until it passes or has been attempted 3 times.
4. Only after the slide passes QA should it be accepted into the deck and the PDF reassembled.
Do NOT skip this step. Do NOT reassemble and upload without verifying the regenerated slides. This applies to every single-slide fix, not just batch operations.

**Scoping rule (CRITICAL): During iteration, only touch the slides being edited.** Regenerate only the specified slides. Composite logos only on the regenerated slides. Never re-run logo compositing on slides that already passed QA. Re-running on already-processed slides causes double logos. PDF assembly is the only step that touches all slides (it just stitches existing PNGs together without modifying them).

**User commands and what they mean:**

| User says | Action |
|-----------|--------|
| "Regenerate slide N" | Same content, new visual. Spawn 1 sub-agent to re-run via `image` skill. |
| "Regenerate slides 3, 6, 15" | Spawn 3 sub-agents in parallel, one per slide. |
| "Change slide N to [new content]" | Update spec in outline.json, spawn 1 sub-agent to regenerate. |
| "Fix all QA failures" | Spawn N sub-agents (one per failing slide) in parallel batches of 8. |
| "Add slide after N" | Insert new slide in outline, spawn 1 agent to generate it, renumber all files, reassemble. |
| "Remove slide N" | Delete from outline, delete PNG, renumber all files, reassemble. |

**How to resume a deck (critical for cross-session editing):**

Every generated deck has a working directory at `/tmp/marketing/create/pitch-deck/{slug}/` containing:
- `outline.json` with the full deck spec including `identity_block` and per-slide specs
- `slides/slide-01.png` through `slide-NN.png`
- `deck.pdf`

To find the right deck, list `/tmp/marketing/create/pitch-deck/` and match the slug. If the user references a deck by name (e.g., "the enterprise pitch deck"), find the matching directory.

**`outline.json` keeps the id and link of the newest upload** in `drive_file_id` and `drive_link`.

**Single-slide regeneration logic:**

1. Load the existing deck's `outline.json`.
2. Find the slide to regenerate.
3. Update the slide spec (if content changed).
4. Assemble the prompt (identity block + template).
5. Spawn a dedicated sub-agent to call the **image generation skill** with the assembled prompt and target dimensions (2048x1152, native 16:9 from `gpt-image-2`). See `marketing/create/image/SKILL.md` Parallel Sub-Agent Architecture.
6. Save the output PNG, reassemble the PDF, and update Google Drive.

**After every iteration:** reassemble the PDF and upload it as a new version. Always show the regenerated slide to the user for review before moving on.

**Version management for improvement loops:** When running multiple improvement passes (e.g., "run 3 improvement loops"), upload each version as a separate Drive file so versions can be compared side-by-side. Put a version label (v2, v3) in the deck name. Store each version's Drive link in the working document.

## Programmatic Post-Processing Pipeline (MANDATORY)

After generation and text review, run this pipeline before logo compositing and PDF assembly. These steps fix known GPT Image 1.5 biases that prompt engineering alone cannot solve.

**HARD RULE, NEVER SCALE SLIDE IMAGES:** Post-processing may shift, fill, clear, or composite onto slides. It may NEVER resize, scale, shrink, or compress rendered content. Scaling destroys text quality and creates cascading artifacts (ghost logos, blurry text, visible seams). If a slide fails margin checks and cannot be fixed by shifting, the ONLY fix is regeneration via the image skill with stronger margin prompts. This rule exists because a scaling-based margin enforcement pass once destroyed 25 slides in a 30-slide deck.

**Scope:** During initial generation, run on all slides. During iteration (editing specific slides), run only on the regenerated slides. Never re-process slides that already passed QA. Re-running on already-processed slides causes double margin shifts, double logo compositing, and visible artifacts. PDF assembly is the only step that always touches all slides (it reads existing PNGs without modifying them).

**Execution order:** QA check (read-only) -> Logo compositing -> PDF assembly. Never alter generated slide pixels. If a slide has issues, regenerate it.

### 1. Background Color Sampling

Never hardcode a background hex value. GPT generates slight color variations per slide that create visible seam lines if you use a fixed color. Always sample:

```python
def sample_bg_color(arr):
    """Sample actual background from four corner patches using np.median."""
    h, w, _ = arr.shape
    patches = [arr[0:20, 0:20], arr[0:20, w-20:w],
               arr[h-20:h, 0:20], arr[h-20:h, w-20:w]]
    all_pixels = np.concatenate([p.reshape(-1, 3) for p in patches], axis=0)
    return tuple(np.median(all_pixels, axis=0).astype(np.uint8))
```

### 2. No Pixel Alteration of Generated Slides

**HARD RULE: Never alter generated slide pixels** (no clear_logo_zone, no margin shifting, no content repositioning, no background fills). The only permitted post-processing operations on a generated slide are:
- **Logo compositing** (alpha-compositing the real brand asset on top)
- **PDF assembly** (reading slides into a PDF without modifying them)

If GPT generates artifacts in the logo zone (ghost logos, placeholder text), the fix is to **regenerate the slide** with stronger prompt instructions, not to paint over the artifact. Pixel manipulation creates visible rectangle artifacts, color mismatches, and seam lines that look worse than the original issue.

**Logo variant selection:** When compositing, check background brightness and select the appropriate logo variant. Dark backgrounds (brightness < 100) require a white/light logo variant. See theme-specific SKILL.md for variant paths.

### 7. Selective Regeneration Pattern

When iterating on a deck, only regenerate slides that failed QA. Copy passing slides from the previous version into the new working directory. This saves time and API costs. Maintain a `REGEN_SLIDES` set and a `SKIP_SLIDES` set (for pre-placed slides imported from other sources).

### 8. Pre-Placed Slides from Other Decks

Some slides may be sourced from existing decks (e.g., a product architecture diagram from the sales deck used in the investor deck). For pre-placed slides:
- Download the source PDF from Google Drive, extract the target page as PNG using PyMuPDF (`fitz`) at the native 2048x1152 target. If the source page is not natively 2048x1152 at 16:9, DO NOT crop or resize it; regenerate the slide via the image skill instead.
- Composite the correct brand logo for the target deck.
- Add the slide number to `SKIP_SLIDES` so it doesn't get regenerated on future iterations.
- Pre-placed slides still go through logo compositing (they may have different branding from their source deck).

### 9. Corner Sampling Robustness

When the top-right corner contains logo artifacts (common after compositing), sample background color from only 3 corners (top-left, bottom-left, bottom-right) instead of 4 to avoid contaminating the median with logo pixels.

### 12. Triple Prompt Prefix

The most reliable prompt prefix combines three rules:
1. **Breathing room rule**: design-language description of top/bottom empty space (see MARGIN_RULE constant in `render_engine.py`), do NOT use Y-coordinate pixel values, models ignore them
2. **Centering rule**: explicit anti-bias compensation for left and top bias
3. **Top-right corner rule**: corner must be completely empty background (for logo compositing)

The `build_slide_prompt()` function in `render_engine.py` prepends the MARGIN_RULE automatically. Agents only need to add centering and corner rules in `visual_notes` when relevant.

## Brand Asset Compositing

If the selected theme specifies an official logo or brand asset:
- Do not rely on generated approximations to render that asset.
- Do not describe that asset in the slide prompt unless the theme explicitly says a target-company logo should still be generated.
- Keep the intended logo corner visually clean.
- In prompts, do not ask the model to generate or describe a logo.
- **Clear the logo zone** (see Programmatic Post-Processing above) before compositing to prevent double logos.
- Composite the real asset onto the slide PNG after generation and before PDF assembly/upload.
- Audit the logo anchor corner before and after compositing. If the rendered slide inserted any logo-like artifact, regenerate that slide with stricter no-logo instructions.
- If compositing creates a double-logo or overlap problem, do not ship the deck. Regenerate or clean that slide, then re-composite and re-review.
- If the rendered slide has placeholder residue near the logo anchor corner (for example the text "Logo" or "Brand"), regenerate before shipping.

For YourCompany decks, overlay the approved YourCompany logo from the owner's brand assets. Use `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` if configured. Never generate the logo in-render.
Product lineup rule: if a legacy product line is deprecated, do not create new decks for it; keep its rules only for explicitly requested archival regeneration.
For archival decks, overlay the approved logo from the archived brand assets. Never generate it in-render.
For archival decks, use the logo placement specified by the original brand guidelines.
For archival decks, logo compositing must preserve true transparency using alpha compositing (`RGBA` + alpha mask/`alpha_composite`). Do not use wipe boxes, clone patches, matte fills, or any opaque background normalization behind the logo.

### Logo QA Gate (MANDATORY)

After compositing, run a dedicated logo QA pass before upload. This pass is required even when text QA already passed.

Logo pass criteria (every slide):
- Exactly one intended logo instance appears on the slide.
- No generated logo remnants are visible (ghost marks, partial wordmarks, duplicated icons, or watermark-like artifacts).
- No placeholder text near the logo anchor (for example `logo`, `brand`, `mark`) and no visible backdrop box behind the composited logo.
- Logo is fully inside the slide safe area with clear breathing room and no clipping.
- Logo does not overlap body text, bullets, metrics, or key visual focal points.
- Logo remains legible against the local background (adequate contrast, no noisy overlap).

Placement standards:
- Use a consistent corner anchor by slide class (title/closing vs body), do not move ad hoc.
- Keep a minimum outer margin of `48 px` from slide edges.
- Keep a minimum clearance of `32 px` from nearest text block.
- Recommended logo heights:
  - title/closing: `72 to 96 px`
  - body slides: defer to the size specified by the selected theme

Archival deck overrides:
- Follow the archived theme's logo placement on all slide types unless the user explicitly requests a different location.
- Use the archived theme's logo heights.

  - body slides: `28 to 32 px`

Failure handling (non-optional):
- If any slide fails logo QA, do not upload or ship.
- Regenerate the affected slide with stricter prompt language: "Do not render any logos, wordmarks, or watermark artifacts anywhere."
- If failure is placeholder residue near the logo anchor, regenerate with stricter no-logo language.
- Re-composite the official logo asset.
- Re-run logo QA and only proceed when all slides pass.

## Prompt Architecture

### Deck Identity Block Template

Every deck begins by constructing a Deck Identity Block from the style preset or product theme. This block is prepended verbatim to every slide prompt.

```
DECK VISUAL IDENTITY (apply consistently to this slide):

Art direction: {art_direction}

Color palette: Background {bg}, headline text {primary}, body text {body}, accent
elements {accent}. {palette_notes}

Typography style: {typography_direction}

Layout: {layout_grammar}

Top margin: Headlines must have generous top margin, at least 120px from the top edge of the slide. Never place a headline close to the top edge. This applies to every slide type.

Visual richness: {visual_richness}

Recurring visual motifs: {motifs}

Logo: {logo}

Hard constraints: {constraints}

Technical: Exactly 16:9 aspect ratio (2048x1152 pixels, native gpt-image-2 landscape). Horizontal landscape
orientation. This is a presentation slide, not a photograph. The design MUST look
like it was made by a top-tier design agency charging $50K+ for a deck. Dribbble-quality.
Visually stunning, rich with imagery, and undeniably expensive-looking. Every slide
should make the viewer think 'this company has impeccable taste.'
```

### Slide Type Prompt Templates

Each slide type has a prompt template. The full prompt for any slide is:
`{identity_block}\n\n{slide_type_template}`

#### Title Slide

```
SLIDE TYPE: Title slide (opening slide of the deck)

COMPOSITION: The title is the dominant visual element, rendered large and prominently.
It should be centered or positioned with intentional asymmetry. The subtitle sits below
with clear visual separation. If a logo is specified, place it at top-left at small
scale. The overall composition should feel bold, confident, and immediately engaging.
This slide sets the visual tone for the entire deck.

HEADLINE TEXT (render this text exactly as written, large and prominent):
"{title}"

SUBTITLE TEXT (render this text exactly as written, smaller, in the body or accent color):
"{content}"

Render all text with perfect spelling and clarity. The text must be fully legible and
sharp. Make the typography beautiful and intentional.

{visual_notes}
```

#### Content Slide

```
SLIDE TYPE: Content slide with headline and supporting points

COMPOSITION: The headline anchors the top area, bold and clear. Below it, body content
is arranged as a structured list or flowing text. Each item has clear visual separation.
If items are numbered, the numbers should be prominent in the accent color. If bulleted,
use small accent-colored markers. Strong visual hierarchy between headline and body.
The slide should feel organized, breathable, and easy to scan.

HEADLINE TEXT (render exactly):
"{title}"

BODY CONTENT (render each line exactly as a separate item, preserving numbering):
{formatted_content}

There are {n_items} items. Each must be fully legible. Render all text with perfect
spelling. Every word must match exactly what is specified above.

{visual_notes}
```

#### Data Slide

```
SLIDE TYPE: Data callout slide with one hero metric

COMPOSITION: The metric is the dominant visual element, displayed very large (taking up
significant visual space) in the accent color. It should feel impactful and impossible
to miss. A brief context sentence sits below in body text color, smaller and lighter.
The overall feeling is dramatic simplicity: one number tells the story.

HERO METRIC (render exactly, very large, in the accent color):
"{title}"

CONTEXT TEXT (render exactly, moderate size, in body color):
"{content}"

The metric must be rendered with absolute precision. Every digit, symbol, and unit must
be exactly correct. Accuracy is non-negotiable on data slides.

{visual_notes}
```

#### Metrics Slide

```
SLIDE TYPE: Multi-metric comparison slide with card layout

COMPOSITION: The headline anchors the top. Below it, arrange {n_metrics} metric cards
in a horizontal row. Each card is a rounded rectangle with a subtle tinted background
(use light/pastel variations of the brand colors). Inside each card: a large bold number
and a small label beneath it. Cards should have equal sizing and spacing. The overall
effect is a dashboard-like summary that is visually balanced and easy to compare.

HEADLINE TEXT (render exactly):
"{title}"

METRIC CARDS (render each exactly):
{formatted_metrics}

All numbers and labels must be rendered with perfect accuracy.

{visual_notes}
```

#### Section Slide

```
SLIDE TYPE: Section divider / transition slide

COMPOSITION: A single bold phrase centered vertically and horizontally. Nothing else
competes for attention. Maximum whitespace. The phrase IS the entire slide. A subtle
accent element (thin line, small shape, or gentle texture) may appear as a quiet
flourish, but the text dominates. This slide is a pause in the narrative. It should
feel spacious, intentional, and dramatic.

SECTION TEXT (render exactly, bold and prominent, centered):
"{title}"

{visual_notes}
```

#### Closing Slide

```
SLIDE TYPE: Closing slide (final slide, call to action)

COMPOSITION: The CTA headline is centered and prominent. Below it, contact information
or a URL in the accent color. If a logo is present, it can be slightly larger than on
other slides. The design should feel clean, confident, and memorable. This is the last
impression. Make it count.

CTA TEXT (render exactly, bold, centered):
"{title}"

CONTACT / URL (render exactly, in accent color):
"{content}"

{visual_notes}
```

### Prompt Assembly

For each slide, assemble the full prompt:

```python
import re

def format_content_items(content):
    """Strip formatting prefixes (- and N.) from content lines for image-skill prompts.
    Replaces them with clean descriptive text so the renderer creates its own visual
    markers instead of doubling up with literal dashes."""
    if not content:
        return ""
    lines = content.strip().split("\n")
    out = []
    has_bullets = any(l.strip().startswith("- ") for l in lines)
    has_numbers = any(re.match(r'^\d+\.', l.strip()) for l in lines)
    for i, line in enumerate(lines):
        line = line.strip()
        if line.startswith("- "):
            out.append(line[2:])  # strip "- " prefix
        elif re.match(r'^(\d+)\.\s*', line):
            # Keep the number but ensure clean format: "1. Text"
            out.append(line)
        else:
            out.append(line)
    result = "\n".join(out)
    if has_bullets:
        result += "\n\n(Render each line above as a bullet point with a small accent-colored circle marker. Do NOT include dashes or hyphens before items. CRITICAL LAYOUT REQUIREMENT: Indent all text deeply from the left edge. Leave a massive, generous empty white space on the left side of the slide so bullets are far away from the edge.)"
    return result

def format_metrics(content):
    """Convert 'number | label' lines into card descriptions for image-skill prompts."""
    if not content:
        return ""
    lines = []
    for line in content.strip().split("\n"):
        if "|" in line:
            parts = line.split("|")
            num = parts[0].strip()
            label = parts[1].strip()
            lines.append(f'Card: {num} (large, bold) with label "{label}" (small, below)')
    return "\n".join(lines)

def count_items(content):
    if not content: return 0
    return len([l for l in content.strip().split("\n") if l.strip()])

def count_metrics(content):
    if not content: return 0
    return len([l for l in content.strip().split("\n") if "|" in l])

def build_slide_prompt(slide, identity_block, deck_contract=None):
    slide_type = slide.get("type", "content")
    prompt_rules = (deck_contract or {}).get("prompt_rules", {})
    templates = dict(PROMPT_TEMPLATES)
    templates.update(prompt_rules.get("templates", {}))
    template = templates[slide_type]

    # Format the template with slide content
    formatted = template.format(
        title=slide["title"],
        content=slide.get("content", ""),
        formatted_content=format_content_items(slide.get("content", "")),
        formatted_metrics=format_metrics(slide.get("content", "")),
        n_items=count_items(slide.get("content", "")),
        n_metrics=count_metrics(slide.get("content", "")),
        visual_notes=slide.get("visual_notes", ""),
    )

    margin_rule = prompt_rules.get("margin_rule", MARGIN_RULE)
    return f"{margin_rule}\n\n{identity_block}\n\n{formatted}"
```

## Generation Guidance

The following logic describes how to coordinate the `image` skill and Pillow-based PDF assembly to build the deck.

### Prompt Assembly

For each slide, assemble the full prompt:

```python
import re

def format_content_items(content):
...
    margin_rule = prompt_rules.get("margin_rule", MARGIN_RULE)
    return f"{margin_rule}\n\n{identity_block}\n\n{formatted}"
```

### PDF assembly

```python
def assemble_pdf(slides_dir, output_path):
    slide_files = sorted(Path(slides_dir).glob('slide-*.png'))
    if not slide_files:
        return 0
    images = [Image.open(f).convert('RGB') for f in slide_files]
    images[0].save(output_path, 'PDF', resolution=96.0,
                   save_all=True, append_images=images[1:])
    return len(images)
```

### Coordination Logic

1. Save `outline.json` to the work directory.
2. For each slide in the outline:
   a. Assemble the prompt using `build_slide_prompt`.
   b. Invoke the **image generation skill** (`marketing/create/image/SKILL.md`) with the prompt.
   c. The image skill returns a 2048x1152 PNG at native dimensions from `gpt-image-2`. No cropping, no resizing; the loader asserts the dimensions match and regenerates on mismatch.
   d. Save the PNG to the next versioned slide path (for example `slide-NN.png`, then `slide-NN-r2.png`) and update `current.json`.
   e. Sleep 2 seconds between calls for rate limiting.
3. Assemble the PDF using `assemble_pdf`.
4. Upload to Google Drive (see below).

### Google Drive upload

Upload the finished PDF unless the owner said not to. The upload is private: only the owner can open the link.

```bash
python3 x_System/Skills/marketing/create/pitch-deck/scripts/run_deck.py --work-dir /tmp/marketing/create/pitch-deck/{slug} --upload --deck-name "Deck name"
```

- `--account personal` uses the other Google account. `--folder <folder id>` puts the file in one Drive folder.
- Every upload is a new file with the time in its name. Older versions stay as they were.
- Put the link in the working document and in the final reply, and say that the file is private.
- **Someone else needs to open it?** Name the person and ask the owner. After their yes: `python3 x_System/Scripts/share_gate.py share <file id> --to <email> --approval "their words"`. Never open a deck to anyone with the link.
- The upload failed? Say so, and give the path of the PDF on this computer. Never sign in to Google by yourself.

## Content Writing Rules

- **Context before numbers, concrete titles.** Every slide leads in with context: what this is and why it is here, and how it follows from the slide before. No bare numbers: every stat names its source in words, and says in plain words what the number means. Titles say something concrete a newcomer understands, never an abstract label or a bare metric. Red-team every slide for this before shipping.

These rules govern the text content that goes into slide specs. Quality in = quality out.

- Max 4-5 items per slide. Fewer is better.
- Each item: complete idea in 12 words or fewer. Not a fragment, not a sentence.
- No filler words. Every word earns its place.
- Parallel structure: all items in a list should follow the same grammatical pattern.
- Data claims need specificity: "73% fewer errors" not "significant reduction in errors"
- Titles are slogans, not labels: "Staff follow different steps" not "Process inconsistency"
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.

**Content field formatting:**
- `\n` separates lines/items in the `content` field
- Lines starting with `N.` (e.g., `1.`) are numbered items
- Lines starting with `- ` are bullet items
- All other lines are plain text/paragraphs
- For metrics slides, format as: `{number} | {label}` per line (e.g., `142% | Net Revenue Retention`)

**IMPORTANT: Strip formatting prefixes before sending to the image skill.** The `- ` and `N. ` prefixes are internal conventions for the outline. When assembling the prompt, use `format_content_items()` (defined below) to strip these prefixes and replace them with plain descriptive instructions. Otherwise the renderer may include BOTH the literal dash AND its own bullet marker, creating double bullets.

## Vault Working Document

Every deck gets a persistent working document in the vault at `Efforts/Work/Decks/`. The file name should be a readable, human-friendly name for the deck (e.g., `YourCompany Healthcare Pitch.md`, `Q1 Board Update.md`, `Team Onboarding Deck.md`). This is the single source of truth for the deck's content, history, and output location.

## Completion Rule

Unless the user explicitly asks for outline-only or draft-only output, "make the deck" means complete the full pipeline:
1. Generate the slides
2. Assemble the PDF
3. Upload the PDF to Google Drive
4. **Final QA Report**: Present a mandatory checklist in the final response confirming that every item in the `QA Checklist` was performed and providing a status for each slide.

Do not end with an optional prompt offering to do the upload later.
Do not replace any of these steps with a shortcut renderer just to get to a PDF faster.
Do not let the render generate the YourCompany logo for YourCompany-branded decks. Use the real logo asset in post-processing instead.
Do not ship a deck with double logos, partial logo remnants, or logo overlap artifacts. Fix those slides first.
**Do not close the task without presenting the Final QA Report.**

Create the working document at the start of generation (Step 5) and update it after each step.

### Naming

Use a clear, readable name that describes the deck. Not a slug. Examples:
- `YourCompany Healthcare Pitch.md`
- `YourCompany Sales Proposal.md`
- `Q1 Board Update.md`
- `YourCompany Overview.md`

### Regeneration and Versioning

When the owner says "generate this deck again" or "regenerate from the working document," read the existing vault working document and use it as the source for a fresh generation run. This lets you pick up content edits made to the working document or improvements from skill updates.

**Version rule:** Never overwrite or delete a previous PDF. Each generation creates a new version:
- First generation: `{name}.pdf` in Google Drive
- Second generation: `{name} v2.pdf`
- Third generation: `{name} v3.pdf`
- And so on.

The vault working document tracks all versions in the Version History section. The `drive_link` in frontmatter always points to the latest version. Previous versions remain accessible in Drive.

To determine the next version number, check the Version History section in the working document. If no versions exist yet, this is v1 (no suffix). If v1 exists, create v2, etc.

### Template

```markdown
---
tags:
  - deck
  - work
created: {YYYY-MM-DD}
style: {preset or theme name}
product: {product slug or "none"}
target: {company or person name, or "none"}
status: {draft | reviewed | final}
drive_link: {Google Drive link for the latest version}
---

# {Deck Title}

**Audience:** {audience}
**Created:** {date}
**Style:** {preset/theme}
**Target:** [[{Company or Person name}]] (link to vault profile, omit if no specific target)
**Latest version:** [{name}.pdf]({drive_link})

## Content Brief

**Brief:** `briefs/{slug}-{purpose}.md` (or "none" if no brief used)
**Narrative arc:** {arc sections from brief, e.g., hook > problem > solution > proof > differentiator > cta}
**Audience segment:** {segment from brief adjustments table, if applied}

## Source Material

**User direction:**
{Key points from the owner's input, voice dumps, specific requests}

**Vault notes:**
{Company/person profiles found, meeting notes, previous decks}

**CRM / Call recordings:**
{Attio records, HubSpot call records/recording review transcripts, call recording summaries, deal context}

**Email context:**
{Relevant correspondence, discovery notes, prior proposals}

**Web research:**
{Company facts, news, industry context}

## Identity Block

{Full identity block text used for this deck}

## Slides

### Slide 1: {type}, "{title}"
**Content:** {content field}
**Visual notes:** {visual_notes if any}
**Prompt used:**
{Full assembled prompt sent to the image skill}
**Status:** {generated | reviewed | flagged | retried}

### Slide 2: {type}, "{title}"
...

## Text Review

| Slide | Status | Notes |
|-------|--------|-------|
| 1 | OK | |
| 2 | OK | |

## Version History

| Version | Date | Drive Link | Notes |
|---------|------|------------|-------|
| v1 | {date} | [link]({url}) | Initial generation |
| v2 | {date} | [link]({url}) | Updated slide 3 content, regenerated with new skill prompts |

## Iteration Log

- {date}: v1 initial generation ({N} slides)
- {date}: v1 regenerated slide 3 (text error)
- {date}: v2 full regeneration after content edits
```

Update the working document after:
- Initial generation (all slides populated)
- Text review (review table filled in)
- Any single-slide iteration (log entry added, affected slide updated)
- Full regeneration (new version row in Version History, updated drive_link)
- Google Drive upload (drive_link updated in frontmatter and header)

## Rules

- Always build the outline before generating any images, but keep it as an internal working step unless the user explicitly asks to review it first
- Every slide is generated via the `image` skill. No Pillow rendering.
- Temp working files go in `/tmp/marketing/create/pitch-deck/{slug}/` during generation
- Create the vault working document at `Efforts/Work/Decks/{slug}.md` with the full outline, prompts, and content. Update it throughout the workflow.
- After assembly, upload the PDF to Google Drive with `run_deck.py --upload`. It stays private until the owner agrees to share it. Add the link to the working document (`drive_link` and the header link).
- Do NOT save PDFs or slide PNGs to the vault. The vault working document is text only.
- When iterating, only regenerate changed slides. Never rebuild unchanged slides. Upload a new versioned PDF to Google Drive instead of overwriting prior versions, and update the vault working document with iteration log entries.
- Slide numbering: zero-padded two digits: `slide-01.png`, `slide-02.png`
- After any slide add/remove, renumber all files and update outline before reassembly
- If the deck is for a specific product, check for a theme sub-skill at `marketing/create/pitch-deck/themes/{slug}/SKILL.md`. If found, load it for product-specific identity block values, prompt enrichment, and deck rules. The theme sub-skill will point to the product's brand file.
- If the requested theme is `customer-palette`, treat it as a first-class theme in the same system. Load `themes/customer-palette/SKILL.md`, run its runtime theme builder from raw deck input, and use the emitted `customer_theme.json` as the source of truth for the identity block, theme contract, and title/closing prompt enrichment.
- If no product theme exists, or for non-product decks, read `reference/style-presets.md` and use the specified or default preset (`clean-editorial`).
- Generic presets (clean-editorial, bold-tech, minimal) are for non-branded decks only.
- Never ship a deck until the Logo QA Gate passes on every slide.
- Never accept double logos, ghost logos, clipped logos, or logo-text overlap as "good enough"; regenerate and re-composite.
- **Cross-linking:** When a deck targets a specific company or person, after generation: (1) add a `[[Company or Person name]]` wiki link in the working document's Target field, and (2) find their vault profile (`Atlas/Companies/` or `Atlas/People/`) and append a link back to the deck working document (e.g., `- [[YourCompany Healthcare Pitch]] (2026-03-01)` in a Decks or Related section). If no vault profile exists, create one or note it for later. This keeps decks discoverable from both sides.
- `time.sleep(2)` between image renders to avoid rate limiting.
- Communicate expected generation time to the user before starting (~2-3 min for 10 slides).

## QA Process (MANDATORY)

**Do not close the task or return a Drive link without completing the full QA process and presenting the Final QA Report.**

### Step 1: Parallel Agent QA (per-slide visual review)

After generation and post-processing, launch **one sub-agent per slide** (in parallel batches of 8) to run the full QA checklist. This prevents rushing through slides sequentially and ensures every slide gets equal rigor.

Each agent receives:
- The slide PNG path (read the image visually)
- The original slide spec from `outline.json` (title, content, type, visual_notes)
- The QA checklist below

Each agent returns structured JSON:
```json
{
  "slide_number": N,
  "text_accuracy": "PASS/FAIL",
  "text_accuracy_notes": "...",
  "hallucinated_content": "PASS/FAIL",
  "hallucination_notes": "...",
  "top_margin": "PASS/FAIL (estimate px)",
  "bottom_margin": "PASS/FAIL",
  "left_margin": "PASS/FAIL",
  "right_margin": "PASS/FAIL",
  "text_legibility": "PASS/FAIL",
  "logo_placement": "PASS/FAIL",
  "logo_notes": "...",
  "em_dashes": "PASS/FAIL",
  "edge_artifacts": "PASS/FAIL",
  "title_integrity": "PASS/FAIL",
  "overall": "PASS/FAIL",
  "failure_reasons": ["..."],
  "regenerate": true/false
}
```

**Agent prompt template:**

```
You are a deck slide QA reviewer. Read the slide image and evaluate it against every check below. Be strict. Do not rationalize failures. If a threshold is numeric, apply it mechanically.

SLIDE SPEC:
- Type: {type}
- Headline: "{title}"
- Content: "{content}"

QA CHECKLIST (every item must PASS):

1. TEXT ACCURACY: Does the rendered headline match "{title}" exactly? Does the body content match the spec? Check every word.
2. HALLUCINATED CONTENT: Is there any text, logo, label, or visual element that was NOT in the spec? Fake logos, wrong labels, extra text = FAIL. Note: Brand-specific visual motifs are expected deck elements when specified in the identity block, not hallucinations.
3. TOP MARGIN: Is the headline at least 120px (~11% of slide height) from the top edge? If the headline is in the top 11% of the slide, FAIL. No exceptions. Target is 130px.
4. BOTTOM MARGIN: Is all text and content at least 60px from the bottom edge? Any text within 60px of bottom = FAIL. Text within 30px = CLIP (release-blocking).
5. LEFT MARGIN: Is all text at least 80px from the left edge? Any text clipped or within 80px of left = FAIL.
6. RIGHT MARGIN: Is all text at least 80px from the right edge? The composited brand logo is exempt (placed programmatically, not by GPT).
7. TEXT LEGIBILITY: Is all text large enough to read at presentation distance? Body text on content slides smaller than ~24px equivalent = FAIL. Section and data slide subtitles are exempt (intentionally smaller than body text); they must still be readable but are not held to the 24px threshold.
8. LOGO PLACEMENT: Is the brand logo visible in the top-right, not overlapping headline text, not duplicated?
9. EM DASHES: Any em dashes (---) anywhere = FAIL. Note: hyphens in compound words like "12-Month" or "agent-first" are fine, not em dashes.
10. EDGE ARTIFACTS: Any dark bars, partial frames, or overlay remnants at edges = FAIL.
11. TITLE INTEGRITY: Headline renders exactly once, starts with the correct first word, no leading symbols.
12. LAYOUT ALIGNMENT: Every slide has an intended alignment. Identify what it is, then verify it was executed correctly.
    - **Left-aligned**: Text blocks share a consistent left edge. Left margin meets the 80px minimum. Top margin meets the 120px minimum. Lines don't wander or shift horizontally between bullets.
    - **Centered**: Text is at the horizontal center of the slide with visually equal space on left and right. GPT has a known left-bias; if text is noticeably left of center, FAIL.
    - **Two-column** (e.g., text left + visual right, or two card groups): Both columns have roughly equal outer margins, and the gap between columns is consistent. Neither column is cramped while the other has excess space.
    - **Multi-column / grid** (e.g., 3-4 cards in a row, timeline with labeled phases): Elements are evenly spaced with equal gaps between them and equal margins on the outer edges. No element is significantly wider, narrower, or offset compared to the others.
    The rule is simple: whatever alignment the slide is going for, verify it actually achieved it. If the layout is misaligned relative to its own intent, FAIL.
13. VISUAL BALANCE: Does imagery complement but not overwhelm the text? Text should occupy at least 50% of the slide area on content slides. If imagery compresses text into a narrow column (<40% of slide width) or pushes text to a cramped zone, FAIL. Section, data, and closing slides are exempt from the 50% rule (they are intentionally sparse with just title/metric + subtitle).

Return your assessment as JSON. Be brutally honest. A slide that is "borderline" is a FAIL.
```

### Step 2: Coordinator collects results

After all agents return, the coordinator:
1. Collects all JSON results into `qa-report.json`
2. Identifies all FAIL slides and groups by failure type
3. Regenerates FAIL slides (up to 3 attempts per slide, with enhanced prompts)
4. Re-runs the agent QA on regenerated slides only
5. Produces the Final QA Report table

### Step 3: Hard gate before PDF assembly

The PDF must not be assembled if ANY slide has `"overall": "FAIL"` in the QA report. Rules:
- **Black slide failures are never overridable.** Regenerate.
- **Top margin failures for text content are never overridable.** 120px minimum is absolute.
- **Bottom margin failures**: only text in the left 60% triggers failure. Photo cutouts in the right 40% may touch the bottom edge by design, this is not a failure.
- Logo zone is excluded from top margin detection, its size is computed dynamically from LOGO_PLACEMENT.

### QA Checklist (reference, used by agents)

- [ ] Visual Text Review: text accuracy, spelling, and background constraints verified per slide
- [ ] **Visual Margin Check (4 edges)**: headlines, bullets, body text comfortably inset. Top margin >= 120px is a hard gate.
- [ ] **Bottom Safety Check**: last line of text and bullet markers fully visible, >= 30px from bottom
- [ ] **No pixel alteration**: no slides were modified by post-processing (only logo compositing permitted)
- [ ] Narrative arc coherent slide to slide, matches the outline
- [ ] No hallucinated labels, fake logos, wrong text, or duplicate blocks
- [ ] No em dashes anywhere
- [ ] Brand logo composited from real asset, not generated approximation
- [ ] Logo QA Gate: no duplicates, ghosts, clipping, overlap. Consistent anchor.
- [ ] Logo size/spacing: >= 48px edge margin, >= 32px text clearance
- [ ] **Top Strip Integrity**: no stray punctuation, clipped letters, or placeholder fragments in top 12%
- [ ] **Edge Artifact Gate**: no dark bars, partial frames, or overlays at edges
- [ ] **Title Integrity**: every headline renders once, starts with correct word, no leading symbols
- [ ] Slide count, numbering, file names consistent
- [ ] PDF assembles, Drive link works, vault working document updated
- [ ] Cross-links added for target-specific decks
- [ ] All edge safety failures regenerated before upload (no exceptions)

### Selective Regeneration Pattern

Only regenerate slides that failed QA. Copy passing slides from previous version to avoid regressions. Use a `REGEN_SLIDES` set. Already-processed slides (content starting within 5px of 130px target margin) are detected and skipped to prevent double-shifting.

For failing slides, spawn one sub-agent per failed slide in parallel batches of 8 (following the image skill's parallel architecture). Each agent invokes the image skill independently with the enhanced prompt. Prompts are assembled by the coordinator before spawning; agents receive completed prompts, not raw specs.

### Release-Blocking Visual Failures

If any of these appear on any slide, the deck must not be uploaded:

- Top margin < 120px on any slide with text content (HARD GATE, no override)
- Hallucinated text, labels, or logos not in the spec
- Stray symbols or clipped text at the top margin
- Duplicate headline fragments
- Placeholder residue near logo anchors
- Edge overlays (dark bars or partial UI frames at edges)

## Related

- `x_System/Skills/marketing/create/pitch-deck/themes/{slug}/SKILL.md`: per-product deck themes (identity block values, prompt enrichment). Includes runtime-generated themes such as `customer-palette`.
- `x_System/Skills/marketing/create/pitch-deck/reference/style-presets.md`: visual DNA presets for non-branded decks
- `{reference_path}/{slug}-brand.md`: full product brand systems (loaded by themes; resolve reference_path from registry)
- `x_System/Skills/marketing/create/image/SKILL.md`: image-skill patterns, native-size discipline (no crop_and_resize)
- `x_System/Skills/comms/SKILL.md`: voice rules for outbound content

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

## Taste checkpoint

**Variations and the owner's pick.** When the owner asks for this asset to be made, run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium deck --property <property> --job "<job>" --caller pitch-deck` (add `--level flagship` for flagship work), make one variation per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Then ship the picked one under this skill's own rules. Skip when they ask for exactly one version, for content-only edits and for unattended crons. Detail: `marketing/taste/SKILL.md` "Variations and the pick".

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
