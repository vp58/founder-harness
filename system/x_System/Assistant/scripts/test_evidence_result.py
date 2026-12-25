"""Pure source-evidence fixtures: no records, credentials or live transports."""
import copy
import datetime as dt
import unittest
import evidence_result as e

NOW = dt.datetime(2026, 9, 12, 20, tzinfo=dt.timezone.utc)


class EvidenceTests(unittest.TestCase):
    def result(self, **fields):
        value = dict(source='calendar', account='work', entity='day',
            scope_hash=e.scope_hash({'accounts': ['work'], 'date': '2026-09-12'}),
            artifact_hash='a' * 64, read_status='ok', coverage='complete', finding='present',
            applicability='required', value=0, checked_at=NOW.isoformat(), observed_at=NOW.isoformat(),
            last_verified_at=NOW.isoformat(), expires_at=(NOW + dt.timedelta(hours=2)).isoformat(),
            pagination_complete=True, authoritative=True, reason='source_observed')
        value.update(fields)
        return e.make_result(now=NOW, **value)

    def test_true_zero_and_complete_scoped_empty_are_usable(self):
        self.assertEqual(self.result()['value'], 0)
        absent = self.result(value=[], finding='absent')
        self.assertTrue(e.verdict(absent, now=NOW, finding='absent')['usable'])
        self.assertFalse(e.verdict(absent, now=NOW, finding='present')['usable'])

    def test_missing_value_never_becomes_zero(self):
        value = self.result(value=None)
        self.assertIsNone(value['value'])
        self.assertEqual(value['finding'], 'unknown')
        self.assertFalse(e.verdict(value, now=NOW)['usable'])

    def test_partial_pages_and_failed_details_cannot_prove_absence(self):
        for fields in (dict(pagination_complete=False), dict(failed_reads=1), dict(coverage='partial'), dict(read_status='unavailable')):
            with self.subTest(fields=fields):
                value = self.result(finding='absent', value=[], **fields)
                self.assertEqual(value['finding'], 'unknown')
                self.assertFalse(e.verdict(value, now=NOW)['usable'])

    def test_positive_exact_fact_survives_unrelated_missing_coverage(self):
        value = self.result(read_status='partial', coverage='partial', failed_reads=1, value=True)
        self.assertFalse(e.verdict(value, now=NOW)['usable'])
        self.assertTrue(e.verdict(value, now=NOW, finding='present', require_complete=False, require_authoritative=True)['usable'])
        for fields in (dict(authoritative=False), dict(artifact_hash='')):
            raw = dict(value, **fields)
            self.assertFalse(e.verdict(raw, now=NOW, require_complete=False)['usable'])

    def test_negative_search_is_not_authoritative_open_obligation(self):
        value = self.result(finding='absent', value=[], authoritative=False)
        self.assertFalse(e.verdict(value, now=NOW, finding='present', require_authoritative=True)['usable'])

    def test_stale_missing_future_naive_and_invalid_time_block(self):
        for fields in (dict(observed_at=None), dict(last_verified_at=None), dict(last_verified_at='2026-09-12T20:00:00'),
                       dict(last_verified_at=(NOW + dt.timedelta(seconds=1)).isoformat()),
                       dict(last_verified_at=(NOW - dt.timedelta(days=2)).isoformat()),
                       dict(checked_at='invalid'), dict(expires_at=NOW.isoformat())):
            with self.subTest(fields=fields):
                self.assertFalse(e.verdict(self.result(**fields), now=NOW)['usable'])

    def test_latest_failed_read_preserves_old_verified_value_and_time(self):
        old = (NOW - dt.timedelta(hours=1)).isoformat()
        value = self.result(read_status='unavailable', value=0, last_verified_value=12, last_verified_at=old)
        self.assertIsNone(value['value'])
        self.assertEqual((value['last_verified_value'], value['last_verified_at']), (12, old))
        self.assertFalse(e.verdict(value, now=NOW)['usable'])

    def test_conflict_never_averages_to_a_result(self):
        value = self.result(finding='conflicted', value=100)
        self.assertIsNone(value['value'])
        self.assertFalse(e.verdict(value, now=NOW)['usable'])

    def test_required_optional_and_not_due_aggregate_separately(self):
        result = e.aggregate([self.result(), self.result(source='teams', applicability='optional', read_status='unavailable'),
                              self.result(source='gsc', applicability='not_due', read_status='not_checked')], now=NOW)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['counts']['verified'], 1)
        self.assertEqual(result['counts']['not_due'], 1)
        self.assertEqual(len(result['optional_missing']), 1)
        self.assertEqual(result['required_missing'], [])

    def test_all_failed_and_empty_aggregates_are_not_healthy_noop(self):
        self.assertEqual(e.aggregate([], now=NOW)['status'], 'unavailable')
        result = e.aggregate([self.result(read_status='unavailable') for _ in range(3)], now=NOW)
        self.assertEqual(result['counts']['unavailable'], 3)
        self.assertEqual(result['counts']['verified'], 0)

    def test_bad_schema_unknown_fields_nonfinite_and_private_text_fail_closed(self):
        for fields in (dict(schema_version=9), dict(raw_message='secret body'), dict(value=float('nan')),
                       dict(references=['https://example.invalid/?token=secret']), dict(value='private prose with spaces'), dict(failed_reads=True)):
            with self.subTest(fields=fields):
                value = e.normalize(dict(self.result(), **fields), now=NOW)
                self.assertEqual(value['read_status'], 'unavailable')
                self.assertNotIn('secret', str(value))

    def test_scope_identity_binds_window_and_artifact(self):
        first = self.result()
        self.assertNotEqual(e.identity(first), e.identity(dict(first, artifact_hash='b' * 64)))
        self.assertNotEqual(e.identity(first), e.identity(dict(first, scope_hash='b' * 64)))

    def test_late_old_observation_cannot_override_newer_failure(self):
        old = self.result(checked_at=(NOW - dt.timedelta(minutes=2)).isoformat(),
                          observed_at=(NOW - dt.timedelta(minutes=2)).isoformat(), last_verified_at=(NOW - dt.timedelta(minutes=2)).isoformat())
        failed = self.result(read_status='unavailable')
        latest = e.latest([failed, old], now=NOW)
        self.assertEqual(latest[0]['read_status'], 'unavailable')

    def test_same_time_contradiction_and_later_recovery(self):
        value = e.latest([self.result(value=1), self.result(value=2)], now=NOW)[0]
        self.assertEqual(value['finding'], 'conflicted')
        recovered = self.result(checked_at=(NOW + dt.timedelta(seconds=1)).isoformat(),
                                observed_at=NOW.isoformat(), last_verified_at=NOW.isoformat())
        # Build raw fields, then evaluate at the later decision time.
        recovered.update(checked_at=(NOW + dt.timedelta(seconds=1)).isoformat())
        self.assertEqual(e.latest([value, recovered], now=NOW + dt.timedelta(seconds=2))[0]['finding'], 'present')

    def test_invalid_timestamp_observation_can_recover_on_new_valid_check(self):
        old = self.result(checked_at=(NOW - dt.timedelta(minutes=2)).isoformat(), observed_at=(NOW - dt.timedelta(minutes=2)).isoformat(), last_verified_at=(NOW - dt.timedelta(minutes=2)).isoformat())
        invalid = self.result(checked_at='invalid')
        result = e.latest([old, invalid, self.result()], now=NOW)[0]
        self.assertTrue(e.verdict(result, now=NOW)['usable'])

    def test_short_policy_ttl_and_expiry_are_respected(self):
        value = self.result()
        self.assertFalse(e.verdict(value, now=NOW + dt.timedelta(minutes=2), max_age_seconds=60)['usable'])
        self.assertFalse(e.verdict(value, now=NOW + dt.timedelta(hours=3), max_age_seconds=86400)['usable'])


if __name__ == '__main__':
    unittest.main()
