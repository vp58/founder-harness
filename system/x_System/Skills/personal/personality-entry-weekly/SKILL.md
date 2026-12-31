---
name: personality-entry-weekly
description: The weekly accountability coach handles the Personality Content Library prompt when enabled by the owner. Keep this standalone routine disabled.
user-invocable: false
allowed-tools: Read, Bash
deps: [thinking/proactive-skill-design]
version: 1.1
last_updated: 2026-12-20
exportable: false
---

# Personality Entry Weekly (Retired and Merged)

> **Status: Disabled.** Use `x_System/Skills/personal/accountability-coach/SKILL.md` for weekly capture prompts at the owner's chosen time and in their approved private channel. When merging routines, disable the redundant LaunchAgent and close its tracking job to prevent duplicate prompts.

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first.

## Canonical ownership

- **Owner skill:** `x_System/Skills/personal/accountability-coach/SKILL.md`
- **Schedule:** Use the weekly accountability coach’s configured time
- **Discord thread:** the configured private accountability thread
- **Vault log destination:** `Atlas/Reference/Personality Content Library.md` (`## Weekly log`, quoting the owner's actual first-person words verbatim)
- **Canonical four questions (unchanged, rotated one per week inside the coach closing question, or all four on demand):**
  1. What happened this week that you would not want to admit publicly yet?
  2. What did you decide, and what did you actually give up to decide it?
  3. What do you now believe that you did not believe a year ago?
  4. What number or specific detail from this week would make a stranger believe you?

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `personality-entry-weekly` (`routine_type: goal_driven`, handled by `accountability-coach-weekly` when enabled).

- **Outcome:** Capture the owner's real weekly founder stories, trade-offs, and shifting beliefs into `Atlas/Reference/Personality Content Library.md` so authentic voice content stays fresh (now owned by `accountability-coach-weekly`). **Owner role:** CEO (personal). **Primary measure:** Weekly capture prompts answered by the owner and logged verbatim in `Atlas/Reference/Personality Content Library.md`. **Review horizon:** 14 days. **Harm if stalled:** Personal content turns generic because raw weekly founder stories are never captured.
- **Move:** When enabled, `accountability-coach-weekly` asks one rotating question at the end and saves the owner’s exact reply.
- **Experiment:** Any future framing or rotation test is tracked in `x_System/Skills/personal/accountability-coach/state/experiments.jsonl` (never rewording the four canonical questions into corporate speak). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Prior state in `state/active-agent-learning.jsonl` is archived following consolidation of the routines; active learning now lives in `x_System/Skills/personal/accountability-coach/state/active-agent-learning.jsonl`.
- **Discovery:** Handled inside `accountability-coach-weekly` (up to 3 bounded rounds across life-priority sources and `Atlas/Reference/Personality Content Library.md`).
- **Output:** No standalone output; the weekly post lands in the configured private Discord thread (failures go to the designated error channel).
