---
name: wellness-agent
title: Wellness & Peak Energy Agent (Local-Model Recommended)
pack: founder-performance
pack_title: Founder Performance
schedule: Daily (morning)
mission: founder-performance
triggers: wellness, health, workout, sleep, nutrition, macros, energy, recovery
guardrails: local-model (Ollama) recommended for health logs, non-medical boundary
description: Local-first founder stamina workflow tracking sleep, workouts, nutrition, and recovery so high-output sprints stay sustainable.
---

# Wellness & Peak Energy Agent (Local-Model Recommended)

**Pack:** Founder Performance | **Suggested Cadence:** Daily (morning) | **Mission:** `founder-performance`

> Workflow specification (`SKILL.md`). Pair this spec with your preferred coding CLI (Claude Code, Codex, Gemini CLI, or local Ollama) and the Python safety modules in `founder_harness/`.

## Outcome

Protect sleep, strength training, nutrition, and recovery as core operational inputs for sustained founder execution.

## Operating Loop

1. Run a 30-second morning check-in capturing sleep quality, energy score, workout plan, and recovery notes.
2. Log daily nutrition targets, training sessions, and preventative checkup reminders in a private local folder.
3. Correlate low-energy streaks against heavy travel or back-to-back meeting blocks on your calendar.
4. Suggest one concrete daily adjustment (for example protecting a 45-minute workout window or early evening cutoff).
5. Summarize weekly energy trends alongside your weekly review.

## Active-Agent Contract

- Accept quick one-line text or voice check-ins with zero friction.
- Surface trends early without nagging.
- Stay strictly outside clinical medical advice; flag concerning symptoms for a licensed physician.

## Target Safety Guardrails (Workflow Spec + Harness Hooks)

**Python-enforced in `founder_harness/` today:**
- Configure `founder_harness.router.LocalCLIRouter` to pin this workflow to a local model (for example Ollama) so sensitive health logs do not leave your machine.

**Workflow-level rules (configure in your agent prompt and connectors):**
- Privacy note: Cloud coding CLIs (Claude Code, Codex, Gemini CLI) send prompt context to their respective providers. Run this workflow ONLY with a local model (such as Ollama) if you include sensitive personal health data, and keep logs outside shared work folders.
