# Video Engine Contract (stable interface)

> The interface every video render ENGINE implements so engines are swappable behind it. The pipeline / orchestrators (e.g. yourco-daily) call THIS contract, named by config (`engine: <name>`), never a specific engine directly. Swapping an engine = swapping the driver, no pipeline rewrite.
> Status: shared contract. For workflow profiles, see `../reference/pipeline-registry.md`. Each trial still needs artifact evidence before claiming conformance.

## Concept

A video engine is a render driver (Remotion, HyperFrames, the next AI tool). Each implements the same inputs -> outputs -> QA-gate contract. New tools land in `../experimental/` (video-only), get validated against this contract, then get promoted to `../production/<engine>/<look>/`.

## Inputs (every engine accepts the same shape)

- `brief`: the content brief. What the video is, the scenes/beats, the copy. Source of truth for narrative.
- `brand-guide`: the look spec. See `brand-guide-spec.md`. For HyperFrames this is a `frame.md`; for Remotion it is the theme constants (e.g. `src/themes/<theme>.ts`) + brand-guide doc. Conditioning input, never optional for branded output.
- `assets`: an asset folder (logos, headshots, screenshots, illustration/clip media, fonts). Resolved and verified (exists, non-zero, correct dimensions) before render.
- `config`: engine selection + render params (resolution, aspect, duration, output formats, TTS provider if any).

## Outputs (every engine returns the same shape)

- One or more rendered video files in `mp4` and/or `mov` and/or `webm` (transparent webm where supported, for Premiere drop-in).
- Exact, verified dimensions and a non-zero file (asset-dimensions P0 rule applies).
- A provenance record (engine, look, brief id, asset manifest, render params, cost where metered).

## QA gate (every engine passes the same gate before output is accepted)

- Fail-closed. No file ships that has not passed.
- File exists, non-zero, exact expected dimensions, expected duration.
- Visual QA: view representative frames (first/mid/last at minimum; per-scene boundaries for multi-scene). No placeholder letters/monograms for logos or avatars (real or generated-real brand marks only). Brand colors/fonts present.
- Engine-specific deeper QA (e.g. Remotion pixel-accurate tool UIs, HyperFrames motion smoothness) layers ON TOP of this baseline.

### Final delivery gate (P0)

After render and before any upload, post or catalog entry, every cut must pass `_contracts/scripts/final_delivery_gate.py` (exact dimensions and aspect from the source composition, square pixels, no rotation, full bleed via cropdetect, on the master and the Discord copy, plus all six source gates below). It writes the pass stamp `drive_replace_in_place.py` requires. Detail: `remote-render-handoff.md` "Final delivery gate".

### Motion QA gate (P0, required before delivery of any HTML/HyperFrames composition)

Frame review at 1 fps is NOT a QA pass. It missed text leaking out of cards, labels hidden under moving objects, connector lines painting over the cards they join, and objects running off frame across a large studio set. Anything shorter than a second falls between samples, and nobody sees stacking order on a contact sheet.

Every cut (each aspect ratio separately) must pass the automated gate before it is posted, uploaded, catalogued or called done:

```bash
python3 x_System/Skills/marketing/create/video/_contracts/scripts/motion_qa_gate.py <project-dir> [<project-dir-vertical>] --json-out <scratch>/qa.json
```

- It seeks the paused timeline deterministically at 10 samples per second (never lower for delivery) and reads DOM geometry and real paint order (hit testing) at every sample.
- Pass 1 is `hyperframes check` at the same density (text overflow, clipped text, text-on-text overlap, text hidden under opaque objects, media out of frame, runtime errors, contrast), with scene-wipe crossings filtered out.
- Pass 2 is ours: `connector_over_object` (a line or stroke painting over a card, image or text it crosses), `text_leak` (text wider than its own box or its pill/card), `text_off_frame`, `empty_stretch`, plus warnings for `object_off_frame`, `text_outside_safe` and ellipsis truncation.
- A finding counts once it holds for 0.3 s. Exit 0 = pass, 1 = defects, 2 = tool error. Fail closed: exit 1 or 2 means the cut does not ship.
- Fix the composition, rebuild, re-run until it exits 0. Intentional layering is waived only in source with `data-qa-allow="<code>"` (or HyperFrames' `data-layout-allow-*`) on the exact element, with a comment saying why. Never waive to get to green.
- Then do one human frame check of every moment the gate flagged, at full resolution, and one full-speed watch with sound. The gate replaces sparse sampling; it does not replace eyes.
- Report the gate result (errors and warnings per cut) in the delivery message. "Two frame-by-frame passes" is not a QA claim anymore.

### Choreography gate

Observed problem: in some animations the wrong object moves first, especially in short videos. The motion QA gate checks layout at 10 fps. It never checks WHEN things start moving relative to each other. Every cut and every aspect must also pass:

```bash
python3 x_System/Skills/marketing/create/video/_contracts/scripts/choreography_qa.py <project-dir> [<project-dir-vertical>] --json-out <scratch>/choreo.json
```

- It reads the GSAP timeline itself (every tween's exact start, end, target and properties, through staggers and keyframes), then seeks EVERY FRAME for videos of 20 s or less (15 s ads and reels included) and 30 fps for longer ones.
- Errors: `mid_motion_reveal` (a tween starts while its scene or parent is still hidden, so it appears already mid-move), `label_before_object` (a label or badge sitting on an object appears before the object), `line_before_source` (a connector draws before the thing it leaves from), `effect_before_cause` (the target of a line appears or reacts before the line reaches it), `pop` (appears in one frame, mid-scene, no transition), `jump` (one-frame teleport or resize spike), `declared_order` (breaks the storyboard order).
- Warnings: `vanish` (disappears in one frame mid-scene), `reading_order` (a row or column of like items enters out of reading order).
- Declare the storyboard's intended order so the gate can enforce it: `data-beat="N"` on the element for each beat (per scene, ascending), or `choreo.json` in the project, `{"beats": [{"select": "<css>", "label": "<beat>"}, ...]}` in storyboard order. Without it the gate still runs every heuristic rule and says "heuristics only".
- Exit 0 = pass, 1 = errors, 2 = tool error. Fail closed, same as the motion gate. Fix in source (move the tween start after its parent or scene is visible, start the line after its source lands, let the effect wait for the cause). Waive only with `data-qa-allow="<code>"` on the exact element plus a comment saying why.
- Report both gates in the delivery: motion QA errors and warnings, choreography errors and warnings, per cut.

### Polish gate

Goal: a QA process that checks fine details in animation, text alignment, padding, spacing and overlap, so cuts look polished like a high-quality agency. The motion gate catches broken layout and the choreography gate catches wrong order. Neither sees craft. Every cut and every aspect must also pass both:

```bash
python3 x_System/Skills/marketing/create/video/_contracts/scripts/polish_qa.py <project-dir> [<project-dir-vertical>] --out-dir <scratch>/polish --json-out <scratch>/polish.json
python3 x_System/Skills/marketing/create/video/_contracts/scripts/polish_vision.py <project-dir> --polish-json <scratch>/polish.json --out-dir <scratch>/vision --json-out <scratch>/vision.json
```

- `polish_qa.py` seeks EVERY FRAME for 20 s or less (30 fps otherwise) and measures, in each frame: near-miss alignment (2 to 6 px off a shared edge), uneven gaps and padding among like siblings, text off centre in pills, tangents and sliver overlaps (HIGH), cramped labels, near collisions, baselines, title safe and the 9:16 social UI zones, readable time per word (0.3 s + words / 3), widows, line length, minimum 22 px text, contrast from real pixels, subpixel jitter and hard stops. From the GSAP timeline: linear moves (HIGH), default eases, off-kit eases, entrances on an ease in, irregular staggers. Output is a ranked defect list with timestamps and outlined stills (full frame plus a zoom).
- `polish_vision.py` captures every scene settled, every scene before it leaves, every transition and the top gate findings, builds a contact sheet next to an approved reference sheet (cached in a local reference folder), and has an AI model judge them through its command-line interface against `reference/motion-polish-checklist.md` and the art-direction review bar. It catches what geometry cannot: continuity (a state going backwards), empty or crowded frames, off-brand text, awkward crops.
- Fail closed: any HIGH in either pass means the cut does not ship. Exit 2 (tool error, for example the CLI was unavailable) is not a pass. MEDIUM findings are the polish round: fix what the fix playbook covers (`reference/motion-polish-checklist.md` section 9) and list the rest in the delivery.
- Waive only real intent, in source, with `data-qa-allow="<code>"` plus a comment. Never waive to get to green. If a vision finding is wrong (for example it judged a mid-wipe frame as a still), say so in the delivery with the frame.
- Report all four gates per cut in the delivery: motion, choreography, polish (high, medium, low) and vision (high, medium, low).

## Engine selection (how the pipeline picks)

Orchestrators name the engine in config, e.g. `engine: remotion/product-pipeline` or `engine: hyperframes/explainer`. The orchestrator calls the contract; the named engine's SKILL.md is the driver. To switch engines under an automation, change the `engine:` value, not the orchestrator code.

## Frontmatter keys (on every creation skill once migrated)

- `lane: production | experimental`
- `engine: remotion | hyperframes | <new-tool>`
- `look: <output look name>` (e.g. `product-video`, `product-pipeline`, `explainer`, `motion-agent`)

## Lanes

- `../production/<engine>/<look>/`: cleared for production, implements this contract, passes QA on real jobs.
- `../experimental/<tool>/`: VIDEO render tools under evaluation only. Need not satisfy the full contract yet. Tested in parallel; production untouched. Promote (move to `production/`) once the contract is met and QA passes on real jobs.
