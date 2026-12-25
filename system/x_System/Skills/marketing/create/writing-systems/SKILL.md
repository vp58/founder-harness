---
name: writing-systems
description: Living registry of writing systems (post formats, hook shapes and structures from researched winners) for every post under the owner's name. Rotates systems daily, tags each draft with its system through a model judge, records live results per system so winners rise and losers retire, and adds any system the owner shares. Use before writing any LinkedIn, X, Facebook, Instagram, Threads or X Article draft or variation, when the owner shares a new post format or template, or when recording post results.
argument-hint: "list | rotate | tag --system ID --file F | check --file F | record ... | rerank | intake ..."
user-invocable: true
allowed-tools: Read, Write, Edit, Bash
deps: [marketing/voice-lab, marketing/create/linkedin, marketing/create/x-article, personal/daily-content-driver, utilities/api/blotato-api]
version: 1.1
last_updated: 2026-12-16
exportable: false
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin|x|facebook|instagram|threads|article --locked <file of the owner's own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

# Skill: Writing Systems

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand <brand>` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker (e.g., an internal direction to a team member must not be locked as opening copy for a launch draft). Rule every-skill-before-social-post.


Core rule: never write a draft without using a writing system. The daily content workflow should always rotate, test, and show variations across existing and newly added writing systems. Like the video system, it is built to continuously bring in new formats to experiment with.

Same pattern as the video system (`marketing/create/video/registry.json`, `video_system.py`, the Video Lab): one registry, statuses that move on evidence, a scout or intake path for new things, and results that decide what gets used.

## Writing paths: always offered

Storyworthy storytelling should always be offered as one of the available writing paths when drafting for LinkedIn, X posts, X Articles, or other channels.

- **Where the offer comes from:** `voice_lab.py voice` ends every social and longform pack (LinkedIn, X, Facebook, Threads, Instagram, X Articles, blogs, talks) with the writing-paths menu. Every writing skill runs that step first, so every entry point offers the paths. `writing_systems.py menu --channel <c>` prints the same menu alone.
- **Always offered:** systems marked `"offer": "always"` (today Storyworthy, `storyworthy-five-second-moment`) are listed first on every writing channel, then the systems that fit that channel.
- **Picking:** a path the owner names wins. Otherwise the daily rotation picks, and each variation is labelled with its path. When starting a single piece with them, name the paths in one line so they can choose.
- **Layers:** a system with a `layer` file brings it into the pack only when picked: `voice_lab.py voice --channel <c> --system <id>`. The receipt records the path, and the anti-slop judge reads the same layer. Storyworthy's layer is `voice-lab/voice/story.md`; its path rules never change their defaults on other paths.

## The parts

- **Registry:** `registry.json`. One entry per system: what it is, structure, when it fits, source with proof, example, status (proven, testing, experimental, retired), kind (structure or hook are pickable; gate and tool never count as the system for a draft), results.
- **Rotation:** `scripts/writing_systems.py rotate --n 5 --save`. Least recently used first, one system per author before any repeats, at least one testing or experimental system, never the system that led yesterday's set. `--save` writes the day into `history`.
- **Tag gate:** `writing_systems.py tag --system <id> --file <exact text> --channel linkedin|x`. A model judge checks the draft really follows that system's shape (a borrowed first line alone fails; X posts are judged on opening and core move). PASS writes a receipt keyed to the exact bytes in `state/receipts/`. Any edit needs a new tag.
- **Hard check:** `blotato-api/scripts/post.py` refuses the owner's personal LinkedIn, X and Facebook without a writing-system PASS receipt and the anti-slop PASS receipt for those exact bytes.
- **Results:** after a post is live 48 hours, `writing_systems.py record --system <id> --url <live url> --impressions N --engagements N` (numbers from Blotato post analytics or the platform). Then `rerank` writes promote and retire proposals. Proposals only: The owner decides tier moves, as with video.
- **Intake:** when the owner shares a post, template or writing method, run the x-article "reverse-engineer a winning post" read, then `writing_systems.py intake --id ... --name ... --author ... --url ... --what ... --structure "a|b|c" --fits ...` the same turn. It joins rotation as experimental the next day. If it is a checker or a writing model, add it by hand as kind gate or tool.

## Hook evidence: beat the base rate

Source: Analysis of 20 hook patterns across 6,187 posts from 108 large X accounts, 973 viral (16 percent base rate).

- **The idea that holds:** an opener is a winner only if posts that open with it beat the base rate of the same set. Popular is not winning: "The one question" was the most used opener and the worst (6 percent).
- **Where it lives:** `hook_evidence` in `registry.json` (every pattern with hits, posts and the mapped system). `writing_systems.py hooks` prints the table with verdicts: above, likely_above, even, likely_below, below. "Above" and "below" must clear a bound that allows for 20 patterns being tested at once.
- **Generation:** rotation breaks ties toward systems with stronger outside evidence. Above-base openers are hook systems: `will-older-i-get`, `volume-nobody-tells-you`, `will-stat-shock`, `will-changed-my-life-named-system`, `will-hidden-price`, `will-dont-instead`, `volume-if-you-know-this`, `will-everybody-wants`, `will-trend-ride`, `will-asked-n-people`.
- **QA:** `tag` now also names the draft's opener and stores its evidence in the receipt. `writing_systems.py hookcheck --file F` does the same for any hook outside this registry (ad primary text, video first lines, TikTok). A below-base opener ("The one question...", "I used to think...") prints a warning. It is advice, never a block: The owner's own lines and their voice guide outrank it.
- **Results:** `rerank` now proposes promotion only when a system's share of breakout posts (our top quarter) beats the 25 percent base, as well as its median. Outside evidence orders rotation; only our own results promote or retire.
- **Facts stay real:** stat shock needs a sourced number, trend ride a real dated event with a link, "I asked N people" a real count from real records. Never invent one to fit the shape.
- **Not encoded as winners:** "The most [X] thing", "Unpopular opinion", "Confession", numbered promises, exact numbers, the cold open and "How I [result] on [small limit]" sit at the base rate in their own data.
- **Tests:** `python3 x_System/Skills/marketing/create/writing-systems/tests/test_hook_evidence.py`.

## Order for every draft

1. Pick the system from the writing-paths menu (the one the owner names, else rotation). If it has a layer, rerun `voice_lab.py voice --system <id>`.
2. Write the draft from that system's structure with only real, dated facts.
3. `voice_lab.py slop` (anti-slop gate) until PASS.
4. `writing_systems.py tag` until PASS. Read the hook line in its output; on a below-base warning, try an above-base opener unless the line is the owner's own. Steps 3 and 4 pull in opposite directions on purpose: keep the system's shape, lose its slogan wording.
5. Competitor screen, claim ledger, character caps and platform QA as before.
6. Label the variation in the thread with its system name and author.

## Choosing a format

- Use the "How to" playbook for X Articles and long posts. At 1,000 characters, labels such as "unpopular opinion", a "How to" title and a closing checklist can sound formulaic. Preserve the format's structure so it passes the tag gate.
- For short posts, consider failure framing or the build-note format. Apply both gates.
- The builder-diary format needs its copyable steps and a named tool to pass the tag gate.
