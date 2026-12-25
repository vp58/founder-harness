---
name: social-video-formats
description: Manually triggered skill that takes a finished 16:9 landscape video master and produces the minimum set of social variants (16:9 passthrough + 9:16 vertical, optional 4:5) that cover YouTube, Instagram, TikTok, LinkedIn, X, and Facebook. For hero / product / brand videos the 9:16 (and any non-16:9) version MUST be a NATIVE per-scene redesign re-rendered for the target ratio (full-bleed, no bands), NOT a padded-canvas / letterboxed reframe. Padded canvas is a last-resort fallback only, never a deliverable, and every native conversion requires per-frame QA before it is shown. Does not auto-publish.
user-invocable: true
allowed-tools: Read, Bash, Write
argument-hint: <path to landscape mp4> [variants] [mode]
version: 1.2
last_updated: 2026-09-07
project: YourCompany
type: skill
tags:
  - video
  - social
  - ffmpeg
  - reformat
---

# social-video-formats skill

This skill is the manual next step AFTER a landscape video is finished. It takes
a final 16:9 landscape master (from product-video or video-pipeline) and reformats
it into the minimum number of social variants that cover every channel. It does
NOT generate or edit the video content, and it does NOT publish anywhere.
Publishing stays a separate, gated step.

## When to use

Trigger manually once a 16:9 master is locked. Use it to produce the social
crops for one finished video. Do not chain it into the daily auto-pipeline.

## The minimum variant set

We do not make a different video per channel. Two variants cover all six
platforms; a third is optional.

| Variant | Pixels | Covers |
|---|---|---|
| 16:9 master (passthrough) | 1920x1080 | YouTube main, X/Twitter, LinkedIn feed, Facebook feed |
| 9:16 vertical (one new render) | 1080x1920 | TikTok, Instagram Reels + Stories, YouTube Shorts, Facebook Reels + Stories, LinkedIn vertical |
| 4:5 portrait (OPTIONAL) | 1080x1350 | Instagram + Facebook feed, only if feed engagement matters |

Default v1 scope is 2 variants (16:9 + 9:16). Add 4:5 only when asked.

## Native aspect conversion is the default (P0, non-negotiable)

Any render at an aspect ratio other than the master's is a RECOMPOSITION FROM
SOURCE, never a transform of the finished pixels. This binds every direction:
16:9 to 9:16, 9:16 to 16:9, either to 4:5. There is no "quick" variant.

Forbidden as a deliverable, in every case:
- letterbox or pillarbox bands
- blurred, mirrored, tinted or zoomed backfill behind a contained frame
- scaling the master to fit and centring it in the new canvas
- any non-uniform scale (squish or stretch)
- hard centre-crop

Required instead:
1. Open the SOURCE composition, not the mp4. Build a new composition file at the
   target dimensions and register it in `src/Root.tsx` at those dimensions.
2. Re-lay-out EVERY element for the new frame. Not a resize. New stage margins
   and body band, a new type scale (portrait type steps UP, roughly 1.3 to 1.5x,
   because a phone shrinks the frame), and every structure re-flowed: grids
   change column counts, horizontal relays and timelines become vertical ones,
   side-by-side panels stack, wide table rows become two-line rows, side rails
   become strips above the content, big-number-beside-sentence becomes
   big-number-above-sentence.
3. Keep content, script, beat durations, VO cues, music and SFX identical, so
   the two cuts are the same film in two native shapes.
4. Port the ratio-bound furniture too. Ambient grids, ring fields and logo
   bookends that hardcode the master's dimensions will sit in a corner of the
   new frame. They need their own version.
5. PER-FRAME QA IS PART OF THE DELIVERABLE. Render a still at every beat, and at
   the early, mid and late point of any beat that animates its layout. Inspect
   each one for clipped text, elements past the frame edge, overlapping cards,
   containers holding a void before their content arrives, and content colliding
   with the caption or progress rail. Fix and re-render until clean. Say in the
   report which frames were checked. `npx remotion still src/index.ts <Comp>
   <out>.png --frame=N` is far faster than a full render for this loop.
6. Do not modify the existing master composition or its registration.

Do not present a converted file to the owner until step 5 has actually been run. If
you cannot finish the native rebuild, deliver what IS native, say exactly which
beats are not, and never describe a padded or blurred output as the deliverable.

Worked reference (this pattern):
- 16:9 source: `side-project-videos/src/sandbox/YourCoUseCasesDark/index.tsx`
- native 9:16: `side-project-videos/src/sandbox/YourCoUseCasesDarkVertical/index.tsx`
- comps: `YourCoOnboardingDarkVertical`, `YourCoComplianceDarkVertical` (1080x1920)

Rule origin: Earlier 9:16 social cuts had
been produced with an ffmpeg blurred-backfill reframe and delivered as the
vertical versions and were rejected in review: a vertical cut cannot just fit
the landscape frame into a box; every element must be redesigned and every frame
must be checked so the output is a truly native video. The native rule was
already written below after a prior padded-cut rejection and was skipped,
which is why it is now the first section in this file and a hard gate.

## Photos and clips fill the vertical frame

In any 9:16 cut, every photo, screenshot-as-photo or video clip covers the WHOLE 1080x1920 frame: cover-fit, zoom in, pick a focal point that still looks good (a face, the subject, the text block) and slowly pan across wide sources. Never a photo in a panel with black or empty space above and below it. Text over a photo sits on a gradient scrim, never a solid block. Trim flat scan borders before framing and pre-upscale low-res sources (Lanczos plus mild unsharp mask). QA must include a bar check: on one frame per second of every photo scene, count near-flat rows (16 px bins, std under 3) in the top and bottom 20 percent of the frame, and fail above 4 percent of frame height. Reference implementation: `Efforts/YourCompany/Marketing/YourCompany Systems Video Series/engine/vertical.py` (`photo`, `prep_image`, `vertical_focus.json`) and `engine/qa.py` (`bar_check`). Every video made or remade also updates Drive, the Videos tab and the Video Lab page (`../../_contracts/video-lab-catalog.md`).

## Conversion approaches

Turning 16:9 into 9:16 / 4:5 without ugly letterboxing OR cutting the product UI.

1. Native Remotion re-render (DEFAULT for hero / product / brand videos, P0).
   Build a NEW Remotion composition at the target ratio (e.g. 1080x1920) and
   REDESIGN every scene for portrait: reflow the panels full-bleed edge to edge,
   restack elements so they read vertically (a desktop side-rail chat becomes a
   tall phone-style column; a YourCompany editor / checklist is naturally vertical so make
   it fill the height), keep the SAME narrative beats, brand, build-vs-run
   correctness, durations, and audio (so music + SFX cues still line up). The
   result must look DESIGNED for vertical: NO bands, NO blue/empty space top or
   bottom, NO centered 16:9 tile, no squish. This is what the owner requires for
   brand videos (padded versions of earlier product demos were rejected in
   review). Reuse the ratio-agnostic shared elements (bookends, the MCP flip,
   confetti, the SFX layer, the music, the theme tokens, the workflow data model)
   and add vertical scene layouts; do NOT break the existing 16:9 composition.
   Register the new comp in `src/Root.tsx` at width 1080 height 1920.

   Worked reference (YourCompany vendor-review MCP video), use as the template:
   - 16:9 comp: `side-project-videos/src/product-concepts/YourCoVendorReviewMCP60.tsx`
   - native 9:16 comp: `side-project-videos/src/product-concepts/YourCoVendorReviewMCP60Vertical.tsx`
   - render: `npx remotion render src/index.ts YourCoVendorReviewMCP60Vertical <out>.mp4`

2. Padded canvas (LAST-RESORT FALLBACK only). The full 16:9 frame scaled to fit
   the width and centered on a solid brand band top and bottom. Keeps all UI but
   reads as letterboxed and is NOT acceptable for hero/product/brand videos. Use
   ONLY for a quick throwaway crop where a native redesign is genuinely not worth
   it (e.g. an internal scratch clip), and only if the owner is fine with bands.
3. Blurred fill (OPTION, same tier as padded). Contained landscape over a zoomed
   + blurred copy of itself. Still a reframe, not native; same restriction as
   padded. Pass `--mode blurred`.
4. Hard center-crop. DISALLOWED. Our reels are full-width YourCompany app UIs
   (checklist / editor), so a hard crop chops the UI. The engine has no crop mode.

If you genuinely cannot finish a full native redesign in the available time,
redesign and render as many scenes natively as you can, deliver a clear partial
status (which scenes are native vs remaining), and never ship a padded/half-native
result claiming it is the native deliverable.

Brand band color (padded/blurred fallback only): YourCompany videos use YourCompany
blue `#2F6FED`. For a YourProduct video pass `--band-color`. YourCompany hex is in
`side-project-videos/src/themes/yourco.ts`.

## Safe zones

Padded canvas naturally respects platform safe zones by pushing the video into
the upper-middle band. For reference: TikTok keeps content out of the bottom
~320px and right ~120px; Reels bottom ~310px + right ~84px. When QA-checking a
vertical, confirm no important UI sits where the platform overlays its own
controls.

NATIVE 9:16 SAFE-AREA INSETS (mandatory for native vertical
social cuts). A native per-scene vertical redesign fills the frame
edge to edge, so it does NOT get the padded-canvas safe band for free. Every
KEY element must be inset from the platform chrome bands: top 12% (platform top
bar + caption/handle), bottom 20% (caption + CTA + the comment/share action
rail), right 8% (the like/comment/share action rail). Specifically pull these
OUT of the unsafe bands and re-balance the layout (do not just shrink text to
illegibility): the chat composer/input bar AND the closing payoff line of the
AI reply (the punchline must sit clearly above the bottom band); the app
title + breadcrumb (top); the last design/content row (bottom); and any
floating host/agent node (off the top-right action-rail corner, never colliding
with a status pill). The insets live in `side-project-videos/src/themes/product.ts`
as `PRODUCT_VERTICAL.safeTopFrac` / `safeBottomFrac` / `safeRightFrac`; apply them
as paddings in the composition. Implementation reference:
`YourCoOnboardingMCP60Vertical.tsx` (header paddingTop = SAFE_TOP, composer/AI-row
paddingBottom = bottom-band height, float node right inset > SAFE_RIGHT and top
below SAFE_TOP). Verify with a band-overlay frame check at the chat, editor, and
result beats. A node whose position changes across a beat cut still follows the
"logos move, never crossfade" rule: one persistent node sharing the exact
end-waypoint across the cut (here the publish->result Codex node), never two
marks fading over each other.

CHAT/AGENT SCENES MUST BE A REAL FULL-SCREEN PHONE CHAT (P0; vertical chat
scenes must fill the screen and read
like a real mobile chat experience). A vertical 9:16 chat or agent
conversation scene must be a true EDGE-TO-EDGE phone chat: a full-bleed chat
surface that IS the background (never a card floating in white space), an app
header pinned at the top right under the device status bar, a full-height
message column, and a composer pinned near the bottom edge above the home
indicator (with the app's real mode chips, e.g. Codex Local/Cloud). It must NOT
read as a desktop window, a centered tile, or a small card with dead bands above
and below. Reference pattern to match exactly:
`YourCoVendorReviewMCP60Vertical.tsx` (the approved Claude vertical chat) and its
sibling `YourCoOnboardingMCP60Vertical.tsx` (Codex). IMPORTANT NUANCE on safe-area
vs full-screen: do NOT push the whole in-app surface down by the full 12% top
band and up by the full 20% bottom band; that over-inset makes the app read as a
floating CARD, not a full-screen phone app. In-app screens (chat, editor,
published) use MODERATE device-chrome margins instead (the reference uses ~96px
top so the app header sits just under the status bar, and ~104px bottom so the
composer/footer sits just above the home indicator). Only the first line of text
and the last interactive row need clear the small device-chrome margin; the
surface itself is full-bleed. This reads as a real full-screen phone app while
still keeping headline text and the composer off the extreme edges. (The full
12%/20% band insets still apply to floating overlays like the host/agent node
and to any platform-caption punchline, not to the in-app surface itself.)

NOTHING MAY BE CUT OFF, ANYWHERE (P0 hard QA rule; established after an earlier
review where an editor
AI-step row was clipped at the bottom). No text or UI element may be clipped by
a frame edge, a card/panel boundary, or a safe-area band, in ANY beat. A scene
that has more content than fits must be RE-LAID-OUT to fit (smaller rows, tighter
spacing, fewer simultaneous elements, a brief scroll, or pagination), NEVER
clipped. Common cause to watch: an over-aggressive safe-area bottom inset can
squeeze a tall panel so its last row (e.g. the AI-step card) falls off-screen;
the fix is to moderate the inset and/or compress the panel so the LAST row is
fully visible and legible, not to accept the clip. This is verified by the
end-to-end frame-by-frame QA below: step through frames of EVERY beat and
confirm no clipped text/element at any frame edge, card boundary, or band.

PERSISTENT-HOST OVERLAY: ONE host node mounted ABOVE the `TransitionSeries`,
never per-beat duplicates (P0). In
the native vertical redesign, any floating host node (the Claude / Codex node, or
any floating agent/app presence) that spans multiple beats MUST be rendered as
ONE single persistent overlay mounted ABOVE the `TransitionSeries`, at the
composition level (a single `PersistentFloatingHost`), with a SINGLE deliberate
entrance, smooth eased glides between positions, and a SINGLE exit. Do NOT mount
per-beat duplicate host instances inside separate `TransitionSeries` beats: two
duplicates in adjacent beats crossfade into each other at the cut, so the host
visibly fades from one floating piece to another and clips/pops in and out.
Because the persistent overlay lives OUTSIDE the `TransitionSeries`, it never
participates in a beat crossfade, so there is only ever one host on screen and it
simply glides. This SUPERSEDES the older "share the exact end-waypoint across the
cut" tactic noted above (that only made the two crossfading copies look identical
at the seam; the persistent overlay removes the crossfade boundary entirely).
Verify frame-by-frame across every beat CUT: exactly one host node, no second
copy fading in, no clip/pop at any boundary. Canonical source + reference
implementation (`YourCoAuditReadyMCP60.tsx` in side-project-videos): the
"PERSISTENT-HOST OVERLAY" P0 rule in
`x_System/Skills/marketing/create/video/production/remotion/product-video/SKILL.md`.

SMOOTH MOTION, never jolting or flickering (P0,
non-negotiable). Every transition and every on-screen change must read SMOOTH,
never jolting, jumpy, or flickering. Transitions between scenes/beats are smooth
(eased fades/cross-dissolves, no hard jump cuts that snap the layout). NEVER
abruptly change an element's SIZE or LAYOUT between or within beats (e.g. a
screen/window UI suddenly getting taller/longer, a panel jumping wider, a card
resizing in one frame); an instant size/layout jump reads as a FLICKER, so animate
any size/layout change with an eased tween or keep the size CONSISTENT (use a
fixed height for growing content). Keep element sizing CONSISTENT ACROSS BEAT
BOUNDARIES so a crossfade does not show a window/panel/card snapping
bigger/smaller. The host node keeps consistent positioning and NEVER clips/pops
in or out mid-video: it enters once, glides smoothly, exits once, and never
hard-cuts, jumps, or flickers mid-video. Same source as above.

## Engine

ffmpeg, via `scripts/reframe.py`. This extends the existing
`x_System/Skills/marketing/channels/youtube/automation/yourco-daily/modules/derive/ffmpeg-reframe-v1/derive_formats.py`
blurred-fill module by adding the padded-canvas (default) mode, the 4:5 output,
a 16:9 passthrough, and per-output ffprobe verification. Reuse this engine; do
not reinvent reframing logic.

## Inputs

- `--master <path>`    finished 16:9 landscape mp4 (required)
- `--out-dir <dir>`    output folder (required)
- `--slug <slug>`      output filename stem (required)
- `--variants 169,916` comma list, default `169,916`; add `45` for 4:5
- `--mode padded|blurred`  default `padded`
- `--band-color "#2F6FED"`  brand band color, default YourCompany blue

## Output naming

Per-variant files in the output folder, clearly named:
`{slug}-16x9-1920x1080.mp4`, `{slug}-9x16-1080x1920.mp4`,
`{slug}-4x5-1080x1350.mp4`.

## Workflow

1. Confirm the master is the correct, final 16:9 render (ffprobe it: 1920x1080,
   audio present, expected duration).
2. Run `scripts/reframe.py` with the master, an out-dir, a slug, the variants,
   and (for YourCompany videos) the default YourCompany-blue band.
3. The script auto-runs the verification gate (below). If any output fails, fix
   and re-run; do not deliver an unverified file.
4. Frame-by-frame QA the new vertical (see QA gate). Look at extracted frames.
5. Hand the files to the human / next gated step. This skill never publishes.

## Verification gate (P0)

`reframe.py` ffprobes every output and HARD-FAILS unless all are true:
- exact pixel dimensions match the variant (1080x1920 etc.)
- file is non-zero
- audio stream present (music + SFX carried through)
- duration matches the master within 0.5s

## QA gate (frame-by-frame, P0)

After the dimension gate passes, extract several frames across the vertical
output and LOOK at them (vision), per the standing frame-by-frame video-edit
rule. Confirm:
- the full YourCompany UI and host (Claude/Codex/etc.) elements are visible
  and not cropped,
- NOTHING is cut off anywhere (P0): step through frames of EVERY beat and
  confirm no text or UI element is clipped by a frame edge, a card/panel
  boundary, or a safe-area band. The last row of a tall panel (e.g. the editor
  AI-step card) must be fully on-screen and legible. If anything clips, re-lay-out
  to fit, never accept the clip.
- chat/agent scenes are a REAL FULL-SCREEN PHONE CHAT (P0): full-bleed surface,
  app header at the top, message column filling the height, composer near the
  bottom edge, NOT a card floating in dead space. Compare against the reference
  vertical chat.
- the floating host node is ONE persistent overlay across beats (single entrance,
  eased glides, single exit), never two duplicates crossfading/clipping at a beat
  cut; and all motion is smooth, never jolting or flickering (no abrupt size/layout
  jumps, consistent sizing across beat cuts). See the P0 rules above.
- nothing important sits under the top/bottom brand bands or in a platform
  safe zone,
- the brand band is clean and on-brand (correct hex, no artifacts),
- no squish or distortion (aspect preserved; the engine never stretches).

Extract frames with:
`ffmpeg -i <out.mp4> -vf fps=1/3 /tmp/<slug>-9x16-%02d.png`
then read them.

## UI/UX Expert Council (mandatory pre-present, P0)

The native vertical (and any other non-16:9 redesign) is a fresh per-scene
re-render, so it must pass the SAME standing UI/UX Expert Council gate as the
landscape master before it is presented to the owner, and again on every iteration.
The council is the 5-lens expert review (realism/plausibility, fidelity/UI-match,
UX best-practice, brand/consistency, motion/continuity) that reads the whole-video
frames and loops review -> fix -> re-render -> re-review until all 5 lenses PASS.
The vertical reflow can introduce its own defects (reflowed panels that no longer
match the real product, a band/empty-space the brand lens flags, a logo that now
crosses text, a cue that drifted off the action), so run the council on the
vertical output, not just the dimension + frame checks above. Canonical
definition, lenses, loop, pass bar, and the listener-drives-the-fan-out
orchestration note: the "UI/UX Expert Council" section in
`x_System/Skills/marketing/create/video/production/remotion/product-video/SKILL.md`.

## Rules

- Manual trigger only. Not wired into the daily auto-pipeline.
- For hero / product / brand videos the non-16:9 version is a NATIVE per-scene
  redesign (full-bleed, no bands), NOT a padded/letterboxed reframe. Padded /
  blurred fill is a last-resort fallback only. Padded vertical cuts were rejected
  in earlier reviews; native redesign is the default now.
- Never hard center-crop a product-UI video.
- Use the correct brand color for the band ONLY in the fallback path (YourCompany blue
  for YourCompany videos).
- Verify exact dimensions + look at frames before delivering. Never assume the
  conversion is correct.
- Never auto-publish. This only produces files for review.
- A multi-beat floating host node is ONE persistent overlay above the
  `TransitionSeries` (single entrance, eased glides, single exit), never per-beat
  duplicates that crossfade and clip/pop; motion is smooth, never jolting or
  flickering. See the P0 rules above the Engine section.
- No em dashes in any output or file.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| Master missing/empty | reframe.py exits "master missing or empty" | Check the path; re-point to the real final master |
| Output wrong dims | VERIFY FAILED in script output | Inspect ffmpeg stderr, re-run; if persistent, check the master aspect |
| No audio in output | has_audio=false in JSON | Master had no audio, or `-c:a copy` failed; re-render master with audio |
| Band color wrong | QA frame looks off-brand | Pass the correct `--band-color` hex |

## Example

```
python3 scripts/reframe.py \
  --master __HOME__/Websites/side-project-videos/out/yourco-vendor-review-60music.mp4 \
  --out-dir __HOME__/Websites/side-project-videos/out/social/yourco-vendor-review \
  --slug yourco-vendor-review \
  --variants 916 \
  --mode padded \
  --band-color "#2F6FED"
```


## Optional Video Lab catalog

Cataloging and posting are off until the owner enables them. On delivery, use the approved storage and catalog to save the master (never in git or on page hosting), add a video row and record the skill, model, tools, changes and session link. Post the video and links only to an owner-approved destination with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
