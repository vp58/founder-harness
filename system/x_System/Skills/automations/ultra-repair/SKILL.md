---
name: ultra-repair
description: Repair direct Google Flow/Veo video and Colab GPU automation for the owner on the local host until both work end to end. Stop at exact approvals, never act for third parties.
user-invocable: true
allowed-tools: Read, Grep, Glob, Bash, Edit, Write
deps: [thinking/proactive-skill-design, thinking/principle-first, automations/subscription-router, utilities/browser-access, security/credential-access, marketing/create/video, utilities/api/discord-api]
version: 1.1
last_updated: 2026-12-21
exportable: false
---

# Ultra repair
Goal: iterate daily until both automation routes pass end-to-end verification.
Load thinking/proactive-skill-design first.

## What is at stake
Leaving an available tool idle stalls production. Misreading access can duplicate a submission, expose files or cause charges. Require actual usable results without widening permissions or spending extra.

## Active-agent contract
Goal-driven (goal_driven). Owner: personal automation maintainer for the owner. Score 0–2 verified routes. Daily at 10:17 AM Eastern on the local host via com.harness.ultra-repair and run-cron.sh ultra-repair. Stop finished lanes. No polling-only updates. Source of progress: state/moves.jsonl and state/experiments.jsonl here. Job note: Efforts/Tasks/Jobs/Job - ultra-repair.md.

## Workflow
1. Read the last run, experiments, current Job note, and replies since the last check in the linked thread via utilities/api/discord-api. Use replies for context, not authorization. Only an authenticated the owner instruction in the managed thread can approve an exact gated action; an unattended run must never infer an approval. Mark outcomes used, failed, corrected or still_running. Confirm owner and outstanding items. Check for other workers or pending receipts before acting. No duplicate attempts.
   - Before work run scripts/check.py and use only outstanding lanes. A missing or invalid proof means reconcile, not resubmit. Match the previous run ID, local moves, remote results and report delivery receipts; resume only missing steps. A late error after delivery never permits a repeat. If effects are unclear, hold that action.
   - Check current eligibility using ROUTER_BACKGROUND=1 python3 x_System/Assistant/router/route.py worker-order --job ultra-repair --needs ',' from vault root and model-for --launcher cursor --job ultra-repair for Cursor. Compare with the launch selection and current included-model policy. If excluded, unknown or mismatched, stop before effects. Never force a model, buy credits or launch another worker. Only the central runner may fall back on proven zero effects.
2. For each unfinished route run a new safe repair or experiment, not just a report. Check live state, installed supported interfaces, then current official docs in up to three rounds. Log coverage, new evidence and what changed. Change one variable at a time. If blocked on a human step, complete other local work including validators, fixtures, adapters or tests. Do not keep repeating an unchanged failed method. No recursive delegation.
3. Flow: use utilities/browser-access (one tab, no killing, copying sessions, changing flags or login prompts). Check profile availability before check_web_sessions.py --ultra. A busy profile is not expired. Verify the owner's authorized account, direct Flow access, exact model and included headroom. Do not confuse NotebookLM, Higgsfield or a developer API with Flow. Follow marketing/create/video/_contracts/paid-generation-preflight.md. No trial submission without a separate exact approval. Only count a real downloaded, decoded, visually checked clip from Flow through the reusable route and verified no extra spend.
4. Colab: use security/credential-access. Locate the installed official Colab CLI, checking ~/.local/bin/colab if applicable. Check version and help offline; avoid all calls that can prompt. No ADC or mail-scope expansion, browser login, plaintext credentials, uploads, compute reservations, payments or consent from this job. Investigate least-privilege supported access and test offline. After separate attended authorization and approved live work, verify a genuine GPU calculation and returned result from the reusable route, covered by the subscription, with session shutdown confirmed. Never use other machines' credentials.
5. Keep the image route intact. No paid API, extra credits, public changes, secrets, unrelated files, protected videos or paused queues. Before changing a skill follow skill-update. On ambiguous remote results reconcile first. Log one bounded experiment per uncertain lane with hypothesis, baseline, changed_variable, primary_measure, guardrail_measure, review_date_or_min_sample, stop_rule and result_and_next_decision. Review tomorrow. Append moves with date, lane, status, source, evidence and next step. Daily log [ultra-repair], update Job note through task_link, commit only owned work and verify push.
6. Evidence must survive rechecking without repeating the action. Keep the original 4s 720p Flow MP4 or sanitized check_colab keyword arguments JSON (see x_System/Scripts/ultra_trial_checks.py) directly under ~/Library/Application Support/Harness/ultra-proof, no links or secrets. Run python3 scripts/check.py capture flow|colab "ABSOLUTE_PATH" (choose one lane) immediately, within 60 seconds of the post-release read and five minutes of GPU completion. Copy both returned captured_at and sha256 into that verified move unchanged. Never use fixtures. The digest detects changes, not origin: independently verify source, account, approval, billing, usability and visual review where applicable. Replay checks the original observation at capture time, not current runtime state. Only after verification append a move with lane flow or colab, status verified, account_match, included_only, end_to_end, reusable all true, artifact pointing to a real nonempty local evidence file outside public paths and either video_decoded and visually_checked or gpu_calculation and session_closed true. Run scripts/check.py. Never mark successful from a dry run. Once both pass, the pre-run gate skips all further workers. Correct a disproven result by appending a corrected move.
7. Recheck thread for duplication. At most one status per day via utilities/api/discord-api/scripts/send_message.py only to the owner's channel, on meaningful progress, a new precise user action or completion. Format: result and proof, remaining blocker, one next action. No repeated asks. Otherwise stay silent. Failures through run-cron to #errors.

## Golden tests and related
Run scripts/test_ultra_golden.py on every change. Related: subscription-router, browser-access, video and credential-access. Do not duplicate existing monitors.

## First-run evidence
Flow: state/PAID-PREFLIGHT.md is a blocked estimate, not approval. Rebuild from actual model, duration, included units and exact public prompt before asking. Colab: scripts/gpu_smoke.py --offline checks only the local reference. The installed CLI supports run --gpu T4 with automatic release. Any live test must be separately authorized, use only that synthetic file and reconcile sessions after release.
