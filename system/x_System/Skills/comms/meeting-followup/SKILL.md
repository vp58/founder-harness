---
name: meeting-followup
description: After a meeting, make sure nothing promised gets lost. Reads the notes or transcript, lists who promised what, checks what is already done, does what can be done and drafts the follow-up message. Use for "follow up on yesterday's meetings", "what did I promise", "write the follow-up" or after any call with people outside the company.
user-invocable: true
argument-hint: "[date, person or meeting]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [task-management, comms, comms/person-research]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Meeting follow-up

People judge the owner by what happens after the meeting. This closes the gap between what was said and what was done.

## What good looks like

> Two outside meetings yesterday.
> **Alex, Example Ltd**: you promised the price list. It is attached to a reply in your Drafts folder.
> **Sam, Sample GmbH**: nothing open on your side. Sam owes you the signed form by Friday.

## Steps

### 1. Find the meetings

No date given means yesterday, in the owner's time zone. On a Monday, include Friday. Take meetings with at least one person from outside the company. Leave out cancelled ones and ones the owner declined.

### 2. Find what was really said

Look for a transcript, a recording, the owner's notes in `Efforts/Work/Meetings & Sessions/` or `Inbox/`, and email sent after the meeting.

If there is no record, say so and ask the owner for two lines. Never write what "must have been" said. A calendar entry shows who was invited, not who came.

### 3. List the promises

For each one: who, what, by when, and the words that prove it. Keep "we could" and "maybe" apart from promises.

### 4. Check what is done

Before you call something open, look in the Sent folder, in the tasks (`Efforts/Tasks/Active/` and `Efforts/Tasks/Completed/`), in shared files and in chat. Many things are finished within the hour.

### 5. Do the work

Find the file, make the list, look up the answer. Do it before you write, so the message can say "here it is" and not "I will send it".

### 6. Draft one message per person

Follow `x_System/Skills/comms/SKILL.md`. Reply in the existing thread when there is one. Keep it to what was agreed, what is attached, and who does what next. No summary of things everybody already knows. If nothing is owed and nothing needs to be confirmed, a message is not needed.

The draft is saved, not sent.

### 7. Record it

- one task for each promise of the owner that is still open, following `x_System/Skills/task-management/SKILL.md`
- one "waiting for" task when another person's promise matters
- one dated line in each person's note in `Atlas/People/`, if you learned something lasting

## Report

One or two lines per meeting. First what needs the owner, then what was done. Leave out meetings with nothing open, or name them in one line at the end. If a source could not be read, say which.
