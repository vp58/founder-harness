---
name: recap
description: Summarizes the most important context from recent conversations, meaning decisions made, work in progress, pending actions and anything that needs follow-up. Use for "recap", "catch me up", "where were we", or at the start of a session after a break.
user-invocable: true
argument-hint: "[optional: number of days to look back, default 3]"
allowed-tools: Read, Glob, Grep, Bash
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Recap

A short briefing that answers one question: what do I need to know and do next? It is not a history.

## Read

1. `x_System/Assistant/daily/YYYY-MM-DD.md` for the last 3 days, or the number the owner gave. Newest first.
2. `x_System/Assistant/MEMORY.md` for decisions and active projects.
3. `Efforts/Tasks/Active/*.md`: titles, due dates and status.
4. `Inbox/Notifications.md`, if it exists, for anything a schedule reported.

A log may be out of date. Before you call something open, check the task or file it points to.

## Write

```
## Recap, <date>

### Needs you
- <decision or action>, <why now>, <link>

### In progress
- <work>, <next step>, <what blocks it>

### Done
- <what was finished or decided>

### Still open
- <started or promised, never closed>

### Good to know
- <deadline, trip or change that affects the next few days>
```

## Rules

- "Needs you" comes first, with the most costly delay at the top.
- Be exact. "The customs form is filled, page 3 needs your signature" is useful. "Paperwork is ongoing" is not.
- Leave out an empty section.
- Two minutes to read, at most.
- If a day has no log, say so in one line when it matters. Do not guess what happened.
