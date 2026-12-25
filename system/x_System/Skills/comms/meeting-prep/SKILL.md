---
name: meeting-prep
description: Manual-run prep for internal and relationship meetings. Hits every reachable system, including both Slack and Microsoft Teams, and produces a scannable brief.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
argument-hint: "\"event name\"", "today", "\"YYYY-MM-DD\"", "\"YYYY-MM-DD..YYYY-MM-DD\"", "qa", (no args = list & pick)
deps: [comms/call-prep, comms/meeting-followup, utilities/call-recordings, utilities/api/google-calendar-api, utilities/api/gmail-api, utilities/api/google-drive-api, utilities/attio, utilities/api/hubspot, utilities/api/gong-api, utilities/api/zoom, utilities/api/linear-api, utilities/api/github-api, utilities/api/chartmogul-api, utilities/api/slack-api, utilities/api/teams-api, utilities/api/discord-api, vault-ace, comms, comms/claim-verification]
version: 1.1
last_updated: 2026-08-28
exportable: true
---

# Meeting Prep

Manual-run preparation for the meetings `call-prep` deliberately skips: internal
and relationship meetings (1:1s, team syncs, all-hands, board, exec, partner /
advisor / investor check-ins, and YourProduct/eng project reviews). It composes with
`call-prep` rather than duplicating it: external sales-shaped events detected
during resolution are flagged for hand-off to call-prep, not prepped here.

**There is no cron and no scheduled auto-delivery. The skill only runs when
The owner runs it.**

It hits every reachable system from the plan's matrix, degrades gracefully when
a credential is missing (labels the system "unavailable / needs creds" in the
brief rather than crashing or fabricating), and outputs a scannable brief to an
Inbox vault note plus a Discord post.

## Modes (argument selection)

| Invocation | Behavior |
|------------|----------|
| `/meeting-prep "event name"` | Prep one named meeting (calendar name search, next 30 days). |
| `/meeting-prep today` | Prep every qualifying internal/relationship meeting today. |
| `/meeting-prep "YYYY-MM-DD"` | Prep every qualifying meeting on that date. |
| `/meeting-prep "YYYY-MM-DD..YYYY-MM-DD"` | Prep every qualifying meeting in the window. |
| `/meeting-prep` (no args) | List qualifying meetings for today and let the owner pick. |
| `/meeting-prep qa` | On-demand QA: validate today's briefs, stamp audit, post report. |

## Dependencies

- `comms/call-prep`, external sales meetings are handed off here. Reuses its dual-calendar `gws` scan, parallel-enrichment pattern, vault grep, Discord helper, and QA structure. Drops its customer-truth verdict, pitch-deck generation, deck audit, and #sales handoff.
- `comms/meeting-followup`, READ its open-action-item output for the Open Action Items section; do not recompute open loops.
- `utilities/call-recordings` - the multi-source transcript dedup engine (Attio / Wispr Flow / Gong / HubSpot / Zoom / Google Meet "Meet Recordings" folder; `pull_systems.py` pulls local Wispr Flow via `wispr_meetings.py` automatically) for the Last Meeting Recap.
- `utilities/api/google-calendar-api`, `gmail-api`, `google-drive-api`, Google services via the vault Python `gws` skills only, never Zapier/MCP.
- `utilities/attio`, `utilities/api/hubspot` (PAT `hubspot-private-app-token`), CRM context for relationship/customer-adjacent meetings.
- `utilities/api/gong-api`, `utilities/api/zoom`, `utilities/api/linear-api`, `utilities/api/github-api`, `utilities/api/chartmogul-api`, `utilities/api/slack-api`, `utilities/api/teams-api`, `utilities/api/discord-api`: the rest of the system matrix. Teams reads must use the verified YourCompany tenant.
- `comms/claim-verification`, relationship-status claims in the brief must meet bidirectional-evidence standard. No fabricating "we discussed X" from a system you could not reach.
- `vault-ace`, note creation standards.

## Scripts

- `scripts/resolve_meetings.py <arg>`, calendar scan (both calendars) + internal/external + sub-type classification. Emits `owned`, `deferred_to_call_prep`, `skipped`. No writes.
- `scripts/pull_systems.py --meeting-json <file|-> [--subtype X]`, hits every API-callable system for one meeting, degrades gracefully. Reports `{status: hit|no-hit|unavailable}` per system and a `needs_creds` list. Lists `mcp_followups` (Attio, Apollo, Slack, web/news) for the driver to run with MCP tools. No writes.
- `scripts/build_brief.py --bundle <file> --meeting <file>`, writes the brief scaffold note to `Inbox/`, with system-coverage table and structured data. Prints a Discord summary. No outbound sends. The driver edits in the synthesized prose sections after MCP follow-ups run.
- `scripts/qa_brief.py <path|today>`, on-demand QA; validates against the checklist and stamps a QA Audit block on the note.

## Meeting-type detection (routing brain)

`resolve_meetings.py` classifies each event:
- **External + sales-shaped** (title has demo/discovery/pitch/QBR/prospect/trial/etc.) -> `defer_to: call-prep`. Tell the owner to run `/call-prep` for those; meeting-prep does not duplicate them.
- **Internal / 1:1 / team-sync / all-hands / board / exec / partner / project-review** -> meeting-prep OWNS it.
- Sub-type gates which systems are worth hitting (a board prep is not a 1:1):
  - `project-review` (YourProduct/eng/sprint/design review) -> additionally pull Linear (configured project) + GitHub (configured repository).
  - `exec` / `board` / `team-sync` with a company in scope -> ChartMogul / HubSpot for customer-adjacent reviews.
  - all types -> Calendar, Gmail, Drive, vault, meeting-followup open loops, attendee Apollo enrichment, web/news.

## Workflow

### Step 1: RESOLVE (covers P5 multi-meeting resolution)

```bash
python3 x_System/Skills/comms/meeting-prep/scripts/resolve_meetings.py "<arg>"
```

- No-arg / `today` / a date / a `YYYY-MM-DD..YYYY-MM-DD` range / an event-name string all resolve here.
- If no arg or the user is picking: present the `owned` list as a short table (time, title, type, attendees) and let the owner choose. Also surface `deferred_to_call_prep` so they know what to run call-prep on.
- For a named or single meeting, take the first matching `owned` entry.
- If `blocked` lists a calendar error, surface it (do not silently continue) per the surface-access-errors rule.

### Step 2: PULL EVERY SYSTEM (covers P1 core, P2 memory, P3 project, P4 CRM)

For each owned meeting, write its JSON to a temp file and run:

```bash
python3 x_System/Skills/comms/meeting-prep/scripts/pull_systems.py \
  --meeting-json /tmp/meeting-prep/<id>.json
```

This hits Gmail, Drive, the Google Meet "Meet Recordings" folder, vault, GitHub,
Zoom, Linear, HubSpot, ChartMogul, Gong and Dropbox Sign (signed agreements with
the attendees, their domains or company, system key `dropbox_sign`) directly (the `meet_recordings` system
key lists the shared-drive Meet Recordings folder, work account, and surfaces
items matching the meeting title/attendees) and reports status per system. Then
run the `mcp_followups` it lists, using MCP tools (these are not callable from
the plain script):

- **Attio**: `mcp__claude_ai_Attio__search-records` by attendee email + company; `search-call-recordings-by-metadata` for prior calls; `list-tasks` / `search-notes-by-metadata` for relationship temperature.
- **Apollo**: `mcp__apollo__apollo_enrich_person` per external attendee; `apollo_enrich_company` for the domain; `apollo_search_news_articles` for company news.
- **Slack + Microsoft Teams**: read/search recent Slack threads and Teams channels/chats mentioning the people, project, or topic over the same logical window. Use `utilities/api/teams-api` with the verified YourCompany tenant and resolve Teams/channels live. Deduplicate cross-posts and report `Slack=ok|empty|blocked` plus `Teams=ok|empty|blocked` independently. One connector failure must not discard the other's findings. Slack sends remain governed by the Slack send gate.
- **Web / news**: `WebSearch` / `WebFetch` the company + attendee names for recent public activity. Cite every web claim. Keep public web data separate from internal-system data in the Sources section.

For the Last Meeting Recap, use `utilities/call-recordings` dedup logic across
Attio / Gong / HubSpot / Zoom / Google Meet. For Open Action Items, READ
`comms/meeting-followup` output (owed-to-you vs owed-by-you); do not recompute.

Run pulls for multiple meetings in parallel when prepping a `today`/range batch.

### Step 3: BUILD THE BRIEF

```bash
python3 x_System/Skills/comms/meeting-prep/scripts/build_brief.py \
  --bundle /tmp/meeting-prep/<id>.bundle.json \
  --meeting /tmp/meeting-prep/<id>.json
```

This writes `Inbox/Meeting Prep - <Event> - YYYY-MM-DD.md` with the full
section set and a System Coverage table. Then EDIT the note to fill the
synthesized prose sections from the MCP follow-ups + transcripts + open loops:

1. **Meeting Context** (what/why/when, agenda from invite)
2. **Last Meeting Recap** (transcripts + prior vault note)
3. **Open Action Items** (from meeting-followup, who owes what)
4. **Attendee Dossiers** (role, recent activity, relationship note; light for internal, deeper for board/external)
5. **Relevant Docs / Linear / GitHub** (linked, with status)
6. **Decisions Needed**
7. **Suggested Agenda** (3+ items)
8. **Talking Points / Smart Questions**
9. **Risks / Watchouts**
10. **Sources** (cited, public vs internal separated)

Open the note in Obsidian (vault-ace fallback chain if LaunchServices errors).

### Step 4: DELIVER (Discord)

Post the brief summary to Discord with clickable links (never obsidian:// URIs;
plain vault path text is fine). Use `send_message.py`:

```bash
python3 x_System/Scripts/notify.py \
  --channel-id <meeting-prep channel id> --message "MESSAGE" --mention-owner
```

Channel: post to the conversation thread when invoked from cx-chat. Otherwise
use the invoking thread or `#call-prep` with a distinct "Meeting Prep" header
so internal prep does not masquerade as sales prep.

### Step 5: QA (on demand, `/meeting-prep qa`)

```bash
python3 x_System/Skills/comms/meeting-prep/scripts/qa_brief.py today
```

Validates each of today's briefs (Last Meeting Recap synthesized, Open Action
Items pulled, Attendee Dossiers populated, Agenda 3+ items, System Coverage
present, blocked systems labeled, Sources present), stamps a QA Audit block, and
re-queries any system still showing unavailable. Post the QA report to Discord.

## Credential checks

Check authentication for these systems:
- **GitHub**: requires an authorized work account. A repository 404 can indicate that the wrong account is active. The puller checks `gh auth status` and repository access. If access fails, flag GitHub as unavailable and recommend verifying the active account. Do NOT reconfigure gh yourself; flag it.
- **Zoom**: Check whether the required Server-to-Server OAuth credentials are available. The puller labels Zoom unavailable and falls back to the Gmail Zoom-recap path (handled inside the Gmail/call-recordings flow). Do NOT create Zoom creds yourself; flag what is needed.

Any system that is unreachable is labeled in the brief's System Coverage table.
Never fabricate data from a system you could not reach.

## Rules

- Manual run only. NEVER add a cron, LaunchAgent, or scheduled auto-delivery for this skill.
- Google services (Calendar/Gmail/Drive/Docs) go through the vault `gws` Python API skills. NEVER Zapier/MCP for Google.
- HubSpot via `hubspot-private-app-token` PAT. For a HubSpot 401, verify the credential selection and required scopes.
- Degrade gracefully: a missing credential labels the system unavailable; it never crashes the run and never produces fabricated data.
- Do not reconfigure gh auth or create new credentials. Flag what is needed.
- External + sales-shaped meetings hand off to call-prep. Do not duplicate call-prep's sales machinery (deck, customer-truth, #sales).
- Read meeting-followup open loops; do not recompute them.
- Relationship-status claims meet claim-verification's bidirectional-evidence bar. An outbound email with no reply does not support "we had a conversation."
- Public web claims are cited and kept separate from internal-system data in Sources.
- Discord links are always clickable (http/markdown), never obsidian:// URIs. Plain vault path text is fine.
- This skill is read-only with respect to third parties: it never sends outbound email/Slack. Writing the vault brief note and posting to the owner's own Discord is fine.
- The brief note goes in `Inbox/` at the vault root, opened in Obsidian.

## Error Handling

| Failure Mode | Recovery |
|--------------|----------|
| Calendar API fails | resolve_meetings reports it in `blocked`. Surface to the owner, do not silently continue. |
| A system credential missing | pull_systems labels it `unavailable` with the exact missing cred. Brief shows it; run continues. |
| GitHub repository returns 404 | Label unavailable and flag the active account and repository permissions for review. Do not switch automatically. |
| Zoom creds missing | Labeled unavailable; Gmail Zoom-recap fallback covers recordings. |
| No prior meeting / transcript | Last Meeting Recap notes "no prior recording found after Attio/Gong/HubSpot/Zoom/vault checks." Do not invent one. |
| MCP tool blocked | Note the blocker in System Coverage; continue with reachable systems. |

## Related

- `comms/call-prep`, external/sales meeting prep (the composing sibling)
- `comms/meeting-followup`, open action items source
- `utilities/call-recordings`, transcript dedup engine
- `vault-ace`, note standards

[[Work]]
