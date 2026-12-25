---
name: character-image
description: Generate recurring BRAND CHARACTER / mascot images (e.g. the YourProduct mascot) reference-conditioned on the real brand-guide mascot, with a mandatory anatomy and consistency QA gate that auto-regenerates on failure. Headline P0 check: a character image must NEVER have more than four paws.
argument-hint: [scene] [output-path]
user-invocable: false
allowed-tools: Read, Write, Bash
version: 1.1
last_updated: 2026-06-19
exportable: true
---

# Skill: Character Image Generation (with anatomy QA gate)

> **YourProduct images go through `marketing/create/image/product/SKILL.md` first.** That layer fills the scene direction (thought, emotion, gaze, attention, posture, scale, interaction, props physics), compiles the prompt, calls this skill's generator and anatomy gate, then runs its scene judge. Call `generate_character.py` directly only for non-YourProduct characters or anatomy-only reruns.

Specialized sub-skill of `marketing/create/image` for generating images of a
recurring BRAND CHARACTER or mascot (the YourProduct mascot being the canonical
case). It builds ON the locked reference-conditioned method and adds a
programmatic anatomy/consistency QA gate that auto-regenerates until the image
passes.

This skill does NOT replace the base image skill. The base skill's Golden Rule,
the no-post-production prohibition, the daisy chain, the key loading, and the
base QA checklist all still apply. This skill adds a character-specific
generation path plus a character-specific QA gate on top.

## P0: The four-paws rule (headline QA check)

**A character image must NEVER have more than four paws.** A four-legged mascot
(the YourProduct mascot) has at most four paws and four legs total. The single most
common AI artifact on a generated mascot is extra, duplicated, or merged
limbs/paws (a fifth or sixth paw, a duplicated back leg, a merged limb).

`character_qa.py` enforces this as a HARD FAIL: if the vision check reports
`paw_count > 4`, the image is rejected (exit code 2) and the generator
auto-regenerates. This is not advisory. It is a blocking gate that runs on every
generated character image before the image is accepted.

The paw count is NOT trusted from a single vision pass. A 5th paw frequently
blends into the body and reads as 4 on one look, which means that
a single pass can miss extra paws. The gate counts paws
with MULTIPLE independent full-frame passes (default 3, at temperature 0.4 so
they vary) PLUS one leg-region crop pass (lower ~55% of the frame upscaled
1.6x), and takes the STRICTEST (max) count. If ANY reliable signal shows
paw_count > 4, the image hard-fails. If no pass produces a count at all, the
gate fails closed (it will not certify <= 4). This mirrors the proven standalone
audit logic.

Beyond paws, the gate also hard-fails on:
- PAWS NOT HANDS / malformed limb: human-like hands or fingers instead of paws,
  or any malformed / broken / fused paw or limb. An animal mascot has paws only.
- NO back-of-lid screen: if a laptop or tablet is present, a screen / glowing
  display rendered on the OUTWARD (back) face of the lid. The outside of a lid
  must be a solid shell or logo, never a display.
- extra limbs, extra eyes (more than two), malformed face, duplicated/merged
  body parts, and off-model drift versus the brand reference.

The paw>4, paws-not-hands/malformed-limb, and back-of-lid-screen checks ALWAYS
fire (even with `--allow-off-model`).

## Reference-conditioning is mandatory (never text-prompt-only)

Use the approved brand-guide images to establish character identity.
Supply these images directly to the generator so that
every new scene preserves the appearance of the same
character.

Always generate the character via the gpt-image-2 IMAGE EDIT endpoint with the
real brand mascot fed in as the SOURCE image. Never generate the character from
a text prompt alone; that drifts off-model (duller blue, wrong face geometry,
wrong outline weight, even wrong paw color or count) and gets rejected.

Method (verified working):
- `client.images.edit(model="gpt-image-2", image=[open(ref,"rb")], prompt=PRESERVE+SCENE, size="2048x1152", quality="high", n=1)`.
- gpt-image-2 edit does NOT accept `input_fidelity` (400 error). Omit it.
- Custom 16:9 size `2048x1152` IS accepted by the edit endpoint.
- Lead the prompt with an explicit PRESERVE clause (the
  identical colours, outline, eyes, face, ears and body shape of the reference), then the new
  pose/scene.
- The PRESERVE clause in `generate_character.py` bakes in a STRICT ANATOMY
  sentence so the artifacts are prevented at generation, not just caught:
  "YourProduct has EXACTLY four legs and four paws total, paws not hands (an animal mascot,
  never human hands or fingers), no extra or duplicated limbs or paws, no
  malformed or broken paw; any laptop or tablet has a solid lid back with no
  screen on the outward face." The regenerate-on-fail prompt repeats it.

Canonical YourProduct reference:
`x_System/Attachments/product-brand-refs/product-v2-fullbody-ref.png`
(other refs in that dir: christmas, halloween, sleep, mascot).

## Keep the reference proportions

The owner's approved front view is the identity authority for every angle. Write its proportions down as numbers (head, torso, legs) in the character guide, and give the generator a turnaround as well, so side and three-quarter views do not drift.

## FLAT INK STYLE LOCK (P0)

Use the approved flat ink style consistently across all mascot images.

ALWAYS. Every YourProduct render in every context (thumbnails, headshots, comics,
video UI frames, social, deck art, ads). Not a default you may quietly drop, a
lock. Deviating needs the owner saying so for that specific batch.

Acceptance test for the flat ink style:
- bold contour ink lines of even weight
- flat limited palette: brand blue, cream or warm off-white ground, one accent
- NO gradients, NO drop shadow, NO sheen, NO 3D, NO photoreal, NO generic
  cartoon softness or airbrushed shading
- sparse hatching only where a shadow is genuinely needed, generous negative
  space, simple readable silhouette

Mandatory image-to-image references (never text-prompt-only):
- style: `x_System/Attachments/product-brand-refs/product-default-style-flat-ink.png`
  (live https://pages.example/your-page/herostyle--17-flat-ink.webp)
- upright heroic variant for thumbnails:
  `x_System/Attachments/product-slack-thumbnails/ref/flat-ink-b05-heroic.png`
  (live https://pages.example/your-page/flat-ink--b05-body-chest-out-heroic-t.webp)
- identity: `x_System/Attachments/product-brand-refs/product-v2-fullbody-ref.png`
- full jam gallery: https://pages.example/your-page/

Prompt recipe that actually works:
1. Describe the original visual treatment using line weight, palette and shading.
   Use authorized references and respect the image provider's content policies.
2. Add a body shape clause written from your own reference sheet (length,
   height, leg length, head size). Without it renders drift to a generic
   character even with the mascot reference attached.
3. State brand blue by hex, plus cream ground and at most one accent.
4. Explicitly ban drop shadows, gradients and sheen. Flat colour only holds
   when the ban is spelled out.
5. Never mention logo reserve zones; the model renders placeholder boxes.

QA gate: reject and regenerate any render that drifts to generic cartoon, 3D,
soft or airbrushed shading, gradient fills, drop shadows, or a painted or glossy
finish. Drift is a defect, not a variant. Sits alongside the four-paws hard fail.

Character design constraints: no bow tie, no red cape on the
blue body, no shield or diamond chest emblems, no red-and-blue hero colour
schemes, no marking or ear shape the reference does not show. Keep the mascot silhouette, it is the strongest
differentiator.
Document these visual constraints in the character guide.

Decision record: `Efforts/YourProduct/Brand/YourProduct - Default Art Style.md`.

**EMOTIONAL CHARACTER, FULL SCENES, AUDIENCE SETTINGS.** Three standing preferences for every YourProduct image. (1) Any sad, pleading, lovesick or otherwise emotional YourProduct gets AGGRESSIVELY CUTE PLEADING EYES: eyes noticeably bigger than the front reference, huge, glossy and watery, two or three large white shine highlights each, tears pooling on the lower lid, brows tilted up in a pleading arch, a small trembling lip. Exaggerated but on model. Feed `x_System/Attachments/product-character-bible/B07-sad-downcast.png` as an extra image-to-image reference and spell the eye recipe out in the prompt. (2) YourProduct images are FULL ILLUSTRATED SCENES edge to edge, never YourProduct on a white, cream or plain background. The only exception is a transparent asset that was explicitly requested (which also carries no Easter egg stamps). Say so in the prompt; a plain-ground render is a defect, regenerate. (3) MATCH THE SETTING TO THE AUDIENCE'S INDUSTRY. Images made for a campaign, email or prospect use settings from that audience's world, for example moon garden scenes (lunar greenhouse, seed trays, watering robots) for fictional moon gardeners. Regenerate scenes that lack the intended emotion, setting or audience-specific details.

## DEFAULT ART STYLE (P0, subject to owner approval)

Use the approved flat ink reference as the default style, identified as
`herostyle--17-flat-ink` in the style reference collection.

Style reference on disk:
`x_System/Attachments/product-brand-refs/product-default-style-flat-ink.png`
(webp twin alongside it; live copy
https://pages.example/your-page/herostyle--17-flat-ink.webp ,
originating frame `x_System/Attachments/product-superhero-styles-50/17-flat-ink.png`).

What the style is: bold confident brush-inked line of even weight, flat colour
fills with no gradients or 3D shading, sparse hatch marks only where a shadow is
needed, generous negative space, simple readable silhouette, warm off-white
paper-cream ground. Economical and graphic. Never painted, glossy or photoreal.

How it is enforced: `generate_character.py` now feeds TWO reference images by
default, the identity reference (`--reference`, the brand mascot) and the style
reference (`--style-reference`, the flat ink frame), and appends `PRODUCT_STYLE` to
the PRESERVE clause. QA still compares against the identity reference only.
Every new YourProduct character image defaults to this style. Deviating is opt-in:
pass `--style-reference ""` and your own `--style` for a deliberate one-off
exploration (style batches, photoreal tests). Do not silently drift back to the
old text-only look.

If the character has paws and the owner has not approved their geometry, vary pad and toe shape,
size and spacing per batch until the owner approves them. Treat approval of line,
colour treatment and rendering as separate from approval of paw shape.

Decision record: `Efforts/YourProduct/Brand/YourProduct - Default Art Style.md`.

Full prompt template and rationale: `marketing/create/video/production/remotion/product-video/SKILL.md`
("YOURPRODUCT CHARACTER IS REFERENCE-CONDITIONED" P0 rule) and the image skill's
"Brand-Character Reference-Conditioning" section.

## Files

```
character/
  SKILL.md                      (this file)
  scripts/
    character_qa.py             (anatomy/consistency QA gate, reusable)
    generate_character.py       (reference-conditioned generate + QA loop)
```

## How to invoke

### Generate a character image with the QA loop (default path)

```bash
python3 x_System/Skills/marketing/create/image/character/scripts/generate_character.py \
  --scene "YourProduct sitting at a desk reviewing a checklist on a laptop, friendly office background" \
  --out /tmp/product_desk.png \
  --max-tries 4
```

For the upright canonical build (arms with rounded paws, two legs), pass `--body-plan biped` so the QA gate stops rejecting arm paws as human hands; the quadruped setting can incorrectly reject upright poses involving props.

It reference-conditions on `product-v2-fullbody-ref.png` by default, generates,
runs `character_qa.py`, and on any fail (paws > 4, extra limbs, off-model, etc.)
regenerates with a strengthened anatomy clause, up to `--max-tries`. It only
writes `--out` when an attempt passes. On exhausting retries it exits 2 and
prints every attempt's verdict. Override the reference with `--reference` and
the PRESERVE clause with `--preserve` for a non-YourProduct character.

### Run the QA gate standalone on any existing character image

```bash
python3 x_System/Skills/marketing/create/image/character/scripts/character_qa.py \
  --image /path/to/image.png \
  --reference x_System/Attachments/product-brand-refs/product-v2-fullbody-ref.png \
  --character "brand mascot"
```

Prints a structured JSON verdict and exits:
- `0` PASS (anatomy ok, on-model)
- `2` FAIL (paw_count > 4, or other hard anatomy error, or off-model)
- `3` ERROR (missing file, no key, API error)

Verdict fields: `paw_count`, `leg_count`, `eye_count`, `extra_limbs`,
`missing_limbs`, `extra_eyes`, `malformed_face`, `duplicated_or_merged_parts`,
`off_model`, `off_model_reasons`, `other_anatomy_issues`, `reasoning`, and a
`_gate` block with `passed` and the list of `fails`.

Verdict also includes `human_hands_or_fingers`, `malformed_paw_or_limb`,
`has_laptop_or_tablet`, `screen_on_back_of_lid`, and a `_paw_multipass` block
(`strictest_paw_count`, `full_counts`, `crop_counts`, `full_passes_disagree`,
`any_extra_paw_flag`). The `_gate` block carries `strictest_paw_count` and
`single_pass_paw_count` so you can see the multipass vs single-pass divergence.

Flags:
- `--body-plan biped` checks the supplied upright character-bible reference as two arms and two legs, including rounded cartoon paw digits. The default remains quadruped for the original mascot. It preserves all anatomy and off-model failure gates while accounting for approved poses, clothing, occlusion and intentional crops.
- `--expected-paws N` (default 4) sets the hard paw ceiling.
- `--paw-passes N` (default 3) sets the number of independent full-frame paw
  passes (a leg-crop pass is always added on top).
- `--allow-off-model` keeps the anatomy checks but does not fail on off-model
  drift (use when the pose legitimately hides/changes proportions). The paw>4,
  paws-not-hands/malformed-limb, and back-of-lid-screen checks still fire.
- `--model` (default `gpt-4o`) picks the vision model on our key.
- `--json-out PATH` also writes the verdict to a file.

## The generate + QA loop

1. Reference-condition: feed the brand mascot as SOURCE into gpt-image-2 edit
   with PRESERVE clause + scene. No input_fidelity. 2048x1152.
2. Load raw bytes into PIL, assert dimensions, save the attempt. No
   post-production (inherits the base image skill prohibition).
3. Run `character_qa.py` on the attempt against the reference (multipass +
   leg-crop paw count, paws-not-hands/malformed-limb, no-back-of-lid-screen,
   plus the rest).
4. If `paw_count > 4` (strictest of any pass) or any other hard anatomy/
   consistency fail: reject, strengthen the anatomy clause, regenerate. Repeat
   up to `--max-tries`.
5. Accept and write the output only when QA passes. Log every rejected attempt.

## Vision model and keys

The QA check runs on OUR OWN OpenAI key (gpt-4o vision by default), loaded from
macOS Keychain via `x_System/Scripts/get-secret.sh openai-api-key` when
`OPENAI_API_KEY` is unset. Never write the key to disk. Image generation and
vision QA on our own key are sanctioned direct-API usage.

## Regression tests for the multipass gate

Include the following cases in the regression suite:
- Reference mascot `product-v2-fullbody-ref.png` (self vs self): strictest
  paw_count 4, PASS (rc 0).
- Clean four-paw poses: strictest
  paw_count 4, PASS (rc 0).
- A five-paw image with a partially obscured extra paw should fail even
  when the single structured pass undercounts. If the independent
  full-frame passes detect five paws, the strictest count must trigger
  "PAW COUNT 5 > 4 (P0 hard fail)", rc 2. Also check extra_limbs,
  human_hands_or_fingers, and malformed_paw_or_limb. These checks
  provide independent evidence of anatomy defects.
- A legitimate tucked-leg pose (3 visible paws,
  no hand/limb artifact) should pass with `--allow-off-model`.

## Tuning notes / open knobs

- Off-model strictness: the gate currently fails on `off_model`. For action
  poses where a leg is legitimately tucked or hidden, the missing-limb / off-
  model flags can fire on a perfectly good image. Use `--allow-off-model` for
  those, or raise the issue to add a dedicated "pose-aware" mode. The paw>4
  hard fail always stays on.
- Additional checks the owner may want to add: exact eye count must equal 2 as a
  hard fail (currently only flags >2), tail presence/count, ear count, and a
  color-tolerance check on the body colour versus the reference palette.

## Related

- Base image skill: `marketing/create/image/SKILL.md`
- YourProduct video skill (locked reference-conditioning P0): `marketing/create/video/production/remotion/product-video/SKILL.md`
- Brand refs: `x_System/Attachments/product-brand-refs/`
- Parent: `marketing/SKILL.md`

[[Work]]

## Example candidates for character exploration

Use provisional candidates to illustrate
a direction worth exploring further. Keep the face
exploration open. Treat these examples as starting points for
new runs, not as a closed spec, and keep exploring alternatives alongside them.

- DEFAULT candidate:
  `x_System/Attachments/product-adult-face-50/01-A1-smile-subtle.png`
  (large rounded eyes with a defined upper lid, dark pupils with a small
  highlight, thin flat brows, simple thin-line closed smile lifted subtly).
  Live copy: https://pages.example/your-page/adultface--01-A1-smile-subtle.webp
- CHEEKY / personality candidate:
  `x_System/Attachments/product-face-stacks-50/32-C8-restraint-oneraise.png`
  (same body and proportions, heavier lids, one brow raised, knowing closed
  smirk). Use for mischievous, skeptical, knowing expressions.
  Live copy: https://pages.example/your-page/facestack--32-C8-restraint-oneraise.webp

Both share the same body, proportions, palette, line weight and mouth idiom, so
they are two expressions of ONE character, not two characters. Preserve clauses
must pin the eye idiom and the mouth idiom explicitly: no different eye style, no
size or spacing change, no tongue or teeth unless an open-mouth emotion calls for
it.

## P0: Update the character exploration webpage if configured and approved by the owner

EVERY image generated in the character exploration process goes on the page.
Not a selection, not just the contact sheets, not just the keepers: every single
frame, including survivors of a partial or rate-limited run and frames judged bad
or off model. Include every generated image in the exploration archive,
including partial batches. If a run dies at 34 of 50, all 34 go up
in that same turn. Before deploying, audit the page against the set directories on
disk in `x_System/Attachments/product-*` and backfill any set or frame missing from
the page, historical sets included, so the page stays a complete archive of the
exploration.

Whenever a new YourProduct character set or exploration batch is generated (any batch of
variations, scenes, styles, colours, etc.), the run is NOT complete until the live
gallery page is updated in the same turn:

1. Use the configured character exploration page. An example is `src/pages/example-page/index.astro` in
   `__HOME__/Websites/owner-pages` (example URL
   https://pages.example/your-page/).
2. Convert the batch PNGs to webp pairs (420px `-t.webp` thumb + 1024px full) into
   `public/product-character-imgs/` with a unique batch prefix (e.g. `scenes--`).
   Images are served from the site repo, NEVER committed to the vault git.
3. Add a new `<section>` before `</main>` following the existing figure/grid markup.
4. Commit, deploy with `./deploy.sh` ONLY (CLOUDFLARE_API_TOKEN from Keychain
   `cloudflare-api-token` via get-secret.sh if non-interactive), then verify the
   live page is HTTP 200 and the new figure count and sample asset URLs are 200.
5. ALWAYS repost the live URL in the requesting thread, in EVERY reply that
   delivers or updates character work, including replies after a deploy.
   Keep the gallery and its shared link current after
   every update. Each delivery updates the site in the SAME
   turn, and the Discord reply ENDS with
   https://pages.example/your-page/ every time, with no
   exceptions for small batches, follow-ups, corrections or status replies. A
   reply that delivers images without the link is an incomplete turn.

## P0: Portrait and headshot crops must preserve the canonical head-to-body ratio

When cropping the character into a portrait, headshot, avatar or profile picture, the head-to-body
ratio of the PICKED reference frames is part of the character identity and must be preserved exactly.
gpt-image-2 will silently normalise a "head and shoulders portrait" toward realistic human
proportions: it shrinks the head, widens the shoulders, grows the torso and adds arms and sleeves.
That is off-model even when the face, colour and line weight are perfect.

State the ratio numerically in the prompt, do not rely on the word "headshot":
- the head fills roughly 70 to 75 percent of the frame width and the whole upper three quarters;
- the shoulders and chest are clearly NARROWER than the head is wide;
- only the very top of the chest appears, along the bottom fifth of the frame;
- no arms, no sleeves, no full torso, no waist;
- explicitly forbid normalising toward realistic proportions.

QA every portrait frame against the reference ratio by eye before accepting it.
Reject any frame that drifts toward realistic human proportions.

## Azure gpt-image-2 edit endpoint: rate limit and long-run mechanics

Reference-conditioned batches run through the Azure EDIT endpoint:
`POST {endpoint}openai/deployments/gpt-image-2/images/edits?api-version=2025-04-01-preview`
as multipart with fields `prompt`, `model`, `n`, `size`, `quality` and file field `image`.
Response is `data[0].b64_json`, never a URL.

Two things that will stall a 50-frame run if you do not plan for them:

- Start with one in-flight edit and tune concurrency to the deployment quota. Too many
  worker threads can produce `RateLimitReached` 429s. Parse the
  "Please retry after N seconds" value out of the error body and sleep exactly that,
  then retry within the allowed concurrency. Estimate batch duration from
  measured throughput and the number of remaining frames.
- Detached runs using `nohup` or short-lived background shells can terminate
  mid-run. Make the generator IDEMPOTENT (skip any output file that already exists at a
  sane size) and drive it with repeated foreground calls; each call picks up where the
  last one was cut off and costs nothing for frames already on disk.

Style-variation batches: state that ONLY the drawing and rendering style changes, and pin
the palette, pose, expression and proportions in the PRESERVE clause. Without that,
gpt-image-2 drifts the hoodie or fur colour along with the style.

## P0: Pass worker ids as explicit separate arguments, never an unquoted variable

Pass worker IDs separately because the `_run.py` per-batch
driver takes `sys.argv[1:]` as the list of ids, e.g. `v01 v02 v03`. The zsh shell is
NOT bash: it does NOT word-split an unquoted variable on whitespace by default, so a
launch line built like this silently passes the whole id list as ONE argv element
instead of several, and the run dies immediately (`(eval):1: == not found` or the ids
simply fail to match any variant):

```bash
# WRONG: ids is a single string, zsh will not split it into separate argv entries
ids="v01 v02 v03 v04 v05 v06"
python3 _run.py $ids
```

Correct pattern, either works:

```bash
# Right: spell the ids out as separate literal arguments
python3 _run.py v01 v02 v03 v04 v05 v06

# Right: build an array and expand it quoted, which IS split per-element in both bash and zsh
ids=(v01 v02 v03 v04 v05 v06)
python3 _run.py "${ids[@]}"
```

Never quote a whole id list as one string and never rely on unquoted-variable
word-splitting in zsh. If a worker/batch shell script builds ids programmatically,
build an array and expand it with `"${arr[@]}"`.

## Retry path keeps the style lock

When rebuilding a prompt after a QA failure, `generate_character.py` must preserve the
`--style` clause. Otherwise a regenerated frame can drift from the approved flat ink
style even with the style reference image attached. Both prompts come
from one `build_prompt(retry=...)` helper, so the style clause and the
`--style-reference` image are identical on the first attempt and every retry. Verify
without spending credits: `python3 scripts/generate_character.py --scene "..." --out
/tmp/x.png --dry-run` prints both prompts plus a `style_clause_in_retry` boolean.

## Homepage FAQ spot asset brief

The product.example homepage FAQ YourProduct (`/product-character/faq-confused.webp`, 530x640, transparent) is spot art, not a scene. Every replacement:

- shows YourProduct confused or questioning, with question marks above their head
- sits on clean white with no scenery or ground shadow
- matches the slot: full body, centered, facing front, portrait 530:640, readable at 300px on desktop and 150px on mobile
- has no sweater; variety comes from outfit, prop, gesture and pose
- carries its Easter egg on the character (patch, button, print, prop detail), never as a floating paw

Generate at 1024x1232 with the current FAQ art as the identity reference, `--body-plan biped --expected-paws 4`.

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
