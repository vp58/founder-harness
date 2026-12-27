---
name: image
description: Single source of truth for generating images. Model-agnostic architecture. Requests images at native supported dimensions. Forbids post-production crop, resize, or any pixel manipulation. The only allowed post-production is a logo composite when the calling skill requires one.
argument-hint: "[prompt] [output-path] [width]x[height]"
user-invocable: false
allowed-tools: Read, Write, Bash
version: 3.2
last_updated: 2026-12-20
exportable: true
---

> **Credentials:** Store credentials in an approved secret manager. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. Follow the documented secret-management procedure.

# Skill: Image Generation

## Illustrations Come From the Image Generator, Never Hand-Constructed

Use the image generator for illustrations. Any illustration, character, mascot, scene, prop or decorative picture on any site, page, deck or artifact is generated through this skill (`scripts/image_provider.py`). Never build one by hand as an inline SVG drawing, CSS shapes, canvas code or a Pillow drawing, unless the owner asks for a hand-built one. This covers small art too (a banknote in a confetti effect, a badge, a background scene). Not covered: logos and brand marks from the brand kit, UI icons and chevrons, charts and diagrams drawn from data, and real text. Motion and interaction stay in code: animate, fade or swap generated images, and generate one image per pose when a character changes pose. This rule applies to both the main illustration and decorative props on error pages.

## Chat Avatars: Real Images, YourProduct Circle-Fitted

Every person in a text, chat, Slack or Teams mockup gets a real headshot (reuse the approved product.example homepage portraits in /people/, served locally; generate only if none fit). Never an initials-only or empty avatar. YourProduct in any round avatar uses the circle-fitted asset `/product-character/headshot-124g4/avatar-circle.webp` so the ears and head are never clipped; never put a square YourProduct image or icon into a circle.

## Changes to a Finished Image: Rebuild or Regenerate, Never Paste Over

Generate alternative versions when a revision introduces visible seams or stray lines. When an existing brand image needs a change (a new icon, a new element, a layout tweak), rebuild it from its source file, or regenerate the whole picture through this skill with the finished image passed as the `--image` style reference. Never paste a tile, panel or patch on top of the flattened image: it leaves seams, stray outlines and covered props. Check every result at full size for seams and lines before showing it.

## Variations and Art Styles: 50 on One Sheet, One Credit

**Each variation is a different idea, never one idea in several use cases, photos or wordings**. When a design is already in play, each variation tests one conversion lever (proof, offer, who chooses, length, focal point, urgency, the ask) and changes whatever components that test needs, while the core concept stays recognisable. Same parts with new bullets is too little; nothing left of the concept is too much. Parts an agent or critic added, such as a YourProduct face row, are never fixed.

Whenever the owner asks for variations, options or "different art styles", generate ONE image file holding 50 variations as a numbered grid (10 by 5 at 3840x1920), so the request costs one image credit. Never generate a separate image per variation. The goal is to compare all 50 options within a single generation. Add the cell numbers with code after generation (the model garbles numbers), inspect the sheet, and list cells with bad letters. Narrow exception: a single final asset they have already chosen (for example the finished site seal) may be generated as one image on its own. Even a request for five styles of one image should produce a single comparison sheet.

## All Image Generation Routes Through This Skill (P0)

Every image the vault produces is generated through this skill and its script `marketing/create/image/scripts/image_provider.py`, either as the CLI (`--prompt --output --size --quality --profile --image`) or in process via `generate_bytes` / `generate_image`. A direct image API call anywhere else in the vault (an OpenAI or Azure `images.generate` or `images.edit`, a Gemini, Stability, Replicate or Ideogram call, a hardcoded endpoint or key read for image generation) is a DEFECT, in skill prose as much as in code, and gets rerouted here.

Why: model selection, the daisy chain and fallbacks, credentials, global rate pacing that prevents unexpected usage charges, the native-size discipline and the no-post-production rule all live here. A bypass silently loses all of it.

The narrow, named exceptions are services with their own brand pipeline that already fall back to this provider: the YourCompany illustration service (`yourco-illustrations` MCP and `yourcompany/scripts/generate_hero_b1.py`). Anything else that believes it needs a bypass raises it here first.

**YourCompany creative concepts stay inside the YourCompany brand system.** Every YourCompany concept round (end cards, thumbnails, covers, any "show me N styles") varies only layout, composition, type scale and subject inside `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md`: white background, official logo from the approved brand library, Cabin headlines and Inter body, Peppercorn text, Brand Blue CTA, black-and-white subjects with at most two flat brand-color shapes, no gradients, glows, dark or colored full backgrounds, 3D, synthwave or other off-system styles. Prefer the YourCompany image generator (`yourco-illustrations`, or `generate_hero_b1.py` functions when the MCP is down) for art, and set real copy as text, never model-drawn. Reject end card concepts that introduce off-brand effects such as neon, glows or 3D.

**The image generator MCP owns the look and feel.** the owner controls style, palette and shapes inside the image generator MCP (`yourco-illustrations`). It is never an agent's job to change what comes out of it. Do not append brand, palette or shape clauses to the prompt to steer its look, do not add style overrides, do not reroute around the MCP to get a different look, and do not recolor, composite, crop or otherwise edit its output. If the look is wrong, report it to the owner so they fix it in the MCP. The only change allowed after the MCP is format and size to the destination spec, and that pass stays exactly as it is unless the owner asks.

**Customer and partner brand in the scene.** When an image is about a real customer or partner (customer story heroes, case study art, testimonial visuals), their logo, name and city live on a real surface inside the generated scene (a yard sign, an office window, a vehicle door), in the scene's perspective and light, generated with the real logo file as a reference image and a clause that spells every word letter by letter. This is not the logo composite exception below: nothing is pasted on afterwards. The logo must match the source file exactly at full-size inspection or the image is regenerated. Props are true to the industry detail (a rental sign says FOR RENT), and no decorative brand shapes go into the scene. Method and worked script: `marketing/websites/yourproduct-web/customer-story/SKILL.md` Step 7.

## Show Generated Images Inline Unless the Owner Prefers Another Format

Whenever an image is generated in response to an owner request (examples, drafts, in-progress options, or finished assets), the generated image files MUST be posted/attached inline to the requesting Discord thread so they can actually see them, every single time. Never merely describe, link, or save them silently. This standing rule applies to examples and drafts as well as final images.

Mechanism: attach the actual files on the Discord send, e.g.
`python3 x_System/Scripts/notify.py --channel-id <thread_id> --files "/abs/path1.png,/abs/path2.png" --message "<caption>"` (--files is comma-separated).
If several images, attach all of them (batch across sends if over Discord limits). Applies to any worker producing an image deliverable, not just marketing posts.

Use only the configured provider order. No automatic paid failover, account switch or safety bypass. See Subscription review below.

## Parallel Sub-Agent Architecture

**Every image generation call should use a dedicated sub-agent.** When generating multiple images (deck slides, social posts, batch assets), spawn one sub-agent per image in parallel batches of 8. This maximizes throughput without hitting API rate limits.

- 1 image = 1 sub-agent
- 8 images = 8 sub-agents (one parallel batch)
- 40 images = 40 sub-agents (5 parallel batches of 8)

Each agent receives the prompt, output path, and target dimensions. Each agent runs the daisy chain independently. This applies regardless of which parent skill is calling the image skill (pitch-deck, two-pager, social media, standalone image requests).

**Rate limit handling**: Azure deployments have tier-specific request limits. Configure pacing using the sustainable request rate for your deployment. `image_provider.py` now enforces that itself, so callers do not have to:

- **Global pacing.** Every Azure request START passes through an `flock`'d timestamp file (`rate_limit.state_dir`), spacing starts by `min_interval_sec` (10s) across ALL processes, threads and subagents on the host. Parallel render scripts can no longer stampede one deployment. This is the root-cause fix; retries alone only spread the same storm out.
- **Retry before fallback.** A 429, a 5xx or a timeout retries on the SAME provider up to `max_attempts` (4) with exponential backoff, honouring the `Retry-After` value Azure returns. Exhausted retries do not authorize paid failover.
- **Error classification.** A content-filter rejection is neither retried nor failed over, because every provider would reject it; it raises immediately telling you to rewrite the prompt. A 401/403/400 is terminal on that provider (one attempt) and not eligible for subscription review.
- **No truncation.** Error bodies are logged in full, so the `Please retry after N seconds` tail survives.
- **Every fallback is logged** to `image-provider.log` with its reason, as a `fallback` provider row. `grep -c openai` still counts served generations only.

Tune all of it in the `rate_limit` block of `image_config.json`. Do not add retry or sleep logic to a caller.

Unpaced parallel rendering can trigger throttling and unexpected consumption charges if paid fallback is enabled. Verify pacing under concurrent load by comparing successful primary-provider requests and fallback counts.

### Parent Skill Integration

When parent skills (e.g. pitch-deck, two-pager, social media) need to regenerate images following QA failures, they spawn dedicated sub-agents and invoke this skill once per regeneration. Each invocation is a fresh call through the full daisy chain starting from Priority 1, regardless of which model the previous attempt used. Do not use loops or sequential retries. The parent skill's coordinator assembles the prompt before spawning; the sub-agent receives the completed prompt and only invokes this skill.

## The Golden Rule

**Request the image at the exact native size the model supports. Never crop, resize, pad, or otherwise manipulate the generated bytes.** If the target dimensions cannot be produced natively by the primary model, pick the closest native-supported size that satisfies the model constraints (gpt-image-2: both edges multiples of 16, max edge 3840, aspect ratio max 3:1, pixel area 655,360 to 8,294,400). Document the chosen size in the calling skill. If the target cannot be honored within constraints, stop and report the blocker rather than silently post-processing.

## Hard Prohibition: No Post-Production Manipulation

- **Never post-process generated images.** No crop, no resize, no pad, no rotate, no filter, no blur, no sharpen, no color shift, no text overlay, no Pillow/ImageMagick pixel edits, no text compositing, no synthetic extensions.
- **The single allowed exception is a brand logo composite** when the calling skill explicitly requires one (for example deck slides where the logo is composited post-generation at a fixed anchor). Nothing else.
- **Named exception, video props.** A prop generated for a video composition (a hand, a phone, a device, an object that sits in an animated scene) may be background-cut: generate it on a flat chroma background (and a flat chroma screen for a device display), then derive a separate alpha mask from the chroma key or `hyperframes remove-background`, and apply that mask plus any grayscale treatment at composite time. The generated bytes stay untouched and are kept alongside the mask. The same exception covers the people, company, office and product visuals generated for a video by `videos/yourco-studio-shared/imagery/studio_imagery.py`, which keeps the raw generation, the mask and the cutout side by side. This covers cutout and screen-hole masking only; a defect in the prop itself (anatomy, style, wrong object) still means regenerate, never repaint. Detail: `videos/yourco-studio-shared/ART-DIRECTION.md` "Hands and phones".
- **Never use manual or local drawing fallbacks** (Python Pillow canvas drawing, SVG scripts, gradient generators) as a substitute for model generation.
- **If an image has any defect** (bad text, wrong layout, color drift, missing element, margin issue, etc.), **regenerate it with a better prompt**. Never edit it. Never crop around the defect. Never resize to hide it.
- If the approved model daisy chain cannot generate acceptable output, stop and report the exact model/API blocker. Do not fabricate image assets with local rendering code.
- For proposal and deck assets, completion is blocked unless images come from an approved model in the daisy chain, were requested at a native supported size, and passed downstream QA gates without any manipulation between generation and logo composite.

### Why this rule exists

Cropping a non-16:9 landscape preset to fit a 16:9 deck can remove essential content. Losing content at the top and bottom of slides can break full-bleed layouts (for example the YourCompany title and closing bookend layout, which requires the brand-colored field to extend edge-to-edge). Check rendered slides for unexpected white margins during visual review. Banning post-production manipulation removes the entire class of problem.

## This Skill Is The Only Image Generator In The Vault (P0)

**No other skill, script or cron may generate an image.** They call this skill and pass INTENT ONLY: prompt, size, quality, output path, and optionally a named profile. A caller must never construct a provider client, name a model or deployment, name an api-version, or read an image credential. If a caller needs a specific model, that becomes a named PROFILE in this skill's config, never a string in the caller.

Prompt construction, locked style stanzas, brand rules and vision QA gates stay in the calling skills. That is domain content. Only the generation call centralizes.

Objective test: a vault-wide grep for a provider or model name should return hits only inside this skill's config (plus historical audit prose in already-published page scripts, which is a record of how a shipped asset was made, not live logic).

## The Single Config Surface

```
x_System/Skills/marketing/create/image/config/image_config.json
```

That one file owns provider order, per-profile model or deployment names, the Azure api-version, the fallback chain, and the credential NAMES (values live only in Keychain). `scripts/image_provider.py` reads it and contains zero model literals. Changing provider or model anywhere in the vault is a one-line edit in that JSON and nothing else.

To test configuration isolation, change `provider_order` in an authorized test configuration and verify that the provider log follows the change without modifying caller code.

### How to swap provider or model

1. Edit `image_config.json`. To change provider preference, reorder `provider_order`. To change model, edit `profiles.<name>.model.<provider>`. To add a provider, add an entry under `providers` with its `kind`, `credentials` (Keychain account names) and any `api_version`.
2. Nothing else. Do not touch a caller.
3. Confirm with `python3 scripts/image_provider.py --check` and `--show-config`.

### Profiles

| Profile | Use | Provider order |
|---|---|---|
| `standard` (default) | every image: heroes, inline art, comics, avatars, carousels, decks, characters | azure only |
| `flare` | opt-in GPT Image 2.5 Flare, sharper everyday generation | openai only, by config |
| `sunburst` | opt-in GPT Image 2.5 Sunburst, edit and inpaint precision | openai only, by config |
| `thumbnail` | YouTube thumbnails for configured properties | azure only |
| `legacy_hi_fidelity` | legacy blog assets pinned to an older model for style continuity when unavailable from the primary provider | openai only, by config |
| `vision` (read, not generate) | QA judges that read an image | openai |

Escape hatches: `IMAGE_PROVIDER=<name>` forces a single provider for a run; `IMAGE_PROFILE=<name>` overrides the default profile; `IMAGE_CONFIG=<path>` points at an alternate config for a test.

### The only two calls a caller should make

```python
import sys
sys.path.insert(0, "__HARNESS_HOME__/x_System/Skills/marketing/create/image/scripts")
from image_provider import generate_image, generate_bytes

info = generate_image(prompt, "/tmp/out.png", size="2048x1152", quality="high",
                      caller="my_script.py")
# info -> {"provider": ..., "model": ..., "size": [w, h], "output_path": ..., "bytes": ...}

raw, provider = generate_bytes(prompt, size="1200x672", caller="my_script.py")
```

Both run the configured fallback chain, assert dimensions (no crop, no resize, ever), and log the serving provider. Reference-conditioned edits pass `image_paths=[...]`. `get_image_client()` still exists for the rare caller that needs a raw client, but new code should not use it.

CLI:

```bash
python3 .../image/scripts/image_provider.py --check
python3 .../image/scripts/image_provider.py --show-config
python3 .../image/scripts/image_provider.py --prompt "..." --output /tmp/x.png --size 2048x1152
```

### Credentials

Read through `x_System/Scripts/get-secret.sh` only. Never hardcode, never write to disk. The config names them; it never holds a value.

| Secret name (`harness-secret`) | Purpose |
|---|---|
| `<azure-key-name>` | Azure resource key |
| `<azure-endpoint-name>` | `https://<resource>.openai.azure.com/` |
| `<openai-key-name>` | OpenAI direct, explicit use only |
| `<gemini-key-name>` | Gemini API, consumption billed, separate from Ultra |

## GPT Image 2.5 Flare and Sunburst (2026-09-08)

OpenAI announced two new image models on 2026-09-08: `gpt-image-2.5-flare` (fast, high-quality everyday generation) and `gpt-image-2.5-sunburst` (built for editing precision). Both are generation plus edit models with inpainting, on `v1/images/generations` and `v1/images/edits` only. Docs: https://developers.openai.com/api/docs/models/gpt-image-2.5-flare and https://developers.openai.com/api/docs/models/gpt-image-2.5-sunburst

Provider availability and cost checks:

- **Verify access before selecting either model.** The `/v1/models` listing may be incomplete. Use an authorized test call to confirm availability.
- **Check Azure deployment availability.** If the requested model is unavailable, switching to a direct API can incur separate charges.
- **Keep `standard` on the approved primary deployment.** Review costs before changing the default.
- Two opt-in profiles now exist: `flare` and `sunburst`, both OpenAI-only by config. Use them deliberately when the extra detail, style adherence or edit precision is worth paying for: `IMAGE_PROFILE=sunburst`, or `profile_name="sunburst"` in `generate_image()`.
- **New quality values.** 2.5 accepts `low, medium, high, xhigh, max, auto`. `xhigh` and `max` do NOT exist on `gpt-image-2` and will error there. Quality is a straight passthrough in `image_provider.py`, so only use them on a 2.5 profile.
- Sizes are unchanged from gpt-image-2: multiples of 16, aspect between 1:3 and 3:1, max edge 3840. The Native Dimensions Reference below still holds.
- Pricing matches gpt-image-2 per token ($5/1M text in, $8/1M image in, $30/1M image out, cached inputs 75 percent off). OpenAI notes the gpt-image-2 token calculator does not estimate 2.5 consumption accurately.

**Default model promotion.** Before promoting 2.5 to `standard`, confirm that an approved `gpt-image-2.5-*` deployment is available in the configured Azure region. When one appears, add the deployment, set `profiles.standard.model.azure` and `.openai` to the chosen 2.5 model, and nothing else changes. Confirm that changing the default preserves the authorized billing route and cannot silently trigger additional charges.

**Evaluate edit-focused models for reference-conditioned character work.** Use the edit endpoint when testing mascot consistency. Do not switch `generate_character.py` blindly: confirm the cost and preserve the approved style reference. Trial it on a single character render, compare against the current gpt-image-2 output, then decide.

### Example provider configuration

Azure OpenAI can serve as the primary provider when approved for the intended workload. Configure the `gpt-image-2` deployment using the appropriate resource, resource group, subscription and region. No automatic paid fallback. Provider selection and deployment details belong in configuration.

### Azure specifics

- api-version for image generation: **`2025-04-01-preview`** (set in the config, not in code)
- Endpoint shape: `POST {endpoint}openai/deployments/<deployment>/images/generations?api-version=<v>`, header `api-key: <key>` (NOT `Authorization: Bearer`)
- Response is `data[0].b64_json`, **not** a URL.
- Verified working sizes: 1024x1024, 1088x1360, 1200x672, 1536x1024, 1024x1536, 2048x1152. Custom multiples-of-16 accepted, so the full Native Dimensions Reference below holds. Quality low, medium, high all accepted.
- **Gotcha: the deployments LIST endpoint only answers on api-version `2023-03-15-preview`.** Newer api-versions 404 on the list even though generation works. Never use a failed list call as a health check; use `--check` or a real generation.
- No transparent-background support (same as OpenAI direct).

### Callers (all intent-only, none names a provider or model)

`yourcompany/scripts/generate_hero_b1.py` (the hero path for blog-refresh, demand-page and BOFU), `yourcompany/blog-refresh/scripts/regenerate_compiled_inline.py`, the demand-page `create_*_page.py` image functions, `yourcompany/youtube-thumbnail/scripts/gen_thumb.py`, `channels/youtube/thumbnails/site-b/scripts/gen_thumb.py`, `pitch-deck/scripts/render_engine.py` (the whole deck pipeline), `image/character/scripts/generate_character.py`, `comic-pages/scripts/generate_comic_page.py`, `comic-pages/scripts/generate_character_ref.py`, `automations/daily-nudge/generate_images.py`, `websites/product-demos/scripts/gen_avatars.py`, `x_System/Scripts/generate_carousel.py`, `x_System/Scripts/gen_owner-blog_octopus.py`, `x_System/Skills/twitter-image-gen-v2.py` and `-v3.py`.

`yourcompany/proposal/scripts/check_image_provenance.py` reads its allowed-generator list from the same config, so the provenance gate follows a model swap automatically.

### Provider audit log

`x_System/Assistant/logs/image-provider.log` records host, provider, model and caller for every generation. A fallback row records a failure or review, not a served image or proof of spend. This is the regression guard.

### Machine parity

Every execution host needs access to the configured credentials through its approved secret store. Run `image_provider.py --check` on a machine to see which providers it can actually reach. Test scheduled execution through the actual cron code path under `env -i` with only HOME and PATH, then verify the logged provider, model and dimensions.

## Subscription review if you use Google AI Ultra

For an authorized trial, record the observed result with `python3 x_System/Assistant/router/route.py ultra` using the usage log instructions in `automations/subscription-router/SKILL.md`. This is not a live allowance check.

Preserve the brief and budget without sending material to a new destination or paying twice. The same rule applies to a throttled thumbnail and a stalled hero image.

1. Use the configured primary. For a proposed public, brand-neutral trial, a confirmed outage before submission, or exhausted capacity, run `python3 scripts/image_provider.py --subscription-review --profile standard --size 2048x1152` from this skill. Pass the actual profile and dimensions. The generator also returns the review checklist after all attempts report 429. This local screen reads no credentials and sends nothing. A review is **not** a generated asset or live quota reading.
2. Hold on permission or safety failures, reference edits, pinned providers, real UI, locked characters, private context and protected assets. Reconcile uncertain or pending jobs before any new attempt. Never retry a refusal elsewhere.
3. For review, confirm that the authorized Google AI Ultra subscription profile is distinct from Workspace and the consumption-billed Gemini API. Confirm included capacity and no extra usage. Check native dimensions, provenance support and rights. Prepare a local handoff with the approved public brief, size and acceptance criteria. No direct submission or manual bypass: until an included adapter is verified in this generator, report the handoff as blocked. No credentials, purchases or uploads.
4. Keep downstream visual, native-size and provenance gates. Record a review separately from actual completed generations; measure time and allowance per accepted result. On quality failure revise the prompt under the original profile, never silently switch.

## API Key Loading (delegated)

Credential loading is this skill's job and nobody else's. `image_provider.py` resolves every key through `x_System/Scripts/get-secret.sh` using the account names listed in `image_config.json`, env override first. Callers must not read a key, must not set one, and must not fall back to a plaintext file (plaintext credential fallbacks are prohibited).

If no configured provider can be reached, generation returns a hard failure to the parent skill. Parent skills must not substitute manual or non-image renderers for publish-intent visual work.

## GPT Image 2 Known Biases

GPT Image 2 is the gold standard for prompt adherence and layout quality, but it shares some biases from its predecessor. Fix image-quality failures by regenerating with stronger prompts or falling back through the model chain, not by editing generated pixels.

**Left-bias:** Text and content blocks are consistently placed left of true center. Multi-element layouts (cards, timelines, grids) have more empty space on the right. Centering instructions in prompts reduce but do not eliminate this.

**Top-bias:** Text blocks are consistently placed in the upper third of the image, even when prompted for vertical centering. Compensate by including explicit anti-bias language: "AI models consistently place text too HIGH. Compensate by placing the text LOWER than you think is center."

**Logo generation in corners:** Despite explicit "empty corner" instructions, GPT frequently generates logo-like elements, wordmarks, or decorative marks in the top-right corner. When compositing a real logo afterward, always clear the logo zone first (fill with sampled background color) before compositing.

**Label omission on complex diagrams:** GPT frequently omits labels on concentric rings, multi-layer diagrams, and elements beyond 4-5 in a composition. Use emphatic warnings: "THIS LABEL IS FREQUENTLY MISSING. IT MUST BE VISIBLE."

**Fix:** For deck slides and any composition requiring precise centering, regenerate with stronger composition instructions under the approved profile. Do not shift, fill, mask, or otherwise edit generated pixels unless a more specific downstream skill explicitly allows that for a non-owner-blog use case.

**Note on gpt-image-2 improvements:** GPT Image 2 has better text rendering and layout than gpt-image-1.5 but does NOT support transparent backgrounds. If transparency is required, fall back to gpt-image-1.5 or Gemini models.

## Prompting Rules

### Prompt length requirement

For high-quality output, prompts should be 500-1000 words. Short prompts (~100-200 words) produce generic results. Include:
- Exact hex color codes for every element
- Per-element positioning and sizing
- Specific texture and rendering instructions
- Emphatic warnings for commonly omitted elements
- Explicit anti-bias compensation language for centering

### Background failure handling

If a generated image has the wrong background color, gradient banding, unwanted shadow, edge artifacts, or a cutout look, reject it and regenerate with stronger prompt language. Do not use background cleanup, thresholding, masking, flood fill, sampled-color fills, or pixel replacement to make the image pass. (The video prop cutout exception above is not a pass-forcing edit: it cuts a correct prop out of its chroma background for compositing.)

### Physical Plausibility Rule

If a generated image includes a laptop, phone, tablet, monitor, TV, kiosk, or any other screen-bearing device, any UI must appear only on the actual visible display surface.

Treat these as hard QA failures:
- UI on the back of a laptop or monitor
- UI on the bezel, hinge, keyboard deck, outer lid, or device chassis
- floating interface elements that read as accidental placement rather than an intentional holographic concept
- screenshots or product mockups composited onto the wrong device surface

If an image fails this rule, regenerate it with a stricter prompt. Never try to patch it manually.

### Always include the target aspect ratio in the prompt text
Regardless of the model's technical parameters, always include the ratio in the prompt as the first line of defense:
- "16:9 aspect ratio" for landscape blog/article/deck images
- "1:1 aspect ratio" for social square images
- "9:16 aspect ratio" for vertical/story/reel images
- "3:4 aspect ratio" for portrait documents (e.g., two-pagers)

### Unified Prompt Structure
```
[Subject: concrete and specific, what is in the image]
[Style: editorial photography / flat lay / product photo / illustration]
[Mood: calm / bold / warm / professional]
[Background/surface: color or material]
[Composition: shot type and framing]
[Avoid: list aesthetics to exclude]
[Target ratio: e.g. "16:9 aspect ratio"]
```

### Article-Derived Editorial Graphics

When the calling skill is generating an image from article, post, or report content, do not start from a canned scene description. Use this two-stage architecture:

1. Read the actual source content.
2. Derive:
   - `CORE_THESIS`
   - `DOMAIN`
   - `HUMAN_STAKES`
   - `VISUAL_MODE`
   - `EDITORIAL_METAPHOR`
   - `DOMINANT_HIERARCHY`
   - `SECONDARY_ELEMENTS`
   - `AVOID`
3. Use those decisions to write `FINAL_IMAGE_PROMPT`.
4. Render from `FINAL_IMAGE_PROMPT` through the daisy chain.

The stable style grammar can stay consistent across runs, for example:
- premium editorial finish
- orange-led or otherwise topic-appropriate palette
- intricate composition with real visual hierarchy
- agency-quality information design, not template filler

But the subject matter must come from the content itself. The prompt should be able to ingest whatever the article is about and arrive at the right visual concept without the operator hand-authoring the layout in advance.

Hard prompt rules for article-derived graphics:
- Match the metaphor to the article's actual thesis and domain, not to "AI" in the abstract.
- Avoid generic fallback imagery such as circuit boards, glowing robot heads, holograms, cyberpunk control rooms, floating dashboards, or decorative node networks unless the content truly belongs in that world.
- Prefer visual modes such as operating model, ecosystem map, warning system, comparison, field guide, layered system, workflow map, or domain-specific editorial metaphor when they fit the content.
- Demand intricate, expert-level craft. Reject outputs with weak iconography, malformed line work, sparse layouts, or decorative filler that looks autogenerated rather than designed.

## Unified Generation Pattern

1. **PROMPT**: Construct a narrative prompt including the target composition (the aspect ratio and subject framing baked into the prompt, not the pixel dimensions).
2. **SIZE SELECT**: Pick a native-supported size that meets the gpt-image-2 constraints (multiples of 16, max edge 3840, aspect 3:1, 655,360 to 8,294,400 pixels) and matches the target use case as closely as possible. See the Native Dimensions Reference table below.
3. **DAISY CHAIN**: Follow the configured chain and Subscription review above. Only `gpt-image-2` accepts custom sizes that cleanly satisfy the vault-wide 16:9 landscape policy. Older fallback models are limited to preset sizes and must not be used for landscape work that requires compliant 16:9 framing. If a caller requires a size only `gpt-image-2` supports, the chain must be constrained to `gpt-image-2` only and fail hard on unavailability, not silently fall back to a different-shape image.
4. **LOAD**: Load the returned raw bytes into PIL unchanged. Assert the returned dimensions match the requested size. On mismatch, regenerate; do not crop, resize, or pad.

### GPT Image 2 variant (Priority 1, Gold Standard)

```python
from openai import OpenAI
import base64
from io import BytesIO
from PIL import Image

client = OpenAI()  # uses OPENAI_API_KEY env var

response = client.images.generate(
    model="gpt-image-2",
    prompt="your prompt here",
    size="2048x1152",  # Custom size allowed. Both edges multiples of 16, max edge <= 3840, aspect <= 3:1, pixels 655,360 to 8,294,400.
    quality="high",    # Supported: low, medium, high, auto
    n=1,
)

# Load raw bytes; do not post-process beyond loading into PIL.
raw = base64.b64decode(response.data[0].b64_json)
img = Image.open(BytesIO(raw)).convert("RGBA")
if img.size != (2048, 1152):
    raise RuntimeError("Dimension mismatch; regenerate rather than resize.")
img.save("/path/to/output.png", "PNG")
```

### GPT Image 1.5 variant (Priority 2 fallback, portrait or square only)

```python
response = client.images.generate(
    model="gpt-image-1.5",
    prompt="your prompt here",
    size="1024x1536",  # Fixed preset sizes only. Do not use for landscape 16:9 work.
    quality="high",
    n=1,
)
raw = base64.b64decode(response.data[0].b64_json)
img = Image.open(BytesIO(raw)).convert("RGBA")
if img.size != (1024, 1536):
    raise RuntimeError("Dimension mismatch; regenerate rather than resize.")
img.save("/path/to/output.png", "PNG")
```

### Deprecated: crop_and_resize

The previous version of this skill shipped a `crop_and_resize()` helper as the "Golden Rule" for forcing API output into arbitrary target dimensions. That helper is **deprecated and must not be used**. In the deck pipeline (`marketing/create/pitch-deck/scripts/render_engine.py`) the function now raises `RuntimeError` on any call. Any caller still wanting to conform a generated image to a target size should pick a native-supported size instead and regenerate on mismatch.

## Native Dimensions Reference (gpt-image-2)

Every listed size is multiples-of-16 compliant, within pixel-area bounds, and within the 3:1 aspect limit. Use these directly. Do not request non-multiples-of-16 sizes and do not post-process.

| Use case | Width | Height | Ratio | Notes |
|----------|-------|--------|-------|-------|
| Deck slide (native 16:9) | 2048 | 1152 | 16:9 exact | Preferred deck target. Under 2K pixel threshold. |
| Deck slide (alt, smaller) | 1280 | 720 | 16:9 exact | Lower resolution option. |
| Two-pager page | 2544 | 3296 | ~3:4 | Closest 2550x3300-class size with both edges /16 (159x206). |
| Blog/article hero | 1200 | 672 | ~16:9 | 1200/16=75, 672/16=42. Drop-in for 1200x675 targets. |
| LinkedIn post (portrait) | 1088 | 1360 | 4:5 exact | 68x85 on /16 grid. Drop-in for 1080x1350. |
| Twitter/X post | 1600 | 896 | ~16:9 | 100x56 on /16 grid. Drop-in for 1600x900. |
| Instagram feed (square) | 1088 | 1088 | 1:1 | Drop-in for 1080x1080. |
| Instagram Stories/Reels | 1088 | 1920 | 9:16 | 68x120 on /16 grid. Drop-in for 1080x1920. |
| Facebook | 1200 | 624 | ~1.92:1 | 75x39 on /16 grid. Drop-in for 1200x630. |
| YouTube thumbnail | 1280 | 720 | 16:9 exact | Both /16 on the nose. |
| TikTok | 1088 | 1920 | 9:16 | Same as Stories/Reels. |

## Cross-Platform Image Rule (Mandatory)

**Never reuse the same image across platforms with different optimal dimensions.** When content is posted to multiple platforms, generate a separate image for each platform at its optimal dimensions. Each platform's algorithm rewards native dimensions and penalizes non-native ratios via cropping or letterboxing.

For example: a LinkedIn post uses 4:5 portrait (1080x1350). If the same content goes to X/Twitter, generate a new 16:9 landscape (1600x900) image with the same concept adapted for landscape composition. The subject and brand style stay the same; only the composition and dimensions change.

## Storage & Delivery (Mandatory Completion Gate)

- **Vault asset rule:** Inside `__HARNESS_HOME__`, never save generated/downloaded image files outside `x_System/Attachments/`. Do not create image outputs under `Efforts/Work/Create/**/images`, `Efforts/Work/Images`, Inbox, Atlas, Calendar, skills, or assistant folders.
- **Web project images:** Generate directly to the target website repository's required `public/images/` directory only when that repository is outside this vault and the site needs the asset there.
- **Standalone images (everything else):** Generate to `/tmp/` for rendering, then upload the final asset to the approved Google Drive account under `Efforts/Work/Images/`. If a retained local vault copy is needed, store it under `x_System/Attachments/{project-or-date}/`. Restrict Drive access to authorized recipients and return the Drive share link.

**Hard rule: The task is not complete until the Drive link is returned to the user.** Do not stop at `/tmp/`. Do not ask whether to upload. Do not present the local path as the deliverable. Generate, upload, share, return link. Every time.

**Discord review channel posting: review channel only.** After uploading to Drive, post the Drive link to the owner's channel via the Discord API skill (`x_System/Skills/utilities/api/discord-api/SKILL.md`). Always mention the designated reviewer. Include a short description of the image. This is the only channel approved for automatic image posting. If review channel fails, do NOT search for or post to any other channel. Report the failure to the owner and share Drive links in the conversation instead.

## No Year in Image Naming

Never put a year (`2024`, `2026`, "in 2026") in any of the four naming surfaces an image carries: the **media library title**, the **filename**, the **alt text**, or the **caption**. A year dates the asset the moment the calendar turns, and unlike body copy it survives every later refresh, so it is the slowest-rotting thing attached to a page. Name images by what they show, not when they were made: `clickup-alternatives-comparison-table`, not `clickup-alternatives-2026`.

When a source title, listicle heading, or brief hands you a year ("20 Best X for 2026"), strip it before it reaches the filename, media title, alt text, or caption.

Where a date IS genuinely needed for internal tracking, it belongs in machine-readable provenance only: the hero sidecar JSON (`produced_at`, embedded in the WP media description between the sidecar sentinels) and the WP upload date. Never in anything a reader or a crawler sees.

Same principle as the no-hard-price and no-dated-verification rules: state the durable thing, not this month's value.

## QA Checklist

- [ ] No year in the filename, media title, alt text, or caption (evergreen naming rule above)
- [ ] Target composition described in the prompt text (aspect and framing)
- [ ] Size parameter on the model API call is a native-supported size per the Native Dimensions Reference
- [ ] Output loaded directly into PIL, NOT routed through crop_and_resize or any similar helper
- [ ] Output dimensions match the requested size exactly (assert equality; regenerate on mismatch)
- [ ] Subject and text (if any) checked for quality and accuracy before delivery
- [ ] **Background integrity check run programmatically**. For white or cream background assets, all corners and edges must be >= 250 RGB. For dark or colored editorial backgrounds, verify the background is intentional, clean, and artifact-free with no accidental edge contamination, white seams, or cutout halos. Never skip.
- [ ] **Subject clipping check run programmatically** (no edge strip > 2% subject pixels). Never skip.
- [ ] **Physical-realism VISION gate passed (mandatory visual inspection, not just prompt-side).** After the image is generated, actually LOOK at the rendered pixels with a vision pass (Read the image file / vision-model inspect) and reject any physically-impossible or unrealistic positioning of elements before the image is accepted. Failure classes that must be caught and rejected (non-exhaustive): a screen or UI on the BACK / outer lid of a laptop or on the wrong side of any device (for example, a screen on a closed laptop lid), a logo/UI/graphic on a surface that would not physically have one, warped or extra or missing hands/fingers/limbs, mirrored or backwards text or logos, floating or impossibly-placed objects, text/UI where it physically could not appear, duplicated or merged objects, and broken reflections/shadows that read as errors. If it fails, regenerate with a stricter prompt or fall through the model chain; never patch pixels.
- [ ] **Graphics-on-physical-objects check passed**: any printed graphic, grid, diagram, text, logo, or marking on a physical prop (clipboard, notepad, sheet of paper, notebook, whiteboard, card, folder, book, sign, box, shipping label, packaging, poster board) appears ONLY on the correct front writing/printing surface, parallel to the camera, and faces the viewer. Graphics on the back of a clipboard, the reverse side of a sheet held away from the camera, the outside of a closed folder, the back of a sign, or the bottom of packaging fails QA. This rule generalizes the device-UI rule to all physical props.
- [ ] If any QA check fails: regenerate with a stricter prompt under the approved profile. Do not clean backgrounds, threshold pixels, mask, flood fill, or edit generated pixels to force a pass. Do not crop or resize to hide a defect.
- [ ] Final asset stored in the correct external project path, uploaded to Drive, or retained locally only under `x_System/Attachments/`
- [ ] Vault asset guard run if any local vault file was created: `python3 x_System/Assistant/scripts/guard-vault-assets.py --staged`
- [ ] Design audit passed (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit on rendered image; no critical issues)
- [ ] For YourProduct assets: Easter egg check passed (at least one hidden YourProduct detail, named in the report). Canonical rule: `x_System/Skills/marketing/create/reference/product-easter-eggs.md`. **Exception: transparent-background assets carry NO Easter egg stamps.** Cutouts, stickers and mascot assets exported with alpha for placement on a page get no paw print, mascot silhouette or other detached mark; the hosting page carries its egg instead. When a transparent version is cut from an image that had stamps, remove them in the same step.
- [ ] **Transparent-asset stamp check (mandatory on every export with alpha, PNG and WebP both):** `python3 x_System/Skills/marketing/create/image/scripts/check_transparent_stamps.py <files>` must exit 0. It fails on any small opaque island detached from the subject (the stamp signature). Clear flagged stamps to alpha 0, or, if a vision pass confirms an island is real scene content, rerun with `--allow ID` and say so in the report. Removing a stamp from a transparent cutout is the one sanctioned pixel edit here, since the pixels become fully transparent and the subject is untouched.

**Hard rule: Background integrity, subject clipping, the physical-realism VISION gate, and graphics-on-physical-objects QA checks are mandatory on every image. The physical-realism gate is a real visual inspection of the rendered image (look at the pixels), not merely a prompt instruction, and it runs on EVERY generated image regardless of the calling skill. They must be run after loading the raw bytes, without any crop, resize, or pixel manipulation in between. If the calling sub-skill defines its own QA checks, those run IN ADDITION to these base checks, not instead of them. Never deliver an image that has not passed all required checks. On any failure, regenerate; never post-process to force a pass.**

## Brand-Character Reference-Conditioning for a YourProduct Mascot

**EVERY YOURPRODUCT IMAGE STARTS FROM A FILLED SCENE DIRECTION.** Before rendering YourProduct, fill the scene direction in `marketing/create/image/product/SKILL.md`: their thought, emotion, face, gaze, attention, sitting or standing, posture, body language, each paw, their height against the people and objects in the room, each person's attention on them, how the interaction works, and what holds up every prop. Render with `dash/scripts/product_scene.py generate`, which refuses an incomplete direction and runs a two-sample scene judge (physics included) after the anatomy gate. A free-text `--scene` straight into `generate_character.py` is no longer the YourProduct path.

When generating an image of a recurring BRAND CHARACTER or mascot, do NOT generate from a text prompt alone (it drifts off-model). Feed the real brand-guide example image(s) into gpt-image-2 as SOURCE via the OpenAI image EDIT endpoint so the output is the exact same character.

YourProduct (the brand mascot): brand example refs live at `x_System/Attachments/product-brand-refs/` (`product-v2-fullbody-ref.png` is the canonical Character Bible V2 full-body source, upright on two legs; the full V2 logo, icon and avatar kit is in `x_System/Attachments/product-brand-v2-kit/`). Generate with `client.images.edit(model="gpt-image-2", image=[open(ref,"rb")], prompt=PRESERVE_CLAUSE+SCENE, size="2048x1152", quality="high", n=1)`. gpt-image-2 edit does NOT accept `input_fidelity` (omit it); custom 16:9 sizes ARE accepted. Lead the prompt with an explicit PRESERVE clause (keep the identical colours, outline, eyes, face, ears and body shape of the reference; do NOT redesign), then the new pose/scene. Verify the output matches the reference (same character) before delivering. Full detail and prompt template: `marketing/create/video/production/remotion/product-video/SKILL.md` ("YOURPRODUCT CHARACTER IS REFERENCE-CONDITIONED" P0 rule).

**YourProduct images carry no overlay.** YourProduct social images (banners, headers, covers, posts, stories, video call backgrounds) ship as clean art with no text panel, tagline box, logo, logo pill or URL on top, unless the owner asks for one on that asset. Detail: `marketing/create/image/product/SKILL.md` "No overlays on YourProduct images".

**Default YourProduct art style.** If YourProduct has an approved character style, use the owner's canonical brand style reference for every character image. `generate_character.py` feeds it as a second reference automatically. Detail: `marketing/create/image/character/SKILL.md` "DEFAULT ART STYLE" and `Efforts/YourProduct/Brand/YourProduct - Default Art Style.md`.

**YOURPRODUCT BLUE HEX LOCK.** "YourProduct blue", "core YourProduct blue", "yourproduct blue" or "brand blue" in any YourProduct character, mascot, teaser or social graphic (coat, background, field, text) means the Character Bible V2 azure `#429DFF` (https://pages.example/your-page/), with deep blue `#0069DB` and ink `#01111E` as its companions. Never use the older mascot-spec `#1F8FFF` for these. Before delivery, sample a background pixel of every exported size and confirm it reads `#429DFF` in the PNG master. Website and UI colours in `Efforts/YourProduct/Brand/YourProduct - Color System.md` are separate and unchanged.

**BRUSH-INKED STYLE LOCK (P0).** Use the approved illustration style consistently. Every YourProduct render in every context (thumbnails, headshots, comics, video UI frames, social, deck art, ads) uses the approved brush-inked style. Acceptance test: bold contour ink lines of even weight, flat limited palette (brand blue, cream ground, one accent), no gradients, no drop shadow, no sheen, no 3D, no photoreal, no generic cartoon softness. Always use image-to-image generation with an approved style reference or its upright heroic variant from the brand library, plus the identity reference `product-v2-fullbody-ref.png`. Prompt recipe: describe the approved visual characteristics and respect provider moderation decisions; include an explicit dog silhouette clause (long low body about three times longer than tall, short stubby legs) or renders drift to a generic round puppy; state brand blue by hex; explicitly ban drop shadows, gradients and sheen. QA: any drift to generic cartoon, 3D, soft shading or gradients is a defect, regenerate. IP steer: no bow tie, no red cape on the blue body, no shield or diamond chest emblems, no red-and-blue hero schemes, no tan patches, no upright pointed ears, soft chest tone only. Detail: `marketing/create/image/character/SKILL.md` "BRUSH-INKED STYLE LOCK" and `Efforts/YourProduct/Brand/YourProduct - Default Art Style.md`.

**YOURPRODUCT IS AN ANTHROPOMORPHIC BIPEDAL CHARACTER.** Every YourProduct image, in every style and context, shows YourProduct standing or moving upright on two legs with a human-like posture, two arms with paws used as hands, never on all fours, never as a quadruped, sitting-dog or lying-dog pose. This also binds EXPLORATORY work: new YourProduct direction options, breed lineups, colour studies and "not the current YourProduct" concept sheets are candidate YourProduct characters, so every figure on them is bipedal and anthropomorphic. Never write "real dogs on four legs" or "natural canine anatomy, no human poses" into a YourProduct prompt. Put an explicit BODY PLAN clause in every prompt ("stands upright on two legs like a person, two arms with paw-hands, never on all fours, never a quadruped") and pass an upright reference (use an approved proportion sheet when exploring younger-looking characters). QA: any figure on four legs is a defect, regenerate. Check the body plan on a sample before generating a full direction sheet.

**NEVER MIX OLD AND NEW ART STYLES IN ONE ASSET OR PAGE VERSION.** When a new YourProduct character or style is being trialled for a new version, every asset in that version is rendered entirely in the new style: the character AND the scene, props, effects and background. Never composite the new character into an old-style scene, never add outlines to make a new-style figure fit an old comic plate, and never leave old-style illustrations (props, mascots, decorative art) on a page version that shows the new character. Use old assets only as layout or composition references and say so in the prompt. Real text, brand logos, UI screenshots and photos are composited as clean overlays, not drawn by the model, and are not 'old style'. Before delivering a page version, audit every image on it for leftover old-style art and regenerate or list each one. For example, regenerate the entire scene when moving from flat comics to 3D illustration.

**MATCH THE REFERENCE STYLE'S EYES, AND VARY EYES ACROSS A SET.** Eyes are the strongest style signal. When a request says "in this style", study the reference's eye design specifically (shape, size relative to head, lid coverage, lash line, iris and white ratio, number of catchlights, brow treatment) and write it into the prompt in words. Feed a face close-up crop from the reference as its own image-to-image input, and tell the model to ignore the eyes in any character or concept-sheet reference, because those references pin their own eye design onto every output. Never put a fixed eye phrase such as "big glossy expressive eyes" in a shared base prompt for a multi-character set: give each character its own iris colour, eye shape and lid/brow expression. For example, a character sheet with round, glossy eyes can override a style reference with almond-shaped, half-lidded eyes and a single catchlight. Correct this with face-crop references and individual eye briefs. **Ears too.** The same pinning happens with ears: a character-sheet reference plus a breed word like "dog" or "floppy ears" gives every figure the same long drop ear at the same height. For any multi-character set, write a per-character ear brief covering shape (rounded, pointed, folded, rose, bat, button, long drop, feathered), size (tiny to oversized), set position (high, low, wide) and carriage (flat to the head, swept back, sticking out, one up one down), and do not feed a sheet whose ears you do not want copied when generating the set. Keep ear variations within the approved silhouette, such as floppy ears hanging close to the head. If the brief excludes spots, avoid spotted coats, clothing and reference images. For two-tone coat studies, vary the placement of markings while respecting the approved palette. For a recurring emblem, specify its placement, material, lighting and excluded treatments. Keep the approved colour fixed while testing permitted variations in size and shape. Test alternate symbols only when approved. Feed a crop of the approved emblem as its own reference and check that every character shows it clearly.

**3D AND CINEMATIC RENDERS KEEP MASCOT IDENTITY, NEVER A PUPPY.** When a YourProduct render is allowed to depart from the default illustration style for a 3D or cinematic look (only on explicit request), YourProduct is still a PERSON-LIKE MASCOT CHARACTER, not a pet: stylised toy-like plush surface with no realistic fur strands or real-dog anatomy, the canonical simplified head, oversized round eyes, canonical floppy ears and paws, always UPRIGHT on two legs (never on all fours, never a sitting-dog or lying-dog pose, never paws on a table edge), DRESSED in a scene-appropriate outfit, paws used as hands, height of a short adult (about shoulder height), and humans treat them as a peer (talk, work, high-five, share at eye level), never pet, feed, carry or look down at them. Use an approved 3D scene as the reference for the look and pass it as a second image-to-image anchor ("copy how YourProduct is built and rendered, ignore the costume and setting") alongside the canonical b05 proportion reference. Check for pet-like framing before approving a cinematic scene. Puppy-read comes from pet framing (scale, nudity, posture, interaction), not just fur texture; fix all four.

**FOUNDER-RIFF ELEMENTS ARE FOUNDER-SPECIFIC.** When YourProduct is riffing on a named founder or archetype, every prop, creature, vehicle and background element in the frame must be something that founder is actually known for. Never carry a motif over from another founder's set because it worked there. Verify the relevance of props such as server racks, clothing and office furniture. Avoid private family details. Before writing a founder-riff prompt set, list that founder's elements from research and build only from that list; if a shared clause (like a puppy or robot descriptor) exists in a previous script, delete it rather than reuse it. Review shared prompt clauses for accidental carryover before rendering a batch.

**EMOTIONAL EXPRESSIONS, FULL SCENES, AUDIENCE SETTINGS.** Three standing preferences for every YourProduct image. (1) Any sad, pleading, lovesick or otherwise emotional YourProduct gets AGGRESSIVELY CUTE PUPPY EYES: eyes noticeably bigger than the front reference, huge, glossy and watery, two or three large white shine highlights each, tears pooling on the lower lid, brows tilted up in a pleading arch, a small trembling lip. Exaggerated but on model. Feed `x_System/Attachments/product-character-bible/B07-sad-downcast.png` as an extra image-to-image reference and spell the eye recipe out in the prompt. (2) YourProduct images are FULL ILLUSTRATED SCENES edge to edge, never YourProduct on a white, cream or plain background. The only exception is a transparent asset that was explicitly requested (which also carries no Easter egg stamps). Say so in the prompt; a plain-ground render is a defect, regenerate. (3) MATCH THE SETTING TO THE AUDIENCE'S INDUSTRY. Images made for a campaign, email or prospect use settings from that audience's world, for example property management scenes (rental house with a yard sign, leasing office, apartment hallway, maintenance requests, move-out truck) for a property management audience. Check the setting, expression and background against the campaign brief before generating the full set.

**SCENE QA BEFORE AN IMAGE COMMIT.** The image commit gate (`image-qa-gate-hook.sh`) needs a fresh PASS report. Full illustrated scenes use `python3 x_System/Scripts/image-qa-wrapper.py --qa-only --scene <img> [<img> ...]`, which checks art reaches every edge, the frame is not blank, and the long side is at least 1024 px. Cutouts on white keep the plain `--qa-only <img>` check. Scene mode fails a white-background cutout, so neither mode can pass the other kind.

**OPTIONAL YOURPRODUCT IMAGE GALLERY.** Gallery updates and link sharing are off until the owner enables them. If approved, add each batch of YourProduct character images to the configured owner-pages gallery in the delivery turn and share the live link with the approved audience. Example page: `__HOME__/Websites/owner-pages/src/pages/example-page/index.astro` (example URL `https://pages.example/your-page/`). Mechanics: convert every frame to webp in `public/product-character-imgs/` (`<prefix>--NN.webp` full at 1536 max side, `<prefix>--NN-t.webp` thumb at 420 square or 640 landscape), add a new `<section>` at the top of `<main>` with a title, count, one-paragraph note and a `.grid` of `.card` figures, add the TOC entry, bump the header image count, commit in that repo (images are committed there, never in the vault repo), then deploy only with the owner's approval using `./deploy.sh` and curl the page plus a sample of the new image URLs for HTTP 200. Include rejected or superseded versions only if the owner approves sharing them, and label them clearly.

Add "no sweater or knitwear" to every YourProduct prompt. A request for N variations means N genuinely different concepts (outfit or prop, setting, pose, expression, lighting), never small tweaks of one idea.

**FOLLOW THE CHARACTER GUIDE.** Use the owner's approved character guide to determine which props, foods, and drinks are appropriate for YourProduct. Avoid references or storyboard frames that conflict with the guide, because models may copy those details. Apply new character rules to existing assets only with the owner's approval.

**YOURPRODUCT EASTER EGGS ARE INTEGRATED, NEVER FLOATING.** The egg is part of the picture: a paw print or mascot silhouette formed by a flower, cloud, shadow, tattoo, fabric pattern, coffee stain, sign or similar scene element. Never a floating standalone mark, never a stamp on a plain background. Plan the scene so there is somewhere to hide it. QA counts anatomical paws only; `character_qa.py` excludes paw-print egg motifs from the paw count, so never strip an egg to pass the paw check.

**OFFICIAL BIBLES AND GUIDES ARE CLEAN FINAL ARTIFACTS.** Any page marked official (a character bible, brand guide, style guide or its spec JSON) shows only the canonical final assets and rules. No retired, superseded, old or rejected assets, no version-switcher navs, no approval dates or "replaced by" notes, no excluded-styles lists, no version history. The audit trail lives on the progression gallery and in the vault, never on the official page. Check for retired asset cards and version navigation before publication.

**OPTIONAL IMAGES-FIRST GALLERY LAYOUT.** If the owner chooses this layout for YourProduct character pages on owner-pages, each page imports `src/components/ImagesFirst.astro` and places `<ImagesFirst />` just before `</body>`. It collapses every long text block into a closed "Show notes" fold, clamps long captions to two lines, and keeps titles, dates and short captions visible. When adding a batch, keep the note short and let the component fold it; never add text that renders open above the images. Include the component from the first publish on new pages using this layout.

**Use the character sub-skill for this.** `marketing/create/image/character/SKILL.md` wraps the method above into `generate_character.py` (reference-conditioned generate + auto-regenerate) plus a mandatory anatomy/consistency QA gate, `character_qa.py`. Headline P0 QA check: a character image must NEVER have more than four paws (`paw_count > 4` is a hard fail that auto-regenerates). The gate also catches extra/missing limbs, extra eyes, malformed face, duplicated/merged parts, and off-model drift. Run it on every generated character image before accepting.

## Related

- Ideogram API skill: `x_System/Skills/utilities/api/ideogram-api/SKILL.md`
- Gemini API key: retrieve through the configured secret manager.
- OpenAI API key (FALLBACK provider): retrieve through the configured secret manager.
### Provider audit log (regression guard)

Every generation records which provider actually served it:

```
x_System/Assistant/logs/image-provider.log
ts \t host \t provider \t model \t caller \t detail
```

A line with `provider=openai` means that generation used the OpenAI
fallback provider. Check for silent fallback with:

```
grep -c openai __HARNESS_HOME__/x_System/Assistant/logs/image-provider.log
```

Callers write it via `image_provider.log_provider(provider, caller=..., detail=...)`.
REST-style callers that cannot use the openai SDK use
`image_provider.azure_rest_generate(prompt, size, quality)` for the Azure-first leg.

Additional Azure-first call sites: `generate_hero_b1.py`
(the illustration service stays primary, with Azure ahead of
OpenAI in the fallback order), the `create_*_page.py` image functions,
`regenerate_compiled_inline.py` (logging), `twitter-image-gen-v2/v3`.

Check legacy scripts that pin a specific model, such as
`gpt-image-1.5`, against the models available on the configured provider before they are
deployed. Include manually triggered scripts in provider and cost audits.

- Azure OpenAI (PRIMARY provider): retrieve the key and endpoint through the configured secret manager. See Provider Routing above.
- Web images: the relevant web project's `public/images/` directory, if configured
- Parent: `marketing/SKILL.md`

[[Work]]

## Pre-Upload Dimension Verification (moved from CLAUDE.md)

Before uploading any image to WordPress, Drive, or any external service, verify:

1. The file exists and is non-zero size.
2. Dimensions match the expected output (e.g. 1920x1080 for YourCompany blog headers, 1080x1350 for LinkedIn, 1200x675 for a landing-page hero).
3. Aspect ratio was not distorted by resizing.

Use Python to check programmatically:

```bash
python3 -c "from PIL import Image; img=Image.open('path'); print(img.size)"
```

Never upload a resized thumbnail as a hero image.

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.

## Open issues

- **Photo share cards have their own QA mode.** For 1200x630 photo cards run `python3 x_System/Scripts/image-qa-wrapper.py --qa-only --share-card <img> ...` before committing. It writes the report the commit gate reads. `--scene` fails these cards because the text side of the photo is plain on purpose. The share-card mode looks for a real border (a flat band ending in a straight seam). Validate with clean cards and copies with deliberately added borders.
- **Match the image QA gate to the asset type.** Require a genuine `overall: PASS` report under 30 minutes old before committing images or uploading media. Keep validation separate from generation. Check that the QA wrapper uses supported dependencies, preserves the original pixels and applies background checks appropriate to the asset type. Run `character/scripts/character_qa.py` inside `generate_character.py` for character images. Have each measurement-only validator write the hook's report from its actual verdict. Never hand-write a PASS report. Verify that the gate covers every supported image format and publishing destination.

## Taste checkpoint

**Variations and the owner's pick.** When the owner asks for this asset to be made, run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium image --property <property> --job "<job>" --caller image` (add `--level flagship` for flagship work), make one variation per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Then ship the picked one under this skill's own rules. Skip when they ask for exactly one version, for content-only edits and for unattended crons. Detail: `marketing/taste/SKILL.md` "Variations and the pick".

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
