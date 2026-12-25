# Measurement evidence, version 2

The existing scheduled measurement loop now keeps unknown comparisons pending.
It does not change published pages or rewrite previous measurement lessons.

## Windows and facts

`record_baseline.py` binds a new change to its exact URL and publish date. A 7-day
baseline covers publish date minus seven days through publish date minus one;
the corresponding current window covers publish date through publish date plus
six. The 28-day comparison uses the same construction. Dates use
`America/Los_Angeles`, matching GSC. A delayed check queries those same dates,
not a new trailing period.

The narrow `scripts/measurement/fetch_gsc_measurement.py` adapter reuses the
existing protected Google credential reader and GSC service builder. It performs
only exact-page GSC queries, with date grouping, web search, and `dataState: all`.
The date grouping exposes `metadata.first_incomplete_date`; a window containing
incomplete dates remains partial. Missing rows or metric fields do not become
zero. Explicit empty rows support only scoped absence of reported measurements.
Daily positions are weighted by reported impressions; absent or zero weights
cannot establish a ranking change. These behaviors follow Google's
[Search Analytics query contract](https://developers.google.com/webmaster-tools/v1/searchanalytics/query).

Each metric stores a separate shared evidence envelope. Numeric zero is valid
when explicitly reported. A missing or invalid metric remains `null`, while other
independently verified metrics survive. Property, exact URL identity, fixed dates,
metric definition, observation timestamps, scope hash and artifact hash must match
before a delta is computed. A partial comparison may expose supported metric
deltas, but it does not receive an overall win/loss label.

A finalized historical baseline is evidence about its recorded past window,
validated at its original observation time. It is never relabeled as a current
source read. Current measurements must satisfy the shared freshness verdict when
the comparison finishes. A slow read that finishes after the read budget cannot
complete a check.

## History and pending work

The ledger remains `state/change-ledger.json`. Its existing version 1 rows and
checked flags are preserved. Unversioned baselines lack the identity and window
evidence needed for a new comparison. They are not converted into zero, repaired
automatically, or used to recertify historical wins. Previous keyword-intelligence
lesson text remains history, not fresh verification.

New rows include `measurement_schema_version: 2`. Their original `baseline`,
`baseline_errors`, and `recorded_at` remain immutable. If their initial baseline
is incomplete, a later due check may append a new observation of the exact
historical baseline dates. The new observation retains its actual later time and
never pretends it was observed at publication.

`measurement_events` records claimed starts and finishes. `measurement_latest`
is the current per-horizon view. A failed or partial check keeps its checked flag
false, with its error, current measurement and comparison preserved. Only a fully
verified comparison consumes that horizon. Existing results and all earlier
events remain available.

Short file locks protect local ledger changes; no network operation runs while
holding a lock. Claims bind the row's identity and baseline. A changed row or lost
claim cannot accept an old result. A claimed check whose process stops remains
unfinished until the five-minute lease expires, when the next scheduled run
records the interruption before another read attempt. The read budget is four
minutes per invocation, with at most 45 seconds per helper process and no automatic
GSC retries. Identical URL/window reads are reused within that invocation.

A missing, unreadable, corrupt, unsupported or ambiguous ledger means eligibility
unknown. Reading does not rename it or replace it with an empty ledger. The
baseline recorder also refuses to silently initialize missing state. A verified
no-op requires a readable ledger, valid schedule identities and zero due checks.

## Baseline backfill on the measurement host

When a publishing host lacks the required Search Console
credential, fail closed on the publish-time baseline read and record
the baseline as unavailable. Keep credentials on the authorized
measurement host. Run `scripts/measurement/backfill_baselines.py` on
that host at the start of each scheduled `check_deltas.py` invocation. For every row
whose stored baseline is not fully verified and that still has an unchecked
horizon, it reads the exact 7-day and 28-day baseline windows read-only from GSC
history and stores them as `baseline_backfill` (with `source:
gsc_history_backfill` and the real observation time). The original `baseline`,
`baseline_errors`, `recorded_at`, legacy `result_7d` and checked flags are never
changed. A newer backfill only replaces an older one when it verifies more
metrics; the replaced one moves to `baseline_backfill_history`. Legacy
unversioned rows are scored against a backfill only for their remaining,
unchecked horizons; their historical verdicts are not recertified. A window with
zero impressions has no position, so that metric stays unverified (the page
had no ranking before the refresh).

The scheduled run builds one in-process GSC service for backfill and checks;
repeated helper process startup can consume the
four-minute budget. The helper process remains the fallback.

## Scorecard format

The Slack scorecard lists every due check: WIN / LOSS / FLAT when verified,
TOO NEW when the window is incomplete or fewer than 10 impressions exist on
either side, PARTIAL or UNKNOWN otherwise, and NOT CHECKED when the read budget
ran out. It then lists every page waiting for its 7-day check and every page
waiting for its 28-day check, with due dates. An acknowledged Slack post (a
message timestamp came back, only the exact readback differs) no longer stops
the remaining chunks; an unverified post still stops further sends.
`--dry-run` returns the exact body as `report_preview`.

## Measurement, projection and delivery

The checker reports `due`, `attempted`, `verified`, `partial`, `unavailable`,
`not_due`, and `already_checked` independently. `due` is `null` when eligibility
cannot be established. Due but unavailable work is never described as nothing due.

The CLI emits a version 2 JSON summary with `measurement_status`, separate
`delivery`, per-check comparison evidence, and separately bound `current_evidence`.
Exit 0 means a verified no-op or successful verified checks and required reporting;
exit 3 preserves partial/unavailable measurement or unverified reporting.
`record_baseline.py` returns exit 0 only for a verified baseline, 3 for a durably
recorded partial/unavailable baseline, and 74 for unreadable state. Its caller may
continue a successful publish while retaining that failure explicitly.

Slack reporting still uses the existing gated channel poster. Exit zero alone,
duplicate suppression, and root-post suppression do not establish delivery. A
provider acknowledgment stays acknowledged until exact readback is available;
the summary does not promote it to verified delivery. No automatic resend follows
an ambiguous write. A persisted report fingerprint suppresses unchanged repeat
notices; changed facts or recovery may generate a new report. Delivery attempts and
observations are stored separately from measurement outcomes. Failure to persist
a report claim prevents sending.

Later runs consult outstanding report claims and observations even when no
measurement checks are due. An unresolved delivery or lesson-projection gap keeps
the run in warning status without a resend. The `reporting` summary preserves
delivery and lesson-projection status separately, so a failed lesson append cannot
erase a verified delivery, and a verified measurement cannot hide an unverified
report.

Only verified comparisons append new keyword lessons. Projection or delivery
failure cannot alter the verified measurement; it remains an explicit reporting
gap. A report claim is not an outbox, and this pilot does not add automatic report
recovery or lesson reconstruction. Existing lesson bytes are preserved on append.

`--dry-run` is now a read-only preview: no ledger updates, lesson writes or Slack
sends. It can still read GSC, so it is not an offline test command. Do not run it
to validate this implementation against production data without the appropriate
task authorization.

## Verification boundary

Use the hermetic test suite, which supplies fake GSC responses, fake transports
and temporary ledgers:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s x_System/Skills/marketing/websites/yourcompany/blog-refresh/scripts/measurement \
  -p test_measurement.py
```

No live GSC, credentials, Slack, WordPress, production ledgers or scheduled jobs
are needed for these tests. Host deployment and three observed scheduled
occurrences remain separate rollout requirements. This pilot does not certify
other callers of the general GA4/GSC helper or retroactive performance attribution.
