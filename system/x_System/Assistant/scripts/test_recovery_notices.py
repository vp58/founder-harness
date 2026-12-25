"""Offline recovery incident and universal worker-admission regressions."""
import json
import os
import threading
from unittest.mock import patch

import test_job_outcome as fixture
import test_run_cron_outcome as runner_fixture

j = fixture.j


class RecoveryNoticeTests(fixture.Fixture):
    def failed(self):
        attempt = self.begin()
        self.ledger.worker_start(attempt['attempt_id'], 'codex')
        self.ledger.record_failure(attempt['attempt_id'], 7)
        return self.finish(attempt, 7)

    def test_one_notice_across_restarts_even_after_delivery_failure(self):
        self.failed()
        calls = []
        send = lambda message: calls.append(message) or 'failed'
        self.assertEqual(self.ledger.notify_recovery('task-helper', sender=send)['status'], 'failed')
        reopened = j.Ledger(self.state, self.registry, require_existing=True)
        self.addCleanup(reopened.db.close)
        self.assertEqual(reopened.notify_recovery('task-helper', sender=send)['status'], 'suppressed')
        self.assertEqual(len(calls), 1)
        row = json.loads(reopened.db.execute('SELECT data FROM recovery_operations').fetchone()[0])
        self.assertEqual((row['count'], row['status']), (1, 'failed'))

    def test_simultaneous_notices_claim_one_sender(self):
        self.failed()
        gate, calls, errors = threading.Barrier(2), [], []
        def run():
            ledger = j.Ledger(self.state, self.registry)
            try:
                gate.wait(timeout=3)
                ledger.notify_recovery('task-helper', sender=lambda message: calls.append(message) or 'sent')
            except Exception as exc:
                errors.append(exc)
            finally:
                ledger.db.close()
        workers = [threading.Thread(target=run) for _ in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
        self.assertFalse(any(w.is_alive() for w in workers))
        self.assertEqual(errors, [])
        self.assertEqual(len(calls), 1)

    def test_source_gap_notice_names_the_source_not_unknown(self):
        attempt = self.finish(self.delivered(self.begin()))
        with self.ledger.transaction():
            data = self.ledger.get(attempt['attempt_id'])
            data['checks']['source:crm'] = dict(status='unavailable', reason='coverage_incomplete', warning=False)
            data['candidate_outcome'] = 'blocked'
            self.ledger.save(data)
        calls = []
        result = self.ledger.notify_recovery('task-helper', sender=lambda m: calls.append(m) or 'sent')
        self.assertEqual(result['status'], 'sent')
        self.assertIn('Output delivered and read back', calls[0])
        self.assertIn('crm coverage_incomplete', calls[0])
        self.assertNotIn('Cause: unknown', calls[0])
        self.assertEqual(self.ledger.recovery_disposition('task-helper')['reason'], 'source_coverage_gap')

    def test_sender_exception_does_not_grant_retry(self):
        self.failed()
        def send(message):
            raise RuntimeError('ambiguous acknowledgement')
        self.assertEqual(self.ledger.notify_recovery('task-helper', sender=send)['status'], 'failed')
        self.assertEqual(self.ledger.notify_recovery('task-helper', sender=send)['status'], 'suppressed')

    def test_live_and_verified_candidates_do_not_notify(self):
        attempt = self.begin()
        send = lambda message: self.fail('unexpected notification')
        self.assertEqual(self.ledger.notify_recovery('task-helper', sender=send)['status'], 'suppressed')
        self.finish(self.delivered(attempt))
        self.assertEqual(self.ledger.notify_recovery('task-helper', sender=send)['status'], 'suppressed')

    def test_notice_uses_existing_sender_without_transport_retries(self):
        self.failed()
        helper = self.root / 'x_System/Scripts/notify.py'
        helper.parent.mkdir(parents=True)
        helper.write_text('# fixture only\n')
        with patch.object(j, 'bounded', return_value=(0, 'ignored')) as call:
            result = self.ledger.notify_recovery('task-helper')
        self.assertEqual(result['status'], 'sent')
        self.assertIn('--no-retry', call.call_args.args[0])
        self.assertEqual(call.call_args.args[1], 45)

    def test_all_trigger_labels_block_replay_after_a_started_worker(self):
        self.failed()
        for trigger in ('manual', 'scheduled'):
            with self.subTest(trigger=trigger):
                attempt = self.ledger.begin('task-helper', trigger=trigger, pid=os.getpid())
                with self.assertRaises(ValueError):
                    self.ledger.worker_start(attempt['attempt_id'], 'codex')
                self.finish(attempt, 74, reason='state_unavailable')

    def test_legacy_execution_and_delivery_intent_each_block_worker_start(self):
        attempt = self.begin()
        self.finish(attempt, 7)
        newer = self.begin()
        with self.assertRaises(ValueError):
            self.ledger.worker_start(newer['attempt_id'], 'codex')
        # Isolate the receipt condition from the unknown legacy execution flag.
        with self.ledger.transaction():
            old = self.ledger.get(attempt['attempt_id'])
            old['worker_started'] = False
            self.ledger.save(old)
        self.ledger.prepare_delivery(newer['attempt_id'], 'status', '123', ['intent'])
        with self.assertRaises(ValueError):
            self.ledger.worker_start(newer['attempt_id'], 'codex')

    def test_late_read_cannot_publish_failure_or_cooldown_for_newer_evidence(self):
        attempt = self.begin()
        self.finish(attempt, 78, reason='all_agents_rate_limited')
        for change in ('revision', 'latest'):
            with self.subTest(change=change):
                claim = self.ledger.claim_read(attempt['attempt_id'], 'discord:123:' + change)
                if change == 'revision':
                    with self.ledger.transaction():
                        current = self.ledger.get(attempt['attempt_id'])
                        current['revision'] = current.get('revision', 0) + 1
                        self.ledger.save(current)
                else:
                    self.begin()
                result = dict(schema_version=1, status='unavailable', value=None,
                              failure=dict(cause='auth_unavailable', phase='read', code=401, dependency='discord'))
                self.assertFalse(self.ledger.finish_read(claim, result, .01))
                operation = json.loads(self.ledger.db.execute('SELECT data FROM recovery_operations WHERE id=?', (claim['key'],)).fetchone()[0])
                self.assertEqual(operation['status'], 'discarded')
                self.assertEqual(operation['spent'], claim['timeout'])
                self.assertNotIn('blocked', operation)
                self.assertNotIn('token', operation)
                self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM recovery_cooldowns').fetchone()[0], 0)


# Reuse fixture setup and helpers without duplicating its baseline cases.
import unittest
class WorkerReplayIntegration(unittest.TestCase):
    setUp = runner_fixture.RunnerTests.setUp
    shell = runner_fixture.RunnerTests.shell
    configure = runner_fixture.RunnerTests.configure
    run_job = runner_fixture.RunnerTests.run_job

    def test_repeated_scheduled_invocation_does_not_execute_another_worker(self):
        calls = self.root / 'worker-calls'
        self.shell(self.worker, 'echo called >> "' + str(calls) + '"\nexit 7')
        for _ in range(2):
            self.assertNotEqual(self.run_job('fixture task', {'JOB_TRIGGER': 'scheduled'}).returncode, 0)
        self.assertEqual(calls.read_text().splitlines(), ['called'])
