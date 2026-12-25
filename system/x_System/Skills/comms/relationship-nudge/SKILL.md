---
name: relationship-nudge
description: Finds two or three people the owner would be glad to hear from again, with a true reason to write now and a ready draft. Use for "who should I catch up with", "who have I lost touch with" or as a part of the daily brief.
user-invocable: true
argument-hint: "[customers | suppliers | partners | friends | all]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, ToolSearch
deps: [comms, comms/person-research]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Staying in touch

Good relationships fade when nobody writes. This finds a few people worth a message this week, and gives a real reason for each. Three good ones are better than ten.

## What good looks like

> **Alex Rivera**, customer since 2021. You last wrote on March 3. Alex's company opened a second depot last week (link). A short note is in your Drafts folder.

## Steps

### 1. Make the list of who matters

- people the owner marked as important in `x_System/Assistant/USER.md` or in `Atlas/Reference/Working Relationships Ledger.md`
- notes in `Atlas/People/` that show a real relationship
- people the owner wrote to often in the past two years, and who wrote back
- the CRM, if there is one

### 2. Find when they last had contact

Check email, calendar, chat and meeting notes. Use the latest real contact in either direction. A newsletter or an automatic reminder is not contact.

If a source cannot be read, say "no contact found in <sources>", not "you have not spoken".

### 3. Decide who is due

| Person | Look again after |
|---|---|
| Customers, partners and people the owner depends on | 30 days |
| Good contacts and past colleagues | 90 days |
| Everybody else | Only when there is news |

The owner can change these. Leave out anyone who asked for no contact, anyone with an open dispute, anyone with a message still waiting for their reply, and anyone suggested in the past 30 days.

### 4. Find a true reason

Something new on their side, something the owner promised, a thing they would find useful, or a date that matters to them. Check it today. If there is no reason, take the next person. "Just checking in" is not a reason.

### 5. Write it

Run `x_System/Skills/comms/person-research/SKILL.md` first: are they still in that job, and is that still the address? Then draft a few lines the way the owner would write to a person they know. No sales pitch, unless the owner asked for one. Save it as a draft.

## Report

At most three people, each with the last contact, the reason with its link, and where the draft is. If nobody is due, say "Nobody is due this week."

Note the names and the date at the end of `Atlas/Reference/Working Relationships Ledger.md`, so the same person does not come up again too soon.
