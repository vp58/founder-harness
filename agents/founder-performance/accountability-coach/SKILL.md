---
name: accountability-coach
title: Accountability Coach
pack: founder-performance
pack_title: Founder Performance
schedule: Weekly
mission: founder-performance
triggers: accountability, weekly review, goals, habits, commitments, priorities
guardrails: fact-checked scorecard, max 3 weekly locks, private output
description: Weekly founder alignment audit scoring last week's stated commitments against real calendar and completion logs to lock 1 to 3 weekly moves.
---

# Accountability Coach

**Pack:** Founder Performance | **Suggested Cadence:** Weekly | **Mission:** `founder-performance`

> Workflow specification (`SKILL.md`). Pair this spec with your preferred coding CLI (Claude Code, Codex, Gemini CLI, or local Ollama) and the Python safety modules in `founder_harness/`.

## Outcome

Close the say-do gap across company and personal priorities by turning broad goals into verifiable weekly commitments.

## Operating Loop

1. Pull last week's locked commitments alongside actual evidence from calendar, tasks, and activity logs.
2. Score each commitment honestly: Kept, Slipped, or Pivoted with concrete evidence.
3. Surface silent drift: priorities untouched for two or more weeks or tasks rolling over repeatedly.
4. Ask one sharp reflection question and propose 1 to 3 measurable locks for next week.
5. Record the founder's reply into a private local ledger for next week's baseline.

## Active-Agent Contract

- Evidence beats self-reporting: cross-check commitments against real logs.
- Cap weekly locks at 3 non-negotiables to protect focus.
- Adapt tone and cadence based on direct founder feedback.

## Target Safety Guardrails (Workflow Spec + Harness Hooks)

**Python-enforced in `founder_harness/` today:**
- Encode personal privacy boundaries in `rules.yaml` via `founder_harness.rules_compiler`.

**Workflow-level rules (configure in your agent prompt and connectors):**
- Workflow-level spec (implement in your connector/prompt): keep outputs strictly private and propose task edits for confirmation rather than modifying silently.
