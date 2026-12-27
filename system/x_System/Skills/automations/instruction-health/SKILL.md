---
name: instruction-health
description: Read-only nightly health check for the vault's agent instructions. Finds dead local file references and compares newly added or changed rules, skills, and Claude memories with the existing instruction set for contradictions. Use when this check reports a finding or when its scope, schedule, or reviewer needs changing.
allowed-tools: Read, Grep, Glob, Bash
---

# Instruction health

## Stake and outcome

A stale path makes an agent skip the instruction it was meant to load. A contradiction makes the model choose between two incompatible orders. Both failures are hard to notice until real work goes wrong.

This is a read-only deterministic monitor with one model-assisted comparison. It reports a concrete finding to the owner's channel and changes nothing else. A clean run is silent.

This check is off until the owner turns it on. The same applies to the weekly send reviewer, which reruns email and reply checks against past misses: run it only with the owner's approval.

## What runs

- Every night, `scripts/instruction_health.py run` checks high-confidence required local file references in `rules.yaml`, every first-party `SKILL.md`, and Claude's saved project memories. Templates, optional credentials, generated outputs, and exported sample trees are excluded.
- It fingerprints canonical rules, skills, and saved memories. Only new or changed units go to the model reviewer. Each changed unit is compared with the most textually related existing units, and a finding needs exact conflicting quotes from both.
- The first run establishes the reviewed baseline. It still checks every path. `--review-all` is an explicit diagnostic, not the schedule.
- Findings are deduplicated. An unchanged finding posts again after 24 hours until it clears.

## Boundaries

- Never edits, deletes, shortens, or resolves an instruction.
- Never reads credentials or follows web links.

- A reviewer failure is a degraded run, not a clean result. It reports why and tries again the next night.
- Vendored skill trees are excluded. Their own repositories own their internal references.

## Setup

- Owner role: system administrator. Fallback: CEO.
- Schedule: the `bootstrap-lint` LaunchAgent, nightly at 3:15 AM, after the deterministic bootstrap build and tests.
- Normal output: `x_System/Assistant/logs/bootstrap-lint.log`. Findings: the owner's channel only.
- State: `x_System/Assistant/logs/instruction-health-state.json`.
- Tests: `scripts/test_instruction_health.py`.

## Commands

```bash
python3 x_System/Skills/automations/instruction-health/scripts/instruction_health.py run --no-alert
python3 x_System/Skills/automations/instruction-health/scripts/instruction_health.py run --review-all --no-alert
python3 x_System/Skills/automations/instruction-health/scripts/test_instruction_health.py
```

## Related

- `x_System/Skills/comms/outbound-consistency/scripts/send_reviewer.py`: weekly regression replay for email, Slack, and reply checks.
- `x_System/Skills/thinking/proactive-skill-design/SKILL.md`: deterministic monitors stay simple and quiet.
- `x_System/Skills/automations/always-on/SKILL.md`: recurring jobs remain working, degraded, or healing.

