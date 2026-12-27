---
name: daily-content-driver
description: Daily proactive content agent. Every morning it picks the best ready post from the content queue, finishes it for every platform, gets the owner's one-code approval to publish it through Blotato (LinkedIn, X, Facebook, owner-blog when the slot has an article), and, once onboarded (paused until then), stages a package for the assistant in #ceo-assist for the platforms we cannot automate (Instagram, Threads). Use when running the daily content driver, or when the owner types the publish code in its thread.
argument-hint: "(no arguments; cron) | redeem NN"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, WebSearch
deps: [marketing/create/writing-systems, personal/daily-content-written, personal/batch-content-publish, personal/content-idea-generation, personal/personal-brand, marketing/post, utilities/api/blotato-api, comms, comms/outbound-consistency, utilities/api/discord-api]
version: 3.2
last_updated: 2026-12-23
exportable: false
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin|x|facebook|instagram|threads --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

# Skill: Daily Content Driver

Goal: publish daily across automated platforms, with an assistant handling manual ones.

## Push the owner to post every day

Keep pushing the owner toward posting daily.

- Every run exists to get one post live today (rule recurring-updates-drive-forward). Lead with the one move: "Type NN to publish" plus the finished post, so their answer is two digits.
- Track the streak: count consecutive days with a live post by the owner (check the live LinkedIn and X profiles, not the queue). Say it in one line: "Streak: N days" or "Last post live: <date>. Today breaks the gap."
- If yesterday's code is still unredeemed, do not stack a new pick silently. Re-show yesterday's post only if it is still true today; otherwise void yesterday's code, say so in one line, and issue today's.
- Never post a recap, a "no change" line or a list of what happened. A run always carries a ready post, because the run never skips (rule never-skip-widen-the-search).
- X Articles use the viral X post design system and ONE header image (10 variations to choose from, not 10 images in the post). Keep X Article styling separate from your blog's design system, if you have one.
- Every finished X Article ships as the package in the X Article skill's "Delivery Standard": 10 header variations, 10 title variations, concrete named section headers (name the exact format/tool/thing, never abstract wrappers like "rule", "opening", or "memo") with no numbering, and a copy-ready paste kit (or a private preview page with copy buttons, if you use one).

## Never write without a writing system

Never write without a writing system. Always rotate, test, and show variations across writing systems.

- Every run starts with `python3 x_System/Skills/marketing/create/writing-systems/scripts/writing_systems.py rotate --n 5 --save`. It picks five systems from the registry (least recently used, mixed authors, at least one still in testing, never yesterday's lead).
- Write one variation per picked system on today's topic. Each one follows its system's structure, uses only real dated facts, passes the anti-slop gate, then `writing_systems.py tag --system <id> --file <exact bytes>`. A draft with no PASS tag is not shown and cannot be published (`post.py` refuses it).
- The thread post shows every passing variation, each labelled "System: <name> (<author>)", plus any held one with the gate that held it. Pick one as the default and issue the code for it, so their answer stays two digits, with "Reply with a number for a different one."
- Two days after a post goes live, record its numbers with `writing_systems.py record`, then `rerank`. Weekly, the post includes one line on which systems are winning, from real numbers only.
- When the owner shares a new post, template or writing method in this thread, add it with `writing_systems.py intake` in the same turn.
- Full skill: `marketing/create/writing-systems/SKILL.md`.

## Write for a stranger

A draft can pass every gate and still confuse a first-time reader. Before drafting any variation, read "Can a stranger follow it, and is it worth their time?" in `marketing/create/reference/post-writing-system.md` and write to all seven points. Two critical rules: raw call or voice-note lines are never pasted in or put in the `--locked` file, and the post must answer its own first line. A writing system's opener that this story can't pay off is dropped for one it can. Choose the default pick on these points, not on which variation passed the gates first.

**Every variation is checked against the source, not only the default.** They can publish any of them, so each one states what happened, who did it and in what order exactly as the source thread records it. Reshaping a story to fit a writing system never moves an event, merges two decisions or adds a thought they did not voice. Before the post goes up, read each variation line by line against the source messages and their times. Example: a draft once reframed an earlier decision as a new product step and reordered events.

## Live stats, every number, read fresh

Stale-stats lesson: an early run cached stats once and left them in the draft and card for 14 hours; live counts later dropped, making the draft wrong.

- Every view, bookmark, repost, like, reply or quote count in a draft or a teammate message comes from `python3 x_System/Skills/utilities/api/x-api/scripts/live_stats.py refresh --file <draft> --out <draft>` (official X API, read time logged). Never type a count from memory, an earlier draft or the thread.
- Before a code is issued or a card is staged, `live_stats.py check --file <exact bytes>` must exit 0. Put the read time in local time in the manifest's Why line.
- Enforced in code, fail closed: `blotato-api/scripts/post.py` re-reads right before publishing, `request_approval.py` before a card posts, and `slack-api/scripts/post_with_gate.py` right before a Slack send. A count above the live value, or behind it by more than 1 percent, or a failed read blocks with a plain reason. A changed number is a new draft: rerun the anti-slop and writing-system checks and issue a new code.
- New tracked posts go in `x-api/state/tracked_posts.json`; every read is in `x-api/state/stat_reads.jsonl`.
- Prefer count-free or rounded wording ("almost 600 people saved it") for a post that may wait days; exact counts age the moment they post.

## Anti-slop gate, every draft, every revision

Anti-slop lesson: a rewrite reached approval with a cliché contrast opener ("Not X. It is Y.") and was flagged as AI slop.

A rewrite can fail where the first draft passed, so every version is checked and a failed check stops staging.

- Every text that goes out under the owner's name (LinkedIn, X, Facebook, plus Instagram and Threads copy for the assistant) runs `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py slop --channel linkedin|x --file <exact bytes>` after EVERY revision, before a code is issued or a card is staged. Exit 0 means PASS. Exit 3 means FAIL or HOLD: rewrite, then rerun.
- The gate is a judge, not a phrase list. Two independent model samples read how the whole post sounds; either FAIL vetoes. Its known tells ("not X, it is Y" contrasts, staged reveals, triads, aphorism closers, rhetorical question endings, "here is what I now believe" lists, grandiose abstractions, slogans) are examples only.
- Enforced in code: `blotato-api/scripts/post.py` refuses any publish to their personal LinkedIn, X or Facebook without a PASS receipt for those exact bytes. A changed byte needs a new PASS.
- The fix for a FAIL is plainer writing: what they built, what broke, what they changed, in their first-person voice. Never patch one line and keep the slogan structure.

## Why this exists

The pipeline already writes one draft a day (`content-candidate-builder`, 6 PM, skill `personal/daily-content-written`) and already auto-publishes approved slots (`batch-content-publish`, 8:55 AM). Drafts can accumulate in `pending_review` without an explicit daily approval prompt. This agent closes that gap. It takes a shot every day: it picks the post, finishes it and puts one publish code in front of the owner, so publishing is one reply.

## Schedule and surfaces

- LaunchAgent `com.harness.daily-content-driver`, daily 8:15 AM, through `x_System/Assistant/scripts/run-cron.sh daily-content-driver` (subscriptions only; run-cron handles the Claude to Codex fallback and the allowance guard).
- Discord thread (if you use Discord): your configured article-ideas thread (`<thread-id>`, as set in USER.md). Every post begins with the exact line `DAILY CONTENT DRIVER` followed by today's date. The end-asset check `job-verify.d/daily-content-driver` greps for it.
- Assistant handoff is off until the owner enables it. If you have an assistant and turn it on, send their package to your configured assistant channel (for example, in Slack) only as a staged Approve card (step 5).

## Hard rules

- **Never publish under the owner's name without their approval of that exact post** (`personal/personal-brand`: "Never auto-publish. Every post requires explicit approval."). Their approval is the two-digit code for the exact manifest, typed in the Daily Content Driver thread. No code, no publish.
- When the owner is launching something, add an item about it, following that product's own copy rules.
- YourCompany brand and copy rules apply.
- No em dashes. No title line on social posts. No thread numbering on X. Character caps from `marketing/create/reference/character-limits.md`.
- Never link pages.example or the private vault from a post.
- No spend, no paid ads, no DMs. Never drive Instagram, Threads or any Meta surface through a browser: the assistant posts those by hand once onboarded (step 5), and nobody does until then.
- Never repeat yesterday's post. A run with nothing publishable still delivers: widen the search (rule never-skip-widen-the-search), and if every queued slot fails, write a fresh post from today's `content-idea-generation` note.

## Daily run (cron)

1. Sync the vault with `x_System/Scripts/safe-pull.sh`. Read `x_System/Skills/personal/daily-content-written/_queue.json`, today's and yesterday's daily logs, and this thread's last post (to avoid repeats and see whether yesterday's code was redeemed).
2. **Next up comes first.** If a queue slot has `next_up: true`, the owner picked that topic themselves (explicitly queued as next up). Write today's piece from its working doc, in the formats its notes name, instead of finding a new topic, and follow its notes on publishing (drafts only means no code in step 4). Every voice, writing-system and anti-slop gate still applies. After the drafts are shown, set `next_up: false`. With no such slot, carry on: **rotate writing systems first** (see "Never write without a writing system"): `writing_systems.py rotate --n 5 --save`, one tagged variation per system. Then **build today's post with the article-ideas content system**. Follow `marketing/create/x-article/SKILL.md` "Idea generation: reverse-engineer a winning post": find today's winning X post, or use template A (default "How to"). Write five new titles with outlines and LinkedIn hooks in that structure (plus an artifact-post variation for any title a cleared Artifact Bank entry fits, per `marketing/create/reference/artifact-post.md`; drafts only while LinkedIn is text-only), save them to `Efforts/Work/Create/x-article-ideas/<date> Batch.md`, pick one and finish it. Screen every topic and the final bytes with `scripts/competitor_screen.py`. Re-verify every factual claim against live sources. Queue slots in `_queue.json` are a fallback only, and pass the same screen. When the owner rejects a draft or asks for more versions, build the variation set per `marketing/create/linkedin/SKILL.md` "Variation sets use the proven formats" (formats A to D, labelled by source, ranked, anti-slop gate last); never reword the rejected draft.
3. **Finish it per platform** from the slot's working docs, then run the anti-slop gate on every platform text (see above) until each one passes: each configured platform you use (e.g. LinkedIn personal profile, X, Facebook, plus a blog article if you publish one and the slot has one). Run the pre-publish character check and the platform-format QA from `marketing/post/SKILL.md` and `utilities/api/blotato-api/SKILL.md`. LinkedIn is text only (`marketing/create/linkedin/SKILL.md` P0): no image on that post. For X and the other platforms, confirm the image exists, is non-zero and has the right dimensions, and has a public URL.
4. **Issue the publish code.** Write the manifest (slot id, each platform, account, exact text bytes, image URL, publish time "on redeem") to `x_System/Assistant/logs/cx-chat-headless/daily-content-driver-<date>-manifest.txt`, then run `python3 x_System/Assistant/scripts/approval_code.py issue --manifest-file <path> --label daily-content-<date>`.
5. **Assistant package (optional, off by default).** Do not build or stage this card unless the owner has turned on assistant handoff and configured an assistant channel; otherwise skip this step. When enabled: Build an Instagram caption (up to 2,200 chars, 3 to 5 hashtags, no links in body) and a Threads post (up to 500 chars) from the same post, with the image link (shared with your team via your file-sharing tool, e.g. Google Drive). Stage one approval card (if using Slack) with `request_approval.py --channel-id <thread-id> --no-wait --send-operation slack_post --slack-channel <assistant-channel-id> --slack-token-keychain-account slack-user-token --task "Efforts/Tasks/Jobs/Job - daily-content-driver.md" --gate-json <outbound-consistency gate JSON>`. The message opens with a fresh, direct ask for help with today's post (the prior-context judge blocks repeated openers), thanks them at the close, gives the exact captions and the image link, says to post on the owner's Instagram and Threads once the LinkedIn post is live (link to follow in the thread), and asks them to reply in the thread with the live links. Under 200 words. Run the `comms` and `outbound-consistency` checks first. If staging fails, report the exact error to #errors and in the post; never paste the Slack text without a card.
6. **Post to the thread** (`send_message.py --channel-id <thread-id>`), scannable:
   - Line 1: `DAILY CONTENT DRIVER <Weekday, Month D, YYYY>`
   - Line 2: the push: streak or gap line, then "Type NN to publish".
   - The five titles with one-line lenses, and which one is drafted next.
   - Today's variations, one per rotated writing system, each labelled with its system and author; the default pick first.
   - The exact LinkedIn post (text only), the exact X post, the X image link.
   - `Type NN to publish to LinkedIn, X and Facebook.`
   - One line on Instagram and Threads: whether assistant handoff is off (step 5) or, if enabled, that the assistant's approval card is staged below.
   - Backlog line: pending count, stale count marked today.
7. Update the queue (stale marks, `today_pick` note on the slot), refresh `Efforts/Tasks/Jobs/Job - daily-content-driver.md` Current state, log under `[daily-content-driver]` in today's daily log, commit and push.

## Redeem flow (the owner types the code in the thread)

1. `approval_code.py redeem NN`. If it fails, say so and stop.
2. Set that slot `status: approved`, `scheduled_at` = now (UTC) in `_queue.json`, then run `python3 x_System/Skills/personal/batch-content-publish/run.py` so the existing publisher posts it. Publish Facebook with `blotato-api/scripts/post.py --platform facebook` using the exact approved bytes.
3. Verify each live URL at the end asset (load it, HTTP 200, post text present). Reply in the thread with the live links and a screenshot of the LinkedIn post. If assistant handoff is enabled (step 5) and the assistant's card is live, post the LinkedIn link in that thread only through a new staged card.
4. Log the GTM ledger row (`marketing/gtm-ledger/scripts/log_activity.py`), log and commit.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `daily-content-driver` (`routine_type: goal_driven`).

- **Outcome:** Keep the owner publishing high-signal daily organic content across LinkedIn, X, Facebook, Instagram, and Threads with rising audience engagement. **Owner role:** CEO (fallback: the person who handles content, if you have one). **Primary measure:** Verified published posts per week and per-platform engagement rate. **Review horizon:** 7 days. **Harm if stalled:** Founder distribution goes dark and inbound awareness drops.
- **Move:** Rotate 5 writing systems (`writing_systems.py rotate --n 5 --save`), screen against YourProduct competitors (`scripts/competitor_screen.py`), pass voice and anti-slop checks on every variation, finish the winning multi-platform package, and issue one two-digit publish code (`approval_code.py`). Assistant handoff stays off until the owner enables it; a run without an assistant card is complete. Never post a recap or skip a slot.
- **Experiment:** When testing a writing system, hook structure, or topic pillar with uncertain engagement lift, log one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never publish without the owner's two-digit code. Name YourProduct publicly only with the owner's approval.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, `_performance_guidance.json`, and every reply in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; adjust writing-system weights after two repeated results.
- **Discovery:** Search current trending X posts, inbox ideas, content trackers, and performance summaries by signal nature for up to 3 rounds, expanding from winning angles and audiences, and record newly productive sources.
- **Output:** Post only to the owner's channel beginning with `DAILY CONTENT DRIVER` and today's date, leading with streak or gap, the one publish move (`Type NN to publish`), and direct links. Keep all publish-code, competitor-screen, and no-spend gates unchanged.
