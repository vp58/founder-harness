# Job completion contract

Check the current contract rollout state and installed schedules before relying on enforcement. With more than one computer, change a computer's jobs on that computer. None of them needs a login on another.

## What runs

`run-cron.sh` remains the scheduler entry point. It persists an attempt before launching a worker, supplies the attempt/run/date/mode to child tools, runs any legacy verifier once with its original arguments, then finalizes the required contract. Direct commands and agent jobs share finalization, including warning exits, failures, timeouts, interruptions and unavailable backends. Overlap skips cannot release another worker's lock or overwrite its outcome.

## Checkpoint and resume

`job_checkpoint.py` is a separate host-local step checkpoint layer for scheduled workflows. A job opts in through `checkpoint-jobs.json`, where its step source supplies the fingerprint, or through `JOB_CHECKPOINTS=1` for an ad hoc job. Model jobs receive a protocol and any valid resume state in their prompt. A successful model run archives its occurrence checkpoint; failure alerts report the saved steps. Records are stored outside the vault under `~/.local/state/harness/checkpoints/`, expire after three days, and never replace completion evidence.

Direct scripts can checkpoint one command with `job_checkpoint.py run-step <job> <step> -- <cmd...>`. It skips a step already marked done for the occurrence. Otherwise it records `started`, runs the command, records `done` only for exit 0, and propagates the command exit code.

`job-contracts.json` records the expected owner, cadence, logical occurrence, permitted worker exits, adapter, outputs, destination and rollout mode. Registry lookup is independent of `JOB_VERIFY_CMD`. Unregistered jobs execute under a shadow fallback and remain unverified. An existing legacy verifier can still reject a run, but cannot remove the registered requirements. No registered non-pilot adapter is certified yet.

`job_outcome.py` uses Python's standard library and SQLite at `~/.local/state/harness/job-outcomes.sqlite3`. The directory is 0700 and the DB is 0600. Short `BEGIN IMMEDIATE` transactions, full synchronous commits and revision/attempt checks protect concurrent results. Source I/O happens outside those transactions. No network service or cross-host state sync is added.

Only metadata is stored: occurrence/attempt IDs, timestamps, execution codes, contract/verifier versions, paths, hashes, sanitized reasons, exact delivery IDs, small extracted facts, source/account aliases, source coverage, owner identity, worker-start intent, failure/recovery metadata and durable operation budgets. Message bodies, raw queries, secrets and approval tokens are excluded. The ledger grants no approval. Existing approval gates still govern actions.

The DB is authoritative. Compatibility projections are atomically replaced after commits:

- `<job>.last-attempt.json`: latest normal attempt and its independent facts.
- `<job>.last-success.json`: only an enforced, verified completion or completion with permitted warnings.
- `<job>.last-noop.json`: reserved for a future source-verified no-op adapter. No current pilot claims no-op; an idle Task Helper still owes its status report.
- `logs/agent-runs.jsonl`: existing `ts`, `job`, `agent`, `exit_code`, `duration_ms`, `reason`, plus `worker_exit_code`, `outcome`, `candidate_outcome`, attempt identity and evidence. A worker-only success is labeled `execution_only`.

Shadow attempts have `overall: unverified` and a separately derived candidate outcome. They do not stamp success heartbeats. Existing historical heartbeats are preserved as history; migrated consumers do not use them as proof. Historical catch-up cannot update normal-run projections. Failed/skipped latest attempts cannot hide behind a prior completion.

## Pilot evidence

**Morning Pulse:** each daily normal occurrence requires a finished brief and exact Discord delivery. The check is `check-daily-brief.sh`: the page of that day is there, its header carries that date, and it passes the one brief checker, `x_System/Skills/triage/reference/validate_daily_brief.py`. A date-only artifact check remains available:

```bash
x_System/Assistant/scripts/check-daily-brief.sh 2026-09-12
```

The skill uses the sender's `--job-output brief` option after all artifact edits and section ordering. The sender commits intent before posting and stores each split part immediately after acknowledgement. The finalizer reads every exact ID back, checks destination, bot identity, timestamp, content hash and brief version. Editing the brief during verification invalidates the check. Later edits are discovered by explicit reconciliation; this adds no continuous content monitor.

**Task Helper:** `--job-output status` binds its final report and action buttons to the exact two-hour occurrence/attempt. A successful helper report does not complete the human task. Receipt checks currently certify text and buttons; they do not certify separate attached deliverables.

Receipt-enabled sends use the protected System Keychain helper only, and disable automatic retry. The legacy sender API and ordinary calls retain their existing behavior. Both full and partial sends leave metadata for source reconciliation. A new attempt cannot repeat the same occurrence's recorded delivery intent; a reviewed replacement-delivery workflow is outside this change. Missing IDs stay uncertain; the implementation deliberately does not infer them from generic recent messages. No automatic resend/recovery search was added.

## Reconcile without rerunning

### Source uncertainty and the report handoff

The pure [evidence contract](evidence_result.py) separates read status, coverage, finding, freshness and policy applicability. Null values stay unknown. An empty result proves absence only for a completely checked scope. Partial coverage can establish an exact authoritative positive fact in a domain adapter, but cannot establish absence or certify a whole report. Time fields require an explicit timezone; missing, future or stale verification cannot pass. Failed checks retain prior verified values and timestamps as history.

The two report pilots also require source evidence. Morning Pulse requires calendar and CRM coverage, with Slack, Teams and signatures independently optional under the current registry. Task Helper requires the active queue and each required task source; only a verified empty queue can waive task-source reads. Each uses a six-hour maximum age. Account aliases such as `all` or `required_accounts` mean the complete account scope defined by the owning skill, including required pages and details. A successful subset must remain partial. An adapter's `optional`, `not_required` or `not_due` field cannot weaken registry requirements.

After finalizing the exact report, use the existing attempt's context and append observations:

```bash
python3 x_System/Assistant/scripts/job_outcome.py evidence-context ATTEMPT_ID
python3 x_System/Assistant/scripts/job_outcome.py evidence ATTEMPT_ID --file /private/tmp/report-evidence.json
```

For Morning Pulse, the context binds the current final brief bytes. For Task Helper, first use the existing receipt-enabled status sender; context then binds its prepared content hashes. These commands never send or read a remote source. The worker collects evidence during its existing reads, appends it after the report is bound, and then returns through the normal finalizer. No extra worker run is needed. If interrupted before append, required evidence remains missing.

The context returns `schema_version`, `run_id`, `artifact_hash` and per-source policy including the exact occurrence-bound `scope_hash`. The input file has exactly `schema_version: 1`, that `run_id`, that `artifact_hash`, and `sources`, a list of `{key, evidence, disclosed}` records. Each evidence object uses the shared contract, matches the context's source/account/scope/artifact hashes, and contains actual observation, check and verification times. Hashes identify scope; copying a context hash does not itself establish that the source was checked. No raw source records belong in this file or ledger.

An optional gap permits `complete_with_warnings` only when its observation sets `disclosed: true` and the bound report contains a visible line with source, impact and prior verification time, for example:

```text
Source coverage: teams unavailable; impact: workplace changes may be incomplete; last verified: unknown
```

Gap states are `partial`, `unavailable`, `not_checked`, `unknown`, `stale` or `conflicted`; a timezone-qualified historical timestamp can replace `unknown`. Place the line directly in the report, outside code fences and HTML comments. The mechanical check confirms the line and bound artifact, not the adequacy of its prose. Required gaps still block full completion even with disclosure and confirmed delivery. Synthetic report cases in the pilot skills specify expected language; model behavior remains unevaluated.

SQLite schema 2 adds append-only `evidence_observations` without modifying existing attempts or receipts. Identical observations deduplicate; new observations invalidate the previous verdict and increment its revision. Old attempts, changed artifacts, wrong scopes, contradictory same-time facts, malformed stores and late concurrent verifiers cannot preserve a passing current result. Failed worker execution remains failed after successful evidence reconciliation. `summary` recomputes current freshness offline and exposes history separately. A recorded `last-success` projection is historical evidence, not current source health.

`readiness` uses only the latest attempt for each occurrence under the current contract hash. Historical source freshness is evaluated at that occurrence's verification time so three daily observations can accumulate. Later failed checks, changed output versions or newer attempts invalidate qualification until reconciled. Readiness still cannot enforce a job or certify its owner-host deployment.

Schema rollback: keep the new reader and switch the contract to shadow. A schema-1 writer correctly rejects schema 2; do not downgrade the DB, delete observations, clear receipts or restore an older writer that ignores evidence.

### Existing exact-delivery reconciliation

```bash
python3 x_System/Assistant/scripts/job_outcome.py summary
python3 x_System/Assistant/scripts/job_outcome.py reconcile morning-pulse --date 2026-09-12
python3 x_System/Assistant/scripts/job_outcome.py readiness
```

`summary` is offline and read-only. `reconcile` performs exact source reads for an existing attempt; it never runs a worker, sends a message or upgrades a failed execution to success. It returns 0 only for source-verified completion and 3 for incomplete recovery, including a live or unverified owner. Shadow candidates remain `overall: unverified`. Missing state/receipts stay unverified. Morning Pulse catch-up follows the recorded recovery disposition below. Affirmative source absence becomes delivery pending; access errors become uncertain. Neither is an instruction to resend.

Normal manual runs use the existing wrapper and the same replay guard as scheduled and catch-up invocations. Only conclusive never-started evidence permits another worker for the same occurrence. Historical Morning Pulse recovery, when admitted by that guard, uses `JOB_MODE=catch-up JOB_OCCURRENCE_DATE=YYYY-MM-DD JOB_TRIGGER=catch-up` through that wrapper. A historical date cannot use normal mode, today's date cannot suppress delivery by using historical mode, and future dates are rejected. A same-day watchdog retry keeps normal mode and its required delivery. Historical step suppression and the seven-day gap scan remain skill-level guidance; this change does not implement a historical scheduling service.

## Failure-aware recovery

[Shared policy](job_recovery.py) classifies current evidence into a cause and safe disposition. It preserves uncertainty separately from execution and completion. Unstructured quota prose from a CLI is not authoritative quota evidence. Unknown worker effects forbid backend fallback or whole-workflow replay. `worker_start` checks the latest attempt, every prior attempt and delivery intent under a transaction for all invocation triggers; a manual or scheduled attempt cannot bypass the same-occurrence replay guard.

Only the Morning Pulse and Task Helper contracts enable bounded exact-message read retries. Each operation is bound to its occurrence and exact destination/message resource. Its limit is **three total read calls**, not three retries, within one absolute **60-second deadline** persisted in SQLite. The protected `fetch_messages.py --job-verification-result` path has no internal retries and a total limit of 45 seconds, further bounded by the operation's remaining budget. Transport time and waits count. Restarting the helper, reconciling or reaching another catch-up tick cannot reset the deadline or exhausted budget. A crash consumes its durable reservation. A stale attempt/revision/token result is discarded without changing current evidence or cooldowns; its reservation stays spent.

The typed reader distinguishes a matching message, verified absence and unavailable evidence. Authentication and permission failures stop dependent reads; no alternate identity, plaintext/login keychain, popup, remote credential lookup or automatic credential repair is permitted. Retryable reads honor validated minimum delays within the same budget. Source adapters beyond this narrow delivery pilot and arbitrary workflow/context resume remain separate work.

### Catch-up and the supported checkpoint

```bash
python3 x_System/Assistant/scripts/job_outcome.py recovery morning-pulse --date 2026-09-12
python3 x_System/Assistant/scripts/job_outcome.py resume-projection ATTEMPT_ID
```

`recovery` chooses `stop`, `wait_for_owner`, `reconcile_only`, `resume_checkpoint` or `retry_unstarted`. It may record a conclusively dead owner or prepare the supported local checkpoint; it is not a read-only reporting command. Owner identity includes host, boot, PID and process start. Unknown ownership means wait. Catch-up never kills a process. No record means stop, and unknown prior worker effects or recorded delivery intent mean reconciliation rather than replay. Only existing attempts conclusively recorded as never started permit `retry_unstarted`; worker admission checks this again before execution.

The sole supported resume adapter repairs a fixed local completion JSON projection from a source-verified terminal candidate for the current normal attempt. It binds the exact ledger snapshot, input hash, contract hash and resource to a checkpoint no older than five minutes, durably claims one rewrite, and reads the local projection back. It performs no worker execution, send, source fetch or credential access. It preserves existing overall/shadow status. Catch-up invokes `resume-projection` followed by reconciliation; local repair does not mean the job completed. A stale or spent checkpoint requires new diagnosis, not an automatic retry loop.

### Recovery notifications and quota compatibility

`job_outcome.py notify-recovery JOB --date YYYY-MM-DD` is an outbound action that requires the owner's approval for the configured error channel. It durably claims a notice by occurrence, failure cause and recovery action before sending. The same incident is suppressed across attempts and restarts, including when the prior notice's delivery is failed or uncertain. Missing attempts, live workers and verified terminal candidates do not produce recovery notices. Catch-up uses this command on an incomplete exit. Notice delivery is recorded separately and never establishes job completion.

Recovery notices call the existing sender with `--no-retry`: each POST is attempted once using only protected System Keychain credentials. This option does not itself deduplicate manual calls, create job-output receipts, authorize a send or change ordinary sender interfaces. The ledger owns incident deduplication. No failed or uncertain notice is automatically replayed.

Scoped cooldown records remain shadow observations. They are not yet the global admission authority. Preserve quota JSON compatibility with any separate writers. A legacy 24-hour flag is an unverified compatibility hint with unknown actual provider reset time, not proof of a quota diagnosis or reset. Before global cutover, migrate any separate writers and verify all shared readers and writers. Verify live provider status independently.

The three vault consumers, `run-cron.sh`, `invoke-agent.sh` and triage's `agent_failover.py`, now share classification and quota compatibility handling. They preserve pinned backends, public exit/tuple interfaces and the triage keep-on-uncertainty behavior. Missing or deferred backends may be skipped before execution; once an opaque backend starts, its failure does not launch another backend. `agent-policy.toml` remains an inactive historical policy reference; this change does not introduce a TOML policy loader.

Existing caller loops remain an adapter migration boundary: `run-blog-refresh.sh`, `run-demand-page-refresh.sh` and `yourco-demand-page-runner.sh` can invoke content phases again; `phase2-intent-judge.py` and `run-shape-triage.py` also own existing retries. New ledger read retries are not enabled for those operations. Their input/effect contracts and outer retry ownership must be reviewed before extending automatic recovery. The parent runner's timeout still bounds nested processes, but this implementation does not certify every pre-existing workflow loop as replay-safe.

## Inventory and deployment

For LaunchAgent installations, distinguish plists that directly call the runner from those that invoke other scripts. Check environment verifiers and verify loaded jobs separately from installed files.

Registry owners/cadences for other jobs come from existing source contracts and consumer inventories, and are labeled `source_only`; they are not a certified deployment inventory. Dynamic wrappers `auto-marketing-research`, `auto-marketing-report` and `site-aeo-page` retain their per-run verifier arguments. Those verifiers may finalize external work and are never executed twice by this migration.

Remaining work, on the owning host:

1. Verify installed and loaded jobs, their wrappers/manual paths, exact owner, cadence, warning/no-op behavior and every required end asset. Update the registry inventory. Do not schedule the same job on a second computer unless it is a named backup.
2. Deploy this code to the existing scheduler checkout after reviewing its unrelated Git divergence. Keep pilots in shadow. Add `JOB_TRIGGER=scheduled` to the actual existing pilot scheduler invocations; default/manual and catch-up attempts do not count toward scheduled observations.
3. Observe at least three distinct successful scheduled occurrences per pilot. `readiness` counts only source-verified scheduled observations under the same contract hash; it does not grant enforcement or certify inventory. Source access failures, missing parts and content changes must stay visible.
4. Review those observations and the offline suite, then change only that job's `mode` to `enforced` after host inventory is verified. No automated promotion is implemented. Remaining jobs need explicit evidence adapters before enforcement; their exit code alone never counts.

Rollback: change a job back to shadow, retain DB/evidence and keep existing verification. New results remain unverified. Never clear receipts to force a send or restore worker-exit success stamping.

If a separate dashboard uses file or state heuristics, verify whether it consumes this contract.

## Validation

Run the isolated regression suites without invoking production workflows:

```bash
cd x_System/Assistant/scripts
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest test_job_outcome test_run_cron_outcome test_delivery_outcome test_job_recovery test_recovery_delivery_reads test_recovery_consumers test_failure_recovery test_recovery_notices test_evidence_result test_evidence_outcome test_measurement_parent
```

Validate completion, recovery, evidence, parent wrappers and any enabled pilots against the current installation. Check shell syntax and compile changed Python sources. Report only tests actually executed in the current validation run.

Tests use temporary vaults, fake workers, verifiers and transports. They cover positive completion, split/partial/uncertain delivery, stale content, warning exits, additional verifiers, missing backends, quota skips, actual versus backend-reported timeouts, signals, concurrent CAS, historical projection isolation, DST identity, durable read/repair/notice claims and missing/corrupt/locked stores. They are synthetic evidence, not three observed pilot occurrences. No production posts or credential reads are required by the tests.
