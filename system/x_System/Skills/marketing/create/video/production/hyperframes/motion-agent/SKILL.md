---
name: video-motion-agent
description: Produce short, tasteful motion-design videos from a natural-language brief, the "agent is your motion designer" pattern from Motion (motion.so). Documents the upstream Motion API integration (closed beta, needs a key) and ships an executable local equivalent built on the HyperFrames engine, tuned for calm, restrained, brand-correct YourCompany motion graphics. Use when you want a single-message brief turned into a polished spot in YourCompany brand without manually authoring every keyframe.
type: workflow
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, WebFetch
argument-hint: ["brief: one sentence describing the spot you want"]
version: 1.1
last_updated: 2026-09-05
exportable: false
lane: production
engine: hyperframes
look: motion-agent
---

# Video (Motion Agent)

## Current production guidance

Before scripting or composing, read `../../../reference/script-writing-system.md`, `../../../reference/format-slate.md` and, for launch/hype/explainer work, `../../../reference/launch-production.md`. The newer canonical guidance resolves older PAS, palette, opening and editorial-cut defaults below. Preserve engine-specific mechanics and QA.


> [!important] Product lineup: Follow the current approved positioning guide. Exclude retired products from scripts, visuals, and narration.

Turn a plain-language brief into a short, tasteful motion-design video. The premise comes from Motion (motion.so): "a video agent for tasteful motion design" with a Motion API that plugs into Claude, Codex, and other agents so your agent becomes your motion designer. You describe the spot in one sentence, the agent designs and renders it.

This skill has two layers:

1. **Upstream reference (Motion API):** how to use the real motion.so product when access is available.
2. **Local executable pattern (default):** the same brief-to-spot outcome, rendered locally and free via the HyperFrames engine, tuned to a calm, restrained "tasteful motion design" style in the YourCompany brand. This is what runs today.

Upstream reference: Motion's public product and API announcements.

## When to use this vs the other video skills

- `video-motion-agent` (this skill): brief-in, tasteful-spot-out. Calm, single-focus, restrained easing (expo/power3, no bounce). Best for short brand statements, announcement teasers, one-message social cuts where taste and restraint matter more than dense feature walkthroughs.
- `marketing/create/video/production/hyperframes/explainer`: the same HTML/CSS/GSAP engine, but the general-purpose author surface and the v2 "advanced technique" batch (stamp-and-settle, tempo curves, collisions, living wires). Use it when you want maximal motion or to author a composition by hand.
- `marketing/create/video/production/remotion/product-pipeline`: the canonical Remotion YourCompany feature-video series (locked Clean Kinetic theme, ElevenLabs VO, approved music library, v1.1 advanced-motion mandate). Use it for the flagship YourCompany feature spotlights.

These are parallel engines, not replacements. This skill is the "describe it, get a tasteful spot" front door; HyperFrames is its renderer.

## The "tasteful motion design" style (what makes this distinct)

Motion's whole pitch is taste and restraint, not maximal animation. The local pattern encodes that as concrete rules so the output reads as designed, not busy:

- One idea per scene. Generous whitespace. If a frame feels full, cut an element.
- Single accent (YourCompany Blue #2F6FED), used once or twice per scene, never everywhere.
- Calm easing only: `expo.out`, `power3.out`, `power2.inOut`. No `bounce`, no `elastic`, no overshoot. Movement settles, it does not snap.
- Layered staggered reveals (rise + fade, ~0.25-0.30s stagger), not simultaneous pops.
- Slow, deliberate durations (0.8-1.0s per reveal). Let beats breathe.
- Exits fade up and out, never cut hard.
- YourCompany bookend: real company.example logo settles in calmly at the top, holds for the whole spot.
- Brand truth: white background, ink #1F2937 headlines (never pure black), one accent. Per `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md`.

## Upstream reference: the real Motion API (motion.so)

Accurate as of the 2026 launch tweet. This optional integration requires an authorized API credential.

- Motion is a hosted SaaS "video agent." You give it a brief (and optionally assets); it produces a motion-design video. Its own launch videos were "made entirely with Motion."
- The Motion API connects motion.so into agents (Claude, Codex, OpenClaw, Hermes, and more) "with one-click," so the agent drives Motion as a tool.
- Access is gated: early access + credits via the launch ("comment MOTION"), and it is a paid/credit product. There is no public open-source renderer to run locally.

**Blocked step (by design):** to call the real Motion API you need a Motion account + API key with credits. Do not spend API consumption credits or write plaintext secrets. If the owner provides an authorized Motion key:

1. Store it in Keychain (service `harness-secret`), never on disk. Read it via `x_System/Scripts/get-secret.sh motion-api-key`.
2. Add the Motion MCP/connector to the agent per motion.so docs (one-click connector or documented endpoint).
3. Send the brief as the prompt; retrieve the rendered MP4; verify with `ffprobe`; save to `x_System/Attachments/`.
4. Same publish gate as every video skill: Discord-only review, no external publish without the owner's explicit per-asset approval.

Until then, use the local pattern below, which delivers the same brief-to-spot outcome at $0 and offline.

## Workflow (local pattern, default)

### 1. Capture the brief
One sentence: what the spot says + the feeling. Example: "Show YourCompany running compliance on autopilot, calm and confident."

### 2. Scaffold a HyperFrames project (outside the vault)
```bash
P=/tmp/hf-motion-$(date +%s)
npx --yes hyperframes@latest init "$P"
mkdir -p "$P/assets" "$P/compositions"
cp __HARNESS_HOME__/x_System/Skills/marketing/create/video/production/hyperframes/motion-agent/reference/assets/yourco-logo-dark.png "$P/assets/"
cp __HARNESS_HOME__/x_System/Skills/marketing/create/video/production/hyperframes/motion-agent/reference/assets/yourco-logo-white.png "$P/assets/"
```
Never scaffold or render inside the vault tree. `/tmp` only.

### 3. Author the composition from a template
Copy the closest reference composition from this skill's `reference/compositions/` into `$P/compositions/<slug>.html`, then adapt the copy and timing to the brief:
- `test-01-calm-reveal.html`: single-message kinetic statement + one accent rule + end card. The default "brand statement" spot.
- `test-02-brief-to-build.html`: shows the agent workflow itself, a brief card resolving into a finished scene. Good for "AI made this" / process-led messaging.
- `test-03-hero-metric.html`: one hero metric that counts up, calm context lines. The data-slide treatment.

Keep to the tasteful-style rules above. HyperFrames contract reminders (full detail in `video-hyperframes/SKILL.md`): single `#root` with `data-composition-id`/`data-start`/`data-duration`/`data-width`/`data-height`; every visible timed element has `class="clip"` + `data-start`/`data-duration`/`data-track-index`; animate a PAUSED GSAP timeline on `window.__timelines["main"]`; deterministic only (no `Date.now()`, `Math.random()`, or render-time network); fonts Arial/Helvetica (auto-resolved). Counters use a tween proxy + `onUpdate` (see test-03), never a random or wall-clock loop.

Put working HTML files in `compositions/`, NOT the project root. Root-level extra HTML files with a `data-composition-id` trip the `multiple_root_compositions` lint error.

### 4. Check (run on root index.html)
`npm run check` scans the root `index.html`. For each composition, copy it to `index.html` then check:
```bash
cd "$P"
cp "compositions/<slug>.html" index.html
npm run check
```
Require 0 errors, WCAG AA pass, 0 layout issues before rendering. Light gray label/secondary text on a tinted card can trip WCAG warnings; use Charcoal #374151 or Ink #1F2937 to pass.

**Motion QA gate (P0, required before render sign-off and before delivery).** `npm run check` samples only 9 moments by default; it is not the gate. Run the dense gate on every cut and every aspect ratio, fix, and re-run until it exits 0:
```bash
python3 __HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/scripts/motion_qa_gate.py "$P" --json-out <scratch>/qa.json
```
It seeks the timeline at 10 samples per second and flags text leaking out of its box or card, text off frame, text hidden under objects, text overlapping text, connector lines painting over the cards they join, media off frame and empty stretches. Waive only real intent, in source, with `data-qa-allow="<code>"` and a comment. Then eyeball each flagged moment at full resolution. Full contract: `../../../_contracts/engine-contract.md` "Motion QA gate".

### 5. Render and verify (mandatory)
```bash
cd "$P" && mkdir -p out
npm run render -- -c "compositions/<slug>.html" -o "out/<slug>.mp4"
ffprobe -v error -select_streams v:0 \
  -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames \
  -show_entries format=duration,size -of default=noprint_wrappers=1 "out/<slug>.mp4"
```
Confirm: file exists, size > 0, 1920x1080, 30fps, duration matches the authored `data-duration`. Note: the render log's "completed" time is wall-clock render time, NOT video length; trust `ffprobe` duration. A render that "completes" to a 0-byte or wrong-dimension file is a FAILURE. Extract 2-3 frames with `ffmpeg -ss <t> -frames:v 1` and eyeball them for logo, white bg, accent, and no clipped text.

### 6. Save and deliver
```bash
cp "$P/out/<slug>.mp4" "__HARNESS_HOME__/x_System/Attachments/video-motion-agent-<slug>.mp4"
```
`x_System/Attachments/` is gitignored. Deliver via Discord file attachment (small files) or Drive upload for larger. Save any reusable composition back into this skill's `reference/compositions/`.

## Rules

- NEVER scaffold or render inside the vault tree. `/tmp` only. Only the final MP4 lands in `x_System/Attachments/`.
- NEVER write any API key/secret to disk or a project `.env`. The local pattern needs none. A Motion API key, if ever obtained, lives only in Keychain, read via `x_System/Scripts/get-secret.sh`.
- NEVER spend API consumption credits. The local HyperFrames pattern is free; the paid Motion API path stays blocked until the owner explicitly provides access.
- ALWAYS `npm run check` (0 errors) before render, and ALWAYS `ffprobe`-verify the output before claiming success.
- ALWAYS pass `_contracts/scripts/motion_qa_gate.py` (exit 0, 10 samples/s) on every cut before posting, uploading or cataloguing it. 1 fps frame review is not QA.
- Hold the tasteful-style rules: calm easing, one accent, one idea per scene, whitespace. No bounce/elastic, no busy frames.
- Deterministic compositions only (no random/time/network at render time).
- No em dashes in any on-screen copy or user-facing text.
- Test/demo copy (e.g. a metric) is illustrative unless sourced; do not present unsourced numbers as cited YourCompany facts. For real metrics, pull from `Efforts/YourCompany/Marketing/yourco-facts.md` or Attio per the live-data rule.
- Do not promote competitors in on-screen copy (memory `feedback_never_promote_competitors`).
- This skill does NOT auto-publish. External publish (LinkedIn, Slack, WP, Blotato, YouTube) requires the owner's explicit approval of the exact asset, same gate as `video-pipeline` / `video-hyperframes`.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| `multiple_root_compositions` lint error | lint lists extra root HTML files | Move working compositions into `compositions/`; keep only one `index.html` at root. |
| WCAG AA contrast warning on text | `npm run check` contrast warnings | Darken text to Charcoal #374151 or Ink #1F2937; avoid light gray on tinted cards. |
| `clipped_text` / `text_box_overflow` on a width-clip typewriter | inspect layout errors | Prefer staggered word/line reveals (opacity+y) over width-clip sweeps; or widen the box and shorten copy. |
| Render "completes" but no/empty MP4 | `ffprobe` shows 0 bytes or wrong dims | Treat as failure; re-run `npm run check`, check for blocking 404s on referenced assets, re-render. |
| Reported "completed Ns" looks too short | render log time != ffprobe duration | The log time is wall-clock render time, not video length. Trust `ffprobe` duration. |
| Motion API requested but no key | no `motion-api-key` in the configured secret store | Stay on the local pattern. Surface the blocker to the owner; do not invent a key or spend credits. |
| Node too old / FFmpeg missing | `npx`/encode errors | Node >= 22 and FFmpeg required. |

## Test log

- End-to-end test guidance: Use the local HyperFrames workflow when the hosted Motion API is unavailable or paid usage is prohibited. Scaffold `/tmp/hf-motion-*`, copy approved logos, and render the three reference compositions. Require `npm run check` to report zero errors, WCAG AA compliance and zero layout issues. Resolve width-clip overflow with staggered word reveals and improve gray label contrast with Charcoal. Verify 1920x1080 H.264 at 30fps and the intended duration via `ffprobe`. Inspect extracted frames for the approved logo, white background, YourCompany Blue #2F6FED accent and ink headlines. Artifacts: `x_System/Attachments/video-motion-agent-test-0{1,2,3}-*.mp4`. Save reusable compositions to `reference/compositions/` and logos to `reference/assets/`. Keep review in Discord and require explicit approval before external publication.

## Related

- `x_System/Skills/marketing/create/video/production/hyperframes/explainer/SKILL.md` - the underlying HTML/CSS/GSAP renderer and full HyperFrames contract. This skill is a tasteful-style front door onto it.
- `x_System/Skills/marketing/create/video/production/remotion/product-pipeline/SKILL.md` - canonical Remotion YourCompany feature-video series (theme, VO, music library).
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md` - footage-editing router (FFmpeg/Whisper) for raw-footage-to-platform output.
- `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md` - YourCompany visual identity (colors, type, logo, anti-patterns).
- Motion (upstream): https://motion.so


## Optional Video Lab catalog

Cataloging and posting are off until the owner enables them. On delivery, use the approved storage and catalog to save the master (never in git or on page hosting), add a video row and record the skill, model, tools, changes and session link. Post the video and links only to an owner-approved destination with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
