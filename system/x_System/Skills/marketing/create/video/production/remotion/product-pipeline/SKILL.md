---
name: video-pipeline
description: End-to-end product video production using Remotion + ElevenLabs/xAI TTS. Script, voice, render, publish. Includes the YourCompany Illustrated extension (yourco-illustrations stills + Veo clips inside Remotion scenes).
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent
argument-hint: "explainer", "feature Claims FNOL", "usecase Underwriting", "illustrated <topic>"
version: 1.3
last_updated: 2026-09-05
lane: production
engine: remotion
look: product-pipeline
---

# Video Pipeline

## Current production guidance

Before scripting or composing, read `../../../reference/script-writing-system.md`, `../../../reference/format-slate.md` and, for launch/hype/explainer work, `../../../reference/launch-production.md`. The newer canonical guidance resolves older PAS, palette, opening and editorial-cut defaults below. Preserve engine-specific mechanics and QA.


> [!important] Product lineup lock: include only currently active products in video scripts, visuals, and narration; check your positioning doc before scripting so deprecated products are excluded.

Produces branded product marketing videos from a brief or feature description. Outputs ready-to-publish MP4 files for X, YouTube, LinkedIn, and other platforms.

Repo: `<remotion-project-directory>/`

## Dependencies

- `x_System/Skills/marketing/channels/social/blotato-post/SKILL.md` - Blotato publishing (post-render)
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md` - FFmpeg post-processing reference
- ElevenLabs API key in keychain (`elevenlabs-api-key`)
- xAI API key in keychain (`xai-api-key`) (fallback)

## Workflow

### Phase 1: Script (WRITE)

Generate a structured narration script following these rules:

**Legacy PAS timing reference, not a default script template:**
1. **Hook** (0-3s, ~12 words): Open with viewer's pain, NEVER with company name/logo. Use one of: pain-first, contrarian stat, result tease, or question.
2. **Problem** (3-20s): Amplify the cost of inaction. Use stats and emotional resonance.
3. **Solution** (20-45s): Show the product in action. Longest section.
4. **Proof** (45-55s): One stat, one quote, or one before/after.
5. **CTA** (55-60s): One clear action. End with URL.

**Pacing rules:**
- Target 140-150 WPM for explainers, 130 WPM for complex topics
- 60s script = 140-160 words total
- 90s script = 210-240 words total
- Insert pattern interrupts every 10-20s in first 30s, every 25-40s after
- Add 0.5-1s pause after key statements (note in script as `[pause]`)
- Never sustain fast pace beyond 5 minutes

**Output:** JSON file at `scripts/narrations/{slug}.json` with segments:
```json
{
  "composition": "CompositionId",
  "title": "Video Title",
  "duration": "90 seconds",
  "segments": [
    {
      "id": "01-hook",
      "scene": "Hook",
      "text": "Narration text here.",
      "duration_sec": 5,
      "visual_direction": "Stat counters animate in. Dark bg, cyan accents.",
      "pattern_interrupt": false
    }
  ]
}
```

### Phase 2: Voice (GENERATE)

Generate voiceover audio using the voice generation script.

**Provider priority:** ElevenLabs (default) > xAI (fallback)

**ElevenLabs settings (production):**
- Model: `eleven_multilingual_v2`
- Stability: 0.55 (below default for natural variation)
- Similarity boost: 0.6
- Style: 0.2
- Speed: 1.0 (never accelerate)

**Command:**
```bash
cd <remotion-project-directory>
npx tsx scripts/generate-voice.ts --script scripts/narrations/{slug}.json --out public/audio/{slug}/
```

**Audio quality checks:**
- Verify each segment generated successfully
- Check file sizes are non-zero
- Total audio duration should match expected script duration (within 10%)

### Phase 3: Compose (BUILD)

Build or update the Remotion composition. Every composition must follow these rules:

**Animation rules (MANDATORY):**
- NEVER use CSS transitions or CSS animations (they don't render in Remotion)
- NEVER use Tailwind animation classes
- Use `spring()` for ALL motion. Linear interpolation looks robotic.
- Use `staticFile()` for all asset references
- Max 2-3 animation hooks per scene (over-animation kills clarity)

**Spring presets:**
| Feel | Config | Use for |
|------|--------|---------|
| Smooth | `{ damping: 200 }` | Subtle reveals, fades |
| Snappy | `{ damping: 20, stiffness: 200 }` | UI elements, cards |
| Bouncy | `{ damping: 8 }` | Playful, attention-grab |
| Heavy | `{ damping: 15, stiffness: 80, mass: 2 }` | Dramatic reveals |
| Aggressive | `{ damping: 30, stiffness: 300, mass: 0.8 }` | Linear/Vercel snap |

**Scene transitions:**
Use `TransitionSeries` from `@remotion/transitions` with:
- `fade()` + linear timing for contemplative breaks
- `slide({ direction: "from-right" })` + spring timing for energetic entries
- `wipe()` for dramatic reveals
- Transition duration: 10-20 frames at 30fps
- Add 0.5s audio delay on incoming scenes to prevent overlap during transitions

**PERSISTENT-HOST OVERLAY: ONE host node mounted ABOVE the `TransitionSeries`, never per-beat duplicates (P0, locked after video batch review):** any floating host node (the Claude / Codex node, or any floating agent/app presence) that spans multiple beats MUST be rendered as ONE single persistent overlay mounted ABOVE the `TransitionSeries`, at the COMPOSITION level (a single `PersistentFloatingHost` component), with a SINGLE deliberate entrance, smooth eased glides between positions across the beats, and a SINGLE exit. You may NOT mount per-beat duplicate host instances INSIDE separate `TransitionSeries` beats: two duplicate hosts in adjacent beats CROSSFADE into each other at the beat cut, so the host visibly fades from one floating piece to another and clips/pops in and out. Because the persistent overlay lives OUTSIDE the `TransitionSeries`, it never participates in a beat crossfade, so there is only ever one host on screen and it simply glides. Drive its left/top/caption/opacity from the absolute composition frame. Verify frame-by-frame across every beat CUT: exactly one host node, no second copy fading in, no clip/pop at any boundary. Canonical source + reference implementation (`YourCoFeatureDemo60.tsx` in side-project-videos): the "PERSISTENT-HOST OVERLAY" P0 rule in `x_System/Skills/marketing/create/video/production/remotion/product-video/SKILL.md`.

**SMOOTH MOTION, never jolting or flickering (P0, locked after video batch review):** every transition and every on-screen change must read SMOOTH, never jolting, jumpy, or flickering.
- Transitions between scenes/beats are SMOOTH, never abrupt or jarring (eased fades / cross-dissolves, no hard jump cuts that snap the layout).
- NEVER abruptly change an element's SIZE or LAYOUT between or within beats (e.g. a screen/window UI suddenly getting taller/longer, a panel jumping wider, a card resizing in one frame). An instant size/layout jump reads as a FLICKER. Either animate any size/layout change with an eased tween, or keep the size CONSISTENT (use a fixed height for growing content) so it does not change at all.
- Keep element sizing CONSISTENT ACROSS BEAT BOUNDARIES: a window/panel/card that appears in two adjacent beats must be the same size on both sides of the cut, so the crossfade does not show it snapping bigger/smaller.
- The host node keeps CONSISTENT positioning and is NEVER allowed to clip/pop in or out mid-video: it enters once, glides smoothly, exits once (per the persistent-host overlay above), and at no mid-video frame does it hard-cut, jump, or flicker.

**Visual design rules:**
- Dark background (`#020617`) with subtle grid/glow (side-project brand)
- Limited palette: 2-3 colors max. Cyan (#22d3ee) for accents, white for primary text.
- Only animate what matters. Moving elements attract attention over static ones.
- Generous whitespace. Crowded frames lose the viewer.
- Stagger cascade: 3-8 frames between items at 30fps
- Primary elements get spring emphasis; supporting elements fade passively

**Typography scale (MANDATORY, nothing below 28px):**

Videos are viewed on mobile at ~350px wide (5.5x compression from 1920px). Every text element must remain readable after compression.

| Element | Min Size | Weight | Tracking | Font |
|---------|----------|--------|----------|------|
| Scene title / headline | 64-120px | 700 | -0.03em | Sans |
| Scene subtitle | 40-56px | 600 | -0.02em | Sans |
| Body / chat messages | 36-48px | 400-500 | normal | Sans |
| UI labels, field names | 28-32px | 500-600 | 0.02em | Mono |
| UI values, data | 32-40px | 500 | normal | Sans |
| Stat / metric values | 56-80px | 700 | -0.02em | Sans |
| Stat labels | 24-28px | 500 | 0.04em | Mono |
| Tags / badges | 24-28px | 500 | 0.03em | Mono |
| CTA button text | 36-48px | 600 | normal | Sans |
| Smallest allowed element | 24px | any | any | any |

Never render text smaller than 24px. If it doesn't fit at 24px, remove it or simplify the layout.

**Layout density rules (MANDATORY):**
- Max 2-3 visual elements per scene. One hero element + 1-2 supporting.
- Prefer full-width single-focus layouts over split-panel/multi-column grids.
- If a scene needs a 2-column layout, each column gets max 3-4 items.
- Never show more than 4 chat messages in a single frame.
- Never show more than 4 data rows in a single frame.
- If content exceeds density limits, split into multiple faster scenes (3-4s each).
- One big idea per scene, not multiple competing elements.

**Safe zones (MANDATORY for social media):**
- Top: 100px clear (platform UI overlays)
- Bottom: 120px clear (navigation, progress bar)
- Left/Right: 80px padding minimum
- Center the primary content vertically with these margins applied.

**Scene duration targets:**
- Simple scenes (stat, headline, CTA): 3-4s
- Medium scenes (UI mockup, single interaction): 5-6s
- Complex scenes (multi-step workflow): 7-8s max
- Never exceed 8s for a single scene. Split longer content.

**Engagement techniques to include:**
- Stat counters that animate up to target values
- Word-by-word or line-by-line reveals (staggered springs)
- Before/after split comparisons
- Numbered workflow steps with slide-in animations
- Gradient bars as visual anchors between sections
- Logo mark at intro and CTA (never in between unless pattern interrupt)

**Composition architecture:**
- Each scene is a separate `Sequence` or `TransitionSeries.Sequence`
- Scene components receive only their data, never global state
- Timing config as centralized constant (single source of truth)
- `calculateMetadata` for dynamic duration based on audio length when available

### Phase 4: Render (OUTPUT)

```bash
cd <remotion-project-directory>

# Preview (first 2 seconds)
npx remotion render src/index.ts {CompositionId} out/preview-{slug}.mp4 --frames=0-60

# Full render
npx remotion render src/index.ts {CompositionId} out/{slug}.mp4
```

**Quality checks before delivery:**
- Verify output file exists and is non-zero
- Check file size is reasonable (1-10MB for 60-90s at 1080p)
- Render a few sample frames to verify visual correctness
- Verify audio syncs with visuals (if audio track included)

**Post-processing (optional, for file size):**
```bash
ffmpeg -i out/{slug}.mp4 -crf 28 -preset slow out/{slug}-compressed.mp4
```

### Phase 5: Publish (DELIVER)

**Every finished video, and every revised version of it, MUST be posted to the owner's channel with the MP4 attached.** No exceptions, no "will post later". If the MP4 exceeds Discord's ~10MB upload cap, compress first (`ffmpeg -crf 28 -preset slow`) and post the compressed copy. Verify the send returned a real message id; a blank content echo with `id: unknown` means the send silently failed, re-send and confirm. Include:
- The MP4 file
- The narration script (text summary)
- Duration and file size

After approval, publish via the video-post skill (`x_System/Skills/marketing/channels/social/blotato-post/SKILL.md`).

### Phase 5b: Archive to the owner's approved storage location (external uploads off until enabled)

**The final delivery gate applies to Remotion too.** Before any archive upload, catalog update or video post, obtain the owner's approval and run `python3 x_System/Skills/marketing/create/video/_contracts/scripts/final_delivery_gate.py <remotion-project-directory> <master.mp4> --composition <Id> [--discord <copy.mp4>]` and require exit 0. It writes the stamp the upload and post helpers require.

**Every finished YourCompany feature video MUST also be archived to Google Drive so the organized library stays current**. After the render passes QA and is posted to Discord, upload one canonical copy to the `Remotion Videos` folder (root id `GOOGLE_FILE_ID`) in the work (you@company.example) Marketing shared Drive, inside the `YourCompany Feature Videos` subfolder (`GOOGLE_FILE_ID`).

- NAMING: a clear `<use-case> + <aspect ratio>` filename (e.g. `YourCompany vendor review 16x9.mp4`), the final canonical render only (never preview/WIP/version scratch files).
- ONE canonical copy per use-case + ratio: if you re-render that same use-case, REPLACE the prior Drive copy (delete the old file or overwrite the name), do not pile up versions.
- Use the vault Google Drive API skill (`x_System/Skills/utilities/api/google-drive-api/SKILL.md`), NEVER Zapier MCP. This folder is the pre-confirmed canonical home for YourCompany feature videos, so it does not need a fresh search each time, but any OTHER Drive destination (a different product, a one-off asset) must be picked per the search-before-create rule in `x_System/Skills/utilities/api/google-drive-api/routing.md`. Upload it with:

```bash
python3 x_System/Skills/utilities/api/google-drive-api/scripts/drive_upload.py --account work --file "out/{slug}.mp4" --name "<use-case> <ratio>.mp4" --parent YOUR_FOLDER_ID
```

- VERIFY the upload landed: re-query the subfolder and confirm the file is present with a non-zero size:

```bash
x_System/Scripts/gws-acct work drive files list \
  --params '{"q":"'\''GOOGLE_FILE_ID'\'' in parents and trashed=false","fields":"files(id,name,size)","supportsAllDrives":true,"includeItemsFromAllDrives":true,"corpora":"allDrives"}'
```

Subfolder map (for reference): YourCompany feature videos -> `YourCompany Feature Videos` (`GOOGLE_FILE_ID`); YourProduct demos -> `YourProduct Demo Videos` (`GOOGLE_FILE_ID`); YourProduct concept explorations -> `YourProduct Concept Explorations` (`GOOGLE_FILE_ID`). Out of scope: HyperFrames renders (different framework) do not archive here.

## Music Selection

YourCompany videos draw background music from the approved Drive-backed library, not ad-hoc local files.

> **Preferred signature track for YourCompany feature/demo videos.** Before standardizing on a viral or commercial song as the signature background track for YourCompany feature/demo videos, verify its licensing status. Document the source reference and identify the rights holder before adopting any clip discovered on social media. Confirm track identity and attribution through official credits rather than relying only on social-platform sound labels. Licensing caveat: a viral TikTok/commercial track is almost certainly not cleared for use in public YourCompany marketing videos, so a licensed/cleared version or a royalty-free soundalike will likely be needed, added as an approved library track (see buckets below) rather than dropped in ad hoc. Do not wire this in until a cleared source is sorted.

> **Keep separate YourProduct and YourCompany music libraries isolated when configured (P0).** This YourCompany library is for YOURCOMPANY videos ONLY. The YourProduct demo videos (the `product-video` skill, `src/product-concepts/`) use their OWN separate YourProduct fun rotation (`PRODUCT_BGM` / `productRotationTrack` in `src/themes/product.ts`). A YourCompany composition must NEVER import or reference `PRODUCT_BGM` / `productRotationTrack`, and a YourProduct composition must never pull from this YourCompany library. The YourCompany music constants are also encoded as `YOURCO_BGM` in `src/themes/yourco.ts`. Whichever family, the music must cover the FULL video duration with no silent gap: use `loop` and trim any dead fade-out tail at source with `endAt` (see `YOURCO_BGM` for which tracks sustain energy vs which to avoid), then verify continuity with per-segment `volumedetect` + `silencedetect`.

**Library location:**
- Drive folder: `Marketing (shared drive) / Video Music Library /` with bucket subfolders `Upbeat`, `Demo`, `Calm`, `Cinematic`
- Folder URL: https://drive.google.com/drive/folders/GOOGLE_FILE_ID
- Metadata sheet (single source of truth): `YourCompany Video Music Library Index`, ID `GOOGLE_FILE_ID`
- Local mirror of MP3s: `<remotion-project-directory>/public/audio/music/NN-<slug>.mp3` (already on disk)

Use the current music library to determine which tracks the owner has approved in each category (Upbeat, Demo, Calm and Cinematic).

**Selection helper:** `<remotion-project-directory>/scripts/select-music.py`

**Workflow per video:**

1. Decide the target bucket from the video's mood:
   - **upbeat** for launches, hype, LinkedIn openers, dashboard reveals, integrations parades
   - **demo** for product walkthrough VO beds (mellow, sits under narration)
   - **calm** for thoughtful, reflective, wellness-adjacent reveals
   - **cinematic** for MCP-tier announcements, company-level vision videos
2. Run the picker with the bucket, optional BPM hint, target duration, and the video slug. The slug is required for anti-repetition tracking.
3. The picker returns a top pick plus 2 alternates with full Drive URLs and local paths.
4. After the render commits to a track, run `select-music.py --commit` so the sheet's `times_used` / `last_used_video` / `last_used_date` get updated.

**Example calls:**

```bash
# Pick a track
python3 <remotion-project-directory>/scripts/select-music.py \
  --bucket upbeat --bpm 120 --duration 60 \
  --video-slug yourco-mcp-launch --top 3 --manifest

# Commit the chosen track after rendering
python3 <remotion-project-directory>/scripts/select-music.py \
  --commit --video-slug yourco-mcp-launch --track-slug citylights-synth
```

**Scoring formula (lower is better):**

```
score = bpm_distance + duration_penalty + tuned_for_bonus + repetition_penalty

bpm_distance      = abs(track.bpm - target_bpm) / 10
duration_penalty  = max(0, target_duration - track.duration) * 2
tuned_for_bonus   = -5 if any keyword in video_slug matches the track's tuned_for text
repetition_penalty:
  times_used * 1.0
  + 50 if last_used within 14 days (anti-repetition window)
  + 100 if the same video_slug last used this track
```

Tracks marked `approved=FALSE` or `retired=TRUE` are skipped. Tracks in the wrong bucket are skipped.

**Override path:**
If the owner specifies a track by slug in the brief (e.g. "use citylights-synth"), skip the picker entirely and `--commit` directly to record the usage.

**Theme integration:**
YourCompany videos use the Clean Kinetic theme (logo bookends, real integration logos, white/YourCompany Blue palette). The music library complements this visual theme: upbeat for energetic feature reveals, calm and cinematic for restrained big-moment announcements. See the `YourCompany Theme` section below for the visual rules.

## Format Presets

| Preset | Dimensions | Use |
|--------|-----------|-----|
| Landscape | 1920x1080 | YouTube, LinkedIn, website |
| Portrait | 1080x1920 | Shorts, Reels, TikTok |
| Square | 1080x1080 | Instagram feed, X |

For multi-format output, render the same composition at different presets. Adjust layout components to be responsive (use `useVideoConfig()` for dimensions).

## Composition Templates

| Template | Duration | Scenes | Best for |
|----------|----------|--------|----------|
| ProductExplainer | 20s | Intro, Problem, Solution, Features(3), CTA | Quick product overview |
| FeatureSpotlight | 15s | Intro, Before/After, Key Points(4), CTA | Feature launches |
| UseCaseWalkthrough | 18s | Intro, Steps(4), Outcome, CTA | Demo/tutorial |
| ExampleExplainerFull | 90s | Hook, Problem(2), Shift, Intro, Product, Use Cases, Proof, CTA | Full explainer |
| **YourCoInsurance** | **37s** | **Logo Drop, Headline, Checklist, Flow Diagram, Agent Chat, Conditional Logic, Integrations, Metrics, Logo Snap** | **YourCompany insurance product video** |

## YourCompany Theme

Theme file: `src/themes/yourco.ts` in the side-project-videos repo. All YourCompany videos use this theme.

**Style:** "Clean Kinetic" (Linear/Vercel-inspired). White/snow backgrounds, YourCompany Blue (#2F6FED) accents, Manrope headlines, Inter body, no gradients, no shadows on cards.

**Logo bookends (mandatory for all YourCompany videos):**
- **Opener:** "Drop & Settle" (2s) - logo drops from above with gravity bounce + floor shadow
- **Closer:** "Scale Snap" (2s) - logo bounces in from zero with spring overshoot

**Scene library:**
| Scene | Duration | Description |
|-------|----------|-------------|
| Logo Opener | 2s | Drop & Settle with real yourco-logo.png |
| Headline | 4s | Bold 100px Manrope type, two-line with blue accent |
| Checklist | 5s | Animated workflow with cascading checkmarks, status pills |
| Flow Diagram | 6s | 9-node flow with branches, loops, approvals, AI agent steps |
| Agent Chat | 4s | AI agent conversation with extraction/verification tags |
| Conditional Logic | 4s | IF/THEN rules with color-coded outcomes |
| Integrations | 4s | 8-card grid with real SVG logos (Guidewire, Salesforce, etc.) |
| Metrics Dashboard | 4s | 4 stat cards + animated progress bars |
| Logo Closer | 2s | Scale Snap with real yourco-logo.png |

**Integration logos:** Always use real SVG logos from `public/logos/`. Never use emoji icons for integrations. Every integration/brand logo must be the REAL, current, official mark, sourced via the correct-logo waterfall (the installed desktop app icon when one ships and is codesign-verified, then official press/brand kit, marketplace publisher icon, site favicon/assets, repo assets, with Wikimedia/Brandfetch/seeklogo as cross-check only), cross-checked across 3-4 sources for the right entity and recency, kept in its real container/treatment, and confirmed visible on its tile (never flat white-on-transparent). Full procedure: `x_System/Skills/marketing/create/video/production/remotion/product-video/references/correct-logo-sourcing.md`.

**Key rules:**
- All elements vertically centered, cards fill 1500px+ width
- Text minimum 15px (node labels), headlines 56-100px
- Always include logo bookends (Drop opener, Snap closer)
- Use YourCompany color system from theme file, never ad-hoc colors
- Font stack: Manrope (headlines), Inter (body), JetBrains Mono (badges/labels)

## Theme constants and advanced motion techniques

Source of truth: `<remotion-project-directory>/src/themes/yourco.ts`.

The theme file exports two tiers of constants:

**Tier 1, design tokens (always required):**
- `YOURCO_COLORS`, `YOURCO_FONTS`, `YOURCO_TYPE`, `YOURCO_UI`, `YOURCO_SPRINGS`, `YOURCO_LAYOUT`, `YOURCO_LOGO`, `YOURCO_INTEGRATIONS`, `YOURCO_SCENES`.

**Tier 2, advanced motion constants:**
- `STATUS_PILL_MOTION` (idea #4): stamp-and-settle for any status pill, completion check, approval indicator, or method badge. Spring with overshoot to 1.15x, 2-frame squash settle, optional shock-ring sibling SVG, optional sub-bass thump cue.
- `TEMPO_CURVE` (idea #11): engineered 4-act tempo map (hook 0-2s, problem 2-8s, demo 8-18s, callback 18-24s) with per-act `cutBeatSec` and `ease` properties. Calibrated against a 24s base; call `.scale(totalSec)` to remap to any duration.
- `JCUT_AUDIO_BUFFER` (idea #12): audio crossfade at cut boundaries. Pre-roll 0.18s (5 frames at 30fps), post-roll 0.12s (4 frames). Apply at every scene boundary where both scenes have non-music audio.

Use the full set of 20 advanced techniques from the video ideation guide if available, or the examples below.

**Reference composition:** `<remotion-project-directory>/src/compositions/YourCoCommentsAPI/v2-themed.tsx` is the canonical example of all three Phase 1 constants applied to a real video. Use it as the template for new YourCompany feature videos.

### Advanced techniques per render (mandatory)

Every new YourCompany feature video MUST satisfy the following three requirements:

1. **Theme constants imported and applied.** Import `YOURCO_COLORS`, `YOURCO_FONTS`, `YOURCO_TYPE`, `YOURCO_UI`, `YOURCO_SPRINGS`, `YOURCO_LAYOUT` from `src/themes/yourco.ts`. Never inline color hex codes, fonts, or spring configs into a composition; reference the theme.

2. **Music selected via `select-music.py`.** Run the picker (see Music Selection section), commit usage via `--commit` after rendering. Never drop in an ad-hoc local MP3.

3. **Use at least one advanced technique from the ideation guide or the examples below.** Examples by tier:
   - Tier 1 (always pick at least one of these for any feature video): #4 status-pill stamp-and-settle, #11 engineered tempo curve, #12 J-cut audio bleed. All three are encoded as theme constants and require zero extra design work.
   - Tier 2 (signature differentiators, pick when the video gets external promotion): #1 live cursor recording with stylized post, #6 one headline metric morph, #8 workflow as a living circuit, #20 before/after split screen.
   - Tier 3 (cadence breakers, rotate across the series): #3 spotlight-and-blur focus pulls, #5 connector lines as living wires, #9 ticking-clock cost-of-inaction open, #10 hand-drawn texture overlay, #13 pattern interrupt every 7s, #14 color-pacing as pattern interrupt.

Document which advanced techniques landed in the render notes (the brief, the narration JSON sidecar, or the audit trail).

### Quarterly review

Every calendar quarter, audit the most-recent batch of YourCompany feature videos and update this skill:
- Which advanced techniques actually shipped, and which were skipped or de-prioritized.
- Which theme constants need refinement (overshoot scale, tempo timing, J-cut buffer length).
- Which new techniques from the latest motion-design research should be added to the 20-idea library.
- Lock the patterns that worked into a v2 of the ideation doc.

With the owner's approval, schedule a `Quarterly YourCompany video pattern review` task at the start of each calendar quarter (Jan 1, Apr 1, Jul 1, Oct 1).

## YourCompany Illustrated Extension (yourco-illustrations + Veo)

If the owner uses the yourco-illustrations MCP and Veo, integrate approved YourCompany brand illustrations and image-to-video clips into Remotion compositions. Proof composition: `YourCoIllustratedDemo` (src/compositions/YourCoIllustratedDemo/). For seamless integration, match the illustration background to the scene background in both modes.

**Two integration modes:**
- INSIDE a scene: `src/components/gen/IllustrationScene.tsx` (stills with spring entrance + Ken Burns, variants full/split/inset) and `GenClipScene mode="inset"` (clip inside a `YOURCO_UI` card next to text).
- BETWEEN scenes: `GenClipScene mode="fullBleed"` inside the `TransitionSeries` with `fade()` transitions; white-to-white cuts read as one continuous canvas. With a headline overlay, fullBleed anchors the video bottom with contain-fit to keep the top band clear (white-on-white hides the seam).

Theme constants: `YOURCO_GEN` in `src/themes/yourco.ts` (entrance spring, Ken Burns cap 1.06, clip defaults, inset card geometry).

**Imagery direction:**
- Every illustration concept must be a BOLD KINETIC METAPHOR, not a mundane pose. Banned as primary subjects: standing, walking, pointing, shrugging, thinking at a desk, holding a folder. These read as stock and kill engagement.
- Reach for drama, speed, scale, and mechanical wonder: riding a rocket, driving an F1 car, sprinting flat-out with papers trailing like the Flash, leaping a gap, conducting a huge machine and making it run faster, taming a tornado of documents, balancing on a tightrope of workflow paths. Do not copy these literally every time; use them as the energy bar every concept must clear.
- The metaphor must still serve the message of the scene (speed = fast routing, machine = automation, tornado = chaos) and obey brand rules (B&W photo cutout + max 2 flat brand-color shapes, pure white bg, no text).
- Pure white background is a HARD RULE for every image that will be animated. Veo inherits the background from the still; any off-white or textured background breaks the white-to-white scene blending. Reject at pixel QA before animating.
- Motion prompts should amplify the drama (speed lines via fast limb motion, fluttering papers, vibrating machine parts) while keeping the camera locked and the background pure white.
- **ALWAYS ANIMATE: every yourco-illustrations image with a B&W character that appears in a video must be Veo-animated.** No static character stills in scenes; `role: static` is reserved for non-character assets only (logos, abstract shape fields), which currently do not exist. Treat `IllustrationScene` (Ken Burns on stills) as deprecated for character art; route every character illustration through `animate_image.py` and place it with `GenClipScene`. Budget accordingly: every illustration becomes an 8s 1080p clip at ~$1.20 (Fast) plus possible re-rolls.

**Asset pipeline (per video):**
1. Create `public/gen/<video-slug>/manifest.json`: one entry per asset with `id`, `role` (`static`|`animate`), `concept_description`, `industry`, `supporting_copy`, `guidance`, `size` (1792x1024 for 16:9), `motion_prompt` (animate only), `status: pending`.
2. `python3 scripts/yourco_illu_generate.py --slug <slug>` generates pending stills via the yourco-illustrations MCP over HTTP (token `yourco-illustrations-mcp-token` from the configured secret store, or service `harness-secret` if using Keychain) and downloads PNGs to `public/gen/<slug>/images/`.
3. HARD QA GATE: view every PNG via the Read tool before animating or compositing. Check the background, shape count, brand colors, text restrictions and subject composition against the approved illustration brief. Regenerate on failure; never post-process.
4. CRITICAL: rewrite each `motion_prompt` to describe the shapes ACTUALLY in the generated still, not the shapes requested in the concept. The illustration server rotates colors/shapes freely; a mismatched motion prompt makes Veo morph the image toward the prompt.
5. `python3 scripts/animate_image.py --slug <slug> [--dry-run]` animates `role: animate` stills via Veo on the Gemini API (key `gemini-api-key` from the configured secret store). For the 8s, 1080p, 16:9 format, strip audio and verify that the selected model supports the requested settings. Do not run `animate_image.py` until `VEO_MODEL` is set to a live id confirmed by `_contracts/scripts/list_veo_models.py` and the owner approves the paid-generation preflight. See `_contracts/veo-model-status.md` and `_contracts/paid-generation-preflight.md`. Brand-integrity constraints are auto-appended to every prompt. Check the script's estimate against current metered rates before each run. Include expected re-rolls in the cost estimate and stay within the owner's approval.
6. HARD QA GATE: extract first/middle/last frames of each clip via ffmpeg and view them. Reject clips with background drift, shape/color morphing or new elements. Tighten the motion prompt and re-roll with `--only <id> --force` only within the owner's approved budget.
7. Compose: reference assets via `staticFile("gen/<slug>/...")`. Clips are 24fps; OffthreadVideo handles the 30fps mismatch. Record QA verdicts and clip provenance in the manifest (the scripts write back urls, feed ids, models).

**Optional multi-machine setup:** If development and rendering use separate computers, keep the project copies in sync. When syncing, use `rsync -av` excluding `node_modules`/`out`, NEVER `--delete`. Run generation scripts where the required credentials (`gemini-api-key`, `yourco-illustrations-mcp-token`) are available through the configured secret store.

## Rules

- NEVER use CSS transitions or animations in Remotion code
- NEVER open a video with the company logo. Hook first, logo later.
- NEVER exceed 150 WPM for narration except for simple, energetic content
- Always use `spring()` for motion, never linear interpolation
- A multi-beat floating host node is ONE persistent overlay above the `TransitionSeries` (single entrance, eased glides, single exit), never per-beat duplicates that crossfade and clip/pop. See the persistent-host + smooth-motion rules in Phase 3 Compose.
- Motion is smooth, never jolting or flickering: no abrupt size/layout jumps (animate or keep consistent), consistent element sizing across beat cuts, host never clips/pops mid-video. See Phase 3 Compose.
- Always use `staticFile()` for assets
- Always include pattern interrupts in videos longer than 30 seconds
- Voice generation: ElevenLabs default, xAI fallback. Never skip voice for final renders.
- All timing values in seconds, multiplied by fps. Never hardcode frame numbers without comment.
- Preview render before full render. Always.
- Send to Discord for review before any external publish.
- Archive every finished render to Google Drive (`Remotion Videos > YourCompany Feature Videos`, work account, vault Drive API skill not Zapier MCP, `<use-case> + <aspect ratio>` name, one canonical copy per use-case, verify by re-query). See Phase 5b.

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| ElevenLabs API error | Non-200 response | Fall back to xAI |
| xAI API error | Non-200 response | Log error, skip segment, continue |
| Remotion render fail | Non-zero exit code | Check error output, fix composition, retry |
| Audio file missing | File not found in public/audio/ | Render without audio (silent preview) |
| Transition overlap audio | Listening check | Add audioDelay to incoming scene |

## Related

- [[Video Post Skill]] - Blotato publishing after render
- [[Video Editing Skill]] - FFmpeg-based post-processing
- [[Content Skill]] - Idea capture and pipeline management


## Optional Video Lab catalog

Cataloging and posting are off until the owner enables them. On delivery, use the approved storage and catalog to save the master (never in git or on page hosting), add a video row and record the skill, model, tools, changes and session link. Post the video and links only to an owner-approved destination with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
