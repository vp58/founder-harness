# Email Deep Research Protocol

Canonical spec for running deep research on a single email before it is presented for review. Used by Phase 2 (bulk mode) and one-by-one mode in `triage/email/SKILL.md`.

---

## One file per task

The task's own file in `Efforts/Tasks/Active/` is the single source of truth: summary, source links and all research. Whenever this workflow researches, verifies, ranks or acts on a task, update that task file in the same run: add a dated `## Research refresh YYYY-MM-DD` section (what was checked, findings, source links), refresh the `## Current state` block near the top (3 to 5 lines: latest verified status, next action, date) and set `last_touched` and `verified_at`. Daily logs, big-rocks, briefs, reports and chat posts may point to the task file but never replace it. See [[Atlas/Reference/Rule - One File Per Task]].

## When to Run

- **Bulk mode (Phase 2)**: all emails classified as Important or Personal in the bulk preview
- **One-by-one mode**: every email before it is presented to the owner

## Research Inputs

From the email:
- `from_name`: sender display name
- `from_email`: sender email address
- `from_domain`: sender domain (e.g. `acme.com`)
- `subject`: email subject line
- `body_snippet`: first 200 characters of email body
- `topic_keywords`: 2-3 key topics extracted from subject + body snippet (nouns, names, project names, product names, company names)
- `thread_id`: Gmail thread ID (for dedup)
- `msg_id`: Gmail message ID (for task source_id)

---

## System Checklist

Run all of the following in parallel. Mark each as `ok`, `empty`, or `blocked` with reason.

| System | What to search | Tool/method |
|--------|---------------|-------------|
| Attio | `from_name`, `from_domain` for person + company records; pull notes, open tasks, last activity, call recordings | `mcp__claude_ai_Attio__search-records`, `mcp__claude_ai_Attio__list-tasks`, `mcp__claude_ai_Attio__list-comments`, `mcp__claude_ai_Attio__semantic-search-emails` |
| HubSpot | `from_email`, `from_name`, `from_domain` for contact + company, associated calls, Zoom/support call recordings, recording review transcripts | `mcp__claude_ai_HubSpot__search_crm_objects` (objectType: contacts, companies), plus `hubspot-api` call object and recording review transcript flow |
| Google Meet | recordings/transcripts for any meeting involving `from_name` or company, in the "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`, mp4 + "Notes by Gemini" Docs) | `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --json` then `docs_to_md.py <doc-id> --account work`; see `utilities/call-recordings` Phase F; canonical source list `utilities/call-recordings/CALL_SOURCES.md` |
| Wispr Flow | meeting notes, AI summaries, typed notes, and transcripts mentioning `from_name` or company | `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<name or company>" --json` then `show <id>` (plus `wispr-flow` MCP for cross-device synced meetings) |
| Google Calendar | meetings with `from_email` past 90 days + upcoming 30 days | `gws` calendar search or google-calendar-api skill |
| Gmail | prior threads with `from_email` -- search `from:{from_email}` | gmail-api SKILL.md, list threads |
| Google Drive | docs/files mentioning `from_name` or company name | `gws` drive search |
| Slack | `from_name` + company name in messages | Slack read/search tools |
| Microsoft Teams | `from_name` + company name across channels and chats, same logical window as Slack | `utilities/api/teams-api`, verified YourCompany tenant |
| Vault People | `Atlas/People/` for a profile matching sender | `Glob`: `Atlas/People/**/*{from_name}*.md`; fallback `qmd` lex search |
| Vault Companies | `Atlas/Companies/` for a profile matching sender company | `Glob`: `Atlas/Companies/**/*{company}*.md`; fallback `qmd` lex search |
| Vault Tasks | `Efforts/Tasks/Active/` and `Efforts/Tasks/Waiting/` for tasks related to sender or topic | `Grep` on sender name + topic keywords across task files |
| qmd - person | `from_name`, `from_domain` | `mcp__qmd__query` type:lex + type:vec |
| qmd - topics | each of `topic_keywords` | `mcp__qmd__query` type:lex + type:vec |

If a system is unavailable (token expired, API error), mark it `blocked: [reason]` and continue the rest. Do not abort the research pass due to a single system failure.

---

## Person Lookup Dedup Logic

Multiple systems may return the same person. Deduplicate as follows:
1. Attio is the system of record for contacts. If Attio has a record, use it as the primary identity.
2. HubSpot is secondary. If Attio has no record but HubSpot does, use HubSpot.
3. Vault profile is tertiary. Use if no CRM record exists.
4. If all three exist: merge into one summary, noting discrepancies in role/company if they differ.

---

## Topic Extraction Method

From subject + first 200 characters of body:
1. Remove common stopwords (re:, fwd:, hi, thanks, following up, quick question, etc.)
2. Extract: proper nouns (company names, product names, people names), action keywords (proposal, invoice, contract, renewal, demo, intro, reference), and domain terms (sales, legal, finance, engineering, etc.)
3. Select top 2-3 most specific terms. Prefer named entities over generic action words.

Examples:
- Subject: "Re: CompanyB PoC scope" -> topics: `CompanyB`, `PoC`, `scope`
- Subject: "CompanyC renewal - action needed" -> topics: `CompanyC`, `renewal`
- Subject: "Quick intro - PersonD from Acme" -> topics: `PersonD`, `Acme`, `intro`

---

## Research Brief Format

Store in the session JSON under `research.{msg_id}`. Also displayed inline when the email is presented in one-by-one mode.

```
RESEARCH BRIEF - {msg_id}
sender: {from_name} <{from_email}>
researched_at: {ISO timestamp}

PERSON:
  attio: [record URL or "not found"]
  hubspot: [contact ID or "not found"]
  vault_profile: [file path or "not found"]
  role: [current role/company from best available source]
  last_activity: [last Attio activity date or "unknown"]
  relationship_summary: [1-2 sentences: how we know them, any deals, history]

PRIOR EMAIL THREADS:
  count: [N threads found]
  last_thread: [subject + date of most recent]

CALENDAR HISTORY:
  past_meetings: [count in last 90 days, last meeting date]
  upcoming_meetings: [count in next 30 days, next meeting date]

RELATED VAULT TASKS:
  [task title + status, or "none"]

RELATED VAULT NOTES:
  [file paths, or "none"]

TOPIC CONTEXT:
  [key_topic_1]: [1-2 sentences of vault/CRM context on this topic]
  [key_topic_2]: [1-2 sentences]

PROPOSED ACTION:
  [concrete proposed action for this email with brief rationale]

SYSTEMS CHECKED:
  attio: ok | empty | blocked: [reason]
  hubspot: ok | empty | blocked: [reason]
  calendar: ok | empty | blocked: [reason]
  gmail: ok | empty | blocked: [reason]
  drive: ok | empty | blocked: [reason]
  slack: ok | empty | blocked: [reason]
  teams: ok | empty | blocked: [reason]
  vault_people: ok | empty | blocked: [reason]
  vault_tasks: ok | empty | blocked: [reason]
  qmd: ok | empty | blocked: [reason]
```

---

## Attio Comment Template

If an Attio record exists for the sender, add a comment to the person record:

```
[TRIAGE {YYYY-MM-DD}] Email received: "{subject}"

Summary: {1-2 sentence email summary}

Proposed action: {proposed action}

Gmail link: {gmail read URL}
```

Do not add the comment if:
- No Attio record exists for the sender
- An identical comment was added within the last 7 days (same subject/thread)

---

## Vault Profile Update Rules

Update an existing vault profile (`Atlas/People/` or `Atlas/Companies/`) if:
- The email reveals a role or company change (update `## Profile` section)
- The email reveals a new relationship context not in the profile (append to `## Key Moments`)
- The email is from someone not yet in the vault but who has an Attio record (create new profile stub)

Do not create a new profile stub for cold outreach, newsletters, or automated notifications.

---

## Vault Task Rules

Before creating a new task, run the task-match gate:
1. Search `Efforts/Tasks/Active/` and `Efforts/Tasks/Waiting/` for tasks with matching sender name or topic keywords
2. If a match exists: update the existing task with new context (append to Resources or Body), do not create a new one
3. If no match: create a new task using the canonical template from `task-management` skill, set `source: gmail`, `source_id: msg_{gmail_id}`, include the research brief in Resources

Task title format: `[Action] re: {subject summary} - {from_name}`

Examples:
- `Review and respond to CompanyB PoC scope feedback - PersonE Smith`
- `Follow up on CompanyC renewal - PersonD PersonF`
