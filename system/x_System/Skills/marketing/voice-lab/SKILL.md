---
name: voice-lab
description: The one entry point for writing as the owner (voice_lab.py voice loads their voice guide first, routed by channel) plus measuring and improving their voice from their real edits. Saves every draft next to the version that went live, scores the edit rate, runs a Claude judge (top 3 fixes, max 3 rounds, sealed edit predictions) and writes a weekly learning report. Use for every LinkedIn, X, blog and email draft written in the owner's voice.
user-invocable: false
allowed-tools: Read, Bash
version: 2.0
last_updated: 2026-12-14
---

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand product` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker (for example, a brief or direction to an agent must never be copied into a post opener). Rule every-skill-before-social-post.


# Voice Lab

Idea source: Nat Eliason's draft and judge pipeline (their edit rate fell to 3% once the voice was measured, not hand-written).
Script: `x_System/Skills/marketing/voice-lab/scripts/voice_lab.py`. Data: `x_System/Assistant/voice-lab/` (private).
Nothing in this skill sends, posts or publishes. Every send and publish gate still applies.

## Voice first: the one entry point

Every piece written in the owner's name starts with one command, before any other step of any writing skill:

`python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel <channel> [--locked <file>] [--task <label>]`

- **What it prints:** the full voice pack for that channel, their guide first and marked AUTHORITATIVE, then the measured layers, real pieces that went out under their name, and their locked lines. It ends with a VOICE RECEIPT id, valid 24 hours, logged in the voice-lab ledger.
- **Routing (earlier files outrank later ones):**
  - linkedin, facebook, instagram: `Atlas/Reference/Writing as Owner.md`, `voice/core.md`, `voice/linkedin.md`, plus their real posts.
  - x, threads: the guide, `voice/core.md`, `voice/x.md`, plus their real posts.
  - blog, article: the guide, `voice/core.md`, `voice/blog.md`.
  - Every social and longform pack ends with the writing-paths menu (`writing_systems.py menu`), Storyworthy first. `--system <id>` picks a path and loads its layer (for Storyworthy, `voice/story.md`); the anti-slop judge then reads the same layer.
  - story (aliases speech, talk, toast; also rewrites of `Atlas/Stories` notes): the guide, `voice/core.md`, `voice/story.md`.
  - email: `comms/email/VOICE.md` (the email source of truth), then the guide, `voice/core.md`, `voice/email.md`.
  - slack, teams, chat: the guide, `voice/core.md`.
  - customer-story, product-brand: `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md` (and the customer-stories reference). These are not in their voice.
- **Locked lines:** their own words from the thread and lines they approved, one per line in a file. Raw speech from a call or voice note is source material, not a locked line, until they approve it as copy. Locked lines ride in the pack and in the receipt. The checker may never fail them.
- **Order of authority:** (1) their locked lines and their own words, (2) their voice guide and their real writing, (3) writing systems, templates and the generic AI-tell list. A checker that disagrees with the guide reports a guide conflict; it does not get to rewrite them.

How it is enforced (not just instructed):
- `voice_lab.py slop` refuses to judge without a fresh receipt for the same voice family (exit 4, HOLD), and judges against the full pack, not a summary.
- A PASS counts only if it was voice-backed (`slop_receipt_ok` requires the receipt and the pack hash).
- `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without that voice-backed PASS.
- `discord-api/scripts/send_message.py` refuses a social copy block (LinkedIn, X, Facebook, Instagram, Threads heading between separator lines) that they would paste themselves without a voice-backed PASS for its exact bytes. First-comment and link blocks are exempt.
- Email drafts: `create_html_draft.py` and the send gate run `email_voice_judge.py`, which calibrates on `comms/email/VOICE.md`.
- Tests: `scripts/test_voice_first.py` (offline, no model calls).

## Per piece (every LinkedIn, X, blog or email draft in the owner's voice)
1. Pick a stable id, for example `linkedin-2026-10-30-build-vs-buy`.
2. After drafting: `voice_lab.py capture --id <id> --channel linkedin|x|blog|email --stage draft --file <draft>`.
3. Judge: `voice_lab.py judge --id <id>`. Apply only the 3 fixes. Keep any `[YOUR TAKE: ...]` placeholder for the owner. Recapture the revised draft and judge again, at most 3 rounds. Round 1 also seals the edit predictions; never show them to the owner.
4. Show the draft to the owner as usual.
5. When it goes live or is sent: `voice_lab.py capture --id <id> --stage final --file <final> [--url <live url>]`, then `voice_lab.py reveal --id <id>`.

## Anti-slop gate
- `voice_lab.py slop --channel linkedin|x --voice-receipt <id> [--locked <file>] --file <exact bytes>`: refuses (exit 4, HOLD) without a fresh voice receipt. Two independent judge samples read the post against the full voice pack and return PASS or FAIL with flagged quotes. Either FAIL vetoes. PASS writes a receipt keyed by the sha256 of the exact stripped bytes in `x_System/Assistant/voice-lab/slop-receipts/`.
- `voice_lab.py slop-verify --file <bytes>` exits 0 only when a PASS receipt exists for those bytes.
- Judge-based by design (rule against rule bandages): known tells are examples in the prompt, never a blocklist.
- Enforced at publish time by `utilities/api/blotato-api/scripts/post.py` for the owner's personal LinkedIn, X and Facebook. Every path that drafts under their name runs it after every revision, before a code or card.

## Corpus and word list
- `voice_lab.py corpus` rebuilds the per-channel corpus (voice-note transcripts, stories, published posts, every captured final).
- `voice_lab.py banlist` bans only AI-tell words the owner has never used.

- History pull (read-only, GET only): `python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py --list-posts --out x_System/Assistant/voice-lab/corpus/raw/blotato_posts.json`. Run it before `corpus`.

## Weekly loop
- `voice_lab.py weekly` writes `x_System/Assistant/voice-lab/reports/Voice Lab Weekly <date>.md`: edit rate per channel, prediction hit rate, and proposed rules that held across 3 or more pieces.
- Proposed rules go to the owner. A rule lands in `voice/` only after they approve it.

## Voice files
- `voice/core.md` shared core, plus `linkedin.md`, `x.md`, `blog.md`, `email.md` layers.
- `voice/story.md` story layer: the Storyworthy five-second-moment method. One writing path, not a default. Loaded only by `voice --system storyworthy-five-second-moment` or the story route (talks, toasts), always below their guide. Its path rules apply only on that path. Matching writing system: `storyworthy-five-second-moment` in `marketing/create/writing-systems/registry.json`. Canonical style guides (`Atlas/Reference/Writing as Owner.md`, `comms/email/VOICE.md`) stay authoritative.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `voice-lab-weekly` (`routine_type: goal_driven`).

- **Outcome:** Continuously sharpen the owner's multi-channel voice models from real edits and published posts so drafted copy needs fewer human rewrites. **Owner role:** CEO (personal). **Primary measure:** Weekly edit rate per channel and voice-prediction hit rate trending in the right direction. **Review horizon:** 14 days. **Harm if stalled:** Drafted emails and social posts drift robotic and force the owner to rewrite them by hand.
- **Move:** Fetch latest published posts read-only, run voice_lab.py corpus, banlist, and weekly, and turn repeated edit patterns into concrete approve/reject rule proposals for the owner.
- **Experiment:** When testing a proposed voice rule or slop check before permanent adoption, log one bounded experiment in state/experiments.jsonl (never edit voice files or rules without the owner's approval). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read state/active-agent-learning.jsonl and replies in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Inspect Blotato posts, sent emails, Slack edits, and prior voice receipts across up to 3 rounds to catch emerging drift.
- **Output:** Post a concise summary starting with 'VOICE LAB WEEKLY' plus date, edit rate, hit rate, and approve/reject rule questions to the owner's channel.
