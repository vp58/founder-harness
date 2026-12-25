---
name: video-hyperframes
description: Render short marketing/explainer videos from HTML compositions using HyperFrames (heygen-com/hyperframes). HTML + CSS + GSAP timelines rendered to deterministic MP4 via headless Chrome + FFmpeg. No API keys required. Use for fast HTML-native motion graphics (feature spotlights, intros, end cards, animated text/charts) when the Remotion-based video-pipeline is heavier than needed.
type: workflow
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
argument-hint: ["topic or feature to make a video about"]
version: 1.1
last_updated: 2026-09-05
exportable: false
lane: production
engine: hyperframes
look: explainer
---

> **Script writing (P0):** every narration script follows `x_System/Skills/marketing/create/video/reference/script-writing-system.md`, including section 11 (visual-first) and the section 12 pre-render checklist, before VO or render.


# Video (HyperFrames)

## Current production guidance

Before scripting or composing, read `../../../reference/script-writing-system.md`, `../../../reference/format-slate.md` and, for launch/hype/explainer work, `../../../reference/launch-production.md`. The newer canonical guidance resolves older PAS, palette, opening and editorial-cut defaults below. Preserve engine-specific mechanics and QA.

**Default:** scripts and storyboards use the combined method (`script-writing-system.md` section 6), and rendering runs locally (or on a separate render machine if you configure one per `../../../_contracts/remote-render-handoff.md`).


> [!important] Product lineup: Follow the current approved positioning guide. Exclude retired products from scripts, visuals, and narration.

Produce short videos by writing an HTML composition and rendering it to MP4 with HyperFrames, an open-source (Apache 2.0) HTML-to-video renderer from HeyGen. You write `index.html` (markup + CSS + a paused GSAP timeline registered on `window.__timelines`); HyperFrames drives headless Chrome frame-by-frame and FFmpeg encodes to a deterministic MP4. Same input always yields the same output.

When to use this vs `video-pipeline`:
- `video-hyperframes` (this skill): HTML/CSS/GSAP author surface, no build step, fast to scaffold, great for text-forward motion graphics, animated charts, social hooks, intros/end cards. No React. No project at `~/Websites/side-project-videos`.
- `marketing/create/video/production/remotion/product-pipeline`: the established Remotion (React/TSX) pipeline at `~/Websites/side-project-videos`, with the locked Clean Kinetic YourCompany theme, ElevenLabs VO, the approved music library, and the v1.1 advanced-motion mandate. Use it for the canonical YourCompany feature-video series.

These are parallel engines, not a replacement. Pick HyperFrames when you want quick HTML-native output and do not need the full YourCompany theme/VO/music stack.

## Prerequisites and credentials

- Node.js >= 22 and FFmpeg installed on the machine doing the render.
- HyperFrames runs via `npx` (no global install). `npm run` scripts in a scaffolded project pin a version (e.g. `hyperframes@0.6.49`).
- NO API keys or secrets are required for rendering. `.env.example` confirms: "No environment variables required for basic usage."
- One OPTIONAL integration only: `GEMINI_API_KEY` for AI image captioning during the website-capture skill (~$0.001/image). Not needed for normal compositions. If website-to-video capture is ever used and a Gemini key is wanted, read it via `x_System/Scripts/get-secret.sh <name>` only. NEVER write any key to disk or commit it to a project `.env`.
- First render downloads fonts/Chromium deps on demand and caches them under `~/.cache/hyperframes/`.

## Workflow

### 1. Scaffold a project (outside the vault)
Work in a temp dir, NOT inside the vault tree (avoids committing `node_modules`, caches, large MP4s):

```bash
P=/tmp/hf-$(date +%s)
npx --yes hyperframes@latest init "$P"
```

`init` writes: `index.html`, `package.json` (pinned hyperframes version + dev/check/render/publish scripts), `hyperframes.json`, `meta.json`, `AGENTS.md`, `CLAUDE.md`. It also installs the agent skills.

### 2. Author the composition (`index.html`)
Edit `index.html`. The contract (from the scaffold's CLAUDE.md/AGENTS.md):

1. The stage is a single root: `<div id="root" data-composition-id="main" data-start="0" data-duration="<sec>" data-width="1920" data-height="1080">`.
2. Every timed element needs `data-start`, `data-duration`, `data-track-index`.
3. Every VISIBLE timed element must have `class="clip"` (the framework uses it for visibility control).
4. Animate with a PAUSED GSAP timeline registered on `window.__timelines["<composition-id>"]`. Never play at wall-clock; HyperFrames seeks the timeline per frame.
5. Videos: `<video muted playsinline>` for picture + a separate `<audio>` element for the track. Audio uses `data-volume`.
6. Sub-compositions: `data-composition-src="compositions/file.html"`.
7. Deterministic only: NO `Date.now()`, NO `Math.random()`, NO network fetches at render time. Pull CDN libs (GSAP) via `<script src>` in `<head>`; HyperFrames inlines them.
8. Fonts: prefer fonts the renderer auto-resolves (e.g. `Arial`, `Helvetica`). Non-resolved families like `-apple-system` produce a lint warning and fall back. For custom fonts, add `@font-face` with a local `assets/fonts/*.woff2`.

A working reference composition (12s YourCompany-API feature spotlight: wordmark, headline, sub, animated pills, end card) is at `reference/example-yourco-api.html` in this skill folder. Copy it as a starting point.

### 3. Check (lint + validate + inspect)
```bash
cd "$P" && npm run check
```
- `lint`: structural + font + CSS issues. Fix all errors. Review warnings.
- `validate`: runs the composition in headless Chrome, reports console errors + WCAG AA contrast on text.
- `inspect`: samples the timeline and reports layout issues (overflow, off-stage elements).
Do not render until `npm run check` is 0 errors.

**Motion QA gate (P0, required before render sign-off and before delivery).** `npm run check` samples only 9 moments by default; it is not the gate. Run the dense gate on every cut and every aspect ratio, fix, and re-run until it exits 0:
```bash
python3 __HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/scripts/motion_qa_gate.py "$P" --json-out <scratch>/qa.json
```
It seeks the timeline at 10 samples per second and flags text leaking out of its box or card, text off frame, text hidden under objects, text overlapping text, connector lines painting over the cards they join, media off frame and empty stretches. Waive only real intent, in source, with `data-qa-allow="<code>"` and a comment. Then eyeball each flagged moment at full resolution. Full contract: `../../../_contracts/engine-contract.md` "Motion QA gate".

### 4. Render to MP4
```bash
cd "$P" && npm run render
```
Output lands in `"$P"/renders/<name>_<timestamp>.mp4` (1920x1080, H.264, 30fps by default). The render log prints the final path, size, and duration.

### 5. Verify the artifact (mandatory)
```bash
SRC=$(ls -t "$P"/renders/*.mp4 | head -1)
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate \
  -show_entries format=duration,size -of default=noprint_wrappers=1 "$SRC"
```
Confirm: file exists, size > 0, width/height/fps/duration match intent. A render that "completes" but yields a 0-byte or wrong-dimension file is a FAILURE.

### 6. Save the artifact
Copy the MP4 into `x_System/Attachments/` (gitignored), never into a tracked vault folder:
```bash
cp "$SRC" "__HARNESS_HOME__/x_System/Attachments/<descriptive-name>.mp4"
```
Then deliver per the request (Discord file attachment for small files, Drive upload via `utilities/api/google-drive-api` for larger). Do NOT publish externally without the owner's explicit per-asset approval (see Rules).

## Rules

- NEVER scaffold or render inside the vault tree. Use `/tmp`. Only the final MP4 lands in `x_System/Attachments/`.
- NEVER write any API key/secret to a project `.env` or to disk. Read secrets only via `x_System/Scripts/get-secret.sh`. HyperFrames needs none for rendering.
- ALWAYS run `npm run check` (0 errors) before `npm run render`.
- ALWAYS pass `_contracts/scripts/motion_qa_gate.py` (exit 0, 10 samples/s) on every cut before posting, uploading or cataloguing it. 1 fps frame review is not QA.
- ALWAYS verify the output MP4 with `ffprobe` (non-zero, correct dims/fps/duration) before claiming success.
- Keep compositions deterministic (no random/time/network at render time).
- No em dashes in any on-screen copy or user-facing text.
- This skill does NOT auto-publish. External publish (LinkedIn, Slack, WP, Blotato, YouTube) requires the owner's explicit approval of the exact asset, same gate as `video-pipeline`. Route the post through `marketing/post` / `marketing/channels/social/blotato-post` only after approval.
- Do not promote competitors in on-screen copy (see memory `feedback_never_promote_competitors`).

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| `git-lfs filter-process: command not found` on `npx skills add`/clone | LFS smudge error | `brew install git-lfs && git lfs install`, or set `GIT_LFS_SKIP_SMUDGE=1`. Not needed for `init`/`render`. |
| Node too old | `npx hyperframes` errors on engine | Requires Node >= 22. |
| FFmpeg missing | render fails at encode | `brew install ffmpeg`. |
| Font fallback warning | lint `font_family_without_font_face` | Switch to an auto-resolved family (Arial/Helvetica) or add `@font-face` with a local woff2. |
| Render "completes" but no/empty MP4 | `ffprobe` shows 0 bytes or missing file | Treat as failure. Re-check `npm run check`, look for non-blocking 404s on referenced assets, re-render. |
| `npm run render` exit code from a trailing shell command | the render log itself shows "Render complete" + a path | The render succeeded; the non-zero exit was a later piped command (e.g. globbing a non-existent `out/`). Verify the file directly. Output is in `renders/`, not `out/`. |

## Test log

- Example end-to-end test: Scaffold a project in `/tmp/hf-test-*` and author a 12s API feature composition (wordmark + headline "Automate YourCompany with the API" + sub listing workflows/runs/tasks/data sets/webhooks + 3 animated capability pills + end card "Build it once. Trigger it anywhere." / public-api.company.example), run `npm run check` (resolve font warnings with Arial, require WCAG AA and zero layout issues), then render to MP4. Verify 1920x1080, H.264, 30fps and 12.0s. Save the artifact to `x_System/Attachments/yourco-api-hyperframes-test.mp4`.
- Batch testing: Establish a brand-compliant baseline and explore 10 distinct improvement directions grounded in your brand guide (if you have one) and distinct motion/storytelling techniques. Brand checklist: background, primary brand color, and body text color from your brand guide; approved dark and light logos (copied into the project `assets/` and referenced by relative path); logo bookends (drop-settle opener + scale-snap closer). Directions: v01 brand baseline, v02 status-pill stamp-and-settle (#4), v03 engineered tempo curve + pattern interrupt (#11/#13), v04 ticking-clock cost-of-inaction open (#9), v05 one-headline-metric morph (#6), v06 UI-as-character collision open (#2), v07 connector lines as living wires (#5), v08 before/after split-screen proof (#20), v09 spotlight focus-pull (#3), v10 color-pacing chapters (#14). Run `lint` and `validate` on every variation. Check non-linear-seek warnings on logo crossfades and use paired tweens for seek-safe transitions. Verify every rendered MP4. Keep reusable compositions and brand logos in `reference/` (e.g. `reference/assets/`). Render note: `render -c <file> -o <path>` renders any composition file; lint/validate/inspect operate on root `index.html`, so batch loop copies each version to `index.html`.

## Related

- `x_System/Skills/marketing/create/video/production/remotion/product-pipeline/SKILL.md` - the canonical Remotion YourCompany feature-video pipeline (theme, VO, music library). Parallel engine; use for the YourCompany series.
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md` - footage-editing router (FFmpeg/Whisper) for raw-footage-to-platform output.
- `x_System/Skills/utilities/api/yourcompany-api/SKILL.md` - YourCompany Public API reference (the test subject).
- HyperFrames upstream: https://github.com/heygen-com/hyperframes , docs https://hyperframes.heygen.com/introduction


## Video catalog (if configured)

If you maintain a video catalog, log each delivered video with the owner's approval: store the master in your cloud storage such as Google Drive (never in git or static-pages hosting), record the skill, model, tools, changes and session link in your catalog or tracker, and share the link in your chosen channel only if enabled. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
