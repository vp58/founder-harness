# Motion Polish Checklist (agency QC pass)

Automated by `_contracts/scripts/polish_qa.py` (measurable items) and `_contracts/scripts/polish_vision.py` (the eye pass). Items marked **[auto]** are machine-checked, **[eye]** need the vision pass or a human.

Scope: short product/ad video, 15 to 60 seconds, 16:9 and 9:16, built in HTML/GSAP, held to After Effects agency delivery standards. Sourcing: established public standards (Netflix and BBC timed text, Material Design motion, SMPTE safe areas, WCAG, the 12 principles, GSAP docs). Verified against the published guide: Netflix English timed text allows 42 characters per line and up to 20 characters per second for adult programs. Thresholds the gates enforce are the ones in `polish_qa.py`; where this page gives a range, the gate uses the stricter end unless noted.

---

## 1. Layout

- **Spacing grid: 4 px or 8 px base unit** [auto]. Every margin, gap, and offset should be a multiple of the base unit [Material Design, 8pt grid convention].
- **Padding tokens, not one-off values** [auto]. Reuse a fixed padding scale (e.g. 8/16/24/32 px) rather than ad hoc numbers per scene.
- **Consistent gaps within a group** [auto]: repeated elements (list items, logo row, stat cards) share the exact same gap value, not visually-close-but-different values.
- **Edge alignment** [auto]: elements meant to align share the same X or Y coordinate exactly.
- **Optical alignment** [eye]: shapes with different visual weight (a circle vs. a square, a serif cap vs. a number) that share a mathematical edge often look off; nudge 1 to 3 px so they read as aligned to the eye. Classic type-design and layout craft, not just math [optical alignment / optical kerning convention].
- **Near-misses: 1 to 6 px** [auto]: the most common defect is "almost aligned." Flag any two elements whose edges differ by 1 to 6 px, since it registers as a mistake, not a choice.
- **Tangents** [eye]: two shapes or a shape-and-edge that touch or nearly touch without a clear relationship ("kissing" edges) read as an accident. Either overlap deliberately or separate by at least one grid unit (**4 to 8 px** minimum gap) [tangents in design composition, classic art/design principle].
- **Near-collisions between moving elements** [auto]: two animated layers should not pass within less than one grid unit of each other unless it is an intentional overlap/reveal.
- **Title-safe area: 90% (early digital) to 93%** of frame, center-anchored [SMPTE/broadcast safe-area convention]. Keep all text inside this inset.
- **Action-safe area: 93% to 96.5%** of frame [SMPTE/broadcast safe-area convention]. Keep all essential graphic action inside this inset; only full-bleed background art should touch the true edge.
- **9:16 social UI safe zones** [eye]: reserve roughly the **top ~14%** of frame (status bar, account name/caption overlay) and the **bottom ~20 to 35%** (caption text, like/comment/share rail, CTA sticker, progress bar) as UI-covered on Reels/TikTok/Shorts. Keep logo, key copy, and CTA text out of both bands.

## 2. Typography

- **Reading speed / hold time**: target **~15 to 17 characters per second (CPS)** for adult viewers, never exceeding **~20 CPS** [Netflix Timed Text Style Guide, BBC subtitle guidelines convention]. In words: roughly **2.5 to 3 words per second**.
- **Minimum on-screen duration per caption/line: 1 to 1.5 seconds**, even for a single short word [Netflix/BBC convention: no caption under ~5/6 second, floor applies per-line].
- **Practical hold formula [auto]**: `hold_seconds = max(1.0, word_count / 3) + 0.5` beat before exit. A 3-word line holds at least ~1.5 s; pad every computed hold by a settle beat.
- **Widows and orphans** [eye]: no line break that leaves a single short word alone on its own line at the start or end of a text block; rebalance the break by hand, don't just auto-wrap.
- **Max line length: ~32 to 42 characters per line** for on-screen video captions [Netflix/BBC captioning convention], shorter than print because of glance-reading at a distance.
- **Baseline alignment** [auto]: multi-line or multi-element text blocks share a consistent baseline grid; mixed type sizes in one group should sit on a shared baseline, not visually centered against each other.
- **Kerning/tracking at display sizes** [eye]: large display type (callouts, hero numbers) needs manual kerning; default font metrics under-kern at large sizes. Tighten tracking slightly (roughly -1% to -3%) on headlines above ~48 px.
- **Minimum text size on phone**: no body/caption text under **~24 px equivalent at 1x** (scale for device density) for legibility on a handheld 9:16 viewport; CTA text should read clearly at arm's length.
- **Contrast ratio: WCAG 4.5:1** for normal text, **3:1** for large text (≥ 24px / 18.66px bold) [WCAG 2.x contrast minimum]. Check text against its actual video background, not an assumed solid color.

## 3. Easing and timing

- **No linear moves**, except deliberately continuous loops (e.g. a constant-speed marquee or spinner) [12 principles: slow in/slow out].
- **One consistent ease family per project** [auto]: don't mix `power2`, `expo`, and `back` ad hoc; pick 2 to 3 named eases (e.g. `power2.out` for entrances, `power2.in` for exits, one `back.out` for emphasis) and reuse them everywhere.
- **Ease-out for entrances, ease-in for exits** [auto]: elements decelerate into their resting position and accelerate away, matching real-world motion and GSAP's own recommendation to bias eases this way [GSAP easing docs].
- **Overshoot amount: 5 to 10%** of travel distance when using a back/elastic ease for emphasis moves [GSAP `back.out(1.2 to 1.7)` typical config, general motion-design convention]. More than that reads as bouncy/toy-like for product ads.
- **Typical durations** [auto]:
  - Micro UI feedback (icon tap, button state): **150 to 300 ms** [Material Design motion durations].
  - Standard element transitions (card, panel, small move): **200 to 400 ms**.
  - Large moves / full-screen transitions: **400 to 700 ms** [Material Design motion durations].
  - Never hold a single ease curve motion past ~800 ms without a hold or secondary beat; long moves feel sluggish.
- **Stagger rhythm: consistent 30 to 80 ms offset** between repeated elements (list items, icon grid, logo wall) [auto]. Pick one stagger value per group; irregular staggers look like a bug.
- **Hold times: 0.5 to 1 second** after an element settles, before the next action or exit begins [auto]. This is the "let it breathe" beat; cutting straight from settle to exit reads as rushed.
- **No hard stops** [auto]: every animated property should ease to zero velocity at its endpoint; a tween that just stops (no ease-out) is a defect.
- **Motion blur: 180-degree shutter equivalent** on fast moves (roughly shutter angle = 0.5 x frame duration) [standard AE/film convention]. Apply directional blur to any element moving faster than ~ its own width per frame.
- **Velocity continuity between keyframes** [eye/auto-partial]: when chaining tweens on the same property, the outgoing velocity of one tween should roughly match the incoming velocity of the next (graph-editor smoothness), not snap from fast to a fresh ease-in-from-zero.

## 4. The 12 principles (UI/product motion lens)

- **Anticipation**: a small counter-move or scale-down before a big move telegraphs direction (e.g. slight squash before a button "launches").
- **Follow-through / overlapping action**: secondary elements (shadow, icon inside a card) settle slightly after the parent, not in perfect lockstep.
- **Arcs**: moving elements travel a slight curve, not a straight diagonal, when it reads more natural (logo reveals, callouts).
- **Slow in / slow out**: see easing section above, the animation-principles root of the ease-in/ease-out rule.
- **Secondary action**: supporting motion (a glow pulse, a subtle particle) reinforces the primary action without competing for attention.
- **Staging**: only one focal action per beat; competing simultaneous motions confuse the eye. Stage sequentially or push secondary motion into the background.
- **Timing**: number of frames/duration communicates weight, importance, mood, not arbitrary.
- **Exaggeration**: product callouts and stat reveals can overshoot/pop slightly (see 5 to 10% overshoot) for punch, but stay short of cartoonish for B2B/ad delivery.
- **Appeal**: typography, iconography, and color choices should feel considered and on-brand at every single frame, not just the final held frame.

## 5. Rendering craft

- **Pixel snapping** [auto]: elements at rest (holds, before/after a tween) should sit on whole-pixel coordinates; sub-pixel resting positions cause shimmer, especially on thin text and hairline strokes.
- **Subpixel shimmer / jitter** [auto]: check text and thin strokes (< 2 px) for visible vibration frame to frame, most common on GPU-accelerated transforms; fix with `force3D`, rounding transform values, or snapping to whole px at rest.
- **Consistent stroke weights** [auto]: same visual element (icon outline, underline, divider) should use the same stroke weight everywhere in the piece, not resized inconsistently by scale transforms.
- **Color consistency scene to scene** [auto]: brand colors should match by exact hex/RGB value across every scene; a color that visually "looks close" but differs by even a few RGB values is a defect once scenes are cut together.
- **Banding** [eye]: gradients and glows should be checked at final export bit depth for visible stepping; use dithering or a slightly noisier gradient stop if banding appears.
- **Grain** [eye]: if a grain/texture overlay is used for brand consistency, confirm it is present and at the same intensity/scale across every scene, not applied to some shots and missed on others.
- **Object construction** [vision gate, close-ups]: every drawn object must be built like the real thing. Parts join where they join in life (a gavel handle meets the middle of its head), proportions are believable, nothing floats, bends at an impossible angle or pokes through another part, arms and hands attach at shoulder and wrist, and a striking or resting object stops on the surface instead of passing through it. `polish_vision.py` now crops every visible illustrated object (inline SVG art and images, not text, not `data-qa-allow="*"` watermarks) at each key frame, the middle of each motion strip and a 1.5 s sweep, enlarges it, and the judge reviews those OBJECT CLOSE-UPS pages one object at a time. A malformed object is HIGH even when small or brief. Why it can be missed: the judge may only see whole frames at contact-sheet size, and a peak pose may never be a key frame. For any kit icon that moves, also snapshot its peak pose (`hyperframes snapshot --at <peak> --zoom x,y,w,h`) before render.

## 6. Transitions and loops

- **Continuity**: an element crossing a cut should exit and enter the next scene with matching direction, scale, and color, not a jump-cut mismatch.
- **Match cuts**: where two scenes share a compositional anchor (a logo, a hand, a product shape), align its screen position across the cut.
- **No dead frames** [auto]: no frame range where nothing on screen is moving and no hold/beat is intentional; every static moment should be a deliberate hold (see 0.5 to 1 s hold rule), not an accidental gap.
- **No still, empty stretches** [auto + vision judge]: no scene sits mostly empty (about 60% or more of the frame unused) for more than about 2.5 s, or unchanged for more than about 2 s with a large empty share, unless the emptiness is composed (one centred hero, a brief full-colour beat). Principles and examples: `SKILL.md` "Every second earns the frame". Gate: `_contracts/scripts/still_space_qa.py`.
- **Loop seam match** [auto/eye]: for looping social deliverables, the first frame and the frame immediately after the last frame must match in position, color, and (if audio loops) waveform phase, so the loop point is invisible on repeat viewing.
- **First-frame thumbnail quality** [eye]: the literal frame 0 (what shows as a static thumbnail/poster frame before play) should be a complete, legible, on-brand composition, not a blank hold or mid-transition frame.

**Motion strip rules (from lessons on a short motion reel).** Judged on sequences, not stills: text exits whole (no sliced half-letters for more than 2 frames); text lands within 0.15 s of its scene; every wipe grows from an on-screen object; a new action every 1 to 1.5 s in cuts of 20 s or less; at most one product-card scene per 15 s; the end card lands as one lockup and holds 1 to 1.5 s; the cursor only appears to act. Standard fixes: exit the line box with `psIn` over 0.2 s before the wipe starts (or parent it to the outgoing scene), start the headline `cue()` on the scene-open word, re-anchor the wipe origin to the nearest circle or square in frame, replace an idle hold with one ambient beat (a pill stamp, a push-in on the stressed word), and build the end card as a single timeline group.

## 7. Audio

- **SFX on the exact visual hit frame, ± 1 frame** [auto, if hit-frame metadata exists]: whooshes, impact hits, and UI sounds should land within one frame of the corresponding visual peak (landing, snap, reveal).
- **VO lines should not overlap key motion** [eye]: avoid stepping a hard visual beat (a big reveal, a logo snap) directly under a VO word; give the beat a clear half-beat of silence or let VO finish just before the beat.
- **Loudness targets**:
  - Social/streaming delivery: **-14 LUFS integrated** [common streaming/social loudness convention, e.g. Spotify/YouTube/most social platforms target -14 LUFS].
  - Broadcast delivery: **-23 LUFS integrated** [EBU R128 / broadcast convention].
  - **True peak: ≤ -1 dBTP** in both cases to avoid clipping on lossy re-encodes.

## 8. Common defects and standard fixes

| Defect | How to spot it | Standard fix |
|---|---|---|
| Near-miss alignment (1 to 6 px off) | Measure edge deltas between elements meant to align | Snap to a shared edge/grid line |
| Linear tween | Constant velocity, no ease curve in the timeline | Apply the kit ease: `psOut` in, `psIn` out, `psInOut` for camera and wipes |
| Widow / orphan line break | Single short word alone on a line | Rebalance the manual line break |
| Text held too short | Caption duration < word_count/3 + 0.5s | Extend hold to `words/3 + 0.5s` minimum |
| Tangent (shapes kissing) | Two edges touch or nearly touch with no clear relation | Overlap clearly or separate by ≥ 1 grid unit |
| Inconsistent padding | Same-role element uses a different margin value elsewhere | Replace with the shared padding token |
| Irregular stagger | Offsets between repeated items vary (e.g. 40, 65, 30 ms) | Apply one fixed stagger value (30 to 80 ms) |
| Hard stop | Motion halts abruptly with no deceleration | Add ease-out to the tween's tail |
| Subpixel shimmer | Text/strokes vibrate at rest or during pans | Round to whole px, force3D, snap at rest |
| Mixed ease families | Some tweens `back.out`, others default/linear, no pattern | Standardize to the project's 2 to 3 approved eases |
| Overshoot too large | Bounce/overshoot exceeds ~10% of travel | Reduce back-ease overshoot config to 5 to 10% |
| Missing hold beat | Element settles then exits immediately | Insert 0.5 to 1s hold before the next action |
| Reading speed too fast | Caption CPS > 20, viewer can't finish reading | Shorten the line or extend on-screen duration |
| Line too long | Caption exceeds ~42 characters | Break into two shorter lines or trim copy |
| Color drift scene to scene | Same brand element uses slightly different hex per scene | Recolor to the single source-of-truth token |
| Loop seam mismatch | First and last frame don't match on replay | Adjust end frame to match start position/color exactly |
| Dead frame gap | Timeline has motionless time with no intended hold | Add a beat/hold or trim the gap |
| SFX off the hit frame | Whoosh/impact lands before or after the visual hit | Nudge audio cue to land within ±1 frame of the hit |
| Out-of-safe-area text | Text or logo sits past the 93%/96.5% inset | Reposition inside title-safe / action-safe bounds |
| Low contrast text | Text/background contrast below WCAG minimum | Add a scrim, shift text color, or increase weight |
| Near-collision in motion | Two moving layers pass within < 1 grid unit | Widen the path or stagger timing so they clear each other |


## 9. Gate code to fix, studio kit (the fix playbook)

Every `polish_qa.py` code has one standard fix in the kit. Fix in `src/template.html` (or the shared kit when the cause is shared), rebuild, re-run. Worked examples are from a past sample project.

| Gate code | Standard fix in the kit | Example |
|---|---|---|
| `tangent` (HIGH) | Overlap clearly (a badge half on a corner) or separate by at least one space token (`SPACE.xs` 8 px) | A plaque moved off the window frame onto clear wall; a step number moved further onto the tile corner, a check circle moved in 8 px |
| `cramped_text` | Label to field gap is `SPACE.xs` (8 to 12 px); rhythm header, 24, label, 12, field, 24, list | "Change type" label sat 2 px above its field |
| `near_collision` | Shrink or move the smaller object so it clears by `SPACE.xs` or more on every side | Lock badge 70 px to 44 px between the approval tiles |
| `near_miss_align` | Snap both to the same edge or centre (same `left`, or `text-align:center` on one shared box) | |
| `uneven_gap` / `uneven_padding` | One gap token per group, one padding token per card family (`SPACE`) | |
| `off_center_text` | Use `pill()` (symmetric padding) instead of hand-set left and width | |
| `baseline` | Same `top` and `line-height` for same-size text in a row | |
| `text_too_small` | Kit minimum 22 px at the final scale, so size for the smallest camera scale in the scene | |
| `read_time` | Hold = 0.3 s + words / 3 per second, measured from fully in to the start of the exit | |
| `widow` | Set the line breaks by hand (`kin()` lines, or `\n` with `white-space:pre`) | |
| `low_contrast` | Pepper or white text on brand fills; grey metadata only on white | |
| `linear_move` / `default_ease` / `off_kit_ease` | Kit eases only: `EASE.in`, `EASE.out`, `EASE.move`, `EASE.pop` | |
| `entrance_ease_in` | Entrances decelerate (`psOut`, `psSpring`); stamps and drops are exempt | |
| `stagger_irregular` | One `stagger:` value (30 to 90 ms) instead of hand-offset starts | |
| `hard_stop` | End every move on an ease out (`psOut`, `psLand`, `psSpring`) | |
| `subpixel_jitter` | Hold at whole px at rest (`gsap.set(el, {x: Math.round(x)})`), `force3D`, no sub-px drift on text | |
| vision: state continuity | An object's state never goes backwards on screen without a visible reset | For a new request, reset the card from "Approved" to "Submitted" as the face flips |
| vision: on-screen URL | Rebuild with the current kit so the end card reads "company.example"; run `onscreen_url_qa.py` | Check older index files for stale end-card URLs |

---

## Sources

- Netflix Timed Text Style Guide (reading speed / CPS, minimum subtitle duration): https://partnerhelp.netflixstudios.com/hc/en-us/articles/215758617
- BBC Subtitle Guidelines (reading speed, line length): https://bbc.github.io/subtitle-guidelines/
- SMPTE / broadcast title-safe and action-safe area convention: https://en.wikipedia.org/wiki/Safe_area_(television)
- Google Material Design motion system (durations, easing): https://m3.material.io/styles/motion/overview
- GSAP easing documentation: https://gsap.com/docs/v3/Eases/
- WCAG 2.1 contrast minimum (4.5:1 / 3:1): https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html
- The 12 Principles of Animation (Disney animators, as summarized by School of Motion): https://www.schoolofmotion.com/blog/12-principles-of-animation
- EBU R128 loudness standard (-23 LUFS broadcast): https://tech.ebu.ch/docs/r/r128.pdf
- Streaming/social loudness convention (-14 LUFS): https://www.masteringthemix.com/blogs/learn/12881603-mastering-audio-for-soundcloud-itunes-spotify-and-youtube
- Apple Human Interface Guidelines, Motion: https://developer.apple.com/design/human-interface-guidelines/motion
- IBM Carbon Design System, Motion: https://carbondesignsystem.com/guidelines/motion/overview/
- heygen-com/hyperframes (community animation/QA skill repo, referenced for structure, not re-fetched this pass): https://github.com/heygen-com/hyperframes
