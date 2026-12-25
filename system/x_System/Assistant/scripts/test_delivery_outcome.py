#!/usr/bin/env python3
"""Sender-to-ledger-to-reader tests. No HTTP, credential reads or live files."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import job_outcome as j

VAULT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('outcome_fake_sender', VAULT / 'x_System/Scripts/notify.py')
sender = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sender)
REAL_LEDGER = j.Ledger


@unittest.skipUnless(hasattr(sender, '_send_one'), 'these need the sender of a chat pack, not the plain notifier')
class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cfg = dict(mode='enforced', owner='test', cadence_hours=2, occurrence='two_hour',
            allowed_exits=[0], adapter='task_helper', outputs=['status'],
            deliveries=[dict(output='status', destination='123')], approval='not_required', allow_noop=False)
        self.registry = self.root / 'registry.json'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        self.ledger = REAL_LEDGER(self.root / 'state', self.registry)
        self.addCleanup(self.ledger.db.close)
        self.data = self.ledger.begin('task-helper', pid=os.getpid())
        self.messages = {}
        self.calls = []
        patcher = patch.dict(os.environ, JOB_ATTEMPT_ID=self.data['attempt_id'])
        patcher.start(); self.addCleanup(patcher.stop)
        patcher = patch.object(j, 'Ledger', return_value=self.ledger)
        patcher.start(); self.addCleanup(patcher.stop)
        patcher = patch.object(sender, '_send_one', side_effect=self.send)
        self.fake = patcher.start(); self.addCleanup(patcher.stop)

    def send(self, channel, content, token, **kwargs):
        # Intent must exist before any external action.
        self.assertIsNotNone(self.ledger.receipt(self.data['attempt_id'], 'status'))
        self.assertEqual(kwargs['max_retries'], 1)
        mid = str(1000 + len(self.calls))
        result = dict(id=mid, channel_id=channel, content=content,
            author=dict(id='456', bot=True), timestamp=j.now(), components=kwargs.get('components') or [])
        self.calls.append(mid); self.messages[mid] = result
        return result

    def finish(self):
        return self.ledger.finish(self.data['attempt_id'], 0, reader=lambda dest, mid: self.messages.get(mid))

    def test_full_split_send_retains_last_return_and_verifies_all_parts(self):
        value = sender.send_message('123', 'status detail\n' * 500, 'fake', job_output='status')
        self.assertEqual(value['id'], self.calls[-1])
        self.assertGreater(len(self.calls), 1)
        result = self.finish()
        self.assertEqual(result['overall'], 'complete')
        self.assertEqual(result['deliveries']['status']['ids'], self.calls)
        rows = j.summaries(self.ledger.directory, self.registry)
        self.assertEqual(j.health_status(rows[0])[0], 'OK')
        raw = self.ledger.path.read_bytes()
        self.assertNotIn(b'status detail', raw)
        self.assertNotIn(b'fake', raw)

    def quiet_setup(self, allow=True):
        cfg = dict(self.cfg, adapter='status_output', occurrence='attempt', allow_noop=allow)
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'midday-ping': cfg})))
        self.data = self.ledger.begin('midday-ping', pid=os.getpid())
        os.environ['JOB_ATTEMPT_ID'] = self.data['attempt_id']
        return self.data['attempt_id']

    def test_quiet_run_is_a_verified_success_and_silence_alone_is_not(self):
        self.assertTrue(self.ledger.record_quiet(self.quiet_setup(), 'nothing new'))
        result = self.finish()
        self.assertEqual((result['overall'], result['checks']['status']['reason']), ('verified_noop', 'quiet_no_news'))
        self.assertNotIn('failure', result)
        self.assertEqual(j.health_status(j.summaries(self.ledger.directory, self.registry)[0])[0], 'OK')
        self.quiet_setup()                       # no post and no quiet mark: still a failure
        result = self.finish()
        self.assertEqual((result['overall'], result['checks']['status']['reason']), ('incomplete', 'status_missing'))
        self.assertEqual(self.calls, [])

    def test_quiet_never_hides_a_post_or_an_unwilling_contract(self):
        aid = self.quiet_setup()
        self.fake.side_effect = OSError('fake transport timeout')
        with self.assertRaises(OSError):
            sender.send_message('123', 'one ask', 'fake', job_output='status')
        self.ledger.record_quiet(aid, 'tried to hide it')
        self.assertNotIn(self.finish()['overall'], j.TERMINAL)
        self.assertFalse(self.ledger.record_quiet(aid, 'too late'))
        self.assertFalse(self.ledger.record_quiet(self.quiet_setup(allow=False), 'not allowed'))
        self.assertEqual(self.finish()['overall'], 'incomplete')

    def test_failed_second_part_preserves_first_and_prevents_implicit_resend(self):
        def partial(*args, **kwargs):
            if self.calls:
                raise OSError('fake transport timeout')
            return self.send(*args, **kwargs)
        self.fake.side_effect = partial
        with self.assertRaises(OSError):
            sender.send_message('123', 'status detail\n' * 500, 'fake', job_output='status')
        result = self.finish()
        self.assertEqual(result['deliveries']['status']['status'], 'partial')
        with self.assertRaises(ValueError):
            sender.send_message('123', 'status again', 'fake', job_output='status')
        self.assertEqual(len(self.calls), 1)

    def test_persistence_failure_prevents_first_post(self):
        with patch.object(self.ledger, 'prepare_delivery', side_effect=sqlite3.OperationalError('database or disk is full')):
            with self.assertRaises(sqlite3.Error):
                sender.send_message('123', 'status', 'fake', job_output='status')
        self.fake.assert_not_called()

    def test_new_attempt_cannot_replay_same_occurrence_delivery(self):
        sender.send_message('123', 'status', 'fake', job_output='status')
        self.finish()
        retry = self.ledger.begin('task-helper', pid=os.getpid())
        with self.assertRaisesRegex(ValueError, 'reconcile_before_replay'):
            self.ledger.prepare_delivery(retry['attempt_id'], 'status', '123', ['status'])
        self.assertEqual(len(self.calls), 1)

    def test_loss_after_post_is_uncertain_and_does_not_retry(self):
        with patch.object(self.ledger, 'delivery_part', side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaises(sqlite3.Error):
                sender.send_message('123', 'status', 'fake', job_output='status')
        self.assertEqual(len(self.calls), 1)
        result = self.finish()
        self.assertEqual(result['deliveries']['status']['status'], 'uncertain')
        self.assertEqual(result['overall'], 'incomplete')

    def test_button_semantics_checked_discord_assigned_ids_ignored(self):
        buttons = [{'type': 1, 'components': [{'type': 2, 'style': 3, 'custom_id': 'task:complete:TH-1234abcd', 'label': 'Complete'}]}]
        response = sender.send_message('123', 'status', 'fake', components=buttons, job_output='status')
        self.messages[response['id']]['components'][0]['id'] = 123
        self.assertEqual(self.finish()['overall'], 'complete')
        self.messages[response['id']]['components'][0]['components'][0]['label'] = 'Changed'
        result = self.ledger.finish(self.data['attempt_id'], 0, reconcile=True, reader=lambda d, m: self.messages[m])
        self.assertEqual(result['overall'], 'incomplete')

    def test_wrong_destination_blocked_before_send(self):
        with self.assertRaises(ValueError):
            sender.send_message('999', 'status', 'fake', job_output='status')
        self.fake.assert_not_called()

    def test_undeclared_brief_output_names_contract_not_artifact(self):
        # When a status job requests an undeclared output with --job-output brief,
        # report the missing registration instead of an artifact contract failure.
        with self.assertRaisesRegex(ValueError, 'delivery_outside_contract'):
            sender.send_message('123', 'status', 'fake', job_output='brief')
        self.fake.assert_not_called()

    def test_ordinary_single_send_keeps_legacy_error_response(self):
        self.fake.side_effect = None
        self.fake.return_value = {'code': 50035}
        self.assertEqual(sender.send_message('123', 'status', 'fake'), {'code': 50035})
        self.assertEqual(self.fake.call_args.kwargs['max_retries'], 3)

    def test_alert_failure_cannot_replace_worker_failure(self):
        result = self.ledger.finish(self.data['attempt_id'], 7, reader=lambda d, m: None)
        with self.ledger.transaction():
            self.ledger.event(self.data['attempt_id'], 'alert', 'failed')
        current = self.ledger.get(self.data['attempt_id'])
        self.assertEqual(current['worker_exit_code'], 7)
        self.assertEqual(current['overall'], result['overall'])


class HealthTests(unittest.TestCase):
    def test_fresh_execution_and_old_success_do_not_hide_latest_failure(self):
        row = dict(last_attempt_at=j.now(), last_verified_complete_at=j.now(), execution='failed',
                   cadence_hours=12, outcome='incomplete', candidate_outcome='incomplete')
        self.assertEqual(j.health_status(row)[0], 'ISSUE')

    def test_stale_schedule_and_missing_expected_job_visible(self):
        self.assertEqual(j.health_status(dict(last_attempt_at=None))[0], 'WARN')
        row = dict(last_attempt_at=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=25)).isoformat(),
                   cadence_hours=12, outcome='complete', candidate_outcome='complete')
        self.assertEqual(j.health_status(row)[0], 'ISSUE')

    def test_host_parity_cannot_opt_into_remote_probes(self):
        spec = importlib.util.spec_from_file_location('parity_outcome_test', Path(__file__).with_name('host-parity-check.py'))
        parity = importlib.util.module_from_spec(spec); spec.loader.exec_module(parity)
        with patch.object(parity, 'run', side_effect=AssertionError('remote must stay disabled')):
            self.assertEqual(parity.remote('anything')[0], parity.REMOTE_DISABLED_RC)
        self.assertEqual(parity.job_findings([dict(job='test', last_attempt_at=None)])[0][0], 'WARN')


if __name__ == '__main__':
    unittest.main()
