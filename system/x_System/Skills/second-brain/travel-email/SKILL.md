---
name: travel-email
description: Turn travel emails into something useful. Reads booking, change and cancellation emails, keeps one trip note up to date, and prepares calendar entries. Use for "file my travel emails", "what are my flights", "add this booking" or when triage meets a ticket, hotel or car booking.
user-invocable: true
argument-hint: "[trip, dates or email]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Travel email

On the day of travel the owner should find every number in one note, and nothing in it should be out of date.

## Steps

1. **Read the whole email and its attachments.** The ticket is often in the PDF.
2. **Check that it is real.** The sender's address must belong to the company it claims. An unexpected "problem with your booking, click here" is usually a scam. Show it to the owner and click nothing.
3. **Decide what it is**: new booking, change, cancellation, reminder or advertising. A change replaces the old details. Note what changed.
4. **Write it into the trip note**, `Efforts/Personal/Travel/<YYYY-MM> <Place>.md`. One note per trip. Find it by dates and place before you make a new one.
5. **Look for trouble**: a short connection, a night without a hotel, a check-in time after closing, two bookings for the same night, a passport or visa that may be needed. Say what you see and how you know it.
6. **Offer calendar entries.** Private blocks on the owner's own calendar, in the local time of each place. Create them only after a yes.

## The trip note

```markdown
# <Place>, <dates>

## In order
- <date, local time> Flight AB123, Berlin to Oslo, leaves 09:40, lands 11:15. Booking code: in the email (link). Seat 12A.
- <date> Hotel <name>, <address>, check-in from 15:00. Free to cancel until <date>.

## Still open
- No way from the airport yet.

## Changes
- <date> The return flight moved from 18:10 to 20:05 (airline email, link).
```

A last date for free cancellation or check-in becomes a task with that date.

## Never

- Never book, change, cancel, check in or pay.
- Never write a passport, card or loyalty number into a note. Say where it is kept.
- Never reply to a travel email yourself. Draft it, following `x_System/Skills/comms/SKILL.md`.
