---
name: intro
description: Introduce one person to another by email. Checks that both sides want it, finds the right addresses, picks the shape of the introduction and saves the draft for the owner. Use for "introduce Alex to Sam", "make an intro", "connect these two" or "can you put me in touch with".
user-invocable: true
argument-hint: "[person A] to [person B] about [reason]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [comms, comms/email, comms/email/intro-email-writing, comms/person-research]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Introductions

An introduction spends the owner's good name with two people at once. It must be wanted by both, make sense to both, and take each of them less than a minute to answer.

## What good looks like

> Sam said yes on Tuesday. The draft to Alex and Sam is in your Drafts folder: one line on each of them, why they should talk, and Alex goes first. Nothing was sent.

## Steps

### 1. Be sure who they are

Run `x_System/Skills/comms/person-research/SKILL.md` for both people. Confirm the full name, the current job and an address that works today. If two people share the name, ask the owner which one. Never guess an address from a pattern.

### 2. Check that both sides want it

| What you find | Do this |
|---|---|
| Both have said yes, in writing or to the owner | Write the introduction |
| Only one has asked | Write a short note to the other person first, asking if they are open to it, with an easy way to say no |
| Nobody has asked, it is the owner's idea | Ask the person who gives more time first |
| Either one said no before | Stop and tell the owner |

The owner can say that both sides are fine with it. That is enough.

### 3. Pick the shape

Read `x_System/Skills/comms/email/intro-email-writing/SKILL.md` and pick one. The forwardable note is the default when the other person has not agreed yet.

### 4. Check what each may know

- Say only what the person would say about themselves in public, or what they agreed to share.
- Leave out money, health, job hunting, disputes and anything told in confidence.
- Do not add a booking link, a deadline or a promise of anyone's time, unless the owner asked for it.

### 5. Show and save

Follow the approval steps in `x_System/Skills/comms/SKILL.md`: show the exact draft with sender, recipients, subject and full text, then ask one plain question. Save it as an unsent draft in the owner's mailbox.

If the introduction continues an email thread, reply in that thread.

### 6. After it went out

Only when the message is really in the Sent folder:

- add one dated line to both notes in `Atlas/People/`: who, to whom, why
- if the owner promised something in it, make a task

Do not chase. Two busy people may take a week. Look once after 10 days, and tell the owner only if a reply is waiting for them.

## Never

- Never introduce someone who has not agreed, when you could have asked.
- Never write that someone "would love to meet" if nobody heard them say it.
- Never put both addresses in one message before both said yes.
- Never send. The owner sends it.
