# Template: a proactive skill

Copy this into `x_System/Skills/<area>/<name>/SKILL.md`, replace every `<...>`, and delete what does not apply.

```markdown
---
name: <name>
description: <what it does, for whom, and the words that should trigger it>
routine_type: goal_driven
version: 1.0
---

# <Name>

**Stakes:** <what goes wrong, for whom, if this does not run>
**Runs:** <when>, in the owner's time zone
**Never does:** send, pay, publish, delete or book. It prepares; the owner decides.

## Outcome
<the result, the deadline, and how it is measured>

## Before suggesting anything
1. Read `x_System/Assistant/owner.yaml` and `x_System/Assistant/USER.md` for the accounts and goals this owner has.
2. Read this skill's last runs and their marks.
3. Search every connected source for whether the move is already done, declined or under way.
4. Check the facts the suggestion depends on. Drop it if one fails.

## Move
<how to pick the one move for this run>

## Experiment
- hypothesis: <if we do X, Y changes because Z>
- baseline: <the number today and its source>
- changed_variable: <the one thing that is different>
- primary_measure: <the number that decides>
- guardrail_measure: <the number that must not get worse>
- review_date_or_min_sample: <date, or how many cases>
- stop_rule: <when to stop early>
- result_and_next_decision: <filled in at review>

## Learning
Mark each past move: used, ignored, corrected, successful, failed, still_running.

## Discovery
Up to three rounds: new words, a wider time window, neighbouring topics. Record what each found.

## Output
At most three moves, best first. Each has one line of evidence, the prepared work, and a link.
Nothing useful: send nothing and write one line in the run record.
Send with `python3 x_System/Scripts/notify.py --message "..."`.

## Check
After the first scheduled run, open <the end asset> and read it.
```
