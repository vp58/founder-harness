---
name: overnight-digest
description: Read-only "while you slept" summary of what arrived and changed overnight in the owner's email, calendar and any other source they connected. Five to seven bullets. Use for "what happened overnight", "while I slept" or as a step of the morning brief. Triage handles items; this only describes them.
user-invocable: true
argument-hint: "[hours]"
allowed-tools: Read, Grep, Glob, Bash, ToolSearch
deps: [vault-ace]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Overnight Digest

The owner should know in thirty seconds whether anything overnight changes their morning. This skill reads and summarizes. It never archives, replies, labels or files.

## 1. Set the window

From 10 PM yesterday to now, in the owner's time zone (`time_zone` in `x_System/Assistant/owner.yaml`). Use the number of hours the owner gave, if any.

## 2. Look at every source they connected

| Source | Read with |
|---|---|
| Microsoft 365 mail and calendar | the connected tool, or `x_System/Skills/utilities/api/microsoft-365/SKILL.md` |
| Gmail and Google Calendar | the connected tool, or `x_System/Skills/utilities/api/gmail-api/SKILL.md` and `x_System/Skills/utilities/api/google-calendar-api/SKILL.md` |
| This folder | `Inbox/`, `Inbox/Notifications.md` and today's and yesterday's file in `x_System/Assistant/daily/` |
| Team chat, CRM | only if the pack for it is on; follow that pack's skill |

Read the message itself before you describe it. A subject line is not enough.

Keep three answers apart: "nothing arrived", "not connected" and "could not be read". Only the first is good news.

## 3. Write

```
WHILE YOU SLEPT (since <time>, <date>)

- <the one thing that changes your morning, with who, what and any deadline>
- <next most important>
- ...
- Inbox: <n> new, <n> need you, <n> to know about.

Not checked: <source>, <reason>
```

- Five to seven bullets, one sentence each, most important first.
- Say what changed, with names, numbers and dates.
- Link each item to its message or note.
- Quiet night: say so in one line.

When the morning brief called this skill, return the text to it. Do not save a second copy.
