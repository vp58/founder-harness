---
name: tasks
description: Go through the owner's task notes. Wakes tasks whose date has come, finds what is overdue, checks what is already done, presents what needs a decision one at a time, and rebuilds the task index.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [task-management, comms]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Task Triage

A task list is only useful if the owner can trust it. So before you show a task, make sure it is still real.

**Read first:** `../reference/principles.md` and `x_System/Skills/task-management/SKILL.md`. If this page disagrees with them, they win.

Each task has one file in `Efforts/Tasks/`. What you learn about a task goes into that file, not only into a report.

## 1. Choose what to show

Read every file in `Efforts/Tasks/Active/`.

| Status | Do |
|---|---|
| `active`, `waiting` | show |
| `snoozed`, date is today or earlier | wake it: `task_status: active`, remove `snooze_until`, add a log line; then show |
| `snoozed`, date is later | leave out |
| `snoozed`, no date | leave out unless asked |
| `someday` | leave out unless asked |

## 2. Check that it is still open

For each task, look at the source today:

- **Did the owner already do it?** Search sent mail to that person for the last 14 days, the calendar, and the daily logs.
- **Did a colleague already handle it?** Read the last messages of the thread. If the other person has what they need, the owner does not need to write.
- **Has it stopped mattering?** The date passed, the deal closed, or the other side withdrew.

Done or handled: say so with the evidence, and offer to close it. Do not show a draft.

A message went to this person in the last 24 hours: do not offer another. In the last 14 days: say so before you show a draft.

If you could not check a source, record the task as `unverified`. Show it after the others under "Not confirmed", say what you could not read, and do not ask the owner to act on it. If safety, a running delivery or a lot of money is at stake, put it first in that group.

## 3. Order

1. Overdue
2. Due today
3. Woken today
4. Waiting on someone else, longest first
5. No date
6. Not confirmed, whatever its date

Within a group, the order is what goes wrong if it waits: who is hurt, whether it can be undone, and whether someone is stuck.

## 4. Show one at a time

- title, date, and why it matters, in one or two lines
- where it stands today, and the latest message in full if it is about a message
- everything needed to decide, on the page. If the task says "approve the five changes", show the five changes
- the prepared work: a draft, a comparison, a filled form
- choices: do it, change it, snooze until a date, give it to someone, move to someday, close

After each answer, make the change, confirm it in one line, then show the next.

A draft is shown in full and saved as a draft. The owner sends it from there. Only with a pack that can send may you send it, after a plain yes to that exact text.

## 5. Loose notes in the task folder

A file without the usual top section is a capture, for example from a voice memo app. Search active and finished tasks and the person's note for the same subject. New: turn it into a proper task and keep the original text. Already covered: add what is new to the existing task and ask before you remove the capture.

## 6. Finish

Rebuild `Efforts/Tasks/_Task Index.md` the way the task-management skill describes. Report: closed, changed, woken, waiting, and anything that needs an answer.
