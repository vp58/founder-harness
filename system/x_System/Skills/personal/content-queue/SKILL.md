---
name: content-queue
description: View and manage the content scheduling queue. Shows published, scheduled, pending, and empty slots. Use with /queue.
argument-hint: (no arguments) | skip [slot_id] | reschedule [slot_id] [date]
user-invocable: true
allowed-tools: Read, Write, Edit
deps:
  - personal/daily-content-written
version: 1.2
last_updated: 2026-09-24
exportable: true
---

# Skill: Content Queue Viewer

View and manage the scheduled content queue.

## Triggers

- `/queue` - show full queue
- `/queue skip slot-2026-04-08-01` - remove a slot from queue
- `/queue reschedule slot-2026-04-08-01 2026-04-12` - move a slot to a new date

## Queue File

`x_System/Skills/personal/daily-content-written/_queue.json`

Validate the queue before approval and before publication:

```bash
python3 x_System/Skills/personal/content-queue/scripts/validate_queue.py
```

Approved slots must include a canonical `idea_id`, every required working artifact,
and a valid ISO 8601 `scheduled_at`. If performance guidance shaped the draft,
store the applied guidance IDs in `learning_applied` as an array. Store
`["none-insufficient-evidence"]` when evidence was insufficient. An empty array is
not a recorded learning decision. The publisher fails closed if canonical identity is
missing, because an untraceable post cannot close the learning loop.

## Display Format

When invoked with no arguments, print:

```
Content Queue - [today's date]

PUBLISHED (last 7 days):
- [date] - [idea_title] - LinkedIn / X / AL

SCHEDULED - APPROVED (auto-publish confirmed):
- [date, time ET] - [idea_title] [approved]

SCHEDULED - PENDING REVIEW (drafts ready, awaiting the owner approval):
- [date slot] - [idea_title or "draft pending"]

EMPTY SLOTS (next 14 days with no post):
- [list of dates with no scheduled content]

---
Run /daily-content-written --batch N to fill empty slots.
```

## Operations

### Skip a slot

`/queue skip [slot_id]`

Sets `status: skipped` on the slot. The date becomes available for other posts. Does not delete the working docs.

### Reschedule a slot

`/queue reschedule [slot_id] [YYYY-MM-DD]`

Updates `scheduled_at` to the new date (keeps the same time). Verifies no conflict with existing approved slots on that date.

### Clear old published entries

`/queue clear-published`

Moves all `status: published` entries older than 30 days to an `archive` array in `_queue.json`. Keeps the queue file lean.

## Rules

- Never delete working docs via this skill (only status updates)
- Rescheduling to a past date is blocked (warn the owner)
- Two approved slots on the same date is blocked by default (warn but allow with explicit confirm)

[[Work]]
