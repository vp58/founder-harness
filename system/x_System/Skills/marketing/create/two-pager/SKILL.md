---
name: two-pager
description: Create a two-page sales collateral piece end-to-end from a single prompt. Resolve the product brief, apply the target audience segment, write both pages, render the PDF, upload it, and update the source note.
argument-hint: [single prompt with product + audience/segment + optional target/buyer]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.6
last_updated: 2026-05-25
exportable: true
---

> **Credentials note:** Use the configured secret manager. If using macOS Keychain (service `harness-secret`), read credentials via `x_System/Scripts/get-secret.sh <name>`. Never read plaintext credential files directly. See [[Secrets Management]] for the canonical pattern.

# Sub-skill: Two-Pager

Create two-page sales collateral for any product. Two letter-size pages (or equivalent), designed to be printed front and back or delivered as a two-page PDF. The primary format for event handouts, leave-behinds, and sales follow-ups that need more depth than a one-pager.

## Default Operating Mode

Unless the user explicitly asks for a draft only, treat a two-pager request as a single-prompt end-to-end job.

## Fresh-Run Requirement (MANDATORY)

For every new two-pager project, start from a fresh execution context.

Required behavior:
1. Do not search past render folders for scripts to reuse.
2. Do not copy or run old two-pager render scripts as the starting point for a new project.
3. Do not reuse previously generated page images or PDFs for a new project.
4. Create a new run directory with a unique run id for each new project.
5. Only reuse an existing run when the user explicitly asks to iterate that exact existing two-pager.

Allowed reuse:
- Reusing the canonical skill files in `x_System/Skills/marketing/create/two-pager/` is required.
- Reusing official brand assets (logos, badges) is required.
- Reusing source facts from briefs is allowed.

Disallowed reuse:
- Any historical ad-hoc script in `/tmp`, previous work dirs, or older project folders as the execution base for a new two-pager.

## Canonical Execution Path (MANDATORY)

Render quality regressions are most often caused by ad-hoc script drift. The publish path must stay anchored to this skill.

Required behavior:
1. For publish-intent runs, use the `image` skill workflow and this skill's prompt contract.
2. Do not publish from a one-off temp script that bypasses this skill's QA flow.
3. If a run-local helper script is used, it must be created for the current run directory and must execute this skill's required checks in order.
4. Any script that marks QA pass without actual inspection evidence is invalid and must not upload.
5. For text-dense two-pagers, generation quality is `high`. Do not downgrade to `medium` or `low` for final publish runs.
6. Use the canonical runner `scripts/render_two_pager.py` as the entrypoint for publish runs.
7. Publish runs sourced from `/tmp` scripts are disallowed.

Canonical script contract:
- `scripts/render_two_pager.py` enforces preflight policy before generation.
- `scripts/preflight_policy.py` blocks publish-intent runs when `quality != high` or the source script is outside this skill tree/current run directory.
- `scripts/visual_qa.py` records OCR legibility checks and logo bounding-box checks into `qa-gate.json`.

Primary success criterion:
- A two-pager run is only successful when a live Google Drive share link is delivered to the user.
- If no Drive link is returned, the run is not complete.
- "Draft complete", "PDF generated", or "render finished" are not valid completion states for normal requests.

Auto-execution mandate:
- Do not ask for permission to render.
- Do not ask for permission to upload.
- Do not ask whether to proceed after drafting.
- Automatically generate the rendered PDF and return the Google Drive link in the same run.
- The only valid reasons to stop are hard blockers (missing credentials, repeated API failures, or missing required source inputs after retries).

Hard-fail render rule:
- This skill requires a working image generator through `x_System/Skills/marketing/create/image/SKILL.md`.
- If the image skill cannot produce the required page images after the documented credential lookup and retry path, the correct outcome is `blocked`.
- Do not substitute HTML/CSS layout, Pillow-only rendering, ReportLab composition, browser print-to-PDF, Google Docs export, or any other non-image-generator render path for a publish-intent two-pager.
- A non-image fallback render is a skill violation, not an acceptable backup plan.

Required default behavior:
1. Parse the user prompt for product, purpose, audience segment, and any buyer-specific framing.
2. Resolve missing details from local context where possible instead of asking follow-up questions.
3. Draft the two-pager content in the target note.
4. Render both pages to images, assemble the PDF, and upload it to Drive.
5. Run a post-generation QA checklist against the pages, PDF/Drive artifact, and working note. Fix any failed item before completion when possible.
6. Write the resulting PDF path, Drive link, Drive file ID, render status, QA status, and version history back into the note.
7. Only stop short of rendering or finalization if a hard blocker remains after retries, such as missing credentials, failed API generation, or missing source material.
9. If those credential lookups and retries still fail, stop and report `blocked`. Do not continue with an alternate renderer.

The user should not need to separately ask for content, rendering, upload, or note updates. One prompt should complete the whole workflow.

Completion gate (non-negotiable):
1. Do not mark the task complete until a Google Drive link exists and has been returned in the assistant response.
2. If upload fails, run the required retry path, including unrestricted retry for likely sandbox/network failures.
3. If retries still fail, report `blocked` with exact error details and artifact path, and explicitly state no Drive link was produced.
4. Never present a no-link outcome as "done", "final", or "complete".

Self-healing rerender policy (enforced via qa-gate.json):
1. When QA fails for render-quality reasons (layout overlap, text corruption, missing required visual elements, logo visibility issues), run up to **5 rerender attempts** before asking the user for intervention.
2. Each rerender attempt must change prompt/placement parameters to address detected defects. Do not repeat the same failed render settings.
3. Only escalate to the user after attempt 5 fails, and include a concise attempt log with what changed per attempt.
4. Do not stop at attempt 1 for fixable render defects.
5. **Enforcement:** Each attempt must be recorded in qa-gate.json via `qa_gate.py --action add-attempt`. The validator rejects `status: blocked` if fewer than 5 attempts are logged per failing page, and rejects identical `changes_made` between adjacent attempts. See "Rerender Attempt Tracker" section below.

## Before Writing

Resolve the product slug from `reference/registry.md`, then load:
- `reference/copilot.md` (marketing copilot directives)
- `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-brand.md` (if exists, for visual identity and color palette)
- `{reference_path}/{slug}-facts.md`
- `{reference_path}/{slug}-positioning.md`
- `{reference_path}/{slug}-{purpose}.md` (match the purpose: sales, partner, fundraising, onboarding)
- `{reference_path}/{slug}-customer-stories.md` (for proof points)

If the user specifies an audience segment (e.g., "healthcare", "financial services"), find the matching segment row in the brief's audience table. That row controls which pain points lead, which proof points appear, and which value props are emphasized.

## Page Structure

Two pages. Front page sells the problem and solution. Back page proves it and drives action.

### Page 1 (Front)

```
+--------------------------------------------------+
|  [LOGO]                          [ACCENT SHAPE]  |
|                                                  |
|  [HEADLINE: 6-10 words from brief hook]          |
|  [Subhead: 12-20 words expanding the hook]       |
|                                                  |
+--------------------------------------------------+
|  [Section intro: platform label + 1-line desc]   |
+--------------------------------------------------+
|                                                  |
|  CAPABILITY CARD GRID (2x2)                      |
|                                                  |
|  +---------------------+  +---------------------+|
|  | [Accent line color]  |  | [Accent line color]  ||
|  | TITLE (bold)        |  | TITLE (bold)        ||
|  | (Category)          |  | (Category)          ||
|  | [B&W photo cutout]  |  | [B&W photo cutout]  ||
|  | 2-sentence desc     |  | 2-sentence desc     ||
|  +---------------------+  +---------------------+|
|  +---------------------+  +---------------------+|
|  | [Accent line color]  |  | [Accent line color]  ||
|  | TITLE (bold)        |  | TITLE (bold)        ||
|  | (Category)          |  | (Category)          ||
|  | [B&W photo cutout]  |  | [B&W photo cutout]  ||
|  | 2-sentence desc     |  | 2-sentence desc     ||
|  +---------------------+  +---------------------+|
|                                                  |
+--------------------------------------------------+
```

The 2x2 card grid is the defining visual of page 1. Each card shows one platform capability with a contextual B&W photo cutout, a bold title, category label, and 2-sentence description. Cards use different brand color accent lines at the top for visual distinction. This layout is inspired by enterprise event handouts (PwC, McKinsey) and gives each capability equal visual weight.

When the product has 3 capabilities (e.g., Docs, Ops, plus a third), add a 4th card for integrations, ecosystem, or a cross-cutting capability. If only 2 capabilities, use a 1x2 layout instead.

For YourCompany two-pagers: when the integrations card appears, use the canonical phrase from `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md` and follow any vendor-naming rules documented there.

The problem block from the brief's pain points is absorbed into the headline/subhead zone (the headline names the pain, the subhead promises the solution) rather than being a separate zone. This is a density trade-off: the card grid needs the space, and the problem is better stated as a hook than as a bullet list on a handout.

### Page 2 (Back)

```
+--------------------------------------------------+
|  [LOGO]  Proven in [Industry]                    |
+--------------------------------------------------+
|                                                  |
|  PROOF CARDS (side-by-side)                      |
|  +--------------------+  +--------------------+  |
|  | [Customer logo]    |  | [Customer logo]    |  |
|  | Company (Industry) |  | Company (Industry) |  |
|  | LARGE METRIC       |  | LARGE METRIC       |  |
|  | Context / quote    |  | Context / quote    |  |
|  +--------------------+  +--------------------+  |
|                                                  |
+--------------------------------------------------+
|  DIFFERENTIATORS  |  ICON METRIC GRID (2x2)      |
|  • Label: desc    |  [icon] [icon]               |
|  • Label: desc    |  NUM    NUM                  |
|                   |  label  label                |
|                   |  [icon] [icon]               |
|                   |  NUM    NUM                  |
|                   |  label  label                |
+--------------------------------------------------+
|  [YourCompany LOGO]  [SOC2 badge] [HIPAA badge] [ISO]     |
+--------------------------------------------------+
```

The two proof cards are reserved for two distinct customer case studies. Do not use one of the proof cards for platform self-proof, house stats, generic trust messaging, or a repeated metrics block. Platform-wide trust signals, like customer count, integrations, certifications, and ratings, belong in the metrics zone.

## Arc Mapping

How the narrative arc sections from the content brief map to two-pager zones:

| Brief arc section | Two-pager zone | Density |
|-------------------|---------------|---------|
| hook | Page 1: headline + subhead | 6-10 word headline, 12-20 word subhead |
| problem | Page 1: headline/subhead (absorbed) | Pain named in headline, solution promised in subhead |
| solution | Page 1: 2x2 capability card grid | 4 cards, each with title + category + 2-sentence desc + photo |
| proof | Page 2: proof cards (side-by-side) | 2 customer stories in cards, metric + quote each. No platform self-proof card. |
| differentiator | Page 2: differentiator bullets | 2 bullets, 15-20 words each |
| cta | Page 2: CTA footer | 1 action line + URL + badges |

The problem section is absorbed into the headline/subhead on page 1 (the hook names the pain). The solution section expands into a 2x2 card grid that gives each capability equal visual weight with a contextual photo. This card-grid layout is inspired by enterprise event handouts and is the defining visual pattern of the document.

## Density Rules

| Zone | Word budget |
|------|------------|
| Page 1 total | 150-200 words |
| Page 2 total | 180-250 words |
| Full document | 330-450 words |
| Headline | 6-10 words |
| Subhead | 12-20 words |
| Pain point | 8-12 words |
| Product bullet | 10-15 words after bold label |
| Customer story | 30-50 words each |
| Differentiator bullet | 15-20 words |
| Metric stat | Number + 3-5 word label |
| CTA line | 8-12 words |

A two-pager is not a compressed blog post. Every word earns its place.

## Visual Rules

- Portrait orientation (8.5" x 11" or A4)
- Brand colors from `{reference_path}/{slug}-brand.md` (if exists) or `{reference_path}/{slug}-facts.md`
- **Card-grid layout** on page 1: 2x2 grid of capability cards, each with a B&W photo cutout, bold title, category label, and 2-sentence description. Different brand color accent lines at the top of each card.
- **Proof cards** on page 2: side-by-side customer story cards with pastel background tints
- Geometric accent shape in header area (brand-colored chevron, triangle, or angular motif)
- Section intro strip between header and card grid (platform label + 1-line description)
- Metrics displayed as large numbers with small labels (e.g., **[N]+** customers)
- Customer logos if available, otherwise company names in bold
- Compliance badges (SOC 2, HIPAA, etc.) as small icons in CTA footer
- No decorative elements that compete with content

## Cut Priority

When space is tight, cut in this order (first = cut first):

1. Reduce proof from 3 to 2 customer stories
2. Drop differentiator section (fold one key differentiator into the solution block)
3. Compress problem from 4 to 2 pain points
4. Remove platform visual zone from Page 1
5. Shorten subhead to under 12 words

## Emphasis Priority

What gets promoted in a two-pager vs. other formats:

1. **Proof is king.** Two-pagers are leave-behinds. The reader already heard the pitch. They need proof to justify the decision internally. Page 2's proof section is the most important zone.
2. **Metrics sidebar.** Hard numbers scan instantly. The metrics sidebar should be visible at a glance from arm's length.
3. **Problem specificity.** Generic pain points waste precious space. Use segment-specific language from the brief's audience table.

## Proof Card Rule

Page 2 proof cards must show two real customer examples whenever possible.

Required behavior:
1. Use two distinct customer stories in the top proof zone
2. Prefer customer stories from the same industry, or the closest adjacent use case
3. Keep platform-level trust signals, like customer count, integrations, certifications, ratings, and generic adoption, in the metrics zone
4. Do not repeat the same stat in both a proof card and the metrics zone

If only one strong customer story exists, use a second named customer, adjacent-industry case study, or another concrete named use case. Do not fill the second proof card with generic platform proof.

## Customer Logos in Proof Cards

When including customer stories on page 2, fetch the actual company logo and include it in the proof card. This adds credibility and visual recognition.

This is mandatory whenever a real customer proof card is used. Do not silently omit logos to move faster or simplify the render. If a logo cannot be found after the required sourcing steps, explicitly note that limitation and only then fall back to company name in bold text.

**Logo sourcing (in priority order):**
Use the Clearbit API skill (`x_System/Skills/utilities/api/clearbit-api/SKILL.md`) for step 2.
1. Check if the company has a logo file in `Efforts/YourCompany/Marketing/Brand/logos/` (pre-downloaded)
2. Use Clearbit Company Enrichment API: call with the company domain, then download the `logo` field URL (hosted on `brandbadge.clearbit.com`, requires API key)
3. Search the web for `{company name} logo transparent PNG` and download
4. If no logo available, fall back to company name in bold text only

**Logo handling in prompts:**
- When generating through the `image` skill using text-only prompting, describe the logo in the prompt: "Include the {Company} logo (describe: {color scheme, shape, recognizable elements}) in the top-left of the proof card."
- When the `image` skill supports reference-image inputs, pass the logo image as an input alongside the text prompt. This produces much better results.
- Logo size: small, ~40-60px height equivalent within the proof card. It anchors the card but doesn't dominate.

**Reference-image generation for logos:**
To include an actual logo image, use the `image` skill's supported reference-image pattern:
```python
# Pass the logo image alongside the page prompt when the image skill supports it
prompt = page_prompt + f"\nREFERENCE IMAGE: This is the {company} logo. Include it in the {company} proof card."
image_skill_input = {
    "prompt": prompt,
    "reference_images": [logo_path],
}
```

Execution rule:
- Do not mark the document complete if proof-card logos were required but skipped
- Either include the logos, or explicitly tell the user the logo step is blocked and why
- Never downgrade a required step without stating the downgrade before generation

## Owned Brand Logos

For the product's own brand logo, do not rely on generated approximations when an official asset exists locally.

Required behavior:
- If an official local logo asset exists, do not generate the logo.
- After page generation, composite the real transparent PNG logo directly onto the page.
- Place it in the top-right corner on every page at a consistent margin.
- For YourCompany:
  - **Standard**: `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png`
  - **Dark BG**: `Efforts/YourCompany/Marketing/Brand/logos/white/logo-white.png`
- Never use icon-only substitutes for the primary product logo.
- Never allow model-generated product wordmarks (for example, "company.example", "yourcompany", or lookalike marks) to remain in final output.
- Never draw any cleanup patch, cover shape, mask, rectangle, or colored fill behind or around the logo.
- QA gate: after compositing, verify there is no visible box, seam, or backdrop around the logo.
- Do not mark the document complete if the product's own logo was generated instead of composited when a real asset was available

This rule is stricter than customer proof-card logos. Customer logos may be used as image-skill reference inputs. The product's own master brand logo should be composited directly from the official asset whenever possible.

## Audience Segment Application

When a segment is specified (e.g., "healthcare", "e-commerce"):

1. Find the segment's row in the brief's audience adjustment table
2. **Problem block:** Use the segment's "Lead with" pain points
3. **Proof section:** Use the segment's recommended customer stories and proof points
4. **Value props:** Emphasize the segment's recommended value proposition numbers
5. **Language:** Mirror the segment's terminology (e.g., "patient safety" not "risk management" for healthcare)

If no segment is specified, use the brief's default/general framing.

## Voice Checklist

Before finalizing, verify:
- [ ] Headline is 6-10 words, declarative, not a question
- [ ] No em dashes (---) anywhere. Zero exceptions.
- [ ] Problem points use segment-specific language (not generic)
- [ ] Every customer story has a quantified metric
- [ ] Metrics sidebar has 3-4 hard numbers
- [ ] CTA is a single clear action (not multiple options)
- [ ] Total word count is under 450
- [ ] Content traces back to the brief (nothing invented)
- [ ] Use "customers", not "paying customers", in customer-count metrics unless the user explicitly asks for billing language

## Wording Guardrails

- Prefer customer-facing language in collateral
- Use `customers`, not `paying customers`, for top-line customer metrics unless the user explicitly requests financial qualification
- Do not introduce unnecessary billing qualifiers into marketing stats

## Rendering

Two-pagers are rendered as portrait page images generated through the `image` skill and assembled into a PDF. Each page is a single `image` skill render producing a complete, design-agency-quality page image. The prompt is the design tool. No Pillow-based text rendering.

Non-negotiable workflow rule: follow all sections marked "MANDATORY", "Required behavior", and explicit format requirements exactly. Do not silently simplify, skip, or substitute a required step. If a required step cannot be completed, stop treating the render as complete, exhaust the documented retry/fallback path, then return a blocked status with exact failure details.

Allowed post-processing (exhaustive list, nothing else is permitted):
1. Compositing the real brand logo asset after generation (alpha composite only, no background fills or patches). The logo PNG must be pre-cleaned: zero out any semi-transparent fringe pixels (alpha < 10) before compositing to prevent visible box artifacts on textured backgrounds.
2. PDF assembly from finished page PNGs

That is it. Two operations. No upscaling, no resizing, no cropping, no background corrections, no boxes, no patches, no fills, no masks, no margin shifts, no text overlays, no watermarks, no badge compositing, no cleanup of any kind. The image comes out of the generator and goes into the PDF with only the logo added on top. If a generated page has a defect, the fix is regeneration with a better prompt, not post-production editing. This is an architectural constraint, not a per-case judgment call.

Generation size note: gpt-image-2 generates portrait pages at 1536x2048 natively (the largest portrait size within its pixel budget). This is the final page size. The PDF is assembled at this resolution. If higher DPI is needed in the future, the generation model must support it natively.

Not allowed as a substitute for generation:
- Pillow-based manual text layout or rebuilding the page outside the intended render flow
- Any post-production edit beyond the three operations listed above

### Generation Size and Aspect Ratio Handling (MANDATORY)

GPT Image 1.5 generates portrait images at `1024x1536` (2:3 ratio). The two-pager target is `2550x3300` (~3:4 ratio). These ratios differ, so a crop is required. The crop must use **scale-to-fill** (same approach as the pitch-deck skill's `x_System/Skills/marketing/create/pitch-deck/scripts/render_engine.py`), NOT the naive center-crop from the image skill's basic `crop_and_resize`.

**Scale-to-fill algorithm:**
1. Scale the source image UP so it completely fills the target dimensions (no letterboxing).
2. Center-crop the excess from the overflowing axis.

For two-pagers: `1024x1536` → scale by `2.49x` → `2550x3825` → center-crop `262px` from top and bottom to reach `2550x3300`.

This means ~262px is cropped from the top of the scaled image (~105px in the original 1536 coordinate space, or ~6.8% of the generated image height). The MARGIN_RULE prompt prefix (below) ensures content starts far enough down to survive this crop.

**Reference implementation (use this, not the image skill's basic version):**

```python
def crop_and_resize_twopager(raw_bytes, target_w=2550, target_h=3300):
    """Scale-to-fill crop for two-pager pages.

    For pages generated at 1024x1536 targeting 2550x3300:
    scales to 2550x3825, then crops ~262px from top and bottom.
    MARGIN_RULE guarantees content starts 20%+ from the top,
    so the ~7% top crop is safe.
    """
    from PIL import Image
    from io import BytesIO

    img = Image.open(BytesIO(raw_bytes)).convert('RGBA')
    src_w, src_h = img.size

    # Scale to fill: image covers full canvas, excess gets center-cropped
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    img_scaled = img.resize((new_w, new_h), Image.LANCZOS)

    # Center-crop to exact target dimensions
    x_offset = (new_w - target_w) // 2
    y_offset = (new_h - target_h) // 2
    img_cropped = img_scaled.crop((x_offset, y_offset, x_offset + target_w, y_offset + target_h))

    return img_cropped
```

**Do NOT use the image skill's basic `crop_and_resize` for two-pagers.** That function crops the raw source before scaling, which removes a larger percentage of content. The scale-to-fill approach scales first, then crops a smaller absolute amount.

### MARGIN_RULE Prompt Prefix (MANDATORY)

Every two-pager page prompt MUST be prefixed with this margin safety rule, adapted from the pitch-deck skill. This ensures content survives the scale-to-fill crop.

```
MARGIN RULE (CRITICAL, read before generating):
TOP BREATHING ROOM: The top of the page has deliberate, generous empty background
space. No headline, text, or visual element appears in the top 15% of the page.
Think of it as a matte border, content floats beneath a clear band of background
color. The headline begins approximately one-fifth of the way DOWN from the top
edge, never at or near the top. AI image models consistently place text TOO HIGH.
Compensate by placing content LOWER than you think is correct.
BOTTOM SAFE ZONE: Keep all content above the bottom 8% of the page.
SIDE MARGINS: Keep all content at least 8% from the left and right edges.
```

NOTE: Do NOT include any "reserve corner for logo" or "keep area empty for compositing" language in prompts. These instructions cause image models to render placeholder boxes, dashed rectangles, or visual artifacts. The logo is composited post-generation and does not need space reserved in the prompt.

This prefix is non-negotiable. Omitting it causes top-margin violations that the crop then makes worse.

### Two-Pager QA Gate: Top Margin Check (MANDATORY)

After generation and before logo compositing, validate each page:

1. **Top margin check**: Sample the top 10% band (330px of the 3300px page). Convert to grayscale. Compute the content mask (pixels that differ from the background by more than 30 units). If more than 5% of pixels in this band contain content, the page **fails**, content is too close to the top and was likely clipped by the crop.
2. **Bottom margin check**: Sample the bottom 6% band. Same content-mask test. If more than 10% of pixels contain content, flag as a warning.
3. **Failed pages must be regenerated** with a stronger margin instruction (add "PLACE THE HEADLINE AT LEAST 22% DOWN FROM THE TOP EDGE" to the prompt).

Implementation contract (mandatory):
- Two-pager rendering must follow this skill spec exactly. Do not improvise a separate ad-hoc renderer that bypasses required QA gates.
- Use the `image` skill as the rendering abstraction and its model daisy-chain rules. Do not hardcode a single provider in a way that bypasses the configured model order.
- If writing helper scripts, treat them as execution wrappers around this skill, not alternate logic. They must still enforce all required sections in this file.
- For new two-pager projects, helper scripts must be authored for the current run context. Do not bootstrap from old ad-hoc render scripts.
- Publish-intent helper scripts must use high-quality image generation settings for text-heavy layouts and must not force lower quality modes.
- Never mark completion based only on a script exit status. Completion still depends on passing QA and returning a Drive link.

### Dependencies

**Visual & Rendering:**
- `x_System/Skills/marketing/create/image/SKILL.md`: required rendering path, prompt handling, and model daisy chain. NOTE: Do NOT use the image skill's basic `crop_and_resize` for two-pagers. Use `crop_and_resize_twopager` (scale-to-fill) defined in the "Generation Size" section above.
- `x_System/Skills/comms/SKILL.md`: voice pointer
- `x_System/Skills/marketing/create/two-pager/reference/style-presets.md`: visual DNA presets
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md`: Drive upload patterns
- Pillow (installed): PDF assembly + crop_and_resize safety net only
- requests (installed): supporting HTTP calls if needed by the image skill workflow
- gws CLI (Google Workspace CLI): Google Drive upload

**Content & Research:**
- `{reference_path}/{slug}-{purpose}.md`: content briefs (resolve reference_path from registry)
- `x_System/Skills/comms/person-research/SKILL.md`: target company/person research
- `x_System/Skills/utilities/api/gmail-api/SKILL.md`: email history search
- Attio MCP tools: CRM records and call recordings
- `x_System/Skills/utilities/api/hubspot/SKILL.md`: HubSpot CRM records, call objects, and recording review transcripts
- `x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py`: Google Meet "Meet Recordings" Drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`) recordings + "Notes by Gemini" Docs. See `utilities/call-recordings` Phase F; canonical source list: `utilities/call-recordings/CALL_SOURCES.md`.
- `x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py`: Wispr Flow background meeting notes and transcripts (plus `wispr-flow` MCP).

### Rendering Workflow

```
1. CONTENT    -> Write content per the content sections above (or receive from user)
2. THEME      -> Load product theme or style preset, assemble identity block
3. OUTLINE    -> Build outline.json with per-page specs + identity block
4. REVIEW     -> Present layout plan showing page zones (visibility only, non-blocking)
5. GENERATE   -> One image-skill render per page (2 calls total)
                  MANDATORY: Prepend MARGIN_RULE to every page prompt.
                  MANDATORY: Use crop_and_resize_twopager (scale-to-fill), NOT the
                  image skill's basic crop_and_resize. See "Generation Size" section.
6. MARGIN QA  -> Run top-margin QA check on each page BEFORE logo compositing.
                  See "Two-Pager QA Gate" section. Regenerate failures.
7. COMPOSITE  -> Composite real logo assets onto pages (top-right corner)
8. ASSEMBLE   -> Combine 2 PNGs into PDF, upload to Drive
9. TEXT REVIEW -> Check text accuracy, auto-retry flagged pages
10. QA REVIEW -> Run the final quality checklist, fix blockers, record pass/fail
11. ITERATE   -> Per-page regeneration on request, publish as a new version
```

Execution rule: steps 1 through 10 are the default one-pass flow for a normal user request. Do not stop after the draft, outline, review, render, or text review unless the user explicitly asks for a draft-only pass or a blocker prevents completion. This flow is automatic and does not require any user confirmation checkpoint before rendering or Drive upload.

### Workflow State Machine (enforced via qa-gate.json)

Each two-pager progresses through these states in order. The qa-gate.json file tracks the current state and full history. The `qa_gate.py` validator enforces legal transitions and blocks upload unless QA is complete.

```
generated -> assembled -> text_reviewed -> qa_reviewed -> uploaded -> complete
                                              |
                                              v (rerender)
                                          generated
```

Transition rules:
- `generated -> assembled`: Allowed after PDF is assembled
- `assembled -> text_reviewed`: Allowed after text review is performed
- `text_reviewed -> qa_reviewed`: Allowed after full visual QA inspection passes or pages are blocked after 5 attempts
- `qa_reviewed -> uploaded`: Allowed ONLY if qa-gate.json status is "pass"
- `qa_reviewed -> generated`: Allowed for rerender (page goes back through the loop)
- `uploaded -> complete`: Allowed after Drive link is confirmed

**Blocked transitions (enforced by validator):**
- `generated -> uploaded`: BLOCKED (must pass through text_reviewed and qa_reviewed)
- `generated -> complete`: BLOCKED
- `assembled -> complete`: BLOCKED
- `text_reviewed -> uploaded`: BLOCKED (must pass through qa_reviewed)
- `text_reviewed -> complete`: BLOCKED

**Gate script:** `x_System/Skills/marketing/create/two-pager/scripts/qa_gate.py`

Initialize at the start of generation:
```bash
python3 qa_gate.py --work-dir {work_dir} --action init
```

Transition states as you progress:
```bash
python3 qa_gate.py --work-dir {work_dir} --action transition --state assembled
python3 qa_gate.py --work-dir {work_dir} --action transition --state text_reviewed
python3 qa_gate.py --work-dir {work_dir} --action transition --state qa_reviewed
```

Validate before upload:
```bash
python3 qa_gate.py --work-dir {work_dir} --action validate
# Exit code 0 = GATE_PASS, exit code 1 = GATE_FAIL_BLOCKED with reasons
```

### Step R1: THEME

Load the visual identity for the two-pager.

```
IF product identified:
  IF themes/{slug}/SKILL.md exists:
    Load that theme
    Use its identity_block_values
    Apply its page-specific enrichment blocks
  ELSE:
    Load reference/style-presets.md
    Use default preset (clean-editorial)
ELSE:
  Load reference/style-presets.md
  Use user-specified preset or default (clean-editorial)
```

### Step R2: OUTLINE

Assemble the Document Identity Block from the theme or preset, then generate `outline.json`.

**Document Identity Block Template:**

```
DOCUMENT VISUAL IDENTITY (apply consistently to this page):

Art direction: {art_direction}

Color palette: Background {bg}, headline text {primary}, body text {body}, accent
elements {accent}. {palette_notes}

Typography style: {typography_direction}

Layout: {layout_grammar}

Recurring visual motifs: {motifs}

Logo: {logo}

Hard constraints: {constraints}

Technical: Portrait orientation, 3:4 aspect ratio. US Letter size (8.5 x 11 inches).
This is a printed enterprise document page, not a presentation slide. The design should
look like it was produced by a top-tier design agency for a Fortune 500 company. Clean,
premium, information-rich but never cluttered. Think McKinsey solution brief meets Apple
product sheet. Dribbble-quality. Visually stunning and expensive-looking.
```

**Outline schema:**

```json
{
  "title": "Two-Pager Title",
  "slug": "two-pager-slug",
  "product": "your-product",
  "purpose": "sales",
  "target": "Healthcare CIOs",
  "style": {
    "preset": "clean-editorial",
    "palette": { "primary": "#1F2937", "bg": "#FFFFFF", "body": "#374151", "accent": "#2F6FED" },
    "art_direction": "...",
    "typography_direction": "...",
    "layout_grammar": "...",
    "motifs": "...",
    "logo": "...",
    "constraints": "..."
  },
  "identity_block": "[Pre-assembled document identity block text]",
  "imagery_pool": ["Audience-specific imagery idea 1", "..."],
  "pages": [
    {
      "number": 1,
      "role": "front",
      "headline": "Headline text",
      "subhead": "Subhead text",
      "section_intro": {
        "label": "Platform Label",
        "description": "One-line description of the platform."
      },
      "zones": [
        {
          "type": "card_grid",
          "cards": [
            {
              "title": "Capability 1",
              "category": "(Category)",
              "accent_color": "#2F6FED",
              "image_notes": "B&W cutout of...",
              "description": "Two sentences describing this capability."
            },
            {
              "title": "Capability 2",
              "category": "(Category)",
              "accent_color": "#16A34A",
              "image_notes": "B&W cutout of...",
              "description": "Two sentences describing this capability."
            },
            {
              "title": "Capability 3",
              "category": "(Category)",
              "accent_color": "#7C3AED",
              "image_notes": "B&W cutout of...",
              "description": "Two sentences describing this capability."
            },
            {
              "title": "Capability 4",
              "category": "(Category)",
              "accent_color": "#F59E0B",
              "image_notes": "B&W cutout of...",
              "description": "Two sentences describing this capability."
            }
          ]
        }
      ],
      "visual_notes": "Geometric accent shape in header area...",
      "status": "pending"
    },
    {
      "number": 2,
      "role": "back",
      "headline": "Optional page 2 headline",
      "zones": [
        {
          "type": "proof",
          "items": [
            {"company": "Acme Corp", "industry": "Healthcare", "metric": "73% fewer errors", "quote": "..."}
          ]
        },
        {
          "type": "metrics",
          "items": [
            {"value": "[N]+", "label": "Customers"},
            {"value": "[N]", "label": "Years"},
            {"value": "99.9%", "label": "Uptime"}
          ]
        },
        {
          "type": "differentiators",
          "items": [
            {"label": "Diff 1", "body": "Description"},
            {"label": "Diff 2", "body": "Description"}
          ]
        }
      ],
      "cta": {"text": "Get Started Today", "url": "company.example", "badges": ["SOC 2", "HIPAA"]},
      "visual_notes": "Small B&W cutout of quality inspector...",
      "status": "pending"
    }
  ],
  "drive_file_id": null,
  "previous_versions": []
}
```

**Imagery personalization:** Before outlining, brainstorm 4-6 specific visual imagery ideas personalized to the target audience (fewer than a deck since there are only 2 pages). Use the same personalization hierarchy as pitch-deck:
1. Company-unique (their HQ, product, campus)
2. Person/role-unique (recipient's exact work context)
3. Use-case-specific (the exact workflow being discussed)
4. Industry-specific (recognizable scene)
5. Generic professional (AVOID)

### Step R3: REVIEW

Present the outline as a layout summary showing both pages:

```
## Page 1 (Front)
**Headline:** {headline}
**Subhead:** {subhead}
**Section intro:** {platform label} | {one-line description}
**Card Grid (2x2):**
- Card 1: {title} ({category}) | {accent color} | {image} | {desc}
- Card 2: {title} ({category}) | {accent color} | {image} | {desc}
- Card 3: {title} ({category}) | {accent color} | {image} | {desc}
- Card 4: {title} ({category}) | {accent color} | {image} | {desc}
**Visual:** {header accent shape}

## Page 2 (Back)
**Section title:** {e.g., "Proven in Healthcare"}
**Proof cards:** {story 1} | {story 2}
**Differentiators:** {2 bullets} | **Metrics:** {4 stats}
**CTA:** {action + url + badges}

**Theme:** {theme name}
**Palette:** {bg} / {primary} / {accent}
```

Present the layout plan, then generate immediately without waiting for additional user input.

This review step is for operator visibility only. In the default flow, continue straight into generation.

### Step R4: GENERATE

Run one `image` skill render per page.

Single-page integrity rule (mandatory):
- Each render call must produce exactly one page image for one page role (`front` or `back`).
- The page-1 prompt must explicitly forbid any page-2/back content, spread previews, or multi-page composites.
- The page-2 prompt must explicitly forbid any page-1/front content, spread previews, or multi-page composites.
- If a generated page visually includes both pages or duplicated page zones, mark the page `flagged` and rerender that page.

**Page prompt templates:**

#### Front Page (Page 1)

```
{MARGIN_RULE}

PAGE: Front page (page 1 of 2) of a printed enterprise two-pager document. This is a
product/capability overview handout with a card-grid layout.

COMPOSITION: This page has THREE clear zones stacked vertically: (1) a bold header with
headline and geometric accent, (2) a thin section intro strip, and (3) a 2x2 CARD GRID
showing four capabilities. The card grid is the defining visual of this page. Inspired by
PwC/McKinsey enterprise event handouts.

LAYOUT (top to bottom):
- HEADER (top 18-22%): Large bold headline with generous top margin. Subhead/tagline
  in lighter weight. A geometric accent shape (chevron, triangle, or angular motif)
  in the brand accent color.
- SECTION INTRO (thin strip, ~5%): Thin accent-colored horizontal line. Platform label in
  bold below. One-line description in body text below that.
- CARD GRID (bottom 65-70%): A 2x2 grid of four equal capability cards. Each card has:
  a colored accent line at the top (different brand color per card), bold title text,
  category label in parentheses, a small B&W photo cutout (15-20% of card area), and a
  2-sentence description. Cards have subtle borders or light background fills.

HEADLINE TEXT (render exactly, large and prominent):
"{headline}"

SUBHEAD TEXT (render exactly, smaller, in subtitle color):
"{subhead}"

SECTION INTRO:
Label: "{section_label}"
Description: "{section_description}"

CAPABILITY CARDS (render as a 2x2 grid, each card with accent line, title, category, photo, description):
{formatted_card_grid}

Render all text with perfect spelling and clarity. Every word must match exactly.

{visual_notes}
```

#### Back Page (Page 2)

```
{MARGIN_RULE}

PAGE: Back page (page 2 of 2) of a printed enterprise two-pager document.

COMPOSITION: This page delivers proof, supporting metrics, and call-to-action.
Information-rich but scannable. Clear visual hierarchy.

LAYOUT (top to bottom):
- HEADER (top 16-18%): Section headline with generous top margin
  (e.g., "Proven in [Industry]").
- PROOF ZONE (next 35-40%): {proof_items_count} customer stories in side-by-side cards with
  pastel tint backgrounds. Each card: customer LOGO (actual company logo, fetched from web),
  company name (bold), industry tag, quantified metric (large, accent color), context, optional quote.
- METRICS ZONE (next 25-30%): 2x2 icon grid OR alternating rows with icons. Each metric has:
  a simple flat icon (shield, clock, nodes, certificate style) in a pastel circle, a large bold
  number, and a small label. Icons are generated as part of the page image.
- CTA FOOTER (bottom 6-8%): Thin accent-color separator line. Compact action text centered.
  Smaller URL in accent color. Compliance badges in small gray text. This footer should
  be visually smaller than the proof and metrics zones.

PROOF STORIES (render each as a card with company logo):
{formatted_proof_items}

KEY METRICS WITH ICONS (render each with a simple flat icon, large number, small label):
{formatted_metrics}

CTA (render centered at bottom):
Action: "{cta_text}"
Badges: {cta_badges} (render as small icon-style badges, not large text)

Render all text with perfect spelling and absolute accuracy. Every number, name, and
word must match exactly.

{visual_notes}
```

### Prompt Assembly

```python
def format_zone_items(zone):
    """Convert zone content into page prompt text."""
    zone_type = zone["type"]

    if zone_type == "card_grid":
        cards = zone.get("cards", [])
        blocks = []
        positions = ["top-left", "top-right", "bottom-left", "bottom-right"]
        for i, card in enumerate(cards):
            pos = positions[i] if i < len(positions) else f"card-{i+1}"
            block = f'CARD ({pos}):\n'
            block += f'  Title: "{card["title"]}"\n'
            block += f'  Category: {card.get("category", "")}\n'
            block += f'  Accent line color: {card.get("accent_color", "#2F6FED")}\n'
            block += f'  Image: {card.get("image_notes", "B&W photo cutout relevant to this capability")}\n'
            block += f'  Description: "{card["description"]}"'
            blocks.append(block)
        return "\n\n".join(blocks) + "\n\n(Render as a 2x2 grid of equal cards. Each card has a colored accent line at top, bold title, category label, small B&W photo cutout, and 2-sentence description.)"

    elif zone_type == "proof":
        items = zone.get("items", [])
        blocks = []
        for item in items:
            block = f'  Company: {item["company"]} ({item.get("industry", "")})\n  Metric: {item["metric"]}'
            if item.get("quote"):
                block += f'\n  Quote: "{item["quote"]}"'
            blocks.append(block)
        return "\n\n".join(blocks) + f"\n\n(Render each story as a distinct visual block. Metric should be large and prominent in accent color.)"

    elif zone_type == "metrics":
        items = zone.get("items", [])
        lines = [f'  {item["value"]} | {item["label"]}' for item in items]
        return "\n".join(lines) + "\n\n(Render each as a large bold number with a small label beneath.)"

    elif zone_type == "differentiators":
        items = zone.get("items", [])
        lines = [f'  {item["label"]}: {item["body"]}' for item in items]
        return "\n".join(lines) + "\n\n(Render as bullets with bold labels and accent-colored markers.)"

    return ""


def build_page_prompt(page, identity_block):
    """Assemble the full page prompt for a page render."""
    role = page.get("role", "front")

    if role == "front":
        template = FRONT_PAGE_TEMPLATE
    else:
        template = BACK_PAGE_TEMPLATE

    # Format zone contents
    zone_texts = {}
    for zone in page.get("zones", []):
        zone_texts[zone["type"]] = format_zone_items(zone)

    # Build the formatted prompt
    formatted = template.format(
        headline=page.get("headline", ""),
        subhead=page.get("subhead", ""),
        formatted_problem_items=zone_texts.get("problem", ""),
        problem_items_count=len(next((z["items"] for z in page.get("zones", []) if z["type"] == "problem"), [])),
        solution_overview=next((z.get("overview", "") for z in page.get("zones", []) if z["type"] == "solution"), ""),
        formatted_solution_items=zone_texts.get("solution", ""),
        solution_items_count=len(next((z.get("items", []) for z in page.get("zones", []) if z["type"] == "solution"), [])),
        formatted_proof_items=zone_texts.get("proof", ""),
        proof_items_count=len(next((z.get("items", []) for z in page.get("zones", []) if z["type"] == "proof"), [])),
        formatted_diff_items=zone_texts.get("differentiators", ""),
        diff_items_count=len(next((z.get("items", []) for z in page.get("zones", []) if z["type"] == "differentiators"), [])),
        formatted_metrics=zone_texts.get("metrics", ""),
        metrics_count=len(next((z.get("items", []) for z in page.get("zones", []) if z["type"] == "metrics"), [])),
        cta_text=page.get("cta", {}).get("text", ""),
        cta_url=page.get("cta", {}).get("url", ""),
        cta_badges=", ".join(page.get("cta", {}).get("badges", [])),
        visual_notes=page.get("visual_notes", ""),
    )

    return f"{identity_block}\n\n{formatted}"
```

### Generation Script

```python
import os, json, base64, requests, time
from PIL import Image
from io import BytesIO
### Step R4: GENERATE

Invoke the **image generation skill** (`marketing/create/image/SKILL.md`) for each page. Each call uses the assembled prompt (identity block + page template + content zones). Save each result as a 2550x3300 PNG (US Letter at 300 DPI).

The `image` skill handles:
- Model selection
- API authentication and payload structure
- `crop_and_resize` (ensuring exactly 2550x3300 output)
- Aspect ratio consistency (3:4)

**File structure:**

Vault run directory (text files only, no images or PDFs):
```
Efforts/Work/Two-Pagers/{slug}-{run_id}/
  outline.json
  qa-gate.json
```

Transient render workspace (created during generation, deleted after Drive upload):
```
/tmp/two-pager-{slug}-{run_id}/
  pages/
    page-01.png
    page-02.png
  document.pdf
```

Vault working document (persistent):
```
Efforts/Work/Two-Pagers/{slug}.md
```

The vault working document is created at the start of generation and updated throughout. It contains the full outline, identity block, all page text content, prompts used for each page, text review results, Google Drive link, and iteration history. This is the persistent record of the two-pager. See "Vault Working Document" section below for the full template.

**No-binary-in-vault rule (MANDATORY):**
- NEVER save PNG, JPEG, PDF, or other binary/image files inside the vault (`__HARNESS_HOME__/`).
- All image and PDF generation MUST use `/tmp/two-pager-{slug}-{run_id}/` as the render workspace.
- After successful Google Drive upload, delete the `/tmp` render directory.
- Only text files (outline.json, qa-gate.json, .md) belong in the vault run directory.

Run id rule:
- `run_id` must be a unique timestamp-based suffix (example: `20260306-091530`).
- Never point a new project at an existing run directory.
- If `qa-gate.json` already exists in the target run directory, treat that directory as existing and create a new one.

**Timing:** A two-page document takes ~30 seconds (10-15 seconds per `image` skill call + 2-second gap between calls). Communicate expected time before starting.

### Step R4.2: COMPOSITE LOGO (MANDATORY)

Before assembling the PDF, composite the official brand logo onto every generated page.

- Retrieve the official logo asset (e.g., `Efforts/YourCompany/Marketing/Brand/logos/original/original-logo.png` for YourCompany).
- Position the logo deep in the top-right corner with tight margins (e.g., 2-3% margin, or ~70px for a 2550px width) to maximize header whitespace.
- Scale the logo proportionally so it sits cleanly in the header zone without overwhelming the text.
- Use the transparent PNG logo directly with alpha compositing.
- Do not draw any background, patch, rectangle, mask, or cleanup overlay for logo placement.
- Do NOT skip this step. Generated approximations are not acceptable for the primary brand logo.
- If the model generates any brand mark or wordmark, rerender or cleanly replace so only the official composited logo remains.

### Step R4.5: ASSEMBLE

Combine all page PNGs into a single PDF using Pillow at 300 DPI resolution.

```python
def assemble_pdf(pages_dir, output_path):
    """Combine page PNGs into a two-page PDF at 300 DPI."""
    page_files = sorted(Path(pages_dir).glob('page-*.png'))
    if not page_files:
        return 0
    images = [Image.open(f).convert('RGB') for f in page_files]
    images[0].save(output_path, 'PDF', resolution=300.0,
                   save_all=True, append_images=images[1:])
    return len(images)
```

### Coordination Logic

1. Save `outline.json` to the vault work directory (`Efforts/Work/Two-Pagers/{slug}-{run_id}/`).
2. Create the transient render directory: `/tmp/two-pager-{slug}-{run_id}/pages/`.
3. For each page in the outline:
   a. Assemble the prompt using `build_page_prompt`.
   b. Invoke the **image generation skill** (`marketing/create/image/SKILL.md`) with the prompt and target dimensions (2550x3300).
   c. The image skill returns a 2550x3300 PNG (handling model selection and cropping internally).
   d. Save the PNG to `/tmp/two-pager-{slug}-{run_id}/pages/page-NN.png`.
   e. Sleep 2 seconds between calls for rate limiting.
4. Assemble the PDF using `assemble_pdf` into `/tmp/two-pager-{slug}-{run_id}/document.pdf`.
5. Upload to Google Drive (see below).
6. After successful upload, delete `/tmp/two-pager-{slug}-{run_id}/`.

### Google Drive Upload (MANDATORY -- QA GATE REQUIRED)

Every two-pager MUST be uploaded to Google Drive. Same pattern as pitch-deck.

**QA Gate Prerequisite (non-negotiable):**

Before executing the Drive upload, validate the QA gate:

```python
import subprocess
VAULT = "__HARNESS_HOME__"
gate_script = f"{VAULT}/x_System/Skills/marketing/create/two-pager/scripts/qa_gate.py"
gate_result = subprocess.run(
    ["python3", gate_script, "--work-dir", str(work_dir), "--action", "validate"],
    capture_output=True, text=True
)
if gate_result.returncode != 0:
    raise RuntimeError(
        f"QA GATE BLOCKED -- cannot upload until QA passes.\n{gate_result.stdout}"
    )
# Only proceed to upload if GATE_PASS
```

Do not work around qa_gate.py validation failures. Fix the QA issue and re-validate.
Do not remove, comment out, or skip the gate check. Do not use a different upload path that bypasses this check.

**Design Audit (after QA gate, before upload):**
Run a design audit on the rendered two-pager before uploading to Drive:
1. Load `x_System/Skills/utilities/design-auditor/SKILL.md`
2. Run a quick audit (typography, color, spacing, hierarchy, accessibility) on both rendered pages
3. No critical (red) issues allowed. Fix and re-render if found.
4. Log audit results in the working document.

**Account:** Approved work account
**Config:** `x_System/Scripts/gws-acct work`
**Folder:** `Work > Two-Pagers` on Google Drive (folder ID: `GOOGLE_FILE_ID`)

After upload succeeds:
- Store the `webViewLink` in the working note
- Include the share link in the user-facing final response
- Do not treat local PDF generation as complete until the Drive link is returned, unless the upload fails after the required retry path

### Network Escalation Rule

The render path depends on outbound network access for:
- Image generation (via image skill)
- Google Drive upload

If either step fails with connection, DNS, name resolution, timeout, SSL, or similar transport errors while running in a sandboxed environment, do not assume the workflow itself is broken.

Required behavior:
1. Re-run the same render command with unrestricted / escalated permissions so it can reach the image generation service and Google Drive
2. Only mark the render as blocked if the unrestricted retry also fails
3. Do not switch to a local fallback PDF or alternate renderer. If the unrestricted retry fails, the correct outcome is `blocked`, unless the user explicitly asked for a draft-only non-rendered note.

Do not stop at the first sandboxed network failure.

```bash
# Upload the two-pager PDF to the approved work Drive
python3 x_System/Skills/utilities/api/google-drive-api/scripts/drive_upload.py --account work --parent YOUR_FOLDER_ID \
  --file /tmp/two-pager-{slug}-{run_id}/document.pdf

# Grant read access to the authorized recipient using their verified email address
x_System/Scripts/gws-acct work drive permissions create \
  --params '{"fileId": "UPLOADED_FILE_ID"}' \
  --json '{"type": "user", "role": "reader", "emailAddress": "RECIPIENT_EMAIL"}'

# Get share link
x_System/Scripts/gws-acct work drive files get \
  --params '{"fileId": "UPLOADED_FILE_ID", "fields": "id,webViewLink"}'

# Store file ID in outline.json for future updates
# Update in place on subsequent iterations:
x_System/Scripts/gws-acct work drive files update \
  --params '{"fileId": "EXISTING_DRIVE_FILE_ID"}' \
  --upload /tmp/two-pager-{slug}-{run_id}/document.pdf
```

The upload step is not finished until `share_link` is surfaced back to the user.

Do not update an existing Drive file in place for iterations. Each new iteration must create a new uploaded Drive file and return a new share link.

The upload step is not finished until `share_link` is surfaced back to the user.

Do not update an existing Drive file in place for iterations. Each new iteration must create a new uploaded Drive file and return a new share link.

### Step R5: TEXT REVIEW

After both pages are generated, open each PNG and verify:
1. Every word in every zone matches the outline spec exactly
2. No misspellings, missing words, or hallucinated text
3. Numbers and data points are accurate

For each page, mark status:
- `reviewed` if text is accurate
- `flagged` if any text error detected

Flagged pages get ONE automatic regeneration with an enhanced prompt. Prepend:

```
CRITICAL TEXT ACCURACY INSTRUCTION: The following text must be rendered with EXACT
spelling and word-for-word accuracy. Do not paraphrase, abbreviate, or alter any text.
Every character must match precisely.
```

Present a summary:

| Page | Status | Notes |
|------|--------|-------|
| 1 | OK | |
| 2 | Retried | "operations" rendered as "opertaions", fixed on retry |

Reassemble PDF after any retries.

**qa-gate.json update after text review:**

After text review completes, initialize the QA gate and advance the state:

```bash
python3 qa_gate.py --work-dir {work_dir} --action init
python3 qa_gate.py --work-dir {work_dir} --action transition --state assembled
python3 qa_gate.py --work-dir {work_dir} --action transition --state text_reviewed
# For each page, record text review status:
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-01.text_review --value reviewed
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-02.text_review --value reviewed
```

### Step R5.5: QA REVIEW

After text review and any automatic retries, run a final QA pass before the document can be marked complete. This is a broader gate than text review. It checks the full deliverable against the workflow rules, theme rules, and the specific regressions seen in the two-pager work logs.

Execution rule:
- Treat this QA step as mandatory for every rendered two-pager
- Fix failures immediately when the fix is local and deterministic (for example: re-composite the brand logo, remove placeholder artifacts, correct note metadata, or regenerate one page)
- If a required item cannot be fixed, mark the document blocked, state the reason clearly, and record the failed checklist item in the working note
- Do not mark the document `final` or `reviewed` if any blocking QA item fails
- Do not tell the user the two-pager is "done", "complete", "ready", or "final" until this QA step has been run and recorded
- A render artifact existing on disk, a PDF existing on Drive, or a quick visual spot-check is not a substitute for the QA checklist

Completion gate:
- `generated` means page images and/or a PDF exist, but QA may still be pending
- `reviewed` means the full QA checklist was run and passed
- `blocked` means the full QA checklist was run and at least one blocking item failed
- Never collapse `generated` and `reviewed` into the same state
- If interrupted before QA, report the document as `generated, QA pending`, not complete

### MANDATORY VISUAL INSPECTION GATE (non-negotiable, runs before all other checks)

Before marking any QA item pass or fail, you MUST view every generated page image using the Read
tool. Do not infer visual quality from script output, exit codes, file sizes, or prompts used.

**Anti-rubber-stamp rules (batch runs):**

These rules exist because a prior batch run passed QA with a duplicate metric on one page and a clipped headline on another. The root cause was batching QA gate commands into a single shell loop with identical attestation text across all themes.

1. **Never batch QA gate commands.** Do not run QA init/transition/update for multiple themes in a single bash call, shell loop, or script. Each theme must be QA'd in its own step, after genuinely viewing that theme's pages.
2. **Attestation must be unique per theme.** The agent_attestation field must contain observations specific to what you see in THAT theme's pages. If two themes have identical attestation text, the validator will reject the second one. Copy-pasting = rubber stamp = failure.
3. **If you see a defect, act on it.** "Cosmetic" is not a valid reason to skip rerendering. If a metric is duplicated, text is garbled, a headline is clipped, or any checklist item fails, that page gets rerendered. No exceptions.
4. **View pages one theme at a time.** In batch runs, view and QA each theme's pages before moving to the next theme. Do not view all themes' pages in one batch Read call and then QA all of them from memory.
5. **Per-page observations required.** The attestation must include at least one specific, unique observation per page that could only come from viewing that exact image (e.g., "card 3 cutout shows nurse at whiteboard" not "4 cards with B&W cutouts").

Required visual inspection steps (per page):
1. Open each page PNG using the Read tool and visually examine it
2. Check every item in the visual checklist below by looking at the actual image
3. Only record a pass when you can see the element in the image, not when you believe the
   prompt should have produced it

Visual inspection checklist (view the image, then check each):
- [ ] Headline is fully visible, no letters clipped at top, bottom, or sides
- [ ] Logo is visible and legible, minimum readable size, correctly positioned top-right
- [ ] Logo does not overlap headline or any body text
- [ ] All 4 capability cards are fully contained on page 1, no card cut at the bottom
- [ ] Card descriptions complete, no mid-sentence cutoff at bottom edge
- [ ] Page 2 has the correct themed header element (color band, dark zone, sidebar) consistent
      with page 1, if page 1 has a colored band, page 2 must also have it
- [ ] Metrics on page 2 are in a consistent grid (2×2 or 4-in-a-row), not 3+1 or other broken layout
- [ ] CTA footer is fully visible on page 2, action text, URL, and all 3 badges readable
- [ ] No text runs off the right edge of any page
- [ ] No hallucinated or garbled text visible (wrong words, gibberish characters, duplicated blocks)
- [ ] B&W photo cutouts present in all 4 cards on page 1

If you cannot check a box because you cannot see the element, mark it FAIL and rerender.
Marking a box pass without having viewed the image is a QA process violation.

**qa-gate.json update after visual inspection (MANDATORY):**

After viewing every page image, record your findings in qa-gate.json:

```bash
# For each page, record that you viewed it:
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-01.visual_inspection --value true
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-02.visual_inspection --value true

# Record evidence for each page inspection:
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-01.image_path --value "{work_dir}/pages/page-01.png"
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-01.reviewed_at --value "{ISO8601_UTC}"
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-01.observations --value "Specific observations for page 1."
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-02.image_path --value "{work_dir}/pages/page-02.png"
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-02.reviewed_at --value "{ISO8601_UTC}"
python3 qa_gate.py --work-dir {work_dir} --action update --field inspection_evidence.page-02.observations --value "Specific observations for page 2."

# Record what you saw (minimum 100 characters of UNIQUE, SPECIFIC observations per theme):
# The attestation MUST contain details that could only come from viewing THIS theme's images.
# Generic descriptions that could apply to any theme will be rejected by the validator.
python3 qa_gate.py --work-dir {work_dir} --action update --field agent_attestation \
  --value "Viewed page-01.png: purple hero band fills top 34%, headline white on purple reads 'Hospital Operations...', card 3 cutout shows ops director at monitor with dashboard visible, card 4 cutout shows doctor reviewing paper chart with quality manager. Viewed page-02.png: Acme Health proof card metric in blue reads '3x faster onboarding', Example Clinic card shows '40% time saved' in large purple, 4 metrics in 2x2 grid all distinct values, 3 badges (SOC2, HIPAA, ISO) fully legible at bottom."

# For each page, record QA result:
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-01.qa_pass --value true
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-02.qa_pass --value true
```

**Programmatic checks required before setting `qa_pass=true`:**

Run OCR + logo placement checks for each page and write evidence to `qa-gate.json`:

```bash
python3 visual_qa.py --work-dir {work_dir} --page-key page-01 --image {work_dir}/pages/page-01.png \
  --logo-x {x_px} --logo-y {y_px} --logo-w {w_px} --logo-h {h_px}
python3 visual_qa.py --work-dir {work_dir} --page-key page-02 --image {work_dir}/pages/page-02.png \
  --logo-x {x_px} --logo-y {y_px} --logo-w {w_px} --logo-h {h_px}
```

Validation thresholds enforced by `qa_gate.py`:
- OCR words per page >= 40
- OCR average confidence per page >= 45
- Logo anchor must be top-right
- Logo box must be inside bounds (no clipping)

If a page fails visual inspection, record the failure and use the rerender tracker:

```bash
python3 qa_gate.py --work-dir {work_dir} --action update --field pages.page-01.qa_pass --value false
python3 qa_gate.py --work-dir {work_dir} --action add-attempt \
  --page page-01 \
  --defects '["headline clipped at top", "logo overlaps text"]' \
  --changes '["Added 15% top margin to prompt", "Moved logo composite position down 20px"]' \
  --result fail
# Then rerender the page, view it again, and record the next attempt
```

The validator will reject `status: pass` if any page has `qa_pass: false`, and reject `status: blocked` if fewer than 5 rerender attempts are logged per failing page. This enforces the 5-attempt rerender loop.

Crop safety check (programmatic support only, run on every page before visual inspection):
- Use aspect-ratio crop + resize from the image skill (`crop_and_resize`), centered crop only.
- Do not use width-only scaling followed by bottom crop.
- Do not assume programmatic pixel-density checks are sufficient to pass QA.
- If any bottom-zone warning appears, treat it as a trigger for manual inspection and possible rerender.
- A page passes only after human visual confirmation that no text/cards/footer elements are clipped.

Blocking QA checklist:

1. Structure and layout
   - Page 1 uses the required front-page layout for the selected theme
   - For YourCompany-themed two-pagers, page 1 includes the 2x2 capability card grid (or approved 1x2 fallback for only two capabilities)
   - Page 2 includes two proof cards, a metrics zone, differentiators (unless intentionally cut per cut priority), and a CTA footer
   - The document remains portrait / letter-style collateral, not a slide-like layout
   - No page contains multi-page spread artifacts (for example: "PAGE 1 / PAGE 2" labels, duplicated full-page canvases, or front+back combined on one image)

2. Proof integrity
   - The two proof cards are two real customer stories, not platform self-proof
   - Each proof card has a quantified metric
   - Platform-wide trust stats (customer count, integrations, certifications, uptime) stay in the metrics zone, not in a proof card
   - If customer logos were required, each proof card includes the correct logo or the note explicitly records the sourcing blocker

3. Brand asset integrity
   - If an official product logo asset exists locally, the final output uses the real composited logo on EVERY page, not a generated approximation.
   - The composited logo is correctly scaled and positioned in the top-right corner of all pages.
   - The composited logo is visually identical to the official local logo asset (shape, wordmark, and proportions), not a generated approximation.
   - The logo has generous clearance and does NOT overlap with any generated text, headlines, or visual elements.
   - No leftover generated-logo artifact region remains after compositing.
   - No visible placeholder boxes remain anywhere around the logo.
   - No manual cleanup overlays are used to hide model artifacts.
   - Theme-critical brand rules still hold (for example, YourCompany uses Manrope everywhere; non-YourCompany themes do not drift into YourCompany-style blue/geometric motifs).

4. Copy and wording guardrails
   - Text review passed for both pages after any retries
   - No em dashes (---) anywhere. Zero exceptions.
   - Customer-count language uses `customers`, not `paying customers`, unless the user explicitly asked for billing language
   - CTA is one clear action
   - Claims, metrics, and proof points still trace back to the loaded brief/source material

5. Visual detail checks
   - Required badges are present when specified (for example, SOC 2, HIPAA, ISO 27001 in YourCompany CTA footers)
   - Required visual motifs are present and not replaced by generic filler
   - B&W cutouts are actually B&W where required and match the audience/use case
   - The generated page does not contain obvious hallucinated UI fragments, random glyphs, or duplicated text blocks
   - No unexplained white or black boxes appear anywhere in final pages
   - Header logo area has no duplicate or corrupted wordmark artifacts (for example, doubled "yourcompany" marks, cropped/garbled letters, or overlapping marks)

6. Delivery artifact checks
   - Exactly two page images exist when image rendering succeeds (`page-01.png`, `page-02.png`)
   - The PDF assembles successfully, opens, and corresponds to the latest approved page images
   - The Drive upload completed and a shareable link is available
   - If image rendering failed and the workflow fell back to a Google Doc due to API limits (for example, repeated rate limits from the image generation path), that downgrade is explicitly recorded in the working note and version history

7. Working note completeness
   - The working note includes the latest PDF path or fallback artifact path, Drive link, and latest Drive file ID if available
   - The latest version row was appended, not overwritten
   - The text review table is updated
   - The QA review section is updated with pass/fail status and notes

Record the QA result in the working note with a concise checklist table. Suggested format:

| Check | Status | Notes |
|------|--------|-------|
| Structure/layout | Pass | |
| Proof integrity | Pass | |
| Brand assets | Pass | YourCompany logo composited from local asset |
| Copy guardrails | Pass | Replaced "paying customers" with "customers" |
| Visual details | Pass | No logo overlays or backdrop artifacts |
| Delivery artifact | Pass | PDF + Drive link verified |
| Working note | Pass | |

If a QA issue is page-specific, regenerate only the affected page, then reassemble the PDF and re-run QA.

**qa-gate.json update after QA review (MANDATORY):**

After completing the blocking QA checklist, record each category result in qa-gate.json:

```bash
# Record each QA category:
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.structure_layout --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.proof_integrity --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.brand_assets --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.copy_guardrails --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.visual_details --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.delivery_artifact --value pass
python3 qa_gate.py --work-dir {work_dir} --action update --field qa_checklist.working_note --value pass

# Transition to qa_reviewed state:
python3 qa_gate.py --work-dir {work_dir} --action transition --state qa_reviewed

# Set overall status (only if all pages pass and all checklist items pass):
python3 qa_gate.py --work-dir {work_dir} --action update --field status --value pass

# Validate the gate (this must return GATE_PASS before upload):
python3 qa_gate.py --work-dir {work_dir} --action validate
```

If any QA category fails, set its value to "fail" and use the rerender tracker to fix the page before setting status to pass. The validator blocks upload until all gates pass.

### Step R6: ITERATE

Per-page regeneration. Never rebuild both pages for a one-page change.

Versioning rule:
- Do not overwrite an existing PDF, page asset, or Drive file when iterating
- Every iteration must create a new version or named variant with its own working folder, working note entry, and Drive upload
- Preserve prior outputs so the user can compare versions side by side
- If updating only one page, still publish the result as a new versioned document rather than replacing the prior version in place

| User says | Action |
|-----------|--------|
| "Regenerate page N" | Same content, new visual. Re-run the prompt. |
| "Change page N [content]" | Update the page spec in outline.json, regenerate. |

After every iteration: reassemble PDF and upload as a new Drive file (never in place).

## Vault Working Document

Every two-pager gets a persistent working document in the vault at `Efforts/Work/Two-Pagers/`. This is the single source of truth for the document's content, history, and output location. Create it at the start of generation and update it throughout.

Versioning is append-only:
- Keep prior version links in the working note
- Add each new output as a new version entry
- Do not replace the previous "latest" asset without also preserving the previous version in history

### Naming

Use a clear, readable name. Examples:
- `YourCompany Healthcare Two-Pager.md`
- `YourCompany Sales Brief.md`
- `YourCompany Partner Overview.md`

### Template

```markdown
---
tags:
  - two-pager
  - work
created: {YYYY-MM-DD}
style: {preset or theme name}
product: {product slug or "none"}
segment: {audience segment or "general"}
status: {draft | reviewed | blocked | final}
qa_status: {pending | pass | fail}
drive_link: {Google Drive share link for latest version}
---

# {Two-Pager Title}

**Audience:** {target audience}
**Segment:** {audience segment}
**Created:** {date}
**Style:** {preset/theme}
**Latest version:** [{name}.pdf]({drive_link})

## Content Brief

**Brief:** `{reference_path}/{slug}-{purpose}.md` (or "none")
**Audience segment applied:** {segment name or "default"}

## Source Material

**User direction:**
{Key points, voice dumps, specific requests}

**Brief content used:**
{Which sections of the brief were drawn from}

**Vault notes:**
{Company/person profiles found}

**Web research:**
{Target company facts, industry context}

## Identity Block

{Full identity block text used for this two-pager}

## Pages

### Page 1: Front

**Headline:** {headline}
**Subhead:** {subhead}
**Zones:**
- Problem: {items}
- Solution: {overview + items}
**Visual notes:** {visual_notes}
**Prompt used:**
{Full prompt sent to the image skill}
**Status:** {generated | reviewed | flagged | retried}

### Page 2: Back

**Zones:**
- Proof: {items}
- Metrics: {items}
- Differentiators: {items}
- CTA: {text + url}
**Visual notes:** {visual_notes}
**Prompt used:**
{Full prompt}
**Status:** {status}

## Text Review

| Page | Status | Notes |
|------|--------|-------|
| 1 | OK | |
| 2 | OK | |

## QA Review

| Check | Status | Notes |
|------|--------|-------|
| Structure/layout | Pass | |
| Proof integrity | Pass | |
| Brand assets | Pass | |
| Copy guardrails | Pass | |
| Visual details | Pass | |
| Delivery artifact | Pass | |
| Working note | Pass | |

## Version History

| Version | Date | Drive Link | Notes |
|---------|------|------------|-------|
| v1 | {date} | [link]({url}) | Initial generation |

Always append a new row for each iteration (`v2`, `v3`, variant names, etc.). Never overwrite an existing row or replace an older Drive link.

## Iteration Log

- {date}: v1 initial generation (2 pages)
```

Update the working document after:
- Initial generation (all pages populated)
- Text review (review table filled)
- QA review (QA table filled, blockers noted if any)
- Any page iteration (log entry + affected page updated)
- Full regeneration (new version row, updated drive_link)
- Drive upload (drive_link updated in frontmatter and header)

### Versioning

Never overwrite previous PDFs. Each generation is a new version:
- First: `{name}.pdf`
- Second: `{name} v2.pdf`
- Third: `{name} v3.pdf`

The vault working document tracks all versions. `drive_link` in frontmatter always points to latest.

## Rules

- Always auto-generate the rendered PDF and upload it to Google Drive for normal two-pager requests
- Never ask the user whether to render or upload for normal two-pager requests
- Return the delivery link from the owner's configured storage service, such as Google Drive, or the local file path if no service is configured. Change sharing permissions only with the owner's approval.
- Never treat a two-pager request as complete without an accessible delivery link or local file path, unless the user explicitly requested draft-only output
- Present the layout plan as visibility only, not as a user confirmation gate
- Every page is generated via the `image` skill. No Pillow rendering of text.
- Primary product logo must be composited from official file assets in the top-right corner on every page, never generated in-model.
- Do not use direct one-off model-only pipelines as the default path when they bypass `image` skill model selection and quality controls.
- Do not publish from ad-hoc temp scripts in `/tmp` unless the user explicitly asked for a temp-script path and the script still enforces this full QA gate contract.
- For every page prompt, explicitly include: `SINGLE PAGE ONLY` and forbid showing the other page or a two-page spread.
- Vault run directory: `Efforts/Work/Two-Pagers/{slug}-{run_id}/` (text files only: outline.json, qa-gate.json)
- Transient render workspace: `/tmp/two-pager-{slug}-{run_id}/` (pages/*.png, document.pdf -- deleted after Drive upload)
- Vault working document: `Efforts/Work/Two-Pagers/{name}.md` (persistent, created at generation start)
- After QA passes, upload the PDF to the approved work Drive folder (`GOOGLE_FILE_ID`). Restrict access to authorized recipients unless the document is approved for public distribution.
- NEVER store PNGs, PDFs, or other binary files in the vault. All image/PDF generation uses `/tmp` and is cleaned up after upload.
- When iterating, only regenerate changed pages. Upload a new Drive file per version and return the new link.
- Page numbering: `page-01.png`, `page-02.png`
- If the two-pager is for a specific product, check for a theme at `two-pager/themes/{slug}/SKILL.md`. If found, load it. Otherwise use `reference/style-presets.md`.
- If the `image` skill or Drive fails with a network-level error in a sandboxed run, retry once with unrestricted network access before falling back.
- `time.sleep(2)` between image renders to avoid rate limiting.
- Use high-quality image generation for final publish runs. Do not lower quality for text-heavy collateral delivery.
- Two pages = ~30 seconds total generation time. Communicate this before starting.

## Final Response Contract (MANDATORY FORMAT)

For normal two-pager requests (non-draft-only), the final response MUST use this exact structure per artifact. Omitting any section means the delivery is incomplete. A response that says "done", "complete", or "ready" without this table is a delivery violation.

```
## Two-Pager Delivered: {title}

**Drive Link:** {url}
**Drive File ID:** {id}
**Local PDF:** {path}

### QA Evidence
| Check | Status | Detail |
|-------|--------|--------|
| Visual inspection (p1) | {pass/fail} | {what you saw when viewing the image} |
| Visual inspection (p2) | {pass/fail} | {what you saw when viewing the image} |
| Structure/layout | {pass/fail} | {specific observation} |
| Proof integrity | {pass/fail} | {specific observation} |
| Brand assets | {pass/fail} | {specific observation} |
| Copy guardrails | {pass/fail} | {specific observation} |
| Visual details | {pass/fail} | {specific observation} |

### Rerender History
{attempt log per page, or "No rerenders needed - all pages passed first attempt"}

Gate: {GATE_PASS/GATE_FAIL} ({timestamp from qa-gate.json})
```

Every "Detail" cell must contain a specific observation from viewing the actual image. Empty cells, generic "looks good", or "pass" without detail = incomplete delivery.

For **batch runs** (multiple two-pagers in one session), include one QA Evidence block per artifact. Do not summarize batch QA as "all passed" without per-artifact evidence tables. A batch is only complete when every artifact has its own QA Evidence table and gate validation result.

## Layout checks

Mandatory regression checks before marking complete:
1. Page 1 is only front content and does not contain any "page 2/back" sections.
2. Page 2 is only back content and does not contain any "page 1/front" sections.
3. Official product logo is composited cleanly once per page, with no duplicate/generated logo remnants.
4. No manual overlays, patches, or boxes are used for logo cleanup.

If any check fails, rerender and republish as a new version. Do not deliver the failed version as final.

## Related

- `x_System/Skills/marketing/create/two-pager/themes/{slug}/SKILL.md`: per-product themes
- `x_System/Skills/marketing/create/two-pager/reference/style-presets.md`: visual DNA presets
- `{reference_path}/{slug}-brand.md`: full product brand systems (resolve reference_path from registry)
- `{reference_path}/{slug}-{purpose}.md`: content briefs (resolve reference_path from registry)
- `{reference_path}/{slug}-customer-stories.md`: proof points (resolve reference_path from registry)
- `x_System/Skills/marketing/create/image/SKILL.md`: required render path, prompt handling, crop_and_resize
- `x_System/Skills/comms/SKILL.md`: voice rules
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md`: Drive upload patterns
- Parent skill: `marketing/SKILL.md`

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

**Variations and the owner's pick.** When the owner asks for this asset to be made, run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium deck --property <property> --job "<job>" --caller two-pager` (add `--level flagship` for flagship work), make one variation per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Then ship the picked one under this skill's own rules. Skip when they ask for exactly one version, for content-only edits and for unattended crons. Detail: `marketing/taste/SKILL.md` "Variations and the pick".

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
