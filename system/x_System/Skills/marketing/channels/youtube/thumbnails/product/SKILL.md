---
name: product-youtube-thumbnail
description: Make YouTube thumbnails for the YourProduct channels (@yourproductai and YourProduct Demos) in the channel's house style. Generated YourProduct character art (product-image skill, reference-conditioned, judged) on flat YourProduct azure, with a huge condensed white headline on the left, one yellow accent word, and optional speech bubble holding the real channel logos. 1280x720 JPEG under 2 MB. Use for any YourProduct video thumbnail.
user-invocable: false
allowed-tools: Read, Write, Bash
version: 1.4
last_updated: 2026-12-26
---

# Skill: YourProduct YouTube Thumbnail

Review existing channel templates and the character guide before generating new artwork. Use generated character art instead of composited video frames.

## About the customer first

Make each thumbnail specific to its intended audience. Avoid interchangeable savings claims. The words name the customer the video is for and the picture shows that customer's world. A general video says "AI agent for small business". This outranks every older note here that favours a number, a time or a stake. The language channels enforce it in code (`automation/product-everywhere-languages/customers.json`).

## House style (use the owner's live channel as a reference, if available)

Reference the channel's approved integration thumbnail.

- **Background:** one flat saturated azure, about `#0376F7`. No gradient, no scene.
- **YourProduct:** full body, bipedal, white rolled-sleeve shirt, charcoal trousers, navy belt. Right 40 percent of the frame, nearly full height. Direct eye contact with the viewer and one clear gesture (point, thumbs up, phone held up, arms folded).
- **Headline:** 2 to 4 words over 3 lines, huge white condensed grotesk (Anton), left aligned, filling the left half. One accent word in yellow `#FFD60A` is allowed.
- **Logos:** follow `Efforts/YourProduct/Brand/YourProduct - Channel and App Icon System.md` (current official marks only, one era, fixed order text, Gmail, Slack, Teams, then Meet; tile on colour, bare in a white bubble). Files: `yt-thumbnail-assets/icons/`, read through `compose_thumbnail.logo()`. Check icons against current official marks before reusing older assets.
- **Nothing else:** no URL, no wordmark, no small text.

## Format freedom

The house template above is a starting point, not a limit. Every round includes formats outside it: a full cinematic scene with YourProduct acting in a moment from the video, an extreme close-up, a split or before and after frame, a phone or inbox screen as the hero, a meeting grid, an object such as an ID badge, a different colour world, little or no text. Brand elements stay fixed in every format: YourProduct on model from judged art, the icon system, the YourProduct azure and yellow, Anton for headlines. Layouts for these live in `scripts/wide_formats.py`.

## Steps

0. **Wide idea round first.** Before any render, brief GPT-6.3 Astra through Codex on the subscription (check `codex_allowance.py check` first; never a metered key): `python3 __HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py codex <job-name> exec --model gpt-6.3-astra -c model_reasoning_effort=high --sandbox read-only -i <contact sheet> -i <channel ref> -i <earlier attempts> -o out.json - < brief.txt`. Give it the story, the frames, the house style, YourProduct's character rules, the icon set and the owner's words. Ask for 30 ideas different in kind, each scored for phone clarity, curiosity, promise fit, feed distinctiveness and makeability, plus a shortlist of 6 with exact render directions. Keep the list of 30 for the owner.
1. From the shortlist, pick 4 to 6 distinct hooks. Reuse judged YourProduct art when the pose matches; render new poses only where needed.
2. For each, fill a `product-image` direction (`marketing/create/image/product/SKILL.md`): plain azure studio backdrop, YourProduct right side, left 55 percent empty, no text, no logos. Example directions: `examples/*.json` here.
3. Render: `python3 x_System/Skills/marketing/create/image/product/scripts/product_scene.py generate <dir.json> --out x_System/Attachments/YourProduct/<set>/art-<name>.png`. Only judge-passed renders (files without `.rN`) ship.
4. Compose: `scripts/compose_thumbnail.py` `build(art, lines, out, colors=..., bubble=...)`. It crops YourProduct from the flat backdrop, places them right at full height, sets the Anton headline sized to fit, and draws the logo bubble.
5. QA: contact sheet at 320x180 (phone feed size) beside the live channel thumbnails; type readable, YourProduct face readable, no clash between bubble and type. Under 2 MB. Then a blind ranking by an independent model (`claude -p --model sonnet`) of the finalists plus the previous best, letters shuffled. Show only finalists that beat the previous best.
   Layouts to test include a large face crop with a short headline, a night-and-day split showing elapsed time, a prominent verified figure, and a headline with an icon bubble. Compare these against a brand-only headline and an icon-only layout. Test whether a specific number or time improves the ranking.
6. Deliver 3 to 4 with a pick. Add the batch to the YourProduct character gallery (`marketing/create/image/SKILL.md`). Applying a thumbnail on YouTube is a change the owner approves with a code (or does by hand in YouTube Studio when the channel is not connected).

## Assets

`x_System/Attachments/YourProduct/yt-thumbnail-assets/` (gitignored): Anton.ttf (OFL) and imessage, gmail, slack, teams PNGs, from the yourproduct-web integration icons and official SVGs.
