---
name: cinematic-live-action-ad
description: "Photoreal short-film ads that look filmed on a set: shots generated on Higgsfield by default, cut together in ffmpeg, with plain subtitles and a short descriptive close with a call to action, and no brand fonts, headline overlays or motion-graphics kit. Use for every YourProduct video ad, and whenever the owner asks for a cinematic, live-action, movie-realistic, motion-picture or 'filmed on a set' video, or says not to use the explainer templates, style guides, fonts or animation kits."
lane: candidate
engine: higgsfield+ffmpeg
version: 2.2
last_updated: 2026-12-22
---

> **Google AI Ultra.** If the owner has access and the shot is provider-flexible, check direct Flow/Veo before a new paid route or on confirmed Higgsfield shortage or outage. Follow [the independent fallback check](../../_contracts/paid-generation-preflight.md#google-ai-ultra). This is not Veo via Higgsfield. Never switch a pinned model, bypass a pause, or resubmit an unresolved job. For a blocked queue item follow the blocker format there. Preserve all start-frame, continuity and final review requirements.

# Cinematic live-action ad (Higgsfield shots, ffmpeg edit)

The creative brief calls for a cinematic treatment without text overlays, existing brand fonts or animation templates. Cut between photorealistic scenes that look as though they were filmed on a set.

This is the recipe for that. It shares nothing with the HyperFrames kits (`yourco-studio-shared`, `listicle-shared`, `biz-daily-shared`, `product-pm-*-shared`). Example project: `videos/product-swim-cinematic`.

## Why this exists

An explainer template can retain its original visual identity even after extensive restyling. A HyperFrames page animated with GSAP can share an engine, sound effects, narration and layout conventions with other explainers. Changing only colours and words preserves that resemblance. A motion-graphics kit cannot produce a film. This recipe replaces the engine, not the skin.

## Hard rules

1. **Only two kinds of on-screen text: subtitles and the close.**
   - **Subtitles, always on, built to the caption standard.** Every narrator line and every spoken line gets a caption. The standard, checked by `scripts/caption_lint.py` before any render (the edit script calls `lint()` and stops on a failure):
     - **One phrase per caption.** Split each line at its spoken pause (`silencedetect` on the take). One line where it fits, 2 lines at most, 32 characters a line at most, about 3 to 6 words. Break a 2 line caption at the comma or phrase edge, never after "a", "the", "to", "of", "and", "or", "your", "with" or "for".
     - **Timing.** A caption comes on with the first word of its phrase. It stays 1.2 to 6 seconds and reads at 17 characters a second or slower (the BBC and Netflix adult reading speed), so hold a short phrase past the end of speech when needed, but never into the next caption. Leave 2 frames between captions. Fade 0.08 seconds, no other animation.
     - **Type.** Helvetica Neue Bold, 64 px on a 1080 wide frame, white, sentence case with normal punctuation, centred. A 4 px dark outline plus a soft shadow so it reads on glare, light walls and water. No box, no pill, no colour, no word-by-word highlight. The description line at :20 uses the same type at 52 px.
     - **Place.** The source is Meta's own [Ads Guide for Instagram Reels video ads](https://www.facebook.com/business/ads-guide/update/video/instagram-reels), never a third-party guide: "Consider leaving at least 14% of the top, 35% of the bottom, and 6% on each side of your asset free from text, logos, or other important creative elements." On 1080 x 1920 that clear zone is y 269 to 1248 and x 65 to 1015. Our working zone adds a 2 percent buffer: **9:16: every DRAWN pixel of every text layer (captions, description line, end card, outline included) sits inside y 290 to 1210 and x 65 to 1015. Caption blocks are bottom-anchored at y 1200, centred, no line wider than 900 px.** On the end card the captions keep that line and the card content sits above it (content region y 235 to 1005). **4:5 (1080 x 1350): Meta publishes no zone for 4:5 feed and draws nothing over the picture there, so the limit is a 5 percent title-safe margin: drawn pixels inside x 54 to 1026 and y 54 to 1283, caption blocks bottom-anchored at y 1266.** A 4:5 cut is for feed only; Reels and Stories placements get the 9:16. `caption_lint.py` checks the drawn pixels (`ZONE`), and the edit script passes it the alpha box of each layer. Every delivery with new or moved text includes a proof still per aspect: three frames with Meta's zones tinted and a mock interface drawn on top (pattern: the safe-zone proof sheet code, `videos/product-cinematic/QA.md`).
     - **Text is the last step, one aspect at a time.** Every film is built in two stages. Stage 1: a clean, text-free master per aspect (picture, grade and the finished sound mix, no captions, no description line, no end card), kept as a visually lossless intermediate. The 9:16 master is the native full frame of the 9:16 shots and is never framed, scaled or compromised for another aspect. The 4:5 master is cut from the clean picture with a crop chosen per shot. Stage 2: draw that aspect's own captions, description line and end card at that aspect's own positions, burn them onto its clean master, and copy the sound. Never crop, scale or pad a video that already has text on it, never reuse one aspect's text layers on another, and never pick a 9:16 caption position because of where the 4:5 crop falls. A caption or end card change is a stage 2 re-burn only (about 15 seconds); the picture and sound are not touched. Build pattern: `videos/product-swim-cinematic/edit_tv_post.py` (`clean()` then `burn()`, flags `--clean-only` and `--burn-only`).
     - **Words.** Word for word what the voice says. Never over a face, the phone message or other text.
     - Check font weight, outline, line width, reading speed and minimum caption duration independently. Measure the rendered outline against the platform's own safe zone and preserve the buffer for every text layer. Build pattern: `videos/product-swim-cinematic/edit_tv_post.py` (positions first set in `edit_tv_safezone.py`).
   - **Descriptive close, last 10 seconds.** From about :20, one plain line that says what the product is and who it is for ("YourProduct is an AI teammate for property managers."). From about :25, over a slightly dimmed picture: the product name, two or three lines that say what it does in plain words (the work shown in the film, nothing more), and one call to action line ("Try YourProduct at product.example"). Same font and white, cuts and soft fades only.
   - **Example of a legacy brand end card.** The close from :25 on YourProduct films is a near-solid navy card (1, 17, 30 at 93%) over the last shots: "YourProduct" in Avenir Next Heavy, a short sky blue rule, two lines that say what YourProduct is, one sky blue line ("Text them or email them. They do the work."), and one yellow button ("Get started at product.example"). The close subtitles sit under the button. This card and its one button are the only exception to the no pill, no card rule; the description line at :20 and every subtitle stay plain white. Build: `videos/product-swim-cinematic/edit_tv_endcard.py`. A new design is shown to the owner as stills first, 10 variations, before any render. Rule 30 supersedes this example for ads.
   - **Mobile safe.** 9:16: all text between y 290 and y 1210 of 1920 and between x 65 and x 1015 (the Place rule above). 4:5: 54 px clear of every edge. Text never covers a face, the phone message or another text block. Check both aspects on a frame sheet.
   - **Everything else stays banned.** No headlines, hooks, lower thirds, logos, stamps, kinetic type, caption pills, full-frame UI mockups drawn in code, wipes or animated transitions. A code-drawn screen is allowed only keyed onto a real device in the shot: a phone held in a hand (rule 16), or a laptop, monitor, tablet, watch or car screen in a real set (video skill, "YourProduct ads: product surface menu").
   - **Apply the owner's brand rules to this text too.** Use only verified claims about availability, approvals and payment requirements.
   - **YourProduct is "they" and "them", never "it".** This covers the script, the narration, the phone message, subtitles and the close. "You can text YourProduct, or email them." "They email your vendors." Where a pronoun adds nothing, repeat the name ("Try YourProduct at product.example"). Search every script and text list for "it" and "its" before the voice is recorded, because a wrong pronoun in the narration costs a re-voice. Canon: `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md`, Pronouns.
2. **No kit, no template.** Do not import, copy or adapt any HyperFrames, Remotion or GSAP kit, any brand font, any brand colour system or any explainer layout. Do not open one "for reference".
3. **Every picture is a generated film shot.** Start frame still first, then image-to-video. A still with a slow zoom is a fallback for one shot at most, and the delivery note says so.
4. **Cuts only.** Hard cuts between shots. A fade to black is allowed at the very end. No dissolves unless the story needs a time jump.
5. **Story carried by picture, sound and voice (the subtitles and the close support it, they do not replace it).** Diegetic sound from the shot, a sparse narrator or real dialogue, and score. If the film does not make sense with the narrator muted for the first 5 seconds, rewrite the shots.
6. **A phone showing a text from YourProduct carries YourProduct's branding.** The thread shows the real YourProduct avatar as a large contact photo (pass `https://product.example/brand/product-avatar.png` as the image reference, imported with `media_import_url`), the name "YourProduct" under it, and a small copy of the avatar beside the message. Never a bare name on a grey thread. Tell the video model to keep the message field empty to prevent garbled text.
7. **Text inside the scene is allowed when a camera could have filmed it.** A phone screen, a note on a fridge, a van door. Render the words in the start frame still (GPT Image holds exact text), keep the video prompt nearly static for that shot, then read the result frame by frame.
8. **Brand rules still apply to what is said and shown.** Use the approved messaging hierarchy, check launch and payment claims, limit recurring visual jokes and verify every mechanism shown (check the Claim check in `Efforts/YourProduct/Marketing/YourProduct Ad Idea Bank.md`). No real person's likeness, no real company names on vans or uniforms.
9. **Fable writes or reviews every script.** The shot list is written on Fable 5.2, or Fable reviews it and its notes are posted with the script.
10. **Paid generation preflight applies.** Price every model with `get_cost: true` (free), write `PAID-PREFLIGHT.md`, stay inside plan credits. Never top up, upgrade or fund the API balance. Use plan credits only when the owner's request authorizes them. Anything beyond plan credits requires separate approval.
11. **One owner per video, never parallel cuts.** One worker owns one film and posts one cut per round of feedback. Before any render, read `OWNER.md` in the project folder. If another worker owns it, do not render or post a cut: write your change (new line, new take, new subtitle) into the owner's handoff note and let the owner ship one merged cut. Never start or leave running a second batch in another style while a film is in review, and stop any older-style job the moment the owner rules that style out. Check for pending batches before delivery to prevent duplicate or superseded cuts from reaching the reviewer.
12. **In a disaster scene, people react with real distress, never enjoyment.** The premise can stay absurd and funny (a tenant swimming through a flooded living room), but everyone caught in the problem is upset: shocked, panicked, frustrated or exasperated. Never smiling, playing, waving, giving a thumbs up or an OK sign, toasting, relaxing or calmly carrying on, and no props that turn the disaster into fun (snorkel, goggles, pool noodle, fins, swim cap). The comedy comes from the size of the disaster, not from anyone enjoying it. Happy faces belong only in the AFTER half, once the problem is fixed. Write the reaction into both prompts for every disaster shot: in the still ("wide eyes, open mouth, brows pinched, never smiling, never calm") and in the video performance note ("panicked, distressed. Never smiles, never relaxes."). At the still check and again at the clip check, read every face in every disaster shot frame by frame and regenerate any shot where a person looks pleased or at ease. A hidden Easter egg (the puppy float) is a prop in the background, not a person, and stays. Check alternate openings as carefully as the main film for relaxed behaviour that undermines the disaster.
13. **The film never ends on the last word: at least 1 second of tail.** After the narrator's final word, the picture and the end card hold for 1 to 1.5 seconds. The last caption stays about a second past the word, the music and room tone ring out under a short fade, and the fade to black starts only inside that tail. Never clip the voice, and never speed a take up just to fit a fixed length: make the film longer instead (a :30 may run 31 seconds). Before every render, measure where speech ends (`silencedetect` on the last take plus its start time) and assert that the total length is at least 1 second more. A fade that starts too soon can make the final word sound clipped. Fix pattern: `TAIL` in `videos/product-swim-glance/edit.py`.
14. **A message thread reads top to bottom in the order it happened.** On any screen that shows a conversation, the first message sent is at the top and each reply sits under the message it answers. Write the order into the still prompt ("FIRST message, at the top ... SECOND message, directly below") and check it on the still before animating.
15. **Animate the frame the owner picked, and rest a phone the way people do.** When the owner picks a concept frame, that exact image is the start frame of the shot: never regenerate a new still "for the film" with a different layout. A phone in a scene lies flat on the table or sits in a hand, never standing upright against a lamp or a mug. When the frame's message sits where the caption line falls, do not reframe their image: give the shot a beat with no narration so no caption shares it, and measure the real cut times with scene detect (cuts land 0.1 to 0.2 s after their nominal times). If Kling adds screen furniture (lock screen buttons, status bar text) on a locked-off shot, hold the screen on the clip's first frame through a feathered mask instead of paying for retakes. Pattern: `glance3c` in `videos/product-swim-glance/SHOTLIST.md`, Round 2. Verify the approved composition and natural phone position before producing variations.
16. **When a phone shows a text or email, it sits in a hand, never a bare black screen. The phone is one surface, not the default: pick surfaces from the product surface menu in the video skill. Emails can sit on a laptop or monitor in the set, Slack and Teams on a work screen, and the result can carry the message with no screen at all.** Every shot that shows a text thread or an email shows a real phone: a hand holding it close to the camera, fingers over the edges, the place blurred behind it, the bubbles popping in one by one. A full-frame Messages or Mail screen with nothing around it is banned in every YourProduct ad and every other video. Cheapest exact-text path: one GPT Image 2.6 still per place of a hand holding a phone with a flat chroma green screen (match the actor's sleeve and the set), then key the code-drawn screen onto it with `videos/shared-video-tools/phone_comp.py` (screen 760 px wide, top at y 170, push-in and handheld drift, messages kept above the caption line). The other path is rule 7: words in the start frame still, then a near-static clip. Check it on the frame sheet: no frame may show a screen without the phone and hand. **The hand matches the main character.** Generate each film's plate with the main character's start still as an image reference, ask for the same skin tone and sleeve, and use that one plate for every screen in the film; never reuse another film's plate. Compare each hand and sleeve with the lead's reference still before compositing. A request for code-drawn screens still requires a physical device in the scene.
17. **Reuse only the hooks the owner called good; silence is not approval.** When the owner rates or praises some hooks in a set and says nothing about others, the unmentioned ones are rejected, not open. Maintain an explicit list of approved opening clips. An idea supplied by the owner still requires approval of the resulting footage. Before reusing any kept clip, check it against the project's current hook approval record. A request for more videos in the same style does not reopen rejected footage.
18. **"More hooks" means new opening visuals from their ideas, never re-cuts of a kept clip.** When the owner asks for more or new hooks, first build one new opening visual per idea they have already given in the thread (re-read the thread for them), then add our own. A re-cut of an approved clip with a new line, or a new voice line over the same footage, does not count as a new hook. Before posting, list each hook, map it to their idea, and confirm no two hooks share an opening visual. When Higgsfield credits are short, the no-spend path is stills on the default image chain (Azure gpt-image-2, the hero's frame as the reference) with code motion, shake and sound effects (`videos/product-door-hooks/hooks.py`), cut onto a body explicitly approved for reuse. Treat every requested opening idea as a separate visual concept. **Real motion is the default:** hooks are Kling 3.0 pro image-to-video on Higgsfield (4 s clips, sound off, 9:16, cost checked during preflight), start frames from the image chain, cut and timed by `videos/product-door-hooks/hooks_motion.py` so impacts land after the voice line. Before posting, run a frame-difference check with the global camera move removed: code-moved stills scored about 1, real Kling clips 2.5 to 5. Use approved motion clips as references.

19. **A new ad is a completely new ad: new hook AND new body.** When the owner asks for new ads, more ads or more videos, each one gets its own script, scenario, story arc, YourProduct job (rent follow-ups, turnovers, leasing, owner reports and so on), live footage and ending. Never put a new hook on a body from an earlier ad, never reuse a body line, number or payoff across new ads, and never treat "A/B test one hook on a fixed body" as the default. The only exceptions: a body the owner praised by name AND asked to keep, the hook line itself, and the brand line "Meet YourProduct, your AI teammate for property management." Before delivery, run `videos/shared-video-tools/novelty_check.py <project> [...]` on every new project in the set; it fails on any body line shared with an earlier YourProduct film or with a sibling in the set, and on the old body beats (140 or 147 doors, "I can do eight", "text YourProduct one line"). Check the underlying scenario and payoff for repetition even when the opening footage differs.

20. **Rotate natural human voices; never an AI-sounding or announcer read.** Every film in a set gets its own narrator, and no narrator repeats from the previous set. Pick from the real-person voices in the ElevenLabs voice library (category professional, use case conversational or social media), avoiding voices that sound like text to speech. With the owner's approval, add the voice to the account with `POST /v1/voices/add/<public_owner_id>/<voice_id>` (check the current account limit), and name the voice and model in `vo.json` (`voice`, `voice_name`, `model`; `audio.py` reads them). Prefer `eleven_v3` for the read; `eleven_multilingual_v2` at stability 0.4 for a voice that reads flatter there. Audition before the cut: one short read per candidate, then the blind listener test in `videos/shared-video-tools/voice_audition.py` (an audio model scores each read 1 to 10 for sounding like a real person and 1 to 10 for announcer polish, three passes; the listener is noisy, so use it to drop the worst, not to rank the best). Keep voices that score 8 or more for human and prefer the lower announcer score. Match the voice to the role: a first-person line gets a voice of the hero's age and gender. Log each film's voice in the "Voice ledger" below and in `QA.md`. Compare library and stock voices in the same blind audition and record the selected voices.

22. **Audience retention rules: the hook is a promise the film keeps.** Keep the source notes with the project's retention guidelines. Every YourProduct ad is written and cut to these seven rules, and `QA.md` records a line for each:
    1. **The hook is the promise.** Whatever the first frame shows (a door on a beach, a line of doors) is the critical component: the body is about it and the last live shot pays it off. Never open on one picture and then switch films.
    2. **Extreme beats mild.** The hook line takes the strongest true framing ("Forty doors. Thirty-nine slammed.", not "inspections are hard to schedule").
    3. **Win the first 2 seconds.** The first frame is the brightest and most striking of the film: daylight, vivid colour, the oddest picture, action already under way. No dim rooms, no slow build.
    4. **Show, don't tell.** YourProduct's work plays on the phone and in the world. The narrator never reads out a message that is on screen. Voice budget drops to about 30 words for a :30.
    5. **Stakes climb, with one jolt.** Three steps up before the turn, and the third (around seconds 6 to 10) is a spectacle bigger than the hook: the wow shot a stock-footage ad cannot do.
    6. **The brand is the story.** YourProduct is the thing that resolves the opening picture (the doors shut, the dominoes stop). YourProduct is never a bolt-on after the story ends.
    7. **End abruptly.** Cut from the payoff shot straight to the end card with the brand line. No wind-down line, no second call to action in the voice (the card carries it). Rule 13 still holds: at least 1 second after the last word.
    Review each opening against the same retention criteria. Example generation pattern: use `generate_image` with and without image references, then run Kling in batches of 7 within the approved budget.

23. **A door hook shows a literal door, and the door is the subject of the first frame.** When the owner asks for door hooks, every hook opens on a real hinged door that a viewer names as "a door" in the first second: a front door, an office door, a lobby door, a unit door. The door itself is the odd thing in the picture (doors nested inside doors, a doorway packed with snow, a door overgrown with ivy, a door propped open by a refrigerator, two doors facing each other across a trench). A door-like opening does not count: no garage roll-up doors, elevator doors, gates, shutters, car doors, cabinet doors or windows as the hook. A door that only opens to reveal the real gag (cars, furniture, a crowd) does not count either: the gag has to be about the door. Check before paying for clips: look at each film's first still and ask "is the door the first thing a stranger would name, and is the joke about the door?" Regenerate the still if the door is hidden, edge-on or behind a prop (for example, turn the door toward the camera if a refrigerator obscures it). The door stays in frame through the three climbing shots where the story allows, and rule 22.1 still holds: the last live shot pays the same door off. Garage and elevator doors fail the hinged-door requirement. Example concepts include nested doors, a snow-filled doorway and two facing doors.
24. **The voice never chops at an edit, and every cut is smooth.** Avoid cutting narration in `align.py` and `audio.py` at the transcriber's last-word end plus a fixed tail. Whisper word ends run early and the pauses between lines are only about 0.2 s, so a fixed tail can capture and truncate the first syllable of the next line. Fading location sound to zero at each cut can also leave distracting silence under phone screens. Required on every film built on `videos/shared-video-tools/film.py`:
    1. **Cut narration in the real pauses.** After `audio.py vo` or `align.py`, run `python3 videos/shared-video-tools/vo_snap.py <project>`. It finds the silences in the one-take narration, cuts each line boundary at the middle of the nearest real pause, fades only inside the pause, records a `lead` per line so speech lands on the planned time, and fails unless every line wav starts and ends in silence (first and last 40 ms under -38 dBFS). No API call, no credits. A part-line slice (`w=`) cuts in the gap between words, never inside one.
    2. **Dissolve every shot change.** `film.py` now joins every shot with a 0.3 s dissolve (`xfade` in the SPEC to change it) and an equal-power crossfade on the location sound. Each shot keeps its planned start time, so captions and narration stay in sync. Under a phone screen the previous shot's sound carries on quietly instead of silence. The end card still lands abruptly per rule 22.7.
    3. **Read the sound at every cut before delivery.** Run `python3 videos/shared-video-tools/cut_audio_check.py <project> <master.mp4> --png <waveform.png>`. It measures 20 ms loudness across every cut, fails on a dip below both sides that is not a gap in the music itself, and reruns the line-edge check. Look at the waveform image. A dip that remains is acceptable only after you confirm the narration finished before the cut (log it in `QA.md`).
    4. **A voice take that ends inside its own last word** (the generator clipped it) is flagged by `vo_snap.py` and goes on the re-voice list. Never ship it unflagged.
    Apply these repairs to existing clips before considering new generation.
25. **Every scene happens where the persona really works.** Before scripting or reusing any shot, name the persona's real workplace and check every scene against it: the hook, the big cat (or chaos) shot, the phone hand, the outcome and the ending. An agency project manager lives in an agency office or studio: desks with laptops and Slack, a glass meeting room, a client video call, a creative review at a wall of printed comps, a timeline or project board, a team of creatives. A shoot or event belongs only when the persona's job truly takes them there, and they appear in their own role (headset, clipboard, laptop), never doing another trade's labour. Never put the persona in a warehouse, packing line, mailroom, front lawn with tools, or any trade's workplace, and never let them do manual work that belongs to someone else (taping boxes, painting, carrying gear). Reusing paid footage is allowed only when the scene passes this check; a new voice line or caption over a mismatched picture does not fix it. At the frame review, ask a cold reader "where is this person and what is their job?" for every shot and redo any shot whose answer does not match the persona. When changing the target role, review every reused setting and replace footage that suggests a different occupation.
26. **Property management hooks: the door hooks are the benchmark, keep the new varied middles.** For property management ads, the door hook sets (`videos/product-d5-*`, `videos/product-g5-*`, rules 22 and 23) are the bar every new hook is judged against: a literal, absurd, physical picture of the "doors" problem in the first frame, about the door itself, paid off by the last live shot. Compare quieter openings such as rankings or question-led introductions against the physical visual hook. Vary the middle sections (voice-over diary, checklist fills itself, tier board, outcome first then rewind, split screen) and the surface menu, and put them behind door-style hooks. A door hook may sit on any YourProduct job, but the middle must still pay the same door off. Before delivery, line each new hook up against one door hook film and ask "does this stop the scroll as hard?" Replace any that loses. New ads are made from first principles, never by rebuilding earlier films. When feedback says a set fell short, leave that set as it is and make a fresh set: start from the prospect's most painful problem, write new concepts, new door hooks and new pictures, and carry forward only the lessons (the door hook bar, the varied middles, the surface menu, rule 27), never the old scripts, footage or edits.
27. **Screens on small devices must be legible, never warped.** A smartwatch, car screen or tablet face is a glance surface, so its content is a code-drawn overlay tracked or keyed onto a clean blank device face, never text or UI the video model draws. Keep a watch face to one line of 3 to 4 large words plus the YourProduct icon. Before delivery, step through every frame of each small-screen shot and reject any warped letters, smeared UI, broken bezel or a face that drifts off the device.
28. **No paper checklists, clipboards or printed lists, ever.** YourProduct is software, and paper makes them look low tech. No paper checklist, clipboard, printed list, printed schedule or paper form in any shot: not in the hook, not as a prop, not as YourProduct's output, not taped to a door, not as the "old way". Their work shows on real software (email, text, Slack, Teams, a shared sheet or the property management software on a device in the scene) or as the real-world result. Every still and clip prompt carries "no clipboards, no paper lists or forms anywhere in frame". `film_qa.py` runs the `no_paper` gate (`meta-ads/scripts/ad_grader.py paper`, two-sample vision judge, a hit or a judge error fails) and the creative grade caps any hit at F. A paper shot gets regenerated before anything posts.
29. **Device screens are the real app at real size, filmed like an object.** Watch for three common compositing errors: (a) the screens were drawn box by box in code, an invented layout with no real app chrome, so the laptop read like a slide; (b) type was 2 to 4 times real app size (70 px on a 790 px phone screen), so the phone looked like a toy; (c) the screen was pasted flat and pin sharp onto a soft upscaled plate, with no screen light, no glass and a bounding-box fit instead of the true corners. Study filmed device references and move the camera closer to improve legibility while preserving app typography. The fix, for every YourProduct ad and every other video that shows a phone or laptop screen:
    1. **Render the screen from the real-app templates** in `videos/device-screens/` (`render.py` with `ui.html`): iOS Messages at 393x852 pt rendered at 3x, Gmail at true size (browser zoom through `viewport` is allowed), the real YourProduct avatar from product.example. Type stays at the app's own size. Add Slack or Teams templates to `ui.html` the same way when a film needs them.
    2. **Composite with `videos/device-screens/comp.py`**, never `device_comp.py --rect` or a hand-drawn PIL screen. It fits the true screen corners from line fits, warps at 2x for clean edges, keeps fingers and rounded corners on top through the soft key, makes the screen emissive (glow on the hand, faint glass reflection), matches the plate's softness and grain, and gets legibility from an eased push-in (`--push 1.0:1.12 --focus x,y` on a phone, about 1.75 on a laptop). It refuses any screen without the `render.py` receipt.
    3. **Frame it like the best ads.** A phone in a hand close to the lens with the room soft behind it; a laptop over the shoulder or pushed in until the open message fills the frame. A straight-on laptop small in the middle of an empty desk is a reject. Order device plates at 2k, angled, with the screen at least two thirds of the frame width: upscaled 752 px plates can remain visibly soft.
    4. **Check before delivery:** step through every screen shot at full size. Reject any text bigger than the real app, any invented app chrome, any green fringe, any screen sharper or brighter than its room. Keep before-and-after proof frames with the review notes.
    5. **It is the only path, for every video type.** Ads, explainers, Slack and Teams feature videos, launch style films, HyperFrames and Remotion builds, 9:16, 4:5 and 16:9 all show a phone or laptop screen this way. A motion-graphics video with no filmed device uses the same `ui.html` render as a flat real-app card (the Notion and Airtable pattern on the research page), never an invented UI. Do not use `device_comp.py`, hand-drawn PIL screens or `phoneFrame()` filled with code-drawn boxes for new work.
    6. **Readable at phone size through the camera.** The type stays at app size on the device; the push-in ends tight enough that the message the viewer must read is at least 64 px tall on the 1080 wide frame, about `--push 1.0:2.0` on a phone message.
    7. **Use the avatar specified in the owner's brand rules for each video type.** If the brand uses a paw tile, select it with `render.py --avatar paw`.
    8. **Sharper device plates.** Device plates are ordered at 2k or larger, angled (three quarter view, not straight on), screen at least two thirds of the frame width, flat chroma green screen, with the hand matching the lead. Upscaled 752 px plates are a reject.
    10. **Slack, Teams and lock screen templates.** `ui.html` now has `kind: slack` (desktop, Aubergine theme, Lato, 15px/22px messages, 36px rounded-square avatars, APP badge, reactions), `kind: teams` (new Teams light, channel Posts, Segoe metrics via the Selawik font in `~/VideoWork/fonts`, replies inside the post card, Adaptive Card facts for YourProduct) and `kind: lock` (iOS lock screen notifications). People get real face crops from the film's own cast stills, never generic letters, except where Teams or Slack really show initials. App zoom is set with `viewport` (the user's own zoom), never with bigger fonts. `comp.py --filmed` adds the filmed-LCD look on laptop plates (lifted blacks, room tint, glare band, falloff).
    11. **A failed device check never ships.** No cut whose `device_screens` gate failed may be posted, uploaded as a deliverable or catalogued. `add_video_lab_entry.py` refuses it with no override. Verify the device check again when changing a closing screen or reusing an earlier cut. Straight-on, upscaled 752 px laptop plates fail the judge even with real-app screens (check laptop shots independently for depth, brightness and legibility), so a laptop shot needs a new angled 2k plate (point 8) before it can pass.
    9. **Automatic check.** `film_qa.py` and `final_delivery_gate.py` run `device_screen_qa.py`: a two-sample vision judge that fails any frame with a hand-drawn or invented screen, type bigger than the real app, a flat paste with no screen light, a green fringe or a screen the viewer cannot read. A judge error fails. `ad_grader.py creative` caps a film with device screen faults the same way it caps broken frames.
30. **Ad closing screens are built to get the click.** What is at stake: the last two to three seconds are where a viewer who stayed decides to tap. A logo card spends them on recognition we do not need. Scope: the closing screen of a paid or test ad (Meta, any platform). It does not change brand rules for the website, launch films or evergreen videos.
    1. **Judge a closer only by whether it earns the tap.** Brand consistency is not a goal: no required logo, colour, font, mascot or navy card. Brand appears only when it helps the click (the name next to the offer, the web address).
    2. **Every closer carries:** one specific reason to act now (a real offer, a concrete outcome, proof on the product, or removed friction), one clear action whose words match the Meta button picked at upload ("Sign up", "Get started", "Learn more"), at least 52 px text that reads at phone size, high contrast, and every word inside the Reels safe zone (14% top, 35% bottom, 6% sides). The picture may run full bleed.
    3. **Evidence behind it (read the sources, do not quote numbers as our results):** Meta and Toluna on Reels ads (a shown or spoken call to action 1.9x, product shown more than once 2.7x, benefits named 5.3x as likely to rank top for purchase intent, brand on screen for under a quarter of the ad did better), Google's ABCDs (be specific about the action, show and say it), Meta's safe zones. The 62 real closers on the research page are mostly brand and TV spots, so they are a pattern library, not proof of clicks. Research and sources: https://pages.example/your-page/#click-closers.
    4. **The ten click-first templates:** `videos/device-screens/closers_click.html`, rendered by `render_closers.py` (default template): 1 lead with the real offer, 2 point at the real button, 3 proof on the phone, 4 the outcome then the ask, 5 before and after, 6 three steps, 7 every doubt answered, 8 pick your first job, 9 deadline offer (needs the owner's yes), 10 YourProduct beside the button. Rotate them as test variables across ads; cost per proven signup picks the winner (meta-ads skill), not taste.
    7. **Default closer: closer 2, "point at the real button".** Every new ad ends on it unless a test names another closer. It is animated, not a still: `videos/device-screens/closer_anim.py` (scrim, headline rises, sub, button pops, arrow bobs down) and `closer_burn.py` (stage 2 only on a film.py kit project: reuses the clean master, redraws captions and description, blurs the last shot under the closer, writes `-c2` files beside the originals). Placement: in every Meta placement the real button sits BELOW the words (Reels and Stories: in the bottom band Meta keeps clear; 4:5 feed: in the strip under the video), so the arrow points straight down, centred, from the bottom of the safe zone (9:16 words inside y 290 to 1040, above the caption band; 4:5 inside 54 px margins and above the captions). The button words match the Meta button picked at upload (default "Sign Up"). Closers 1 and 3 to 10 stay available as test alternates.
    5. **Verify every claim:** check the product's official website that day (e.g., current credit offer, pricing model, signup time, and verified compliance certifications). Never invent an offer, price, discount, deadline, number, customer, rating or trial. Show a proposed offer only as a labelled option. Never ship it without the owner's approval and verification that the offer is available. Follow the owner's brand rules for headlines, product language, character design and competitor mentions. Verify the web address and follow Meta's ad rules for Meta placements.
    6. **Grading.** `ad_grader.py` scores `payoff_cta` on these terms, and `ad_grader.py closer --video` judges the last three seconds alone.

## Voice ledger (rotate: do not reuse a voice from the last two sets)

| Set | Film | Voice | Voice id | Model |
|---|---|---|---|---|
| YYYY-MM-DD | Example film | Example Voice | <voice_id> | v3 |




















































































































ElevenLabs fallback note: If the subscription allowance runs out, use approved Higgsfield plan credits for preset voices and music after checking current costs. Higgsfield returns no word timings; `~/VideoWork/scratch/product-batch/hf_audio.py` cuts each line and estimates them from pauses. Track any library voices added to the account before switching to a fallback so they can be reused next set. `film.py` now takes an optional `bottom={"9x16": y, "4x5": y}` on a `vo` entry, for a shot where the default caption line would cover in-scene text (first use: the sandwich board in "Remember me").

Check for unused voices in the account and add new library voices only with the owner's approval. The blind listener test in `voice_audition.py` calls the pay-per-use OpenAI API, which requires separate approval. Without approval, select voices using the library's conversational descriptions and document the skipped test. On `eleven_v3`, a closing line of three short sentences reads slow (about 5 seconds); keep the payoff line to two. A text bubble on the xl phone screen holds about 72 characters in three lines; a longer text pushes its first line off the top of the screen, so check a still of every `t1` screen.

ElevenLabs quota: an ElevenLabs monthly character quota can run out when multiple batches run at once, and `audio.py` then fails with `quota_exceeded`. The subscription-safe fallback is Higgsfield plan credits: `generate_audio` with `elevenlabs_v4` (one dialogue turn per line, a preset voice from `list_voices`, about 1 credit) and `elevenlabs_music_v2_5` (33 s, 4.8 credits), then local whisper.cpp for the word timings (`~/whmodels/ggml-base.en.bin`, pattern: `align.py` in `~/VideoWork/scratch/product-batch/`). Preset voices are not real-person library voices, so say so in the delivery note. Check the quota before a multi-bucket run (`GET /v1/user/subscription`).

Full Higgsfield fallback batch (`videos/product-batch-1` to `product-batch-5`): all five films used the Higgsfield fallback from the start (one `elevenlabs_v4` job per film with four dialogue turns, one `elevenlabs_music_v2_5` cue, whisper.cpp timings via `align.py`). Record the total credits for clips, stills, audio and retakes. Two lessons: GPT Image 2.6 can return a hand plate with a see-through screen area (RGBA); fill it with flat green in code before keying, no new still needed. And a payoff line of two sentences runs 4 to 4.8 seconds on these preset voices, so give the payoff clip 4.6 seconds and start the brand line at 26.0.

**Lean credit recipe (fallback).** Use it only when the available Higgsfield balance cannot cover the current estimate for the normal recipe and the owner approves the fallback. Estimate the cost per film before committing to the batch. Say in the delivery post which shots are real motion and which are animated stills. The recipe:
- **Quote first, then one test clip.** Use `estimate_video_cost`, `estimate_image_cost` and `estimate_audio_cost` to compare current quotes for these settings: `minimax_hailuo` variant `minimax-2.3-fast`, 6 s, resolution `768`, image-to-video (the clip follows the start frame's 9:16 shape, 768 x 1372, silent). `grok_video_v15_lite`, 4 s, 720p (has sound, 704 x 1280). GPT Image 2.6 `quality: low`, `resolution: 1k` (752 x 1344). `elevenlabs_v4_turbo`, one film's five lines as five dialogue turns with one preset voice. Obtain the owner's approval for spending before generating. Make ONE test clip, read its frames, then batch within the approved scope.
- **Real motion on two shots a film:** the hook (using the start frame reviewed by the owner) and the jolt. Hailuo 2.3 fast holds faces and real cat motion well, but the lead often drifts into a smile after about 3 seconds even when told not to. Read the face at 4 frames a second and use only the frustrated part, slowed to 70 percent (`rate=0.7`), instead of paying for a retake.
- **Everything else is one still.** One GPT Image still per film (the hook framing with the job done), animated in the edit with two different moves: a pan across the result, then an eased push toward the last cat that keeps drifting under the end card. Pattern: `still_move()` in `~/VideoWork/scratch/product-lean/build/prep.py` (4x upscale, `zoompan`, light sharpen and grain). Drop the script's middle step-up shot. Put the Easter egg in the payoff still.
- **Silent clips need room sound.** Hailuo returns no audio and `film.py` expects it. Mux a looped room sound onto each clip first (`amb()` and `mux()` in `prep.py`); the set used the sound of our own first Herding cats clips. A Grok clip carries a second embedded picture stream: map `0:v:0`.
- **Music is reused, never generated** (a cue is 4.8 credits). Take a bed from an earlier YourProduct build (`~/VideoWork/scratch/product-*/audio/cue.mp3`), a different one per film, and trim its head so its turn lands on the film's turn. Name the source film in `vo.json` and `QA.md`.
- **Handle safety refusals explicitly.** Review the refusal and revise the shot to comply with the applicable rules. Check the billing record for refunds.
- **Word timings.** Cut the take with `align.py` and `vo_snap.py`, then run `retime.py` (same build folder): it transcribes each cut line alone, confirms it holds exactly its own words, and rewrites the word timings. The whole-take alignment misplaces words when whisper hears "12" for "twelve" or "AIT mate" for "AI teammate".
- **Shell access to Higgsfield from a profile with no MCP:** `~/VideoWork/scratch/product-lean/build/hf.py` speaks MCP over stdio to `x_System/Scripts/mcp-stdio-server.sh higgsfield` and keeps one session open for many calls. Upload a local start frame with `media_upload`, `PUT` the bytes with the header `If-None-Match: *`, then `media_confirm` (`up.py`). `job_status` takes `jobId`.
- **What it gives up:** hard rule 3 (the still shots), the third climbing step of rule 22.5, real-person voices (rule 20) and new music. Record each in `QA.md`.

**Recast recipe.** When a reviewer asks for a new role or wording on films they have just seen and the plan balance cannot pay for motion, recast the footage instead of holding the set: new first-person script, new phone screens, new voice and new music over the same clips, with a fresh estimate for any new generation.
- **Say the role in the character's own voice in line 1** ("I'm a project manager at a creative agency.") and put the idiom in line 2. Make the role clear from the caption alone with the sound off.
- **Check every reused still for the old role.** Replace any ending that signals the previous role, using the hook frame as a reference.
- **Place narration from its own timings.** `build_edits.py` reads each film's word timings and sets the turn at `max(hook + 3.6, end of line 2 + 0.3)`, so a slow eleven_v3 read (line 2 ran 3.3 to 5.6 s) never spills onto the phone.
- **Some library voices carry room tone at about -32 dB,** and `vo_snap.py` (which looks for pauses under -40 dB) then finds none. Clean the take first with `afftdn=nr=18:nf=-34:tn=1,agate=threshold=0.02:ratio=3:attack=5:release=120:range=0.25`, keep the raw take, and say so in `QA.md` (Annika and Lia in this set).
- **Transcribe each cut line alone and read it.** Local whisper heard "hurting cats" on five of six takes of one voice, and one take swallowed "YourProduct". `retake.py` re-records until the transcription holds the key words.
- **ElevenLabs Music: do not ask for "a full second of silence".** Two of five cues came back with a 13 second silent hole. Ask for a hit ("ending on one sharp cymbal choke, then ...") and profile each cue's loudness in half-second steps before the cut. A staccato cue under a slow read can trip `cut_audio_check.py` at a cut that lands in a speech pause; raise `music_vol` (0.55 to 0.75) and move the cut off the pause.
- **A first text of three lines pushes itself off the top of the phone** once YourProduct's two replies land. Keep the first bubble to two lines (about 45 characters) and YourProduct's first reply to one.

**Agency settings recipe.**
- **Audit first, shot by shot.** Write "Where is the character and what is their job?" for every shot of the old set before building (`AUDIT.md`), and keep whatever passes.
- **No-spend stills.** Four stills a film on the default image chain with `IMAGE_PROVIDER=azure` forced: the hook first, then the big cat shot, payoff and hand plate with the hook as `image_paths`. Twelve calls at once hit the Azure rate limit and took up to 7 minutes each; send four at a time.
- **A prop can change the job.** A cat in a sample kit box made a cold reader call the lead a packer; a cat in her tote bag fixed it. Ask the rule 25 question of a reader who is told to ignore captions (`qa_all.sh`).
- **Check "herding cats" three ways.** whisper.cpp hears "hurting" or "herding" on the same take depending on its flags. `revoice2.py` re-records one line in the same voice until three passes agree, and lengthens the film when the new read is longer.
- **Never re-run the project setup script after a line is re-voiced:** `build7.py` copies the old audio and edit timings back.
- **Background renders need a long timeout** (the default 10 minutes killed two queued chains mid-render).

21. **Phone text large enough to read on a phone.** Set `"xl": true` on every screen spec (68 px bubbles) and `PRODUCT_SCREEN_W=860` in the film's `edit.py` (a larger phone, fingers still in frame). Keep an email subject under 28 characters and a body under 85. Put the outcome shot between the email and YourProduct's report so no more than two phone shots run in a row.

## Steps

### 1. Script: a TV commercial script

Write every ad script like a TV commercial. The script of record is a :15 or :30 broadcast spot in two-column AV format, written to `../../_contracts/tv-commercial-script-format.md`: header block (client, title, length, one idea, cast, locations), numbered scenes with sluglines and timecodes, a VIDEO column a crew could shoot and an AUDIO column with SFX, MUSIC, VO and DIALOGUE on labelled lines. Voice budget: 35 words for a :30, 18 for a :15. The six-check Fable review in that contract is posted with the script. The working shot list below is derived from that script, never the other way round.

**Video Brief first** (see `reference/hiten-shah-launch-video-playbook-2026-11.md`). Before the script, write five lines at the top of `SHOTLIST.md`: (1) viewer and situation, (2) promise, (3) the moment you would fight to keep if the film were cut in half, (4) the evidence or true mechanism behind it, (5) the next action and the metric that says the ad helped. For YourProduct ads the moment is the result landing in the real world: the vendor at the door, the owner reading the update, the client opening the report. The phone-in-hand rule decides how a phone looks, never whether the middle is a message. Add a sixth line: the surface plan, picked from the product surface menu in the video skill (at least two surfaces, one of them the world). The phone cap applies. Give it at least 2 seconds of screen time and make its words readable at phone size.

Working shot list:

- Pull the idea from the YourProduct Ad Idea Bank (YourProduct ads) or the brief.
- Write 7 to 10 shots for a 25 to 35 second film. Each shot: number, seconds used, location, time of day, who is in it, the one action, camera (lens, move), sound, and the narrator line that lands on it, if any.
- Structure for YourProduct ads is a before-and-after. BEFORE: the small problem spirals into the absurd disaster (2 to 3 shots). The people in it are upset, never enjoying it (hard rule 12). The disaster is real inside the ad: it is what happens without YourProduct, never a dream or a worry in the manager's head. AFTER: hard cut to quiet and the same first shot again (replay the trigger clip, about 2 seconds), YourProduct's message arriving, the vendor, the fix, then the same framing as the disaster shot with the problem gone, then the manager at peace. The narrator's turn line names YourProduct ("With YourProduct, they stay small."). Pattern: `videos/product-before-after/SHOTLIST.md` and `edit.py`.
- Never write a reveal line such as "Here's what really happened." It turns the before into a fantasy and breaks the before-and-after.
- The narrator line on the cut from before to after reads clearly by itself as a subtitle. Never use a pronoun that points back at the disaster (a line like "Here's the real one." fails on a cold read).
- Narration: 35 words at most for a :30 (the TV commercial voice budget). Cut any line the picture already shows. Dry and human. The audience role is spoken in the first line ("For a property manager, ...") because there is no on-screen callout.
- Write a cast list (age, hair, clothes, one distinguishing prop each) and a location list. These descriptions are pasted word for word into every prompt that uses them.
- Save as `videos/<project>/SHOTLIST.md` with the Fable review notes at the bottom.

### 2. Look

One look line, pasted at the start of every still prompt. The default: "Photorealistic live-action film still, vertical frame, shot on an ARRI cinema camera with a 35mm lens, shallow depth of field, soft film grain, natural practical light." End every still prompt with "No text, no logos, no captions, no watermark." unless the shot has in-scene text.

### 3. Start frames (stills)

- Model: `gpt_image_2_6`, `quality: high`, `resolution: 2k`, `aspect_ratio: 9:16`. It returns 1520 x 2688. Read the price with `get_cost` first.
- Round A: one establishing still per character and location, no references.
- Round B: every other shot, passing the Round A job ids as `image_references` and repeating the cast description. This is what keeps the same actor and the same room across shots.
- Look at every still (contact sheet, then full size for faces, hands and any text). Regenerate a still before spending on video. Stills are cheap; clips are not.

### 4. Shots (video)

- Default model: `kling3_0`, `mode: pro`, `sound: on`, 5 seconds, start frame as `start_image`. Check the current quote for a 5-second 9:16 clip and obtain the owner's approval before spending credits.
- One model for the whole film so grain, colour and motion match.
- Prompt shape: "Photoreal live-action film shot", the camera move, the action beat by beat in order, the performance note, then "Sound: ... No music, no speech." Native sound gives real room tone and effects for the mix.
- In-scene text shots: locked-off camera, "the screen and every word stay perfectly sharp, still and unchanged".
- Compare current quotes for 9:16 alternatives: Veo 3.1 fast, high, 4 s, and Seedance 2.5, 5 s, at 480p draft, 720p or 1080p with references. Use Seedance only when a shot needs a moving character reference that a start frame cannot hold.
- Submit with `generate_video_batch`, wait with `jobs_wait`, download each result to `~/VideoWork/scratch/<project>/clips/` (`video_work_path.py scratch <project>`).

### 5. Continuity check

Pull 3 frames per clip (start, middle, end) into one sheet and read it against the cast and location list: same face, hair, clothes, props, time of day, screen direction. Check hands, text and physics. Run `_contracts/ai-shot-continuity-checklist.md`. One retake per failed shot, with the prompt changed to fix the named fault. A shot that fails twice is rewritten or cut.

### 6. Sound

- **Narrator:** ElevenLabs, one take for the whole script so the tone holds, cut per line from the character timings. A real-person library voice, a different one per film, per hard rule 20 (use the blind audition criteria).
- **Score:** new music per film (ElevenLabs Music), never a track used before. Two cues work well: an over-the-top cue for the nightmare that stops dead on the cut to real life, then a quiet cue under the rest.
- **Diegetic sound:** the clips' own audio, levelled per shot. The cut from loud nightmare to near silence is the strongest edit in the film. Protect it.
- **Mix:** narrator on top, clip sound about 10 dB under it while they speak, score lowest. Loudness to about -16 LUFS for social.

### 7. Edit

`ffmpeg` only. `videos/product-cinematic/edit.py` is the pattern: trim each clip to its in and out, scale to 1080 x 1920 at 30 fps, hard-cut concat, one shared grade (a light contrast curve and a small saturation trim, the same on every shot), light grain, then the audio mix. 4:5 is a centre crop of the 9:16 picture, checked shot by shot for cut-off faces and phones; shift the crop per shot when needed. Text is the last step: draw each subtitle and the close as full-frame transparent PNGs with Pillow and lay them over with the `overlay` filter and alpha fades (`videos/product-cinematic/edit_tv_safezone.py` is the pattern; the Homebrew ffmpeg here has no drawtext or subtitles filter). Render every cut with text; a clean no-text master is optional.

### 8. QA

- Watch the full cut as frames (one per half second) and listen to the mix levels.
- Confirm: every spoken line has a subtitle that matches the audio word for word, the description and the close with its call to action are present in the last 10 seconds, no text covers a face or other text in either aspect, no other overlay text anywhere, in-scene text is readable and correct, every claim is true, the Easter egg is present once, no garbled signs, no extra fingers, no real brands.
- **Stranger test, sound off, at phone size.** Tile one frame per second of the 9:16 master at 270 px wide (`ffmpeg -vf "fps=1,scale=270:-1,tile=8x4"`) and give the sheet to a reader with no context (`python3 __HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py codex <job-name> exec -i <sheet>`): what is the product, who is it for, what does it do, at what second did you understand, the one moment you remember, anything unreadable. A pass names YourProduct, the audience and the work by about second 12. Record the answers in `QA.md`. If the remembered moment is the disaster and not the turn, say so in the delivery note.
- **Edit Log.** `QA.md` keeps one line per cut: version, the one change it tests, why, and the result (stranger test, the owner's rating, ad results).
- The HyperFrames delivery gates (safe zones, text contrast, caption checks) cannot read a film, and `final_delivery_gate.py` cannot read a project with no composition. Run `scripts/film_qa.py <project> <master.mp4> --expect 9:16 --seconds 30 --frames-reviewed "<who read the frame sheet and what they checked>"` on each master. It checks size, codec, length, full bleed, loudness and silent gaps, records the frame review, and writes the `<master>.gate.json` stamp that the Discord and Video Lab steps read. Record the result and the credits used in `QA.md`.

### 9. Deliver

Per `_contracts/video-lab-catalog.md`: Drive (YourProduct Videos folder for YourProduct), the Videos tab, Video Lab (YourProduct entries private), then the mp4 itself in the requesting thread with credits used. Never upload to or touch Meta.

## Project layout

```
videos/<project>/
  SHOTLIST.md        script, cast, locations, prompts, Fable review notes
  PAID-PREFLIGHT.md  quotes, cap, approval
  vo.json, audio.py  narration lines and audio generation
  edit.py            the ffmpeg cut (in and out per shot, mix levels)
  QA.md              what was checked, credits used, job ids
```

Stills, clips, audio and masters live in `~/VideoWork/`, never in git or iCloud.

## Unattended queue: many ads, one at a time

**OFF BY DEFAULT.** No ad queue runs until the owner turns it on. `ad_queue.py start` and `run` refuse while `scripts/PAUSED.json` exists. Never delete that file, start a queue or schedule ad batches on an agent's own initiative. A single ad the owner asks for by name is still fine. To lift: on their word, delete `scripts/PAUSED.json`, then `ad_queue.py start <folder>`.

When the owner asks for a large set made one at a time, use `scripts/ad_queue.py`. It runs one headless ad job at a time and starts the next only when the last one has shipped.

- **Queue folder:** `queue.json` (name, thread, model, profile, credit cap, credit floor, one item per ad), `brief.md` (the per-ad prompt, with `{{key}}` placeholders filled from the item) and an optional `wrapup.md` (the closing job).
- **Commands:** `ad_queue.py start <folder>` (background, restarts itself after a crash), `status <folder>`, `stop <folder>` (stops after the current ad). Finished ads are skipped on restart. A reboot ends the runner, so start it again.
- **Proof, not exit codes:** an ad counts as done only when its job wrote `done/NN.json` and both masters pass an ffprobe check (1080 x 1920 and 1080 x 1350, 12 to 60 seconds).
- **Usage limits:** when the login hits its limit the queue waits 20 minutes and tries again. It never moves to a paid API.
- **Failures:** one retry at once, a second pass at the end, then the ad is named in the thread. Three failed ads in a row stop the queue. A job that writes `blocked/NN.json` with `stop_queue: true` (for example plan credits under the floor) stops it too.
- **Model and login:** set `model` and `profile` in `queue.json`. `profile: main` runs on the main login.
- **Example use:** a 30-ad batch for one target vertical, tracked in a dedicated set note under `Efforts/YourProduct/Marketing/`.

## Reference

- `reference/dan-kieft-cinematic-ai-ads-2026-11.md`: a one minute AI comedy spot and the maker's full workflow. Read it before writing a shot list. It covers cast sheets on a grey background, clean location plates, the snap zoom insert chain (snap, hit, hold, cut), separate actions for two people in one frame, an acting task per character, drafting Seedance at 480p before 1080p, and a beat after the end card. Hard rules above win where they differ.

- `reference/mrbeast-win-attention-2026-11.md`: MrBeast's rules for holding attention. Source of hard rule 22.

- `reference/hiten-shah-launch-video-playbook-2026-11.md`: Hiten Shah's launch video playbook. Source of the Video Brief, the stranger test and the Edit Log. Its length data is about YouTube demos and organic X launch videos, not Meta ads.

## Prices (free `get_cost` quotes, 9:16, 5 second clip)

| Model | Setting | Plan credits |
|---|---|---|
| Kling 3.0 | pro, sound on | 12.5 (2.5 per second) |
| Kling 3.0 | std, sound on / 4k, sound on | 10 / 30 |
| Cinema Studio Video v2 | pro, sound on | 10 |
| Cinema Studio 3.0 | 720p / 1080p | 25 / 65 |
| Seedance 2.0 | 720p / 1080p | 22.5 / 60 |
| Seedance 2.5 | 480p draft / 720p / 1080p | 15 / 35 / 80 |
| GPT Image 2.6 still | high, 2k | 2.75 each |

Quote call: `generate_video` with `"get_cost": true` inside `params`. No job is created.

## Costs seen

Track stills, clips and retakes separately. Check message length before generating a phone insert.



Budget each hook variation for three new opening shots and a matching repair shot.

For before-and-after variations, budget shared inserts separately from each version's outcome shot.



For recasts, account for replacement stills, narration retakes and music allowance.



Agency batch production notes. Build: `~/VideoWork/scratch/product-batch-3/build/` (`films.py`, `gen_stills.py`, `gen_clips.py`, `build_projects.py`, `build_edits.py`, `qa_all.sh`). A 5 second ending clip covers the payoff line and the end card: play the first part slightly slowed and the rest slowed hard under the card. whisper.cpp can mis-transcribe a short brand name as punctuation; check a second pass before re-recording. Detail: `videos/product-sample-1/QA.md`.

Device-surface composites (new middles and non-phone surfaces): Include green device plates in the stills budget. A typical build script set covers surface rendering (`surfaces.html`, `render_surfaces.py`), green-screen keying (`device_comp.py`), compositing and editing (`films.py`, `comps.py`, `make_split.py`, `build_edits.py`), and QA (`qa_all.sh`). How the surfaces work: `surfaces.html` draws a laptop inbox, a watch ping, a wall monitor board, a paper checklist, a printed one-pager and a car dashboard screen; `device_comp.py` finds the green quad on a plate of that real device (or sheet of paper) and keys the surface on, with `--box` to land it above the caption line and `--paper` to shade it like paper. In `film.py` a screen segment with `comp_src` uses that keyed shot instead of the phone plate. Lessons: ask for the device "about two thirds of the frame width, in the upper middle" so the plate can be scaled and shifted; keep a paper sheet's text in its top 85 percent, because a tall sheet runs under the caption line; for laptop email text, use real app size plus a push-in (rule 29); with no silent phone beats, 35 words make a 25 to 28 second film, so hold world shots longer instead of adding words; in a top and bottom split screen, frame the lower half from the top of its source so faces sit below the caption line; never wait on a render inside a shell call that can time out (run it detached and poll), a timeout mid-burn leaves a half-written master.

Example set (first principles, `videos/product-set2-1` to `product-set2-5`, first set under rules 26 and 27): Quote stills, device plates, motion clips and narration separately. Build: `videos/product-set2-shared/`. Lessons: check the five hook stills against a door film before paying for any clip; paper taped to a door needs its green area squared in code before keying, because tape over the corners bends the detected quad; ElevenLabs allows two requests at once, so run music one cue at a time; a caption under 1.2 s fails the caption standard, so merge two short phrases into one two-line caption; when a slice that starts a line loses its first consonant, give that vo entry `pre=0.2` (film.py) and dip the music under it.

Example set (first principles, set 2, `videos/product-set3-1` to `product-set3-10`): Check the full batch estimate against the available allowance. Build: `videos/product-set3-shared/`. Lessons: `build_edits.py` now sets every shot length from the narrator's real line lengths, so a slow read stretches the world shot after a device shot and never the device shot; the device comps are a render step, so run `comps.py` through the render queue before the first cut (the first cut failed on a missing comp); a sheet of paper held close runs under the caption line, so keep its text in the top 60 percent; a voice whose take has no clean pauses gets the light denoise and gate, then up to three retakes; `OV` in `build_edits.py` slows a clip to use only its clean first part instead of paying for a retake.

Batch queue of 30 (`videos/product-set4-01` to `product-set4-30`, first set made by `ad_queue.py`, one headless job per film): Track actual costs against both batch and individual film caps, with retakes recorded separately. Record narration usage, runtime, queue pauses and internal grades in the private batch report. Build: `videos/product-set4-shared/`. Lessons that change the next set: (1) estimate the set using current quotes and check the balance covers it before the queue starts; (2) the hook is the pain's own object or idiom at an absurd size with a sign that says the pain in words and changes its words through the film, never a prop that only names the gag; (3) line 1 under 4.5 seconds (about 11 words) so YourProduct's name and screen are up by second 3 to 5, the grader's most repeated fix; (4) run the no-paper check on the stills sheet before paying for clips, and it covers notebooks, slabs and closed laptops under an arm; (5) try a free re-cut (a bigger device box) before any paid retake, and compare split screens with single shots for readability; (6) the grade moves about 4 points between runs, so grade two samples and treat a gap under 5 as a tie; (7) keep each thread post under 1,900 characters. Detail: `Efforts/YourProduct/Marketing/YourProduct Ads - Batch Queue of 30.md`.

## Lessons from the first film

- The owner liked the first film and asked for subtitles and a descriptive close with a call to action. Both are now part of every cut (hard rule 1).
- A narrator line that only makes sense with the picture confuses people ("Here's the real one." became "Here's what really happened."). Every line must read clearly by itself as a subtitle.

- Two workers picked up the same request and both began an edit. Put an `OWNER.md` in the project folder before the first paid call, and read it before touching a project someone else started.
- Keep in-scene phone text to about 25 words in large type. Write that into the first still prompt.
- Kling 3.0 often delays the action by 2 to 3 seconds. Ask for 5 seconds and trim the head.
- The description line at :20 goes where no face is. In one cut the top of the frame held the subject's face, so the line sits mid-frame, below the faces (9:16 centre y 780, 4:5 centre y 680). Check the frames at :20 to :25 before choosing its height.
- Start a second film from `videos/product-base-cinematic/edit.py`: one script, shots, voice times, captions and the 4:5 crop per shot at the top, `clean()` then `burn()`.
- Hook variations: reshoot scenes 1 to 3 with a new subject, setting and camera set-up, and also reshoot any later scene that shows the hook's subject or setting, with the returning cast passed as image references. Keep the base film's shot lengths so the voice, music and captions need no change. Check the description line against faces per variation and move it or start it later where needed. Pattern: `videos/product-sample-hooks/edit.py`. GPT Image 2.6 accepts 8 submissions at a time on Higgsfield; send the rest when the first finish.
- YourProduct on camera, seen through their eyes. This is their direction for the "But with YourProduct" turn scene, and it sits beside the Easter egg rule: YourProduct's face and body still stay off camera. Recipe that worked first time on `gpt_image_2_6`: pass the YourProduct avatar (`https://product.example/brand/avatar.png`) for the brand colors and the on-screen avatar, and the brand profile silhouette reference for the shadow outline, and say what each reference is for. State explicitly which foreground parts appear (for example, hands only, no face in frame) and that no full mascot body appears in the room. Put the light source behind YourProduct in the prompt, or the model sets a lamp in front of them and the shadow is not physical. Keep screen text to about 10 words for a 2 second shot, and keep the laptop screen clear of the caption line (y 1200 of 1920). The stills are YourProduct character images, so the batch also goes on the YourProduct gallery. Example batch: `x_System/Attachments/product-pov-laptop/`.
- Kling adds interface furniture to a screen it is asked to hold still: a carrier name in a phone status bar, lock screen buttons, a message field with garbled text under a thread. The words in the still stay intact. On a locked-off shot, remove the extras in the edit with ffmpeg `delogo` over the fixed region (free) instead of a retake, and leave a blank band on the screen where the caption line falls. Pattern: `dl` in `videos/product-sample-glance/edit.py`.
- When a clip has one good beat and then a bad one (an arm swings through frame), play the good part in slow motion to fill the shot (`GLANCE_RATE`).
- Film grain makes the file large. Use light grain and cap the bitrate (about 12 Mbps) so a 30 second master stays under 50 MB.
- Result-first films: open each film on the finished result. Phone and email screens built in code are allowed only when the owner explicitly approves them in the work order. In a result-first kit, `screens.html` and `render_screens.py` draw plain dark Messages and Mail screens per size from a `screens.json`, `film.py` cuts screens and clips together and times captions from the narrator's word timings, `copy_check.py` runs the YourProduct copy checks on every line, `stranger.sh` runs the three-stop stranger test from an empty folder (running from the vault lets the reader open vault files and invalidates the test). Lessons: keep every screen word above the caption line (y 1040 on 9:16) and at 48 px or larger (42 px reads too small on a phone); split a narrator line by its words so each phrase lands on its own screen; a shot under the end card can play at half speed. To avoid full-frame black screens (rule 16), render every screen at phone size (1080x2340) and key it with `film.py` onto a hand-held phone plate set per film (`plate=` in the SPEC, per shot override) before the cut. A code-drawn screen never fills the frame on its own.

## Grade every ad before delivery

Every finished YourProduct ad runs `x_System/Skills/marketing/meta-ads/scripts/ad_grader.py creative --video <9x16 master>` before it is posted, and the post shows its letter, score and the one fix. The grade goes on the Video Lab entry and the Videos tab. Rubric: `x_System/Skills/marketing/meta-ads/reference/ad-grading-rubric.md`.


## App and channel icons

Any app, channel or meeting icon in a YourProduct asset follows `Efforts/YourProduct/Brand/YourProduct - Channel and App Icon System.md`: current official vendor files from `x_System/Attachments/YourProduct/yt-thumbnail-assets/icons/` only, never drawn by a model, fixed order and one treatment per row.
