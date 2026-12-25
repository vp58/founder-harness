# Meeting Mining (nightly transcript cron)

Sweeps yesterday's meeting transcripts across every source the owner's meetings land
in, extracts action items, decisions, stale records, and suggested updates, and
lands them in two read-only surfaces: a section in the day's daily brief and a
proposed-updates approval queue. It NEVER writes to a record, CRM, task, or any
outbound surface. It only proposes. Approval is manual.

## Why it exists

Nothing else turns "what got said in my meetings" into "here are the records
that are now stale, the files to update, the follow-ups owed." Existing archives and
copies may include recording exports, transcript backups and daily
summaries) but none mine every meeting for derived updates. This is that gap.

## Schedule

- launchd job `com.harness.meeting-mining`, nightly at 02:15 local time on the
  computer running the job. Avoid overlap with the 03:00 nightly-helper and the
  03:15 video cron.
- Runs through the standard `run-cron.sh ... EXEC python3 ...` wrapper, so it
  gets the same logging, auth pre-flight, timeout watchdog, lock, and Discord
  the owner's channel failure alerting as every other cron.

## Sources (declarative registry)

Every source is one `Source(...)` entry in `build_sources()` in the runner. The
runner iterates the registry; nothing else is source-specific. Current registry:

| key | what it sweeps | access | credential |
|---|---|---|---|
| `person_aem` | Configured local call-recordings archive, date from filename prefix. | local files | none |
| `meet` | Google Meet "Notes by Gemini" Docs modified in the window across gws accounts. Meeting-shaped titles AND Docs sitting in a Meet/recording folder both qualify (folder check widens past the pure title heuristic). | `gws` per account | gws tokens |
| `recap_mail` | Zoom / Otter / recap emails in Gmail across accounts. Usually empty (company default is Meet). | `gws` per account | gws tokens |
| `hubspot` | HubSpot call objects in the window. Mines `hs_call_summary` (AI digest) plus typed `hs_call_body`. | REST | `hubspot-private-app-token` |
| `attio` | Attio notes / meeting-linked records created in the window (`content_plaintext`). | REST | `attio-api-key` |
| `gong` | Gong calls in the window plus their verbatim transcripts. | REST | `gong-access-key` + `gong-access-key-secret`; use `gong-base-url` if the built-in host differs from your Gong tenant host |
| `wispr` | Wispr Flow desktop notetaker meetings stored locally on the computer running the job (speaker-resolved summary, typed notes, and full `refined.ndjson`/`live.ndjson` transcript via `wispr_meetings.py`). | local read-only SQLite | none |

All secrets are read via `get-secret.sh` and placed ONLY in request headers, never
on a shell command line (so the security-validator hook does not trip).

## What it does, in order

1. Sweep every registered source for transcripts dated in the window (default:
   run_date minus 1 day through now). Each source returns its transcripts plus a
   status line (swept / empty / blocked / error + count) for the coverage footer.
   A source that raises is caught and rendered as `error`, never silently dropped.
2. Run the unknown-source detection pass (see below).
3. For each NEW transcript, run one bounded, allowance-guarded `codex exec --model
   gpt-5.3-codex-spark --sandbox read-only` extraction returning strict JSON:
   action_items, decisions, stale_records, suggested_updates. Same model-routing
   and JSON-isolation pattern as `product-work-summary/gen_per_person.py`.
4. Merge a `## Meeting Mining` section into
   `Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md` IN PLACE (replaces its own
   block, never an addendum run; preserves all other sections). Ends with the
   coverage footer.
5. Write the approval queue to
   `x_System/Assistant/proposed-updates/YYYY-MM-DD.md`: each stale record and
   suggested update as an unchecked checkbox with its evidence line, plus the same
   coverage footer. This is the only place proposed edits live. Nothing is applied.

Em/en dashes are stripped from both written files (transcript evidence lines can
carry them; the vault hard rule forbids them in written files).

## Coverage footer + unknown-source detection (never miss a source)

Both outputs end with a `### Coverage` footer so a silent source failure is
VISIBLE in the daily brief instead of quietly missed:
- per-source status: `swept / empty / blocked / error` with counts,
- a "Blocked / needs attention" list when a source is down or lacks credentials,
- an "Unregistered candidate sources" list from the detection pass.

The detection pass (`run_detection`) scans for transcript-LIKE artifacts that NO
registered source claims, so a new tool entering the stack is FLAGGED, not
dropped:
- Drive: docs/folders modified recently whose name signals a transcript tool
  (Otter, Fireflies, Fathom, Grain, Avoma, tldv, "Transcript", "Recording") that
  the `meet` source would not already claim.
- Gmail: recurring senders emailing transcript/recap/notes-shaped subjects from a
  domain not already swept or known.
- n8n: workflows on the personal instance (`your-github-user.app.n8n.cloud`) whose name
  touches transcripts and is not in the registered baseline.

The per-run source states and candidate list are also written into
`_state.json` under `last_run` for auditing.

## Operating rule (P0 for coverage)

Any time a new meeting/recording tool enters the company stack, it MUST be
registered here as a `Source`. The detection pass is the safety net, not the
primary mechanism: it flags the tool the first night so you register it, after
which it is actually swept every night rather than merely noticed.

## How to add a new source

1. Write a `sweep_<name>(ctx)` returning `(list[transcript], status_dict)`.
   Each transcript is a dict with `id`, `title`, `date`, `source`, `text`.
   Build the status with `src_status(key, label, state, found, detail)`.
   Read any secret via `secret("<keychain-account>")`; put it only in a header.
2. Register it: add one `Source("<key>", "<label>", sweep_<name>)` line to
   `build_sources()`.
3. That is all. The dedupe, extraction, coverage footer, idempotency, and output
   layers are source-agnostic. Give ids a stable per-source prefix (`hubspot:`,
   `gong:`, ...) so idempotency keys never collide across sources.

## Idempotency

Every processed transcript id is stored in
`x_System/Assistant/meeting-mining/_state.json`. A re-run does not re-mine or
double-write. Ids: `local:<filename>`, `gdoc:<fileId>:<modifiedTime>`,
`gmail:<messageId>`, `hubspot:<callId>`, `attio:<noteId>`, `gong:<callId>`,
`wispr:<meetingId>`. Use
`--force` to re-mine everything in the window. Outputs are rendered from cached
extractions in state, so a re-run reproduces identical files (no clobber).

## Files

- `scripts/mine_transcripts.py` - the runner (stdlib + subprocess into gws and
  codex; no secrets read or written; gws owns its own per-account auth).
- `__HOME__/Library/LaunchAgents/com.harness.meeting-mining.plist`
- state: `x_System/Assistant/meeting-mining/_state.json`
- logs: `x_System/Assistant/logs/meeting-mining.log` (+ `-error.log`), rotated by
  run-cron.sh.

## Run it by hand

Dry run (writes nothing, touches no state):
```
python3 x_System/Skills/automations/meeting-mining/scripts/mine_transcripts.py \
  --dry-run --since 2026-07-13 --brief-date 2026-07-15 --max 3
```
Real run for a specific brief date:
```
python3 x_System/Skills/automations/meeting-mining/scripts/mine_transcripts.py \
  --brief-date 2026-07-15
```
Flags: `--dry-run`, `--force`, `--since ISO_DATE`, `--brief-date YYYY-MM-DD`,
`--window-days N` (Gmail recap lookback), `--max N` (per-run cap and per-source
cap), `--no-detection` (skip the unknown-source detection pass).

## Hard rules (enforced in the code)

- NEVER writes to a vault record, Attio, HubSpot, a task, or any outbound
  surface. Only the daily-brief section and the queue note are written, and both
  are its own reporting surfaces.
- Google access is via the `gws` CLI per account, never Zapier MCP.
- Daily-brief writes merge in place.
- No em dashes anywhere, including generated docs.

## Extending sources

Add a gws account to `GWS_ACCOUNTS`, or add a new `sweep_*` function returning
transcript dicts with `id`, `title`, `date`, `source`, `text`, and append it in
`main()`. The extraction, output, and idempotency layers are source-agnostic.

## Coverage and optional integrations

Supported nightly sources include a recording archive, Google Meet/Drive Gemini docs, Zoom/Otter
recap mail, HubSpot call objects, Attio notes, Gong transcripts. Verified live
end-to-end (HubSpot calls, Gong calls, Attio notes, and Meet docs in
a same-day run).

Coverage depends on configured integrations. The coverage
footer makes any miss VISIBLE rather than silent:
- Zoom cloud recordings via the Zoom API require Server-to-Server OAuth
  creds provisioned in Keychain.
  Treat recap emails and cloud recordings as separate sources.
- Authenticated Otter access requires an API key or a login session. Otter
  recap emails ARE covered via `recap_mail`.
- Gong: if the account lapses or is discontinued, the
  `gong` source flips to `blocked` in the footer automatically. Pull the source
  or accept the block if you retire the tool.
- HubSpot verbatim transcripts: only the AI `hs_call_summary` is mined via API;
  verbatim utterances need a browser-authenticated session (see the hubspot-api
  skill). The summary is enough for mining in almost all cases.
- Attio notes list has no server-side date sort, so the source pages ascending to
  the tail each night (fine at small volume). If note volume grows large,
  add a stored offset watermark.
- Cross-source de-dup: the same meeting can appear in both Gong and HubSpot (and
  Meet). They are mined separately today; dedupe is only within a source. This is
  extra coverage, not a miss.
