---
name: product-image
description: The YourProduct layer above the image skill. Every image of YourProduct (blog heroes, social kits, ads, decks, emails, comics, thumbnails, video keyframes) starts from a filled scene direction that states what YourProduct is thinking, their emotion, face, gaze, attention, sitting or standing, posture, body language, each paw, their height against the people and objects in the room, where everyone else's attention is and how the interaction works. A builder refuses to compile a prompt until every field is filled, the render runs through the reference-conditioned character path with the anatomy gate, and a two-sample scene judge checks the image against the direction, including physics (nothing floats).
argument-hint: [direction.json] [output-path]
user-invocable: false
allowed-tools: Read, Write, Bash
version: 1.0
last_updated: 2026-12-07
---

# Skill: YourProduct Image (scene direction layer)

Principle: every YourProduct image prompt must make the character bible and full scene direction explicit, rather than leaving details for the model to invent.

This skill sits ABOVE two existing skills and replaces neither:

- `marketing/create/image/SKILL.md`: provider, keys, no post-production, base QA, gallery rule.
- `marketing/create/image/character/SKILL.md`: reference-conditioned render, four-paws anatomy gate, flat-ink style lock.

What this layer adds is direction. A YourProduct image is a moment in a story with a character who thinks and feels, not a mascot pasted into a room. If the prompt does not say it, the model invents it, and it invents pet framing, blank stares and floating pens.

## When to use

Every YourProduct character image, in every context. Other skills that draw YourProduct (blog hero, social kit, meta ad, comic pages, YouTube thumbnail, nightly helper, video keyframes) fill a direction and call `product_scene.py`, instead of writing a free-text `--scene` for `generate_character.py`.

Exempt: the official avatar and logos (never regenerated), and an explicitly requested transparent cutout (still fill the YourProduct fields; set `people: []`).

## The scene direction (every field required)

Template: `python3 scripts/product_scene.py template`. Worked example: `examples/office-standup-handoff.json`.

**The moment**
- `moment`: what just happened and what happens next. The thought, face and body all follow from this.

**YourProduct's inside**
- `product.thought`: one line in their voice ("Three of these are overdue a week, she'll want those first.").
- `product.emotion`: emotion plus intensity.
- `product.facial_expression`: eyes, brows, mouth and ears, each named.

**YourProduct's attention**
- `product.gaze`: the exact thing their pupils point at. "The viewer" only when the shot calls for camera contact.
- `product.attention`: what they are tracking in the room and why.

**YourProduct's body**
- `product.stance`: one of standing, sitting, walking, leaning, kneeling, other. Always upright on two legs.
- `product.posture`: spine, shoulders, head angle, weight, and what they stand or sits on.
- `product.body_language`: what the pose says and how.
- `product.left_paw`, `product.right_paw`: what each paw-hand does or grips.
- `product.outfit`: dressed for the scene. Never a sweater or knitwear.

**YourProduct's scale and place**
- `product.scale`: their height against named people and objects in THIS room.
- `product.position`: where they are in the room and in the frame.

**Everyone else**
- `people[]`: for each person, role, position relative to YourProduct, stance, posture, gaze, `attention_on_product` (how and why they attend to them, or not), expression, and what each hand does. Use `[]` for no people.
- `interaction`: who leads, what passes between them, and how the peer framing reads.

**The world**
- `setting.place`, `setting.audience` (match the audience's industry), `setting.time_and_light`.
- `props[]`: every object with its `support` (on a surface, fixed to a wall, or in whose paw or hand). This is the physics check. If you cannot say what holds it up, it does not go in.
- `camera.shot`, `camera.angle`, `camera.composition` (where the eye goes first and second).
- `easter_egg`: the integrated paw print or mascot silhouette and where it hides (`marketing/create/reference/product-easter-eggs.md`).

Optional: `purpose`, `size` (default 2048x1152), `extra_avoid`.

## Scale canon (default, confirm with the owner)

Character Bible V2 fixes their body (about 2.4 heads tall, head 40 percent, torso 33 percent, legs 25 percent). Those proportions make them small. The first renders proved it: asking for "head at an adult's shoulder" made the model stretch their legs into a human body. So the canon follows the proportions:

- Standing next to a standing adult: the top of their head reaches about her chest.
- Standing beside a seated adult: the top of their head is about level with her eyes, so they talk face to face.
- A standard desk top sits at about their waist.
- Never stretch their legs or body to make them taller. Peer framing comes from eye contact and posture, not height.
- People never reach down to them, carry them, or hand them things like a pet.

Each direction still states the scale for its own room, against named people and objects.

## What the builder bakes in

`product_scene.py build` puts these in front of the direction on every prompt, so no caller can forget them:

1. Character Bible V2 identity: bipedal, proportions as numbers, face, ears, colours and limbs exactly as the reference sheet, adult professional. Source: https://pages.example/your-page/
2. The flat ink style in words (no artist names), full scene, no text or logos.
3. Physics: nothing floats, nobody on a desk or table, chairs grounded, two arms and two five-fingered hands per person.
4. The scale canon above.

It refuses with exit 2 and a list of every gap when a field is missing, too short, vague ("happy", "standing", "n/a"), when `product.scale` names no body part or object, or when the direction contains banned content (sweater, all fours, collar, leash, petting, bow tie, cape, floating, artist names, banned YourProduct copy). A negation ("no sweater") passes.

## Commands

```bash
S=x_System/Skills/marketing/create/image/product/scripts/product_scene.py
python3 $S template > direction.json          # blank direction
python3 $S check direction.json               # exit 2 lists every gap
python3 $S build direction.json               # the compiled prompt
python3 $S generate direction.json --out x_System/Attachments/<set>/<name>.png
python3 $S judge direction.json --image <existing.png>
```

`generate` does, per round (default 3 rounds):

1. Compile the prompt from the direction.
2. Render through `character/scripts/generate_character.py` with the V2 identity reference (`product-brand-refs/product-v2-fullbody-ref.png`), the style reference, `--body-plan biped`, and its anatomy gate (paws, hands, limbs, lid screens), up to `--max-tries`.
3. Run the scene judge: Claude on the subscription (`claude -p`, Read tool), two independent samples, veto first. It checks bipedal, stance, posture, gaze, attention, each person's attention, expression and emotion, paws, scale, interaction, physics, no pet framing, Easter egg, no text, full scene, held-object orientation (a screen or list faces whoever reads it; no mirrored marks) and structure logic (fences enclose, gates can open). Any fail in either sample fails the round.
4. On fail, feed the judge's fixes into the next round. On pass, copy the image to `--out` and write `<out>.direction.json` with the direction, the exact prompt and both verdicts.

5. Hero images (site pages, blog heroes, ad keyframes): after the scene judge passes, run the design-model review before shipping: `python3 scripts/astra_review.py <image> --context "<what it is for>"`. Astra (GPT-6.3 Astra, Codex subscription, behind the allowance guard) checks physical and logical errors: held-object orientation, paws, reversed text, perspective, construction. A blocker means fix and re-run; no verdict means not approved. Then look at the image yourself at full size.

## Held objects face their reader

Check that a held screen faces the character meant to read it (`held_object_orientation`). Check that a fence cannot be bypassed and a gate is separate from its post (`structure_logic`). Directions for a held screen say which way it faces ("screen toward YourProduct, the viewer sees its back").

The judge never falls over to a paid API. If it cannot answer, the image is not accepted (exit 3). Rule: subscription-only-no-consumption-fallback.

## No paper checklists or clipboards

Paper checklists make the character look low-tech. No YourProduct image shows a paper checklist, clipboard, printed list or paper form, held, on a desk or on a wall. Any list or task shows on a laptop, tablet, phone or monitor. `product_scene.py` refuses a direction that names one (a negation like "no clipboard" passes), adds a NO PAPER line to every built prompt, and the scene judge fails any image with paper (`no_paper` check).

## No coffee for YourProduct

**If the owner's mascot is an animal that should not have them, keep coffee, tea, espresso drinks, cocoa and chocolate away from them.** Show drinking water in a clear glass or a bowl. If the character has a no-coffee rule, make clear that any coffee belongs to a person. Avoid references or storyboard frames that show the character with a mug, because models copy them. Only change existing assets with the owner's approval. `product_scene.py` refuses a direction that puts a mug or coffee in their paws, adds a no-coffee rule line to every built prompt, and the scene judge fails any image that breaks it (`no_product_coffee` check).

## No overlays on YourProduct images

Rule: ship social images as clean artwork without overlay text boxes, the character itself is the branding.

- **YourProduct is the branding.** Every YourProduct image you compose for social (banners, headers, covers, post images, featured cards, stories, video call backgrounds) ships as the clean art only. No text panel, tagline, caption box, logo, logo pill, wordmark lockup or product.example URL sits on top.
- **Exceptions need the owner to ask.** Add an overlay only when the owner asks for one on that asset. The profile photo frame ring is a frame, not an overlay, and stays.
- **Composing for a platform means crop only.** Fit the clean render to the exact pixel size with a cover crop or a native per-aspect render. Keep faces, YourProduct and the key prop inside the platform safe zone, and keep the profile photo spot free of anything important.
- **Rebuild from the clean source.** If an old asset carries an overlay, re-compose it from its text-free render. Never inpaint a box out when the clean render exists.
- **Words go in the post, not the picture.** Taglines and lines belong in the post copy or the kit Doc.
- **Exception: content posts that carry an argument.** Social images accompanying a blog post or launch piece should reflect the post's core themes, such as why YourProduct was built. These images carry one exact line from the source piece, lettered into the generated art as part of one coherent image (never a pasted box or overlay on a finished render), large enough to read at feed size, spelled exactly and checked letter by letter. One idea per image; the set covers the piece's themes. Profile, banner and cover art stays clean.
- **Two sets per launch or blog post, one per brand.** Make a YourProduct set for the YourProduct accounts, styled like the YourProduct launch video (soft lavender and periwinkle gradients, glassy product UI cards, geometric sans with one periwinkle accent line, the round YourProduct avatar tile, YourProduct flat and upright). Make a separate YourCompany set for the YourCompany accounts, styled like the post's YourCompany blog hero (cream, white, brand blue and charcoal only, black-and-white photo people, one flat blue circle or rounded shape, Manrope-style headlines, YourProduct the only coloured thing in the photo). Use the real launch video frames and the real blog hero as the style references. Never use the same template for both sets.
- **Variety check, every batch.** Before generating, plan the set so that no two images share both a background treatment and a layout. Mix the leads: some type-led, some product-UI-led, some scene-led, some with YourProduct large, some with only their avatar. Vary background (light gradient, bold gradient, dark, solid brand colour, white, split), composition (left text right art, top text bottom art, centred stack, full-bleed photo panel) and type scale. After generating, put the whole set side by side on one contact sheet and look for siblings. Regenerate any image that reads as the same template as another before delivery.

## Social covers are generated at their native ratio

Rule: generate social cover images natively with the image model rather than drawing them with code.

- **Generate every cover with the image model.** LinkedIn banners, X headers, Facebook covers and YouTube channel art come from `image_provider.py` (abstract) or `product_scene.py generate` (YourProduct character). Never draw a cover with code: no SVG, Pillow shapes, canvas or vector redraws, even for "abstract" sets of blue, eyes or paw prints.
- **Render each platform at its own ratio.** One render per platform, composed for that shape: X 3072x1024 (3:1), Facebook 2688x1024, YouTube 2560x1440. Never crop or stretch a 16:9, square or portrait render into a cover.
- **LinkedIn is 4:1, past the model's 3:1 limit.** Render at 3:1 with the prompt keeping the top and bottom eighths plain sky or ground, then trim only those bands. Say so when delivering.
- **Safe zones go in the prompt.** LinkedIn, X and Facebook: the profile photo covers the lower-left, so the left third stays quiet and the subject sits right of centre. YouTube: the whole subject sits inside the centre band (middle 60 percent of width, 30 percent of height).
- **Downscale only to the exact pixel size** (1584x396, 1500x500, 1640x624, 2560x1440). No text, no overlays (rule above).
- **QA.** Character covers pass the anatomy gate and the two-sample scene judge. Abstract covers pass a two-sample judge for text, safe zone, edges, flat style and on-model eyes. Reference runner: the Team YourProduct kit cover scripts (`x_System/Assistant/logs/cx-chat-headless/7dcf18e4_covers_*`).

## Social images board with Hide

Publish image batches to a private review page with a persistent Hide control so rejected images stay hidden.

- **Board:** If you use the social review board, keep it private and noindex. List social batches newest first, with one Hide button per image and a "Show hidden" switch with Unhide.
- **Automatic build.** If you use owner-pages, `owner-pages/scripts/build_product_social_board_page.py` runs inside `./deploy.sh` and reads the running gallery: every gallery section from the top down to `monday-blog-social`. So a batch added to the top of the gallery appears on the board at the next deploy. Nothing else to do.
- **Remembered for every device.** If you use the ratings sheet integration, hides post to a backend API endpoint backed by an append-only log in the `board_hides` tab of the configured ratings sheet. It only accepts hide or unhide of an image id the board lists. Ids are the gallery file names, so new batches never shuffle what is hidden.
- **Read before every YourProduct batch:** `data/board_hides.json` and the board-hides block in `feedback.md`, refreshed hourly by `scripts/board_hides_sync.py` (called from `kit_ratings_sync.py`). A hidden image is a dislike: never reuse its scene, layout or line. Turn a clear pattern into a dated lesson by hand, never from hides alone.

- **Keepers.** Treat unhidden images as keepers after review only if the owner has approved that convention. Otherwise, require explicit approval for each keeper. Status per image (kept or hidden, keyed by image id, with line, shape, look, suggested use and Drive link) lives in `data/board_decisions.json`. If you use Drive, file keepers in the owner's designated folder for approved images, with one subfolder per look, a contact sheet and a team index sheet. If you use a launch list, match its tab structure in the index. The board shows a green Keep badge from `owner-pages/scripts/data/product_board_keeps.json`. To add a later round: move or upload the new keepers into the same folder, append to both files, redeploy. Hidden images are never deleted.

## Kit review and ratings

- **Pointing grows fingers.** "One paw toe pointing" came back as a human index finger in all three rounds. Direct an open round paw raised toward the target instead. The builder now says so on every prompt.
- **Office clothes grow human legs.** Shirt and trousers pulled YourProduct toward a tall human body. The builder now states "no long human legs, legs a quarter of their height, short trousers to match", and the judge checks proportions.
- **Judge calibration.** The first judge failed tiny placement differences (which row a paw sat level with). It now fails only what a viewer would notice. Golden pair: the accepted example passes 2 of 2; the v1 round 3 render (pointing finger, long legs) fails on paws, proportions and scale.
- **The judge is strict on purpose.** It also caught a thick book where the direction said a thin folder, and a second monitor the direction excluded. Keep directions concrete so its checks stay meaningful.

## After the render

- Look at it yourself before delivery. Judges miss things.
- Taste checkpoint per `marketing/taste/SKILL.md`.
- Add the batch to the gallery in the same turn (https://pages.example/your-page/), per the image skill.
- Deliver the image with its filled direction, so the owner can see what was intended and what to change.

## The owner's ratings: read before every YourProduct batch

Organize candidate assets on a private review page with persistent Hide and thumbs-up/thumbs-down controls so preferences guide future batches.

- **Review page:** a private, noindex review page (https://pages.example/your-page/) with one card per source image and its social sizes inside. Votes and hides require authentication, saved per device. They are stored in an append-only ratings log sheet.
- **Before any new YourProduct batch,** read `feedback.md` and `data/kit_ratings.json`. Liked images are approved for the kit and are the style anchors to build from. Disliked images are never recommended, reused or used as a reference. Turn a clear pattern (a theme with several thumbs down) into a dated lesson under "Lessons from ratings" in `feedback.md`.
- **Sync:** If you enable hourly sync, LaunchAgent `com.harness.product-kit-ratings-sync` runs `scripts/kit_ratings_sync.py`. It rewrites the auto block in `feedback.md`, writes `data/kit_ratings.json`, and keeps the kit's "Liked picks" Drive folder of shortcuts in step with the thumbs up.
- **New kit batch:** if you use the Drive integration, after the batch lands in the kit folder, run `scripts/kit_review_build.py` (rebuilds the catalog, thumbnails and page from the live Drive tree), commit owner-pages, run `./deploy.sh`. Thumbnails stay gitignored. If you maintain a separate YourProduct gallery, update it as well.

## Team social kits

- **Frame YourProduct full body, always.** The anatomy gate counts four paws, so a waist-up shot or YourProduct seated behind a desk fails every try with "missing legs" (all three rounds of an accounting scene). Set `camera.shot` to full body with both feet in view, and put their chair beside the desk, not behind it. Wide banners and headers are cropped from the full-body render afterwards.
- **Fewer fiddly hand details pass more often.** Directions that pin each person's hand to a named object failed `people_attention` and `paws` on small misses. Keep paw and hand lines to what the story needs.
- **The checker's lap rule matched "laptop".** Fixed with a word boundary.

## Adventure scenes

- **Adventure scenes pass fast.** Twelve YourProduct Time scenes (office job turns into a wild adventure, back on time) passed 9 of 12 on the first pass, mostly in one round. Scenes with no people, or one seated person, avoid the standing-adult scale fight.
- **The model wants camera contact on solo walking shots.** Two rounds failed because YourProduct looked at the viewer, not the path. For a solo hero shot, direct a cheeky look at the viewer instead of fighting it.
- **A bracing paw on a shelf grows a thumb.** Direct a free paw swept back for balance instead of gripping a prop.
- **Set the banner crop per image.** A 4:1 LinkedIn crop of a 16:9 render shows under half its height. Set the vertical focus per scene so their face and the key prop both stay in the band, and check every crop by eye. Tall action (YourProduct standing on a chair over lava) cannot fit both; the 3:1 X header can.
- Use the approved character and story reference for continuity, for example `Examples/Clockwork Orchard Story Guide.md`.

## YourProduct inside someone else's video style

When integrating YourProduct into an existing video, match that video's art style rather than keeping the default 2D comic style. When the owner asks for this on a named video, that video's look replaces the flat ink style for that batch only.

- `product_scene.py generate` locks the flat ink style, so render through `image_provider.py` with three references: the scene frame, a second frame showing a character in the video's style, and the V2 identity image marked "identity only, never drawing style". Spell out "no black outline, no flat cartoon fill".
- Get one good frame first, then make the variations as edits of it ("change only this"). Fresh renders drifted to photoreal or pixel blocks, and a steep overhead angle turned a vehicle into a different model.
- Seated poses with an arm stretched back grow a third arm or a dark lump for a paw. Give each paw a visible job, such as the wheel or the door, and zoom in on both.
- `character_qa.py` is blocked by the subscription-only guard. Check every image at full size and get an independent subagent review.

## Adoption

Callers that draw YourProduct move to this layer. Workers already mid-run finish on their current path; their next run adopts it.

- Fill in directions for each new YourProduct launch blog header set.
- Fill in directions for each new YourProduct team social kit batch.
- Fill in directions for `meta-ad`, `comic-pages`, `youtube-thumbnail`, `nightly-helper` and video keyframes when working on them.

## Related

- Character Bible V2: https://pages.example/your-page/
- `Efforts/YourProduct/Brand/YourProduct - Default Art Style.md`, `Efforts/YourProduct/Brand/YourProduct - Imagery Guidelines.md`
- Easter eggs: `marketing/create/reference/product-easter-eggs.md`
- Parent: `marketing/create/image/SKILL.md`

## App and channel icons

Any app, channel or meeting icon in a YourProduct asset follows `Efforts/YourProduct/Brand/YourProduct - Channel and App Icon System.md`: current official vendor files from `x_System/Attachments/YourProduct/yt-thumbnail-assets/icons/` only, never drawn by a model, fixed order and one treatment per row.
