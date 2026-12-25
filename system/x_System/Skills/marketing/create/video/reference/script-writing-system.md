# Video Script-Writing System (canonical)

> Status: DEFAULT for every video narration script written in this vault.
> Adapted from the Default Post-Writing System.
> Canonical parent: `x_System/Skills/marketing/create/reference/post-writing-system.md`.

This file does NOT restate the parent's rules. It REFERENCES them, so the two cannot drift.
Read the parent first. This file records only (a) which parent rules apply unchanged, (b) which
are adapted because a script is heard rather than read, (c) which do not transfer at all, and
(d) the spoken-only rules the parent has no reason to carry.

## Why this exists

Written posts and spoken scripts can fail for the same reason: a template does the writing
instead of an idea. A production checklist alone is insufficient as a writing
system, especially when it prescribes "PAS structure (Hook / Problem / Solution /
Proof / CTA)". That template IS the old style. It is now banned as a default (see below).

## 1. Inherited unchanged from the parent

Apply exactly as written in `post-writing-system.md`:

- **Discipline 1, source from real material.** For a product video the real material is the actual
  product surface and a specific, concrete scenario a real user would recognize: the named artifact,
  the actual screen, the actual mechanism. Not a topic label, not a feature list, not a benefit noun.
  Ground it in the real product facts (YourCompany: product-brain `features.md`, company.example, the live app).
- **Discipline 3, the QA discipline.** Every gate transfers 1:1 and is mandatory before render:
 , AI word and phrase blacklist, banned internal vocabulary, no sensitive business
  data (ARR, MRR, churn, customer counts, deal sizes, headcount), YourCompany brand
  framing (no tenure or age anchors), the competitor promotion gate, outbound-consistency.
- **The anti-AI structural rules of Discipline 4**: no template shape, vary rhythm and sentence
  length, one real detail, no smooth connective transitions, no fake drama.
- **Never fabricate** a number, customer, quote, or event. A vague-but-true line beats a
  specific-but-invented one. Illustrative scenarios are fine; invented statistics are not.

## 2. Adapted, because a script is heard, not read

| Parent rule | Adaptation for script, and why |
|---|---|
| Discipline 2, idea-quality playbook: map to one of the owner's pillars | Pillars do not apply to a product video. Replace the pillar step with a **feature argument**: name the one feature, the one concrete way to use it, and what changes for the user. Keep the rest of the playbook verbatim, especially the **sharp sentence gate**: if you cannot say the point in one sharp sentence, stop and sharpen the idea before writing a polished weak draft. |
| Discipline 4, "write in the owner's voice" | A product video is not in the owner's first-person voice. Substitute the **approved reference recipe** for the brand (use the current approved brand reference). The brutal test becomes: could any AI SaaS company have shipped this exact narration with their logo swapped in? If yes, rewrite. |
| Hook construction | A read hook can be a long clause the eye scans back over. A heard hook gets one pass and no scrollback. So: **a concrete noun inside the first six words**, and the opening line stands alone as a complete thought. Openings that state a category truth ("Every process has a moment where...") are the read-hook shape and land as filler when heard. |
| Formatting rules (line breaks, no title line, char caps, hashtags) | Do not transfer. Scripts have no formatting. The equivalent constraint is **time**: every segment has a frame budget, so word count is the cap. Roughly 2.1 to 2.4 words per second at 130 to 145 WPM. |
| "One real detail only the author could know" | Becomes one real detail only someone who has actually used the product would say: the real task name, the real place the decision lands, the real next thing that happens. |

Extra hook shapes to search for researched winners in (leads only, not a source) sit under "Unproven shapes" in `x_System/Skills/marketing/create/tiktok/SKILL.md`. Any hook still passes the six-word rule above.

Spoken first lines may also use the base-rate openers in `writing-systems` (`writing_systems.py hooks`: hidden price, everybody wants and nobody wants, don't then instead, stat shock with a sourced number). Those rates come from organic X text, so they are a starting shape, not proof for video. Run `writing_systems.py hookcheck --file <first spoken line>` and record the opener in the working document. Video Lab hook rate decides. YourProduct ad hook scenes still come from the YourProduct Ad Idea Bank; these shapes are for the first spoken or on-screen line only.

**YourCompany feature videos are the exception to this section's hook rules and to section 4.1.** Their first line is a plain statement of the feature, not a hook shape, and they follow the fixed four beats in section 7 ("what, why, how, where"), with no scenario or story. Skip the base-rate openers and `hookcheck` for them; `feature_opener_qa.py` is their opening check.

## 3. Does not transfer

The owner's pillars, the LinkedIn text-only rule, thread-position numbering,
character caps, hashtag rules, the coffee-with-a-smart-operator test, and owner-blog hero
mechanics. None of these have a spoken analogue. Do not force them in.

## 4. Spoken-only rules (new here)

1. **No default template. PAS is banned as a starting shape.** Hook / Problem / Solution / Proof /
   CTA produces the exact generic narration this system exists to prevent. Let the idea choose the
   shape. If a script happens to move through problem and solution because that is the honest order
   of the story, fine; filling the five slots because the slots exist is not.
2. **One idea per breath, but not one length.** Most spoken sentences stay short, usually under
   fourteen words, because a sentence the reader can re-scan is a sentence the listener loses. Every
   script also carries at least one longer sentence that runs on a little because that is how people
   talk (see section 7). Short is the default, not a metronome.
3. **No triple-parallel ad cadence.** "Approvals buried in inboxes. Deals idle. Deadlines slide."
   Three clipped parallel fragments is the single most recognizable AI-ad rhythm in narration.
   Use at most one such run per script, and only if it is carrying a real point.
4. **Name the mechanism, not the feeling.** "The next task starts itself" beats "work takes off".
   Abstract motion verbs (takes off, unlocks, flows, accelerates) are the spoken form of filler.
5. **The VO never reads on-screen text verbatim.** Voice and screen say different halves of the
   same beat. Existing rule; it stays. One exception: the first scene of a YourCompany feature
   video, where the title slide and the first spoken line both name the feature (section 7,
   "YourCompany feature videos: what, why, how, where").
6. **No slogan CTA, and a spoken sign-off.** No rhyme, no alliteration, no "on rails" style phrasing.
   The CTA names one concrete action the viewer can take. The URL is shown, not spoken as a slogan.
   The voiced sign-off is a full, conversational sentence a person would say out loud, never a clipped
   tagline (see section 7).
7. **Voices never overlap at transitions** (P0). Visuals may crossfade; the voice track
   is a hard cut plus a pad. Use `src/components/VoTrack.tsx`, never `SfxTrack`, for VO cues.
8. **Read it out loud before you render.** If a line cannot be said in one breath at a natural pace,
   it is written for the eye. Rewrite it. Then run the section 7 ad-copy check on the same read.

## Approval is never the headline

A secondary feature can distract from the main benefit. Give it prominence only when it is central to the viewer's task.

Across ads, scripts, headlines and end cards, lead with the primary work the product does. For example, avoid repeating an approval step in every scene or implying that an optional control is mandatory. One passing mention is the most, and only when it helps the story. Verify which actions require approval against current product documentation. Keep the positioning rule and its automated copy check in sync.

## 5. Check narration before every re-render

A technical fix can leave outdated narration untouched,
especially when no stage in the production pipeline
asks whether the script is current or good. So:

**Any turn that re-renders, regenerates, or fixes a video must first check the narration JSON
against this file.** If the narration predates the brand's approved reference recipe, it is stale
by definition and must be rewritten before the render, not after. Do not ship a fixed render of an
unfixed script.

## 6. Storyboard layer: the combined method is the default

Every video script is written with three layers together. None is used alone.

1. **This file** (voice, hook, pacing and QA rules). It wins every conflict.
2. **Shot schema, adapted from Shotkit (Apache-2.0, retain the upstream attribution and notices).** The storyboard is the HyperFrames
   `STORYBOARD.md` format (`~/.claude/skills/hyperframes/references/storyboard-format.md`), and every frame
   carries these extra keys: `framing`, `motion`, `on_screen_text` with exact enter and exit times and
   position, `visual_source` (HyperFrames motion graphic, or real product UI and where it was captured),
   `continuity_lock` (the character, set, UI element, color and lighting that must look identical across
   frames), and `sound`. Keep one persistent on-screen spine object that carries the idea across shots
   (for example the same task card swapping its contents) rather than cutting to a new screen per beat.
3. **Shot craft, adapted from visual-skills (CC BY 4.0, preserve the required creator attribution in the license notices).** Each frame names its
   job in the story and carries `three_details`: the pressure in the scene, one physical or UI
   micro-action, and a recurring motif. Show the mechanism on screen instead of naming a feeling.

For a **Meta ad**, also apply the variant logic from a public UGC production method: storyboard approved
before any render, and 15 words per 4 seconds only as a ceiling (our spoken pace of 2.1 to
2.4 words per second in section 2 wins), and hook variants that change the image,
person, setting or use case, never just the copy. Do NOT take its "product appears late" rule. The
brand is on screen inside the first 3 seconds (Meta Video Ad Format Strategy). The
Andromeda "similar first 3 seconds counts as the same ad" rule is practitioner advice, not a Meta
statement. Use it as a variant discipline, not as a cited fact.

Every master ships in its native aspect plus a native recomposition (16:9 and 9:16 full bleed, 4:5
for Meta Feed). Recompose the layout; never letterbox, blur-fill or crop to fit.

**How to evaluate the default:** compare alternative methods blindly on the same briefs,
using a consistent rubric for explainers and ads.
Check whether any method falls
back into the banned template shape or reveals the brand too late.
Keep the evaluation record alongside worked examples.
The storyboard fields above describe the method in our
words.

**Optional: offload rendering to a separate machine.** If you use a dedicated render machine, once the script and storyboard are final, follow
`../_contracts/remote-render-handoff.md`; otherwise render locally.

## 7. Sounds like a person, not an ad

Use a natural spoken sign-off.
Give the narration a little more
variation by letting some sentences run longer when that sounds natural.

**The sign-off.** The last voiced line is a spoken, conversational sentence in a real person's
register, for example: "You can try it today and see how it fits your work." Never a
clipped tagline such as "Try it free for fourteen days. No credit card." or "14 days free, no credit
card". On-screen text at the end can stay short (a URL, a "Free 14-day trial" chip); the voice and the
screen still say different halves of the beat (rule 5).

**YourCompany feature videos.** Use the approved closing sentence for the current offer. Clearly identify company-produced videos and disclose sponsorship or other commercial relationships in comparisons and listicles.

**YourCompany feature videos: what, why, how, where.** Open with the feature and explain why it matters. Skip the problem-first opener and any preliminary hook.

At stake: a viewer decides in the first seconds whether this video is for them, and a problem story or a teaser hides what shipped, so they leave without knowing the feature exists. Put the main point first, as newspapers (the inverted pyramid), the US Army (bottom line up front), Apple keynotes and Linear's changelog do. Wistia's viewer data says early drop-off means "you're not delivering on the promise fast enough." Research and examples: https://pages.example/your-page/

Four beats, in this order, for a 40 to 60 second video (for a 30 second cut, merge beats 2 and 3):

1. **What it is (0 to 5 seconds).** The title slide names the feature in plain words, written like the email subject in the Plain writing rule ("Mark a workflow, form, page or file as Official"), up to about 9 words. The first spoken line says the same thing as one sentence, usually "You can now ..." or "YourCompany now lets you ...", and names YourCompany. If the feature name holds a term a viewer might not know (Markdown, API, MCP), explain it in one plain line right after.
2. **Why it matters.** One concrete result for the person using it, stated as a fact: what was hard or impossible before, and what they can do now. No story, no made-up customer, no fictional scenario.
3. **How it works.** Two or three steps on the real product screen, each with a short label. Only the main path.
4. **Where to get it.** Who has it and where to find it (plan, admins only, API), then the approved closing line, word for word.

The title slide on frame zero carries the feature name. No logo sting, no "Introducing", no tease, no question. With the sound off, a viewer knows what shipped within 3 seconds. Never open on a problem, a scenario, an event, a question or a hook line. No big question, no head fake, no billboard softening in a feature video: sections 10 and 11 and the ad-copy check's billboard test are for explainers and ads.

Good, then bad:
- Title "Edit YourCompany Pages with Markdown through the API". Line: "You can now edit a YourCompany page by sending it Markdown through the API." Not: title "Procedures go out of date", line "Your return window doubled, but the procedure still says fifteen days."
- Title "Mark a workflow, form, page or file as Official". Line: "YourCompany now lets you mark any workflow, form, page or file as Official." Not: "Which policy counts?" / "Policies drift over time, until nobody's sure which one to follow."

When the owner gives wording in a jam, it is direction, not copy: write fresh lines from the idea. This applies to YourCompany's own feature videos only. Company-produced listicles must disclose their authorship and any sponsorship. Never present them as independent reviews.

**The two approved examples.** Use approved feature videos as production references. Their screens, headlines, length, close and title shape are written down in `../_contracts/yourco-feature-video-build-brief.md`, "The standard". Read it before writing.

**Enforced in code:** `../_contracts/scripts/feature_opener_qa.py` reads the title slide and the first spoken line and fails the script when either does not name the feature plainly (a word check against the feature name in `meta.json`, then a cold reader who sees only those two lines and must name the feature). It also fails a script that misses a beat, runs too long or short, or does not end on the closing line, and a title that is not `<search term>: <feature name>`. Run it at the script stage, before any voice or render, and it runs again in `final_delivery_gate.py`.

**The offer stays true.** A trial sign-off must match the live company.example pricing page on the day of
writing. Confirm the plan, trial duration and payment requirements.
A free trial does not imply a permanently free plan.
Check every relevant signup path. If any requires a payment card, the
video must avoid blanket claims that no card is required. Close on a verified benefit.
Re-read the pricing page before reusing a trial line; if it changed, the line changes.

**Human flaws, in rhythm only.**
- Vary sentence length on purpose. At least one sentence per script runs longer than it strictly needs
  to, joined with "and" or "so" the way people actually talk, even when a tighter version exists.
- Allow the occasional conversational aside or softener ("honestly", "which, fair enough", "and that's
  it, really"), at most one or two per script.
- No perfectly parallel triplets everywhere (rule 3 still caps them at one per script).
- It is fine to start a sentence with "And" or "So", or to leave a small fragment after a long line.
- Flaws live in the rhythm and phrasing, never in the facts. Product claims, numbers, feature names and
  offer terms stay exact and sourced (section 1, never fabricate).

**The ad-copy check (mandatory before VO).** Read the whole script aloud at speaking pace. Flag any line
that sounds like ad copy: clipped fragments stacked in a row, a line that could sit on a billboard, a
sign-off that sounds like a tagline, a run of sentences all the same length. In a YourCompany feature
video the billboard test never applies to the title slide or the first line: a plain statement of the
feature is the goal there, not ad copy. Loosen every flagged line,
then re-check the frame budget (section 2). A render whose narration fails this check is not ready.

**Cue words.** Studio Kit templates key animation to spoken words (`cue("segment@word")`). When you
loosen a line in a built project, keep every word its template cues on, or update the template in the
same change.

## 8. Voiceover standard: written for the ear, voiced in one take

Applies to EVERY video with narration: YourCompany, YourProduct, any other brand, personal, every recipe and
engine. Evaluate alternate openings by listening to the rewritten
script voiced in one take.
Listen for unnatural pauses and
robotic delivery. Diagnosis, sources and the before and after clips: `voiceover-naturalness-research.md`.

**Why the old reads sounded robotic.** One ElevenLabs call per line (11 takes for 48 seconds), each
starting fresh and dropping to a full stop, joined by the same 0.2s gap, with tails trimmed and lines
waiting for storyboard slots. The fix is in both the writing and the generation.

**Rule 1, write for the ear.**
- Link short lines into spoken thought with "so", "and", "now", "then". No more than two single-clause
  sentences in a row.
- Use contractions and second person where it fits ("you hide both setups", "here's how").
- One or two ellipses per script where a speaker would breathe or think ("a bit differently... so").
- A small lead-in word ("So,", "Now,", "Here's how.") is allowed at scene starts; do not start every
  line with one.
- Section 7 still applies: vary sentence length, spoken sign-off, facts exact.
- Keep every cue word the template animates on, with its first occurrence in the right segment.

**Rule 2, one take, the picture follows the voice.**
- Generate the whole narration in ONE call with timestamps: `videos/yourco-bakeoff-shared/tts.py`,
  `"mode": "one-take"` (the default). Segments stay in `vo.json` only as labels for `cue()`.
- The animation is keyed to the word timings, never the reverse. No fixed inter-line gaps, no waiting
  for storyboard windows, no trimmed tails. Duration follows the voice (`audio.json` tail, not a fixed
  duration).
- Storyboard times are estimates for planning; the build retimes every beat from the take.
- Settings on eleven_multilingual_v2: stability 0.45, similarity 0.75, style 0.15, speaker boost.
- Other engines (Remotion, Kokoro, other TTS) follow the same shape: one continuous take, word timings
  from the engine or WhisperX forced alignment, animation keyed to words.

**Narrator.** Configure your brand's default narrator voice in `voices.json` (or pass an ElevenLabs voice ID).

**Reference example (the approved clip 3, Conditional Logic opening).**
Before, one take per line:
> A designer and a sales rep start Monday. / It's the same onboarding workflow, but IT sets each one up
> differently, so somebody always ends up scrolling past steps that aren't theirs. / HR picks the role
> in the run. / The IT task now shows only the designer setup.

After, written for the ear and voiced in one take:
> So, a designer and a sales rep both start on Monday. It's the same onboarding workflow, but IT sets
> each one up a bit differently... so somebody always ends up scrolling past steps that aren't theirs.
> Now, HR picks the role in the run, and the IT task shows only the designer setup.



**Not adopted (kept for reference, not rules):** separate takes with request stitching, eleven_v3
audio tags, speech-to-speech from a human read. Use only if the owner asks.

**Legacy projects.** Older projects pinned to `"mode": "per-line"` keep that setting so their
cached takes still resolve. Any re-voice of them moves to one-take and this style.

## 9. Pronunciation lexicon

"SOC 2" is spoken "sock two" ("sock two type two" for "SOC 2 Type II"). On-screen text and captions
still read "SOC 2"; only the spoken audio changes. Same treatment for "SOC 1" ("sock one") and the
existing "company.example" ("company dot example", section on-screen URL rule elsewhere in preferences.md).

Enforced in code: `reference/pronunciations.json` is the shared find/say lexicon, applied by
`videos/yourco-bakeoff-shared/tts.py` to the spoken text sent to ElevenLabs (both one-take and legacy
per-line modes), before every call. Each entry's spoken form keeps the same word count as its find
phrase, so word-level caption timestamps still map back onto the original on-screen words; the code
restores the on-screen spelling onto the spoken-audio timestamps after generation.

Any other or future TTS generator for a YourCompany video (a new engine, a different provider) must load this
same lexicon and apply it before its provider call, not re-derive its own list.

## 10. Story loop check: stakes, big question, head fake, rehook

Not for YourCompany feature videos: they follow "what, why, how, where" in section 7. This section stays for explainers and ads.

Reference: a public storytelling method based on an attention
loop. The hook rules in section 2 decide how the first line sounds. This check decides whether the
story keeps pulling after it. It is not a template and it does not override section 4.1: the beats
can land in any order the idea needs. Every script's working document names all four before render:

1. **Stakes.** Who the viewer roots for, what they lose if nothing changes, and why now. It only
   has to matter to the ideal viewer. Example (YourCompany approvals): "An ops lead whose audit is Friday,
   with three sign-offs still sitting in someone's inbox."
2. **Big question.** The one open question the opening plants and the payoff answers. Write it as
   a question in the working document. It never appears on screen. Example (YourProduct): "How does a
   team get the weekly status without anyone writing it?"
3. **Head fake (at least one).** Set up an expectation, then turn it. The turn must be true to the
   product, never a fake-out about features. Example (YourCompany): the viewer expects another reminder
   email, and instead the next task assigns itself the moment the form is approved. Example (YourProduct):
   it looks like a manager typing a status update, and the reveal is that YourProduct posted it.
4. **Rehook.** Open the next loop before the current one closes, at every scene change and at least
   every 5 to 8 seconds in short form. A rehook is a new small question or a "but", not a recap.
   Example: "That handles the approval. But what happens when the approver is on vacation?"

The working document lists each beat with its timestamp. A script that cannot name its stakes or
its big question is not ready to storyboard. A script with no head fake or a scene with no rehook
gets one added, or the working document records why that scene does not need one (a 6-second ad
with a single beat, for example).

### 10.1 Short ads: keep the people the hook stopped (experimental)

At stake: the hook pays for the viewer, and a middle that only lists what the product does loses them
before the offer. Check for repetitive scripts that move through
a problem, a feature list and a brand introduction without raising another question.
Treat the following structure as an experiment, never a proven rule. For a 20 to 25 second ad:

1. **0 to 3s:** the visual hook and the role, unchanged.
2. **About 3 to 6s:** the viewer's own doubt in a few plain words, with YourProduct named in the same line.
   It must be a doubt real buyers have. Never invent a test, comparison or customer.
3. **Middle:** the work starts, then something goes wrong that the viewer wants to see solved
   ("Then nine said no."). Cut to a new angle on that line. This is the section 10 rehook, spoken.
4. **Payoff, then the closer.** The answer to that problem is the last thing before the offer.

Vary the doubt and the mid-ad problem from ad to ad, or this becomes the next loop. Judge it on hold rate
first, then cost per proven signup. Record the evidence and results alongside the experiment.

## 11. Visual-first explainer scripts

Explainers only. YourCompany feature videos never "open on an event": their first 5 seconds name the feature (section 7).

For an abstract topic, consider opening with a visible consequence,
such as a collapsing structure. Even an accurate script can feel like it
was written as a lecture with pictures added later. Explainers (daily business explainers, faceless
explainers, chalkboard or whiteboard series) now write the PICTURE first and the words second.

1. **Two columns, picture column first.** Every beat is written as `SEE:` (what physically happens on
   screen: who, what object, what moves, what breaks) then `HEAR:` (the VO). If the SEE line is a
   headline or a bullet list, the beat is not written yet. Words on the board are labels, never the scene.
2. **Open on an event, not a definition.** The first 5 seconds show something happening: a collapse, a
   signature, a door shutting, a number falling. Open on the payoff or the crisis, never on "X is a law
   that..." ([OutlierKit, scriptwriting methods compared](https://outlierkit.com/resources/youtube-scriptwriting-methods-compared/)).
3. **Every abstract noun gets a physical stand-in.** "Accountability" is a pen and a signature line.
   "Internal control" is two hands that cannot both touch the same payment. "Material weakness" is a crack
   in a beam. Pick the stand-in before writing the line, and keep it as the recurring motif (section 6 spine object).
4. **Show it, then name it.** The picture lands first, the VO names it a beat later. The viewer's
   "what is that?" is a micro open loop the name closes.
5. **One loop per section, closed before the next opens** (section 10 rehook). Keep at most 1 or 2 big
   loops open at once, or the viewer stops trusting the payoff (a retention scripting principle).
6. **Pattern interrupt at each section change**: a scale change (wide to close-up), a colour hit, a sound,
   or a camera move. Not a new title card over an empty board (check this during visual review).
7. **Characters with faces beat diagrams.** Use the same named characters through the video (the CEO and
   CFO of the 302 board) so stakes attach to people. RSA Animate is the reference
   ([RSA Animate: Drive](https://www.youtube.com/watch?v=u6XAPnuFjJc)).
8. **Story spine for a concept.** Once there was (the normal world), until one day (the crisis), because of
   that (the rule), and so (what changes for the viewer). A spine, not a template: section 4.1 still bans
   filling slots for their own sake.
9. **Every daily episode is wholly original** in concept, scene and stand-ins (P0 daily-originality rule).

## 12. Pre-render script checklist (run on the working document, every video)

A script that fails any line is not ready for VO.

- [ ] One sharp sentence states the point (section 2).
- [ ] Stakes, big question, at least one head fake and the rehook points are named with timestamps (section 10). Not for YourCompany feature videos.
- [ ] First 5 seconds: a concrete event on screen and a concrete noun in the first six spoken words. YourCompany feature videos instead: the title slide and the first line name the feature, and `feature_opener_qa.py` passes (section 7).
- [ ] Every beat has a SEE line that is a scene, not a headline (section 11.1).
- [ ] Every abstract term has a physical stand-in; one spine object recurs.
- [ ] No board is a single headline over empty space; every section change has a pattern interrupt.
- [ ] VO never reads on-screen text verbatim (rule 4.5), except a feature video's title scene.
- [ ] No PAS template shape, at most one parallel triplet, no abstract motion verbs (section 4).
- [ ] Read aloud: one-take style, varied length, at most two sentences in a row opening with So/And/Now, spoken sign-off (sections 7, 8).
- [ ] Every number, date, penalty and name is sourced; nothing invented (section 1).
- [ ] Pronunciation lexicon applied (section 9).
- [ ] Concept, scenes and stand-ins differ from every shipped episode.
- [ ] No AI-phrase blacklist clean.



## Where this is wired

`marketing/channels/youtube/automation/yourco-daily` (script module + SKILL.md),
`marketing/create/video/production/remotion/product-video`,
`marketing/create/video/production/remotion/product-pipeline`,
`marketing/create/video/vendor/faceless-explainer`,
`marketing/create/video/production/hyperframes/explainer`,
`marketing/create/video/SKILL.md` (router).
If you add a new video surface, wire it here too.

## Plain writing rule for subjects, preheaders and scripts

Use simple, concrete language for feature announcements and apply the same standard to video scripts.

Every email subject, preheader, on-screen headline and narration line names the feature in plain words and says what it does. No clever verb phrase, no metaphor, no slogan, no teaser. Short sentences, one fact each. Subject shape: plain verb phrase naming what you can do.

Bad, then good:
- "Know which policy counts" -> "Mark a workflow, form, page or file as Official"
- "See every workflow change before you publish" -> "Compare a workflow draft with the published version"
- "Updates to the YourCompany Slack App" -> "Complete tasks and add comments from the Slack app"
- "Find the runs that match" -> "Filter report runs by form field values"
- "Keep your API keys out of sight" -> "Store API keys as workflow secrets"
- "Build it once, add it anywhere" -> "Add one workflow's tasks to another workflow"
- Script: "YourCompany now keeps those keys safe. Meet workflow secrets." -> "Now you can store it as a workflow secret. A workflow secret is a key you store once. It is encrypted, and nobody can read it."
- Script: "every copy has drifted a little. YourCompany lets you keep just one." -> "Then they must update every copy by hand. Now you can add one workflow's tasks to another workflow."

- No repeated prefix such as "New:" across a batch. Vary the openings. Example: "Store API keys as workflow secrets", "Filter report runs by form field values", "Mark a workflow, form, page or file as Official".

### Video titles: keyword research first, evergreen, varied
Write evergreen titles with varied openings. Use search data to decide whether a brand name helps new viewers find the video.
Apply the following formula consistently. Weekly sweep builds run it as step 2b of `yourco-feature-video-build-brief.md`.
Video titles (YouTube, Video Lab, Videos tab, Drive file names) are not email subjects. Rules:
- **Keyword research decides the title, never a template.** For each video, pull real search data through the official Ahrefs client (`x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py`, `keywords-explorer/overview` and `matching-terms`, country us) for the problem-language a new buyer types ("document control", "task management in slack", "how to store api keys securely"). Pick the query with real volume, low difficulty and a true fit to the feature. No SerpApi, no scraping.
- **Lead with that query.** It goes at or near the start of the title, in the buyer's words, not our feature name.
- **No "YourCompany" in the title** unless the target query itself is branded. The brand only matches people who already know us. New customers search the problem. On YouTube the channel name already carries the brand.
- **Every title in a batch starts with a different word and uses a different shape** (question, "how to", colon, plain noun phrase, imperative). Never a repeated prefix such as "How to ... in YourCompany" on every title.
- **Evergreen and plain:** no "New", no dates, no "now", no metaphors. Never retitle a published YouTube video.
- Report the target query and its monthly volume next to each title.
Record each batch like this, with your own search data (term, monthly volume, difficulty):
- `<feature>` -> "<title that leads with the search term>" (`<search term>`, `<volume>`, `<difficulty>`)

## YourProduct ad videos use the TV commercial format

YourProduct ad video scripts are not written with the explainer tools in this file. They are broadcast spots in two-column AV format: `../_contracts/tv-commercial-script-format.md`. Hooks still come from `Efforts/YourProduct/Marketing/YourProduct Ad Idea Bank.md`.
