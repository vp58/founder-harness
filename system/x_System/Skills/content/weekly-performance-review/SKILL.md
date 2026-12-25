---
name: content-weekly-performance-review
description: Review measurable post outcomes by platform and turn repeated performance patterns into bounded guidance for the next content selection cycle. Use for weekly top and bottom content analysis.
user-invocable: true
allowed-tools: Read, Write, Bash
deps: [content-track-performance, content]
version: 1.1
last_updated: 2026-09-24
exportable: false
---

# Weekly Content Performance Review

1. Run the current collector before interpreting results:

```bash
python3 x_System/Skills/content/track-performance/scripts/track_performance.py collect
```

2. Read `_performance_summary.md`, `_performance_snapshots.jsonl`, and the matching published records in `_master.md`.
3. Compare only within platform and comparable measurement age.
4. Require at least three measurable posts before ranking, and at least three examples supporting a pattern before changing selection guidance.
5. Analyze hook, pillar, angle type, format, source type, concrete proof, topic repetition, and verified business outcomes.
6. Write only supported guidance into `_performance_summary.md`. Preserve the generated coverage and measured-post sections, then replace the `## Weekly Learning` section in place.
7. Run `python3 x_System/Skills/content/scripts/build_performance_guidance.py`. This is the only machine-readable selection guidance. It requires at least five comparable posts and three supporting examples for a repeated dimension.
8. Feed `_performance_guidance.json` into the next idea-selection and drafting run. Record the learning ID applied, or `none-insufficient-evidence`. Do not automatically publish, schedule, or cross-post a derivative.

Unavailable platform data remains a named coverage gap, not a zero or a negative result.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `content-performance-weekly` (`routine_type: goal_driven`).

- **Outcome:** Convert measured weekly post performance into concrete selection-guidance updates that raise next week's engagement and business outcomes. **Owner role:** CEO (fallback: Content Lead). **Primary measure:** Share of weekly runs producing an evidence-backed guidance rule applied in the following week's drafts and resulting median engagement lift within platform. **Review horizon:** 14 days. **Harm if stalled:** Daily content repeats low-performing hooks and topics without feedback.
- **Move:** Collect fresh platform metrics, compare within platform and age cohort, update `## Weekly Learning` in `_performance_summary.md`, rebuild `_performance_guidance.json`, and name the exact next selection change or bounded experiment. Never stop at a raw numbers table.
- **Experiment:** When performance data suggests a plausible winning hook, format, or pillar without reaching the 5-post / 3-example threshold yet, prepare one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never publish, schedule, or cross-post from this job.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl`, prior `_performance_guidance.json`, and replies in the owner's channel since the last run. Mark prior recommendations `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; promote repeated patterns after two runs.
- **Discovery:** Pull from all active content analytics sources and published trackers by signal type for up to 3 rounds, expanding into newly active platforms or attribution links, and record coverage gaps explicitly.
- **Output:** Post one concise verified update to the owner's channel carrying the single top guidance change or bounded experiment and its direct artifact link. Stay silent (or post `No update.` if confirmation is required) when insufficient evidence yields no change or learning.
