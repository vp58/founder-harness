# Video preferences (what the owner picked and rejected)

Read before any creative decision on a video (router, shared layer 1). Add a line whenever they rate a video 4 or 5 or picks one ("What they picked"), or rates it 1 or 2 or rejects one ("What they rejected"). Quote their reason and date it.

## What they picked

- **The what, why, how, where feature videos** (recipe hf-studio-cut). Default structure for YourCompany feature videos unless you choose another format. Written down in `../_contracts/yourco-feature-video-build-brief.md`, "The standard".
- **C++ 3D Styles and Explainer Styles** (candidate recipes `exp-cpp-3d-styles` and `exp-explainer-styles`). Both run locally with GPT-6.3 Astra and zero generation credits. Use `exp-cpp-3d-styles` for single filmic 3D b-roll or hero shots inside videos, and `exp-explainer-styles` for standalone code-drawn narrated explainers. Production defaults stay unchanged until 3 real deliveries averaging 4+ (or 2 head-to-head wins) and the owner's go.
- **Standard phone frame.** The near-black body, 56px corners, 5:48 PM / 12% battery status bar mockup is provided as `phoneFrame()` in `../../../../videos/yourco-studio-shared/kit.js`. Use it as the default smartphone mockup whenever a video shows a phone (or swap in your own device frame); the separate hand-and-photo prop (image to image from a licensed reference) stays a per-project choice for when a held device is wanted instead of a floating screen. Its screen slot holds a `videos/device-screens/render.py` real-app render, never code-drawn boxes.
- **The YourCompany Studio Kit** (recipe hf-studio-cut). Starter studio motion-design template: large kinetic typography (swap in your brand font), custom easing, brand palette backgrounds, grayscale people on brand circles, real YourCompany UI rebuilt in HTML, TTS voiceover (such as ElevenLabs), 60fps. Use as a starting recipe or adapt to your own brand style.
- Aim for maximum motion-design polish as the quality bar for YourCompany videos.




- Exact script fidelity: when the owner supplies a script, use it word for word.
- Native 9:16, full bleed, no bars. Every aspect is a recomposition, not a crop.
- Studio quality first, then batch-produce the rest once one cut is right.
- Follow the YourCompany brand system defined for your company (your brand colors, shapes, and palette backgrounds).
- Dynamic scenes: people, devices, buildings, not just UI.
- If your brand uses an animated character or mascot, keep it upright and on model (using an image-to-image reference from your character bible).
- Use the combined script and storyboard method.

- **YourCompany feature video closing line.** If your company defines an approved standard closing call to action, use it word for word at the end of YourCompany's own feature videos instead of an ad-hoc line. Rule: SKILL.md and script-writing-system.md section 7.
- **Natural spoken sign-offs and looser script rhythm.** Prefer natural, conversational voice sign-offs and slightly imperfect, varied sentence lengths so scripts sound human rather than robotic. Conversational CTA in a person's voice, varied sentence length, facts exact. Rule: script-writing-system.md section 7.
- **Studio Set starter theme** (recipe hf-studio-cut): an example studio theme pairing grayscale people cutouts on brand-colored circles over a flat brand background with large kinetic type. Customize colors, voices, and music to your brand. Reusable starter components: `videos/yourco-studio-shared` (kit.js, ART-DIRECTION.md), the `videos/yourco-hoa-shared` helpers (build.py, hoakit.js, tts.py, render.sh, finalize.sh), the people cutouts in `assets/img/people`, your chosen TTS voice (e.g., via ElevenLabs), your chosen background music bed, and props built in HTML/SVG in the kit style. Keep people cutouts still in this style.
- **Default narrator voice.** Choose your own narrator voice (such as an ElevenLabs voice or a designated speaker for feature videos) and record your selection here with the owner's approval. See voiceover-naturalness-research.md for options to improve voiceover naturalness.
- **Voiceover written for the ear and voiced in one take, for every video** (all brands, all recipes). Write scripts for spoken delivery and generate or record them in one continuous take by default. Rule and reference script: script-writing-system.md section 8. Generator default: `videos/yourco-bakeoff-shared/tts.py` one-take mode.
- **Consistent on-screen website text.** Choose one exact on-screen URL format for your brand (the starter template uses "company.example." without "https://"; update it to your own domain and style) and use it consistently across every end card, CTA, and lower third in YourCompany videos. Spoken voiceover stays natural ("company dot example"); only the on-screen text is exact. Rule lives in `videos/yourco-studio-shared/ART-DIRECTION.md` and is checked by `_contracts/scripts/onscreen_url_qa.py`.
- **"SOC 2" is spoken "sock two."** On-screen text and captions still read "SOC 2" (and "SOC 2 Type II"); only the spoken audio changes to "sock two" ("sock two type two" for the Type II form). Enforced in code, not just prose, by a shared lexicon at `reference/pronunciations.json`, applied by `videos/yourco-bakeoff-shared/tts.py` before every ElevenLabs call (both one-take and legacy per-line modes). Word-level caption timestamps still carry the original on-screen spelling ("SOC", "2"), so nothing downstream (captions, cues) changes; only the audio. Companion entries in the same lexicon: "SOC 1" -> "sock one", and the "company.example" -> "company dot example" rule (update the lexicon with your own domain and brand pronunciations). Any future TTS generator for YourCompany videos must load and apply the same lexicon before its provider call.

## How they want videos made

- **Hand-and-phone prop styles** (available options generated in the video's style from a licensed reference): 1 flat vector like the UI cards, 2 semi-flat with soft shading, 3 studio photo like the people, shown grayscale. Files `videos/yourco-studio-shared/props/hand-phone-style-s1|s2|s3` with masks and `hand-phone-style-fit.json`; pick with `PROP_ID` in the template.
- **Rendering machine.** Render locally on your computer by default. If you configure a separate dedicated render machine, prepare the script, storyboard, voice, and source locally and follow the handoff contract in `_contracts/remote-render-handoff.md`.
- **Custom images of the customers, companies and people a video names.** Generate custom style-matched visuals of named customers, companies, products, and buildings using public references; include portraits for testimonials and varied poses with relevant objects. Company, product and portfolio visuals are generated from real public references in the studio look; a testimonial shows the person (their published headshot from your website if available, then an illustrated portrait from a public photo, never a photoreal likeness, then the company visual), with the exact published quote only; people hold interesting still poses with relevant objects. Public references only, logged in each project's REFERENCES.md. Rule: `videos/yourco-studio-shared/ART-DIRECTION.md` "Customers, companies and testimonials get custom images". Tool: `videos/yourco-studio-shared/imagery/studio_imagery.py`.
- **Real tool icons whenever a tool is named.** Always display the real icon of any third-party tool mentioned in a video. Official icons only, from the shared library `videos/yourco-studio-shared/icons` (logo sourcing waterfall, source log ICONS.md), checked by `_contracts/scripts/tool_icon_qa.py`.
- **Tool walls: make it feel like a LOT of tools.** When highlighting tool sprawl or integrations, display a dense scrolling wall of 20-50 category tools rather than only 2-5. `toolWall()` in kit.js; only tools YourCompany really connects to when the scene claims a connection, any real category tools in pain framing; list logged in CLAIMS.md.

## What they rejected

- **Oversized, cartoon-like app screens and headlines.** Oversized titles and UI fonts make app screens look cartoonish rather than like a natural UI. Avoid making a serious software tool look cartoonish; target a clean, Apple-style design system. Reference: `videos/yourco-studio-shared/UI-SYSTEM.md` (version 2, real product sizes enlarged by one camera scale).
- **Cramped app screens with uniform text sizes.** Cramped layouts and uniform font sizing lack visual hierarchy; aim for a clean, Apple-demo-style UI. Reference: `videos/yourco-studio-shared/UI-SYSTEM.md`.
- **Polishing a cut that misses the mark.** If an overall video cut still does not land after QA fixes, salvage any reusable elements rather than repeating the same approach. Do not keep polishing a low-rated cut on the same path without the owner's direction on what specifically is missing.
- **Subtle motion glitches.** Even when automated gates pass, watch frame by frame for defects such as headlines exiting as sliced half-letters, headlines landing after their scene, wipe blocks sliding in from the edge instead of growing from an object, 1.5 s of near-still phone opener, three of five scenes being product cards, and an end card that assembles piece by piece. Rule: `videos/yourco-studio-shared/ART-DIRECTION.md` "Clean moves, no weirdness"; enforced by the motion strips in `polish_vision.py`.
- **Freehand generated or code-drawn hands and phones, and loose screen placement.** Avoid CSS-drawn or redrawn vector hands and raw stock photos with imprecise screen alignment. Rule: a hand or phone prop is GENERATED FROM a real licensed reference photo, image to image, through the image skill (CC0 or a licence we hold, reference recorded with source and creator). Generate on a flat chroma background with a solid chroma screen, keep the generated bytes untouched, cut out and composite to match the video's visual style (for example, grayscale if your theme uses grayscale cutouts). Our HTML app screen is fitted with exact four-corner detection of the chroma screen and a true perspective warp, rounded corners matched, no gap or overhang, checked on a 3x crop. Never a freehand generated or code-drawn hand, and never an eyeballed screen fit. Style matching: the generated prop matches the video's own art style, with frames from the video passed as style references alongside the grip reference.
- **Puppet-rigged cutout people.** Animating static people cutouts with walks, breathing, nods, head turns, or hops looks uncanny. Rule: keep cutout characters still. Motion comes from the camera, kinetic type and shape transitions, never from animating the characters. A rise-in entrance and a circle pop are fine; walks, nods, bobs and head turns are not. Do not use the deprecated puppet rig (registry `yourco-puppet-rig`).
- **The bare feature builder** (yourco-feature-shared, local Kokoro voice, no studio art direction) produces noticeably lower visual quality than studio-directed cuts. Good scripts do not rescue a weak build.


- Near-identical daily videos.
- Loose rewrites of a supplied script.
- Letterbox, blur-fill or center crop.
- Five rushed variants instead of one good one.
- Free-styled colours and HUD decoration off the brand system.
- Repetitive scenes that only show static UI screens.
- Incoherent narrative and overly dense narration.
- Text leaking out of cards, labels hidden under moving objects, connector lines over the cards they join, objects running off frame (caught by the motion QA gate).
- **Animation breaks where the wrong object moves first**, especially in 15-second cuts (a cursor sliding before its window has appeared, a line drawing before its marker lands, a caption re-animating as a scene opens). Caught by the choreography gate (`_contracts/scripts/choreography_qa.py`, every frame for 20 s or less). Rule: the object comes first, then what belongs to it; a cause moves before its effect.
- Clipped tagline sign-offs in the voice ("Try it free for fourteen days. No credit card.") and scripts where every sentence is the same short length.
- **QA before sharing, every time.** Every generated video must run through automated QA before being posted to Discord (or any other review channel). Pipeline order is fixed: render, run the full six-gate suite (`final_delivery_gate.py`), then post the result immediately, pass or fail. A pass posts final with Drive and Video Lab; a fail posts only when useful with its findings named in the text. Enforced by `video_delivery_gate.py` on every Discord video attachment. Detail: `_contracts/video-lab-catalog.md` "QA runs before Discord too".

## Ratings log

Ratings live on each Video Lab entry (`rating`, `ratedAt`, `ratingNote`). Summaries by recipe go here at the Friday review.
