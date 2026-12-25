# Task note template

One note per task in `Efforts/Tasks/Active/`. The file name is the title. `scripts/task-action.py --action create` writes this for you.

```markdown
---
date: 2027-01-04
tags: [Task]
task_id: TH-xxxxxxxx
task_status: active
owner: Owner
damage: operations
due: 2027-01-07
next_action: "Agent asks the carrier for a new slot"
waiting_on:
source: "Alex Rivera, email of January 4"
source_link: "https://..."
context: "The Leeds shop runs out on Thursday"
---

## Current state

Three to five lines: what is true now, what is ready, what comes next, and when that was checked.

## Research

What was found, each fact with its link and date.

## Log

- 2027-01-04: Created. Source: Alex Rivera, email of January 4
```

## Fields

Always there: `date`, `tags`, `task_id`, `task_status`, and `source`. Use the others when you have something to say. Leave a field empty rather than guess.

| Field | Values |
|---|---|
| `task_id` | `TH-` and eight small letters or digits. Never changed |
| `task_status` | `active`, `running` (an agent is on it now), `waiting`, `blocked`, `snoozed`, `completed`, `someday` |
| `owner` | `Owner`, or the name of the person who has it |
| `damage` | `safety`, `operations`, `blocking`, `money`, `deadline-lapse`, `relationship`, `low`: what is hurt if it waits |
| `due` | A date someone really set |
| `goal` | The owner's goal this serves, in their words |
| `effort` | `quick` when it takes under 15 minutes |
| `next_action` | Who does what next |
| `waiting_on`, `check_in` | Who has the next step, and when to ask |
| `promised_to`, `promised_on` | A promise the owner made |
| `snooze_until` | Set by a snooze. The task wakes on that day |
| `blocker` | What stops it |
| `project` | The project note it belongs to |
| `source_link` | The message, page or note it came from |

The scripts write these, so leave them alone: `priority_rank`, `priority_score`, `rank_reason`, `ranked_at`, `liveness`, `liveness_checked_at`, `liveness_evidence`, `liveness_override`, `suspected_done`, `suspected_done_evidence`, `suspected_done_at`, `suspected_done_dismissed`, `last_touched`, `reopened`, `completed`.
