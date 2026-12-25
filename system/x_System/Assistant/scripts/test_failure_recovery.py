#!/usr/bin/env python3
"""Failure recovery integrations using temporary state, fake workers and reads."""

import contextlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import threading
import unittest
from unittest.mock import patch

import test_job_outcome as outcome_fixture
import test_run_cron_outcome as runner_fixture

j = outcome_fixture.j
SOURCE_READ_MESSAGE = j.read_message
SOURCE_OCCURRENCE = j.occurrence
SOURCE = Path(__file__).resolve().parent


def unavailable(cause='transient_transport', code=503, **extra):
    failure = dict(cause=cause, phase='read', code=code, dependency='discord')
    failure.update(extra)
    return dict(schema_version=1, status='unavailable', value=None, failure=failure)


class RecoveryRunnerTests(unittest.TestCase):
    # Reuse fixture setup without inheriting and rerunning its original test cases.
    shell = runner_fixture.RunnerTests.shell
    configure = runner_fixture.RunnerTests.configure
    run_job = runner_fixture.RunnerTests.run_job
    attempts = runner_fixture.RunnerTests.attempts
    records = runner_fixture.RunnerTests.records
    quota = runner_fixture.RunnerTests.quota
    valid_artifact_worker = runner_fixture.RunnerTests.valid_artifact_worker

    def setUp(self):
        runner_fixture.RunnerTests.setUp(self)
        self.calls = self.root / 'worker-calls'
        for backend in ('codex', 'claude'):
            self.shell(self.scripts / 'agents' / (backend + '.sh'),
                       'echo ' + backend + ' >> ' + shlex.quote(str(self.calls)) +
                       '\nexec ' + shlex.quote(str(self.worker)))
        shutil.copyfile(SOURCE / 'morning-pulse-catchup.sh', self.scripts / 'morning-pulse-catchup.sh')
        self.runner.chmod(0o700)

    def worker_calls(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def catchup(self, env=None):
        return subprocess.run(['/bin/bash', str(self.scripts / 'morning-pulse-catchup.sh')],
            env={**self.env, **(env or {})}, cwd=self.vault, capture_output=True, text=True, timeout=20)

    def ledger(self):
        ledger = j.Ledger(self.state, self.scripts / 'job-contracts.json')
        self.addCleanup(ledger.db.close)
        return ledger

    def test_historical_quota_and_current_stdout_do_not_cause_fallback(self):
        self.logs.mkdir(parents=True)
        (self.logs / 'morning-pulse-error.log').write_text("you've hit your usage limit\n")
        self.shell(self.worker, "echo \"you've hit your usage limit\"\necho 'current unexplained failure' >&2\nexit 7")
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(self.worker_calls(), ['codex'])
        attempt = self.attempts()[-1]
        self.assertEqual(attempt['failure']['cause'], 'unknown')
        self.assertEqual(attempt['recovery']['action'], 'reconcile_only')
        self.assertFalse((self.state / 'agent-quota.json').exists())

    def test_current_auth_error_is_not_misclassified_by_historical_rate_limit(self):
        self.logs.mkdir(parents=True)
        (self.logs / 'morning-pulse-error.log').write_text('claude usage limit reached\n')
        self.shell(self.worker, "echo 'Error: Authentication failed' >&2\nexit 1")
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.worker_calls(), ['codex'])
        attempt = self.attempts()[-1]
        self.assertEqual(attempt['failure']['cause'], 'auth_unavailable')
        self.assertTrue(attempt['failure']['classification_source'].endswith(':terminal-v1'))
        self.assertEqual(attempt['recovery']['action'], 'stop')
        self.assertFalse((self.state / 'agent-quota.json').exists())

    def test_catchup_missing_state_stops_without_initializing_ledger(self):
        result = self.catchup()
        self.assertEqual(result.returncode, 74, result.stderr)
        self.assertEqual(self.worker_calls(), [])
        self.assertFalse((self.state / 'job-outcomes.sqlite3').exists())

    def test_catchup_missing_occurrence_stops_without_dispatch(self):
        self.ledger()
        result = self.catchup()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.worker_calls(), [])
        self.assertEqual(self.attempts(), [])

    def test_catchup_live_owner_is_not_killed_or_replaced(self):
        owner = subprocess.Popen(['/bin/sleep', '30'])
        def cleanup():
            if owner.poll() is None:
                owner.terminate()
            owner.wait(timeout=5)
        self.addCleanup(cleanup)
        ledger = self.ledger()
        attempt = ledger.begin('morning-pulse', pid=owner.pid)
        ledger.worker_start(attempt['attempt_id'], 'codex')
        result = self.catchup()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIsNone(owner.poll())
        self.assertEqual(self.worker_calls(), [])
        self.assertEqual(ledger.get(attempt['attempt_id'])['execution'], 'running')
        self.assertEqual(len(self.attempts()), 1)

    def test_catchup_uncertain_delivery_reconciles_without_resending(self):
        registry = self.scripts / 'job-contracts.json'
        config = json.loads(registry.read_text())
        config['jobs']['morning-pulse']['deliveries'] = [dict(output='brief', destination='123')]
        registry.write_text(json.dumps(config))
        ledger = self.ledger()
        attempt = ledger.begin('morning-pulse', pid=os.getpid())
        ledger.worker_start(attempt['attempt_id'], 'codex')
        ledger.prepare_delivery(attempt['attempt_id'], 'brief', '123', ['uncertain send'])
        with patch.object(j, 'VAULT', self.vault):
            ledger.finish(attempt['attempt_id'], 0, reader=lambda dest, mid: None)
        result = self.catchup()
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual(self.worker_calls(), [])
        self.assertEqual(len(self.attempts()), 1)
        current = ledger.get(attempt['attempt_id'])
        self.assertEqual(current['deliveries']['brief']['status'], 'uncertain')
        self.assertNotIn(current['candidate_outcome'], j.TERMINAL)

    def test_catchup_conclusively_unstarted_skip_runs_once_and_preserves_pin(self):
        self.quota()
        first = self.run_job('fixture task')
        self.assertEqual(first.returncode, 78, first.stderr)
        self.assertEqual(self.worker_calls(), [])
        self.assertIs(self.attempts()[-1]['worker_started'], False)
        (self.state / 'agent-quota.json').unlink()
        self.valid_artifact_worker()
        result = self.catchup({'PIN_AGENT': 'codex'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.worker_calls(), ['codex'])
        again = self.catchup({'PIN_AGENT': 'codex'})
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.worker_calls(), ['codex'])
        self.assertEqual(len(self.attempts()), 2)

    def test_corrupt_state_and_malformed_quota_never_dispatch(self):
        (self.state / 'job-outcomes.sqlite3').write_bytes(b'not sqlite')
        result = self.catchup()
        self.assertEqual(result.returncode, 74, result.stderr)
        self.assertEqual(self.worker_calls(), [])
        (self.state / 'job-outcomes.sqlite3').unlink()
        (self.state / 'agent-quota.json').write_text('{broken')
        result = self.run_job('fixture task', {'PIN_AGENT': ''})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.worker_calls(), [])


class LedgerRecoveryTests(outcome_fixture.Fixture):
    def close_attempt_without_worker(self):
        attempt = self.begin()
        self.finish(attempt, code=78, reason='all_agents_rate_limited')
        return attempt

    def read_operation(self, claim):
        return json.loads(self.ledger.db.execute(
            'SELECT data FROM recovery_operations WHERE id=?', (claim['key'],)).fetchone()[0])

    def reopen(self):
        ledger = j.Ledger(self.state, self.registry, require_existing=True)
        self.addCleanup(ledger.db.close)
        return ledger

    def test_started_worker_without_receipt_never_becomes_safe_to_replay(self):
        attempt = self.begin()
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        self.finish(attempt, code=7)
        decision = self.ledger.recovery_disposition('task-helper')
        self.assertEqual(decision['action'], 'reconcile_only')
        self.assertEqual(decision['reason'], 'prior_effects_require_reconciliation')
        with self.assertRaises(ValueError):
            self.ledger.begin('task-helper', pid=os.getpid(), trigger='catch-up')

    def test_delivery_intent_rechecks_finished_attempt_after_transaction_admission(self):
        attempt = self.begin()
        competing = self.reopen()
        original_transaction = self.ledger.transaction

        @contextlib.contextmanager
        def finish_before_admission():
            # Deterministically reproduce another connection winning the write
            # reservation after prepare_delivery starts, before its BEGIN IMMEDIATE.
            competing.finish(attempt['attempt_id'], 0, reader=lambda dest, mid: None)
            with original_transaction():
                yield

        with patch.object(self.ledger, 'transaction', finish_before_admission):
            with self.assertRaises(ValueError):
                self.ledger.prepare_delivery(attempt['attempt_id'], 'status', '123', ['late send'])
        self.assertEqual(competing.get(attempt['attempt_id'])['execution'], 'exited_success')
        self.assertIsNone(self.ledger.receipt(attempt['attempt_id'], 'status'))
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM events WHERE kind='delivery_intent'").fetchone()[0], 0)

    def test_delivery_intent_rejects_superseded_running_attempt(self):
        old = self.begin()
        newer = dict(old, attempt_id='newer-fixture-attempt', run_id=old['run_id'] + '-newer')
        with self.ledger.transaction():
            # Keep the prior worker's running record to isolate the occurrence
            # fence. A running flag alone must never authorize a superseded send.
            self.ledger.db.execute('INSERT INTO attempts VALUES(?,?,?)',
                (newer['attempt_id'], newer['occurrence_id'], json.dumps(newer)))
            self.ledger.db.execute('UPDATE occurrences SET latest=? WHERE id=?',
                (newer['attempt_id'], newer['occurrence_id']))
        with self.assertRaises(ValueError):
            self.ledger.prepare_delivery(old['attempt_id'], 'status', '123', ['stale send'])
        self.assertIsNone(self.ledger.receipt(old['attempt_id'], 'status'))
        self.ledger.prepare_delivery(newer['attempt_id'], 'status', '123', ['current send'])
        self.assertIsNotNone(self.ledger.receipt(newer['attempt_id'], 'status'))
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM receipts').fetchone()[0], 1)

    def test_dead_owner_reconciles_evidence_without_signal_or_success_promotion(self):
        attempt = self.begin()
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        self.delivered(attempt)
        with patch.object(j.recovery, 'owner_status', return_value='dead'), \
                patch.object(j.os, 'kill', side_effect=AssertionError('recovery must not signal')):
            result = self.ledger.reconcile('task-helper', reader=lambda dest, mid: self.messages[mid])
        current = self.ledger.get(attempt['attempt_id'])
        self.assertEqual(current['execution'], 'interrupted')
        self.assertEqual(current['worker_exit_code'], 143)
        self.assertEqual(current['deliveries']['status']['status'], 'confirmed')
        self.assertFalse(result['recovery_complete'])

    def test_unknown_owner_stays_running_and_cannot_authorize_new_attempt(self):
        attempt = self.begin()
        with patch.object(j.recovery, 'owner_status', return_value='unknown'):
            self.assertEqual(self.ledger.recovery_disposition('task-helper')['action'], 'wait_for_owner')
            with self.assertRaises(ValueError):
                self.ledger.begin('task-helper', pid=os.getpid(), trigger='catch-up')
        self.assertEqual(self.ledger.get(attempt['attempt_id'])['execution'], 'running')

    def concurrent(self, action):
        gate = threading.Barrier(2, timeout=5)
        results, errors = [], []
        def run():
            ledger = None
            try:
                ledger = j.Ledger(self.state, self.registry)
                gate.wait()
                results.append(action(ledger))
            except Exception as exc:
                errors.append(exc)
            finally:
                if ledger:
                    ledger.db.close()
        threads = [threading.Thread(target=run, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertFalse(any(thread.is_alive() for thread in threads), 'claim deadlock')
        return results, errors

    def test_two_catchup_claims_admit_only_one_worker_attempt(self):
        self.close_attempt_without_worker()
        results, errors = self.concurrent(lambda ledger: ledger.begin('task-helper', pid=os.getpid(), trigger='catch-up'))
        self.assertEqual(len(results), 1)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ValueError)
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM attempts').fetchone()[0], 2)

    def test_two_verifiers_cannot_claim_same_exact_read(self):
        attempt = self.begin()
        results, errors = self.concurrent(lambda ledger: ledger.claim_read(attempt['attempt_id'], 'discord:123:456'))
        self.assertEqual(errors, [])
        self.assertEqual(sorted(result['allowed'] for result in results), [False, True])
        self.assertEqual(next(result for result in results if not result['allowed'])['reason'], 'read_in_progress')

    def test_crashed_read_reservations_survive_restart_and_exhaust_total_budget(self):
        attempt = self.begin()
        first = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=45)
        self.assertTrue(first['allowed'])
        reopened = self.reopen()
        with patch.object(j.recovery, 'owner_status', return_value='dead'):
            second = reopened.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=45)
            third = reopened.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=45)
        self.assertTrue(second['allowed'])
        self.assertLessEqual(second['timeout'], 15)
        self.assertEqual(second['count'], 2)
        self.assertEqual(third['reason'], 'read_budget_exhausted')
        self.assertFalse(self.ledger.finish_read(first, unavailable(), 0.01), 'late crashed owner cannot overwrite newer claim')

    def test_finished_read_attempt_counts_persist_across_reopen(self):
        attempt = self.begin()
        ledger = self.ledger
        with patch.object(j.recovery, 'retry_delay', return_value=0):
            for expected in (1, 2, 3):
                claim = ledger.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=1)
                self.assertTrue(claim['allowed'])
                self.assertEqual(claim['count'], expected)
                ledger.finish_read(claim, unavailable(), 0.001)
                ledger = self.reopen()
        self.assertEqual(ledger.claim_read(attempt['attempt_id'], 'discord:123:456')['reason'], 'read_budget_exhausted')

    def test_expired_recovery_deadline_is_not_reset_by_restart(self):
        attempt = self.begin()
        claim = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=1)
        self.ledger.finish_read(claim, dict(status='ok', value={}, failure=None), 0.01)
        operation = self.read_operation(claim)
        with patch.object(j.time, 'time', return_value=operation['deadline'] + 1):
            result = self.reopen().claim_read(attempt['attempt_id'], 'discord:123:456')
        self.assertEqual(result['reason'], 'read_budget_exhausted')

    def test_retry_after_deferral_and_auth_stop_survive_restart(self):
        attempt = self.begin()
        throttled = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:456')
        self.ledger.finish_read(throttled, unavailable('throttled', 429, retry_after_seconds=3600), 0.01)
        self.assertEqual(self.reopen().claim_read(attempt['attempt_id'], 'discord:123:456')['reason'], 'dependency_deferred')
        denied = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:789')
        self.ledger.finish_read(denied, unavailable('auth_unavailable', 401), 0.01)
        self.assertEqual(self.reopen().claim_read(attempt['attempt_id'], 'discord:123:789')['reason'], 'auth_unavailable')

    def test_nonfinite_or_invalid_read_budgets_never_create_claim(self):
        attempt = self.begin()
        for timeout in (float('nan'), float('inf'), 0, -1, True):
            with self.subTest(timeout=timeout):
                try:
                    result = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:456', timeout=timeout)
                except (ValueError, TypeError):
                    continue
                self.assertFalse(result['allowed'])
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM recovery_operations').fetchone()[0], 0)

    def test_future_database_and_contract_schema_fail_closed(self):
        self.ledger.db.execute('PRAGMA user_version=999')
        with self.assertRaises(ValueError):
            self.reopen()
        self.ledger.db.execute('PRAGMA user_version=1')
        config = json.loads(self.registry.read_text())
        config['schema_version'] = 999
        self.registry.write_text(json.dumps(config))
        with self.assertRaises(ValueError):
            self.begin()
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM attempts').fetchone()[0], 0)

    def test_source_failure_is_preserved_without_becoming_delivery_failure(self):
        attempt = self.delivered(self.begin())
        failure = unavailable('throttled', 429, retry_after_seconds=5)
        result = self.ledger.finish(attempt['attempt_id'], 0, reader=lambda dest, mid: failure)
        self.assertEqual(result['deliveries']['status']['status'], 'uncertain')
        self.assertEqual(result['source_failure'], failure['failure'])
        self.assertEqual(result['recovery']['action'], 'reconcile_only')
        self.assertEqual(result['execution'], 'exited_success')
        self.assertNotIn(result['candidate_outcome'], j.TERMINAL)

    def test_successful_reconciliation_resolves_stale_source_recovery(self):
        attempt = self.begin()
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        self.delivered(attempt)
        self.ledger.finish(attempt['attempt_id'], 0, reader=lambda dest, mid: unavailable('auth_unavailable', 401))
        result = self.ledger.reconcile('task-helper', reader=lambda dest, mid: self.messages[mid])
        self.assertTrue(result['recovery_complete'])
        current = self.ledger.get(attempt['attempt_id'])
        self.assertFalse(current.get('source_failure'))
        self.assertNotEqual(current.get('recovery', {}).get('action'), 'reconcile_only')

    def test_malformed_typed_results_never_escape_as_usable_read_evidence(self):
        invalid = [dict(schema_version=1, status='unavailable', failure=None, value=None),
                   dict(schema_version=1, status='ok', failure=None, value={'absent': True}),
                   dict(schema_version=1, status='absent', failure=None, value={'unexpected': True}),
                   dict(schema_version=1, status='unavailable', value=None,
                        failure=dict(cause='unknown', phase='read', dependency='discord')),
                   unavailable(retry_after_seconds=float('nan')),
                   dict(schema_version=2, status='absent', failure=None, value=None)]
        for payload in invalid:
            with self.subTest(payload=payload), patch.object(j, 'bounded', return_value=(0, json.dumps(payload))):
                result = SOURCE_READ_MESSAGE('123', '456')
                self.assertEqual(result['status'], 'unavailable')
                self.assertIsInstance(result['failure'], dict)
                self.assertIn(result['failure']['cause'], j.recovery.CAUSES)

    def test_partial_sender_failure_cannot_resend_after_reconciliation(self):
        spec = importlib.util.spec_from_file_location('recovery_partial_sender',
            SOURCE.parents[2] / 'x_System/Scripts/notify.py')
        sender = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sender)
        if not hasattr(sender, '_send_one'):
            self.skipTest('this needs the sender of a chat pack, not the plain notifier')
        attempt = self.begin()
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        calls = []
        def post(channel, content, token, **kwargs):
            calls.append(content)
            self.assertEqual(kwargs['max_retries'], 1)
            if len(calls) > 1:
                raise OSError('fixture transport unavailable')
            value = dict(id='1000', channel_id=channel, content=content, author=dict(id='456', bot=True), timestamp=j.now())
            self.messages['1000'] = value
            return value
        with patch.dict('sys.modules', {'job_outcome': j}), patch.object(j, 'Ledger', return_value=self.ledger), \
                patch.dict(os.environ, JOB_ATTEMPT_ID=attempt['attempt_id']), patch.object(sender, '_send_one', side_effect=post):
            with self.assertRaises(OSError):
                sender.send_message('123', 'fixture content\n' * 300, 'fake', job_output='status')
            self.finish(attempt)
            result = self.ledger.reconcile('task-helper', reader=lambda dest, mid: self.messages[mid])
            self.assertEqual(result['deliveries']['status']['status'], 'partial')
            with self.assertRaises(ValueError):
                sender.send_message('123', 'fixture retry', 'fake', job_output='status')
        self.assertEqual(len(calls), 2)

    def completed_projection(self):
        self.projection_day = getattr(self, 'projection_day', 11) + 1
        attempt = self.projection_begin('2026-09-' + str(self.projection_day))
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        self.delivered(attempt)
        self.finish(attempt)
        return self.ledger.get(attempt['attempt_id'])

    def projection_begin(self, day):
        # Advance the fixture scheduler clock, keeping real normal-mode date validation.
        instant = j.dt.datetime.fromisoformat(day + 'T12:00:00+00:00')
        def occurrence(job, cfg, date=None, mode='normal'):
            return SOURCE_OCCURRENCE(job, cfg, date, mode, instant=instant)
        with patch.object(j, 'occurrence', side_effect=occurrence):
            return self.ledger.begin('task-helper', date=day, pid=os.getpid())

    def projection_view(self):
        return self.state / 'task-helper.last-attempt.json'

    def test_missing_and_corrupt_projection_rebuild_exact_committed_snapshot(self):
        for damage in ('missing', 'corrupt'):
            with self.subTest(damage=damage):
                data = self.completed_projection()
                path = self.projection_view()
                if damage == 'missing':
                    path.unlink()
                else:
                    path.write_text('{broken compatibility view')
                self.assertTrue(self.ledger.projection_needs_repair(data))
                checkpoint = self.ledger.prepare_projection_repair(data['attempt_id'])
                self.assertEqual(checkpoint['resource_id'], path.name)
                self.assertEqual(checkpoint['contract_hash'], data['contract_sha256'])
                with patch.object(j, 'bounded', side_effect=AssertionError('repair cannot invoke a worker or source reader')):
                    result = self.ledger.resume_projection(data['attempt_id'])
                self.assertTrue(result['repair_complete'])
                self.assertEqual(json.loads(path.read_text()), data)
                self.assertEqual(self.ledger.get(data['attempt_id']), data)
                self.assertFalse(self.ledger.projection_needs_repair(data))

    def test_older_occurrence_or_attempt_cannot_overwrite_newer_projection(self):
        for same_occurrence in (False, True):
            with self.subTest(same_occurrence=same_occurrence):
                old = self.completed_projection()
                self.projection_view().write_text('{broken')
                self.assertIsNotNone(self.ledger.prepare_projection_repair(old['attempt_id']))
                if same_occurrence:
                    newer = self.projection_begin(old['occurrence_date'])
                    self.finish(newer, code=7)
                else:
                    newer = self.completed_projection()
                expected = self.projection_view().read_bytes()
                self.assertFalse(self.ledger.projection_needs_repair(old))
                self.assertIsNone(self.ledger.prepare_projection_repair(old['attempt_id']))
                with self.assertRaises(ValueError):
                    self.ledger.resume_projection(old['attempt_id'])
                self.assertEqual(self.projection_view().read_bytes(), expected)
                self.assertEqual(json.loads(expected)['attempt_id'], newer['attempt_id'])

    def test_projection_checkpoint_snapshot_resource_contract_and_ttl_are_bound(self):
        for changed in ('snapshot', 'input_hash', 'resource_id', 'contract_hash', 'expired', 'future'):
            with self.subTest(changed=changed):
                data = self.completed_projection()
                self.projection_view().write_text('{broken')
                checkpoint = self.ledger.prepare_projection_repair(data['attempt_id'])
                key = checkpoint['operation_id']
                operation = json.loads(self.ledger.db.execute('SELECT data FROM recovery_operations WHERE id=?', (key,)).fetchone()[0])
                with self.ledger.transaction():
                    if changed == 'snapshot':
                        revised = dict(data, duration_ms=data['duration_ms'] + 1)
                        self.ledger.save(revised)
                    elif changed == 'expired':
                        operation['prepared_at'] -= 301
                    elif changed == 'future':
                        operation['prepared_at'] += 60
                    else:
                        operation['checkpoint'][changed] = 'another_resource_or_snapshot'
                    self.ledger.db.execute('UPDATE recovery_operations SET data=? WHERE id=?', (json.dumps(operation), key))
                with patch.object(self.ledger, 'export', side_effect=AssertionError('invalid checkpoint cannot write')):
                    with self.assertRaises(ValueError):
                        self.ledger.resume_projection(data['attempt_id'])
                self.assertEqual(self.projection_view().read_text(), '{broken')

    def test_failed_projection_rewrite_spends_claim_across_restart(self):
        data = self.completed_projection()
        self.projection_view().unlink()
        self.ledger.prepare_projection_repair(data['attempt_id'])
        with patch.object(self.ledger, 'export', side_effect=OSError('fixture disk unavailable')) as writer:
            with self.assertRaises(OSError):
                self.ledger.resume_projection(data['attempt_id'])
        self.assertEqual(writer.call_count, 1)
        reopened = self.reopen()
        self.assertIsNone(reopened.prepare_projection_repair(data['attempt_id']))
        with patch.object(reopened, 'export', side_effect=AssertionError('spent repair cannot write')):
            with self.assertRaises(ValueError):
                reopened.resume_projection(data['attempt_id'])
        self.assertFalse(self.projection_view().exists())

    def test_concurrent_projection_resume_rewrites_only_once(self):
        data = self.completed_projection()
        self.projection_view().unlink()
        self.ledger.prepare_projection_repair(data['attempt_id'])
        exports = []
        original_export = j.Ledger.export
        def counted_export(ledger, value):
            exports.append(value['attempt_id'])
            return original_export(ledger, value)
        with patch.object(j.Ledger, 'export', counted_export):
            results, errors = self.concurrent(lambda ledger: ledger.resume_projection(data['attempt_id']))
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]['repair_complete'])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ValueError)
        self.assertEqual(exports, [data['attempt_id']])
        self.assertEqual(json.loads(self.projection_view().read_text()), data)

    def test_partial_and_unverified_candidates_cannot_create_projection_checkpoint(self):
        partial = self.projection_begin('2026-09-12')
        self.delivered(partial, parts=('landed', 'uncertain'), record_count=1)
        self.finish(partial)
        current = self.ledger.get(partial['attempt_id'])
        self.assertEqual(current['deliveries']['status']['status'], 'partial')
        self.projection_view().unlink()
        self.assertIsNone(self.ledger.prepare_projection_repair(partial['attempt_id']))
        self.cfg.update(mode='shadow', adapter='unverified')
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        unverified = self.projection_begin('2026-09-13')
        self.finish(unverified)
        current = self.ledger.get(unverified['attempt_id'])
        self.assertEqual(current['overall'], 'unverified')
        self.assertNotIn(current['candidate_outcome'], j.TERMINAL)
        self.projection_view().unlink()
        self.assertIsNone(self.ledger.prepare_projection_repair(unverified['attempt_id']))
        self.assertEqual(self.ledger.db.execute("SELECT count(*) FROM recovery_operations WHERE json_extract(data, '$.kind')='projection'").fetchone()[0], 0)

    def test_projection_repair_preserves_shadow_and_never_stamps_success(self):
        self.cfg['mode'] = 'shadow'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        data = self.completed_projection()
        self.assertEqual(data['candidate_outcome'], 'complete')
        self.assertEqual(data['overall'], 'unverified')
        self.projection_view().unlink()
        self.ledger.prepare_projection_repair(data['attempt_id'])
        result = self.ledger.resume_projection(data['attempt_id'])
        self.assertEqual(result['outcome'], 'unverified')
        self.assertEqual(json.loads(self.projection_view().read_text()), data)
        self.assertFalse((self.state / 'task-helper.last-success.json').exists())


if __name__ == '__main__':
    unittest.main()
