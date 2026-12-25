#!/usr/bin/env python3
"""Offline outcome contract tests. All state and source artifacts are temporary."""
import copy
import datetime as dt
import errno
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('job_outcome_test_target', Path(__file__).with_name('job_outcome.py'))
j = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(j)


class DiscordContentTests(unittest.TestCase):
    def test_accepts_discord_trimmed_leading_newline(self):
        expected = '\n# Approval packet\n'
        observed = '# Approval packet'
        self.assertTrue(j.discord_content_matches(observed, j.digest(expected)))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / 'state'
        self.registry = self.root / 'registry.json'
        self.cfg = dict(mode='enforced', owner='test', cadence_hours=2,
                        occurrence='daily', allowed_exits=[0, 3], adapter='task_helper',
                        outputs=['status'], deliveries=[dict(output='status', destination='123')],
                        approval='not_required', allow_noop=False, inventory='verified')
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        self.ledger = j.Ledger(self.state, self.registry)
        self.addCleanup(self.ledger.db.close)
        self.addCleanup(patch.stopall)
        patch.object(j, 'VAULT', self.root).start()
        patch.object(j, 'read_message', side_effect=AssertionError('network forbidden')).start()
        self.messages = {}

    def begin(self):
        return self.ledger.begin('task-helper', pid=os.getpid())

    def delivered(self, data, parts=('first',), record_count=None):
        aid = data['attempt_id']
        self.ledger.prepare_delivery(aid, 'status', '123', list(parts))
        for index, content in enumerate(parts):
            mid = str(1000 + index)
            msg = dict(id=mid, channel_id='123', content=content,
                       author=dict(id='456', bot=True), timestamp=j.now())
            self.messages[mid] = msg
            if record_count is None or index < record_count:
                self.ledger.delivery_part(aid, 'status', index, msg)
        return data

    def finish(self, data, code=0, **kwargs):
        return self.ledger.finish(data['attempt_id'], code,
                                  reader=lambda dest, mid: self.messages.get(mid), **kwargs)


class BriefTests(Fixture):
    DAY = '2026-09-12'

    def brief(self, date=DAY, body=None):
        self.path = self.root / f'Inbox/Daily Briefs/Daily Brief {self.DAY}.md'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f'---\ndate: {date}\ntags: [Daily-Brief]\n---\n\n# Daily Brief {self.DAY}\n\n' + (body or
            '## Today\n**Today:** book the pallets, because the shop runs out on Thursday\n\n'
            '## Needs you\n- Say yes to Monday. [the thread](https://mail.example.com/1)\n'))

    def facts(self):
        return j.brief_facts(self.root, self.DAY, 'morning-pulse-2026-09-12-abcd', 'normal')

    def test_complete_brief(self):
        self.brief()
        facts = self.facts()
        self.assertEqual((facts['status'], facts['reason']), ('passed', 'brief_verified'))
        self.assertEqual(facts['sha256'], j.digest(self.path.read_bytes()))

    def test_missing_brief_fails(self):
        self.assertEqual((self.facts()['status'], self.facts()['reason']), ('failed', 'brief_missing'))

    def test_wrong_date(self):
        self.brief(date='2026-09-11')
        self.assertEqual(self.facts()['reason'], 'brief_date')

    def test_body_metadata_cannot_replace_frontmatter(self):
        self.brief(date='2026-09-11')
        self.path.write_text(self.path.read_text() + '\ndate: 2026-09-12\n')
        self.assertEqual(self.facts()['reason'], 'brief_date')
        self.path.write_text(self.path.read_text().split('---\n', 2)[2])
        self.assertEqual(self.facts()['reason'], 'frontmatter_missing')

    def test_duplicate_frontmatter_rejected(self):
        self.brief()
        self.path.write_text(self.path.read_text().replace('date: 2026-09-12', 'date: 2026-09-12\ndate: 2026-09-12'))
        self.assertEqual(self.facts()['reason'], 'frontmatter_duplicate')

    def test_every_finding_of_the_brief_checker_fails_the_run(self):
        good = '## Today\n**Today:** book the pallets, because the shop runs out on Thursday\n'
        for body in ('## Good to know\n- Nothing\n',                          # no main result
                     good.replace(', because the shop runs out on Thursday', ''),  # no reason
                     good + '## Today\nAgain\n',                               # a section twice
                     good + '## Needs you\n- Sign the lease\n',                # no link to the source
                     good + '**When:** <time>\n'):                             # a gap nobody filled
            with self.subTest(body=body):
                self.brief(body=body)
                facts = self.facts()
                self.assertEqual((facts['status'], facts['reason']), ('failed', 'brief_has_problems'))
                self.assertTrue(facts['problems'])

    def test_no_checker_is_never_a_pass(self):
        self.brief()
        with patch.object(j, 'BRIEF_CHECKER', self.root / 'gone.py'):
            self.assertEqual((self.facts()['status'], self.facts()['reason']), ('unavailable', 'brief_checker_missing'))


class OutcomeTests(Fixture):
    def test_reconcile_keeps_confirmed_delivery_when_read_budget_is_spent(self):
        # When catch-up reconciliation runs after the durable 60s read window,
        # preserve confirmed delivery instead of downgrading it to budget_exhausted.
        self.cfg['adapter'] = 'status_output'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        data = self.delivered(self.begin())
        first = self.finish(data)
        self.assertEqual(first['deliveries']['status']['status'], 'confirmed')
        spent = dict(schema_version=1, status='unavailable', value=None, failure=dict(
            cause='budget_exhausted', phase='read', code=74, dependency='discord', reason='read_budget_exhausted'))
        again = self.ledger.finish(data['attempt_id'], 0, reader=lambda dest, mid: spent, reconcile=True)
        self.assertEqual(again['deliveries']['status']['status'], 'confirmed')
        self.assertEqual(again['deliveries']['status']['reason'], 'confirmed_earlier_read_budget_spent')
        self.assertNotIn('source_failure', again)
        absent = self.ledger.finish(data['attempt_id'], 0, reconcile=True,
            reader=lambda dest, mid: dict(schema_version=1, status='absent', value=None, failure=None))
        self.assertEqual(absent['deliveries']['status']['status'], 'pending')

    def test_spent_budget_without_prior_confirmation_stays_uncertain(self):
        self.cfg['adapter'] = 'status_output'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        data = self.delivered(self.begin())
        spent = dict(schema_version=1, status='unavailable', value=None, failure=dict(
            cause='budget_exhausted', phase='read', code=74, dependency='discord', reason='read_budget_exhausted'))
        result = self.ledger.finish(data['attempt_id'], 0, reader=lambda dest, mid: spent)
        self.assertEqual(result['deliveries']['status']['status'], 'uncertain')
        self.assertEqual(result['source_failure']['cause'], 'budget_exhausted')

    def test_status_output_adapter_verifies_delivery_receipt(self):
        self.cfg['adapter'] = 'status_output'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        result = self.finish(self.delivered(self.begin()))
        self.assertEqual(result['checks']['status']['status'], 'passed')
        self.assertEqual(result['deliveries']['status']['status'], 'confirmed')
        self.assertEqual(result['candidate_outcome'], 'complete')

    def test_finish_rejected_commit_never_returns_prospective_completion(self):
        data = self.delivered(self.begin())
        with patch.object(self.ledger, 'commit', return_value=False):
            result = self.finish(data)
        self.assertNotIn(result['overall'], j.COMPLETE)
        self.assertEqual(self.ledger.get(data['attempt_id'])['overall'], 'running')

    def test_concurrent_independent_finalizers_commit_only_one_revision(self):
        data = self.delivered(self.begin())
        gate = threading.Barrier(2, timeout=5)
        results, errors = [], []
        # Each thread opens its own connection. Both must read the same revision
        # before either commits, reproducing overlapping source verification.
        def finalize():
            ledger = None
            try:
                ledger = j.Ledger(self.state, self.registry)
                candidate = ledger.get(data['attempt_id'])
                candidate.update(expected_revision=0, candidate_outcome='incomplete',
                                 overall='incomplete', execution='failed', finished_at=j.now())
                gate.wait()
                results.append(ledger.commit(data['attempt_id'], candidate))
            except Exception as exc:
                errors.append(exc)
            finally:
                if ledger:
                    ledger.db.close()
        threads = [threading.Thread(target=finalize, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertFalse(any(thread.is_alive() for thread in threads), 'finalizer deadlock')
        self.assertEqual(errors, [])
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.ledger.get(data['attempt_id'])['revision'], 1)

    def test_approval_and_noop_matrix(self):
        checks = {'status': {'status': 'passed'}}
        deliveries = {'status': {'status': 'confirmed'}}
        for approval, expected in [('not_required', 'complete'), ('awaiting', 'awaiting_approval'),
                                   ('denied', 'blocked'), ('expired', 'blocked'), ('unavailable', 'blocked')]:
            self.assertEqual(j.derive(self.cfg, 'exited_success', checks, deliveries, approval), expected)
        self.assertEqual(j.derive(self.cfg, 'exited_success', checks, deliveries, 'not_required', True), 'blocked')
        self.assertEqual(j.derive(dict(self.cfg, allow_noop=True), 'exited_success', checks, deliveries, 'not_required', True), 'verified_noop')

    def test_warning_and_unavailable_checks(self):
        self.assertEqual(j.derive(self.cfg, 'exited_warning', {'x': {'status': 'passed'}}, {}, 'not_required'), 'complete_with_warnings')
        self.assertEqual(j.derive(self.cfg, 'exited_success', {'x': {'status': 'unavailable'}}, {}, 'not_required'), 'blocked')

    def test_exit_classification(self):
        # Independent cases use independent logical occurrences. Replaying the
        # same occurrence is separately tested as a blocked delivery.
        self.cfg['occurrence'] = 'attempt'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        for code, outcome in [(0, 'complete'), (3, 'complete_with_warnings'), (1, 'incomplete'), (124, 'blocked'), (143, 'blocked')]:
            with self.subTest(code=code):
                data = self.delivered(self.begin())
                self.assertEqual(self.finish(data, code, reason='timeout' if code == 124 else 'worker_exit')['overall'], outcome)

    def test_success_projection_and_duplicate_finish(self):
        data = self.delivered(self.begin())
        result = self.finish(data)
        self.assertEqual(result['overall'], 'complete')
        self.assertEqual(self.finish(data, 1)['revision'], result['revision'])
        self.assertEqual(json.loads((self.state / 'task-helper.last-success.json').read_text())['attempt_id'], data['attempt_id'])

    def test_partial_does_not_replace_success(self):
        good = self.delivered(self.begin())
        self.finish(good)
        bad = self.begin()
        self.assertEqual(self.finish(bad)['overall'], 'incomplete')
        self.assertEqual(json.loads((self.state / 'task-helper.last-success.json').read_text())['attempt_id'], good['attempt_id'])

    def test_active_owner_rejected_and_dead_owner_recovered(self):
        # The process table is replaced, so this also runs where `ps` is not allowed.
        import job_recovery as recovery
        patch.object(recovery, '_local_context', return_value=('host', 'boot-1')).start()
        look = patch.object(recovery, '_lookup_process',
                            return_value=('live', 'Sat Sep 12 12:00:00 2026')).start()
        old = self.begin()
        with self.assertRaisesRegex(ValueError, 'active_attempt'):
            self.begin()
        look.return_value = ('dead', None)
        new = self.begin()
        self.assertEqual(self.ledger.get(old['attempt_id'])['execution'], 'interrupted')
        self.assertNotEqual(new['attempt_id'], old['attempt_id'])

    def test_stale_attempt_commit_cannot_replace_newer(self):
        old = self.delivered(self.begin())
        old = self.finish(old)
        new = self.begin()
        old['candidate_outcome'] = 'complete'
        self.assertFalse(self.ledger.commit(old['attempt_id'], old))
        row = self.ledger.db.execute('SELECT latest FROM occurrences').fetchone()
        self.assertEqual(row[0], new['attempt_id'])

    def test_stale_verifier_revision_rejected(self):
        data = self.delivered(self.begin())
        finished = self.finish(data)
        stale = copy.deepcopy(finished)
        stale['expected_revision'] = 0
        self.assertFalse(self.ledger.commit(data['attempt_id'], stale))

    def test_read_only_reconciliation_can_confirm_missing_source(self):
        data = self.delivered(self.begin())
        messages = copy.deepcopy(self.messages)
        self.messages.clear()
        self.assertEqual(self.finish(data)['deliveries']['status']['reason'], 'source_unavailable')
        self.messages = messages
        self.assertEqual(self.finish(data, reconcile=True)['overall'], 'complete')

    def test_shadow_never_stamps_success(self):
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': dict(self.cfg, mode='shadow')})))
        data = self.delivered(self.begin())
        result = self.finish(data)
        self.assertEqual(result['candidate_outcome'], 'complete')
        self.assertEqual(result['overall'], 'unverified')
        self.assertFalse((self.state / 'task-helper.last-success.json').exists())


class DeliveryTests(Fixture):
    def test_negative_part_index_rejected(self):
        data = self.begin()
        self.ledger.prepare_delivery(data['attempt_id'], 'status', '123', ['one', 'two'])
        response = dict(id='1', channel_id='123', content='two', author=dict(id='456', bot=True))
        with self.assertRaisesRegex(ValueError, 'delivery_part_invalid'):
            self.ledger.delivery_part(data['attempt_id'], 'status', -1, response)
        self.assertTrue(all(part['id'] is None for part in self.ledger.receipt(data['attempt_id'], 'status')['parts']))

    def test_split_partial_and_missing_receipt(self):
        data = self.delivered(self.begin(), ('one', 'two'), record_count=1)
        self.assertEqual(self.finish(data)['deliveries']['status']['status'], 'partial')
        data = self.begin()
        self.assertEqual(self.finish(data)['deliveries']['status']['reason'], 'receipt_missing')

    def test_wrong_destination_content_author_or_old_message(self):
        # Independent cases use independent logical occurrences. Replaying the
        # same occurrence is separately tested as a blocked delivery.
        self.cfg['occurrence'] = 'attempt'
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        for change, reason in [(dict(channel_id='999'), 'message_mismatch'),
                               (dict(content='edited'), 'message_mismatch'),
                               (dict(author=dict(id='other', bot=True)), 'message_mismatch'),
                               (dict(timestamp='2000-01-01T00:00:00+00:00'), 'message_predates_attempt')]:
            with self.subTest(change=change):
                data = self.delivered(self.begin())
                self.messages['1000'].update(change)
                result = self.finish(data)
                self.assertEqual(result['deliveries']['status']['reason'], reason)
                self.assertNotIn(result['overall'], j.COMPLETE)

    def test_response_mismatch_and_duplicate_part_rejected(self):
        data = self.begin()
        self.ledger.prepare_delivery(data['attempt_id'], 'status', '123', ['one'])
        msg = dict(id='1', channel_id='999', content='one', author=dict(id='456', bot=True))
        with self.assertRaisesRegex(ValueError, 'send_response_mismatch'):
            self.ledger.delivery_part(data['attempt_id'], 'status', 0, msg)
        msg['channel_id'] = '123'
        self.ledger.delivery_part(data['attempt_id'], 'status', 0, msg)
        with self.assertRaisesRegex(ValueError, 'delivery_part_invalid'):
            self.ledger.delivery_part(data['attempt_id'], 'status', 0, msg)

    def test_source_reads_outside_transaction(self):
        data = self.delivered(self.begin())
        def reader(dest, mid):
            self.assertFalse(self.ledger.db.in_transaction)
            return self.messages[mid]
        self.assertEqual(self.ledger.finish(data['attempt_id'], 0, reader=reader)['overall'], 'complete')

    def test_receipt_from_old_run_rejected(self):
        data = self.delivered(self.begin())
        receipt = self.ledger.receipt(data['attempt_id'], 'status')
        receipt['run_id'] = 'another-run'
        result = j.verify_delivery(data, self.cfg['deliveries'][0], receipt, {}, lambda *a: None)
        self.assertEqual(result['reason'], 'receipt_identity_mismatch')


class SummaryAndStorageTests(Fixture):
    def test_quota_and_missing_backend_remain_visible_after_fresh_success(self):
        good = self.finish(self.delivered(self.begin()))
        for reason, code in [('all_agents_rate_limited', 78), ('backend_missing_claude', 69)]:
            with self.subTest(reason=reason):
                self.finish(self.begin(), code, reason=reason)
                summary = j.summaries(self.state, self.registry)[0]
                self.assertEqual(summary['execution'], 'skipped')
                self.assertNotIn(summary['outcome'], j.COMPLETE)
                self.assertEqual(summary['last_verified_complete_at'], good['finished_at'])
                self.assertNotEqual(j.health_status(summary)[0], 'OK')

    def test_historical_catchup_cannot_replace_normal_projections(self):
        # Use a receipt-free adapter fixture to isolate projection semantics.
        cfg = dict(self.cfg, deliveries=[])
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'morning-pulse': cfg})))
        normal = self.ledger.begin('morning-pulse', pid=os.getpid())
        with patch.object(j, 'verify', return_value=({'status': {'status': 'passed'}}, {})):
            self.ledger.finish(normal['attempt_id'], 0)
        paths = [self.state / ('morning-pulse.' + suffix) for suffix in ('last-success.json', 'last-attempt.json')]
        before = [path.read_bytes() for path in paths]
        historical = self.ledger.begin('morning-pulse', date='2020-01-01', mode='catch-up', pid=os.getpid())
        with patch.object(j, 'verify', return_value=({'status': {'status': 'passed'}}, {})):
            self.assertEqual(self.ledger.finish(historical['attempt_id'], 0)['overall'], 'complete')
        self.assertEqual([path.read_bytes() for path in paths], before)
        self.assertEqual(j.summaries(self.state, self.registry)[0]['occurrence_id'], normal['occurrence_id'])

    def test_missing_and_latest_failure_preserve_last_verified_time(self):
        self.assertEqual(j.summaries(self.state, self.registry)[0]['outcome'], 'missing')
        good = self.finish(self.delivered(self.begin()))
        self.finish(self.begin(), 1)
        result = j.summaries(self.state, self.registry)[0]
        self.assertEqual(result['outcome'], 'incomplete')
        self.assertEqual(result['last_verified_complete_at'], good['finished_at'])

    def test_read_only_missing_state_does_not_create_directory(self):
        missing = self.root / 'missing'
        result = j.summaries(missing, self.registry)[0]
        self.assertEqual(result['error'], 'state_unavailable')
        self.assertFalse(missing.exists())

    def test_corrupt_database_fails_closed(self):
        bad = self.root / 'corrupt'
        bad.mkdir()
        (bad / 'job-outcomes.sqlite3').write_text('not sqlite')
        self.assertEqual(j.summaries(bad, self.registry)[0]['error'], 'state_unavailable')
        with self.assertRaises(sqlite3.DatabaseError):
            j.Ledger(bad, self.registry)

    def test_locked_database_bounded_failure(self):
        other = sqlite3.connect(self.ledger.path)
        self.addCleanup(other.close)
        other.execute('BEGIN EXCLUSIVE')
        with self.assertRaises(sqlite3.OperationalError):
            self.begin()
        other.rollback()

    def test_private_modes_and_symlink_rejection(self):
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.ledger.path.stat().st_mode & 0o777, 0o600)
        link = self.root / 'symlink'
        link.symlink_to(self.state, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'unsafe_state_directory'):
            j.Ledger(link, self.registry)

    def test_permission_error_not_swallowed(self):
        with patch.object(j.os, 'open', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                j.Ledger(self.root / 'denied', self.registry)

    def test_wal_mode_and_schema_ready_init_avoids_write_lock(self):
        mode = self.ledger.db.execute('PRAGMA journal_mode').fetchone()[0]
        self.assertEqual(str(mode).lower(), 'wal')
        other = sqlite3.connect(self.ledger.path)
        self.addCleanup(other.close)
        other.execute('BEGIN IMMEDIATE')
        try:
            # Opening a schema-ready Ledger must not take a DDL write lock.
            reader = j.Ledger(self.state, self.registry, require_existing=True)
            self.addCleanup(reader.db.close)
        finally:
            other.rollback()

    def test_prune_preserves_latest_and_deletes_stale(self):
        old = self.ledger.begin('morning-pulse', '2026-01-01', 'catch-up', 'manual', os.getpid())
        self.ledger.finish(old['attempt_id'], 0, 'claude', 100, 'success')
        row = json.loads(self.ledger.db.execute('SELECT data FROM attempts WHERE id=?', (old['attempt_id'],)).fetchone()[0])
        row['started_at'] = '2026-01-01T00:00:00+00:00'
        row['finished_at'] = '2026-01-01T00:01:00+00:00'
        with self.ledger.transaction():
            self.ledger.db.execute('UPDATE attempts SET data=? WHERE id=?', (json.dumps(row), old['attempt_id']))
        fresh = self.ledger.begin('morning-pulse', None, 'normal', 'manual', os.getpid())
        self.ledger.finish(fresh['attempt_id'], 0, 'claude', 100, 'success')
        res = self.ledger.prune(keep_days=30)
        self.assertEqual(res['deleted']['attempts'], 1)
        remaining = {r[0] for r in self.ledger.db.execute('SELECT id FROM attempts')}
        self.assertIn(fresh['attempt_id'], remaining)
        self.assertNotIn(old['attempt_id'], remaining)


class OccurrenceTests(unittest.TestCase):
    def test_repeated_dst_hour_has_distinct_occurrence(self):
        cfg = dict(occurrence='two_hour')
        first, _ = j.occurrence('task-helper', cfg, instant=dt.datetime(2026, 11, 1, 5, 30, tzinfo=dt.timezone.utc))
        repeated, _ = j.occurrence('task-helper', cfg, instant=dt.datetime(2026, 11, 1, 6, 30, tzinfo=dt.timezone.utc))
        self.assertNotEqual(first, repeated)

    def test_eastern_date_and_historical_mode(self):
        instant = dt.datetime(2026, 9, 12, 2, tzinfo=dt.timezone.utc)
        _, day = j.occurrence('morning-pulse', dict(occurrence='daily'), instant=instant)
        self.assertEqual(day, '2026-09-11')
        with self.assertRaisesRegex(ValueError, 'historical_date_requires'):
            j.occurrence('morning-pulse', {}, '2026-09-10', instant=instant)
        _, day = j.occurrence('morning-pulse', {}, '2026-09-10', 'catch-up', instant)
        self.assertEqual(day, '2026-09-10')
        with self.assertRaisesRegex(ValueError, 'catch_up_requires'):
            j.occurrence('task-helper', {}, '2026-09-10', 'catch-up', instant)

    def test_future_catchup_rejected(self):
        with self.assertRaisesRegex(ValueError, 'catch_up_requires'):
            j.occurrence('morning-pulse', {}, '2099-01-01', 'catch-up')


class RerunTests(Fixture):
    """An incomplete occurrence may be rerun once the contract opts in."""

    def _fail_verification(self):
        data = self.begin()
        self.ledger.worker_start(data['attempt_id'], 'claude')
        # Worker exits 0 with no artifact: the verifier fails it (invalid_output).
        return self.finish(data, 0, agent='claude', reason='verify_failed', legacy='failed')

    def test_default_contract_never_reruns(self):
        self._fail_verification()
        verdict = self.ledger.recovery_disposition('task-helper')
        self.assertNotEqual(verdict['action'], 'retry_partial')

    def test_opt_in_rerun_is_bounded_and_receipt_guarded(self):
        self.cfg['recovery'] = dict(rerun_incomplete=True, rerun_max_attempts=1)
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        self._fail_verification()
        verdict = self.ledger.recovery_disposition('task-helper')
        self.assertEqual(verdict['action'], 'retry_partial')
        self.assertEqual(verdict['rerun_count'], 0)
        # A manual (non catch-up) second attempt is still refused at worker start.
        manual = self.ledger.begin('task-helper', pid=os.getpid())
        with self.assertRaises(ValueError):
            self.ledger.worker_start(manual['attempt_id'], 'claude')
        self.ledger.finish(manual['attempt_id'], 74, reason='state_unavailable')
        # The catch-up path is admitted and may start a worker.
        rerun = self.ledger.begin('task-helper', trigger='catch-up', pid=os.getpid())
        self.assertTrue(rerun['rerun_authorized'])
        self.ledger.worker_start(rerun['attempt_id'], 'claude')
        self.finish(rerun, 0, agent='claude', reason='verify_failed', legacy='failed')
        # Budget of one rerun is now spent.
        verdict = self.ledger.recovery_disposition('task-helper')
        self.assertNotEqual(verdict['action'], 'retry_partial')
        with self.assertRaises(ValueError):
            self.ledger.begin('task-helper', trigger='catch-up', pid=os.getpid())

    def test_delivery_receipt_blocks_rerun(self):
        self.cfg['recovery'] = dict(rerun_incomplete=True, rerun_max_attempts=2)
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        data = self.begin()
        self.ledger.worker_start(data['attempt_id'], 'claude')
        self.ledger.prepare_delivery(data['attempt_id'], 'status', '123', ['first'])
        self.finish(data, 0, agent='claude', reason='verify_failed', legacy='failed')
        verdict = self.ledger.recovery_disposition('task-helper')
        self.assertNotEqual(verdict['action'], 'retry_partial')

    def test_credential_failure_blocks_rerun(self):
        self.cfg['recovery'] = dict(rerun_incomplete=True, rerun_max_attempts=2)
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))
        data = self.begin()
        self.ledger.worker_start(data['attempt_id'], 'claude')
        self.ledger.record_failure(data['attempt_id'], 1, 'claude', provider={'error_code': 'auth_unavailable'})
        self.finish(data, 1, agent='claude', reason='hard_error')
        verdict = self.ledger.recovery_disposition('task-helper')
        self.assertNotEqual(verdict['action'], 'retry_partial')


@unittest.skip('the job registry starts empty; adapt these once you add your own jobs')
class RegistryDeliveryTests(unittest.TestCase):
    """The live registry must declare status receipts for jobs that post one."""
    def test_status_jobs_declare_their_discord_destination(self):
        jobs = j.contracts(Path(__file__).with_name('job-contracts.json'))
        expected = {'midday-ping': '100000000003674300', 'product-crm-audit': '100000000004388836'}
        for job, dest in expected.items():
            with self.subTest(job=job):
                cfg = jobs[job]
                self.assertEqual(cfg['adapter'], 'status_output')
                self.assertIn(dict(output='status', destination=dest, artifact=False), cfg['deliveries'])

    def test_only_morning_pulse_declares_brief_output(self):
        jobs = j.contracts(Path(__file__).with_name('job-contracts.json'))
        self.assertEqual([k for k, v in jobs.items() if 'brief' in v['outputs']], ['morning-pulse'])


if __name__ == '__main__':
    unittest.main()
