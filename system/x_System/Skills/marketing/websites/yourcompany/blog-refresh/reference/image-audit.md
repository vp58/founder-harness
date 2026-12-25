# Image Audit Reference

Use this file before changing hero images, inline images, screenshots, diagrams, infographics, YouTube embeds, or template embeds.

## Contents

- Image and Embed Audit
- Default-Replace Triggers
- Visual Inventory
- Image Decision Rules
- Count Preservation
- Recovery From Removal
- Replacement Bias
- Specificity Rule
- Inline Image Anchor Commitment
- Tool-Visual Rule
- Diversity System Rule
- Aspect-Ratio Rule
- No Baked-In Editorial Text
- Clean-Edge QA
- Specificity Without Regression
- Physical Plausibility (with Person + Prop Geometric Consistency)
- Screenshot Framing
- Draft Composition QA
- Post-Generation QA
- Hero Image
- Inline Image Policy

## Image and Embed Audit

Every meaningful visual asset gets a per-image verdict in the Research Ledger before any draft write. URL liveness is not a verdict. An image that returns HTTP 200 is not preserved by default. It is preserved only if it passes the visual quality criteria below.

For every meaningful visual (hero, inline images, screenshots, diagrams, infographics, YouTube/iframe embeds, template embeds), record:

- slot number in reading order
- asset URL
- HTTP status (necessary, not sufficient)
- visual verdict against each criterion below
- final action: `preserve` / `replace` / `remove`

Visual quality criteria. Each must explicitly pass:

- not dead, not failed load
- no visibly cut-off text
- no cropped UI hiding important context
- not a square or portrait crop where landscape would preserve more product context
- not outdated product UI or branding
- no outdated company or product names in the image
- no outdated statistics or claims inside the image
- not blurry, stretched, or low-resolution
- no broken, jagged, or disconnected interface lines in illustrated UI
- not mismatched style relative to the current YourCompany blog standard (see Default-Replace Triggers)
- no visible border artefacts, rule lines, frame lines, or separator lines that read as boxed-in
- no duplicate embeds, duplicate videos, or visually redundant repeated assets
- no impossible UI placement (UI on back of laptop, outside screen area, on hardware bezels)

If any criterion fails, the verdict is `replace` (preferred) or `remove` (only when no credible replacement path exists and removal does not flatten the article). Failing a criterion and writing `preserve` anyway is a hard QA failure.

## Default-Replace Triggers

These trigger an automatic `replace` verdict regardless of HTTP status. They exist because they have repeatedly slipped through soft "mismatched style" judgment:

- Pixabay, Shutterstock, Unsplash, or other free-stock cartoon illustrations from an older blog era, especially when a `(Source)` attribution link is present
- Clipart-style or flat-vector cartoon figures with cape, fist-pump, or other "stock heroic" tropes
- Stock photography with no YourCompany-specific subject, product, or workflow
- Cartoon characters next to a current B1+B2 hero in the same article (hero-style mismatch)
- Any inline image whose stylistic era is visibly older than the hero in the same draft

The sole exception to generated-image quality triggers is an original image protected by verified Google Images traffic. Every protected original must retain its exact URL, filename, alt text, and reading order from the pre-refresh backup. New images may be added beside protected originals. The deterministic verifier applies the same proof to era, minimum-filesize, and full-color-person checks, and fails closed when either traffic or unchanged backup relationship cannot be established. This exception does not legalize a newly introduced old image or a changed protected asset.

Replacement path for default-replace triggers: when the failing image is a YourCompany product screenshot, use the **YourCompany Product Screenshot Replacement System** at the bottom of this reference. For non-screenshot inline images that fail audit (cartoon stock, dated photo illustration, off-style icon), generate via the standard YourCompany illustration path (`generate_hero_b1.py`) with a section-specific concept, then upload via direct WP REST API. Inline images do NOT go through B2; they render at 16:9 directly.

## Visual Inventory

Before changing visuals, build a visual inventory table in the working document:

| slot | type | URL | http | visual verdict | action |
|------|------|-----|------|----------------|--------|

This table is mandatory and must be complete (every slot has an explicit `action`) before any draft write. Do not proceed if you cannot state the original visual count and the planned refreshed visual count.

The inventory must be based on actual pixels. Build a contact sheet or open every image in reading order at useful size before recording verdicts. Metadata-only review is not enough. A URL, media ID, filename, alt text, or HTTP 200 does not prove the image is unique, visually correct, or logo-safe.

## Image Decision Rules

- if the image is dead, replace or remove it
- if the image contains outdated references, replace it
- if the image contains cut-off text or unreadable UI, replace it
- if a blog-post screenshot is square or portrait without a strong editorial reason, replace it with a landscape version that preserves more of the interface context
- if the image contains border lines, rule lines, frame artefacts, or separator-like lines that read as part of the image in-page, replace it
- if the image places UI on an impossible surface or in a physically wrong location, replace it
- if illustrated UI lines are not smooth and properly connected, replace or regenerate it
- if the image is old-style and is the feature image, replace it automatically
- if the image is still relevant and clean, preserve it and log why
- if the same embed or the same meaningful asset appears more than once without a strong reason, remove the duplicate and keep only the strongest instance
- if two non-hero inline images use the same `wp-image-*` ID, same `src`, identical bytes, or near-identical visual pixels, replace one. The deterministic verifier check `inline_images_unique` catches this after the fact; the image audit must catch it before publish.

## Count Preservation

- refreshed visual count must match the original meaningful visual count by default
- each removed visual requires explicit justification in the ledgers
- replacing a visual preserves the slot count
- swapping a screenshot for an illustration still counts as preserving the slot if it fills the same narrative role
- the hero image counts as one slot only if the original post also had a hero slot
- do not justify mass image removal with `clarity`, `cleanup`, `modernization`, or `less clutter`

## Recovery From Removal

If a visual is removed during draft assembly and the visual-count check then fails:

- the recovery action is to generate a replacement that fills the same narrative slot
- the recovery action is NOT to restore the original removed asset
- the original was removed because it failed audit. Restoring it means the count check has flipped from a quality guard into a quality bypass.

If no credible replacement can be generated and the section can survive without the visual, record an explicit Removal Ledger entry with the reason and proceed with the lower count. Do not silently restore.

## Replacement Bias

- for meaningful inline visuals, replacement is the default, not removal
- first try to find a current equivalent from the same vendor, product, or official source
- if no strong current source exists, generate a replacement that communicates the same concept in current YourCompany style
- remove the image only when the visual is decorative, redundant, or no credible replacement path exists

## Specificity Rule

- replacement visuals should be specific to this post's argument, which includes the title's imagery when the title is metaphorical; the Specificity Rule does not mean preferring literal operational props over metaphorical imagery, it means preferring imagery that could only belong to this post over imagery that could illustrate any post
- if the section mentions named products, show those products, their names, recognizable UI patterns, or a clear interpretation of their actual interface
- if the section is about a specific tool, the visual should include that tool's product chrome, distinctive features, or identifiable interface patterns without relying on a logo
- do not generate a generic scene for a named-tool slot
- if the section mentions named companies, examples, or case studies, reflect those where credible and useful
- if the section centers on a named person, quote, inventor, founder, or historical figure, the visual should depict that exact person or a clearly identifiable reference to them where credible and useful
- if exact UI replication would be low-quality or risky, generate a stylized but clearly product-specific interpretation instead of generic imagery

## Inline Image Anchor Commitment

Mandatory before any inline image generation. The Specificity Rule above states the principle. This section is the gate.

Before writing any inline image prompt, commit to a specific named anchor from the section the image will sit under. The commitment goes in the working document as a table:

| slot | section H2 | named anchor | anchor type | what makes it visually identifiable in the image |
|------|-----------|--------------|-------------|--------------------------------------------------|

Anchor types (one of, listed in selection priority):

- `title-imagery`: when the post title's distinctive bigram fails the imagery test (read literally, the bigram would not describe what the post is actually about), the visual depicts that imagery. Required for any post whose title is metaphorical, even when the body is operational. The hero anchor is fixed by the title; only inline images can override.
- `named-product`: a specific company's product UI or recognizable chrome (Chrome browser, GitHub repo page, YourCompany workflow editor, AWS console)
- `named-person`: a historical figure, founder, author, or quoted expert named in the section
- `named-methodology`: a framework artifact with recognizable form (ISTQB test plan with `Scope / Approach / Resources / Schedule` labels, Kanban board with named columns, CI/CD pipeline stages)
- `named-company-or-place`: Googleplex, GitHub interface, Stripe dashboard
- `named-yourcompany-feature`: stop task, conditional logic, approvals, a specific named YourCompany UI element
- `post-specific-example`: a concrete scenario named in the body

Selection rule: when the post title is metaphorical, `title-imagery` is the anchor for the hero. Other anchor types apply at the section level for inline images.

Disallowed as an anchor:

- "person doing knowledge work"
- "office worker with prop"
- "team collaborating"
- any subject that could illustrate any post on any topic
- a literal operational scene (subject with handheld document, paper artifact, screen device, or stationery item) for a hero whose post title is metaphorical

If a section has no available named anchor:

- do NOT default to a generic person + prop scene
- either rewrite the slot to anchor to a post-level named entity that does have specificity, or drop the slot from the inline plan with explicit Removal Ledger justification

Diversity across the inline set is measured at the anchor level, not the prop level. Five different generic office scenes is one anchor type repeated five times, which fails the Diversity System Rule.

## Tool-Visual Rule

- for `best tools` refreshes, each named-tool image should make it obvious which tool it represents
- do not use logos, logo overlays, logo repair, reserved logo slots, or product-logo composites for inline images
- preserve specificity through unmistakable UI structure, product surface, feature cues, and section-specific workflow context
- generic scenes are acceptable only for category-level headers, never for individual named-tool slots unless explicit abstraction is desired

## Diversity System Rule

- when a refresh run generates or replaces multiple inline visuals, treat the set as a portfolio, not a sequence of isolated images
- vary people, setting, camera distance, posture/action, environment, interface framing, and visual metaphor
- before generating a multi-image set, write a simple slot plan in the working document that assigns each image:
  - subject type
  - scene type
  - key product/tool cues
  - what makes it visually distinct
- if the generated set looks monocultural, mono-gendered, or compositionally repetitive in page context, reject and regenerate the weak slots

## Aspect-Ratio Rule

- all generated inline images for refreshes should render at 16:9 by default
- choose the best native size option available from the active image model/tool that most closely matches a 16:9 landscape ratio
- prefer true native 16:9 options when supported
- if native 16:9 is not supported, stop and flag the limitation instead of silently using a squarer fallback
- never rely on prompt-only composition tricks to simulate 16:9
- never crop blog content images to force them into 16:9 after generation

## No Baked-In Editorial Text

- do not generate article titles, section titles, captions, taglines, dates, or refresh-related copy inside the image
- the image must stand on its own without a headline banner or explanatory text baked into the artwork
- avoid prompts that mention the blog title, section name, month, year, or `refresh` in a way that invites visible text
- if product names appear, they should appear only where intrinsic to stylized product UI, not as floating labels
- if the image returns with obvious text leakage, reject it and regenerate

## Clean-Edge QA

- reject and regenerate any refresh image that has visible top/bottom rules, border lines, framing bars, edge artefacts, or composition choices that create the appearance of a boxed-in image on the page
- judge this in context, not just in isolation

## Specificity Without Regression

- fixing prompt leakage must not push the image back into generic business-illustration territory
- replacement visuals still need to reflect the exact products, interfaces, companies, workflows, or examples discussed in the post
- if the image becomes clean but too generic, reject it and regenerate

## Physical Plausibility

- when a generated image includes laptops, phones, tablets, monitors, or other devices, any UI must appear on the actual visible screen area
- reject images where UI appears on the back of the device, the bezel, the keyboard deck, the outer lid, or floating in an accidental way
- for screenshot audits, treat impossible UI placement as a hard QA failure even if the rest of the image looks good

### Person + Prop Geometric Consistency

When a generated image places a person interacting with a printed prop (paper, document, clipboard, card, page, sign), check the system, not just the prop:

- if the printed side faces the camera, the person depicted cannot also be depicted as reading or focused on that surface; geometrically they would be looking at the blank back
- accept either: (a) prop face-on to camera with the person clearly presenting it to the viewer rather than reading it, or (b) prop angled so both the viewer and the person can see the printed side
- a person seated and "reading" a paper held front-facing to camera with content on the camera side is a hard fail

This check applies to every person+prop combination, not just laptops and phones. The existing screen-device rule above is one special case of this broader principle.

## Screenshot Framing

- screenshots used in blog posts should default to landscape framing, not square crops
- prefer landscape crops that preserve the full width of the relevant interface area and enough surrounding UI context to make the product recognizable
- only keep a square or portrait screenshot when the source UI is genuinely vertical-first and the narrower crop clearly improves comprehension

## Draft Composition QA

After asset-level QA, audit the draft at the page-composition level, not just the file level.

Check for:
- two meaningful images stacked back-to-back without enough text between them
- two embeds stacked back-to-back without a strong editorial reason
- a video followed immediately by another video or a visually redundant iframe
- two images that communicate the same concept in the same section
- sections overloaded with visuals that do not each earn their place
- merged sections that accidentally kept both old visual beats even though the section structure changed
- awkward carry-forward artifacts caused by preserving original image count after the article structure changed
- a multi-image run that reuses the same apparent person type, same scene grammar, or same editorial setup too many times in a row
- a tool list whose images feel templated rather than intentionally varied across the set

Composition rules:
- one strong visual is better than two redundant visuals
- if two visuals appear in the same section, each one must add distinct value
- do not preserve both the old image and the new replacement if they now serve the same job
- when sections are merged, re-evaluate the total number of visuals for the merged section from scratch
- if a visual looks acceptable in isolation but feels redundant, crowded, or strange in page context, remove or replace it
- evaluate diversity at the set level, not just image by image
- when multiple inline visuals are created in one run, confirm the final set has meaningful variation in both represented people and scene construction

Fail conditions:
- duplicate or near-duplicate visual beats in one section
- stacked images or embeds that read like an accident
- visual density preserved mechanically rather than intentionally
- layout/composition weirdness that a human reviewer would immediately question
- a repetitive multi-image set without justified editorial reason

## Post-Generation QA

Mandatory for every newly-generated image (hero or inline) before upload. Symmetric to the audit-side forcing function for preserve-vs-replace decisions on existing images: the audit gate forces a verdict on what is already there; this gate forces a verdict on what is about to be added.

Every newly-generated image gets a written per-criterion QA in the working document before upload. Capture the URL of the generated image, then this table:

| criterion | verdict | note |
|-----------|---------|------|
| not dead, not failed load | PASS / FAIL | |
| no cut-off text | PASS / FAIL | |
| no cropped UI hiding context | PASS / FAIL / N/A | |
| not square or portrait crop | PASS / FAIL | |
| no outdated product UI in image | PASS / FAIL / N/A | |
| no outdated company or product names in image | PASS / FAIL / N/A | |
| no outdated stats inside image | PASS / FAIL / N/A | |
| not blurry, stretched, or low-resolution (zoom into any printed surface to verify line crispness) | PASS / FAIL | |
| no broken or jagged interface lines | PASS / FAIL / N/A | |
| not mismatched style relative to current YourCompany blog standard | PASS / FAIL | |
| no border, frame, or separator artefacts | PASS / FAIL | |
| no impossible UI placement on prop surface | PASS / FAIL | |
| no impossible person+prop geometry (see Person + Prop Geometric Consistency) | PASS / FAIL / N/A | |
| named anchor is visually identifiable in the image (Specificity) | PASS / FAIL | |
| not a generic stock-archetype subject | PASS / FAIL | |
| no baked-in editorial text (article title, section heading, captions, dates) | PASS / FAIL | |
| no YourCompany logo, chevron, wordmark, reserved logo slot, logo patch, or post-generation logo insertion is present | PASS / FAIL | inline images do not carry a YourCompany logo path |
| no AI rendering artifacts on person's face, skin, or hands (white blotches, discoloration patches, missing features, extra fingers, texture anomalies, unnatural highlights) | PASS / FAIL / N/A | mark N/A only when no person is depicted |
| no AI-hallucinated, smudged, or nonsensical text in any UI element, menu, label, button, header, tab, or navigation (all visible text must be real English words that make sense in context) | PASS / FAIL | |

Hard-fail conditions. Any single FAIL on these triggers regenerate, do not upload:

- impossible UI placement on prop surface
- impossible person+prop geometry
- blurry, low-resolution, or artifact-damaged surface detail
- specificity FAIL (anchor not identifiable)
- generic stock-archetype FAIL
- baked-in editorial text
- YourCompany logo, chevron, wordmark, reserved slot, or post-generation logo repair FAIL
- AI person rendering artifact FAIL (white blotches, discoloration, texture anomalies on face/skin/hands)
- AI gibberish text FAIL (nonsensical, smudged, or hallucinated text in any UI element, menu, label, button, header, tab, or navigation)

Any two FAILs across all criteria triggers regenerate.

Writing "VERDICT: PASS" without filling out the table is a skill-step skip and a failed run.

### Inline Logo Policy

Inline images must not contain a YourCompany logo, chevron, wordmark,
reserved logo slot, logo patch, or post-generation logo insertion. If any
logo-like mark appears in a generated inline image, reject and regenerate the
whole image or replace the slot with an approved source visual. Do not repair
the mark in post.

## Hero Image

If the hero is being refreshed, follow the existing YourCompany blog hero pipeline in `marketing/websites/yourcompany/blog/SKILL.md`.

Rules:
- every refreshed draft must end with a real WordPress featured image set via `featured_media`
- if the source post has `featured_media: 0`, that is not a preservation case; create and set a proper featured image during the refresh
- preserving an inline hero image is not sufficient by itself
- if the inline hero is still strong, you may preserve it in-body, but the draft still needs a real featured image set in WordPress
- do not generate the hero directly from a freeform ad-hoc prompt
- use the B1 subject + B2 composite pipeline
- output filename must match `blog_hero_final_*.png`
- update `featured_media` and the inline hero `<img>` together
- if the existing inline hero is still in current YourCompany style and visually strong, preserve it only as the in-body image and record why
- hero emotional read must be constructive and positive by default: welcoming, confident, capable, relieved, or optimistic
- reject hero subjects whose first impression is grim, distressed, defeated, overworked, or physically straining unless the post explicitly requires a negative emotional beat

## Inline Image Policy

- audit every inline image that carries meaning, not just the hero
- replace screenshots, diagrams, or embeds that contain outdated UI, broken loads, dead references, or visibly cut-off text
- preserve still-valid YourCompany assets when they remain accurate and visually acceptable
- if an inline image is meaningful and fails audit, find or generate a replacement before considering removal
- preserve roughly the same number of meaningful visual beats as the original post unless there is a strong reason not to
- do not materially reduce image count just because replacing visuals takes more work

## YourCompany Product Screenshot Replacement System

When a YourCompany product screenshot in a refresh fails the image audit (outdated UI chrome, pre-rebrand terminology, low resolution, broken render, mismatched style, or any Default-Replace Trigger), replace it with an evergreen UI illustration generated through the system below. The system is subject-agnostic and adapts to any post.

The system has six locked dimensions and one generative dimension:

| Dimension | Locked or Generative |
|-----------|----------------------|
| Composition variant frame (A / B / C) | Locked |
| Variant skeleton (fixed chrome zones inside the frame) | Locked |
| Brand color binding | Locked |
| Background shape rules (color + type) | Locked |
| Variant A person diversity rules | Locked |
| Page background and panel separation | Locked |
| UI inside the flexible content zone | Generative, derived from a mandatory subject brief |

The generative dimension is constrained: the agent never invents UI styling. It composes the inner content zone from primitives in a fixed library, populated with copy strings drawn from a stable copy library, sequenced by a mandatory five-step translation method.

### Composition Variants

Every replacement uses one of three composition variants. The variant is the compositional frame; whatever the original screenshot was illustrating lives inside it.

- **Variant A. Editorial with browser wrapper.** A single black-and-white photographic person beside a UI panel framed by a restrained editorial browser wrapper. The person looks toward the UI panel. Two flat paper-cutout polygon shapes sit behind the person as accent. This variant carries the most "real product" believability and is the dominant lane in any post.
- **Variant B. Single-card focus.** A single dominant UI card occupies most of the frame, anchored by a colored top header strip in the dominant brand color of the moment. The photographic person is reduced to a small flanking accent at the right edge, partially cropped. One paper-cutout shape sits behind the upper-right corner. Strips the composition to a single concept and a single screen.
- **Variant C. Two-surface comparison.** A single photographic person stands on the left. The right of the frame holds two stacked product UI cards comparing two states of the concept (such as limited vs full access, before vs after, owner vs collaborator, restricted vs open) connected by a vertical dashed line. A single paper-cutout shape sits behind the person.

### Variant Skeletons (locked chrome per variant)

The skeleton is the fixed chrome that every instance of a variant inherits. The agent never modifies skeleton specs; only the inner content zone is generative.

**Variant A skeleton:**
- Browser wrapper: 16-pixel rounded outer corners; 32-pixel top bar in Smoke #EEF0F2; three 12-pixel traffic-light dots top-left in muted Red #FC5E77 / Yellow #FFBE00 / Green #22B07D at 60 percent opacity; soft empty rounded URL pill in Snow #F9FAFB; 1-pixel Fog #DEE4E8 divider beneath the bar; no toolbar, tabs, reload, or visible URL text.
- Card body inside wrapper: pure white #FFFFFF.
- Top-left of card: no logo, chevron, wordmark, or reserved logo slot.
- Title zone: title in Peppercorn #1E2B36 24-point bold + subtitle in Slate #5F7482 14-point regular.
- Left sidebar: 56-pixel column, Smoke #EEF0F2 fill, four small icon tiles stacked (plus-circle, folder, checklist square, bar chart), each in dominant brand color with 2-pixel stroke.
- Main content zone: split or single-column based on the subject brief.
- Optional right column: a mock-viewport primitive showing a recipient or downstream perspective.
- Optional footer caption row: small icon + 12-point Slate caption.
- Person zone: B&W photographic person to LEFT or RIGHT of the wrapper per the diversity slot plan.
- Two paper-cutout shapes behind the person, per the shape rules.

**Variant B skeleton:**
- Single dominant card, pure white #FFFFFF body, 16-pixel rounded corners.
- Top header bar: 48 pixels tall, full card width, fill in dominant brand color of the moment, white 22-point bold title, optional white icon left of title.
- Card body content: small uppercase letter-spaced label in Charcoal #434F5C, 1-pixel Fog divider, then a stack of status rows separated by 1-pixel Fog dividers.
- Optional footer caption row: small icon + 12-point Slate caption.
- Card edge: 1.5-pixel Dolphin #C2CDD6 border + subtle drop shadow (12-pixel blur, 6-pixel y-offset, ~8 percent opacity black).
- Person zone: B&W photographic person partial right-edge crop.
- One paper-cutout shape behind the upper-right corner of the card.

**Variant C skeleton:**
- Two stacked cards on the right two-thirds of the frame.
- Top card: pure white, 12-pixel rounded corners, 2-pixel border in dominant brand color at 35 percent opacity. Header strip 36 pixels tall in dominant-color light tint, 18-point bold dominant-color title, optional icon left of title.
- Bottom card: pure white, 12-pixel rounded corners, 2-pixel border in dominant brand color at 100 percent opacity. Header strip 36 pixels tall in solid dominant brand color, 18-point bold white title, optional white icon left of title.
- Each card: four 44-pixel status rows.
- Connector: vertical dashed line between the two cards, dominant brand color at 60 percent opacity, 6-pixel dashes with 4-pixel gaps.
- Subtle drop shadow on both cards (12 / 6 / ~8 percent).
- Person zone: B&W photographic person, full figure on the left third.
- One paper-cutout shape behind the person.

### Translation Method (mandatory, every replacement)

Every screenshot replacement goes through this five-step process before any prompt is composed. The output is a written subject brief stored in the working document. No image is prompted without one. Two agents looking at the same screenshot should produce nearly identical briefs.

1. **Read the original.** Pull the original screenshot URL, image alt text, the H2 / H3 it sits under, and one to two body paragraphs of context around the image.
2. **Name the concept in current YourCompany terminology.** Write a one-line YourCompany concept name using current rebrand terms. Translate any legacy terms in the source (template, checklist) immediately at this step (workflow, workflow run, library, organization, group).
3. **Identify primary action and surface.** What is the user doing? Pick from a finite verb set: invite, view, edit, approve, schedule, automate, compare, configure, monitor, archive, copy, export, run, route, assign, notify. What is the surface? Pick from: modal, drawer, panel, inline card, full screen, list, comparison, status board, confirmation.
4. **Decompose into primitives.** List the primitives from the UI Primitives Library that should appear in the inner content zone, in reading order. Pull from the library; never invent a new primitive shape inline.
5. **Pick the variant and explain.** Concept that needs a full app surface and supporting context maps to Variant A. Single state or single concept maps to Variant B. Two-state comparison maps to Variant C. Record the reason in one sentence.

Subject brief format (one per replacement):

```
Slot:
Original screenshot URL:
Alt text + section H2/H3 + 1-2 surrounding paragraphs:
Original concept (legacy terms allowed):
Current YourCompany concept (current terms only):
Primary action (from finite verb set):
Surface type:
Variant chosen + reason:
Inner-zone primitives, in reading order:
- [primitive name from library + what it carries]
- ...
Copy strings (exact text the agent will use):
- title:
- subtitle:
- field labels:
- button labels:
- row labels:
- status text:
- caption:
Placeholder identities (drawn from copy library):
- people:
- companies:
- role chips:
- status values:
```

### UI Primitives Library

The finite, fully-specified set of building blocks. Every YourCompany UI screen the system might need to render is composed of some combination of these. The agent never invents primitive styling.

| Primitive | Spec |
|-----------|------|
| **Status indicator circle** | 24-28 pixel filled circle. Variants: Allowed (dominant brand color fill, white check, 2-pixel stroke), Denied (Dolphin #C2CDD6 fill, white X), Locked (Dolphin fill, white padlock inside), Warning (Yellow fill, white exclamation), Error (Red fill, white slash). Crisp endpoints. |
| **Status row** | Status indicator circle + 14-15 point bold label in Peppercorn (50 percent opacity if restricted) + 12-13 point description in Slate. Row height 44-56 pixels. |
| **Email input field** | 380x40 pixels, white fill, 1-pixel Dolphin border, 8-pixel rounded corners, 14-point Fossil #8E9EAC placeholder, 12-pixel horizontal padding. |
| **Dropdown** | 130x40 pixels, white fill, 1-pixel Dolphin border, 8-pixel rounded corners, 14-point Peppercorn value, chevron-down arrow on the right. |
| **Action button (primary)** | Variable width x 40 pixels, dominant-color fill, 14-point white bold label, 8-pixel rounded corners. |
| **Soft button (secondary)** | Variable x 28-32 pixels, dominant-color light-tint fill, 12-point dominant-color bold label, 6-pixel rounded corners. |
| **Role chip** | Variable x 24-28 pixels, dominant-color light-tint fill, 12-point dominant-color bold text, 6-pixel rounded corners, 8-pixel horizontal padding. |
| **Avatar list row** | 32-pixel circular B&W photo avatar + 14-point Peppercorn label + role chip right-aligned. Used in shares, members, approvals, access lists, watchers, assignees. |
| **Sidebar (Variant A standard)** | 56-pixel column, Smoke #EEF0F2 fill, four icon tiles stacked: plus-circle, folder, checklist square, bar chart, in dominant brand color, 2-pixel stroke. |
| **Modal / panel header** | 24-point Peppercorn bold title + 14-point Slate regular subtitle. No logo, chevron, wordmark, or reserved logo slot. |
| **Section header strip** | Full-card-width, 36-48 pixels tall, dominant brand color fill, white bold title, optional white icon left of title. Used for Variant B card top and Variant C card tops. |
| **Section divider** | 1-pixel line in Fog #DEE4E8 between content rows. |
| **Field row** | Uppercase letter-spaced 13-point Charcoal label + horizontal arrangement of input + dropdown + action button. |
| **Copy-link affordance** | Chain-link icon in dominant color + 14-point bold dominant-color label + soft button on the right + 12-point Slate caption below. |
| **Status footer caption** | Small icon (lock, info, check, warning) + 12-point Slate caption. |
| **Mock viewport (Variant A optional right column)** | 40-pixel rounded rectangle with gray header strip (3 small dots) + content below showing a folder icon + title placeholder bar + 4 placeholder rows with small dominant-color checks. Represents a recipient or downstream view. |
| **Comparison card pair (Variant C)** | Two stacked cards with header strips per the Variant C skeleton, each holding 4 status rows, vertical dashed connector between. |
| **Browser wrapper (Variant A standard)** | Per the Variant A skeleton above. |

When a subject needs a UI shape that is not in the primitives library, the agent does NOT invent one inline. It either expresses the concept using existing primitives, or it falls back to the Recovery and Override path below and flags the gap so the library can be extended through a deliberate spec update.

### Copy Library

A small stable cast of fictional placeholders. Used across all replacements so the same names, emails, and labels recur predictably.

**People + emails (rotate to fit the brief, B&W avatars vary by visual diversity rules):**
- Elena Alvarez. `person@example.com`
- Tom Reeves. `person@example.com`
- Jay Patel. `person@example.com`
- Example Person A. `person@example.com`
- Example Person B. `person@example.com`
- Example Person C. `person@example.com`
- Diego Romero. `person@example.com`

**Companies (fictional):**
- acme.com (general)
- clientco.com (client-side placeholder)
- summithealth.com (healthcare)
- bluerivercap.com (finance)
- northwind.io (tech)

**Role chip values (current YourCompany roles):**
- Owner / Admin / Can edit / Can run / Can view / Member / Guest / Viewer

**Status text values (used in status rows):**
- Allowed / Restricted / Visible / Locked / Editable / View-only / Pending / Approved / Active / Disabled / Public / Private

**Step labels (workflow runs):**
- Intake / Review / Edit / Approval / Send / Schedule / Notify / Archive

**Folder / library names:**
- Onboarding / Operations / HR / Finance / Compliance / Sales / Support

Real person names, emails, or company names from YourCompany customers must NEVER appear. Use only the cast above. If the post body names a real customer, that does not authorize using their data inside the screenshot illustration.

### Variant Mix Across a Post

Variant A is the dominant lane and carries the majority of replacements. The remaining slots split between Variant B and Variant C as compositional rhythm breaks so the set does not feel templated. Variant C carries slightly more weight than Variant B in that split. Compute the mix from the actual screenshot count for the post; do not attach the system to a fixed count.

### Brand Color Binding by Variant

- **Variant A is always dominated by Brand Blue #2F6FED.** Brand Blue appears in panel headers, status indicator circles, button fills, role chips, link affordances, and sidebar icons. Do not generate Variant A in any other dominant brand color.
- **Variants B and C rotate across the rest of the brand palette.** Use Process Green #22B07D, Process Purple #8A4FFF, Orange #FF931A, or Yellow #FFBE00 as the dominant. Each B or C instance in a post takes a different dominant brand color. Process Red is reserved for error and destructive semantics; do not use Red as a dominant.

Use only canonical brand hex values from your brand system document. Never invent purples, blues, or other shades.

### Background Shape Diversity

Every image carries one or two flat paper-cutout background shapes (per the YourCompany brand "max 2 shapes, max 2 colors" rule). Background shapes vary across a post in BOTH color and shape type.

Shape colors use only YourCompany Light tints, never full-saturation brand colors:

| Light tint | Hex |
|------------|-----|
| Light Blue | #CFE4F6 |
| Light Green | #D6F2E8 |
| Light Yellow | #FFEFBF |
| Light Red | #F8D8DD |
| Light Purple | #DAD1F9 |
| Light Orange | #FFE4C6 |

The two shapes within a single image use two different Light tints. Across consecutive images, the dominant shape's Light color is different. Every Light tint should appear at least once across a post; Light Red is used sparingly. Pair shape colors so they complement (do not duplicate) the dominant brand color of the same image.

Shape types rotate across geometric primitives: circle, triangle (3-sided), quadrilateral (4-sided: square, rectangle, parallelogram, diamond), pentagon (5-sided), hexagon (6-sided). The two shapes in a single image are different types. Across consecutive images, the dominant shape's type is different. Mix angular and round types across the set.

### Variant A Person Diversity

Because Variant A is the dominant lane, it must not feel monocultural. Every Variant A instance varies along five dimensions:

1. **Person side.** Rotate position between LEFT of the UI panel and RIGHT of the UI panel. Do not put the person on the same side for several consecutive Variant A instances.
2. **Person identity.** Vary race and gender across instances. Aim for balance across the post; do not let any single combination repeat.
3. **Stance and posture.** Vary stance: standing relaxed, leaning, gesturing, walking past, looking down at a device, looking up toward the UI panel. Do not reuse the same posture consecutively.
4. **Action.** Vary the action: presenting to camera, reviewing notes, typing, scrolling a phone, sketching on a tablet, holding documents. Match the action to the screenshot subject when sensible.
5. **Object or prop.** Vary the prop: phone, laptop, tablet, notebook, document folder, mug, headphones, no prop at all. Do not reuse a prop consecutively. Apply the existing Person + Prop Geometric Consistency rule above; printed prop graphics must face the camera AND be plausibly readable from the person's angle.

Before generating a multi-image set, write a diversity slot plan in the working document:

| slot | variant | side | person identity | stance | action | prop | shape color 1 | shape color 2 | shape type 1 | shape type 2 |

### Page Background and Panel Separation

The page background of every replacement is pure white #FFFFFF. The UI card body is also white. To prevent the white card from disappearing into the white page, every panel uses three mechanical separators in combination:

- A 1.5 to 2 pixel border around the card or browser wrapper in Dolphin #C2CDD6.
- A subtle drop shadow on the card or wrapper (~12-pixel blur, ~6-pixel y-offset, ~8 percent opacity black). Subtle, not heavy.
- A colored top header strip on the panel itself in the dominant brand color of the moment.

Do not use tinted, cream, or warm-gray page backgrounds. Do not rely on shadow alone or border alone; the combination is what makes the panel read as separated from the page.

### Generation Pipeline

Generate each replacement through `marketing/create/image/SKILL.md` daisy chain at a native landscape size that satisfies gpt-image-2 size constraints and matches inline blog framing. Pure prompt-only; never post-process. Run the existing Post-Generation QA matrix on every output before upload. If the matrix fails, regenerate with stricter prompt language; do not patch pixels.

### Recovery and Override

If a screenshot subject cannot be cleanly expressed using the primitives library and one of the three composition variants:

1. First attempt: re-read the source context and try a different decomposition into the existing primitives. Most subjects can be expressed by combining existing primitives in a new sequence.
2. Second attempt: relax the variant choice (try B or C instead of the obvious A).
3. If the subject still cannot be expressed, fall back to the Default-Replace path (`generate_hero_b1.py` with a section-specific concept). Record the fallback in the Research Ledger with the exact reason and what primitive would have been needed. Do not invent new primitives or new variants inline; library and variant expansions only happen through deliberate spec updates.

### Seed Briefs (worked examples)

The system ships with worked subject briefs that show what a complete brief looks like end-to-end for common subjects. They are reference, not lookup; new subjects produce new briefs through the same translation method.

Seed briefs and rendered reference images live at:
- Seed briefs: `marketing/websites/yourcompany/blog-refresh/reference/screenshot-system-seed-briefs.md`
- Reference images: `x_System/Attachments/blog-evergreen-ui-examples-1/` and `x_System/Attachments/blog-evergreen-ui-examples-2/`
