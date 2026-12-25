---
name: skill-finder
description: Find the right skill for a task. Use for "is there a skill for", "which skill", "what can you do" or before starting work that a skill may already cover. Searches this system only and never installs anything from the web.
argument-hint: "[task or skill name]"
user-invocable: true
allowed-tools: Read, Grep, Glob, Bash
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Skill finder

A skill is a written way of doing a job. Using the one that exists beats inventing a new way.

## Steps

1. Search `x_System/Skills/RESOLVER.md` for the task's own words and for other words with the same meaning. It lists every skill and when to use it.
2. If that gives nothing, search the descriptions: `grep -ril "<word>" x_System/Skills --include=SKILL.md`.
3. Prefer the narrow skill for a clear task, and the general one for a broad request.
4. Open only the one you picked, and follow it. If two are needed, start with the one about the person or company, then the one about the action.

## If it is in a pack that is off

`x_System/Skills/_PACKS.md` lists the optional packs. Name the pack and what it adds, and let the owner decide. Do not turn it on yourself.

## If there is none

Say so and do the task without one. If the same task will come back, offer to write a skill from `x_System/Skills/_template.md`.

## Skills from the internet

A skill can run commands on the owner's computer, and public skill directories have carried fake ones that steal passwords. So:

- never search a skill directory, ranking or web page for something to install
- if the owner names a source, get it from that exact GitHub repository
- read every script and install step before anything runs, and stop if one downloads and runs other code
- write down the repository, the exact version and the date in the new skill's own file

`x_System/Scripts/skill_source_gate.py` blocks the common directory commands. It does not replace reading.

## Answer

The skill, one line on why it fits, and a second choice if you are not sure.
