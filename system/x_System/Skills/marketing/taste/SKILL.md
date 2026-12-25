---
name: taste
description: Taste system. Whenever the owner asks for a creative asset, the calling skill shows them variations (A, B, C) and their pick is logged as evidence about the techniques that made each one; the system promotes winners, retires losers, absorbs new outside design techniques safely, and guards against one house look. Also the taste checkpoint called from inside another creative workflow (video, image, page, deck, ad, thumbnail and so on). It never ships, publishes, deploys or delivers anything. It returns a verdict and fixes to the calling skill, which applies them, re-runs its own final QA and ships. Websites and pages (any property listed in brands.md), videos, images, YourProduct character art, decks, one-pagers, two-pagers, ads, thumbnails, comics and social images. Loads the property's own brand system from its canonical docs, scores the asset against a 10-point anti AI-slop rubric plus brand fit and medium checks on real screenshots or sampled frames, and returns PASS or FAIL with exact fixes. Use as a checkpoint step inside any creative or design skill, or when asked "does this look good", "taste check", "de-slop this", "review the design", "is this on brand".
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
version: 3.7
last_updated: 2026-12-23
exportable: false
metadata:
  source_post: the original post

---

# Taste Gate

Core goal: one taste skill that websites, videos, images, and other creative assets run through, understanding the themes and brand systems of each site.

One gate, every medium, every property. It judges the finished asset the way a viewer sees it, not the code that made it. It never holds brand rules itself: it loads them from each property's canonical docs through `brands.md`, so a brand change in one place reaches the gate automatically.

## The taste system

Core feedback loop: whenever a creative asset is requested, present multiple variations, ask the reviewer which one they choose, and log that choice as feedback data on what works and what does not.

Taste is a ledger of evidence, not a checklist. Every way of making work better (an outside skill, a rule, a prompt method, a model) is a **technique** with a card in `registry.json`. Techniques earn their place by winning the owner's picks. Video workflows stay in the video registry and writing rules stay in the voice lab; taste reads them and never copies them.

### Variations and the pick (every creative ask)

When the owner asks for any creative asset (page, image, video, deck, ad, script), the calling skill:

1. Runs `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium <web|image|video|deck|script|ad> --property <property> --job "<job>" --caller <skill>` (add `--level flagship` for flagship work). It returns three slots, already shuffled and blind:
   - **champion:** the best-proven technique for this job (on an existing site, always the site's own system)
   - **challenger:** the technique with the most upside that is least tested here
   - **explorer:** something new or less tested, or the bare model with no technique (the monthly baseline). This is the "one slot in three for something new" and it is the **novelty slot**: it comes with a `direction_seed`, a style family described in words (least recently used first, `references/families.json`). Build it from those principles. It ignores their learned leans and must look like nothing we made before.
2. Makes one variation per slot: same brief, same facts, same model, and **a different idea in each**. First write each idea in one sentence without the audience or product; two that say the same thing means one is replaced. A new persona, photo, colour, layout or wording on the same idea is not a variation. When a design is already in play, each variation tests one conversion lever (proof, offer, who chooses, length, focal point, urgency, the ask) and changes whatever components that test needs, while the core concept stays recognisable. Same parts with new bullets is too little; nothing left of the concept is too much. Parts an agent or critic added, such as a YourProduct face row, are never fixed. If they name a number, make that many, whatever the slot count. They must also differ on at least two of layout family, type roles, density and technique. Then a reviewer on another model, not told the intent, names each idea and compares every pair; any "same idea" pair is remade. Only when they ask to restyle one chosen idea does the idea stay fixed.
3. Runs the anti-convergence check on the three stills: `taste.py converge --medium <m> --property <p> <still A> <still B> <still C>` (add `--brand-slot <champion still>` on an existing brand). It remakes every variation the check flags. See "Outside references and anti-convergence" below.
4. Runs its own QA and the taste checkpoint (below) on each.
5. Runs the bar check on each still (`judge.py bar`, see "The bar" below) and shows all three side by side in the thread, labelled A, B, C, with no technique names, and asks: **"Which one do you pick? (A, B, C, or none)"**
6. When they answer, records it: `taste.py pick --run <run_id> --choice <A|B|C|none|tie> --note "<their words>" --link <message link> --image <still of the picked one>`. Then it finishes and ships the picked one under its own rules. If they change their mind later, run the same `taste.py pick` again with the new letter: only the latest pick of a run counts toward the stats, and the earlier rows stay in the log as history.

**Skip variations** when they ask for exactly one version, for content-only edits, for unattended crons (Quick level), and for pure text with no creative choice. Variations never add an approval round: showing the options and asking which one IS the delivery.

**Flagship work** (homepages, launch videos, paid ad sets, anything they call flagship) is a tournament: three full candidates, the top two each redone on their own judge notes (never blended, two redo rounds at most, round zero kept), then the final pair, and they pick.

**More than three candidates?** `scripts/judge.py prefilter <images...> --keep 3` sorts them down with the blind AI judges. One time in five it swaps in a judge-rejected candidate, unlabeled, so their picks audit the judges.

### Learning

- **Ledger:** every pick is one row per winner and loser pair in `data/ledger.jsonl`. Calibration-app picks arrive through `taste.py sync` from the results sheet. Only variation picks move tiers. Calibration picks never do.
- **Auto-promotion with notice:** after at least 8 of their picks, a technique whose win rate is clearly above even moves up a tier, and one clearly below moves down. They get a Discord notice with a one-line undo (`taste.py undo <id>`). Video tiers stay with the video registry: taste posts a proposal with the evidence.
- **Judges as pre-filters only:** `judge.py` runs Claude and Codex blind, both orders. They never pick a winner or change a tier. They are scored against their calibration picks (`judge.py calibrate`) and count as trusted only after 30 or more pairs at 70% agreement.
- **Calibration sitting:** https://pages.example/your-page<set-id>/ (38 pairs: 30 website pairs and 8 film pairs, about 20 minutes, 4 repeats to measure their own consistency, and a "Neither is good" answer that sets their bar). Picks save to the results sheet. Build the set with `scripts/build_reference_set.py` (outside references). The pool rules are in the next section.

### Outside references and anti-convergence

Lesson from an early calibration sitting: a pool built only from past internal work risks anchoring new designs to the same look. Ranking only past internal pieces also fails to ensure any of them meet a high external bar.

- **Calibration pools are mostly outside work.** At least 80% of the images in any set are outside references (`config.json` `calibration`). Our own work is at most 20%, and only as "ours against an outside one" pairs. `build_reference_set.py` refuses to build a set that breaks this.
- **The pool lives in `references/catalog.json`.** One row per reference: source link, medium, style family and five traits (palette, type, density, imagery, mood). `scripts/capture_references.py` takes the stills at human pace, one tab, read only. An agent looks at every still and sets `status: approved` before it can enter a set. Stills live in `x_System/Attachments/taste-references/`, never git.
- **Films are in the pool.** Include film pairs in calibration sets using single frames from outside films on the makers' official channels, paired with your own past videos when available. Film rows use `medium: video` and ids starting `film-` or `ownv-`. Take one frame per film with `yt-dlp` and `ffmpeg`, one film at a time, from the official channel only. Add a new medium to a live set with `scripts/extend_set.py`.
- **Widen the pool, never narrow it.** Add outside work from any medium (sites, films and ads, images, posts, gallery picks, new releases) as catalog rows. Pair like with like. Retire a set after one sitting so they never rate the same references twice.
- **Reference picks are direction, never templates.** `taste.py directions` turns their picks into trait leans, for example "dense beats airy" or "serif beats sans". The output has no reference names, links or images. No maker is ever given a calibration reference to copy. A lean needs 5 or more decided comparisons, applies to the champion and challenger slots at most, and never beats a brand system.
- **Past-work picks are relative only.** A win inside a set of our own work means "less weak", never "good". Those rows are marked `counts_for_tier: false` and `quality_bar: false`. They never promote a technique and never define the bar. "Neither is good" answers and our-page-against-outside pairs measure the bar.
- **Anti-convergence check:** `taste.py converge` compares each candidate still with our past work (shipped stills, picked variations, past videos, our live pages), with every calibration reference, and with its sibling variations. It returns `DISTINCT` or `REMAKE` plus a novelty score to the caller. A flagged explorer or challenger is remade. The champion on an existing brand is exempt from the past-work flag only. It is a coarse layout and colour check, so it catches near-copies, not subtle sameness: the sameness alarm and their picks cover the rest.
- **Log what ships.** After the caller ships, it runs `taste.py shipped --image <still> --medium <m> --property <p>` so later work is checked against it. `taste.py pick --image` logs the picked variation the same way.

### Interpreting calibration sittings

A rapid sitting completed in a few seconds per pick with no "Neither is good" answers should be read as fast first reactions, even if repeat pairs are consistent. Live numbers: `taste.py directions` (`data/directions.json`).

- **Leans toward:** `taste.py directions` highlights visual traits that win consistently across decided comparisons (for example, showing real product UI or high-contrast craft).
- **Leans away:** traits that lose consistently across decided comparisons are flagged as weak directions, while traits with only a few comparisons (e.g., 3) remain too small to call.
- **Our pages against outside ones:** own-vs-outside pairs benchmark current live properties honestly against top external references.
- **No "Neither" answers.** A sitting without "Neither is good" answers sets no floor for the bar; the bar must still come from explicit feedback and variation picks.
- **Void unfair video pairs.** Comparing a designed title card against a random single frame of an outside film (such as a raw screen recording or a dark live-action shot) is invalid. That kind of mismatch measures frame choice, not quality. List voided pairs in `config.json` `calibration.void_pairs` so `taste.py directions` excludes them, and never cite them as meeting the bar.
- **Rules that came out of it:**
  - A film frame in any pair, set or bar check is a hand-picked hero frame of a designed moment (title card against title card, product moment against product moment). An agent looks at every frame before it enters a set. `references/bar-frames.json` follows the same rule.
  - A repeated pair counts once in the leans. The repeat only measures their consistency.
  - A sitting that averages under 5 seconds a pick with no "Neither" answers is a weak signal: leans stay advisory, and the next set has fewer pairs (20 at most).
  - Retire each completed set (`config.json` `calibration.retired_sets`) and build a new one from fresh references before another sitting.

### The bar: significantly better than our past work

Quality bar: treat past internal designs as the baseline to beat, and design the skill to produce significantly stronger work than all of them.

The goal is a step change in quality, not a better ranking of what we already make.

- **The bar is outside best-in-class work.** Our past pages, videos and images are the thing to beat. They are never the target, the template or the starting layout.
- **Only brand tokens carry over.** On an existing brand, the logo, colors, fonts, product look and P0 rules stay. Composition, layout, art direction and pacing start from zero on every job. "The site's own system" in the champion slot means those tokens, not a past layout.
- **No champion counts as good yet.** Wins from relative past-work sets do not prove absolute quality. Treat every slot as unproven until the owner says a pick is genuinely good.
- **Bar check before they see it:** `python3 x_System/Skills/marketing/taste/scripts/judge.py bar <still> --medium <m> [--against <the past piece it replaces>]`. Blind judges compare the candidate with outside work at one size, both orders. `below` means remake once, then show it with the result stated plainly. `not below` never means good enough.
- **"None" is a full answer.** The pick question always offers it: "Which one do you pick? (A, B, C, or none)". On none, the caller ships nothing, records `taste.py pick --choice none`, and makes a new set from new directions.
- **Video and ads: style frames first.** Settle the look in three still frames, run the bar check, show them, and render the video only from a frame they picked.
- **Prove every upgrade.** A change to the design skills is shown as before and after on at least three real past pieces, with the blind results and their limits, on a private preview page. For example, remake three representative past pieces, publish the blind before-and-after comparison on a private preview page, and list the test's limits on the page.
- **Log proof picks and record inferred direction.** Record which proof frames pass the bar and which do not as a standard taste run. When summarizing why a winning proof frame worked (for example, making true-scale data the centerpiece instead of decorative product cards), label it explicitly as an agent's inference rather than the reviewer's words. Once a proof frame passes, render a short motion proof from it before committing to full production.
- **The judges are easier to please than they are.** AI judges frequently rate weak internal frames above strong outside references. Judge results are reported as evidence. Only their pick sets the bar.

### Guards against one house look

- **Explorer slot is never zero.** One in three is always the novelty slot, with a direction seed from a style family we used least recently.
- **Anti-convergence check on every variation set** (`taste.py converge`, section above).
- **Outside references set the bar,** not our past work (section above).
- **Sameness alarm:** `taste.py sameness` flags a property when over 70% of its last 20 winners came from one technique, or winning images look too alike.
- **Monthly bare-model baseline:** every 30 days the next set in each medium includes the bare newest model with no technique. If it keeps winning, the techniques it beats get demoted by the normal rule.
- **Start fresh switch:** `taste.py fresh --medium <m> on` ignores champions and learned rules for that medium (brand and P0 rules still apply). `off` to return.
- **Kill switch:** set a medium's `mode` to `off` in `config.json`.

### Absorbing new techniques

When the owner sends a link to a new design skill or system: fetch it with the `integrate` skill, then `python3 x_System/Skills/marketing/taste/scripts/absorb.py <github-url> [--medium web]`. It clones to `~/.local/share/harness/taste-quarantine/` pinned to one commit (outside every skill load path), runs nothing, security-reads every file, splits it into technique cards, flags duplicates, and writes an adoption report to `intake/`. Add `--register` to enter clean cards as Experimental. The next variation set in that medium tests it in the explorer slot, and their pick is its first evidence. Never run an outside installer or launcher. See `marketing/web-design/anti-slop/SECURITY.md`.

### Weekly job

`com.harness.taste-system-weekly` (Fridays 9 AM, `run-cron.sh`, `scripts/weekly.sh`): sync calibration picks, auto-promote with notices, sameness alarm, monthly baseline flag, judge calibration. It posts to the taste thread only when something changed or an alarm fired. Failures go to #errors through run-cron.sh.

## The taste checkpoint

## Role: a checkpoint, never the shipper

Boundary rule: taste must not ship assets itself; it runs as a checkpoint inside a calling workflow (such as video) and hands control back to that workflow for final QA and shipping to avoid ownership conflicts.

- **Taste is a step inside the calling workflow.** The video, image, page, deck, ad or thumbnail skill calls it at its own taste step, then takes control back.
- **Taste never ships.** It never delivers to the owner, posts, publishes, deploys, uploads, adds a Video Lab entry or decides that a flawed asset goes out. Those steps belong to the calling skill.
- **The calling skill owns final QA and shipping.** After taste returns, the caller applies the fixes it accepts, re-runs its own final QA, and ships under its own rules.
- **The caller's rules win every conflict.** If the caller's QA is stricter (for example video's fail-closed delivery gate), the caller's rule decides. Taste never downgrades, overrides or replaces a caller gate.

## Handoff contract

**Input from the caller:**
- the rendered asset or its capture paths (screenshots, frames, PDF pages)
- property and medium
- the caller skill path, and any QA receipts it already has (taste reuses them, never re-runs them)
- any intentional-choice notes (a deliberate rule break the caller made on purpose)

**Output back to the caller:**
- verdict: `PASS` or `FAIL`
- each defect as one line: what is wrong, where (URL plus viewport, timestamp, slide or crop), and the exact fix
- the captures the verdict used
- the one-line verdict text for the caller's delivery message: `Taste: PASS` or `Taste: FAIL, open: <defects>`

**Then the caller:**
1. applies the fixes it accepts and re-renders
2. optionally calls taste once more (max 3 taste rounds in total)
3. re-runs its own final QA on the final asset
4. ships or holds under its own rules, and puts the taste line in its delivery message

## When it is called

- **From inside the caller,** after the caller's build and its own medium checks, and before the caller's final QA and ship step.
- **Callers:** `marketing/web-design`, every `marketing/websites/*` skill, `eli5`, `marketing/create/image` (and `image/character`), `marketing/create/video`, `pitch-deck`, `pitch-deck-typed`, `one-pager`, `two-pager`, `flyer`, `diagram`, `meta-ad`, `comic-pages`, `instagram`, `linkedin`, `tiktok`, and the YouTube thumbnail skills.
- **Skip only** for pure text deliverables with no visual, or a content-only edit inside an existing page that changes no layout. This skill holds the one skip definition.
- One pass by default (speed rule). It never adds an approval round with the owner.

## Steps

1. **Name the property and medium.** Property: any property listed in `brands.md` (for example, YourCompany or YourProduct), or "new or none". Medium: page, video, image, deck or doc, ad, thumbnail, social.
2. **Load the brand system.** Open the property's row in `brands.md` and read every linked source it lists (tokens, fonts, colors, character rules, voice rules). Read them fresh. Never judge brand fit from memory.
3. **Capture the asset as a viewer sees it** (skip any capture the caller already passed in).
   - Page: screenshot the preview URL at 1440 px desktop and 390 px mobile, full page plus first screen. Use gstack `browse` (`gstack` skill) or the site skill's own screenshot script. Include every interactive state the page has (tabs, hover cards, open menus), per the YourProduct page parity checklist in `~/Websites/yourproduct-web/AGENTS.md`.
   - Video: reuse the caller's frame stills and contact sheets when it has them. Otherwise run `python3 x_System/Skills/marketing/taste/scripts/sample_frames.py <video> --out <scratch-dir>`.
   - Image, deck, doc, thumbnail: read the actual rendered file (PNG, PDF pages via `pdftoppm`, slide exports). Never the prompt or the source HTML alone.
   - Screenshots and frames go in the session scratch dir or `x_System/Attachments/`, never git.
4. **Score the rubric.** Open `rubric.md`. Score each of the 10 anti-slop checks, the brand-fit checks for this property, and the medium checks for this medium. Each check is PASS, FAIL or N/A, with the frame or screenshot that shows it. Brand docs and intentional-choice notes override the generic anti-slop checks.
5. **Check the owner's taste log.** Read `feedback.md`. Any past correction that matches this property and medium is a hard check. A repeat of a logged correction is an automatic FAIL.
6. **Verdict.**
   - PASS: zero FAIL on brand fit and on logged feedback, and at most one minor anti-slop FAIL.
   - FAIL: anything else.
7. **Return to the caller.** Hand back the output in the handoff contract above and stop. Taste does not apply fixes, re-render, run final QA, deliver or ship. The caller does.
8. **Learn.** When the owner gives a new taste correction on any asset, append it to `feedback.md` in the same turn: date, their exact words, the source link, what it applies to (property, medium), and the check it implies. If it is a P0 rule for one medium, also add it to that medium's skill. Method: Emil Kowalski's `learn-taste` (`marketing/web-design/anti-slop/emil-kowalski/learn-taste/SKILL.md`).

## Which upstream skill to call for a deeper look

The gate owns the verdict. For a hard case, borrow one specialist, not all of them (`marketing/web-design/anti-slop/SKILL.md` has the full router):

- Web critique: Impeccable `critique` and `audit` references (`anti-slop/impeccable/`).
- Interface rules, file and line level: Vercel Web Interface Guidelines (`anti-slop/vercel-web-design-guidelines/`).
- Grounding a screen in real product patterns: Anti UI Slop (`anti-slop/anti-ui-slop/`, free playbooks, no account).
- Small details: Make Interfaces Feel Better (`anti-slop/make-interfaces-feel-better/`).
- Motion: Emil Kowalski `review-animations` (`anti-slop/emil-kowalski/`).
- Fake product UI that looks fake: rebuild with Stageshow (`anti-slop/stageshow/`) in the product's real tokens.
- Existing auditors that stay as sub-checks: `utilities/design-auditor`, gstack `design-review`.

## Rules

- **Brand systems win.** Upstream anti-slop advice ("take aesthetic risk", new fonts, bold palettes) never overrides a property's own system. Distinct choices are for new properties and new page types only.
- **Judge the end asset.** A passing script, a clean build or a good prompt is not evidence. Only the rendered pixels are.
- **Never copy brand rules into this skill.** Link them in `brands.md`. If a property has no brand source, the gate says so in its report and judges against the property's live site.
- **No new spend, no sign-ups.** The gate uses only free local tools.
- **Taste never ships.** It never delivers, publishes, posts, deploys, uploads, sends or changes a live page. The calling skill owns final QA and shipping. All send, live-page and payment gates still apply.

## Files

- `rubric.md`: the 10 anti-slop checks, brand-fit checks, medium checks.
- `brands.md`: one row per property, links to its canonical brand sources.
- `feedback.md`: The owner's taste corrections, dated, quoted, linked.
- `scripts/sample_frames.py`: video frame sampler and contact sheet (ffmpeg).
- `config.json`: mode per medium, variation count, promotion rule, judge settings, sameness thresholds, kill and start-fresh switches.
- `registry.json`: one card per technique (37 seeded). Video cards are read live from the video registry.
- `data/ledger.jsonl`, `data/runs.jsonl`, `data/promotions.jsonl`, `data/judge.jsonl`, `data/state.json`: the evidence.
- `scripts/taste.py`: the engine (variations, pick, sync, stats, promote, undo, sameness, baseline, fresh, health, register, directions, converge, shipped).
- `scripts/judge.py`: blind pairwise AI judges (pair, prefilter, calibrate, bar).
- `references/bar-frames.json`: outside film frames the bar check uses for video and ads.
- `scripts/absorb.py`: quarantine, security read and adoption report for outside techniques.
- `scripts/build_reference_set.py`: builds the 30-pair calibration set from the outside reference pool (current).
- `scripts/capture_references.py`: takes the first-screen stills of the catalog references.
- `scripts/extend_set.py`: adds another medium (film stills, images, posts) to the active set without rebuilding it. `extend_set.py --medium video --prefix f`.
- `scripts/build_calibration_set.py`: the first, past-work-only set builder (Video Lab stills). Kept for the record. Do not use it for a new sitting.
- `references/catalog.json`: the outside reference pool with families and traits. `references/families.json`: style families as principles in words, the source of direction seeds.
- `calibration/pairs-key.json` (first set, past work) and `calibration/pairs-key-<set>.json` (outside sets): what each calibration image is (never sent to the browser).
- `data/directions.json`: the current trait leans. `data/own_outputs.jsonl`: stills of what we shipped, for the anti-convergence check.
- `intake/`: adoption reports.

## Related

- `marketing/web-design/SKILL.md` and `marketing/web-design/anti-slop/SKILL.md`
- `marketing/create/video/SKILL.md` section 3 "Ratings and taste"
- `marketing/create/image/SKILL.md` QA checklist


## Changelog













