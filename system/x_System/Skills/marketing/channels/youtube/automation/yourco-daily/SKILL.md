---
name: yourco-video-daily
description: Modular, hard-swappable daily YourCompany video system. One video per day from a Google-sheet content DB, rendered with the current YourCompany theme, derived into every social format, and distributed end-to-end (YouTube + Blotato) behind a publish gate. Separates scriptwriting from video generation; video-gen and theme are swap-the-module, not edit-in-place.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, Agent
deps: [youtube-publish, video-pipeline, blotato-api, video-post, sheets, comms, outbound-consistency]
version: 1.0
last_updated: 2026-10-24
---

# YourCompany Daily Video System

**Offsite content attribution:** every SEO and syndicated piece published off owned properties (such as Medium, Substack, Vimeo, or external video directories) clearly identifies YourCompany as the publisher and follows each platform's terms and disclosure rules. Include transparent publisher attribution and disclose company affiliation when comparing products or linking to company.example. Apply the same transparency standard across all external syndication channels. Verify copy against the brand QA checklist before publishing.

**Every offsite post goes to PrimeIndexer:** every YouTube community post, syndicated post and external video is submitted to PrimeIndexer once it is live and has passed the pre-publish QA check. The operator's posts are read daily from the Daily Video Queue Posting Log tab (column F) and the job writes the date into column M (Indexed). Anything else, including community posts, goes on one line in `utilities/api/primeindexer-api/state/offsite-manual-queue.txt`, or submit at once with `utilities/api/primeindexer-api/scripts/submit_urls.py <url>`. The daily `offsite_sync.py` job (1:15 PM) picks up both. Never buy credits.

One YourCompany video per day, from a content database, to every channel. Built to be
upgraded: every stage is a discrete module with a defined contract, and the
video-gen engine + theme are HARD-SWAPPABLE via a production pointer, never edited
in place.

## DAILY JOB = LISTICLE KIT

If the owner enables the daily listicle format, listicle videos
follow a daily YourCompany publishing cadence, producing one video per day
saved in Google Drive and logged in the tracking spreadsheet for distribution to video directories.

- **Queue:** tab "Daily Video Queue" (gid <TAB_GID>) in the Video Distribution sheet `GOOGLE_FILE_ID`.
  One row per YourCompany target keyword from the content prep sheet (priority format
  rows first). Status: Queued, Building, Ready to post, Failed, Hold, Posted. The publishing coordinator owns Posted.
- **Launcher:** `com.harness.yourco-video-daily` runs `run-cron.sh yourco-video-daily "EXEC ... scripts/listicle_daily.py launch"`.
  It claims the lowest Queued row, marks it Building and starts one detached headless worker (`claude -p`, Codex on a
  rate limit) with `scripts/listicle_worker_prompt.md`. One worker at a time; one launch per day.
- **Worker:** builds with `videos/listicle-shared` (16:9 and 9:16), passes `final_delivery_gate.py`, follows the Video Lab
  catalog contract (Drive, Videos tab, Video Lab, the owner's channel, then fills the row (title,
  description, tags, Drive links) and sets Ready to post last. The wrapper marks the row Failed and posts #errors if not.
- **Column F, "AI Description Prompt":** one ARRAYFORMULA in F2 builds a per-row prompt
  the operator pastes into an AI tool, replacing `[PLATFORM]` with YouTube, Vimeo, Substack or the site, so each platform gets
  fresh, unique SEO and AIO upload copy. Columns are found by header name, never by letter. New rows fill
  automatically; workers never write that column. Template lives in `reference/operator-ai-description-prompt.md`; edit it
  there and rerun `scripts/build_operator_prompt_column.py`, then `scripts/eval_operator_prompt.py` (must be 100% pass).
  **P0: no URL ever enters the prompt** (the first version fed the Drive link and produced "Watch the full comparison:
  drive.google.com/..."). The summary is cleaned of internal URLs in the formula; the share note
  ends with the literal `[paste the live post URL]`. Unbuilt rows show a not-built note instead of a prompt.
- **Rollback:** restore the previous plist from your backup. Verify that `run-yourco-video-daily.sh`
  and the Studio Kit path are intact.

## BUILDER: YourCompany Studio Kit

The daily job now builds on the **YourCompany Studio Kit** (recipe `hf-studio-cut`,
`videos/yourco-studio-shared`, see `marketing/create/video/SKILL.md` section 1), not the
old Remotion builder in `~/Websites/side-project-videos`. The swap was done the
hard-swap way: a new module `modules/videogen/studio-kit-v1/` and a repoint of
`stages.video_generation` in `scripts/production.json`. `remotion-v1`, the Remotion
evergreen pool and `derive/remotion-native-v2` stay intact on disk; repointing
`video_generation.production` back to `modules/videogen/remotion-v1` restores the old
path with no other edit.

How a run builds now:
- The queue row's `composition` (column D) is a **Studio Kit project name** under
  `videos/` (for example `yourco-cl-studio`), with its native 9:16 sibling
  `<name>-vertical`. A Remotion `YourCompany...` id is no longer buildable and the row goes to
  `needs-rebuild` with the exact error.
- `studio_videogen.py` rebuilds `index.html` for both aspects with
  `yourco-studio-shared/build.py`, refuses a missing or silent narration, renders native
  16:9 and native 9:16 through the configured renderer
  (`~/VideoWork/keyword-run-2026-10-24/render.py`, if configured, using an available
  local or pooled render slot) into `~/VideoWork/yourco-daily/<date>/`, runs
  `final_delivery_gate.py` on BOTH cuts (fail closed, no waiver), and derives the 1:1
  square from the master with `ffmpeg-reframe-v1` as before.
- Pick, novelty rules (never re-ship, no repeated format back to back), Drive upload,
  approval card and the soft notice (exact error, sheet link, stuck rows, what is
  missing) are unchanged. The evergreen fall-back draws from
  `studio_evergreen_pool` (Studio Kit projects) while the studio engine is live.
- `--dry-run` is now side-effect free: it uses `queue_picker.py peek` (no claim),
  never writes a sheet cell, never burns the novelty state, never writes the day's
  sentinel and never posts the soft notice.

Not wired yet (open work): a **backlog** row with no composition is still not
auto-built. Generating a new Studio Kit project from the row's topic and feature
(script under `create/video/reference/script-writing-system.md` matching the
APPROVED REFERENCE RECIPE below, one ElevenLabs take with word timing, storyboard,
template from the kit, art direction, all pre-render gates) is a separate build. Until
then a human or a worker builds the project under `videos/`, puts its name in column
D and sets the row to `pending`.

## P0 style rule: plain, clear English everywhere

Every title, headline, on-screen line, narration line and slate entry is written in
plain, clear English in the owner's chosen voice. Complete sentences a smart
friend would say out loud. No compressed poetic fragments, no headline-ese, no haiku
shape. "Every new hire is ready to work on day one", not "Ready on day one". This
binds video titles, slate copy, thumbnails, descriptions and social copy.

This skill ORCHESTRATES existing pieces. It does not reinvent rendering
(the YourCompany Studio Kit, `videos/yourco-studio-shared`),
YouTube publish (`marketing/channels/youtube/publish`), or Blotato (`utilities/api/blotato-api`,
`marketing/channels/social/blotato-post`). It wires them behind one daily entrypoint plus a sheet-driven
queue, following the daily product video and blog content-sheet
pattern.

## CAMPAIGN DIRECTION (P0)

The owner reset what these psv videos are. This is now a WHOLE-PRODUCT FEATURE REFRESH
campaign: it has been too long since YourCompany posted about any of its features, so every
daily video reintroduces one feature to the audience.

Hard rules for every psv video from now on:

1. **Feature demo of column C, nothing else.** Each video demonstrates the single
   YourCompany feature named in the `feature` column (col C) of the Content Queue.
   Show the feature working inside the real YourCompany product UI.
2. **ZERO Codex / Claude / host-orchestration content.** No Claude pane, no Codex CLI,
   no MCP-connect flip, no "ask an AI assistant" framing, no API/system-to-system host.
   The `YourCompany<UseCase>MCP60Framed` and `...API60Framed` family (host-AI demos) does NOT
   satisfy this campaign and must not be reused as-is.
3. **Newly generated.** Build a fresh composition per feature; do not repackage the
   MCP/API host demos.
4. **Reminder-style framing.** The tone is "Here is a quick reminder about a YourCompany
   feature: <feature>. Here is one way you can use it." Lead by naming the
   feature, then show a concrete way to use it.
5. **Vary the demonstration angle** across videos so the campaign does not feel
   repetitive: different use cases, personas, and scenarios per feature.
6. Keep the established YourCompany Clean Kinetic theme, YourCompany logo bookends, short title card,
   30-60s length, official YourCompany brand assets, and the QA gate.
7. **If the owner chooses full-screen confetti**, any
   celebration confetti (workflow created / run completed) uses the shared
   `FullScreenConfetti` component (public library canvas-confetti) rendered at the
   composition top level: dense, full-frame, never a sparse in-card puff.
8. **If YourCompany uses square checkboxes**, every task
   checkbox in a YourCompany run/checklist view is a small rounded SQUARE, never a round
   bubble. (Avatars, status dots, progress bars, spinners stay round.) Detail in the
   product-video SKILL.md.

### REFERENCE RECIPE

Use a video approved by the owner as the benchmark for direction, voice, and script.


This is the locked reference for the whole feature-refresh campaign. New
feature videos should match its direction (reminder-style single-feature YourCompany demo),
its voice/tone, and its script structure. When building or regenerating psv videos,
use `YourCoComplianceOpsV3` as the template for pacing, narration/voice, and scriptwriting.

Check whether built rows
comply with the core rule (YourCompany-theme feature demos, no host, e.g. psv-001 Conditional Logic,
psv-002 Compliance Ops, psv-003 Workflows, psv-010 Workflows) and 10 violate it (the
Codex/Claude/host MCP+API demos: psv-004..009, psv-046..049) and must be regenerated
as pure feature demos before they can be published. The 35 backlog rows (psv-011..045)
have no composition yet and are to be built new under this campaign direction.

### FORMAT SLATE + ANTI-REPETITION (P0)

Every psv video picks a FORMAT before anything else, from
`x_System/Skills/marketing/create/video/reference/format-slate.md`. That file is the
shot-language sibling of the script-writing system: script-writing-system.md governs
the words, format-slate.md governs the framing, motion, colour ground and pacing.

VISUAL REFERENCE BANK: `x_System/Attachments/motion-reference-launch-frames/`
can hold reference frames from a public Figma library of viral product launch
videos (Netflix, Shopify, Cloudflare, Claude, OpenAI, Perplexity, Superhuman, Firecrawl
and 45 more sections). Anyone BUILDING a new composition looks at it first: browse
`_contact-sheets/` (41 sheets of 40, each with a `.manifest.txt` mapping tile index to the
full-size file in `_raw/`), or go straight to the hand-picked examples in `01-opening-hook/`
through `06-end-card/`. Use the examples to avoid having many compositions share
one skeleton, and a builder with nothing to look at reaches for `fade()` and a centred
headline every time. P0 licence: these are other companies' launch videos, reference only.
Never composite, trace, re-render or ship a frame. Take the grammar, never the pixels.
Provenance, capture method and honest limits are in that folder's README.md.

DISTILLED STYLE GUIDE (P0 for generation): `reference/MOTION-REFERENCE.md`
in this skill dir distills the frame library into nine named techniques (quiet statement
on dark, one word fills the frame, full-bleed brand-color field, UI vignette in the dark,
giant data moment, caption strip, hard cuts on the beat, logo resolve end card, negative
space) each citing its evidence frame. Every new composition and shot plan picks 3-5
techniques from it, cites the reference frames in its header comment, and never repeats
the previous shipped video's technique sequence. Proof-of-concept comp:
`side-project-videos/src/sandbox/YourCoApprovalsStatement/`.

Vary the format so consecutive daily videos look distinct.
Compare frames from recent renders to check whether all ten evergreen
compositions share ONE skeleton (logo/hook/problem/motif/payoff/cta/logoClose, 8
sequences, 7 transitions, every transition `fade()` + `linearTiming`, locked-off camera,
snow ground, one centred headline, blue pill CTA). Only the middle motif and the copy
change.

Selection method:
`pick_variant` uses a novelty-weighted RANDOM draw (format novelty
weighted 4x composition novelty, plus jitter) with a 6-day per-composition cooldown and
the previous run's format hard-excluded whenever the pool can honour it. There is no
cycle: two runs from the same state can diverge. Formats are tagged per comp in
`production.json:evergreen_formats`, which makes the ceiling explicit: 9 of 10 comps are
`template-a`, so selection can vary the feature but NOT the look. Every run writes
`runs/.build_requests.json` with the `(format, feature)` pairs the library lacks. The fix
is building those, not picking better.

Rules:
- No two consecutive shipped videos may use the same format, and no format more than
  twice in any rolling seven.
- The chosen format is written into `runs/<date>/DONE.json` as `format`, and tracked in
  `.format_state.json` next to `.evergreen_state.json`. The picker excludes the previous
  run's format. Enforced in code, not in prose.
- Never start a new composition by copying an existing `index.tsx`. That is exactly how
  the single skeleton propagated across all ten comps.
- Brand rules are unchanged: YourCompany Clean Kinetic tokens, logo bookends, square checkboxes,
  full-screen confetti on a payoff, QA gate. Variety comes from framing, never from
  going off-brand.

### SCRIPT-WRITING SYSTEM (P0)

Every narration script for a psv video is written under
`x_System/Skills/marketing/create/video/reference/script-writing-system.md`, the
video port of the Default Post-Writing System
(`marketing/create/reference/post-writing-system.md`).
It is REFERENCED from here, never copied, so the craft rules
cannot drift apart. Read it before writing or rewriting any script.

Headlines:
- PAS (Hook / Problem / Solution / Proof / CTA) is BANNED as a default shape. It was
  a pattern that leads to
  generic narration.
- Concrete noun inside the first six words. No category-truth openings
  ("Every process has a moment where it just waits").
- No triple-parallel ad cadence ("buried in inboxes. Deals idle. Deadlines slide").
- Name the mechanism, not the feeling ("the next task starts itself", not
  "work takes off"). No slogan CTA, no "on rails" phrasing.
- All post-system QA gates apply to spoken copy too:, AI word/phrase
  blacklist, banned internal vocabulary, no sensitive business data, 
  YourCompany brand framing, competitor gate.

**STALENESS GATE (this is the hole that caused the regression).** Any turn that
re-renders, regenerates, or repairs a psv video MUST first check its narration JSON
against the writing system and against the APPROVED REFERENCE RECIPE above. A
narration older than the approved recipe is stale by definition and gets rewritten
BEFORE the render. Never ship a fixed render of an unfixed script.
When fixing voice overlap, review the narration before re-rendering.


### VOICES NEVER OVERLAP AT TRANSITIONS (P0)

Per-segment voiceover clips must never overlap each other at a scene boundary.
One voice always finishes (plus a small silence pad) before the next voice
begins, even when the visuals crossfade. Video transitions may crossfade; the
AUDIO/voice track is a hard cut with a pad at every segment boundary, never a
blend. Root cause of the original defect (Approvals, YourCoApprovals30): the old
`SfxTrack` placed each VO clip at its exact authored frame and let it play its
full natural length, so any clip longer than the gap to the next cue bled its
tail over the next voice (hook/buried/gate each ran ~0.1-0.7s of real speech into
the next clip). Fix: use `src/components/VoTrack.tsx` (not `SfxTrack`) for
voiceover cues. VoTrack auto-spaces clips: each starts no earlier than the prior
clip's end + `padFrames` (default 4), using each cue's measured `durFrames`
(speech length @fps). It keeps every word and only pushes a clip later when the
prior clip is still speaking. Any composition with per-segment VO cues
(02-hook/03-.../07-cta) MUST use VoTrack with a `durFrames` on every cue. Verify
after render by isolating the loud VO (highpass + silencedetect at ~-26dB) and
confirming a clear silence gap at every segment seam.

## The content database (Google Sheet)

"YourCompany YouTube Video System"
ID `GOOGLE_FILE_ID`
https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit

Three tabs:

1. **Content Queue** (the daily pick). Columns A..T:
   `video_id | topic | feature | composition | embed_url | status | priority |
   due_date | script_status | master_status | derivatives_status | yt_status |
   yt_url | shorts_status | reels_status | tiktok_status | facebook_status |
   linkedin_status | x_status | notes`.
   The picker chooses the next due row (priority asc, then due_date asc), claims it,
   and the runner writes every per-stage / per-channel status back here. `embed_url`
   is the feature help/website page this video embeds into.

   **This Content Queue tab IS the topic list the daily pipeline works from.** There is
   no separate list anywhere else. To see what is queued, open the sheet (link above)
   or run `python3 scripts/queue_picker.py sync` (caches to `Efforts/YourCompany/Marketing/yourco-video-queue.json`, no writes).

   `status` lifecycle and cron eligibility: the picker only ever renders a row whose
   `status` is one of `""`, `ready`, `pending`, or `failed` (and whose `due_date` is
   empty or <= today). Every other status is intentionally NOT eligible:
   `in-progress` (claimed/rendering), `awaiting-approval` (rendered, waiting on a human),
   `published` (done), and `backlog` (a topic idea with no built Remotion composition yet).
   **`backlog` = an idea parked in the queue that must NOT be auto-picked** (it has no
   valid `composition`, so it would fail comp-validation and loop). To activate a backlog
   row: build/point its `composition` at a registered `YourCompany<UseCase>MCP60Framed` id, then
   set `status=pending` + a `due_date`.

   `needs-rebuild` = a row whose composition hard-fails QA or
   render; it is NOT eligible, so it can never re-pick daily and groundhog. The
   runner sets it automatically on a clean QA fail or render/validation failure; a
   human rebuilds the composition, re-runs QA green, then flips it back to `pending`.

## SELF-HEALING: no raw FAILED, fall back, retry (P0)

The daily run must NEVER post a raw "FAILED" line into the approval thread and must
almost always ship a real video. This is enforced in `yourco_video_daily.py`, not just
documented. The invariants (no raw failure posts; rely on retries,
fail-safes, and fall-backs until a video ships):

- **Fail-safe:** every stage is wrapped; a recoverable error is caught and routed,
  never re-thrown as a red post. The old `except -> discord("YourCompany daily video run
  FAILED: ...")` and `QA gate FAILED` thread posts are GONE.
- **Fall-back (evergreen rotation):** the sheet queue is the primary source of work.
  When it has no eligible/buildable row (drained), OR the picked row's composition
  fails validation / QA / render, the runner rotates in an EVERGREEN composition,
  a curated set of registered, QA-known-good full-bleed comps in
  `production.json -> evergreen_pool` (least-recently-used first, state in
  `runs/.evergreen_state.json`), so a real, proven feature video still ships that
  day. Evergreen cards are labelled "rotation re-share" and (by default) are NOT
  re-uploaded to Drive since they are already curated there
  (`fallback.upload_evergreen_to_drive`). A queue comp that fails is marked
  `needs-rebuild` (never re-picked) before the rotation engages. `YourCoHrisOnboardingAPI60Framed`
  is intentionally EXCLUDED from the pool (edge_clip fail at ~21s; needs a rebuild).
- **Retry:** transient stage errors (render hiccup, ffmpeg derive, Drive upload,
  Discord post) retry with exponential backoff (`with_retry`, tuned by
  `fallback.render_attempts` / `transient_attempts` / `backoff_base_sec`) before the
  fall-back engages.
- **Truly unrecoverable only:** if even the whole evergreen pool cannot render, the
  run posts ONE human-readable soft heads-up (never a red FAILED), deduped via
  `runs/.softnotice_state.json` so it does not repeat daily
  (`fallback.softnotice_cooldown_days`). The runner returns 0 in every handled case
  so the launchd wrapper never posts a `:rotating_light:` to #errors for a normal
  drained/soft-notice day. To keep NEW content flowing, add rows with a registered
  composition to the Content Queue; the evergreen rotation is the safety net, not a
  substitute for fresh features.
- **Error specifics:** every notice or error this lane posts
  (soft notice, #errors, thread reply) names the exact error text, links the source
  (Content Queue sheet tab URL with gid, the log path, any Drive or YouTube URL), and
  states exactly what is missing (which row, which column, which composition). A
  generic "could not render" is a defect. This applies the vault rules "Show visible
  errors" and "Blocking errors need unblock steps" in the root CLAUDE.md; follow them.

2. **Channel Matrix** (per-platform format + spec + Blotato routing). One row per
   channel: format, dimensions, Remotion preset, Blotato account id + platform,
   whether it is connected, max duration. This is the source of truth for "which
   formats this video must produce and where each one posts".

3. **Skill Registry** (mirrors the production pointer). One row per swappable stage
   naming the current production module + version + sandbox candidates. Kept in sync
   with `scripts/production.json`.

## Pipeline stages (discrete modules, defined contracts)

| # | Stage | Module (production) | Contract in -> out |
|---|---|---|---|
| 1 | content_queue | `scripts/queue_picker.py` | date -> next due video row |
| 2 | scriptwriting | `modules/script/remotion-narration-v1` | {topic,feature,duration} -> narration JSON |
| 3 | **video_generation [HARD-SWAP]** | `modules/videogen/studio-kit-v1` (was `remotion-v1`) | {Studio Kit project, slug} -> native 16:9 + native 9:16 via shared render, both gated by final_delivery_gate, + derived square |
| 4 | **theme [SWAP]** | `side-project-videos/src/themes/yourco.ts` | Remotion theme module |
| 5 | assembly (master) | (part of videogen) | -> 1920x1080 master, non-zero |
| 6 | multi_format | `modules/derive/remotion-native-v2` | master -> NATIVE portrait Remotion render 1080x1920 (falls back to blurred-fill reframe when no portrait comp exists) + square 1080x1080 |
| 7 | thumbnail_seo | `../../publish` | {topic,feature,master} -> title + per-channel desc + 1280x720 thumb |
| 8 | **QA gate [FAIL-CLOSED]** | `modules/qa/visual-v1/qa_gate.py` | video -> PASS/FAIL: edge-clip, blank-frame, accent-line-through-label, manifest geometry + non-zero assets + em-dash-free copy |
| 9 | distribution | `modules/distribute` | gated -> YouTube (yt_publish) + Blotato socials + embed handoff |

Stage 2 (script) is deliberately separated from stage 3 (videogen): swap either
independently. Each stage reads/writes only its contract, so a new engine drops in
without touching the others.

## Hard-swap mechanism (the production pointer)

`scripts/production.json` is the single registry. For every swappable stage it names
`production` (the module path) and `version`. **Swapping = repoint this file, never
edit a module in place.** The runner reads production.json (via `scripts/pointer.py`)
to learn which module to invoke, so a swap needs zero orchestrator code change.

```bash
python3 scripts/pointer.py                 # whole registry
python3 scripts/pointer.py video_generation   # current videogen module + version
```

To swap the videogen engine (e.g. Fable graduates from sandbox):
1. Build `modules/videogen/fable-v1/` satisfying the videogen contract.
2. Edit `production.json` -> `stages.video_generation.production` = `modules/videogen/fable-v1`, bump version.
3. Update the Skill Registry sheet row to match.
Done. Old `remotion-v1` stays on disk intact (File Preservation), so you can repoint back instantly.

## Sandbox / experiment structure

`sandbox/` holds parallel experimental engines that NEVER touch production:
`sandbox/fable/`, `sandbox/remotion-image-2/`, `sandbox/gemini-veo/`,
`sandbox/hyperframe/`, plus `sandbox/_template/` (copy it for new launches). Run
5-10 at once. Each bakes the SAME reference brief (psv-001 Conditional Logic) for a
fair compare, drops outputs in `sandbox/<engine>/out/` and a verdict in `NOTES.md`
(cost, render time, quality, brand-fit). A sandbox experiment graduates to
production by becoming a versioned `modules/<stage>/<engine>-v1/` dir and getting
the pointer repointed at it. Sandbox never publishes.

## Naming + organization conventions

- Video ids: `psv-NNN` (zero-padded, monotonic). One id per content-queue row.
- Slugs (render + asset filenames): `yourco-<feature-kebab>[-NNs]` matching the
  existing `~/Websites/side-project-videos/out/` convention (e.g. `yourco-cond-logic-30`).
- Compositions: PascalCase `YourCompany<Feature>` Remotion ids (existing convention).
- Modules: `modules/<stage>/<engine>-vN/` (versioned dir; never overwrite a version).
- Sandbox: `sandbox/<engine>/` (no version; experiments are throwaway until graduated).
- Derivatives: `<slug>-vertical.mp4`, `<slug>-square.mp4`, master is bare `<slug>.mp4`.
- Production pointer: `scripts/production.json` is the ONLY place the "current"
  module for a stage is declared. The sheet's Skill Registry tab mirrors it.

## QA gate (stage 8, fail-closed, runs before Drive-save / approval)

`modules/qa/visual-v1/qa_gate.py` is a REQUIRED pre-publish check on every generated
video. It exists because two feature videos shipped with visible defects: a headline
rendered on top of a diagram (unreadable overlap) and an approval flow-line struck
through the APPROVED badge with the result card clipped at the frame edge. The gate
samples frames across the timeline and blocks the pipeline on any detected defect.

```bash
python3 modules/qa/visual-v1/qa_gate.py \
  --video <master.mp4> --out-dir <qa-dir> \
  --manifest qa/manifests/<CompositionId>.json   # optional, upgrades to exact checks
# exit 0 = PASS, non-zero = FAIL. The runner treats non-zero as a HARD block.
```

What it catches AUTOMATICALLY and reliably (pixel-driven, no manifest needed):

- `edge_clip` / title-safe: the bounding box of all inked (non-background) content must
  stay inside a 4 percent title-safe inset. Catches a card jammed against or clipped at
  the frame edge. This check relies on a consistent page background in the YourCompany theme.
  FULL-BLEED AWARE: a comp's own page background reaching the frame edge is
  intended design, NOT a clip. When the content bbox touches a hard edge, the gate reads
  the edge strip: a faint page-background wash (every edge pixel close to a theme bg
  color) is allowed (`bg_bleed_edges`), a real element far from any bg color jammed at
  the edge is still a hard fail. This is what lets the MCP-demo comps render full-bleed.
- `frame_fill`: HARD-FAILS an inset floating-frame defect where
  the whole UI is boxed inside an inset window with a uniform background margin
  around it, so the background does not reach the frame edges. Fires only when all three
  window signatures coincide, a uniform-width background margin on ALL four sides, a
  rectangular inked BORDER SEAM along all four margin boundaries, and a busy interior, so
  a legitimately centered title card (non-uniform margins, no seam) and a true full-bleed
  scene (margins ~0) both pass. THE FIX for a frame_fill fail is to render full-bleed
  (the comp's ProductStage background already fills 1920x1080), never to re-add an inset
  window. Add the video to the QA visual spot-check anyway.
- `blank_frame`: a mid-timeline frame with essentially no content is flagged.

What a per-composition layout manifest (`qa/manifests/<CompositionId>.json`) upgrades to
EXACT, deterministic, hard-fail checks:

- `manifest_title_safe`: every declared text/card box must sit inside the title-safe inset.
- `manifest_text_overlap`: no text box may intersect another labeled element that is not
  its declared parent (the DataSets headline-over-diagram defect).
- `manifest_line_through_text`: no connector segment may cross an unrelated text box (a
  connector may touch its own declared `from`/`to` endpoints).
- `manifest_accent_through_label_pixels`: reads the REAL rendered pixels inside each
  declared label box and fails if a saturated accent line actually runs across it (the
  Approvals line-through-APPROVED defect), even when the declared geometry is clean.

What is NOT reliably auto-catchable, handled by a MANDATORY visual spot-check:

- Interior text-on-text overlap WITHOUT a manifest cannot be reliably separated from a
  legitimately dense-but-clean layout by pixels alone. So every run also writes a
  sampled-frame contact sheet to its out-dir, and the runner requires a visual
  spot-check acknowledgement (`yourco_video_daily.py --qa-visual-ack`, or an interactive
  review) before it will save to Drive or post for approval. The gate is fail-closed:
  no PASS, no publish. `--strict` also turns the `stroke_through_text` pixel WARNING
  into a hard fail.

Manifests must mirror the composition's actual layout constants and be updated in the
same edit that changes a layout; a drifted manifest is worse than none (delete it and
fall back to pixel + visual). Self-test: `python3 modules/qa/visual-v1/test_qa_gate.py`.

## Operations

End-to-end entrypoint: `scripts/yourco_video_daily.py`. One command runs the whole daily
loop UP TO approval and STOPS before YouTube:

```bash
python3 scripts/yourco_video_daily.py            # pick -> render -> derive -> QA -> Drive -> Discord
python3 scripts/yourco_video_daily.py --dry-run  # pick + render + QA only (no Drive, no Discord)
python3 scripts/yourco_video_daily.py --force    # ignore today's sentinel and rerun
python3 scripts/yourco_video_daily.py --strict-qa --qa-visual-ack
```

It: picks the next-due row, renders the landscape master (Remotion, foreground),
derives vertical (Shorts/Reels/TikTok) + square (X), runs the FAIL-CLOSED QA gate,
saves the master + derivatives as flat, cleanly-named files directly in the Drive
"YourCompany Feature Videos" folder (no dated subfolder; qa_report.json stays local in the
run dir), and posts a Discord approval card (Drive link +
master video compressed under the ~10MB cap, else link-only) to the YourCompany-video thread.
It drafts per-channel social copy to `runs/<date>/social_drafts.json` but posts
NOTHING. It NEVER publishes to YouTube and NEVER auto-posts to any social channel.
Idempotent per day via `runs/<date>/DONE.json`.

Drive target (work account, Marketing shared drive): the shared
`YourCompany Feature Videos` folder, id `GOOGLE_FILE_ID`. Output lands
FLAT, one cleanly-named file per format directly in that folder (no dated
subfolder), named `YourCompany <Feature> - <aspect> - <YYYY-MM-DD>.mp4` where aspect is
`16x9` (master) / `9x16` (vertical) / `1x1` (square), so daily renders read
cleanly alongside any curated feature videos, keeping all YourCompany generated
video in one place.
Avoid floating dated subfolders.


subfolders were moved into YourCompany Feature Videos at that time and remain as
subfolders (only NEW output is flat).

Discord approval destination: the YourCompany-video conversation thread
`100000000003886332` (the thread this system was built in). Redirect by passing
`--discord-channel <id>` or changing `DEFAULT_DISCORD_CHANNEL` in the entrypoint;
a dedicated `#content` channel is a reasonable later home once the cadence is proven.

Daily schedule (if using launchd on macOS): `com.harness.yourco-video-daily`, plist at
`~/Library/LaunchAgents/com.harness.yourco-video-daily.plist`, wrapper
`scripts/run-yourco-video-daily.sh`, fires daily at 03:15 local. Logs to
`x_System/Assistant/logs/yourco-video-daily*.log`. Errors notify Discord `#errors`.
Load/reload: `launchctl unload <plist>; launchctl load <plist>`; verify with
`launchctl list com.harness.yourco-video-daily`.

## Daily loop + publish gates

The daily loop follows this sequence:
pick -> script -> generate master -> derive formats -> thumbnail/SEO -> QA -> distribute,
writing status back to the sheet at each step, idempotent per day (a sentinel so
intra-day retries do not double-produce).

Publishing to PUBLIC YouTube and PUBLIC social channels is outward-facing, so it
falls under the mandatory-QA-before-publish + outbound-approval rules. Gate options:

- **Option A (RECOMMENDED): auto-produce + hold-as-draft + Discord-approve-to-distribute.**
  The cron auto-runs pick -> generate master -> derive all formats -> build thumbnail
  + per-channel copy, uploads the YouTube master + Shorts as PRIVATE/UNLISTED, and
  posts a Discord card with all formats + drafted per-channel copy. The owner approves in
  Discord; only then does the runner flip YouTube to public and fire the Blotato
  social posts. This keeps the loop fully automated up to the gate, and keeps a human
  on the public-facing send. It matches `feedback_mandatory_qa_before_publish` and the
  P0 outbound-approval rule.
- Option B: automated-QA auto-publish (no human gate). The runner self-checks (assets
  non-zero, theme bookends present, copy em-dash-free, embed URL present) and publishes
  public unattended. Faster, but it auto-posts to public channels with no human in the
  loop. NOT recommended for YourCompany brand channels.

The daily launchd plist is NOT installed until the owner approves the plan + picks a gate.

## Today's proof-of-life

The render path is proven: `~/Websites/side-project-videos` renders the current YourCompany
theme (`src/themes/yourco.ts`, Clean Kinetic). `psv-001` Conditional Logic renders to
`out/yourco-cond-logic-30.mp4` via composition `YourCoCondLogic30`. Master + derivatives can
be produced today; nothing is published to any public channel without the gate.

## MCP-demo style

The daily pipeline now renders the polished MCP-demo videos (Claude/Codex host + real
YourCompany app UIs), NOT the old Clean Kinetic feature comps. The Content Queue
`composition` column points at framed ids `YourCompany<UseCase>MCP60Framed` (e.g.
`YourCoVendorReviewMCP60Framed`, `YourCoOnboardingMCP60Framed`, `YourCoAuditReadyMCP60Framed`,
`YourCoFindSopMCP60Framed`, `YourCoStuckOnboardingsMCP60Framed`, `YourCoTeamOverdueMCP60Framed`).

Full-bleed framing: `src/product-concepts/InsetWindowFrame.tsx`
(+ `framed.tsx`, registered in `Root.tsx`) wraps each proven MCP-demo comp behind the
`...Framed` ids the queue and `Root.tsx` reference. It USED to scale each comp down into
an 84px inset snow window so no inked pixel reached the edge and it passed the old
`edge_clip` gate. To avoid an inset floating-frame look,
the wrapper is
a FULL-BLEED pass-through (the comp's ProductStage background fills 1920x1080 edge to
edge), and `qa_gate.py` was upgraded so full-bleed passes honestly, `edge_clip` now
allows a faint page-background wash reaching the edge (a real element at the edge still
hard-fails), and the new `frame_fill` check HARD-FAILS the inset-window look so it cannot
regress. The gate is NOT weakened; it is stricter (it now bans the boxed window too). To
add another MCP video to the loop: build/pick its 16:9 comp, add a `frame(...)` export in
`framed.tsx`, register the `...Framed` Composition in `Root.tsx`, and set a queue row's
`composition` to that id. Never re-introduce a scaled inset window to pass QA.

Native vertical rendering: the multi_format stage uses
`modules/derive/remotion-native-v2`. It renders the composition's portrait sibling
natively in Remotion (explicit `native_vertical_comps` map in production.json, else
`<Composition>Vertical` registered in `Root.tsx`), normalizes to an X-safe encode, and
ffprobe-verifies 1080x1920. If no portrait comp exists, or the native render fails, it
falls back to the old blurred-fill reframe so the run still ships, reports
`vertical_mode=derived-fallback`, and the runner posts one warning to Discord #errors.
To make a feature render natively vertical, BUILD its portrait comp in side-project-videos
and register it; no pipeline change is needed.

All rotation comps must render native vertical. Use
purpose-built portrait comps in `side-project-videos/src/portrait/`, and ensure each one
commits to a DIFFERENT format from `marketing/create/video/reference/format-slate.md`
rather than cloning the template-a skeleton that made every daily look the same:

| Landscape comp | Portrait comp | Format |
|---|---|---|
| YourCoWorkflowTemplate | YourCoWorkflowTemplateVertical | screen-recording |
| YourCoWorkflow | YourCoWorkflowVertical | typographic |
| YourCoComplianceOpsV3 | YourCoComplianceOpsV3Vertical | scenario |
| YourCoAutomations | YourCoAutomationsVertical | data-number |
| YourCoVisibility30 | YourCoVisibility30Vertical | split-before-after |
| YourCoForms30 | YourCoForms30Vertical | pov-waiting |
| YourCoCondLogic30 | YourCoCondLogic30Vertical | anatomy-exploded |

`src/portrait/kit.tsx` is a BRAND kit only (colours, fonts, safe area, logo bookends,
checkbox, confetti). It deliberately has no shared SCENE_SEC map and no shared transition,
because that shared skeleton is what propagated the sameness. None of the 7 uses stock
photography. Squares are still all derived (no native
square comps exist yet). `yourco_video_daily.py --composition <Comp> --dry-run --force`
forces one composition through render + derive + QA for testing.

## Hard rules

- Follow the owner's punctuation preferences across scripts, the sheet, video copy and descriptions.
- Never publish to public YouTube or any social channel without the owner's chosen gate.
- Route sheet writes through `queue_picker.py` using the configured gws account.
- YourCompany YouTube publishes via `yt_publish.py` (Keychain `youtube-refresh-token`), NOT
  Blotato (Blotato has no YourCompany YouTube account).
- Swap a stage by repointing `production.json`, never by editing a module in place.
- File Preservation: version new modules; keep the prior working module intact.

## P0 HARD RULE: a published YouTube video is IMMUTABLE

**Once a video is published to YouTube, it is frozen in time. We never touch it again.**

Forbidden on ANY already-published video, on every channel, forever:

- No metadata edits. Not the title, description, tags, category, thumbnail, playlist, or anything else.
- No privacy changes. Never flip a public video to private or unlisted.
- No deletion. Not the video, not the upload.
- No replacement. Never re-render and re-upload a corrected version of a video that is already live, and never pair that with privatising the original. A replacement is two violations, not a workaround.
- No "fixing it in place" by any other means.

**Defects in published videos are fixed FORWARD only.** If a published video carries a
watermark, a typo, a wrong logo, a bad thumbnail, or any other defect, the ONLY
permitted response is to fix the pipeline so FUTURE videos are correct. The
published one stays exactly as it is, defect and all.

**The word "fix" does not authorise touching published videos.** Neither does
"clean it up", "sort it out", "make the channel clean", "do it", "go ahead", or
approval of a plan that happens to contain a re-upload step. There is no phrasing
short of the owner explicitly and specifically naming the published video and the
exact action they want taken on it. When an instruction is ambiguous about scope,
it means future videos. Ask before you ever assume otherwise.

**The mirror half of the rule: anything NOT yet published is fair game to fix and ship.**
The boundary is the publish event itself, not the age of the asset. A render sitting
at status ready, an orphaned render whose upload failed, a draft a gate held back, a
queue row stuck in progress: all of these SHOULD be diagnosed, repaired and published.
That is required work, not a risk. The moment the upload returns a video id, that same
asset becomes untouchable.

**Gates are never bypassed to satisfy "get it published".** An unpublished asset
must still pass the watermark gate and the bookend verification before upload. If
it cannot pass, it is not ready. Say so and hold it; never ship it dirty.

Why this rule exists: a one-word "fix" on an open
question about published videos carrying a watermark defect was read
as approval to replace them. Multiple public videos were re-uploaded as new public
versions and the originals set to private. The owner then stated the rule. Nothing
was reverted, because reverting would be more touching of published videos.

## Both aspects every run

The listicle job (`listicle_daily.py`, when enabled on the owner's chosen schedule) must end every video with both a 16:9 and a native 9:16 cut. Ready to post needs both Drive links. One passed cut plus a failed cut sets Status "Needs 9:16" or "Needs 16:9"; the launcher picks those rows before any Queued row and the worker re-renders only the missing aspect. Post both stamped copies to the configured Discord thread only with the owner's approval. Rule text: marketing/create/video/_contracts/video-lab-catalog.md "Both aspects every run".
