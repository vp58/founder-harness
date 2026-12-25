---
name: update-profile
description: Bring one person's, company's or place's note fully up to date from everything the owner has connected. Use for "update profile", "add to profile", "sync profile", or after a call, meeting or run of emails.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Update Profile

Before an important conversation the owner reads one note. This skill makes sure that note is right, current and shows where each fact came from.

## 1. Settle who or what it is

Find the note in `Atlas/People/`, `Atlas/Companies/` or `Atlas/Places/`. Check aliases. If two entries could match, ask one short question. A new, important person goes to `x_System/Skills/comms/person-research/SKILL.md` first.

## 2. Gather what is new

Look in every source the owner has connected, and only there:

- this folder: other notes, meetings, tasks, daily logs, the inbox folder
- email with that person or domain, in both directions, whole threads
- calendar: past and planned meetings
- file storage: proposals, contracts, shared documents
- the company's own website for title, address and news
- call transcripts, team chat or a CRM, if the pack for it is on; follow that pack's skill

Write down facts, dates and links. Skip what the note already has. If a source could not be read, note that. Do not treat it as empty.

## 3. Update the note

Use the layout in `x_System/Skills/vault-ace/reference/people-profiles.md`.

- Lead with who they are to the owner and where things stand today.
- Date each new fact and link its source.
- List open promises in both directions.
- Replace facts that are out of date. Keep the owner's own words.
- Two sources disagree: write both, with dates, and mark it unconfirmed.
- Link the people, companies and meetings involved, and link back from them.

Never guess contact details. An address counts only if you saw it in a message from the person or on their employer's own site.

## 4. Address books and other systems

Changing a contact card, or a record in another system, needs the owner's yes to the exact change: which card, which field, old value, new value.

Before you suggest merging or deleting two contacts, find out who each one is. A shared phone number may be an office or a household. The same name may be two people. A wrong merge loses data that nobody notices for months.

## 5. Report

- what changed in the note, with a link
- promises or dates the owner should know about
- which sources you read, and which you could not
- changes elsewhere that wait for a yes
