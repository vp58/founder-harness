---
name: attio
description: Attio CRM operations. Search, create, update records, comments, tasks. Workspace slug: owner. Includes coordination with HubSpot for call recording/transcript coverage.
user-invocable: false
allowed-tools: Read, ToolSearch
version: 2.1
last_updated: 2026-12-22
exportable: true
---

> **Credentials note:** On macOS, use Keychain (service `harness-secret`) for credentials. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.

# Attio CRM Skill


**No approval code for Attio writes.** Notes, tags, fields, list entries and creating or merging records in the owner's own Attio need no two-digit code. Do them and report. Sends and deletes keep their gates.

## P0: Use the deal pipeline designated by the owner

When **HubSpot deals** is the designated CRM system of record, use it for opportunities, renewals and customer relationship tracking. Use Attio only for the relationship records and recordings assigned to it. Never cite Attio, Salesforce or vault notes as the current pipeline; read `x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py`. 

## P0: Save the owner's feedback about a person as an Attio note only with the owner's approval

Whenever the owner tells you something about a person (competitor, already contacted, how they know them, relationship, preference, do not contact, a name or email correction), add a dated note to that person's Attio record in the same turn. Quote their words, link the source (Discord message, Slack permalink, email thread), and say what you changed because of it. Create the record first if none exists. Use `attio_write_note.py create` and read it back. Changing a list status or deleting a draft does not replace the note.

## P0: Full Call Transcripts Must Live In Our Systems

If a call/meeting transcript exists only in a third-party tool we could lose access to (Fireflies, Zoom, Gong vendor links, agency dashboards, another party's recording workspace), the FULL transcript TEXT must be copied into Attio as a note (or notes) on the relevant record. A link to the third-party tool or an AI summary is NOT sufficient: links die when access is revoked or trials lapse. Rules:

- Copy the complete raw transcript text (timestamped, speaker-labelled if available) into an Attio note on the company/person/deal record. If it exceeds one note's practical size, chunk it across sequential notes titled `Transcript (part N of M) - <call> - <date>`.
- Transcripts already durably stored in OUR Google Drive or HubSpot count as stored; the Attio record must still carry at least a pointer note (link + where it lives) plus the summary.
- Attio-synced call recordings (readable via `attio_read.py transcript`) count as stored in Attio already; no copy needed.
- If the full transcript cannot be obtained (e.g. behind another party's login and no API key), FAIL LOUD: write an Attio note flagging the gap, name exactly what is needed to close it, and surface it to the owner. Never mark a call "captured" when only a summary or a link exists.

## P0: Service Provider Tag On Agency/Vendor Records

Every agency, vendor, or service-company record in Attio (creative agencies, growth/distribution agencies, SEO/AIO services, contractors, tools-with-a-services-arm we engage) must carry the existing `service provider` option in the companies `Tag` multiselect attribute (api_slug `tag` on object `companies`; do NOT use the duplicate legacy `custom_cf_..._1700000000` "tags" attribute), set at record creation. When touching an existing agency/vendor record that lacks it, add it.

## P0: YourCompany Team Tag On YourCompany People

Every PERSON record in Attio who works or worked at YourCompany (current employees, former employees, and contractors) must carry the existing `YourCompany Team` option in the people `Tag` multiselect attribute (api_slug `tag_1` on object `people`). Apply it at record creation/enrichment, and add it whenever touching an existing YourCompany person record that lacks it. Identification signals: an @company.example (or yourcompany) email address, a `company` link to the YourCompany company record (00000000-0000-4000-8000-897920640174), or vault knowledge (Atlas/People/Work profiles marked YourCompany). Former employees count. When PATCHing `tag_1`, always send the record's existing options PLUS `YourCompany Team` (the PATCH replaces the multiselect value; sending only the new option would strip the others). Initial backfill of existing team records is complete.

## P0: Contacts Required On Agency/Service-Provider Records

Every agency/service-provider company record must have 1-3 person records created in Attio, linked to the company, at onboarding: name, role, email, LinkedIn, plus an evidence source note (where the info came from: email thread, proposal, call attendee list, site about page, Apollo). Research gaps using the aio-outreach contact-discovery approach (bylines, about pages, Apollo MCP; `apollo_enrich_person` with name+LinkedIn beats domain search). Never invent emails; mark each as verified vs pattern-inferred. If no contact is discoverable, note that explicitly on the company record.

## P0: Build The Most Complete Profile Possible

Whenever you CREATE or TOUCH any person or company record, populate every field you can derive from the context in front of you. A record that omits a fact you already had in the source (a screenshot, an email signature, a DM, a profile page, a transcript) is a defect, not a minimal record.

Required procedure, every time:
1. Enumerate the object's live attributes first: `GET /v2/objects/{people|companies}/attributes?limit=100` (via the REST helper below). Do not write from memory of the schema; slugs change.
2. Walk the attribute list and ask, for each writable one, "does my source material give me this?" People include: `name` (first AND last, split correctly), `email_addresses`, `phone_numbers`, `job_title`, `company`, `primary_location`, `linkedin`, `instagram`, `twitter`, `facebook`, `angellist`, `preferred_contact_method`, `tag_1`, `description`.
3. Socials are the most commonly dropped field. If you know a handle from ANY source (Instagram DM screenshot, X profile, LinkedIn URL in a signature), it goes on the record in the same write. Store as the full profile URL (`https://www.instagram.com/<handle>`); Attio normalizes to the handle on read.
4. `preferred_contact_method` follows the channel the contact actually reached you on (Instagram DM -> Instagram, etc.).
5. `description` carries the provenance in one line: where they came from, when, and which fields are unknown.
6. Unknown stays blank. Never guess an email, a LinkedIn slug, a company, or a location to fill a field. Say "unknown" in the source note instead.
7. Read the record back after the write and confirm the values are live before reporting done.


## Route fallback order: one failed Attio path never blocks the task

Try each route in order. Move to the next route on any failure (Keychain breaker, 401, timeout, unauthenticated) before you report Attio as blocked. Every report names each route tried and its exact error.

1. **REST helpers with the Keychain key** (primary, read and write): `scripts/attio_read.py`, `attio_write_note.py`, `attio_write_comment.py`, `attio_update_record.py`. The key is `attio-api-key` in the `harness-secret` service. A Keychain circuit breaker error is TRANSIENT: do one more read after the stated cooldown, never a loop.
2. **claude.ai Attio connector** (`mcp__claude_ai_Attio__*`): only works after the owner signs in through `/mcp` as you@company.example. In headless worker sessions it usually shows only `authenticate` tools. In that case record it as "not signed in" and move on. Never start a browser login yourself.
3. **Codex Attio MCP** (`[mcp_servers.attio]` at `https://mcp.attio.com/mcp` in `~/.codex/config.toml`): Check `codex mcp list` first; use it through `codex exec` only once it is logged in.
4. **Deferred write:** if every route fails, finish the rest of the task. Save the exact note or record payload to the scratchpad, report it in the thread with the routes tried, and post to #errors. Then retry route 1 once credentials recover, and report the result in the same thread.

If access recovers after a worker reports a blocker, update the original thread with the final outcome.

If the owner uses Attio, follow the configured CRM workflow. **Reads use the direct Attio REST API, not MCP**: `x_System/Skills/utilities/attio/scripts/attio_read.py` (whoami, query). The token is read from Keychain (`attio-api-key`) inside the script. **WRITES ALSO USE THE REST API.** Worker sessions may lack authentication for `mcp__claude_ai_Attio__*` tools. Do not route writes through them. See "Writing via REST" below.

**Trigger**: Any time a task involves a person OR a company - triage, email, follow-up, meetings, anything. Always update Attio. No exceptions.

## Attio-First Rule (Mandatory)

Before using vault notes, Gmail, Apollo, or web search for any person/company task, run Attio lookup first.

Required order:
1. Direct Attio REST API search via `attio_read.py query --object people|companies` (reads use the API, not MCP)
2. Use existing Attio record context if found
3. Only then expand to Gmail, vault, Apollo, and web for enrichment gaps

Never skip step 1. If Attio lookup fails, report that failure explicitly and then continue with fallback sources.

## Key Config

- Workspace slug: `owner`
- Person URL: `https://app.attio.com/owner/person/{record-id}/overview`
- Company URL: `https://app.attio.com/owner/company/{record-id}/overview`
- Primary object: `people`
- Direct API base: `https://api.attio.com/v2`
- API key: Keychain `attio-api-key` via `x_System/Scripts/get-secret.sh attio-api-key` (read inside `attio_read.py`; never plaintext, never on a shell command line). The old the key store, under the name `attio-api-key` plaintext path is DEPRECATED, do not use it.
- Read script: `x_System/Skills/utilities/attio/scripts/attio_read.py`. Subcommands: `whoami`; `query --object <obj> [--limit N] [--filter '<json>']`; `notes [--limit N] [--offset N]`; `meetings [--limit N] [--cursor <c>]`; `recordings --meeting-id <id>`; `transcript --meeting-id <id> --recording-id <rid>`.
- Call recordings + transcripts: the REST API exposes both. `recordings --meeting-id <id>` -> GET `/v2/meetings/{id}/call_recordings` (status, web_url, call_recording_id). `transcript --meeting-id <id> --recording-id <rid>` -> GET `/v2/meetings/{id}/call_recordings/{rid}` (Get call recording) returns the transcript INLINE as `transcript.raw_transcript` (timestamped, speaker-labelled) plus `transcript.segments`; the script flattens these to the same `raw_transcript` + `transcript` output as before. Never call the deprecated `/call_recordings/{rid}/transcript` sub-path directly. Token scopes `meeting:read` + `call_recording:read`. Notes carry a `meeting_id` that links a note to its recording. Large workspaces can have thousands of synced meetings; paginate `meetings` with `--cursor`.

## Access Preflight (Mandatory)

At the start of any Attio-dependent workflow:
1. For reads/search, use the direct Attio REST API: `python3 x_System/Skills/utilities/attio/scripts/attio_read.py whoami` to confirm the token works, then `query` for records.
2. For writes (create/update record, note, comment, task, list entry), use the REST API directly with the same Keychain token. See "Writing via REST" below. Do NOT use the Attio MCP write tools: they are unauthenticated in worker sessions.
3. If the direct API read path fails, retry once; if it still fails, report Attio as `blocked` explicitly.

Never silently skip Attio. Reads do not depend on MCP being present.

---

## Writing via REST (canonical write path)

Same Keychain token as reads, never on a command line:

```python
import json, subprocess, urllib.request
TOK = subprocess.run(["__HARNESS_HOME__/x_System/Scripts/get-secret.sh","attio-api-key"],
                     capture_output=True, text=True).stdout.strip()
def call(method, path, body=None):
    req = urllib.request.Request("https://api.attio.com/v2" + path, method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": "Bearer " + TOK, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))
```

- Update a person: `call("PATCH", "/objects/people/records/<record_id>", {"data": {"values": {...}}})`
- Create a person: `call("POST", "/objects/people/records", {"data": {"values": {...}}})`
- Attributes: `call("GET", "/objects/people/attributes?limit=100")`, select options: `.../attributes/<slug>/options`
- Note: `call("POST", "/notes", {"data": {"parent_object": "people", "parent_record_id": "<id>", "title": ..., "format": "plaintext", "content": ...}})`
- List entry: `call("POST", "/lists/<list>/entries", {"data": {"parent_object": "people", "parent_record_id": "<id>", "entry_values": {}}})`

A PATCH on a multiselect REPLACES the value, so always send existing options plus the new one.

### Write script: `attio_update_record.py`

For updating EXISTING records and list entries, use the helper rather than hand-rolling the PATCH:
`x_System/Skills/utilities/attio/scripts/attio_update_record.py`. Same Keychain token as reads, never on a command line. It never creates or deletes a record (notes stay on `attio_write_note.py`, reads on `attio_read.py`).

- `attributes --object people|companies|deals` enumerates live slugs with `is_writable` and `is_multiselect`, archived ones filtered out. Run this BEFORE writing; never write from memory of the schema.
- `show --object <obj> --record-id <uuid> [--slugs a,b,c]` prints current values. Read before you write.
- `update --object <obj> --record-id <uuid>` PATCHes field values, then automatically READS BACK and prints `verified` (the live server value, not the write echo) plus a `changed` before/after block.
- `update-entry --list <uuid> --entry-id <uuid>` PATCHes a LIST ENTRY, which is where funnel status and stage fields live (they are not on the person record). Resolve the entry id with `attio_read.py record-entries` and the attribute with `attio_read.py list-attributes`.
- Values: `--set slug=value` for plain strings, `--set-json slug=<json>` for lists and objects, `--values-file <path>` (a JSON object of `{slug: value}`) for anything with quotes, newlines or non-ASCII. Em-dash hygiene stays the caller's responsibility.
- `--dry-run` prints current values and what would be sent, and writes nothing.
- `--merge-multiselect <slug>` enforces the multiselect rule above: it reads the record first and sends existing options PLUS yours, so `tag_1` / `YourCompany Team` cannot be silently stripped.

Attio normalizes social attributes on write. PATCHing `instagram` with `https://www.instagram.com/examplehandle` stores and reads back as `examplehandle`. Store the full profile URL per the completeness rule above, but expect the handle on read-back and do not treat that difference as a failed write.

Why this exists: `mcp__claude_ai_Attio__*` needs a browser OAuth flow, which the headless-authentication P0 forbids, so there is no MCP write path in a worker session. This script is it.


## People Workflow

### 1. Check

Search first via the direct Attio REST API (`attio_read.py query --object people`, matching on name or email), NOT the MCP. Reads always use the REST API per the standing rule above.

### 1.1 Top Contact Selection Rule (Mandatory)

When selecting an email/contact for outbound communication:
- Always use the top email in Attio as the default (first/primary email on the person record).
- If multiple emails exist, do not ask the user to choose unless they explicitly request an override.
- Only fall back to HubSpot, Apple Contacts, vault, or Gmail when Attio has no usable email.

### 2. Create (if not found)

POST to `/v2/objects/people/records` via the REST helper above (not MCP). **Complete record required - no skeleton records.** Enumerate the live attribute list first and fill every field the source supports, per the P0 completeness rule at the top of this file.

Always populate every available field:
- `name` (first + last)
- `job_title`
- `primary_location`
- `linkedin` - use exact URL if known. If not known, leave blank and note "LinkedIn URL unknown" in the initial source note. Do NOT guess the URL format - LinkedIn slugs vary (janedoe, jane-doe, jane-doe-123, etc.) and guessing sends the wrong link.
- `email` (if available)
- `phone` (if available)
- `description` - one-line summary: how met + relationship to YourCompany

### 3. Enrich via Apollo

Search Apollo (`mcp__apollo__apollo_enrich_person` or `mcp__apollo__apollo_search_people`) by name + company to find missing email, phone, company details. Add anything found to Attio via a REST PATCH.

**Rule**: Any time Apollo is used to look up a person and returns an email or any contact data - that person must be in Attio. If no record exists, create one immediately before doing anything else with the data.

### 4. Create Initial Source Note (Creation Only)

When creating a new record, create one Attio note via a REST POST to `/v2/notes` to capture provenance and first-touch context only.

Initial source note should include:
- **Where the contact came from**: intro source, event, email thread, conference, referral
- **Date and context of first touch**
- **Initial insight**: why this person/company matters right now
- **Confidence/verification flags**: unknown fields, unverified URLs, assumptions to check

Do not use notes for ongoing call logs, research updates, or detailed running history. Those belong in comments.

### 5. Search for Call Recordings

Before adding a comment, check if a call recording exists for this person in Attio, HubSpot, and the Google Meet "Meet Recordings" folder:
- `mcp__claude_ai_Attio__search-call-recordings-by-metadata` - search by person name or company
- `mcp__claude_ai_Attio__semantic-search-call-recordings` - search by topic/context
- HubSpot contact/company associations for call objects, plus recording review transcripts when `hs_call_has_transcript=true`
- Google Meet "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`): `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json`, then match by title/time/attendee. Prefer the "Notes by Gemini" Doc for text. See `utilities/call-recordings` Phase F; canonical source list: `utilities/call-recordings/CALL_SOURCES.md`.

If a recording exists, fetch its full transcript via the REST API (`attio_read.py transcript --meeting-id <id> --recording-id <rid>`, after `recordings --meeting-id <id>` to get the recording id), the HubSpot recording review transcript flow, or (for Meet) `docs_to_md.py <doc-id> --account work`, and include the key points in the comment. Call recordings are the richest source of context - what was said, what was committed to, what numbers were shared.

**Save to Vault**: After fetching a call recording, check if a corresponding note exists in `Efforts/Work/Meetings & Sessions/`. If not, create one:
- Filename: `YYYY-MM-DD - [Person/Company] - [Topic].md`
- Frontmatter: `date`, `tags: [Work/Meeting]`
- Body: full call summary, key points, commitments, numbers
- [[wiki links]] for all participants and companies
- Source: Attio call recording URL/reference or HubSpot call/review URL
- [[Work]] at bottom

Then update the person's Attio comment to include a reference to the vault note path so both systems stay in sync.

### 6. Add Comment (Detailed Log)

Use `mcp__claude_ai_Attio__create-comment`. This is the raw data dump - every data point from every source (email, voice note, task file, LinkedIn, Apollo, Sales Navigator, call recordings). Nothing omitted.

### 6. Tags

Apply relevant tags via update-record: `conference-contact`, `prospect`, `partner`, `investor`, `advisor`, `advisor-candidate`, `security`, `enterprise`, etc.

### 7. Party Invite List

If the owner requests an invite-list update, verify the configured tag field and select option before writing. For example, the Tag field (`tag_1`) might include a "Party Invite List" option. The person must already have an Attio record (create one first if needed per the People Workflow above).

---

## Update Workflow

When a person comes up again (new email, meeting, follow-up, any task):
1. Fetch existing record - verify all fields still current
2. Add comment with new raw data and latest context
4. Update fields if anything changed (new company, new title, email found, etc.)

---

## Attribute Slugs (People object)

| Field | Slug |
|-------|------|
| LinkedIn URL | `linkedin` |
| Email | `email_addresses` |
| Phone | `phone_numbers` |
| Job title | `job_title` |
| Location | `primary_location` |
| Description | `description` |
| Notes (UI field) | `tag` |
| Company | `company` (via relationship) |

Run `mcp__claude_ai_Attio__list-attribute-definitions` (object: "people") to get the full current list.

---

## Rules

- **Always update Attio** when working on any task involving a person - no matter what the task is
- Always give direct URL after creating/finding a record (for the owner's reference only)
- **Attio is the owner's personal CRM.** Never share Attio URLs with YourCompany team members, in Slack messages, emails, or any team-facing content. For team-facing links, use HubSpot. Attio links are for the owner's eyes only.
- Never create a record without an initial source note + an initial comment
- `create-note` is for record creation provenance only (source + initial insight)
- `create-comment` is for all detailed updates: meeting logs, call summaries, research notes, prep notes, and ongoing chronology
- Do not post detailed updates into notes; use comments
- Any Apollo lookup that returns data (email, phone, company, title) = that person must exist in Attio. Create the record if missing, update if stale.
- **After any outreach (email sent, LinkedIn message, intro made): log a comment on the person's record.** Do not create an Attio follow-up task. Sent means handled; if something is still owed, it goes in its one task note in `Efforts/Tasks/Active/` (`x_System/Skills/comms/SKILL.md`, "Follow-ups").
- **Never bulk-close Attio tasks without individual review.** Every follow-up task represents a relationship. Before closing any task, it must be reviewed: check the person's record, recent interactions, whether outreach was sent, whether they responded. Bulk processing is fine (e.g. presenting a batch of similar tasks, creating follow-up emails for 5 people at once, snoozing a group to the same date), but every task must be seen and decided on individually before being marked complete. Never offer "Complete All" without each task having been reviewed.
- Apollo is for enrichment only - primary source is whatever context triggered the workflow
- For identity lookups, Attio-only results are not sufficient. Run the identity resolution gate before concluding unknown.

## Cross-System Contact Sync (Apple Contacts)

When consolidating contacts for a project or group (e.g. building a group chat, event invite list), search ALL systems and ensure sync:

1. **Attio** - `search-records` by name, phone, email
2. **Apple Contacts** - sqlite3 query against AddressBook DB
3. **Gmail** - search both accounts for related emails
4. **Vault** - grep `Atlas/People/` for profiles

## Identity Resolution Gate (Required)

When asked to identify a person from partial context (for example, "the coordinator at fictional Moonbeam Bakery"), do not rely on Attio alone.

Required checks before concluding unknown:
1. Attio people search
2. Apple Contacts (record fields, related names, and notes)
3. Gmail personal
4. Gmail work
5. Vault notes

Output must explicitly list which sources were checked.

**Apple Contacts DB access:**
```
DB_PATH=~/Library/Application Support/AddressBook/Sources/00000000-0000-4000-8000-623652663567/AddressBook-v22.abcddb
```

Key tables:
- `ZABCDRECORD` - main contacts (ZFIRSTNAME, ZLASTNAME, ZORGANIZATION, ZJOBTITLE)
- `ZABCDNOTE` - contact notes (separate table, join: `n.ZCONTACT = r.Z_PK`, field: `n.ZTEXT`). This is the rich notes field, NOT `ZABCDRECORD.ZNOTE`.
- `ZABCDPHONENUMBER` - phones (join: `ZOWNER = r.Z_PK`, field: `ZFULLNUMBER`)
- `ZABCDEMAILADDRESS` - emails (join: `ZOWNER = r.Z_PK`, field: `ZADDRESS`)

**Always search ZABCDNOTE** when looking for contacts by topic/interest. The notes field contains context like "likes to surf" or "met at founder event" that won't appear in name searches.

**Sync rules:**
- Every contact with a phone or email should have an Attio record
- Every Attio contact with a phone should be in Apple Contacts
- Apple Contacts can be created via osascript (`tell application "Contacts"`)
- When creating Attio records with location, use string format: `"Atlanta, Georgia, US"` (not object format, which requires all fields)

## CRITICAL: Never Hallucinate Contact Data

**Never guess, infer, or construct any of the following:**
- LinkedIn URLs (slugs are unpredictable - janedoe, jane-doe, jane-doe-123 are all different)
- Email addresses
- Phone numbers
- Company names or domains
- Job titles
- Any other contact field

**Only populate fields from verified sources**: data explicitly provided by the user, returned by Apollo, or present in a source document (email, voice note, task file, etc.).

**LinkedIn URLs require extra caution.** A URL found via web search or ZoomInfo is NOT verified - it may match a different person with the same name. Only save a LinkedIn URL if it came directly from the person, was confirmed by the owner, or was explicitly validated. Mark unverified URLs as "unverified - do not use until confirmed" rather than saving as fact.

If a field is unknown, leave it blank and note "unknown" in the initial source note or latest comment. A blank field is correct. A wrong field causes real harm (wrong LinkedIn message sent, wrong person contacted, wrong email drafted).

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Direct API read fails (network/auth) | `attio_read.py` non-zero / error JSON | Retry once, then follow "Route fallback order" (connector, then Codex MCP). Report `blocked` only after every route, naming each one tried. **If this read was for a call recording/transcript and the owner has enabled the alert cascade, run: `python3 x_System/Skills/utilities/call-recordings/scripts/recording_access_alert.py --source attio --reason "<error>" --endpoint "<exact endpoint -> status>"` (flags CRITICAL, posts #errors, logs morning brief, creates P0 task, stages an approval-gated escalation to the designated assistant, if configured). Never report the transcript as "nothing found".** |
| Attio MCP tool returns unauthenticated | Any `mcp__claude_ai_Attio__*` call | Do not retry or ask for auth. Use the REST write path ("Writing via REST"). |
| Duplicate record | Attio returns existing match on upsert | Use returned record ID, skip creation |
| Record not found | Empty results from search | Verify search term, try broader query |
| Rate limit | 429 response from Attio API | Wait 30 seconds, retry |
| Invalid attribute | Error mentioning unknown field | Check attribute definitions via list-attribute-definitions |
