---
name: attio
description: Attio CRM triage. Reviews open tasks assigned to the owner, surfaces overdue and due-today items, cross-references with Obsidian tasks, and handles Attio and HubSpot call recordings.
user-invocable: true
argument-hint: "[all|overdue|recent]"
allowed-tools: Read, Write, Edit, Grep, Glob, ToolSearch
deps: [attio, hubspot-api, task-management, mention-sync, comms]
version: 1.3
last_updated: 2026-05-25
exportable: true
---

# Skill: Attio CRM Triage

Processes Attio tasks assigned to the owner to zero. Every open task must reach a resolution: completed, snoozed, reassigned, converted to Obsidian task, or acknowledged.

**Before starting:** Load these references:
- `../reference/principles.md` (presentation rules, safety tiers, priority)
- `x_System/Assistant/triage/rules.md` (learned rules)
- `x_System/Skills/utilities/attio/SKILL.md` (CRM operations, record workflow)
- `x_System/Skills/task-management/SKILL.md` (Obsidian task creation)
- `x_System/Skills/comms/SKILL.md` (shared voice and safety policy; route to channel rules for draft specifics)

## Key Config

- The owner's workspace member ID: `00000000-0000-4000-8000-427459664934`
- Attio person URL: `https://app.attio.com/owner/person/{record-id}/overview`
- Attio company URL: `https://app.attio.com/owner/company/{record-id}/overview`

## Scope

Argument: $ARGUMENTS (default: `all`)

- `all` - All open tasks, any deadline
- `overdue` - Only tasks with deadline < today
- `recent` - Only tasks created in the last 14 days

## Session Flow

### 0. Attio-First Gate (Mandatory)

For every person/company item, check Attio first before any other system:

1. `mcp__claude_ai_Attio__search-records` (people/companies)
2. If record exists, use Attio as the primary context source
3. Only then check Gmail, vault, Apollo, or web for missing details

Do not draft outreach, classify relationship state, or mark tasks complete until this gate is done.

### 1. Fetch All Open Tasks

Use `mcp__claude_ai_Attio__list-tasks` with:
- `assignee_workspace_member_id`: The owner's ID
- `is_completed`: false
- `sort_by`: deadline_at
- `sort_direction`: asc
- `limit`: 10

Paginate with `offset` until `has_more` is false. Collect all open tasks.

### 2. Classify by Urgency

| Category | Criteria | Presentation |
|----------|----------|-------------|
| **Overdue** | deadline < today | P1, present first, one at a time |
| **Due today** | deadline = today | P1, present after overdue |
| **Due this week** | deadline within 7 days | P2, present individually |
| **No deadline** | deadline is null | P3, present individually |

### 3. Cross-Reference with Obsidian

For each Attio task, grep `Efforts/Tasks/Active/` and `Efforts/Tasks/Completed/` for matching keywords (person name, company name, task content). If an Obsidian task already covers the same action:
- Note the link in presentation
- Offer to complete the Attio task if the Obsidian task is done

### 4. Linked Record Context

For tasks linked to a person or company record, include:
- Record name and type (person/company)
- Direct Attio URL
- Any vault profile link (`Atlas/People/` or `Atlas/Companies/`)

### 4a. Research and Log to Comment (Mandatory When Researching)

When a task is researched (either proactively or when the owner requests research), all findings must be saved back to an Attio comment on the linked record before presenting action options. This is not optional.

**Research sources to check:**
- Attio record: current title, company, tags, existing notes, call recordings
- HubSpot record: contact/company, associated calls, Zoom/support call recordings, recording review transcripts
- Gmail (personal + work): search by person name and company for recent threads
- Vault: `Atlas/People/` and `Atlas/Companies/` for existing profiles
- `Efforts/Tasks/` for related Obsidian tasks

**After research, create an Attio comment on the linked record** via `mcp__claude_ai_Attio__create-comment` with:
- `parent_object`: `"people"` or `"companies"`
- `parent_record_id`: the record's ID
- `content`: structured research summary including: who they are, relationship history, last interaction date, key context from emails/calls, and recommended next action

Use Attio notes only for initial source/origin context when a record is first created. Detailed logs belong in comments.

### 5. Present Items

Follow shared presentation rules from `principles.md`. For each task:

```
########
[Plain language: what needs to happen, who it involves, how overdue]
########

Task: [content]
Linked to: [Person/Company name] ([Attio URL])
Deadline: [date] ([X days overdue / due today / due in X days])
Created: [date]
Vault: [[Person Name]] (if profile exists)

1. Complete in Attio
2. Create Obsidian task + complete Attio
3. Snooze (update deadline)
4. Expand and research full context
5. Reassign
6. Skip
```

### 6. Actions

**Complete:** Mark `is_completed: true` via `mcp__claude_ai_Attio__update-task`. Only complete when the underlying action is fully resolved: meeting booked, relationship closed, or task is genuinely no longer relevant. Tier 2 confirmation for batch, Tier 1 for individual.

**Follow-up sent (snooze, do not complete):** When a follow-up email or message is sent but no response received yet, the task is NOT done. Snooze the task to +7 days (or per comms cadence) so it resurfaces for the next check. Sending outreach is the middle of the process, not the end. The goal is a response or meeting, not the send itself.

**Draft hygiene (mandatory):** When drafting outreach from an Attio task, treat all task fields as internal-only unless explicitly requested for the recipient. Never include task metadata in the outbound message, including deadline, overdue status, priority band, queue/order, task ID, source_id, or internal CRM URLs. Run a final scrub before presenting the draft.

**Create Obsidian task:** Follow task-management skill template. Set `source: attio`, `source_id: [task_id]`. Include Attio URL in Resources. Then complete the Attio task.

**Snooze:** Update deadline via `mcp__claude_ai_Attio__update-task` with new `deadline_at`. Ask for new date.

**Reassign:** Update `assignee_workspace_member_id` via `mcp__claude_ai_Attio__update-task`. Ask for assignee name, look up workspace member ID.

### 7. Call Recording Check

When processing tasks linked to a person, check for recent call recordings:
- `mcp__claude_ai_Attio__search-call-recordings-by-metadata` with person name
- Search HubSpot for the linked person/company, inspect associated call objects, and load recording review transcripts when `hs_call_has_transcript=true`
- Also search the Google Meet "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`): `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json`, then match by title/time/attendee. Prefer the "Notes by Gemini" Doc for text. See `utilities/call-recordings` Phase F; canonical source list: `utilities/call-recordings/CALL_SOURCES.md`.
- Also search Wispr Flow background meeting notes: `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<person or company>" --json` (plus `wispr-flow` MCP for cross-device calls).
- If found in Attio, Wispr Flow, Gong, HubSpot, or Google Meet, surface summary and offer to save to `Efforts/Work/Meetings & Sessions/`

### 8. Overdue Task Review

**Never bulk-close or offer to bulk-complete Attio tasks. Work through every task individually, one at a time.** Every task represents a relationship worth reviewing, regardless of how overdue it is. A task overdue by 6 months may still be a valuable follow-up.

Do NOT present groupings with "Close all X as stale" as an option. Do NOT offer "Complete All". Each task gets its own presentation, its own decision. Efficiency comes from batching similar actions (e.g. drafting multiple follow-up emails at once), not from skipping the review step.

For tasks overdue by 90+ days, flag them as stale in the presentation but still present them one at a time.

### 8a. Batch Research Mode (Stale Tasks)

When there are 10+ stale tasks, offer "batch research all and suggest next steps" as an option. This is for research and recommendations only, never for bulk execution.

**Workflow:**
1. Present the full stale inventory as a summary table (person, task, due date, days overdue)
2. Group by type: work/partnership, generic follow-ups, personal/social
3. On approval, launch parallel research agents (5 contacts per agent) using `mcp__claude_ai_Attio__get-records-by-ids`
4. Each agent returns: name, title, company, location, last interaction, connection strength, tags, Attio URL, and a recommendation

**Recommendation categories:**
- **Send to the commercial team**: Work contacts with commercial value (SI partners, strategic partnerships, pipeline leads). Route via the designated delegation channel.
- **Snooze (the owner personal)**: Personal/social connections, confidential contacts (see 8b), or contacts worth a quick personal ping
- **Review with the owner**: Any task where the right action is unclear

Batch research surfaces recommendations. Then present each task one at a time for the owner to decide. Never execute recommendations without individual review.

### 8b. Confidential Contact Flagging

Contacts matching the configured restricted-contact criteria are **confidential**. These must:
- NEVER be routed through delegates or any team channel
- NEVER appear in the delegation channel or team-facing content
- Only be handled by the owner personally
- Be snoozed (not completed) unless the owner explicitly closes them

Check `tag_1`, `job_title` and `description` against the configured confidentiality criteria.

### 8c. Duplicate Record Merge Delegation

When duplicate Attio records are identified (same person or company with multiple records), and the merge cannot be done via API:

1. Post a task to the designated Slack delegation channel for the designated CRM administrator to merge in the Attio UI
2. Include: which record to keep (with Attio URL), which record to merge into it (with Attio URL), and why they are duplicates
3. Use the Slack API skill (not MCP) per vault rules

### 9. Log

Write processed items to the Attio section of the daily session log (`x_System/Assistant/triage/YYYY-MM-DD.md`):

```
| Time | Session | Channel | ID | From | Subject/Summary | Action |
|------|---------|---------|-----|------|-----------------|--------|
| 10:00 | am-1 | Attio | EXAMPLE-ID | @ExampleBot | follow up on the fictional moonbase tour | completed |
```

## Summary Stats

At the end of Attio triage, show:
```
ATTIO TRIAGE COMPLETE
  Open tasks:     [before] > [after]
  Completed:      X
  Snoozed:        X
  Created in Obs: X
  Stale cleaned:  X
  Remaining:      X
```

[[Work]]
