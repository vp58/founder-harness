---
name: record-enrichment
description: CRM and vault hygiene pass. Ensures all people, companies, and interactions from recent activity are properly recorded in Attio and the vault, with cross-links between systems.
user-invocable: true
argument-hint: "[hours]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [utilities/attio, utilities/api/teams-api, vault-ace]
version: 1.1
last_updated: 2026-08-28
exportable: true
---

# Skill: Record Enrichment

CRM and vault hygiene pass that runs as part of the morning pulse. As the pulse scans calls, calendar, emails, and conversations, this step ensures every person, company, and interaction is properly recorded across systems with cross-links.

This is housekeeping, not analysis. It runs after the context-gathering steps (call recordings, calendar, company pulse) so it has the full picture of who the owner interacted with and what happened.

**Scope boundary with meeting-followup:** This skill handles CRM record creation/existence and vault profile creation/updates. Meeting follow-up (Step 14) handles follow-up completeness: did the owner send a follow-up email? Is there a follow-up task? Both may touch the same Attio profiles, but enrichment ensures the record exists and is current, while follow-up checks that actions were taken.

## Dependencies

- `x_System/Skills/utilities/attio/SKILL.md` - CRM record operations
- `x_System/Skills/vault-ace/SKILL.md` - vault filing conventions
- What the morning pulse read (call recordings, calendar events, company pulse events)

## Trigger

- Called by `morning-pulse` 
- `/utilities/record-enrichment` (direct invocation)
- "Update CRM records", "sync contacts", "CRM hygiene"

## Inputs

When called from morning pulse, consumes:
- Call recording vault notes from Step 1
- Calendar events from Step 2
- Company pulse events
- Recent emails scanned during company pulse

When called directly, scans the last 24 hours of vault activity.

## Workflow

### Step 1: COLLECT ALL ENTITIES

Scan all data gathered so far for people and companies mentioned:

- **Call recordings** - every participant on every call
- **Calendar events** - every attendee on today's meetings and yesterday's meetings
- **Company pulse events** - people and companies mentioned in Slack, Microsoft Teams, email, and CRM updates. Sweep Slack and Teams over the same window, use the verified YourCompany tenant for Teams, deduplicate cross-posts, and preserve independent connector coverage states.
- **Inbox notes** - people and companies mentioned in recent vault captures
- **Email threads** - senders and recipients from scanned emails

Build a deduplicated entity list: `[(name, email, company, source, context)]`

### Step 2: ATTIO ENRICHMENT

For each person in the entity list:

**2a. Record existence check:**
- Search Attio by email (primary) or name (fallback)
- If no record exists: create one with available info (name, email, company, title if known)
- If record exists: check freshness (last interaction date, completeness of profile)
- For new or sparse records, run Clearbit enrichment (`x_System/Skills/utilities/api/clearbit-api/SKILL.md`):
  - Person enrichment by email: fills title, company, bio, LinkedIn, Twitter, location, timezone
  - Company enrichment by domain: fills industry, size, funding, tech stack, description, social profiles

**2b. Interaction logging:**
- For each interaction (call, meeting, email thread), add an Attio comment/note to the person's record
- Include: date, type (call/meeting/email), summary (1-2 sentences), link to vault note if one exists
- Skip if an interaction note already exists for the same event (dedup by date + type)

**2c. Company association:**
- Ensure the person is linked to the correct company in Attio
- If the company doesn't exist in Attio, create it with basic info (name, domain, industry if known)

### Step 3: VAULT ENRICHMENT

For every company that is a customer, vendor or partner, add its signed agreements from Dropbox Sign: `python3 x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup "<company>" <domain> <email>` lists every YourCompany agreement with them (order forms, SOWs, NDAs, consulting and partner agreements): status, who signed and on what date, and the request id. `files <id>` saves the signed PDF to `x_System/Attachments/Dropbox Sign/`. Calls queue themselves, so never run lookups in parallel by hand. Details: `utilities/api/dropbox-sign-api/SKILL.md` "Research and legal lookups".

For each person/company that meets the threshold for a vault record:

**Vault record threshold (create/update if any apply):**
- Had a direct call or meeting with the owner
- Is a customer, investor, board member, or strategic partner
- Appears in 3+ interactions in the last 30 days
- Is associated with an active deal or project
- Was manually flagged as important

**3a. Person profiles (`Atlas/People/`):**
- If no vault profile exists: create one with the vault-ace person template
- If profile exists: update with new interaction data, role changes, company changes
- Add wiki links to related call recordings, meeting notes, company profiles

**3b. Company profiles (`Atlas/Companies/`):**
- If no vault profile exists: create one with the vault-ace company template
- If profile exists: update with recent interactions, deal status, key contacts
- Add wiki links to related people, call recordings, deals

### Step 4: CROSS-LINKING

Ensure all artifacts from this morning's pulse are properly interlinked:

**Call recordings** should link to:
- Every participant's vault profile (if one exists): `[[Atlas/People/Name]]`
- The company profile: `[[Atlas/Companies/Company]]`
- Related tasks: `[[Efforts/Tasks/Active/Task Name]]`
- The meeting calendar event (if identifiable)

**People profiles** should link to:
- Recent call recordings they appear in
- Their company profile
- Active deals/projects they're involved in
- Follow-up tasks

**Company profiles** should link to:
- Key contacts at the company
- Recent call recordings
- Active deals
- Relevant effort folders

### Step 5: FORMAT OUTPUT

```
RECORD ENRICHMENT

People processed: [X]
  New Attio records created: [Y]
  Attio records updated: [Z]
  Interaction notes added: [N]

Companies processed: [X]
  New Attio records: [Y]
  Updated: [Z]

Vault profiles:
  People created: [X] | updated: [Y]
  Companies created: [X] | updated: [Y]

Cross-links added: [X]
```

## Error Handling

| Failure Mode | Recovery |
|-------------|----------|
| Attio API fails | Skip CRM enrichment entirely. Log warning. Vault enrichment still runs. |
| Vault write fails | Skip vault enrichment. Attio enrichment still runs. |
| No data from Steps 1-3 | Nothing to enrich. Return "No interaction data available for enrichment." |
| Duplicate detection fails | Proceed with creation but flag for manual review. |

## Rules

- Never delete or overwrite existing Attio or vault data. Only add or update.
- Interaction notes in Attio should be concise (1-2 sentences), not full transcripts.
- Do not create vault profiles for low-priority contacts (newsletter senders, one-time vendors, mass email senders).
- When creating vault profiles, use the vault-ace person/company templates exactly.
- Cross-links use `[[wiki-link]]` syntax for vault notes and include the full relative path.
- When called from morning pulse, return formatted section. When called directly, present inline.

## Related

- `morning-pulse` - calls this when it is on
- `utilities/attio` - CRM operations
- `vault-ace` - vault filing standards
- `comms/meeting-followup` - related (does profile checks for yesterday's meetings specifically)

[[Work]]
