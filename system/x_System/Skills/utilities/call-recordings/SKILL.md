---
name: call-recordings
description: Downloads, deduplicates, classifies, and files call recordings and transcripts from every source in CALL_SOURCES.md, including the note stores in the vault, Google Docs, Slack, and Microsoft Teams.
user-invocable: true
argument-hint: "[hours]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [utilities/attio, utilities/api/gong-api, utilities/api/hubspot, utilities/api/google-drive-api, utilities/api/teams-api, vault-ace]
version: 1.16
last_updated: 2026-12-22
exportable: true
---

# Skill: Call Recordings

**Call Mirroring (Enforced) #rule #calls #voice #chat-mirroring #enforced #p0:** On every phone or voice call with any of the owner's bots, every answer, result or update given on the call must also be posted to the in-app chat in the same turn, automatically, without being asked.

**Task Follow-up (Enforced) #rule #follow-up #background-jobs #calls #enforced #p0:** Every background job a bot starts must get a matching follow-up to the owner when its result lands (finished, stalled, errored, or found nothing). On a live voice call, speak it and post it to chat. Confirm jobs actually launched; never imply a job is running when none is.

Downloads call recordings from every source listed in the canonical source of truth, deduplicates across sources, classifies by topic, and files as vault notes. Used by morning pulse (24-hour window) and weekly review (7-day window).

> **CANONICAL SOURCE OF TRUTH for where call recordings live:** `CALL_SOURCES.md` (prose) + `sources.json` (machine-readable) in this folder. They enumerate every source (Attio, Gong, HubSpot, Zoom, Google Meet) with its identifiers. Scripts read `sources.json`; every other skill and instruction file should POINT to `CALL_SOURCES.md` rather than re-listing sources, so the list can never drift. Add or change a source by editing those two files only.

## The exhaustive-sweep contract (P0, read first)

When the owner asks to "check all transcripts", "read every transcript", "look everywhere", "check all the notes/comments", "what did you miss", "check all options", or any variant of a total sweep, the following seven rules are binding. Do not treat any of them as optional. The governing principle: ALWAYS check EVERY option through its API, any residual "could not reach" must name the exact endpoint tried and the status it returned, and any source or tool that fails is surfaced loudly as a critical error, never left vague and never silently dropped.

**The supercritical alert cascade (Rule 6 and Rule 7 fire it, P0).** When ANY core recording/transcript source is inaccessible for ANY reason (auth failure, API down, 401/403/404 on the expected data, login wall, image-only/unreadable attachment, a summary-only stub where real content should be, OR a calendar meeting with zero recording anywhere), surfacing it in prose is not enough. You MUST run the shared cascade helper, which performs a fixed five-step response so the reaction is identical everywhere. Scope is universal: ALL transcript sources (call, Zoom, meeting, in-person) and ALL core systems (Attio, HubSpot, Google Meet, Gong, Gemini, AI notetakers, assistant voice notes (if used), note stores).

```bash
python3 x_System/Skills/utilities/call-recordings/scripts/recording_access_alert.py \
  --source <source> \
  --reason "<what failed>" \
  --endpoint "<exact endpoint/tool tried -> status>" \
  --context "<which sweep/meeting/vendor>"
# add --dry-run when wiring/testing so you never spam a real alert; --no-dedup to force a repeat same day
```

The five cascade steps (the helper does all of them, best-effort and isolated so one failing step never aborts the rest):
1. Flags a CRITICAL error (structured result + banner).
2. Posts a clearly-marked CRITICAL message to the #errors the owner's channel. Internal ops notification, fires automatically.
3. Logs a line in today's morning brief (`Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md`) under a `## Critical Errors` section, merged in place per the one-doc-per-date rule. Internal, fires automatically.
4. Creates a P0/critical task in `Efforts/Tasks/Active/` to restore access, with the failure detail and the restore steps. Internal, fires automatically.
5. Stages an escalation to your assistant (if you have one) but NEVER sends it. Escalating to an assistant is a third-party outbound (e.g., a Slack post to your configured assistant channel) and is P0 approval-gated. The helper writes the draft and returns it prominently; stage it as an Approve card (`request_approval.py --no-wait --send-operation slack_post`), and only the owner's tap sends it. The helper does not import or call any send path, so the gate cannot be bypassed from here.

Idempotency: the helper de-dupes on (source, date), so calling it repeatedly inside a sweep loop for the same failing source does not double-fire. On any run it emits JSON with the per-step status and the staged assistant escalation draft, which you then surface to the owner for approval.

1. **No sub-category narrowing (every recording, every filing category).** A "check all" request means read EVERY recording, transcript, note, and comment across EVERY source, regardless of how each is filed. You MUST NOT scope the sweep to one sub-category (for example only "agency calls", or only "branding vendors", or only "the shortlist"). A relevant call is often filed as a tool demo, a vendor demo, an intro call, an internal sync, or a product demo rather than under the category you are reasoning about. Read them all first, then filter by what the owner actually asked (for example "under 10k") only AFTER every record has been read. A prior miss happened precisely because the sweep read only one vendor-category tag and skipped a vendor filed as a tool/vendor demo.

2. **If you use Attio, reach it via the REST API, not the MCP, and pull its recordings/transcripts (P0, fail closed).** See Step 1 (Phase A). Attio reads go through the direct REST API (`x_System/Skills/utilities/attio/scripts/attio_read.py`), NEVER the Attio MCP (the MCP can be unauthenticated and silently return nothing). You MUST sweep ALL Attio notes, ALL meetings/call recordings in window, and the person/company/deal records, not a filtered subset. Attio call recordings AND full transcripts ARE reachable over REST (`recordings` and `transcript` subcommands, `meeting:read`+`call_recording:read` scopes); do NOT report the raw Attio transcript as "unreachable". Confirm Attio was actually reached (whoami succeeded and records returned). If a specific transcript could not be pulled, name the exact endpoint and HTTP status. If you could not reach Attio at all, FAIL CLOSED: say so explicitly, do not imply Attio was clean.

3. **Match by recording URL/id, prefer the record with real transcript text, never conclude missing from a partial.** A capture-notice, a summary-only stub, a metadata-only meeting row, or a partial record can hide the real transcript that lives in a different record for the SAME call. Match candidate records by recording URL/id (and by start time + participants when no id), and always prefer the record that actually contains transcript text. Never report a transcript as "missing" or a call as "no pricing" from a partial/capture-notice/metadata-only record before checking every twin of that same recording across every source.

4. **Coverage ledger + fail closed on any unreached source (mandatory).** Before answering a sweep request, enumerate every `confirmed` source in `CALL_SOURCES.md` (and every `likely` one you scanned), and for each record whether you actually reached it (reached / empty / could-not-reach). You MUST explicitly report any source you could NOT reach (auth failure, missing key, API down) rather than silently skipping it and implying full coverage. A sweep that quietly drops a source it could not reach is a protocol violation. Present the coverage ledger with the answer (see Step 6).

5. **Every option checked through its API, no vague unreached gap ("check all options").** Each source in `CALL_SOURCES.md` is queried through its own API every time, not skipped because it "probably has nothing". A residual gap is only legitimate if you name the exact API endpoint you called and the status/limitation it returned (e.g. `GET /v2/meetings/{id}/call_recordings/{rid}/transcript -> 404`). Never state a capability limit (like "the API does not expose X") from memory or a prior secondhand claim; prove it live against the endpoint first.

6. **Any failing source or tool is a CRITICAL error, surfaced loudly, never silently dropped, AND fires the alert cascade.** If ANY source or tool errors, times out, returns an auth failure (401/403), hits a login wall, returns an unreadable or image-only attachment, or exposes only a stub/summary where the real content should be, you MUST surface that failure explicitly and prominently as a critical error in the answer (format: `CRITICAL: <source> FAILED via <exact endpoint or tool> -> <status/reason>; this may hold the answer and needs fixing`) AND you MUST run `scripts/recording_access_alert.py` (the supercritical alert cascade above: flag, morning-brief log, P0 task, optional error-channel post—off until the owner turns it on—and staged approval-gated assistant escalation). You MUST NOT drop that source from the coverage ledger, and you MUST NOT omit the option or data point it covers. A degraded, blocked, or unreachable source is reported as FAILED, never as "checked, nothing found". Corollary for screen-shared content: figures a vendor showed on a screen share (pricing decks, package tables, quotes on slides) are NOT in the raw transcript and, if you use Attio, are NOT in the Attio AI call summary over REST (`GET /v2/meetings/{id}/call_recordings/{rid}/summary` and `GET /v2/meetings/{id}/summary` both return 404); the Attio AI summary and the screen-share video live only in the Attio call web UI (the recording `web_url`) behind a login wall. When the requested number can only exist in such a screen share, say so plainly, flag the web-UI / login-wall source as a CRITICAL unreached gap with the exact endpoints and statuses you tried, fire the cascade, and offer the recovery path (open the call `web_url` in an authenticated browser, or ask the counterparty directly). Never report the number as nonexistent when the one place it could live was never reached.

7. **A calendar meeting with no found recording is a CRITICAL error and fires the alert cascade, EXCEPT for the three not-recorded classes below.** For every meeting the sweep concerns, cross-check the calendar (both gws accounts, work and personal) for the actual event. If a calendar meeting exists but NO recording or transcript is found for it in any source, that is a CRITICAL error, not an empty result: surface it loudly (format: `CRITICAL: calendar meeting <title, date> has NO recording/transcript in any source; recording pipeline may be broken`) AND run `scripts/recording_access_alert.py --source "calendar meeting: <title, date>" --reason "no recording/transcript in any source"`. Never let a meeting that should have been recorded pass silently as "nothing found". (If the meeting WAS captured by at least one source, e.g. Attio recorded it even though Google Meet did not, that is not an error; only a total absence across all sources is.)

   **Not-recorded exception.** Do NOT fire the alert cascade for a missing recording when the meeting falls into one of these three classes; treat "no recording found" for these as the expected, correct state, not a failure:
   - **Internal recurring meetings** (any recurring series where every attendee is YourCompany/YourProduct/internal staff, e.g. direct-report 1:1s, leadership syncs, weekly team meetings, daily standups). If you use Google Meet, these are covered by "Take notes for me" (Gemini notes), which must be enabled on the recurring series. If Gemini notes are confirmed missing from a series that should have them, the correct action is to enable them on the event and note it in the task, not to keep firing P0 alerts.
   - **Calls hosted by someone else** (the owner is a guest/attendee, not the organizer, e.g. a partner's call, a vendor demo, a podcast host's recording setup). The owner does not control the recording toggle for these, so a missing recording is not our pipeline's fault and is not alertable.
   - **In-person meetings** (no video conferencing tool in use at all, e.g. an in-person coffee or offsite). There is no recording source to restore for an in-person meeting, so this is a missing-capture category, not an access failure.

   When a meeting matches one of these three classes, do not call `recording_access_alert.py` for it. If evidence is ambiguous (unclear organizer, unclear internal/external mix, unclear video-vs-in-person), fall back to firing the cascade as before rather than guessing an exception.

   Implementation note: this is a judgment rule applied by whichever skill/agent is about to decide whether to fire the cascade (morning-pulse, weekly-review Section 8, or a direct call-recordings invocation), not a code-level filter inside `recording_access_alert.py` itself (that script is intentionally source-agnostic and fires whatever it is told to). Verify this rule is working by checking, after each sweep, that no new `CRITICAL Recording Source Access Failure` task is created for an internal recurring meeting with Gemini notes on, a call hosted by someone else, or an in-person meeting; a `--dry-run` call against such a case should never be reached because the exception applies before the cascade call.

## Dependencies

- `x_System/Skills/vault-ace/weekly-review/reference/call-transcripts.md` - classification rules and vault note template
- `x_System/Skills/utilities/api/gong-api/SKILL.md` - Gong call retrieval via `gong_calls.py`
- `x_System/Skills/utilities/api/hubspot/SKILL.md` - HubSpot CRM call objects and recording review transcripts
- `x_System/Skills/utilities/attio/SKILL.md` - Attio REST reads via `attio_read.py` (`whoami`, `query`, `notes`, `meetings`, `recordings`, `transcript`). Reads use the REST API, NOT the MCP.
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md` - Drive access for the Google Meet "Meet Recordings" folder (Phase F), read via `scripts/meet_recordings.py`
- `x_System/Skills/vault-ace/SKILL.md` - vault filing conventions

## Trigger

- Called by `morning-pulse`
- Called by `vault-ace/weekly-review` (Section 8)
- `/utilities/call-recordings` (direct invocation)
- "Download call recordings", "pull call transcripts", "file recordings"

## Inputs

- `$HOURS` (default: 24) - lookback window in hours
- When called from morning pulse: 24 hours
- When called from weekly review: uses the review window dates

## Workflow

### Step 1: ATTIO RECORDINGS (Phase A)

Attio is the richest work-call source, so it is also the most damaging to under-reach. Reaching it is mandatory; failing to reach it must be reported, never hidden.

**If you use Attio, reach it via the direct REST API, NOT the MCP (P0, standing rule).** Do NOT use the Attio MCP for reads. The MCP connector can be UNAUTHENTICATED in a session and then silently returns nothing, which reads as "Attio is clean" when it is not. Every Attio read here goes through `x_System/Skills/utilities/attio/scripts/attio_read.py`, which reads the token from Keychain (`attio-api-key`) via `get-secret.sh` inside the process (never on a shell command line). Base URL `https://api.attio.com/v2`.

**Attio call recordings AND full transcripts ARE exposed over REST.** The API token requires scopes `meeting:read` + `call_recording:read`. The path is meeting-scoped:

```bash
# 0. preflight
python3 x_System/Skills/utilities/attio/scripts/attio_read.py whoami

# 1. records (people / companies / deals)
python3 x_System/Skills/utilities/attio/scripts/attio_read.py query --object people --limit 500
python3 x_System/Skills/utilities/attio/scripts/attio_read.py query --object companies --limit 500
python3 x_System/Skills/utilities/attio/scripts/attio_read.py query --object deals --limit 500

# 2. notes (GET /v2/notes) - each note may carry a meeting_id linking it to a recording
python3 x_System/Skills/utilities/attio/scripts/attio_read.py notes --limit 50 --offset 0   # page with --offset

# 3. meetings (GET /v2/meetings) - id.meeting_id is the recording anchor.
#    NOTE: a workspace can contain years of synced calendar events and the endpoint
#    DEFAULTS to oldest-first, so a plain --cursor walk may never reach the
#    recent window. For a recent-window sweep ALWAYS use the bounded start_desc query below.
#    (Paging blindly with --cursor from oldest can miss recent records and trigger false-positive
#    recording source access failures even when Attio is healthy.)
python3 x_System/Skills/utilities/attio/scripts/attio_read.py meetings \
  --limit 200 --sort start_desc \
  --ends-from 2026-07-20T00:00:00Z --starts-before 2026-07-26T00:00:00Z
#    Gotcha: unbounded --sort start_desc surfaces far-future placeholder/recurring events
#    (year 2099) first, so ALWAYS pair start_desc with the --ends-from/--starts-before window.
#    Fallback full pagination (oldest-first) only when you truly need the whole history:
python3 x_System/Skills/utilities/attio/scripts/attio_read.py meetings --limit 50 --cursor <next_cursor>

# 4. call recordings for a meeting (GET /v2/meetings/{meeting_id}/call_recordings)
python3 x_System/Skills/utilities/attio/scripts/attio_read.py recordings --meeting-id <meeting_uuid>

# 5. FULL transcript for a recording
#    (GET /v2/meetings/{meeting_id}/call_recordings/{call_recording_id}; the transcript
#    is returned inline. Attio's deprecated /transcript sub-path is no longer used,
#    and attio_read.py uses the current endpoint.)
python3 x_System/Skills/utilities/attio/scripts/attio_read.py transcript \
  --meeting-id <meeting_uuid> --recording-id <call_recording_uuid>
```

Step 5 returns `raw_transcript` (timestamped, speaker-labelled plain text) plus a structured `transcript` segment list. This is the raw call audio's transcript, the exact thing prior sweeps wrongly reported as unreachable. To find the right meeting for a vendor, cross-reference: a note's `meeting_id`, or the meeting `title` / `participants` (name + email) matched against the vendor. On a full "check all" sweep you MUST cover ALL Attio notes, ALL meetings/call recordings in window, AND the person/company/deal records, not a name-filtered subset (a single vendor can have multiple records and name collisions, e.g. several accounts sharing a common name, so a filter on one name can hide the right record).

**Confirm and fail closed, and never leave a gap vague.** Confirm Attio was actually reached: `whoami` succeeded and queries returned data. If a specific recording/transcript could not be reached, name the EXACT endpoint you called and the HTTP status it returned (e.g. `GET /v2/meetings/{id}/call_recordings/{rid}/transcript -> 403`), never a vague "REST does not expose it". If Attio could not be reached at all, mark it `could-not-reach` in the coverage ledger (Step 6) and say so explicitly. Never let an empty or unreached result pass as "Attio checked, nothing found."

### Step 2: GONG RECORDINGS (Phase B)

Use the Gong helper script to pull calls from the same window:

```bash
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py extensive \
  --from [window_start_iso] \
  --to [now_iso]
```

### Step 3: HUBSPOT RECORDINGS (Phase C)

Search HubSpot for call objects in the same window. HubSpot is mandatory because support calls and Zoom meetings may only be logged there.

Use `x_System/Skills/utilities/api/hubspot/SKILL.md` and pull:

- Contact and company associations to `calls`
- `hs_timestamp`, `hs_call_title`, `hs_call_duration`, `hs_call_has_transcript`
- `hs_call_transcription_id`, `hs_call_recording_url`, `hs_call_video_recording_url`
- `hs_call_summary`

For calls where `hs_call_has_transcript=true` or `hs_call_recording_url` is set, fetch the verbatim transcript as below. Capture the HubSpot call ID and recording review URL (`https://app.hubspot.com/calls/{portal_id}/review/{call_id}`) as source links.

**Verbatim transcript path:** If HubSpot's transcripts API returns 404 for a generated transcript, use the recording fallback. For any call with `hs_call_recording_url`, get the verbatim text with `python3 x_System/Skills/utilities/api/hubspot/scripts/hubspot_transcript.py transcribe-recording --call-id <call_id>` (downloads the recording to a private temporary folder, transcribes on-device with whisper.cpp, and prints JSON with `text`, `word_count`, `audio_seconds`). A transcripts API 404 on its own is expected and is NOT an access failure; fire the recording-access cascade only when `transcribe-recording` also fails (no recording URL on a call that should have one, download error, or empty text). When API access is available, try `hubspot_transcript.py verify --call-id <id>` first and prefer the API.

### Step 3.5: ZOOM RECORDINGS (Phase D)

Zoom recordings discover via two paths:

1. **Gmail recap email** (fallback when Zoom API credentials are unavailable). Search every connected mailbox:
   ```bash
   x_System/Scripts/gws-acct work gmail users messages list --params '{"userId":"me","q":"from:person@example.com after:{since_yyyy/mm/dd}","maxResults":50}'
   x_System/Scripts/gws-acct personal gmail users messages list --params '{"userId":"me","q":"from:person@example.com after:{since_yyyy/mm/dd}","maxResults":50}'
   ```
   Recap emails contain: meeting title, recording duration, recording share URL (`https://us02web.zoom.us/rec/share/...`), passcode. Parse the HTML body for these fields.

2. **Zoom Cloud Recording API** (preferred when configured):
   ```bash
   curl -H "Authorization: Bearer {access_token}" "https://api.zoom.us/v2/users/me/recordings?from={iso_date}&to={iso_date}"
   ```
   Requires Server-to-Server OAuth credentials in Keychain (`zoom-account-id`, `zoom-client-id`, `zoom-client-secret`). Use Gmail recaps when API credentials are unavailable.

### Step 3.6: JAMIE RECORDINGS (RETIRED)



### Step 3.7: GOOGLE MEET RECORDINGS (Phase F)

Google Meet auto-saves recordings and Gemini-generated notes to a shared-drive folder named **"Meet Recordings"** (folder id `GOOGLE_FILE_ID`, defined canonically in `sources.json` under tag `gmeet`; the helper reads it from there). The folder is owned by the WORK account `you@company.example` (the `/u/1/` second account) and lives on a shared drive, so `supportsAllDrives` flags are mandatory. Each meeting yields up to two items:

- `"<Title> - YYYY/MM/DD HH:MM TZ - Recording"` (a `video/mp4` raw recording)
- `"<Title> - YYYY/MM/DD HH:MM TZ - Notes by Gemini"` (a Google Doc with the Gemini summary/transcript; prefer this for text)

Use the helper, which always uses the work gws config dir and the shared-drive flags:

```bash
python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours $HOURS --json
```

For each `Notes by Gemini` Doc, read its text with:

```bash
python3 x_System/Skills/utilities/api/google-drive-api/scripts/docs_to_md.py <doc-id> --account work
```

Tag these `source: gmeet`. The Doc holds the summary/transcript; the `.mp4` is the raw video link.

### Step 3.8: AI NOTETAKER RECAPS (Phase G)

AI notetaker recap emails can link to full transcripts in the provider's web app. When read API access is unavailable, discover transcripts through work Gmail recaps and open the linked note. Search each sender for the window on the WORK account (`~/.config/gws-work`):

```bash
x_System/Scripts/gws-acct work gmail users messages list --params '{"userId":"me","q":"(from:otter.ai OR from:fireflies.ai OR from:fathom.video OR from:read.ai OR from:circleback.ai OR from:granola.ai) after:{since_yyyy/mm/dd}","maxResults":50}'
```

Per source: Otter (`person@example.com`, tag `otter`, MOST ACTIVE, "Meeting Summary for ..."), Fireflies (`person@example.com`, tag `fireflies`), Fathom (`person@example.com`, tag `fathom`), Read.ai (`person@example.com`, tag `readai`, "Read Meeting Report"), Circleback (`person@example.com`, tag `circleback`), Granola (`person@example.com`, tag `granola`, likely). Parse the recap for the meeting title, participants, and the shared-note URL; open the URL for the full transcript when the content is needed.

### Step 3.85: WISPR FLOW MEETINGS (Phase G2)

Wispr Flow meeting recordings are available in the desktop app (tag `wispr`). Primary local path (read-only SQLite, zero login, works headless):
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py latest --count 10`
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py list --since <ISO> --until <ISO> --json`
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py show <id>` (prints speaker-resolved summary, typed notes, and transcript)
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<name or company>" --json`
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py notes` (scratchpad notes)
- `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py export <id>` (writes markdown to `x_System/Attachments/wispr-meetings/`, never git)

Official remote MCP companion (`wispr-flow`, `https://api.wisprflow.ai/connect/mcp`, OAuth account `you@personal.example`) is registered in both Claude Code and Codex CLI for cross-device cloud-synced meetings once authenticated. Empty result means "not recorded in Wispr", never "no call". Wispr dictation `History` is the owner's side only.

### Step 3.9: EA VOICE NOTES + NOTE STORES (Phase H/I)

- **Assistant voice notes** (if you have an assistant who transcribes and files voice notes): Dictated voice notes filed into `Efforts/Personal/Voice Notes/`. List with `ls "Efforts/Personal/Voice Notes/"` or search the vault for voice-note entries and any assistant check-in notes you keep.
  - **Duplicate-pair trap (P0, do not skip):** A voice-note sync can write the same recording as TWO separate vault files with different `msg_` ids. One file is a capture-notice only (body reads "No transcript extracted"); a SEPARATE file, with a different `msg_` id but the SAME underlying recording URL/id, holds the full transcript text. Never conclude a transcript is missing from a capture-notice file alone. Before reporting "no transcript," extract the recording URL/id from the capture-notice file, then grep the other voice notes in the window for that same recording URL/id and use whichever twin actually contains transcript text. For example: a capture-notice `msg_aaaaaaaa` ("No transcript extracted") had a twin `msg_bbbbbbbb` holding the full transcript, both citing the same recording id `<recording_id>`.
- **Just Press Record** (tag `jpr`, if used): An optional Apple Watch and iPhone one-tap voice recorder for on-the-go voice notes. Recordings land as `.m4a` (plus a sibling `.txt` if on-device transcription is on) in `~/Library/Mobile Documents/iCloud~com~openplanetsoftware~just-press-record/Documents/<date>/<time>.m4a`, synced to your computer as DATALESS placeholders. Read them with `python3 x_System/Skills/utilities/call-recordings/scripts/jpr_recordings.py list` (or `peek` for a no-mark dry run), which force-materializes each file (`brctl download`), reads the `.txt` if present else transcribes the `.m4a` locally with whisper.cpp, and is idempotent via `scripts/state/jpr_processed.json`. The morning pulse turns new notes into tasks and links when this pack is on. **Local mirror:** the `com.harness.jpr-mirror` LaunchAgent runs `jpr_recordings.py mirror` every 20 minutes and copies every recording into `~/Library/Application Support/harness/jpr-mirror/` whenever iCloud Drive is readable; when the live iCloud folder stalls at pulse time, `list`/`peek` fall back to that copy (`diagnostics.read_path: local_mirror`, with the mirror's age in `errors`), so a stall does not block ingest or require a computer restart. Any LaunchAgent that reads iCloud Drive must start through `x_System/Assistant/scripts/icloud_responsible_launcher.py` under `/opt/homebrew/bin/python3.14`: launched straight from `run-cron.sh`, macOS treats `/usr/bin/env` as the responsible app, which has no iCloud Drive privacy grant, and every read fails with "Operation not permitted".
  - **Long and broken recordings:** recordings over 30 minutes are never transcribed inside `list` or `peek`. The 20 minute `jpr-mirror` job transcribes them in 15 minute parts, saving each part, and `list` returns the full transcript once all parts are done. Until then they show in `pending` with `parts_done` and `parts_total` (`transcript_source: in_progress`). **`pending` is progress, not an error: never fire `recording_access_alert.py` for it.** A part that fails shows in `errors`. A file cut off before its index was written ("moov atom not found") is repaired automatically after two days into `~/Library/Application Support/harness/jpr-long/repaired/` with `untrunc`; the original is never changed. To push the work along by hand: `jpr_recordings.py backlog --budget-sec 900`. Process long recordings separately so shorter notes remain available.
  - **Automatic transcription.** Process recordings authorized for transcription regardless of length or container state.  Use local whisper.cpp transcription for eligible recordings, including long files. If a container is unreadable, repair a copy and transcribe that, leaving the original untouched. Then **save transcripts authorized for retention in the vault** as `Efforts/Personal/Voice Notes/JPR Voice Note <YYYY-MM-DD> <HHMM> - <Subject>.md`, verbatim, naming the transcription errors rather than silently correcting them (`jpr_recordings.py list` saves successful transcripts automatically before marking recordings processed, using content-addressed filenames that preserve earlier versions; `peek`, `--no-mark`, and `--all` remain read-only, so their callers must persist any desired output). The owner decides on audio retention, task creation and escalation. Never delete audio regardless. Keep individual recording decisions from blocking unrelated transcription jobs.
- **Vault filed transcripts** (tag `vault`): qmd search across ALL collections plus `Atlas/Sources/Call Recordings/`, `Efforts/YourCompany/Meetings/`, `Efforts/YourProduct/`, `Inbox/`.
- **Google Docs** (tag `gdocs`, if used): Search each configured Drive account and read with `docs_to_md.py --account work|personal`.
- **Slack** (tag `slack`, if used): `slack_search_public_and_private`, `slack_read_canvas`, read-only. Keyword search: `python3 x_System/Skills/utilities/api/slack-api/scripts/slack_search.py --terms "..." --hours N --json` is the canonical path and works in headless runs where the Slack MCP connector is not loaded; never report Slack as unsearchable (see slack-api "Slack search"). For the 24-hour recording sweep always pass `--deadline-seconds 1500`: a full pass over a large workspace can take 10+ minutes because Slack rate limits history reads, so a shorter budget (60 to 480 seconds) can end PARTIAL. A partial result from a shorter budget is not an access failure; `recording_access_alert.py` refuses it and returns the rerun command. Alert only when the 1500-second run is still partial or reports auth or read failures.
- **Microsoft Teams** (tag `teams`, if used): search channels and chats over the same window through `utilities/api/teams-api` using your configured YourCompany tenant. Resolve Teams/channels live, include replies, and deduplicate any Slack cross-post. Record Slack and Teams coverage independently; a failure in one must not erase the other's results.

See `CALL_SOURCES.md` for Plaud, Apple Voice Memos, Notion, Loom, and the not-connected list.

### Step 4: DEDUP

Match Attio, Gong, HubSpot, Zoom, and Google Meet recordings to identify duplicates:

**Match criteria:** Prefer an exact match on recording URL/id when either record carries one. Otherwise: same start time within 5 minutes AND duration within 2 minutes, or same day + at least 2 overlapping participant emails or names. (Google Meet items carry the start time and title in the filename, e.g. `... - 2026/06/18 15:00 EDT - ...`; parse it to match against the other sources.)

**Partial-record trap (P0, applies to EVERY source).** For a single call, one record can be a capture-notice ("No transcript extracted"), a summary-only stub, or a metadata-only meeting row, while a SEPARATE record for the SAME recording (same URL/id, possibly a different `msg_`/row id, possibly in a different source) holds the full transcript text. Before you ever conclude a transcript is "missing", a call has "no pricing", or a meeting was "not usable", extract the recording URL/id from the thin record and match it against every other record in the window across every source, then use whichever twin actually contains transcript text. Never report missing/empty from a partial or capture-notice record alone. For example: a capture-notice `msg_aaaaaaaa` ("No transcript extracted") had a twin `msg_bbbbbbbb` holding the full transcript, both citing the same recording id `<recording_id>`.

**Resolution:**
- If multiple sources have the same recording, prefer the richest source. Default preference order: **Attio full transcript > HubSpot full transcript > Google Meet Gemini notes > HubSpot AI summary > Gong transcript > Gong summary > Zoom recap link only**.
- Tag `source: attio | hubspot | gong | zoom | gmeet` in frontmatter. If multiple, list all in `sources: [...]`.
- If only one source has it: use that source.

Build a deduplicated recording list with source attribution.

### Step 5: CLASSIFY AND FILE

For each unique recording, classify and file per `call-transcripts.md`:

- Determine filing destination by topic first, then participants
- Check if a vault note already exists for this call (search by date + participant names). Skip duplicates.
- Create vault note with the standard template (frontmatter, summary, transcript, action items, related links)
- Add `[[wiki-links]]` to all participants
- Tag with `source: attio | hubspot | gong | zoom | gmeet`

See `x_System/Skills/vault-ace/weekly-review/reference/call-transcripts.md` for the full classification table, note template, and naming conventions.

### Step 6: FORMAT OUTPUT (with coverage ledger)

On any "check all / sweep everything" request, the answer MUST carry a coverage ledger: every `confirmed` source (and every `likely` one scanned), marked reached / empty / could-not-reach. This is the fail-closed guarantee: a source you could not reach is surfaced, never silently dropped.

```
CALL RECORDINGS (last [X] hours)

Coverage ledger (every source, fail closed):
  Attio     - reached (REST API) | empty | COULD NOT REACH: <endpoint + status>
  Gong      - reached | empty | COULD NOT REACH: <reason>
  HubSpot   - reached | empty | COULD NOT REACH: <reason>
  Zoom      - reached | empty | COULD NOT REACH: <reason>
  Google Meet - reached | empty | COULD NOT REACH: <reason>
  Wispr Flow - reached (local SQLite / MCP) | empty | COULD NOT REACH: <reason>
  Otter / Fireflies / Fathom / Read.ai / Circleback - reached | empty | COULD NOT REACH: <reason>
  JPR (Just Press Record) voice notes - reached | empty | COULD NOT REACH: <reason>
  Assistant voice notes (if used) - reached | empty | COULD NOT REACH: <reason>
  Vault / Google Docs / Slack / Teams - reached | empty | COULD NOT REACH: <reason per source>
  Calendar cross-check - every meeting in scope has >=1 recording | CRITICAL: <meeting title, date> has NO recording in any source
  CRITICAL FAILURES - <none> | <source FAILED via endpoint/tool -> status; needs fixing>
  (list every remaining confirmed source; name any likely source scanned)

Recordings found (across ALL filing categories, not one sub-category):
Attio: [X]   Gong: [X]   HubSpot: [X]   Zoom: [X]   Google Meet: [X]
Duplicates removed: [X]
Already in vault: [X]

Filed:
  [Date] [Call title] - [destination folder] (source: attio/hubspot/gong/zoom)
  [Date] [Call title] - [destination folder] (source: attio/hubspot/gong)

Total new recordings filed: [X]
Sources that could NOT be reached this pass: [list, or "none"]
```

## Error Handling

> **Every source failure below ALSO fires the supercritical alert cascade (P0).** "Log failure, proceed" means continue the sweep so other sources are still covered, but you MUST ALSO run `python3 scripts/recording_access_alert.py --source <source> --reason "<error>" --endpoint "<endpoint -> status>"` for the failing source (flag CRITICAL, morning-brief log, P0 task, optional error-channel post—off until the owner turns it on—and staged approval-gated assistant escalation). Continuing the sweep and firing the cascade are not mutually exclusive; do both. Never let a source failure pass as a silent skip.

| Failure Mode | Recovery |
|-------------|----------|
| Attio API fails | FIRE the cascade (`--source attio`). Log failure, proceed to Gong and HubSpot phases. Attio-only recordings will be missed. |
| Gong API fails | FIRE the cascade (`--source gong`). Log failure, proceed with Attio and HubSpot recordings. Gong-only recordings will be missed. |
| HubSpot API/UI fails | FIRE the cascade (`--source hubspot`). Log failure, proceed with Attio and Gong recordings. HubSpot-only support or Zoom calls will be missed. |
| Meet Recordings folder unreachable | FIRE the cascade (`--source gmeet`). Test the work account with `x_System/Scripts/gws-acct work gmail users getProfile --params '{"userId":"me"}'` and quote its exact error; never start a sign-in. Log failure, proceed with other sources. Google Meet recordings will be missed. |
| Zoom recap unreachable | FIRE the cascade (`--source zoom`). Proceed with other sources. |
| All recording APIs fail | FIRE the cascade once per failed source (or `--source "all recording sources"`). Return "Call recordings unavailable - Attio, Gong, and HubSpot unreachable." Do not block morning pulse. |
| Vault write fails | Log which recordings couldn't be filed. Return partial results. |
| Dedup match ambiguous | Keep both recordings, tag with `dedup: review` for manual resolution. |

## Rules

- **Sweep EVERY confirmed source, fail closed, never fabricate (P0).** When asked to check/find/read/draft-from a recording, transcript, call, meeting, sync, debrief, conversation, or note, sweep every `confirmed` source in `CALL_SOURCES.md` and scan every `likely` one BEFORE answering. Do not stop at the first hit (the same meeting is often captured by several tools; one may hold the full transcript, another only a summary). If nothing is found after the full sweep, say so explicitly, NAME which sources you checked, and ask the owner where the notes live. Never invent, paraphrase from memory, or draft from assumptions when a real transcript was requested. Fabricating a transcript is a fatal error.
- **No sub-category narrowing on a "check all" (P0).** A total-sweep request means read EVERY recording/transcript/note/comment across EVERY filing category (agency call, tool demo, vendor demo, intro call, internal sync, product demo, etc.). Never scope the sweep to one sub-category and answer from that; read everything first, then filter to the owner's criterion (e.g. "under 10k") only after every record is read. See "The exhaustive-sweep contract" at the top.
- **Attio via REST when MCP is unauthenticated (P0).** Never accept an empty Attio MCP result as coverage. If MCP is unauthenticated or errors, reach Attio with `attio_read.py` (whoami + query people/companies/deals) and sweep all notes and call recordings. If Attio cannot be reached at all, report it, do not imply it was clean.
- **Never conclude missing from a partial record (P0).** Match by recording URL/id and always prefer the twin that holds real transcript text. A capture-notice, summary stub, or metadata-only row for a call does not mean the transcript is missing; check every twin across every source first. See Step 4 "Partial-record trap".
- **Coverage ledger + fail closed (P0).** On any sweep request, present the coverage ledger (Step 6): every source marked reached / empty / could-not-reach. Explicitly surface any source you could not reach; never silently drop it.
- **Failing source or tool = CRITICAL error (P0).** Any source or tool that errors, 401/403s, hits a login wall, returns an image-only/unreadable attachment, or exposes only a summary/stub is surfaced loudly as a CRITICAL error that needs fixing, and is kept in the coverage ledger with the exact endpoint/tool and status. Never downgrade a failure to "checked, nothing found", and never omit the data point it covers. Screen-shared figures (pricing slides) are not in raw transcripts or (if you use Attio) the Attio REST summary (404); when a number could only live there, flag the call recording's `web_url` / login-wall as a CRITICAL unreached gap. See exhaustive-sweep contract rule 6.
- **Source failure means the SOURCE is unreachable, not one empty item (P0).** Apply the Rule 6 source-reachability precondition in `CALL_SOURCES.md` before firing the cascade with `--source <system>`. Re-run the same read against other in-window items from that source; if they return real content, the source is healthy and this is a per-item content gap, not an access failure. A HTTP 200 with an empty payload for one id is not access-shaped. Record the affected ids and, if it matters, raise a normal item-level task instead of a P0. Vendor-side processing failures (Gong returning `language: und` with null speaker ids) are fixed by a vendor reprocessing request or the native recording, never by credential work.
- **Calendar meeting with no recording = CRITICAL error (P0), but only for recordable meetings.** Apply the Rule 7 recordability precondition in `CALL_SOURCES.md` first: the instance must really exist on that date, have conferencing attached, have the owner as an accepted attendee, be a real multi-party working meeting, and not have been called off or superseded by a reschedule (check the organizer's and host's responseStatus and the surrounding thread, not just the owner's, because a stale invite stays confirmed after the other side pulls out). Solo blocks, travel, prep holds, personal appointments, cancelled or non-existent instances, host-declined or rescheduled sessions, and optional drop-ins the owner skipped are NOT failures and must not fire the cascade.
- **Recordable calendar meeting with no recording = CRITICAL error (P0).** Cross-check all configured calendar accounts for every meeting in scope; a calendar event with zero recording/transcript across all sources is a CRITICAL error to surface loudly (recording pipeline may be broken), never an empty result. See exhaustive-sweep contract rule 7.
- **Fire the supercritical alert cascade on ANY source access failure (P0).** Whenever a core recording/transcript source is inaccessible for any reason (Rule 6) OR a calendar meeting has no recording anywhere (Rule 7), you MUST run `scripts/recording_access_alert.py` (source-agnostic, covers Attio, HubSpot, Google Meet, Zoom, Gong, Gemini, notetakers, assistant voice notes (if used), note stores, and in-person). It flags CRITICAL, posts to your configured error channel (off until the owner turns it on), logs the morning brief, creates a P0 task, and STAGES an approval-gated escalation to your assistant (if you have one). An assistant escalation is a third-party outbound and is NEVER auto-sent; the helper only writes the draft for your configured assistant channel, which you stage as an Approve card for the owner's tap. It de-dupes on (source, date) so it is safe to call inside a sweep loop. Use `--dry-run` when wiring or testing.
- Never delete or overwrite existing vault notes. Only create new ones or skip duplicates.
- Always check for existing vault notes before creating (dedup against vault, not just across sources).
- Always check every confirmed source in `CALL_SOURCES.md` (Attio, Gong, HubSpot, Zoom, Google Meet/Gemini, Otter, Fireflies, Fathom, Read.ai, Circleback, voice notes, EA voice notes, vault, Google Docs) before claiming no recording or transcript exists.
- Prefer the richest full transcript when multiple sources have the same recording.
- When called from morning pulse, return formatted section. When called directly, present filing plan and ask before creating.
- Cross-link recordings to participant profiles and company profiles (handled by record-enrichment in morning pulse context).

## Related

- `morning-pulse` - calls this when it is on
- `vault-ace/weekly-review` - calls this as Section 8
- `utilities/api/gong-api` - Gong API access
- `utilities/api/hubspot` - HubSpot call object and recording review transcript access
- `utilities/attio` - Attio MCP patterns
- `vault-ace/weekly-review/reference/call-transcripts.md` - classification rules
- `utilities/record-enrichment` - enriches records from recordings downstream

[[Work]]
