---
name: site-d-image-generation
description: Generate site-d featured-image prompts using the owner's chosen style.
argument-hint: [object-description] or [post-content]
user-invocable: false
allowed-tools: Read, Write, Edit
version: 1.0
last_updated: 2026-03-11
---

# Sub-Skill: site-d Image Generation

Use this skill to produce the final image-generation prompt for site-d posts.

Policy: Use the teal crystal 3D style only if the owner selects it. Follow any style instructions for the specific post.

## Purpose

Create a 3D crystalline teal illustration for blog featured images. The subject should look like it is sculpted from translucent teal crystal, with light refracting through it. The subject can be any visually recognizable thing: objects, animals, figures, landmarks, logos, symbols, or multi-object compositions.

## Dependencies

- Render path: `x_System/Skills/marketing/create/image/SKILL.md`

This sub-skill creates the prompt. The `marketing/create/image` skill handles model routing and rendering.

## Brand System

- Primary teal: `#2DD4BF`
- Aesthetic: Objects sculpted from translucent teal crystal, with visible internal facets, light refraction, and caustic highlights
- Clean, premium, modern feel. Think luxury glass art or crystal awards
- The crystal treatment is applied to the subject's natural geometry, as if carved from a single block of teal gemstone

## Content Relevance (Hard Rule)

Every image MUST be clearly related to the specific blog post it illustrates. A viewer should be able to look at the image and guess what the post is about. This is non-negotiable:

- **Read the full post** before choosing a subject. Understand what it's actually about.
- The subject must connect to the post's specific topic, not just its general category.
- A generic "business" or "e-commerce" character is never acceptable. The image must be specific to THIS post.
- Test: "Could this image illustrate a completely different post?" If yes, it fails.

## Input

Two modes:

1. **Direct specification** (preferred): The owner says what object/subject to use. Skip straight to prompt construction.
2. **Auto-selection**: Given post content, choose a subject using the Creative Subject Selection process below. The subject must be clearly related to the post content while also being visually interesting. Never default to the literal, obvious object, but the metaphor must still obviously connect to the post's topic.

## Creative Subject Selection (Mandatory for Auto-Selection)

Match the site's visual identity. Every image must pass BOTH the **"would I screenshot this?"** test AND the **"does this obviously relate to the post?"** test.

### The Process

1. **Read the post.** Identify the core tension, insight, or emotional beat (not just the topic).
2. **Brainstorm 5+ metaphorical subjects.** Think: what visual would capture the *feeling* or *insight* of this post, not just the literal topic? Use these lenses:
   - **Anthropomorphic characters** doing something unexpected (a tiny astronaut reading a map, a bear in a lab coat, a fox at a chess board)
   - **Whimsical scenes** with narrative tension (a toy boat approaching a waterfall, a figure balancing on a tightrope between two buildings)
   - **Absurd juxtapositions** that make the viewer think (a whale in a fishbowl, a lighthouse in a desert, a key that's bigger than the door)
   - **Emotional metaphors** (a cracked egg revealing something unexpected inside, a ladder leading into clouds, a bridge between two cliffs with a gap)
   - **Playful characters with personality** (chunky vinyl toy figures, animals with human expressions, miniature people in oversized worlds)
3. **Pick the most visually distinctive and emotionally resonant option.** Not the cleverest. The one that would look best as a crystalline teal sculpture.

### Kill List (Never Use These)

These subjects are boring, literal, and forgettable. They fail the screenshot test:
- Clipboards, checklists, or documents
- Shields, badges, or generic security icons
- Gears, cogs, or mechanical parts
- Generic office objects (laptops, desks, monitors)
- Puzzle pieces
- Light bulbs (the "idea" cliche)
- Handshakes
- Target/bullseye icons
- Generic tools (wrench, hammer) unless part of a scene with character
- Any subject that could illustrate ANY blog post (it must be specific to THIS post's insight)

### Subject Variety Rule

Do NOT default to animal characters for every image. Vary subjects across these categories to keep the blog visually diverse:
- **Objects with narrative** (a telescope pointed at a treasure map, a key unlocking a giant lock)
- **Miniature scenes** (a tiny storefront with an "open" sign, a market stall with goods)
- **Human-like figures** (a tiny astronaut, a chef, a captain, a scientist)
- **Vehicles and machines** (a rocket, a hot air balloon, a ship)
- **Architecture and landmarks** (a lighthouse, a bridge, a tower)
- **Animals** (use sparingly, not as the default for every image)

When generating a batch, ensure no more than half the images use animal subjects.

### Good Subject Examples (by post type)

| Post About | Bad (Literal) | Good (Metaphorical/Charming) |
|------------|--------------|------------------------------|
| Paid traffic | Dollar sign | A rocket with coins as exhaust, launching upward |
| Store optimization | Shopping cart | A tiny craftsman polishing a gem on a workbench |
| Product pages | Document | A telescope pointed at a giant open book |
| Marketing strategy | Megaphone | A chess board mid-game with pieces in a bold formation |
| E-commerce growth | Bar chart | A hot air balloon with a shop basket underneath |
| Automation | Robot icon | A Rube Goldberg machine with dominoes and levers |

The pattern: **character/object + action + context** beats **static object** every time.

## Subject Rules

Allowed subjects (broad, but must pass the screenshot test):
- **Characters with personality** (animals, figures, tiny people, anthropomorphic objects) - PREFERRED. Characters create emotional connection and are inherently more interesting than static objects.
- Landmarks and architecture (Statue of Liberty, Sphinx, Las Vegas sign, etc.)
- Brand logos and symbols (YouTube play button, LinkedIn "in", WiFi signal, etc.)
- Multi-object compositions with narrative (2-3 items that tell a micro-story together)
- Real-world objects ONLY when they have inherent visual charm (vintage typewriter, hot air balloon, treasure chest) - never generic office/business objects

Subject requirements:
- Must have a distinctive, recognizable silhouette
- Must be visually interesting at 1200x675
- Must pass the "would I screenshot this?" test
- Prefer friendly, chunky proportions (think crystal figurine, not photorealistic)
- For characters/figures, use a stylized toy-like aesthetic with personality (expression, pose, action)
- **Characters should be DOING something**, not just standing. Action creates visual interest.

## Prompt Construction

### Step 1: Describe the subject in detail
Write 3-5 sentences covering:
- What the object/subject is
- Key visual details (shape, parts, proportions, pose if applicable)
- Viewing angle (three-quarter is usually best for 3D objects)
- For multi-object compositions, describe spatial relationship (leaning against, crossed, side by side, etc.)

Do NOT output only a name - always describe renderable geometry.

### Step 2: Build the prompt

Use this template:

```text
Create a minimal abstract editorial illustration. 16:9 aspect ratio.

Subject:
[Detailed visual description from Step 1]

Material:
Translucent crystalline teal material using color #2DD4BF. The object appears carved from a single block of teal crystal or gemstone. Visible internal facets and planes that catch and refract light. Deeper teal (#0D9488) in recessed areas and internal shadows. Bright caustic highlights and light refractions on edges and raised surfaces. Slightly glossy, glass-like finish with subtle transparency.

Style:
Minimalist editorial illustration. Clean geometric forms. Modern abstract design. 3D crystalline rendering. Premium glass-art aesthetic.

Composition:
[Single centered object / Two objects centered together / etc.]. Pure white background. No environment. No text [unless the subject inherently contains text like a logo - then: "No text other than [specific element]"]. The subject should be SMALL relative to the frame, occupying no more than 40-50% of the image height and 50-60% of the image width, centered with very generous white space padding on all sides. Vertical padding is especially important: leave at least 25% white space margin above and below the subject, and at least 20% on the sides. No part of the subject should touch or come anywhere near the frame edges.

Rendering:
Clean studio lighting from above-right. Visible caustic light patterns on the white surface beneath the object. Subtle light refraction through the crystal material. High contrast teal crystal on white.
```

### Key style notes:
- **Subject size is critical**: The subject must be small and well-padded within the frame. It should feel like a small precious object floating in white space, never filling the frame. Vertical breathing room matters most: there must be clear white space above and below the subject even after the 16:9 crop. If in doubt, make it shorter and more compact.
- Always include "3D crystalline rendering" in Style - this produces the consistent crystal aesthetic
- Always include "16:9 aspect ratio" as the first line after the opening sentence
- The crystal material should feel translucent, not opaque - light should appear to pass through it
- Caustic light patterns (the rainbow/colored light spots cast by crystal) on the surface beneath the object add realism
- For tonal variation, use deeper teal for shadows and brighter/lighter teal for highlights
- The compact prompt format (periods instead of line breaks in Style/Composition/Rendering) works well for batch generation
- Always include anti-clipping language in Composition - tall subjects frequently get clipped at the top when the raw generation is framed too tightly
- If the clipping QA fails, re-generate rather than trying to salvage - the subject needs to be smaller in the raw generation

## Background Requirement (Critical)

- Always prompt for **pure white background** (not transparent)
- Output: PNG, solid white (#FFFFFF), no gradients, no frame
- **The background MUST be perfectly clean pure white.** This is a hard requirement. Any off-white, grey, or gradient background is unacceptable.

**Why not transparent:** AI image generators produce semi-transparent edge pixels (alpha 1-10) that render as grey lines on white web pages.

## Post-Render QA (Mandatory - All Checks Must Pass)

After rendering, run ALL of these checks programmatically before saving. If any check fails, fix the issue (force-whiten or re-render). Do not deliver images that fail QA.

### 1. Background Purity Check + Force-Whiten (Automated - Two-Pass)

**Pass 1:** Check background purity. If it fails, force-whiten all near-white pixels and re-check.
**Pass 2:** After force-whitening, re-run the check. If it still fails, re-generate the image with an enhanced prompt.

This two-pass approach catches the common issue where AI generators produce off-white (245-254) backgrounds instead of pure white.

```python
from PIL import Image
import numpy as np

def force_whiten_background(output_path, threshold=240):
    """
    Force all near-white pixels to pure white.
    Any pixel where ALL three RGB channels are above threshold
    is considered background and set to (255, 255, 255).
    """
    img = Image.open(output_path)
    if img.mode == 'RGBA':
        white_bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white_bg, img)
    img = img.convert('RGB')
    arr = np.array(img)
    # Pixels where all channels > threshold are background
    is_bg = np.all(arr > threshold, axis=2)
    arr[is_bg] = [255, 255, 255]
    img = Image.fromarray(arr)
    img.save(output_path, 'PNG')
    print(f"FORCE-WHITENED: {output_path}")

def check_and_fix_background(output_path):
    img = Image.open(output_path)

    # Step 1: Composite RGBA onto white
    if img.mode == 'RGBA':
        white_bg = Image.new('RGBA', img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white_bg, img)
        img = img.convert('RGB')
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    # Step 2: Check corners and edges for pure white
    arr = np.array(img)
    h, w = arr.shape[:2]

    corners = [
        arr[0:20, 0:20],
        arr[0:20, w-20:w],
        arr[h-20:h, 0:20],
        arr[h-20:h, w-20:w],
    ]

    edges = [
        arr[0:10, :],
        arr[h-10:h, :],
        arr[:, 0:10],
        arr[:, w-10:w],
    ]

    issues = []
    for i, corner in enumerate(corners):
        min_val = corner.min()
        if min_val < 250:
            issues.append(f"Corner {i} has non-white pixels (min value: {min_val})")

    for i, edge in enumerate(edges):
        min_val = edge.min()
        if min_val < 250:
            issues.append(f"Edge {i} has non-white pixels (min value: {min_val})")

    if issues:
        print(f"BACKGROUND QA FAILED: {'; '.join(issues)}")
        return False

    img.save(output_path, 'PNG')
    print(f"BACKGROUND QA PASSED: {output_path}")
    return True

def background_qa_pipeline(output_path):
    """
    Two-pass background QA. Always run this, never skip.
    Pass 1: Check. If fail, force-whiten and re-check.
    Pass 2: If still fails after whitening, image must be re-generated.
    """
    if check_and_fix_background(output_path):
        return True
    # Pass 1 failed - force-whiten and retry
    force_whiten_background(output_path, threshold=240)
    if check_and_fix_background(output_path):
        return True
    # Pass 2 failed - must re-generate
    print(f"BACKGROUND QA FAILED AFTER WHITENING - must re-generate: {output_path}")
    return False
```

### 2. Subject Clipping Check (Automated)

```python
from PIL import Image
import numpy as np

def check_subject_clipping(output_path, margin_px=15, white_threshold=245):
    img = Image.open(output_path).convert('RGB')
    arr = np.array(img)
    h, w = arr.shape[:2]

    is_subject = arr.min(axis=2) < white_threshold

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
        if pct > 2.0:
            clipped.append(f"{name} edge: {pct:.1f}% subject pixels (likely clipped)")

    if clipped:
        print(f"CLIPPING QA FAILED: {'; '.join(clipped)}")
        return False

    print(f"CLIPPING QA PASSED: {output_path}")
    return True
```

### 3. Subject Quality Check (Visual Inspection)

After rendering, visually verify:
- [ ] The subject is a **character, scene, or metaphorical composition** (not a generic office object or icon)
- [ ] The subject has **personality and visual interest** (would you screenshot this?)
- [ ] The subject relates to the post's core insight or emotion (not just its literal topic)
- [ ] The subject is fully visible and not clipped by the crop
- [ ] The object looks crystalline and translucent (not opaque or flat)
- [ ] The subject has **action or narrative** (doing something, not just existing)
- [ ] Caustic light effects are visible on the surface beneath the object
- [ ] If a device or screen appears, any UI is on the actual visible display only, never on the lid, bezel, chassis, or another impossible surface

### 4. Design Audit

Run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit on the rendered image. No critical issues allowed.

## Handoff to Rendering

Use `marketing/create/image/SKILL.md` to render.

Default target: `1200x675` (16:9) unless explicitly overridden.

Dimension rule:
- Pass target dimensions/aspect ratio in the generation request
- Inline content defaults to native 16:9 output
- If the active model cannot generate compliant native 16:9 output, stop and switch models or tools. Do not use a non-16:9 fallback and do not crop after generation.

## Batch Generation

When generating multiple images in one session, use a single Python script with a shared `base_prompt` string and explicit native-size request. Loop through a list of `(subject_description, output_path)` tuples. This is faster and more reliable than individual script runs.

## Post-Generation QA (Final Gate)

Every image must pass ALL checks before delivery. This is a hard gate.

- [ ] **Background purity**: Automated check passed (all corners and edges are 250+ RGB values)
- [ ] **No grey lines** or semi-transparent edge artifacts on any edge
- [ ] **Subject is metaphorical/charming**, not a literal boring object (passes screenshot test)
- [ ] **Subject has action/narrative**, not just a static object sitting there
- [ ] The subject is fully visible and not clipped by the crop
- [ ] Background is clean white with no gradient banding
- [ ] The object looks crystalline and translucent with visible light refraction
- [ ] **Character/figure has personality** (expression, pose, context) if applicable
- [ ] Caustic light patterns visible on surface beneath object
- [ ] Any device UI appears only on the real visible screen surface
- [ ] Image would look good as a blog thumbnail at small size (distinctive silhouette)
