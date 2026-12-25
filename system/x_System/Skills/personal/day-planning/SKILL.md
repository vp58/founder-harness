---
name: day-planning
description: Turns today's calendar, tasks and waiting messages into a short plan the owner can really finish. Use for "plan my day", "what should I focus on today", or from the morning pulse.
user-invocable: true
argument-hint: "[date]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [task-management]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Day planning

A day plan is worth reading only if the owner can finish it. So it holds few things, each one is still open, and it fits the hours that are really free.

## Before you start

Read `x_System/Assistant/USER.md` for the owner's goals, working hours, time zone and how they like to work. Those choices win over anything here. If the file says nothing about working hours, ask once, save the answer there, and use 9 to 5 on weekdays until you have it.

Use whichever calendar, mail, chat and customer records are connected. Skip a source that is not connected and say so in one line. With nothing connected, plan from the task files and what the owner tells you.

## Steps

1. **Gather.** Today's events, tasks due or overdue, tasks waking up today, and messages waiting on the owner. When the morning pulse called this skill, use what it already found instead of reading everything again.
2. **Check each one is still open.** A task file, a saved list or an email subject can be out of date. Before you tell the owner they must do something, read the whole conversation or record behind it, including what they sent themselves. Drop it if it is done. If you cannot check, say "not confirmed" beside it. Never turn a guess into a demand.
3. **Pick the one that matters most.** Ask what happens, to whom, if it is not done today, and which goal it moves. Choose one specific result, not a category. Say why in a few words.
4. **Add only what fits.** Count the free hours left between events, keep about a third back for the unexpected, then add other tasks in order of what is at stake until the time is used. On a full day that may be none. Offer to move the rest to a named day.
5. **Place them.** Put the main task in the longest quiet stretch, or in the owner's protected time if they have some. Leave time to prepare before a meeting that needs it. Group small jobs together. Do not book or move calendar events unless the owner asks.
6. **Hand over.** If the owner has an assistant or a team, list what someone else could do, clear enough to act on without a question. Write any message as a draft. Nothing goes to another person without the owner's yes.

## What to show

```
Today: [the one result], because [what is at stake]
When: [time]

Also:
- [task], [time or length]

Calendar: [events that need the owner, with any preparation]
Someone else could: [item and who]
Not checked: [source and why]
```

Leave out any line with nothing in it. Birthdays and other information are not tasks.

Called from the morning pulse, return this as a section. Called directly, show it in the chat. Save it only where the owner keeps daily notes.

## When something fails

- No calendar: give the tasks in order, without times, and say the calendar could not be read.
- No tasks: plan around the calendar, then ask what the owner most wants done.
- Neither: ask for the one thing that would make today a good day, and plan around that.

## Related

- `task-management` holds the tasks
- `morning-pulse` calls this skill
- `triage` finds messages waiting on the owner
