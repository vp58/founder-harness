"""Offline source/receipt integration. Fixtures never read credentials or send."""
import copy
import datetime as dt
import json
import sqlite3
from unittest.mock import patch
from test_job_outcome import Fixture, j


class SourceOutcomeTests(Fixture):
    def setUp(self):
        super().setUp()
        self.cfg['source_evidence'] = {
            'task_queue': dict(source='task_queue', account='vault', required=True,
                scope=dict(purpose='active_tasks', window='occurrence'), max_age_seconds=3600),
            'task_sources': dict(source='task_sources', account='required_accounts', required=True,
                scope=dict(purpose='task_resolution', window='occurrence'), max_age_seconds=3600,
                not_required_if_absent='task_queue')}
        self.write_cfg()
        self.clock = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)

    def write_cfg(self):
        self.registry.write_text(json.dumps(dict(schema_version=1, jobs={'task-helper': self.cfg})))

    def observation(self, data, key, **fields):
        context = self.ledger.evidence_context(data['attempt_id'])
        spec = context['sources'][key]
        value = dict(source=spec['source'], account=spec['account'], entity=key,
            scope_hash=spec['scope_hash'], artifact_hash=context['artifact_hash'],
            read_status='ok', coverage='complete', finding='present', value=1,
            checked_at=self.clock.isoformat(), observed_at=self.clock.isoformat(),
            last_verified_at=self.clock.isoformat(), authoritative=True,
            pagination_complete=True, reason='source_observed')
        value.update(fields)
        return j.evidence.make_result(**value)

    def record(self, data, values=None, disclosed=False):
        context = self.ledger.evidence_context(data['attempt_id'])
        if values is None:
            values = {key: self.observation(data, key) for key in context['sources']}
        envelope = dict(schema_version=1, run_id=context['run_id'], artifact_hash=context['artifact_hash'],
            sources=[dict(key=key, evidence=value, disclosed=disclosed) for key, value in values.items()])
        return self.ledger.record_evidence(data['attempt_id'], envelope)

    def test_delivery_does_not_prove_required_information(self):
        data = self.delivered(self.begin())
        result = self.finish(data)
        self.assertEqual(result['deliveries']['status']['status'], 'confirmed')
        self.assertEqual(result['overall'], 'blocked')
        self.assertNotIn('failure', result)  # no invented invalid-output diagnosis

    def test_current_complete_sources_and_delivery_complete(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.assertEqual(self.finish(data)['overall'], 'complete')

    def test_empty_queue_requires_verification_and_can_waive_task_sources(self):
        data = self.delivered(self.begin())
        self.record(data, {'task_queue': self.observation(data, 'task_queue', finding='absent', value=[])})
        result = self.finish(data)
        self.assertEqual(result['overall'], 'complete')
        self.assertEqual(result['source_evidence']['sources']['task_sources']['evidence']['applicability'], 'not_required')

    def test_source_cannot_waive_registry_requirements(self):
        data = self.delivered(self.begin())
        self.record(data, {'task_queue': self.observation(data, 'task_queue',
            applicability='not_required', read_status='unavailable')})
        self.assertEqual(self.finish(data)['overall'], 'blocked')

    def test_partial_empty_queue_cannot_waive_sources(self):
        data = self.delivered(self.begin())
        self.record(data, {'task_queue': self.observation(data, 'task_queue',
            finding='absent', value=[], pagination_complete=False)})
        self.assertEqual(self.finish(data)['overall'], 'blocked')

    def optional(self, report, disclosed):
        self.cfg['source_evidence']['task_sources']['required'] = False
        self.write_cfg()
        data = self.delivered(self.begin(), [report])
        self.record(data, {'task_queue': self.observation(data, 'task_queue'),
            'task_sources': self.observation(data, 'task_sources', read_status='unavailable')}, disclosed=disclosed)
        return self.finish(data)

    def test_optional_visible_gap_permits_warning(self):
        result = self.optional('Verified queue.\nSource coverage: task_sources unavailable; '
            'impact: some tasks could not be checked; last verified: unknown', True)
        self.assertEqual(result['overall'], 'complete_with_warnings')
        self.assertTrue(result['checks']['source:task_sources']['warning'])

    def test_disclosure_accepts_timezone_qualified_human_timestamp(self):
        # Accept timezone-qualified human timestamps alongside ISO 8601
        # so a disclosed coverage gap is recognized.
        text = ('Source coverage: teams partial; impact: one private channel was unreadable; '
                'last verified: 2026-10-09 07:15 EDT\n'
                'Source coverage: crm partial; impact: x; last verified: 2026-10-09T07:41:00-04:00\n'
                'Source coverage: slack partial; impact: x; last verified: yesterday morning\n')
        self.assertEqual(j.disclosed_sources(text), ['crm', 'teams'])

    def test_optional_boolean_alone_cannot_certify_disclosure(self):
        self.assertEqual(self.optional('All tasks checked.', True)['overall'], 'blocked')

    def test_optional_hidden_marker_cannot_certify_disclosure(self):
        report = '<!--\nSource coverage: task_sources unavailable; impact: incomplete; last verified: unknown\n-->'
        self.assertEqual(self.optional(report, True)['overall'], 'blocked')

    def test_optional_visible_marker_without_machine_fact_is_blocked(self):
        report = 'Source coverage: task_sources unavailable; impact: incomplete; last verified: unknown'
        self.assertEqual(self.optional(report, False)['overall'], 'blocked')

    def test_scope_account_and_inner_artifact_mismatches_fail_closed(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.finish(data)
        for fields in ({'account': 'different'}, {'scope_hash': 'a' * 64}, {'artifact_hash': 'b' * 64}):
            self.clock += dt.timedelta(seconds=1)
            self.record(data, {'task_queue': self.observation(data, 'task_queue', **fields)})
            self.assertEqual(self.finish(data, reconcile=True)['overall'], 'blocked')

    def test_unknown_version_does_not_hide_behind_previous_success(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.assertEqual(self.finish(data)['overall'], 'complete')
        self.record(data, {'task_queue': dict(schema_version=999)})
        self.assertEqual(self.finish(data, reconcile=True)['overall'], 'blocked')

    def test_failed_recheck_preserves_history_and_blocks_current_summary(self):
        data = self.delivered(self.begin())
        self.record(data)
        result = self.finish(data)
        self.clock += dt.timedelta(seconds=1)
        old = self.observation(data, 'task_queue', read_status='unavailable',
            last_verified_value=1, last_verified_at=(self.clock - dt.timedelta(seconds=1)).isoformat())
        self.record(data, {'task_queue': old})
        view = j.summaries(self.state, self.registry)[0]
        self.assertEqual(view['outcome'], 'blocked')
        self.assertEqual(view['last_verified_complete_at'], result['finished_at'])
        self.assertEqual(view['source_evidence']['sources']['task_queue']['evidence']['last_verified_value'], 1)
        self.assertEqual(self.ledger.get(data['attempt_id'])['worker_exit_code'], 0)

    def test_failed_adapter_need_not_copy_history_to_preserve_previous_value(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.finish(data)
        self.clock += dt.timedelta(seconds=1)
        self.record(data, {'task_queue': self.observation(data, 'task_queue', read_status='unavailable',
            last_verified_value=None, last_verified_at=None)})
        row = j.summaries(self.state, self.registry)[0]['source_evidence']['sources']['task_queue']
        self.assertFalse(row['usable'])
        self.assertEqual(row['evidence']['last_verified_value'], 1)
        self.assertEqual(row['evidence']['last_verified_at'], (self.clock - dt.timedelta(seconds=1)).isoformat())

    def test_history_cannot_repair_an_invalid_current_verification_timestamp(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.finish(data)
        for when in (None, (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).isoformat(),
                     (self.clock - dt.timedelta(days=2)).isoformat()):
            self.clock += dt.timedelta(seconds=1)
            self.record(data, {'task_queue': self.observation(data, 'task_queue', value=2, last_verified_at=when)})
            self.assertEqual(self.finish(data, reconcile=True)['overall'], 'blocked')

    def test_later_matching_read_restores_completion_without_new_send(self):
        data = self.delivered(self.begin())
        self.record(data, {'task_queue': self.observation(data, 'task_queue', read_status='unavailable')})
        self.assertEqual(self.finish(data)['overall'], 'blocked')
        self.clock += dt.timedelta(seconds=1)
        self.record(data)
        self.assertEqual(self.finish(data, reconcile=True)['overall'], 'complete')
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM receipts').fetchone()[0], 1)

    def test_recheck_cannot_rewrite_failed_execution(self):
        data = self.delivered(self.begin())
        self.finish(data, code=1)
        self.record(data)
        result = self.finish(data, reconcile=True)
        self.assertEqual(result['execution'], 'failed')
        self.assertEqual(result['overall'], 'incomplete')

    def test_late_old_observation_cannot_replace_newer_failure(self):
        data = self.delivered(self.begin())
        old = self.observation(data, 'task_queue')
        self.record(data)
        self.clock += dt.timedelta(seconds=1)
        self.record(data, {'task_queue': self.observation(data, 'task_queue', read_status='unavailable')})
        self.record(data, {'task_queue': dict(old, value=2)})
        self.assertEqual(self.finish(data)['overall'], 'blocked')

    def test_same_time_conflict_then_new_check(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.record(data, {'task_queue': self.observation(data, 'task_queue', value=2)})
        self.assertEqual(self.finish(data)['overall'], 'blocked')
        self.clock += dt.timedelta(seconds=1)
        self.record(data)
        self.assertEqual(self.finish(data, reconcile=True)['overall'], 'complete')

    def test_identical_observation_is_idempotent(self):
        data = self.delivered(self.begin())
        self.assertEqual(self.record(data)['recorded'], 2)
        revision = self.ledger.get(data['attempt_id'])['revision']
        self.assertEqual(self.record(data)['recorded'], 0)
        self.assertEqual(self.ledger.get(data['attempt_id'])['revision'], revision)

    def test_freshness_recomputed_by_summary_and_readiness(self):
        data = self.delivered(self.ledger.begin('task-helper', trigger='scheduled'))
        self.record(data)
        self.assertEqual(self.finish(data)['overall'], 'complete')
        self.assertEqual(j.readiness(self.ledger)[0]['observed_scheduled_occurrences'], 1)
        self.cfg['source_evidence']['task_queue']['max_age_seconds'] = 1
        self.write_cfg()
        self.assertEqual(j.summaries(self.state, self.registry)[0]['outcome'], 'blocked')
        self.assertEqual(j.readiness(self.ledger)[0]['observed_scheduled_occurrences'], 0)

    def test_newer_attempt_invalidates_old_readiness_and_rejects_old_evidence(self):
        data = self.delivered(self.ledger.begin('task-helper', trigger='scheduled'))
        self.record(data)
        self.finish(data)
        self.assertEqual(j.readiness(self.ledger)[0]['observed_scheduled_occurrences'], 1)
        self.begin()
        self.assertEqual(j.readiness(self.ledger)[0]['observed_scheduled_occurrences'], 0)
        with self.assertRaisesRegex(ValueError, 'stale_evidence_attempt'):
            self.record(data)

    def test_new_evidence_during_verification_rejects_stale_commit(self):
        data = self.delivered(self.begin())
        self.record(data)
        def reader(dest, mid):
            self.clock += dt.timedelta(seconds=1)
            self.record(data, {'task_queue': self.observation(data, 'task_queue', read_status='unavailable')})
            return self.messages[mid]
        result = self.ledger.finish(data['attempt_id'], 0, reader=reader)
        self.assertTrue(result['discarded'])
        self.assertNotIn(result['overall'], j.COMPLETE)

    def test_missing_observation_table_does_not_reuse_prior_completion(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.finish(data)
        self.ledger.db.execute('DROP TABLE evidence_observations')
        self.assertEqual(j.summaries(self.state, self.registry)[0]['outcome'], 'blocked')

    def test_corrupt_evidence_and_missing_receipts_fail_closed(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.finish(data)
        self.ledger.db.execute("UPDATE evidence_observations SET data='{}'")
        self.ledger.db.commit()
        self.assertEqual(j.summaries(self.state, self.registry)[0]['outcome'], 'blocked')
        self.ledger.db.execute('DROP TABLE receipts')
        self.assertEqual(j.summaries(self.state, self.registry)[0]['error'], 'state_unavailable')

    def test_future_delivery_timestamp_stays_uncertain(self):
        data = self.delivered(self.begin())
        self.record(data)
        self.messages['1000']['timestamp'] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).isoformat()
        result = self.finish(data)
        self.assertEqual(result['deliveries']['status']['reason'], 'message_timestamp_invalid')
        self.assertNotIn(result['overall'], j.COMPLETE)

    def test_migration_from_v1_preserves_attempt_and_receipt(self):
        data = self.delivered(self.begin())
        self.ledger.db.execute('DROP TABLE evidence_observations')
        self.ledger.db.execute('PRAGMA user_version=1')
        newer = j.Ledger(self.state, self.registry)
        self.addCleanup(newer.db.close)
        self.assertEqual(newer.db.execute('PRAGMA user_version').fetchone()[0], 2)
        self.assertEqual(newer.get(data['attempt_id'])['run_id'], data['run_id'])
        self.assertEqual(newer.receipt(data['attempt_id'], 'status')['parts'][0]['id'], '1000')

    def test_envelope_artifact_mismatch_rejected_before_write(self):
        data = self.delivered(self.begin())
        envelope = dict(schema_version=1, run_id=data['run_id'], artifact_hash='c' * 64,
            sources=[dict(key='task_queue', evidence=self.observation(data, 'task_queue'), disclosed=False)])
        with self.assertRaisesRegex(ValueError, 'evidence_artifact_mismatch'):
            self.ledger.record_evidence(data['attempt_id'], envelope)
        self.assertEqual(self.ledger.db.execute('SELECT count(*) FROM evidence_observations').fetchone()[0], 0)

    def test_registry_rejects_invalid_freshness_and_dependency(self):
        for change in ({'max_age_seconds': float('nan')}, {'max_age_seconds': True},
                       {'not_required_if_absent': 'missing'}):
            cfg = copy.deepcopy(self.cfg)
            cfg['source_evidence']['task_queue'].update(change)
            with self.assertRaises(ValueError):
                j.source_requirements(cfg)

    def test_historical_readiness_does_not_expire_with_current_source_ttl(self):
        self.cfg['occurrence'] = 'attempt'
        self.write_cfg()
        for _ in range(3):
            data = self.delivered(self.ledger.begin('task-helper', trigger='scheduled'))
            self.record(data)
            self.assertEqual(self.finish(data)['overall'], 'complete')
        later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)
        class LaterDateTime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return later
        with patch.object(j.dt, 'datetime', LaterDateTime):
            self.assertEqual(j.readiness(self.ledger)[0]['observed_scheduled_occurrences'], 3)
            self.assertEqual(j.summaries(self.state, self.registry)[0]['outcome'], 'blocked')
