# Video Format Slate + Anti-Repetition Rule (canonical)

> Status: DEFAULT for every product video built in this vault.
> Sibling of `reference/script-writing-system.md`. That file governs the WORDS.
> This file governs the SHOT LANGUAGE. Read both before building or regenerating a video.
>
> VISUAL REFERENCE BANK:
> `x_System/Attachments/motion-reference-launch-frames/` holds 1,635 real frames
> captured from a public Figma library of viral product launch videos (Netflix,
> Shopify, Cloudflare, Claude, OpenAI, Perplexity, Superhuman, Firecrawl and 45 more).
> LOOK AT IT before building a composition. Browse `_contact-sheets/` (41 sheets,
> 40 frames each; each sheet has a `.manifest.txt` mapping tile index to the full-size
> file in `_raw/`). Hand-picked examples sit in `01-opening-hook/`, `02-text-treatment/`,
> `03-transition/`, `04-product-ui-reveal/`, `05-data-number-moment/`, `06-end-card/`.
> P0: reference only. Never composite, trace, re-render or ship any frame. Take the
> grammar, never the pixels. Full provenance and limits in that folder's README.md.

## Why this exists (the diagnosed failure)

Check whether successive product videos look too similar.
Extract and compare frames from recent renders:

- Every evergreen composition is the same skeleton:
  `SCENE_SEC = { logo:2, hook:3, problem:4, <one motif scene>, payoff, cta, logoClose:2 }`,
  8 `TransitionSeries.Sequence` blocks, 7 transitions, and every single one of those 7 is
  `fade()` with `linearTiming`. Verified across YourCoCondLogic30, YourCoApprovals30, YourCoDataSets,
  YourCoAutomations, YourCoVisibility30.
- Every one opens on a snow/white field with a single centred 88-104px headline with one
  blue-accented word, holds a small centred UI card in the middle third with large empty
  margins, and closes on the same blue pill CTA over `company.example`.
- Camera is locked off in all of them. No push, no cut, no shot-size change, no scale contrast.

So the only thing that varies between videos is the middle motif and the copy. That is one
template with different words. The script system fixed the words; the shot language was never
addressed.

Second, structural cause: the content queue is empty, so every daily is an evergreen re-share.
`pick_evergreen` is a least-recently-used rotation over a 10-composition pool, which means the
loop repeats on a ~10 day cycle regardless of how good any single video is.

## The rule (P0)

1. **A video is not a template fill.** Before building, pick a FORMAT from the slate below and
   commit to its shot language. The format decides framing, motion, colour ground and pacing.
   Copy and feature are chosen after the format, not before.
2. **No two consecutive videos may use the same format.** Not the same format as the previous
   shipped video, and no format may appear more than twice in any rolling seven.
3. **Record the format used.** Every render writes `format` into its run record (yourco-daily:
   `runs/<date>/DONE.json`, and `.format_state.json` alongside `.evergreen_state.json`).
   The picker must exclude the previous run's format. Enforcement lives in code, not in prose.
5. **No fixed rotation, ever** (reviewer feedback: try different approaches and do not stick to a fixed rotation). Selection is a novelty-weighted random draw, not a cycle. Two runs from the
   same state must be able to produce different videos. See "Selection is not the fix" below.
4. **Same brand, different grammar.** YourCompany Clean Kinetic colour tokens, logo bookends, square
   checkboxes, plentiful full-screen confetti on a payoff and the QA gate all still apply.
   Variety comes from framing and motion, never from going off-brand.

## Frame-level grammar

Formats say WHICH video to make; the frame-level look of every shot is governed by
`x_System/Skills/marketing/channels/youtube/automation/yourco-daily/reference/MOTION-REFERENCE.md`,
distilled from the 1,635-frame launch-video reference library at
`x_System/Attachments/motion-reference-launch-frames/`. Pick 3-5 of its nine techniques
per video and cite the evidence frames in the composition header.

## The slate (7 formats, each a genuinely different grammar)

| # | Format | Shot language | Ground | Motion signature |
|---|---|---|---|---|
| 1 | **Screen-recording-led** | Real YourCompany UI at near-full-bleed inside the inset window frame; cursor drives the story; type appears as a caption strip, never as a hero headline | Product UI, edge to edge | Cursor-led pans and scroll, click-punch zooms |
| 2 | **Single bold typographic** | No UI at all. Six words at a time filling the frame, kinetic type only, one colour ground per beat | Solid saturated YourCompany colour, changes per beat | Hard cuts on the beat, type scale slams |
| 3 | **Scenario / character** | A person and their day. Named character, phone, desk, the actual moment the process breaks. UI only appears as the thing they touch | Photographic or illustrated environment | Handheld drift, over-the-shoulder framing |
| 4 | **Data / number-driven** | One number owns the frame at a time, at 300px+. Counters, bars and clocks are the subject, not decoration | Dark navy field, numbers in YourCompany blue | Count-ups, ratchets, hold-then-snap |
| 5 | **Split-screen before/after** | Frame divided the whole way through. Left = the manual way running in real time, right = the YourCompany way finishing first | Split: fog left, snow right | Two clocks running in parallel, right one wins |
| 6 | **First-person POV of waiting** | Locked POV shot of the thing that is blocked: an inbox, a stalled record, a chat with no reply. Time visibly passes | Dimmed, desaturated until the payoff | Time-lapse, then a single hard cut to colour |
| 7 | **Anatomy / exploded diagram** | The workflow taken apart in 3D perspective, layers separating and reassembling, labelled like a schematic | Deep field with depth-of-field | Orbit, layer separation, reassembly |

One compliance operations video is the closest thing to a second format the pipeline
already has (dark navy opener, scattered evidence cards). It is the proof that the look CAN move;
it is also the only one that does.

## Build order

1. Pick the format (must differ from the previous shipped video).
2. Write the script under `script-writing-system.md` FOR that format. A typographic video and a
   screen-recording video do not take the same script.
3. **Look at the reference bank first.** Open two or three contact sheets in
   `x_System/Attachments/motion-reference-launch-frames/_contact-sheets/` and the category
   folder matching the moment you are unsure about. Pull the full-size frame from `_raw/`
   via the sheet's manifest when you want a closer look. Decide the opening hook, the type
   treatment and the end card by looking at how other launch videos did it, not by
   defaulting to the last composition. Reference only, never reproduce.
4. Build the composition to that format's shot language. Do not start from a copy of an existing
   composition's `index.tsx`, which is exactly how the one skeleton propagated.
5. QA gate, logo gate, voice-overlap gate, staleness gate as normal.
6. Write `format` into the run record.


## Selection is not the fix

The follow-up guidance: do not replace the LRU rotation with a better rotation. Correct. An LRU cycle
over ten near-identical compositions and a smarter cycle over the same ten are the same video.

What changed in code (`yourco-daily/scripts/yourco_video_daily.py`):

- `pick_evergreen` (LRU) is replaced by `pick_variant`, a **weighted random draw**. Weight is
  `1 + comp_age + 4 * format_age`, times a `uniform(0.6, 1.4)` jitter. Format novelty dominates,
  composition novelty breaks ties, and the jitter means the order can never harden into a cycle.
  Two runs from an identical state genuinely diverge. `pick_evergreen` remains as an alias.
- **Composition cooldown**: a comp used in the last `comp_cooldown_days` (6) is excluded while any
  alternative exists. Without it, the anti-repetition rule collapses onto the one non-skeleton
  video every other day, which is a worse rotation, not a better one.
- **Format tagging**: `evergreen_formats` in `production.json` tags every pool comp. This makes the
  real problem measurable rather than arguable: **9 of 10 comps share one template**, the single copied skeleton. Only one is anything else.
- **Format starvation is reported, not hidden.** When every candidate shares the previous run's
  format, the picker logs `FORMAT-STARVED` and sets `_format_starved` in `.format_state.json`
  instead of silently skipping the P0 rule.
- **Build requests**: every run writes `runs/.build_requests.json`, the `(format, feature)` pairs
  the library does not have. This is the output that actually matters.

The honest ceiling: with the pool as it stands, the picker can vary WHICH feature ships and can
stop the 10-day cycle, but it cannot vary the LOOK, because 9 of 10 sources share one shot
language. **Variation has to come from generation, not selection.** The daily loop should be
composing each video against a format from the slate, not choosing among finished files. Until
those compositions exist, `.build_requests.json` names what to build next.

Second-order: the deeper cause is still the empty content queue, which is what forces evergreen
re-shares at all. A fed queue with format-tagged rows removes the fallback from the critical path
entirely.

## What never varies (brand invariants)

Experimentation is bounded. These are fixed regardless of format, and no exploration slot may
touch them: YourCompany Clean Kinetic colour tokens, the logo bookends, square checkboxes, the approved
voice recipe and `script-writing-system.md`, the VoTrack no-voice-overlap rule, the staleness
gate, the QA gate and logo gate, the em-dash and AI-blacklist checks, the
competitor gate. Variation lives in framing, motion, colour ground, pacing and shot count. It
never lives in the quality bar.
