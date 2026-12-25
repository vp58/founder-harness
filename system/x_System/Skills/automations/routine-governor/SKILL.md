---
name: routine-governor
description: Weekly read-only local checker and governor for Harness Vault recurring routines. Audits local LaunchAgents, job notes, skills, state ledgers, and recent local logs against the Vault active-agent contract, then proposes 1 to 3 concrete changes without ever editing, pausing, deleting, or rescheduling another routine. Never reads from or writes to YourProduct schedules.
user-invocable: true
argument-hint: "[--strict-migrated | --json | --post]"
allowed-tools: Read, Grep, Glob, Bash
deps: [thinking/proactive-skill-design, thinking/principle-first]
version: 1.0
last_updated: 2026-12-20
exportable: false
---

# Routine Governor (Read-Only Local Vault Checker)

Keep posting disabled unless the owner approves it.

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first.

## What is at stake

Without an ongoing read-only audit, recurring routines slowly drift back into status-only chatter, open-ended experiments without stop dates, ignored lessons, duplicate posts to the same thread, and broken sources. Meanwhile, turning deterministic monitors into active agents creates noise and cost. This governor keeps the Vault's recurring fleet sharp while changing nothing automatically.

## Hard boundaries (strictly enforced)

- **Read-only on routines:** the governor only inspects and proposes. It NEVER edits, pauses, deletes, unloads, or reschedules any other LaunchAgent, skill, or job note.
- **Vault-only:** it NEVER reads from or writes to YourProduct schedules, YourProduct workspace skills, YourProduct state, or YourProduct destinations.
- **Deterministic jobs stay simple:** security scans, deadline guards, drift monitors, and watchdogs are verified NOT to carry forced experiment contracts.
- **Quiet when clean:** posts to the owner's channel ONLY when it has 1 to 3 concrete proposed changes. When there are 0 proposals, it stays silent.

## Setup

- Owner role: CEO (fallback: Operations Lead).
- Posts to: the owner's channel (only when `--post` is set and 1 to 3 proposals exist).
- Cadence: Weekly, Sundays at 7:00 PM (`com.harness.routine-governor-weekly` via `run-cron.sh routine-governor-weekly`).
- Script: `x_System/Skills/automations/routine-governor/scripts/check_vault_routines.py`.
- Tests: `x_System/Skills/automations/routine-governor/scripts/test_routine_governor.py`.
- Job note: `Efforts/Tasks/Jobs/Job - routine-governor-weekly.md`.

## Eight audit checks

1. **Status-only output:** detects goal-driven routines emitting counter recaps or no-change filler without a move, bounded experiment, or verified learning.
2. **Missing goals or measures:** validates migrated goal-driven skills and shortened LaunchAgent entrypoints via `x_System/Scripts/active_agent_contract.py`.
3. **Experiments without a decision date:** checks every `state/experiments.jsonl` record for all 8 required experiment fields.
4. **Lessons recorded but not applied:** evaluates `state/active-agent-learning.jsonl`, `state/moves.jsonl`, and `state/pulse-learning.jsonl` for direct corrections or 2-run repeats not yet applied.
5. **Repeated suggestions:** detects identical suggestions repeated across consecutive runs.
6. **Duplicate destinations and overlapping purposes:** maps Discord channel/thread destinations across installed local LaunchAgents.
7. **Sources that failed or went stale:** scans recent local job logs for recurring auth, quota, or unreachable-source failures.
8. **Schedule mismatch and deterministic boundary:** flags mismatched cadences and verifies deterministic monitors were not pulled into the experiment contract.

## Commands

```bash
# Read-only verification of all configured migrated jobs + full audit summary
python3 x_System/Skills/automations/routine-governor/scripts/check_vault_routines.py --strict-migrated

# Machine-readable JSON report
python3 x_System/Skills/automations/routine-governor/scripts/check_vault_routines.py --json

# Weekly scheduled run (posts only if 1 to 3 concrete proposals exist)
python3 x_System/Skills/automations/routine-governor/scripts/check_vault_routines.py --post --channel-id YOUR_CHANNEL_ID
```

## Active-agent contract

Applies to `routine-governor-weekly` (`routine_type: deterministic` read-only auditor; never invents experiments).

- **Outcome:** Keep all goal-driven Vault routines compliant with the active-agent contract and keep deterministic monitors simple. **Owner role:** CEO. **Primary measure:** Migrated routines passing all contract checks with zero status-only drift. **Review horizon:** 7 days. **Harm if stalled:** Recurring jobs silently regress into status-only spam or broken learning loops.
- **Move:** Audit all local Vault routines across all eight dimensions and surface 1 to 3 concrete proposed fixes only when real drift exists.
- **Experiment:** None; this is a read-only deterministic auditor (per neighbor case, deterministic checks must not invent experiments).
- **Learning:** Tracks proposal patterns across weekly reports without mutating any target routine.
- **Discovery:** Scans all installed `com.harness.*.plist` LaunchAgents, repo plists, job notes, skills, state ledgers, and recent local logs dynamically.
- **Output:** Silent when 0 concrete changes are warranted; otherwise posts 1 to 3 concrete proposed changes with direct context to the owner's channel.
