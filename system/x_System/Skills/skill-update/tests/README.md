# Offline correction checks

Run the contract and prose-harness unit suites from the vault:

```bash
python3 -m unittest discover -s x_System/Skills/skill-update/tests -p 'test_*.py' -v
```

The contract suite uses temporary vaults, fake reports and synthetic source records.
It verifies readiness semantics, binding, concurrency and queue safety. Fake reports
are explicitly fixtures for this checker; they do not prove model or skill behavior.
The prose harness suite similarly tests adapter mechanics and grading discrimination.

`seed-cases.json` connects real lesson 3 regressions and a historical disproved
finding to correction outcomes. It is a source catalog, not a second proposal queue
or evidence ledger. Capture a real correction only after inspecting its source.
The two lesson 3 groups use the existing isolated test fixtures:

```bash
cd x_System/Assistant/scripts
python3 -m unittest \
  test_failure_recovery.RecoveryRunnerTests.test_catchup_uncertain_delivery_reconciles_without_resending \
  test_failure_recovery.RecoveryRunnerTests.test_catchup_conclusively_unstarted_skip_runs_once_and_preserves_pin \
  test_failure_recovery.LedgerRecoveryTests.test_unknown_owner_stays_running_and_cannot_authorize_new_attempt \
  test_recovery_consumers.RunnerTimeoutProvenanceTests.test_direct_exit124_is_not_runner_watchdog_timeout \
  test_recovery_consumers.RunnerTimeoutProvenanceTests.test_backend_exit124_is_not_runner_watchdog_timeout \
  test_recovery_consumers.RunnerTimeoutProvenanceTests.test_real_watchdog_evidence_survives_alert_watchdog -v
```

These tests run fake workers against temporary state, without dispatching a real
job. A passing run confirms the already-covered implementation at the current
source hashes. It does not demonstrate a new skill improvement or later production
recurrence. The historical image case tests the no-change process only; original
pixel evidence must be checked before closing a real image-related correction.

The checker cannot authenticate a fabricated approval or report. Actual user
authority and test execution must be verified in the trusted task. Never promote
fixtures, copied statuses, efficiency scores, lint or replay output to model proof.
