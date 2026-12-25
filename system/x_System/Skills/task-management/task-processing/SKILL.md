---
name: task-processing
description: One pass over the whole task list. Checks what is still real, does the steps an agent can do, and brings the owner at most three decisions. Use for "process my tasks", "clear my task list" or "get through my to-dos".
user-invocable: true
argument-hint: "[number of tasks]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
deps: [task-management, comms]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Task Processing

Takes several tasks forward in one sitting, five unless the owner says otherwise. The rules for a single task are in `x_System/Skills/task-management/SKILL.md`. Read it first. For one task at a time on a schedule, there is `x_System/Skills/automations/task-helper/SKILL.md`.

## Steps

1. **Bring the list up to date**: run `check-completion.py`, `rank-tasks.py` and `task-liveness.py due` from `x_System/Skills/task-management/scripts/`. Without commands, read the notes.
2. **Sort by who has the next step**: an agent, the owner, or someone else. Most tasks marked for the owner have a step before theirs that an agent can do.
3. **Take the top five with an agent step.** Check each at its source and record what you found. Record `done` for what is done, leave it for the owner to confirm, and take the next one.
4. **Do that step to the end**: the fact found, the draft saved unsent, the options compared, the form filled in up to the signature.
5. **Write it into each note**: current state, findings with links, `next_action`, one log line.
6. **Check in on waits** whose `check_in` date has come: did it happen? If not, draft a short, friendly reminder and save it unsent.
7. **Rebuild the index** with `regen-index.py`.

## Report

> Five moved, two closed. One needs you.
> **Choose the van lease by Friday, or the price goes up.** I'd take the 36-month one: it costs less in total, and you kept the last van four years. Comparison: [open].

At most three decisions, most serious first, each complete on its own. Then one line on the rest.

## Rules

- Finish one task before the next. Five half-done tasks help nobody.
- Never send, pay, sign, book, publish or delete.
- If the same task stays stuck twice, say why in one sentence and suggest dropping it, changing it or handing it over.
