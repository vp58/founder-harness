# Thread Revival Sweep (weekly, principle-based)

Weekly job `cx-thread-revival-sweep` (LaunchAgent `com.harness.cx-thread-revival-sweep`, Fridays 10:45 AM, through `run-cron.sh` with `PREFER_AGENT=claude`, Codex fallback).

This sweep has no list of asks that always count as actions. Judge each thread on what is at stake.

## What is at stake

Each post costs the owner attention and trust. A useless post trains them to ignore the threads, which hides the post that matters. Missing a post costs only when something valuable is truly stuck on them alone.

## Principles

1. **Speak only when it helps them.** A post must be worth more than the attention it costs. A thread with an open ask is not a reason to post.
2. **Silence and a closed thread are answers.** If they stopped replying, moved on, or said it is done, the thread is over. Optional asks expire quietly.
3. **Verify at the source, today.** Something counts as blocked on them only if you checked the live source this run and it is still open, still valuable, and nobody else (an agent, a teammate, a default) can clear it.
4. **Stakes decide, not type.** Weigh what is lost if nothing happens: money, a deadline, a person waiting on them, something that cannot be undone. No kind of ask (log in, decide, approve) matters because of its kind.
5. **Bring everything needed to act in one tap.** If you post, the post carries the facts, the link and our pick, read cold with no memory of the thread.
6. **When unsure, stay quiet.** Close or park it. A missed optional ask costs little. A wrong nag costs trust.

## How a run works

1. `x_System/Scripts/safe-pull.sh`, then `cli.py list --status active`. Closed (archived) threads are never read or posted to. Skip threads with activity in the last 3 hours, and threads whose last turn is already a sweep post.
2. For each thread, read the whole thread, then judge it against the principles. Evidence: what they last said, how they reacted to past asks, the stakes, any real deadline, and the live source (every connected mailbox with Sent, Slack, Teams, Attio, HubSpot, Linear, live URLs, as the thread needs). Sent means handled. One read per source per thread; a failed credential is not retried, and a Keychain prompt stops the run.
3. Outcome per thread, by judgment: **post** (rare), **close** (archive with `cli.py archive <id> --reason "<one line>"`, silently), or **leave** (ours to finish, or not yet clear). Write a one-line reason for every post and close.
4. A post leads with what they lose if nothing happens, then the facts, the link and the one-tap action. Under 900 characters, ids or paths. Post with `discord-api/scripts/send_message.py`, then `cli.py append-turn`.
5. At most 2 parallel processes. Never do the unfinished work, never send to third parties, never take a live page offline, no payments, no purchase intent.
6. Write the run receipt (below), log `## [thread-sweep] h:mm AM/PM` in today's daily log with the counts, commit and push. Post a summary to the sweep the owner's channel only if a thread got a post.

## Run receipt

Every finished run, posts or none, writes `x_System/Assistant/logs/thread-sweep-runs/<YYYY-MM-DD>.json` with `finished_at`, counts and the reason line for each post and close. The registered verifier checks it, so a quiet run counts as done and the weekly catch-up never re-runs the sweep.

## Dry run

`SWEEP_DRY_RUN=1`, or "DRY RUN" in the prompt: post nothing, archive nothing, commit nothing. Write the planned outcomes to the job log.

## Proof

`x_System/Skills/automations/convo/scripts/test_thread_sweep_golden.py` holds past sweep posts with example owner reactions. The text check runs every time. `--live` runs the model judge over the set. A change that brings back an action-type list, or lets the judge revive a closed or handled thread, fails.

## Failures

Failures go to the owner's channel through run-cron.sh. Never post failures to the owner's threads.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `cx-thread-revival-sweep` (`routine_type: goal_driven`).

- **Outcome:** Surface genuinely stalled high-value Discord objectives and archive noise so open loops do not die quietly. **Owner role:** CEO (fallback: Operations Lead). **Primary measure:** Stalled open objectives recovered or cleanly closed per week with zero false revivals of handled threads. **Review horizon:** 7 days. **Harm if stalled:** Important initiatives stall unnoticed in older Discord threads.
- **Move:** Audit registered conversation transcripts against live evidence (never resurface handled threads), separate real open loops from finished work, and present concrete next moves.
- **Experiment:** When tuning staleness thresholds or revival ranking signals, log one bounded experiment in x_System/Skills/automations/convo/state/experiments.jsonl (read-only on external channels). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read x_System/Skills/automations/convo/state/active-agent-learning.jsonl and thread replies since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Cross-check conversation files, active task notes, recent sends, and daily logs across up to 3 rounds before calling any objective open.
- **Output:** Post only verified stalled objectives with direct thread links and recommended next moves; stay silent if zero real stalled loops exist.
