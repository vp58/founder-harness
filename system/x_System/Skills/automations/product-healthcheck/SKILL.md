---
name: product-healthcheck
description: Recurring self-test that, once enabled by the owner, probes YourProduct in the configured Slack test channel every 6 hours, rotating through six tools (HubSpot, Linear, Slack, calendar, Gong, picture) one per run, validates YourProduct's answer against live ground truth with a subscription judge (the picture probe has no numeric ground truth and is judged only on a real, non-refusal answer), and reacts thumbs-up on accurate or thumbs-down on inaccurate. Genuine operational failures trigger alerts in the owner's approved report errors channel if configured. A LaunchAgent can schedule the test on macOS.
user-invocable: false
allowed-tools: Read, Write, Edit, Bash
version: 2.4
last_updated: 2026-12-22
---

# YourProduct Slack Health Check

Once enabled by the owner, the scheduled job probes YourProduct every 6 hours and
gives an at-a-glance signal of whether YourProduct is working: a thumbs-up on the test message
means the last probe was judged accurate, a thumbs-down means it was judged inaccurate. A
thumbs-down is a normal verdict, not a cron failure, so it does not alert the owner's channel.
Only genuine operational failures (no reply, source/judge error, crash) alert #errors.

## Tool rotation (one tool per run)

Each run probes a DIFFERENT tool, advancing through a fixed five-tool cycle and
wrapping around:

```
HubSpot -> Linear -> Slack -> calendar -> Gong -> (back to HubSpot)
```

Email is outside the regular rotation (its probe definition is in
`scripts/tools.py` and is reachable via `--force-tool email`, but it is no
longer probed on the automatic schedule).

The current position is persisted in `state/rotation.json` as `next_index`. Each run reads
the index, picks that tool, then advances and persists `index + 1 (mod 5)`. So over five
consecutive runs (30 hours at the 6-hour cadence) every tool is probed once. A test-only `--force-tool <name>` flag forces a
specific tool without advancing the index (add `--advance` to also advance); it accepts
any defined tool, including the off-rotation `email`.

Per-tool probe question (posted using the configured YourProduct Slack mention followed by `<question>`) and its ground-truth source:

| Tool | Probe question to YourProduct | Independent ground-truth source |
|---|---|---|
| HubSpot | How many new contacts and new companies were created in HubSpot today? | HubSpot PAT (`hubspot-private-app-token`) via `hubspot_ground_truth.py`: contacts + companies created today. |
| Linear | How many Linear issues were created or updated today? | Linear API (`linear-api-key`): issues with `updatedAt` at or after midnight in the configured time zone, plus how many of those were created today. |
| Slack | How many messages were posted in the #general Slack channel today? | Slack API (`slack-user-token`): `conversations.history` of the configured #general channel since midnight in the configured time zone. |
| email (off rotation, `--force-tool` only) | How many emails did I receive in my inbox today, and how many are unread? | Gmail API via `gws` (authorized accounts only): `in:inbox after:<today>` count and `in:inbox is:unread` count. |
| calendar | Pick an approved test calendar, identify it and report today's meeting count. (YourProduct picks; the automation does not pre-select) | Parse whose calendar YourProduct named from its answer, then read that same calendar via `gws` (work account), today's events, excluding working-location and out-of-office blocks. |
| Gong | How many calls were recorded in Gong today, and what was the most recent one? | Gong API (`gong-access-key` / `gong-access-key-secret`; built-in non-secret tenant host with optional `gong-base-url` override): calls in today's window plus the most recent. |

All day boundaries are anchored to America/New_York. Tool definitions, questions, and
ground-truth pullers live in `scripts/tools.py` (the `TOOLS` registry and `ROTATION` list).

### Graceful degradation per tool

If a tool's ground truth is genuinely not reachable on a given run (API down, token missing,
all accounts failing), that run does NOT silently pass or hard-fail. Instead the puller
returns `reachable=False`, the judge is told ground truth was unavailable and judges only
whether YourProduct returned a real, non-refusal, plausible answer for that tool, and the run record
(and any thumbs-down error reply) notes that ground truth was unavailable. Ground truth is
never fabricated.

## What one run does

1. Picks the tool for this run from `state/rotation.json` and advances the index.
2. Posts a top-level message in the owner-approved Slack test channel mentioning YourProduct:
   `<@PRODUCT_USER_ID> <that tool's question>` (e.g. for Linear:
   `... How many Linear issues were created or updated today?`).
   - Posted as the Slack USER (Keychain `slack-user-token`, which is the owner's user identity).
     YourProduct answers real user messages, not bot messages, so a user post is required.
   - Goes through `post_to_auto_approved_channel.py`, so the outbound consistency gate and
     the file/em-dash hooks still apply. `product-test` is already on the auto-approve allowlist.
3. Waits ~3.5 minutes (`--wait-sec 210`), polling the thread for YourProduct's reply
   (match the configured YourProduct Slack user ID).
4. Pulls that tool's ground truth via its puller in `scripts/tools.py`.
5. Judges YourProduct's free-text answer against the ground truth using codex Spark on
   subscription auth (`x_System/Assistant/scripts/agents/codex-worker-exec.sh exec --model gpt-5.3-codex-spark`, which refuses when the allowance is used up).
   The judge prompt states which TOOL is being checked and what the ground truth is. It
   returns `ACCURATE` or `NOT_ACCURATE` plus a one-line reason. This is a HEALTH verdict with
   snapshot-timing tolerance (see "Health verdict and tolerance" below), not an exact-count
   audit: a working YourProduct that returns real, ballpark-correct data passes even when its counts
   differ from the ground truth by a few records.
6. On `ACCURATE`: adds a thumbs-up reaction to the original top-level message, then
   re-reads the message to confirm the reaction landed, and exits 0. No error reply is
   posted on an accurate run.
   On `NOT_ACCURATE`: adds a thumbs-down reaction to the original top-level message,
   confirms it landed, AND posts a threaded reply at the end of that thread spelling out
   the specific error found (which TOOL, the question, the ground truth, YourProduct's answer, the
   discrepancy, see "On-error thread reply" below), then exits 0. This is a routine verdict,
   NOT a cron failure, so it does NOT post to the owner's channel. The reaction plus the error
   reply are the signal.
   Only GENUINE operational failures post an alert to the owner's channel
   (`100000000007366903`) with the run id, tool, Slack permalink, and detail, and exit
   non-zero: no reply within the wait window, post failed, the judge or a Slack call errored,
   or a reaction that failed to land. A single tool's ground truth being unreachable does NOT
   alert #errors; it degrades to the non-refusal judge described above.
   On a no-reply run (YourProduct never answered, i.e. it is down) the script ALSO adds a distinct
   `:rotating_light:` reaction to the Slack test message before alerting #errors, so the miss
   is visible on the message itself, not only in the owner's channel. Thumbs-up means accurate, thumbs-down
   means replied-but-inaccurate, rotating-light means YourProduct did not reply at all.
7. Appends the run outcome to `state/runs.jsonl` (including `tool`, `tool_index`,
   `ground_truth_reachable`). Exits non-zero only on genuine failure so launchd and
   run-cron.sh surface real breakage, not a routine inaccurate verdict.

## Health verdict and tolerance

This is a HEALTH check, not an exact-count audit. The point is "is YourProduct working and returning
real data for this tool", not "do YourProduct's counts match the ground truth to the digit". There is
an unavoidable snapshot-timing gap: YourProduct answers about 1 minute after the post, while the
ground truth is pulled about 3.5 minutes after, so records can land in the window and the two
counts can drift by a few. Without tolerance, a perfectly healthy YourProduct would get a thumbs-down
over that drift, which defeats the purpose.

Verdict rubric (per tool):

- thumbs-up (ACCURATE / healthy): YourProduct actually returned real data for that tool (did not
  refuse, did not say it cannot access the tool, did not error, did not hallucinate entities)
  AND any counts it gave are in the right ballpark of the ground truth, within the tolerance
  band.
- thumbs-down (NOT_ACCURATE / unhealthy): YourProduct refused, said it cannot access the tool, returned
  empty or clearly wrong data, hallucinated entities, or gave counts WAY off (well outside the
  tolerance band). Real failures still go thumbs-down.

Tolerance band (editable constants at the top of `run_healthcheck.py`):

- `COUNT_TOLERANCE_ABS` (default `15`): forgive up to this many records of absolute drift.
- `COUNT_TOLERANCE_PCT` (default `0.20`): OR forgive up to this fraction (20 percent) of the
  ground truth, whichever is MORE forgiving (better for small numbers).

A count is "ballpark OK" if it is within the absolute band OR the percentage band. The judge
prompt is told about the timing gap and the band and is instructed to judge health, not exact
match. A deterministic safety net in the script also runs (only when ground truth was reachable
and gave numeric counts): if the codex judge returns NOT_ACCURATE but YourProduct clearly returned
real data (not a refusal/error) and every ground-truth count has a YourProduct number inside the band,
the verdict is overridden to ACCURATE. The override never flips ACCURATE to NOT_ACCURATE and
never fires on a refusal or error. To make the check stricter or looser, edit the two
constants; no other change needed.

## On-error thread reply (thumbs-down only)

When a run is judged `NOT_ACCURATE`, in addition to the thumbs-down reaction the script
posts ONE threaded reply at the end of the test message's thread (`thread_ts` = the test
message ts) stating exactly what was wrong. The reply contains:

- which TOOL was probed and the question YourProduct was asked,
- that tool's ground truth for today (the puller's summary),
- YourProduct's answer (quoted, trimmed to ~600 chars),
- the specific discrepancy that triggered the thumbs-down. For a count miss this reads
  like `messages in #general today: closest figure YourProduct gave was 2, actual is 40, off by 38`;
  for a refusal it says YourProduct could not access that tool; if ground truth was unreachable it
  says so and falls back to the judge's reason; otherwise it falls back to the judge's reason.

An `ACCURATE` run NEVER posts this reply, only the thumbs-up reaction.

The reply goes out through `post_to_auto_approved_channel.py` on `slack-user-token` (same
identity and path as the top-level post), so the outbound consistency gate and the
file/em-dash hooks still apply. Because YourProduct's quoted answer can contain Slack mrkdwn link
wrappers (`<url|label>`), HTML entities (`&amp;`), bare emails, bare domains, and em dashes,
the script first `slack_plainify`s the snippet (unwraps links, neutralizes entities and
angle-bracket constructs, strips em/en dashes) and then `defang`s any remaining auto-linkable
tokens (`person@example.com` becomes `user[at]host[dot]tld`, `domain.com` becomes `domain[dot]com`).
This keeps the reply from tripping the gate's bare-link preflight and from failing
post_with_gate's post-send integrity check (which compares sent text to Slack's stored text).
The run record in `runs.jsonl` carries `error_reply_posted: true/false` for a NOT_ACCURATE run.

A test-only `--force-verdict ACCURATE|NOT_ACCURATE` flag (off by default) overrides the judge
so either path can be exercised live during verification. It does not change normal operation.

A test-only `--force-verdict ACCURATE|NOT_ACCURATE` flag (off by default) overrides the judge
so either path can be exercised live during verification. It does not change normal operation.
A test-only `--force-tool <name>` flag forces a specific tool this run (see "Tool rotation").

## Per-tool ground-truth notes

- HubSpot: the probe uses contacts and companies read access to count records

  created today. YourProduct reads the configured HubSpot portal. If scopes are
  expanded, extend `hubspot_ground_truth.py` and widen the judge.
- Linear / Slack / email / calendar / Gong: pulled live in `scripts/tools.py` via the vault
  API skills, all anchored to America/New_York. Email tries the work gws account first then
  personal, and reports which account answered. Gong treats a 404 (no calls) as zero calls,
  not an error.
- calendar: the probe uses approved test calendars. The
  automation lets YourProduct select an approved test
  calendar and report its meeting count (`CALENDAR_QUESTION`, name-only so a
  bare email cannot trip the outbound gate). The ground truth then runs AFTER YourProduct replies:
  `gt_calendar(product_answer)` parses which calendar YourProduct named (`_match_product_pick`, preferring a
  `@company.example` email such as `teammate@company.example`, else an explicit "picked <Name>" phrase,
  else the subject of the first line), never accepting the owner's own, then reads that same calendar
  via `gws` on the work account and compares. `run_healthcheck.py` passes `product_answer` to any
  puller whose signature accepts it. Degrades gracefully: if YourProduct's pick cannot be tied to a
  connected calendar it is `reachable=False` with a note (and a distinct note if YourProduct used
  The owner's own), so the judge still yields a verdict on whether YourProduct gave a real answer.
- calendar reply capture: `get_product_reply` now concatenates ALL of YourProduct's messages in the thread
  and the poll loop waits until that text stops growing, because YourProduct often posts a short preface
  ("Let me save what I just learned, then answer.") and its real answer a few seconds later as a
  separate message. The old code captured only the first message (the preface) and mis-scored the
  run. This applies to every tool, not just calendar.
- Calendar routing note: If an assistant's calendar integration is bound to a single connection
  rather than routing across multiple workspace calendars, every calendar probe run will simply
  check that one calendar. Because the ground-truth puller dynamically parses whichever calendar
  the assistant names instead of pre-selecting one, this automation works cleanly with a single
  bound calendar and will automatically validate randomized picks once multi-calendar routing
  is supported by the assistant.

To add or change a probe, edit the `TOOLS` registry in `scripts/tools.py`: each entry has the
`question`, a `ground_truth` callable returning `{reachable, summary, counts, ...}`, and
`count_labels`. To change the rotation order or set, edit `ROTATION` in the same file.

## Files

- `scripts/run_healthcheck.py` - the orchestrator (rotate, post, wait, judge, react, alert, log).
- `scripts/tools.py` - the six-tool registry: per-tool question + ground-truth puller + labels.
- `scripts/hubspot_ground_truth.py` - pulls today's HubSpot contacts + companies via the PAT
  (called by `tools.gt_hubspot`).
- `scripts/run.sh` - thin wrapper (standalone; the plist calls run_healthcheck.py via run-cron.sh).
- `state/runs.jsonl` - one JSON line per run with tool, outcome, verdict, counts, permalink.
- `state/rotation.json` - persisted `next_index` for the six-tool rotation.
- `~/Library/LaunchAgents/com.harness.product-healthcheck.plist` - the schedule.

## Schedule

`StartInterval 21600` (every 6 hours). `RunAtLoad false` so loading the agent does not fire
an immediate run. The 6-hour cadence with a ~3.5-minute wait leaves ample headroom; run-cron.sh
also holds a per-job lock so two runs cannot stack.

## Manual run

```bash
python3 __HARNESS_HOME__/x_System/Skills/automations/product-healthcheck/scripts/run_healthcheck.py --wait-sec 210 --poll-sec 20
```

Exit codes: 0 normal verdict (accurate thumbs-up reacted, OR not-accurate thumbs-down reacted),
1 soft operational failure (no reply, or a reaction that failed to land), 2 hard failure
(post failed, ground truth failed). A routine not-accurate verdict is exit 0, not a failure.

## Load / unload the LaunchAgent

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.harness.product-healthcheck.plist
launchctl bootout gui/$(id -u)/com.harness.product-healthcheck
```

## Secrets

All from Keychain via `get-secret.sh`: `slack-user-token` (post + react + read),
`hubspot-private-app-token` (ground truth). No plaintext secrets touch disk. The judge runs on
subscription auth only, never an `OPENAI_API_KEY`.
