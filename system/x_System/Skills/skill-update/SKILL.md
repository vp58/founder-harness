---
name: skill-update
description: Change an existing skill without breaking what depends on it. Reads the skill and everything that uses it, finds the real cause, shows the change, applies it after a yes and tries it. Use for "update this skill", "fix the skill", "it keeps doing this wrong" or when the owner corrects how something is done.
user-invocable: true
argument-hint: "[skill] [what should change]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [vault-ace, thinking/principle-first]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Skill update

A skill runs many times, often when nobody watches. A careless line repeats its mistake every time. So look first, then change as little as possible.

## Steps

### 1. Read the skill

All of `SKILL.md`, and the files in its folder. If you do not know what should change, ask that one question.

### 2. Find what depends on it

```bash
grep -rn "<skill folder name>" . --include=*.md --include=*.yaml
```

Look at who names it, who reads its output, and which schedules in `x_System/Assistant/schedules/` run it. Look in the past two weeks of `x_System/Assistant/daily/` for problems and for what the owner said about it.

### 3. Find the cause

| What happened | Fix |
|---|---|
| The skill does not say it | Add it |
| It says it, but it was not followed | Make it shorter or move it up. If it still fails, use a check in code |
| Two places say different things | Keep one and point the other to it |
| The wrong skill was used | Fix the description, not the steps |
| It is about one case only | Do not write a rule. Fix the case |

### 4. Write the change at the right level

Read `x_System/Skills/thinking/principle-first/SKILL.md`. Name four things:

- **At stake**: what goes wrong, for whom, and can it be undone?
- **Rule**: the line that prevents it
- **This case**: what happened, kept as the example
- **A neighbour**: another case the same rule must cover

If the neighbour is not covered, the rule is too narrow.

### 5. Show it

Say what changes, in which files, and what else it touches. For more than a small fix, show the text before and after. Wait for a yes, unless the owner already asked for exactly this change.

### 6. Apply it

Change the skill, then everything that would now be wrong. Raise the version. Remove the line the new one replaces. Then rebuild the lists: `python3 x_System/Assistant/bootstrap/build_skills.py`.

### 7. Try it

Run the case that failed and the neighbour. Read the real result. If you could not run it, say "changed, not tested".

If the skill also exists as a copy somewhere else, update that copy or say that it is out of date.

## Bigger corrections

When a mistake could cost money, trust or data, keep proof: [the correction contract](reference/correction-contract.md) and [its template](templates/correction.md) describe a record with the source, test cases and results. `x_System/Skills/skill-drafts/SKILL.md` shows the ones that wait. Small fixes do not need it.

## Never

- Never loosen an approval, privacy, payment or safety step as a side effect. That needs its own clear yes.
- Never fix other things you noticed without saying so. List them.
- Never write real names, amounts, addresses or account numbers into a skill. They belong in settings or notes.
