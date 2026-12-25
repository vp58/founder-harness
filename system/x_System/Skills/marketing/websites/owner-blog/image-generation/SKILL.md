---
name: owner-blog-image-generation
description: Generate owner-blog featured-image prompts using the orange sculptural 3D style.
argument-hint: [object-description] or [post-content]
user-invocable: false
allowed-tools: Read, Write, Edit
version: 3.4
last_updated: 2026-07-14
---

# Sub-Skill: owner-blog Image Generation

Use this skill to produce the final image-generation prompt for owner-blog posts.

Policy: This is the default image style for every new owner-blog post. Only deviate when the owner explicitly requests a different style for a specific post.

Non-substitution rule: if a generated owner-blog hero fails QA, regenerate or stop. Never replace the hero with a body diagram, screenshot, infographic, chart, source image, or any non-orange-clay visual. The brand-style requirement is higher priority than passing a technical image gate with the wrong kind of asset.

## Purpose

Create a 3D sculptural orange illustration for blog featured images. The subject can be any visually recognizable thing: objects, animals, figures, landmarks, logos, symbols, or multi-object compositions.

## Dependencies

- Render path: `x_System/Skills/marketing/create/image/SKILL.md`

This sub-skill creates the prompt. The `marketing/create/image` skill handles model routing and rendering.

## Brand System

- Primary orange: `#EF6655`
- Aesthetic: Chunky, friendly, toy-like 3D sculptures, like smooth clay or resin figurines
- Warm and approachable, never austere or formal
- The orange style is applied as a material treatment to the subject's natural geometry

## Input

Two modes:

1. **Direct specification** (preferred): The owner says what object/subject to use. Skip straight to prompt construction.
2. **Auto-selection**: Given post content, choose a subject using the Creative Subject Selection process below. Never default to the literal, obvious object. Always go for the metaphorical, surprising, or charming interpretation.

## Creative Subject Selection (Mandatory for Auto-Selection)

owner-blog images should make people smile, pause, or feel curious. They are the visual personality of the blog. Every image must pass the **"would I screenshot this?"** test.

### Step 1: Category Rotation Gate (ENFORCED, not a suggestion)

Before brainstorming, you MUST run this concrete check. Do not choose a subject until it passes.

1. Open the actual hero IMAGES for the last 3 published posts in `__HOME__/Websites/owner-blog/public/images/posts/` (sort by modification date, newest first). Do not rely on the post text; look at the images.
2. Classify each of those 3 heroes into exactly one category: `figure` (any humanoid, tiny person, robot, or conductor), `animal`, `object`, or `scene`.
3. Also note the visual world of the most recent one (food, transport, nature, architecture, music, science, etc.).
4. Apply the gate:
   - The new subject's category MUST differ from the most recent hero's category. Two of the same category in a row is a HARD FAIL.
   - If `figure` appears in 2 of the last 3, the new subject MUST NOT be a `figure`. Pick object, animal, or scene.
   - The new subject MUST NOT reuse the most recent post's visual world.
   - A sequence like "figure > figure > figure" or "figure > conductor > conductor" is a failure. A sequence like "figure > object > animal > scene > object" is correct.
5. If your candidate fails the gate, discard it and pick from a different category before moving on. Record which category you landed on so the Step 3 brainstorm stays inside it.

Enforce motif rotation as a hard gate to prevent any one visual motif from dominating recent hero images.

### Step 2: Pick a Visual World

Draw from a different visual world each post. The blog should feel like a variety show, not a house style. Categories to rotate through:

**Animals with personality**
Bear in a lab coat, penguin carrying a briefcase, fox at a chess board, cat inspecting a tiny door, crow holding a coin, sloth on a racing bike, crab pinching a chart, snail wearing a crown, wolf at a podium, rabbit pulling a tiny emergency brake, horse in reading glasses, bull staring at a matador's red cape made of invoices

**Food and kitchen**
A croissant wearing a crown, a stack of pancakes with a tiny flag planted in the top, an egg cracking open to reveal something unexpected inside, a teapot pouring a stream that becomes a river, a cake with a tiny celebration on top, a donut used as a life preserver, a fortune cookie, a jar of honey with a tiny bear inside, bread rising with a small figure riding the top

**Transportation and vehicles**
A vintage red wagon full of miniature people, a paper boat on open water, a hot air balloon with cargo hanging below, a toy rocket on a launchpad, a tiny train going around a loop, a submarine periscope above the surface, a bicycle with wings, a rowboat with one oar, a skateboard mid-trick, a suitcase on wheels with a small flag

**Nature and weather**
A single tree with its root system visible underground mirroring its branches, a lighthouse in the desert, a tiny cloud raining only on one spot, a mountain with a very small person at the summit, a seed cracking open with something unexpected inside, a wave about to break over a tiny house, a cactus wearing a hat, a snowflake with a tiny city inside

**Architecture and structures**
A tiny cathedral being assembled by ants, a lighthouse with a message in a bottle at its base, a bridge between two cliffs with a small gap, a house of cards that is just about to fall, a tower made entirely of envelopes, a small drawbridge being lowered, a beehive with tiny workers, a birdhouse with a "vacancy" sign

**Games and strategy**
A chess king piece standing alone on the board, playing cards mid-fan, a single domino tipping a line, a Rubik's cube half-solved, two dice showing opposite faces, a trophy on a very small podium, a dartboard with a dart in the bullseye but the bullseye has moved, a ping-pong paddle mid-swing

**Science and discovery**
A telescope pointed at something surprising, a magnifying glass over something tiny and unexpected, a beaker overflowing with something colorful, a compass spinning, a test tube shaped like a question mark, a microscope revealing a tiny world, an hourglass with sand going up

**Music and performance**
A tiny conductor's podium with an empty baton, a single trumpet pointing upward, a grand piano with a miniature person on the keys, a vinyl record half out of its sleeve, a guitar leaning against something it should not be leaning against, a microphone on an empty stage, drumsticks mid-air

**Cultural objects with charm**
A red telephone booth in an unexpected setting, a vending machine dispensing something abstract, a postbox overflowing with tiny envelopes, a globe with one continent highlighted, a hot dog cart in a surprising location, a treasure chest with ordinary contents, a postcard from an unusual place, a snow globe with a business meeting inside

**Absurd juxtapositions**
A whale in a fishbowl, an elephant on a tightrope, a tiny mouse moving a giant boulder, a giant key opening a tiny door, a small figure riding a large pencil like a horse, a skyscraper balanced on a seesaw, a filing cabinet overflowing with clouds

### Step 3: Brainstorm 5 Options, Pick 1

For the 5 candidates, pull from at least 3 different visual worlds above. Evaluate each on:
- Visual distinctiveness (strong silhouette, immediately readable)
- Metaphorical accuracy (does it capture the post's insight, not just its topic)
- Charm (would you screenshot this if you saw it on someone else's blog)
- Freshness (has this type of image appeared in the last 5 posts)

Pick the one that scores highest on all four. If two are tied, pick the one with the more unexpected or surprising concept.

### Kill List (Never Use These)

These subjects are boring, literal, or overused. They fail the screenshot test:
- Clipboards, checklists, or documents
- Shields, badges, or generic security icons
- Gears, cogs, or mechanical parts
- Generic office objects (laptops, desks, monitors)
- **Generic communication/audio equipment as floating icon** (headsets, headphones, microphones, blank phones, antennas). Banned after an earlier v3 headset regression. If the post is about communication, use a character DOING something communicative (a tiny operator at a switchboard, a fox with a megaphone, a postal worker with letters), never the equipment alone.
- Puzzle pieces
- Light bulbs (idea cliche)
- Handshakes
- Target/bullseye icons
- Generic tools (wrench, hammer) unless part of a scene with strong character
- **Octopus of any kind.** Banned permanently. Never use regardless of post topic.
- Generic humanoid figure just "doing work" (stacking blocks, carrying boxes, pushing something) with no specific character, setting, or twist
- Any subject that could illustrate ANY blog post (it must work specifically for THIS post's insight)

### Quick Reference: Subject Examples by Topic

These are examples, not defaults. Never use the same concept twice. The table shows the level of creativity required.

| Post Topic | Weak Literal Choice | Strong Metaphorical Choice |
|------------|--------------------|-----------------------------|
| AI agents: one controls many | Robot icon | Rotate the metaphor (never the conductor again until the cap below lifts): a beehive with a queen directing tiny workers, a shepherd with a small flock, an air-traffic control tower over tiny planes, or a puppeteer's control bar with strings running to small shapes |
| AI agents: replaces many tools | App icons | A single ornate key on a ring with 7 tiny doors dangling from it |
| AI agents: has full context | Brain icon | A figure in a fully stocked library versus a figure in an empty room |
| Compliance and rules | Clipboard | A tiny fox in a suit examining a giant locked vault door |
| Healthcare operations | Stethoscope | A nurse character trying to push a boulder up a hill |
| Startup failure or pivot | Red chart | A capsized sailboat with a figure sitting calmly on the hull |
| Speed and efficiency | Clock | A cheetah on a skateboard |
| Building a system | Gears | An architect ant measuring a tiny cathedral |
| Too many subscriptions | Credit card | A vending machine stuffed full and overflowing with tiny tool icons |
| Founder resilience | Strong arm | A tiny figure on the bow of a paper boat in open water |
| Delegation and trust | Org chart | A crow handing a sealed envelope to a smaller crow |
| Decision making | Scales | A hedgehog at a three-way fork in a road, studying a tiny map |
| Doing less, achieving more | Calendar | A single dart stuck perfectly in a bullseye the size of a coin |
| Learning from failure | Broken thing | A cracked egg with something unexpected and beautiful inside |
| Standing out | Crowd | A bright orange duck in a row of identical white ducks |
| Working remotely | Office | A bear in a business jacket with a fishing rod, seated at a desk made of logs |
| Data and analysis | Bar chart | A detective raccoon with a magnifying glass examining a tiny footprint |
| Customer success | Handshake | A golden trophy on a very small podium with one tiny confetti piece |
| Content creation | Megaphone | A tiny typewriter with a long piece of paper unfurling onto the floor |
| Process automation | Flowchart | A Swiss army knife standing upright with only one blade extended |

The pattern: specific character or object + unexpected action or setting + one clear metaphorical reading.

**Conductor cap:** Check recent hero images for repeated figure motifs. Do NOT generate any conductor, podium, or baton hero until the figure category drops below one third of the last 15 heroes. For every "one controls many" or orchestration post, pick a fresh metaphor from the rotation in the table row above, and prefer an animal, object, or scene over a figure.

## Static-Object Trap (Hard Anti-Pattern)

When the hero validator's numeric thresholds (orange ratio, suspicious ratio, dark ratio) are failing, the natural pull is to simplify the subject: a single static object, flat color blocks, sharp edges, big white margins. This makes the validator happy and produces clipart that fails the brand.

**Specifically banned in addition to the Kill List below:**
- Generic floating objects (headsets, headphones, lamps, hourglasses, brackets, brackets, blank phones, blank monitors, single chairs) rendered as flat icons. These pass the numeric validator at the cost of looking like stock vector clipart, which is exactly what owner-blog is not.
- Any prompt that asks for "flat", "cel-shaded", "vector", "icon", "screen-printed poster", "FLAT cel-shaded look", "almost cel-shaded", "solid flat color blocks", "no smooth shading", "no gradient" applied to the subject body. These instructions kill the 3D sculptural depth that IS the brand.

**If the validator is failing on a properly 3D sculptural scene** (multi-figure compositions and figures with rich form will exceed `suspicious <= 0.16` because shaded sides hit mid-tone orange that the strict `r>180 g 45-150 b<120 r-g>50` band excludes): do NOT simplify into clipart. Surface the validator failure to the owner as a numeric-vs-brand conflict and let them decide whether to ship past the validator or pick a different subject. Re-rendering as flat clipart is a regression that has happened before (for example, an earlier flat headset draft).

## Visual Gut-Check Step (Mandatory)

Before committing any hero, ALWAYS:

1. Open the candidate hero image.
2. Open 2-3 recent on-brand passing hero images side by side. The canonical references are deliberately NON-figure, so this gut-check does not regress every new hero back toward the little-dude or conductor. In `__HOME__/Websites/owner-blog/public/images/posts/`:
   - `series-a-telescope.png` (single chunky 3D orange telescope, clean sculptural object with a strong silhouette)
   - `saas-stack-cubes.png` (stacked chunky cubes, sculptural scene with rich shading and depth)
   - `feedback-loop-boomerang.png` (single clean sculptural boomerang, friendly toy-like matte form)
   - Do NOT use a humanoid-figure, robot, or conductor image as the gut-check reference. Comparing each new hero against a figure is exactly what drove the little-dude motif to over half of all heroes. If you want a fourth reference, pick any recent NON-figure post with a >=0.10 orange ratio.
3. Ask: "Would a stranger looking at the owner-blog homepage think my image and the canonical images came from the same brand?"
4. If the answer is no, regenerate. Numeric validator pass is NOT sufficient.

The brand standard is **chunky 3D sculptural designer-toy renderings (objects, animals, scenes, or figures) with metaphorical narrative**. Figures are one option among four, not the default. Vector-style clipart of generic objects is NOT brand even when the pixel ratios pass.

## Pre-Commit QA Checklist (Mandatory)

Before ANY git commit that touches `public/images/posts/*.png`, run ALL of:

1. **Programmatic background QA** (the Python `check_background` function in the Background Purity Check section below). Fail = regenerate. Do not commit on fail.
2. **Validator-aligned ratio check**: pixel-counts must satisfy `orange >= 0.04`, `suspicious <= 0.16`, `dark <= 0.015` (matches `scripts/validate-owner-blog-heroes.mjs`). If they don't, regenerate. Do not paper over with manual `astro build && wrangler deploy` bypass unless the owner explicitly approves the bypass after seeing the candidate image.
3. **Visual gut-check** against 2-3 canonical references (above). The image must read as the same brand as the references.
4. **Subject clipping check**: detect the non-white bounding box of the subject (any channel < 240) and verify it does NOT touch any frame edge. There must be at least 8 px white margin on all four sides. Heroes with subjects flush to any edge get visually clipped on mobile.

**Content-aware crop pattern (mandatory for ratio-mismatch resizes):** when the raw generation is 1536x1024 (gpt-image-1's only 16:9-adjacent native size) and the target is 1200x675, NEVER blind-center-crop. Instead:
  - First resize the raw image preserving aspect (`1536x1024 -> 1200x800`).
  - Find the non-white bbox of the subjects.
  - Compute the vertical crop offset to keep the subject bbox centered AND with margin on top and bottom. If `subject_height > 650`, the generation itself is too tall and must be regenerated with a smaller-subject prompt.
  - Crop to the computed offset, not 0.

If you ship a hero that fails any of these, you skipped QA. An earlier hero draft had visible grey-pink ambient backdrop haze AND right-edge clipping, both of which the QA would have caught.

## Subject Rules

Allowed subjects (broad, but must pass the screenshot test):
- **Even rotation across four subject categories** (object, animal, scene, and figure/tiny-people). No single category should exceed one third of recent heroes. Characters with personality create emotional connection, but figures and tiny people are now over-used (over half of all heroes), so they carry NO standing preference. Rotate deliberately: if the previous hero was a figure, the next one must be an object, animal, or scene.
- Landmarks and architecture (Statue of Liberty, Sphinx, Las Vegas sign, etc.)
- Brand logos and symbols (YouTube play button, LinkedIn "in", WiFi signal, etc.)
- Multi-object compositions with narrative (2-3 items that tell a micro-story together)
- Real-world objects ONLY when they have inherent visual charm (vintage typewriter, hot air balloon, treasure chest), never generic office/business objects

Subject requirements:
- Must have a distinctive, recognizable silhouette
- Must be visually interesting at 1200x675
- Must pass the "would I screenshot this?" test
- Prefer friendly, chunky proportions (think vinyl toy figurine, not photorealistic)
- For characters/figures, use a stylized toy-like aesthetic with personality (expression, pose, action)
- **Characters should be DOING something**, not just standing. Action creates visual interest.

## Prompt Construction

### Step 1: Describe the subject in detail
Write 3-5 sentences covering:
- What the object/subject is
- Key visual details (shape, parts, proportions, pose if applicable)
- Viewing angle (three-quarter is usually best for 3D objects)
- For multi-object compositions, describe spatial relationship (leaning against, crossed, side by side, etc.)

Do NOT output only a name. Always describe renderable geometry.

### Step 2: Build the prompt

Use this template:

```text
Create a minimal abstract editorial illustration. 16:9 aspect ratio.

Subject:
[Detailed visual description from Step 1]

Material:
Smooth sculptural orange material using color #EF6655. Tonal variations of this single orange: deeper orange for recessed details, grooves, and shadows, lighter orange for raised surfaces. Matte finish.

Style:
Minimalist editorial illustration. Clean geometric forms. Modern abstract design. 3D sculptural rendering.

Composition:
[Single centered object / Two objects centered together / etc.]. Pure white background. No environment. No text [unless the subject inherently contains text like a logo, then: "No text other than [specific element]"]. The entire subject must be fully visible with generous white space padding on all sides. No part of the subject should touch or extend beyond the frame edges.

Rendering:
Clean studio lighting. Soft shadows limited to the object. High contrast orange sculpture on white.
```

### Key style notes (learned from production):
- Always include "3D sculptural rendering" in Style, which produces the consistent chunky toy aesthetic
- Always include "16:9 aspect ratio" as the first line after the opening sentence
- Always specify "Matte finish", which prevents unwanted shine/gloss
- For tonal variation, use the phrase "deeper orange for [X], lighter orange for [Y]" with specific details
- The compact prompt format (periods instead of line breaks in Style/Composition/Rendering) works well for batch generation
- Always include anti-clipping language in Composition. Tall subjects (characters on pedestals, stacked compositions) frequently get clipped at the top when the raw generation is framed too tightly
- **Anti-cartoon rule (critical):** GPT defaults to animated/Pixar-style characters unless explicitly told otherwise. Always include this language in the prompt: "THIS IS NOT A CARTOON CHARACTER. This is a physical sculptural object like a resin figurine or designer toy. It should look like you could pick it up and hold it. Heavy, solid, chunky, matte. Think collectible art toy, not animated movie character." and "Product photography aesthetic, as if photographing a physical toy on a white studio backdrop." Reference real toy brands: Kidrobot, BE@RBRICK. Specify "NO facial features except two small dot eyes" for figures. The reference standard for this quality bar is `series-a-telescope.png` (a single chunky orange telescope): solid, heavy, matte, clearly a physical object you could pick up. Do NOT anchor this standard to a humanoid or robot figure; anchoring the quality bar to the agent-boss robot is part of what over-produced the little-dude motif.
- **Anti-size-drift rule:** Always include "The subject should occupy no more than 55% of the image height" and "AI models consistently place subjects TOO HIGH and TOO LARGE. Compensate by making the subject SMALLER and LOWER than you think is correct." Without these, GPT fills the frame and the subject gets clipped in the raw generation.

## Background Requirement

- Always prompt for **pure white background** (not transparent)
- Output: PNG, solid white (#FFFFFF), no gradients, no frame

**Why not transparent:** AI image generators produce semi-transparent edge pixels (alpha 1-10) that render as grey lines on white web pages.

## Post-Render QA (Mandatory, All Checks Must Pass)

**HARD GATE: No owner-blog image may be committed, uploaded, posted to Discord, or delivered in any form until ALL QA checks below have been run and passed. This is non-negotiable. "I'll skip QA because we're in a hurry" is never acceptable. Run the automated checks programmatically, then do the visual inspection. Print the results explicitly. If you generated an image and didn't print QA results, you skipped QA.**

After rendering, run ALL of these checks programmatically before saving. If any check fails, revise the prompt and re-render. Do not deliver images that fail QA.

### Regeneration-Only Correction Rule

Never use post-image background cleanup, masking, thresholding, flood fill, selection tools, or pixel replacement to make an owner-blog image pass background QA. If the generated image has an off-white backdrop, gray studio gradient, haze, unwanted floor/shadow, clipped subject, or cutout-looking edge artifact, reject it and regenerate from an improved prompt.

Allowed post-render operations are limited to format and sizing only:
- Convert to RGB PNG only when it does not change visible pixels. If the model returns transparency or alpha edge artifacts, reject and regenerate.
- Crop/resize to the required 1200x675 dimensions, as long as the crop does not create clipping or change the subject/background relationship.

The visual standard is a natively generated orange sculpture on a clean white studio background, not a subject extracted from a generated scene.

### 1. Background Purity Check (Automated)

The check must prove the **whole background** is pure white, not just corners and edges. Corners and edges can look acceptable while the center background still has gray studio gradient or shadow haze. This is a known failure mode and must fail QA.

```python
from PIL import Image
import numpy as np

def check_background(output_path):
    img = Image.open(output_path)

    # Step 1: Reject transparency instead of compositing/matting it away
    if img.mode == 'RGBA':
        alpha = np.array(img.getchannel('A'))
        if alpha.min() < 255:
            print("BACKGROUND QA FAILED: image has transparency; regenerate instead of compositing")
            return False
        img = img.convert('RGB')
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    # Step 2: Check corners and edges for pure white
    arr = np.array(img)
    h, w = arr.shape[:2]

    # Sample corners (20x20 pixel blocks)
    corners = [
        arr[0:20, 0:20],       # top-left
        arr[0:20, w-20:w],     # top-right
        arr[h-20:h, 0:20],     # bottom-left
        arr[h-20:h, w-20:w],   # bottom-right
    ]

    # Sample edge strips (full width/height, 10px deep)
    edges = [
        arr[0:10, :],          # top edge
        arr[h-10:h, :],        # bottom edge
        arr[:, 0:10],          # left edge
        arr[:, w-10:w],        # right edge
    ]

    # Check: all corner/edge pixels should be close to white (250+)
    issues = []
    for i, corner in enumerate(corners):
        min_val = corner.min()
        if min_val < 250:
            issues.append(f"Corner {i} has non-white pixels (min value: {min_val})")

    for i, edge in enumerate(edges):
        min_val = edge.min()
        if min_val < 250:
            issues.append(f"Edge {i} has non-white pixels (min value: {min_val})")

    # Step 3: Whole-background purity check.
    # Low-saturation, bright pixels are treated as background. If they are not
    # pure white, the image still has off-white studio gradient/shadow haze.
    max_channel = arr.max(axis=2).astype(float)
    min_channel = arr.min(axis=2).astype(float)
    saturation = np.where(max_channel == 0, 0, (max_channel - min_channel) / max_channel)
    background_like = (saturation < 0.08) & (min_channel > 160)
    offwhite_background = background_like & np.any(arr != 255, axis=2)
    offwhite_count = int(offwhite_background.sum())
    if offwhite_count:
        issues.append(f"Whole-background purity failed: {offwhite_count} off-white background-like pixels")

    if issues:
        print(f"BACKGROUND QA FAILED: {'; '.join(issues)}")
        return False

    # Step 4: Save as RGB PNG (no alpha channel) only if no visible-pixel
    # background correction was required.
    img.save(output_path, 'PNG')
    print(f"BACKGROUND QA PASSED: {output_path}")
    return True
```

**If background QA fails:** reject the image and regenerate. Strengthen the prompt with exact language such as: "absolute pure white #FFFFFF background, no floor plane, no horizon, no gradient, no vignette, no gray studio backdrop, no cast shadow on the background, no background removal or cutout look." Do not clean, mask, threshold, flood-fill, or replace pixels in the failed image.

### 2. Subject Clipping Check (Automated)

Detects whether the subject is cut off by any edge of the image. This catches the common failure where tall subjects (characters on pedestals, stacked compositions) get clipped at the top in the raw generation.

```python
from PIL import Image
import numpy as np

def check_subject_clipping(output_path, margin_px=15, white_threshold=245):
    """
    Check if non-white (subject) pixels touch the image edges.
    Returns True if no clipping detected, False if subject is clipped.
    """
    img = Image.open(output_path).convert('RGB')
    arr = np.array(img)
    h, w = arr.shape[:2]

    # A pixel is "subject" if any RGB channel is below white_threshold
    is_subject = arr.min(axis=2) < white_threshold

    # Check each edge strip (margin_px deep)
    edges = {
        'top': is_subject[0:margin_px, :],
        'bottom': is_subject[h-margin_px:h, :],
        'left': is_subject[:, 0:margin_px],
        'right': is_subject[:, w-margin_px:w],
    }

    clipped = []
    for name, strip in edges.items():
        subject_px = int(strip.sum())
        strip_total = strip.size
        pct = subject_px / strip_total * 100
        # Allow tiny amounts (shadow, anti-aliasing) but flag significant subject contact
        if pct > 2.0:
            clipped.append(f"{name} edge: {pct:.1f}% subject pixels (likely clipped)")

    if clipped:
        print(f"CLIPPING QA FAILED: {'; '.join(clipped)}")
        return False

    print(f"CLIPPING QA PASSED: {output_path}")
    return True
```

**If clipping QA fails:**
1. **If crop caused it:** Re-crop with the subject centered. Use content-aware centering: find the bounding box of non-white pixels and center the crop on that bounding box, ensuring at least 30px padding on all sides.
2. **If the raw generation is clipped:** Re-generate with enhanced prompt. Add: "The entire subject must be fully visible with generous white space padding on all sides. No part of the subject should touch or extend beyond the frame edges. Leave at least 10% white space margin between the subject and every edge."

### 3. Subject Quality Check (Visual Inspection)

After rendering, visually verify:
- [ ] The subject is a **character, scene, or metaphorical composition** (not a generic office object or icon)
- [ ] The subject has **personality and visual interest** (would you screenshot this?)
- [ ] The subject relates to the post's core insight or emotion (not just its literal topic)
- [ ] The subject is fully visible and not clipped by the crop
- [ ] The object looks chunky/toy-like/friendly (not flat or photorealistic)
- [ ] The subject has **action or narrative** (doing something, not just existing)
- [ ] If the image includes a laptop, phone, tablet, monitor, kiosk, or any screen-bearing device, any UI appears only on the actual visible screen area, never on the lid, bezel, chassis, or another impossible surface

### 4. Design Audit

Run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit on the rendered image. No critical issues allowed.

## Handoff to Rendering

Use `marketing/create/image/SKILL.md` to render.

Default target: `1200x675` (16:9) unless explicitly overridden.

**Mandatory post-render pipeline (never skip any step):**
1. Render from the prompt with the closest native landscape size available.
2. If needed, crop/resize only for dimensions, preserving the generated visual content.
3. Run background purity QA across corners, edges, and the whole background.
4. Run subject clipping QA.
5. Run visual inspection for cutout-looking edges, damaged subject detail, fake background removal artifacts, unwanted floor/shadow, and gradient banding.
6. Check device realism: if a screen-bearing device appears, UI must sit only on the actual visible display area.
7. If any check fails, revise the prompt and regenerate. Do not deliver until all checks pass.

This pipeline is mandatory on every owner-blog image. GPT Image can produce slightly off-white backgrounds, but the fix is regeneration with a stricter prompt, not post-image pixel cleanup.

Dimension rule:
- Pass target dimensions/aspect ratio in the generation request
- Inline content defaults to native 16:9 output
- If the active model cannot generate compliant native 16:9 output, stop and switch models or tools. Do not use a non-16:9 fallback and do not crop after generation.

## Batch Generation

When generating multiple images in one session, use a single Python script with a shared `base_prompt` string and explicit native-size request. Loop through a list of `(subject_description, output_path)` tuples. This is faster and more reliable than individual script runs.

## Post-Generation QA (Final Gate)

Every image must pass ALL checks before delivery. This is a hard gate.

- [ ] **Background purity**: Automated check passed across corners, edges, and whole-background detection
- [ ] **No grey lines** or semi-transparent edge artifacts on any edge
- [ ] **Subject is metaphorical/charming**, not a literal boring object (passes screenshot test)
- [ ] **Subject has action/narrative**, not just a static object sitting there
- [ ] The subject is fully visible and not clipped by the crop
- [ ] Background is clean white with no gradient banding
- [ ] The object looks chunky/toy-like/friendly (not flat or photorealistic)
- [ ] **Character/figure has personality** (expression, pose, context) if applicable
- [ ] Any device UI appears only on a real screen surface, not on bezels, lids, backs, or other impossible locations
- [ ] Image would look good as a blog thumbnail at small size (distinctive silhouette)
