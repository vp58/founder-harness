---
name: subscription-router
description: Multi-subscription AI router and Google AI Ultra usage checks. Use when choosing which AI account (Claude, Codex, Cursor, Antigravity) runs a task, launching a headless claude -p worker, checking account headroom or cooldowns, or rolling the router back. Wraps x_System/Assistant/router/route.py.
user-invocable: true
allowed-tools: Bash, Read
version: 2.1
last_updated: 2026-12-20
exportable: false
---

# Subscription router (v2)

Document the routing plan and rationale alongside the account registry.

## Files
- Registry (no secrets): `x_System/Assistant/router/accounts.yaml`. Accounts, scope, tier, capabilities, lanes.
- Router: `x_System/Assistant/router/route.py`.
- State (gitignored): `x_System/Assistant/logs/router/` holds `decisions.jsonl`, `learned-limits.jsonl`, `cooldowns.json`, `probe.json`.

## Active subscriptions

The accounts section of router/accounts.yaml is the single current list. Register each approved subscription once, using its own stable ID, launcher, non-secret profile location, identity, scope, tier, capabilities, restrictions and enabled flag. Use profile_by_host for a different directory on another machine. Never infer approval from a directory, plan receipt, or a CLI being installed. Set enabled to false to withdraw a profile. No script change, lane membership edits, or restart. A new provider protocol needs a supported launcher first.

Each new decision reads the file. lane_rules and rotation_rules select classes, not account names. allowed_lanes narrows use, prefer affects priority only, public_only and only_lane keep restricted accounts out of unrestricted work. Use python3 x_System/Assistant/router/route.py active-list to inspect membership without reading logins. Use route --task-type NAME --scope personal or company to confirm live eligibility. The dashboard is historical, never the source of membership.

## Work and personal context

A work account may receive internal and public business material. Classify the entire task and every piece of context before choosing a profile. YourCompany and yourproduct identities default to company-only. Verify subscription ownership independently of the sign-in address. Allow personal, mixed and company context together only on a profile explicitly approved for all three. Personal finance, health, legal and family matters stay on the personal account. Treat mixed or uncertain tasks as personal, even inside a business thread. A project name, a company link or a request for video does not override that boundary.

For a clearly business-only task, prepare a new, minimal brief with the necessary business facts. Use stdin with `python3 x_System/Assistant/router/route.py work-brief --scope company`. Examples include landing page code, product video scripts, internal campaign analysis, advertising creative and research. Never forward the entire thread, daily notes, private documents, secrets or unrelated history. Local pattern checks can veto a label but cannot determine meaning. If a check blocks a brief, keep the task on the personal account.

Check vault permissions separately for each launch mode. The explicit work-brief command still runs a self-contained brief. For hands-on company work add `--project yourproduct-web`, `--project yourcompany-mcp` or `--project blank`. Each invocation creates a private, editable working copy under ~/.local/share/company-router. The Git integration stages selected files at the reviewed commits in company_workspace.py. It excludes live checkout changes, Git metadata and unlisted files. Codex can run sandboxed shell commands in that copy. Network, inherited connectors, saved memories and unrelated local files are excluded. Check the returned workspace and review diffs against the current repository before applying them. Treat any generated files as untrusted.

For an approved Google work profile add `--provider google`. To override the effort choose `--model gemini-helium-xhigh` or another listed Helium or Hydrogen level (low, medium, high, xhigh). It runs a separate company-only planning session. Verify the account, model and included quota at dispatch. The router uses Helium XHigh for coding and planning, Hydrogen for research and analysis, and Helium High for other company briefs. Neither a brief nor a project authorizes sending, publishing, spending or live changes. Keep the mixed vault and the original thread on the parent.

## Orchestrator reserve

Reserve the primary Claude profile for orchestration. Use it for worker duties only after every other eligible subscription in the lane. Never bypass a cooldown by assuming the default login on an empty chain (exit 78). Respect job scope, hard pins, required capabilities and subscription-only limits. The shared review helper selects a Claude profile even for Claude-only checks. This does not transfer a running listener or override an explicit profile.

## Interactive access reserve

Reserve Cursor for interactive cloud access. Use eligible Google Ultra first for interchangeable work, then the other ordinary eligible subscriptions, including non-orchestrator Claude when eligible. Cursor comes only after those alternatives are unavailable, before the reserved Codex profile and finally the primary Claude profile. This is a standing ordering rule, not an automatic reset at any usage percentage. Pins, manual backend calls and retries must not override it. Preserve interactive access.

## Paired Discord reserves

Use every other eligible subscription first. Use the reserved Codex profile only when no ordinary worker can serve the task. Use the primary Claude profile only when that reserve is also unavailable. This applies to scheduled jobs, QA, content, pins and fallback paths. Recheck availability before selection; a pin cannot promote a reserve. Respect account scope, capability requirements, login, quota, credit guards and cooldowns. Never start another orchestrator for a Discord request. Use codex-worker-exec.sh for engine-specific worker invocations.

For substantial Discord work, pass only the minimum non-sensitive subtask on stdin to python3 x_System/Assistant/router/route.py delegate --scope personal (or company for entirely company work). It uses read-only workers, not either orchestrator. For public research use cx-analysis as above. If workers are unavailable, the parent keeps the task. No new listener, duplicate delivery or automatic cross-channel transfer.

## Worker pool

Scheduled and content workers export ROUTER_BACKGROUND=1. Only the highest-priority available tier is returned for a background selection. Re-evaluate after capacity changes; never assume that a missing worker authorizes the default profile. If a protected job has no eligible account, defer rather than broaden access. Never unset this flag to rescue a job.

Use python3 x_System/Assistant/router/route.py dashboard for the latest local report. Null allowance is unknown. Only windows with numeric readings show remaining percent. A forecast needs two samples at least 15 minutes apart for the same reset. Discard stale samples after 30 minutes. Counts describe observed exits, not quota or proof of delivery. A host needs its own probe; never add the same subscription twice across machines.

worker-order --job NAME --needs LIST filters the cron lane before the launcher intersects with pins and quota checks. Interchangeable accounts are ranked by observed runs, errors, live window usage, time to reset and projected exhaustion. Coding and planning incur earlier pressure penalties. Unknown percentages never override eligibility checks. Keep public identity order, Google work restrictions and pinned video selection intact. Cursor uses the same binary discovery for status and execution. Mixed or unspecified scope cannot use company-only accounts.

## Google AI Ultra: check the right allowance

Verify which approved profile holds the Ultra entitlement. Do not add a seat or broaden company or personal scope. Use the existing eligible coding, research and review lanes. The dashboard measures those model windows only. Never infer available media credits, NotebookLM limits, premium GPUs, or paid API entitlement from them. Consult the configured subscription documentation for any applicable trial terms.

Before buying capacity or retrying a failed job, check whether approved inputs can reach an equivalent result within the included plan without duplicating a submission. Consult marketing/create/video/_contracts/paid-generation-preflight.md for shots, marketing/create/image for stills and utilities/notebooklm for cited work. For Colab, compare a small authorized public transcription or frame-matching batch against local wall time including transfer and review. Check live compute units, accelerator availability and no overage before starting. Save checkpoints, verify output locally and disconnect. Keep private recordings, unattended jobs and ordinary renders local. An unavailable, unverified or paid-only interface is a hold, not permission to upload or spend.

**Usage log.** Run `python3 x_System/Assistant/router/route.py ultra` for host-local seven-day outcome counts and recent manual observations. After each authorized trial append `--pool POOL --outcome RESULT --event ID` to that command. Use a stable random 32-hex ID per observation, reusing it on retries of the same log write. Pending and resolved are distinct observations, not two completed jobs. Results: accepted, rejected, pending, blocked. Pools: notebook-audio, notebook-video, notebook-research, images, video, media (shared credits), colab. Use only one pool per observed result. Add `--remaining N` only for a directly observed balance in that pool's units and optionally `--reset UNIX_SECONDS`. Never log inputs or account material. Unknown after 30 minutes or reset. Never sum across hosts or treat this log as authorization. Weekly, compare accepted outputs with retries, local time and avoided purchases before scaling.

## Google AI Ultra partner allowance, if available

A Google profile with prefer_google_claude enabled has a derived :claude pool sharing its login but not its Gemini quota or cooldown. Never count this as another subscription. Prefer an eligible Gemini profile for interchangeable work including coding and planning. The Google Claude pool is a separate fallback for eligible read-only tasks; keep native Claude behind other ordinary eligible workers. Preserve protected workflows, hard pins and the paired reserve order. Recheck the model list and usage immediately before dispatch. Require both weekly and five-hour included headroom above 2%, disable credit overages per invocation, and skip when unverified. Only use model IDs returned by the signed-in CLI. The Claude and GPT group label is not evidence of GPT access. Do not substitute a Google-hosted model for Claude's privileged hook layer.

## Codex-first window (time-boxed)

`router/codex-surge.json` can put Codex first, on a named model, until `active_until`. Then routing returns to normal by itself. `route.py` reads it through `scripts/codex_surge.py` for worker order and for the Codex model. It only reorders accounts already admitted: needs, scope, allowance, cooldowns and reserves are checked first, and lanes not listed in the file (`qa`, `video`, `claude`, `sends`, `company_brief`) never change. End it early by setting `active_until` to a past time. Check it with `python3 x_System/Assistant/scripts/codex_surge.py status`. Tests: `router/tests/test_codex_window.py`.

## How it picks
1. Take the lane's chain (`claude`, `cron`, `sends`, `planning`, `qa`, `coding`, `research`, `x_posts`).
2. Drop accounts that are disabled, out of scope (a personal task never reaches a company-only profile), missing a needed capability, not signed in, or cooling.
3. Needs `sends`, `vault_write` or `credentials` keep only tier A (Claude, full hook layer).
4. Keep fixed lanes ordered; balance interchangeable workers. For personal and unscoped work, try eligible secondary Claude profiles before the primary profile.
5. Company scope rotates. The rotation pool is generated from enabled secondary Claude accounts. Eligible pool accounts move to the front round-robin, starting after the last pick in `logs/router/rotation.json`. Cooling, signed-out or incapable accounts drop out first, so a job passing `--needs mcp_local` stays on a profile with that capability. The primary profile remains outside the rotation as a last resort. Only `claude-chain` and `run` advance the rotation; `route` is read-only. Verify round-robin selection with dry runs and confirm the selected profiles on authorized live runs.

## Learning
- Record rate limits in `learned-limits.jsonl` and suspend affected work until the applicable limit resets. Permit fallback only where provider terms explicitly allow it.
- Hold work blocked by plan, capability or organizational restrictions until eligibility is verified. Apply organizational restrictions across all affected profiles.

## Commands
```
python3 x_System/Assistant/router/route.py route --task-type claude --scope personal [--needs browser]
python3 x_System/Assistant/router/route.py run --task-type research --scope both --prompt "..."
python3 x_System/Assistant/router/route.py claude-chain --scope company     # config dirs, "default" = primary profile
python3 x_System/Assistant/router/route.py status | probe
python3 x_System/Assistant/router/route.py clear --account claude-c2
```

## Wiring
- Crons: `scripts/agents/claude.sh` selects eligible profiles from `claude-chain` subject to applicable provider and organizational restrictions. `run-cron.sh` balances interchangeable jobs across Codex and Cursor before eligible secondary Claude profiles. Mark protected jobs with PIN_AGENT=claude or AGENT_NEEDS=sends,vault_write,credentials. Cron scope lives in `router/job-scopes.json` by job name: `company` jobs join the eligible company rotation, `personal` jobs (including vault-system jobs) never reach company-only profiles, and `unscoped` (mixed, left for the owner) or unknown jobs route as personal, fail closed. A plist `JOB_SCOPE` overrides the file. `run-cron.sh` exports `JOB_NAME` so claude.sh can look it up, and a job with `AGENT_MCP_CONFIG` passes `--needs mcp_local`, so content runners skip profiles without that capability. Add every new cron to job-scopes.json. Test that non-company and unknown jobs cannot reach company-only profiles even when every personal profile is cooling. Verify actual dispatch against the expected scope.
- `invoke-agent.sh` content runners prefer Codex for interchangeable work, then use the same `claude.sh`, so they route too.
- Video QA: `ai_account.py` asks the router (video lane, scope company by default, `VIDEO_AI_SCOPE` overrides).
- Ad hoc headless workers: `CLAUDE_CONFIG_DIR` from `route.py claude-chain --scope <scope> | head -1` (unset it when the line is `default`), or use `route.py run`.
- Use a fresh chat listener per login on the designated host. See `x_System/Assistant/scripts/healthcheck/chat_listener.py`. Designate a primary and backup profile. Keep the official Discord plugin installed but disabled at user scope on the backup. Only the chat launcher enables it. Never copy a transcript or change the global login to switch listeners. The company-only profile is excluded.
- Check with `x_System/Assistant/scripts/healthcheck/cx-chat-healthcheck.sh --observe`. The five-minute job is enabled for handoff by the local file `~/.cache/harness/cx-chat-failover.enabled`. It records explicit subscription limits once and waits for a detached, idle managed process, no live workers and no recent fallback dispatch. Automatic return to the primary profile requires five minutes idle on the backup. If a manual session is open, exit it normally and detach the idle shell. Never start a second listener.
- To pause automatic transitions, first arrange a clean exit of any managed listener while observing the shared coverage lock, then move the enable file aside. The standing coverage job remains available. Use the healthcheck launcher for recovery, never the legacy shell shortcut.
- For self-contained public research, planning or QA, cx-chat passes the matching task type to dispatch_headless.py. Google Work can serve business-only research and analysis. Lightweight research still uses Hydrogen Low. The parent verifies and delivers.
- Record which hosts share a subscription so its allowance is counted once. Keep manual read-only profiles disabled for automated routing. Maintain stable registry IDs and document their local shortcuts privately. Check identity, paid plan and remaining allowance on every routed Codex dispatch.

## Model inside a lane
The router picks the account. The model and effort inside that account follow Anthropic's guide "Which Claude model should you build with?" (https://claude.dev/blog/which-claude-model-should-you-build-with, 2026-11-09).
- **Explore on Haiku:** `.claude/agents/Explore.md` overrides the built-in Explore subagent with `model: haiku` (Haiku 5.5, needs Claude Code 2.1.293+). An inherited session model can increase search costs. Verify the override in a headless run by checking `isBuiltIn: false` and confirming the response model is `claude-haiku-5-5`. Rollback: delete the file.
- **Ladder before a bigger model:** give the job a self-check, then raise effort one level, then move up a model at a lower effort.
- **Switching accounts or models mid-task** pays a full cache write on the new one. Fail over at a natural break, with a short summary rather than the full history.

## Probe
When enabled, LaunchAgent `com.harness.router-headroom-probe` runs `route.py probe` every 15 minutes. A Claude login alone means quota is `unverified`. Recorded limits immediately update `probe.json` under the cooldown lock. Check `cooling_until` for the retry time, including the reset buffer. The report separates successful exits, failed exits and limit reports over 24 hours. Limit reports can repeat for one incident. The probe alerts on a lapsed sign-in or when every Claude login is unavailable or cooling. It sends no model prompts.

## Rollback
`ROUTER_DISABLE=1`, or `enabled: false` in accounts.yaml. Then claude.sh uses only the main login, run-cron.sh returns to codex first, and ai_account.py uses its previous configured profile order. Keep timestamped activation backups next to each changed script.

## Rules
- Never route sends, vault writes or credential work off Claude.
- Never read or print credentials. Never trigger a login or Keychain prompt.

## Credit monitoring and worker admission

Run `python3 -B x_System/Assistant/router/route.py credit-report` on each host. A seat is one subscription even if seen twice. The report separates balance observations, managed reviewer receipts, cron and router run counts, and 14-day default Codex thread totals grouped by known prompt prefixes. These overlap: never add the sources, equate cached tokens to spend, or assign an account-level change to one job. Missing counters are unknown. No prompts are stored by the meter.

Codex workers need fresh included allowance with more than 2% remaining in every reported window. Interactive intake still requires included allowance. A measured balance decrease holds new managed starts for that seat on that host for one hour. Fresh live admission is required on return. This guard is not a provider spending cap and cannot stop a turn already running. Inspect the 15-minute probe and the host-local report if held.

Pinned marketing jobs must use scheduled_worker.pinned_marketing. Missing pins, wrong profiles, isolated work-only accounts on full-vault launches and insufficient allowance defer; never change the pin to rescue a run. Private editorial and template reviews use scheduled_worker.managed_text with private scope, no tools and the same last-resort order. Use the protected Claude runner for batches containing mixed mailbox context. Never downgrade to a bare CLI.

### Worker audit
Run `python3 -B x_System/Assistant/router/router_reconcile.py --hours 2` locally on each host. Route IDs join selection and completion where present. Dispatch alone is not completion. Local CLI thread counts are neither billing data nor proof of account identity, especially when a profile is shared across hosts. A simulated limit must never write a live cooldown or authorize a reserve turn. For single-engine legacy CLIs, router/legacy_worker.py checks the ordinary cron pool before engine filtering and exits 78 rather than inheriting an unverified login. Unknown job scope defaults to personal.
