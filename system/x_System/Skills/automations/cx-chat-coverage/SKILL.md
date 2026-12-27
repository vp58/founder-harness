---
name: cx-chat-coverage
description: Unified standing LaunchAgent coverage for the owner's the owner's channel that fires into the active Google Antigravity tmux orchestrator session (g-cx-chat-orchestrator) every 5 minutes from 8:00 AM to 11:30 PM and every 30 minutes overnight until turned off. Merges and supersedes cx-chat-codex and earlier ad-hoc coverage loops.
user-invocable: false
version: 2.0
last_updated: 2026-12-22
---

# CX Chat Coverage (Unified Orchestrator Trigger)

## What is at stake

When the primary orchestrator hits usage limits, the owner's messages in the owner's channel sit unanswered unless a single fallback orchestrator checks the channel and dispatches work. Running multiple overlapping fallback LaunchAgents causes duplicate replies, raced threads, and wasted quota.

Goal: consolidate overlapping coverage LaunchAgents into one, retire legacy scripts, check the owner's channel on a regular cadence, and fire into the fallback orchestrator session while primary capacity is unavailable.

Load [proactive skill design](../../thinking/proactive-skill-design/SKILL.md) first.

## Setup

- **LaunchAgent label:** `com.harness.cx-chat-coverage`
- **Plist paths:** `x_System/Assistant/launchagents/com.harness.cx-chat-coverage.plist` and `~/Library/LaunchAgents/com.harness.cx-chat-coverage.plist`
- **Schedule:** Every 5 minutes between 8:00 AM and 11:30 PM (`Hour` 8..22 every 5m, `Hour` 23 minutes 0..30) and every 30 minutes overnight (`Hour` 0..7 minutes 0, 30) plus `RunAtLoad`, wrapped through `x_System/Assistant/scripts/run-cron.sh cx-chat-coverage`
- **Target session:** tmux session `g-cx-listener` (Google Antigravity CLI, Gemini Neon XHigh; configurable via `CX_COVERAGE_TMUX_SESSION`, previously `g-cx-chat-orchestrator`)
- **Expiry window:** Configurable via `CX_COVERAGE_END_ISO`.

- **Companion agents:** `com.harness.cx-chat-healthcheck`, `com.harness.cx-chat-reconciler`, `com.harness.cx-chat-queue-monitor`, `com.harness.cx-chat-archive-sync`, `com.harness.cx-thread-revival-sweep`.

## Claude handoff on the computer that listens

The schedule stays active. When `~/.cache/harness/cx-chat-failover.enabled` is present, the coverage job checks the live listener under the same lock used for handoff. It keeps scanning and recording missed messages. It skips Antigravity dispatch while a primary listener has a registered Discord feed, including forced checks. An absent or quota-blocked listener leaves dispatch to Antigravity. Ambiguous ownership stops dispatch for review. Check `x_System/Assistant/scripts/healthcheck/cx-chat-healthcheck.sh --observe` before manual recovery.

## Workflow (Hybrid Principle-Based Coverage)

1. Acquire a non-blocking lock on `state/lock` so overlapping passes never collide.
2. **Layer 1 (Fast deterministic Discord intake and change detection, zero tokens when idle):**
   - Scan the owner's channel plus ALL active and recently archived public `#chat` threads with `parent_id == CHAT` across a rolling **72-hour (3-day) lookback window** (`CX_COVERAGE_LOOKBACK_HOURS=72`, decoupled from schedule `START`).
   - Covers every registered `#chat` thread regardless of registry status (`active`, `working`, `archived`, `blocked`) AND **unregistered `#chat` threads** missing from `x_System/Assistant/conversations/_registry.json` (marked `conv_status: "unregistered"` so the orchestrator adopts and registers them cleanly instead of dropping them).
   - Run deterministic `intake.handle_inbound(...)` for any newly discovered owner message (from the owner's configured Discord user ID, types `0` and `19`, not bot) or orphaned companion-app starter (if used) within the 72-hour window (instant eye reaction and durable SQLite row in `mq`).
   - Reconcile non-terminal `mq` rows (`received`, `claimed`, `dispatched`, `spawned`) plus `errored` rows from the last 72 hours, mark verified answered/rename rows `done`, and skip threads with a live active worker (`guard.live_on_thread(tid)`).
3. **Layer 2 (Principle-Based LLM Audit Judge via central model router, `scripts/principle_judge.py`):**
   - Check `state/principle_audit_cache.json` first. Once a thread is judged `resolved` at a given `(thread_id, last_message_id)`, it is skipped with zero LLM tokens (and zero extra Discord thread fetches) on subsequent 5-minute passes until `last_message_id` changes or the 6-hour safety TTL expires. Previous `needs_action` verdicts are never cache-skipped.
   - Batch changed or uncached threads (up to 10 threads per call, 2 calls per pass, prioritizing deterministically flagged and newest threads) into a single routed call through `scheduled_worker.managed_text` (with provider failover through `route.py qa`, zero hardcoded model names, and zero Keychain popups).
   - Evaluate one core principle over a compact chronological transcript (recent messages with role `OWNER` / `OWNER_FEED_APP` / `ASSISTANT`, UTC timestamps, relative ages, message IDs, and attachment indicators) with zero brittle keyword lists: has every request, question, approval, correction, attachment, or link from the owner (or a companion-app trigger, if used) received a complete, substantive, verified response or completed action?
   - Catches brand-new unseen cron/pulse/status broadcasts masking the owner's ask, silent mid-flight drops (an intermediate "working on it" note with no follow-up and no live worker), partial answers (e.g., 1 of 3 questions answered or ignored attachment), and error/rate-limit stubs, while marking legitimate assistant questions waiting on the owner or standalone cron broadcasts `resolved`.
   - **Fail-safe fallback:** If the routed LLM judge fails, times out, or returns invalid/incomplete JSON, automatically fall back to deterministic rules (`audit_mode: "deterministic_fallback"`) so no thread is ever dropped silently.
4. **Enriched dispatch manifest and smart poke backoff:**
   - When one or more actionable items wait with no live worker, write `state/pending-dispatch.json` including `audit_summary`, live provider headroom from `route.py dashboard`, and per-item `audit_mode`, `judge_reason`, `missing_parts`, `unanswered_message_ids`, `conv_status`, and `recent_owner_messages`.
   - Verify tmux session `g-cx-chat-orchestrator` exists (if missing, fail closed and alert the owner's channel).
   - Check the tmux pane input prompt so it never interrupts generation (never sends `Escape`) and never clobbers unsent text the owner is actively typing.
   - Inject one compact single-line principle-based trigger prompt via `tmux send-keys -l` + `Enter` into `g-cx-chat-orchestrator` pointing to `scripts/dispatch_routed.py`.
   - Keep `POKE_COOLDOWN_SEC` (240s) and `MAX_POKES_PER_MSG` (3). If a thread still `needs_action` after 3 pokes with no live worker, alert the owner's channel once and switch to a slower 1-hour re-check (`ESCALATED_RECHECK_SEC=3600`) instead of permanently muting it.
5. **Multi-provider worker dispatch (`scripts/dispatch_routed.py`, wired to the v2 model router):**
   - Always verify company vs personal scope with `x_System/Assistant/router/work_scope.py` (`thread_scope`) before any work account sees a title or brief.
   - Prefer secondary headless workers (strictly company-scoped backends for company-only threads, general backends otherwise) through `dispatch_headless.py` whenever outside cooldown (`ROUTER_BACKGROUND=1`, leaving the primary orchestrator untouched).
   - When primary worker backends are cooling, dispatch full-vault workers onto a secondary CLI backend (via `scripts/agents/codex.sh`, verified by `route.py worker-order` + `codex_allowance.py`), registered in `dispatch_headless.py`'s worker registry with live Discord typing status.
   - Every dispatched worker receives explicit v2 router delegation hooks to route subtasks across configured backends: `route.py cx-analysis` (analysis backend), `route.py work-brief --scope company` (isolated company-scoped backend), and `route.py delegate` (general delegation backends).
   - Fall back to an in-session Antigravity subagent (`antigravity-self`) only when no external headless worker backend is eligible, keeping the orchestrator session light and preserving its context and rate-limit headroom.
6. When nothing is waiting, stay silent: record the verified pass (including `audit_summary`) in `state/last.json` and `state/moves.jsonl` without injecting an empty turn into the session.
7. Never make external sends, payments, live-page edits, or destructive changes from the poller itself. All vault gates stay enforced.

## Recovery and verification

- Check live status: `launchctl print gui/$(id -u)/com.harness.cx-chat-coverage` and read `state/last.json` plus `x_System/Assistant/logs/cx-chat-coverage.log`.
- Run a manual check: `python3 x_System/Skills/automations/cx-chat-coverage/scripts/coverage.py run`.
- Trigger an immediate LaunchAgent run: `launchctl kickstart -k gui/$(id -u)/com.harness.cx-chat-coverage`.
- Run golden tests before any edit: `python3 -m unittest x_System/Skills/automations/cx-chat-coverage/scripts/test_coverage_golden.py`.

## Learned rules

- Never restrict thread ownership checks to `status == 'active'` only; threads can be `archived` or left `working` after a crashed worker. Always include every registered `#chat` thread regardless of registry status, and normalize status before dispatch.
- Never send `Escape` before `tmux send-keys` into `agy` (`Escape` cancels active generation in Antigravity CLI). Check the bottom input prompt first so active typing is not submitted mid-sentence.
- Keep idle 15-minute passes quiet on the tmux session while logging every pass to `state/last.json` and `state/moves.jsonl`, so 192 ticks over 2 days do not bloat context or waste quota.
- Never clamp message lookback to schedule `START` or inspect only `unanswered[-1]`. Always sweep the full rolling 48-hour window across active and archived public `#chat` threads, recover unanswered `errored` queue rows, ignore rate-limit error-stub replies, include `recent_owner_messages` in `pending-dispatch.json`, and instruct every dispatched worker to read the full last 48 hours of thread messages for any dropped items.
- Use a hybrid two-layer principle-based architecture (`scripts/principle_judge.py` + `scripts/coverage.py`) rather than brittle phrase-list regexes. Layer 1 scans both registered and unregistered `#chat` threads (`parent_id == CHAT`), and Layer 2 batches changed/uncached threads through the central model router (`scheduled_worker.managed_text` with `route.py qa` failover) with 6-hour `resolved` caching and automatic deterministic fallback. After 3 pokes with no live worker, escalate once to the owner's channel and keep re-checking hourly instead of permanently muting.
