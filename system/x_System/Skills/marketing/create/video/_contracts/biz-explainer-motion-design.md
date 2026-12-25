# Business Explainer: Motion Design (default renderer)

Decision: motion design is the base renderer for every daily video, because it costs nothing per video, never drifts and runs fully automated.

Recipe: `biz-explainer-motion-design`. This is the base renderer for EVERY Daily Business Explainer video (concepts, books, frameworks). AI image-to-video shots (for example Veo) are an optional add-on layer for a few character moments only, and only when a working, paid-for route exists. Never as the base.

Build motion into individual scene elements. Avoid relying on camera push-ins over still boards, and check generated key poses for visual drift.

## Look

- The documentary motion-design family (PolyMatter, Business Casual, LEMMiNO): live data, documents, diagrams and type that build, break and resolve on the beat of the voice.
- **Brand:** Configure the brand theme for the owner's series and build with `build_motion.py ... --theme brand`. The kit default palette is described below.
- Use the owner's brand guide or website theme and homepage as the reference for typography, colours, corners, labels, captions and logo.

| Role | Colour | Where it comes from on the site |
|---|---|---|
| Ground | ash `#F3F4F6`, white `#FFFFFF` cards and documents | `bg-whitesmoke`, `bg-white` sections |
| Text | ink `#1F2937` | `text-black`, every heading |
| Secondary text | `#374151` (site mid grey), `#5E6C78` in video for contrast, `#7B8A96` light grey | `text-darkgray`, `text-lightgray` |
| Primary accent | green `#16A34A`, hover `#34BD94`; `#1E9C77` for green words on light ground (legibility) | `site-b-btn-primary`, logo mark |
| Secondary accent | purple `#7C3AED` for dates, eyebrows and key nouns | `site-b-btn-purple`, "See best deals" |
| Warm accent | yellow `#FFC46D` | homepage hero |
| Failure | red `#DC4A3F` (not on the site; kept for crashes and warnings) | none |
| Lines | `#E1E6EA` card edges, `#F1F5F9` neutral fills | `site-b-btn-neutral`, borders |


  Use the owner's logo in the configured theme.
  If adapting the bundled `site-b` theme, its files are `videos/biz-daily-shared/motion-kit/themes/site-b.json` (palette tokens and the hex remap for scene files) and `site-b.css`. Manrope is a local file (`themes/fonts/manrope-var.woff2`, gitignored); if missing, download the latin subset from Google Fonts.
- Kit default palette: deep navy ground with a soft radial glow, cream paper, green for growth, red for failure and warnings, amber for dates, labels and key nouns. Inter for type, JetBrains Mono for eyebrows, tickers and dates.
- Use the YourCompany design system if the owner selects it for this series.
- Film grain is allowed only if it does not trip the flicker gate (low opacity, slow seed change, never per-frame tile flicker).

## Kit (`videos/biz-daily-shared/motion-kit/`)

Reusable components, each with enter, act and exit motion:

1. **Kinetic type:** headline, dateline and eyebrow, word by word on voice cues.
2. **Data:** line and bar charts that draw, with a counting value, color shift on a turn, and an impact shake.
3. **Documents:** report stack that builds, cracks, falls and scatters, with dust.
4. **Stamp and seal:** slam with overshoot, screen shake and an ink mark.
5. **Diagrams:** control pairs (two boxes, a rule line, a check), flows and org charts that build node by node, and a checklist that ticks.
6. **Reveal tools:** magnifier, spotlight and highlight ring on a word or figure.
7. **Icons:** money, scales, gavel, padlock, regulator badge, calendar, pen.
8. **Role figures:** flat vector people with hair, clothing and a simple real face, in a clean static pose. **No arm or limb animation.** Gestures move the whole figure (lean, hop, dip) and may nod or turn the head. `limb_motion_qa.py` (in the final delivery gate) fails any tween on an arm, hand or leg. Stick figures, circle-head smileys and blank mannequins fail QA. Prefer objects and role cards when a person adds nothing.
9. **Transitions with intent:** match cuts on a shape, wipes born from an object, and push moves. No generic crossfades between every scene.
10. **Captions:** word-timed pill from `timing.json`.
11. **9:16 mode:** its own native layout that reads `vertical-safe-zones.json`. Never a crop of 16:9.

## Script

**Hybrid by default.** The Map and Build beats are the backbone, and one real case (for SOX, Enron) is the running concrete example: each part opens on what happened in the case, then gives the rule. No section opens on a question, and no opener pattern repeats. A full story spine is opt-in only. Detail: "Default: Hybrid" in `reference/explainer-script-formula.md`.

**Teen reading level.** Grade 6 to 8 words, one idea per scene, sentences mostly under 15 words, one everyday analogy a teenager knows (a lemonade stand, a group project). Jargon only after the plain idea, named once.


Every Daily Business Explainer script follows the **Map and Build** formula in `reference/explainer-script-formula.md` (cold open, question, why you care, myth, map, numbered parts, quick check, payoff, takeaway). It is a teaching structure, not a video sales letter. The map becomes the on-screen chapter rail.

## Richness

- **Three layers in every scene.** (1) A ground layer on screen from the scene's first frame: `dots` (slow dot field), `ghost` (big faint brand-colour watermark icon tied to the scene topic, drifting) and `drift` (small faint shapes floating up). Use the `ground()` helper in `motion_scenes_sox2.py`. (2) A hero object that acts on the voice. (3) Supporting props, labels, figures or icons, at least three per scene.
- **No empty frames.** Ground layers are `keep=True`, so the outgoing and incoming scenes are never blank at a transition. A thinned-out frame (only one small object on the ground for over 1 s) fails review.
- **Real places are generated illustrations.** Every named place or actor in the example (a shop, a school, a supplier, a warehouse, two people trading) is one image from the image skill (`image_provider.py`, 1536x1024, plain white background, no text), shown in a `card` with `art`. Each actor gets its own picture; never one building glyph recoloured for two roles. The scene file lists them in `ART`; files live in `x_System/Attachments/biz-daily-<slug>-art/`, never in git.
- **No empty frames at cuts:** handled in the kit and `build_motion.py` (opening content rides in with the change, root-level rail, end card). See the kit README.
- **Chapter rail.** The parts named in the map beat are pinned top right (`rail`), current part lit green, through every part scene.
- **Distinct people.** Each scene uses different looks and actions for its figures (hair, skin, suit colour, glasses, shrug, point, nod, sign, raise). Never reuse the same bust behind the same desk for different roles in one video.
- **Fill the stage.** In 16:9 use the full stage width (two zones, left and right, or a row of three). In 9:16 stack zones top to bottom down to about y 1215, and keep figures at or above y 1215 so their role chips clear the captions.

## Rules

- **Objects must read as the real thing at frame level.** Every drawn icon is built so its parts stay joined when it moves (the gavel head, bands and handle share one group and swing about the grip). The vision gate enforces this: `polish_vision.py` judges enlarged OBJECT CLOSE-UPS of every drawn object, including mid-move frames (checklist section 5, "Object construction"). The gavel strike angle (`data-strike`) stops the head on the block top, never through it.

- Every scene acts out what the voice says at that moment, cued to words in `timing.json`. No static hold over about 2 s.
- Phone legibility: on-screen text at least 48 px in 16:9 (the legibility gate floor). Key labels (dates, section numbers, stamp text) are never small decoration.
- No text over a busy line or chart. Dim or clear the chart before a title lands.
- Same script system, voice (ElevenLabs) and QA gates as before. Only the renderer changed.
- Music: a different track for every explainer, from `videos/biz-daily-shared/music/pick_music.py`. The early explainers reused one indie bed. That is no longer allowed.
- Cost is $0 per video. Any paid add-on needs the owner to start the spend.

## Pipeline

`videos/biz-daily-shared/build_motion.py <slug> <aspect> <out> <src>` writes one HyperFrames composition per aspect from a per-topic scene file (`motion_scenes_<slug>.py`). Render, QA and ship follow `run.sh` and `ship.py`, the same as the earlier boards cut.

The kit's component list, options and the QA rules it encodes are in `videos/biz-daily-shared/motion-kit/README.md`. Before a full render, seek the composition headless and look at 1 fps contact sheets, then run the source gates (polish, choreography, text_clip, typography, legibility, vertical_layout_lint). Check for touching inner boxes on overlapping report sheets, labels shown too briefly before a fade and bounce drops that look like jumps. Use gradients for decorative inner boxes where appropriate. Exclude empty text containers from visibility checks and invisible vector boxes from text coverage checks.

## Two more looks on the same kit

After asking for higher design quality and reviewing ten storyboards, two were picked to build as full videos: storyboard 8, Photo Collage ("cut-out photos, tape and marker lines, like a news explainer") and storyboard 10, Top-Down Desk ("real objects on a desk shot from above, with the sum on an index card"). These are explicit picks by the owner, so they are allowed even though "cutouts" and "realistic AI art" were rejected earlier for the old boards. They are Experimental until they rate them; motion design stays the default.

- Recipes `biz-explainer-photo-collage` (theme `site-b-collage`) and `biz-explainer-desk-flatlay` (theme `site-b-desk`). Same builder, captions, push changes, end card and gates. Adapt both themes to the owner's colours and fonts.
- One generated image per element, never one flat board per scene. Each picture enters on its own word (slapped on, set down or slid in) and keeps a slow sway, so no scene is a still image with a push-in.
- A day ruler carries across the part scenes and the timeline scene: day marks drop in, and each wait grows as a bar. The sum is then visible on the ruler itself.
- Script: v2 (one delivery of bikes on one timeline), voice project `videos/biz-daily-ccc2`.
- Components, enter modes, art prep and the type rules the gates enforce are in the kit README, "Photo and desk looks".

## Weekly job and the collage pick

If the owner chooses a weekly explainer, an LLM can write the script and build the video using the owner's selected theme, such as Photo Collage (`biz-explainer-photo-collage`, theme `site-b-collage`). Keep `biz-explainer-weekly` off until the owner enables it. When enabled, it runs weekly and follows `biz-explainer-weekly.md`. Topics come from `../reference/biz-explainer-topic-queue.json`. For collage thumbnails, adapt the explainer template in `x_System/Skills/marketing/channels/youtube/thumbnails/site-b/SKILL.md`. The job never uploads to YouTube; publishing needs the owner's approval of the exact package, with nothing uploaded automatically. Top-Down Desk is experimental. Schedule it only with the owner's approval.

## Reference

**Reference:** Build new topics using the owner's chosen script structure and visual style. Follow the owner-approved topic queue, rotating through concepts, books and frameworks. If the kit `stat` counter holds on its start value during seek checks, show day and money numbers as kinetic text that pops in.

Example 10-second Enron opener: stock climbs, report tower cracks, price crashes, SOX stamps in.
