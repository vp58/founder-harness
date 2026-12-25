"""DNC Slack corpus regression tests.

Draft attempts can time out when the per-recipient
do-not-contact screen starts its own 90-day Slack sweep
inside a 300-second budget. The screen now reads a catch-all corpus built by a
LaunchAgent. These tests pin: corpus used with no sweep, full-text matching,
and fail-closed fallbacks (stale, incomplete, uncovered term).
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import product_contact_comms_evidence as ce  # noqa: E402


def corpus(ok=True, age=0, catch_all=True, results=None):
    return {"ok": ok, "catch_all": catch_all, "terms": ce.CATCH_ALL_TERMS, "saved_at": time.time() - age,
            "results": results if results is not None else [
                {"conversation": "#deals", "ts": str(time.time() - 86400),
                 "text": ("x " * 400) + "talked to person@example.com about YourProduct"},
                {"conversation": "#general", "ts": str(time.time() - 3600), "text": "lunch?"}]}


class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "corpus.json"
        self.missing_batch = Path(self.tmp.name) / "none.json"
        ce._slack_mentions = None
        self.patches = [mock.patch.object(ce, "CORPUS_CACHE", self.path),
                        mock.patch.object(ce, "MENTIONS_CACHE", self.missing_batch)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        ce._slack_mentions = None
        self.tmp.cleanup()

    def write(self, data):
        self.path.write_text(json.dumps(data))

    def test_fresh_corpus_answers_without_a_sweep(self):
        self.write(corpus())
        with mock.patch.object(ce, "prime_slack_mentions", side_effect=AssertionError("swept")):
            m = ce._mentions("person@example.com", "")
        self.assertTrue(m["checked"])
        self.assertEqual(len(m["hits"]), 1, "mention past 500 chars must be found")
        self.assertEqual(m["hits"][0]["conversation"], "#deals")

    def test_clean_person_is_checked_zero_not_unchecked(self):
        self.write(corpus())
        with mock.patch.object(ce, "prime_slack_mentions", side_effect=AssertionError("swept")):
            m = ce._mentions("nobody@example.org", "")
        self.assertTrue(m["checked"])
        self.assertEqual(m["hits"], [])

    def test_stale_corpus_falls_back_to_sweep(self):
        self.write(corpus(age=ce.MENTIONS_CACHE_MAX_AGE + 60))
        called = {}

        def fake_prime(people, *a, **k):
            called["yes"] = True
            return ce.load_slack_mentions({"ok": False, "error": "deadline"})
        with mock.patch.object(ce, "prime_slack_mentions", side_effect=fake_prime):
            m = ce._mentions("person@example.com", "")
        self.assertTrue(called.get("yes"))
        self.assertFalse(m["checked"], "incomplete fallback sweep must stay unchecked")

    def test_incomplete_corpus_is_never_used(self):
        self.write(corpus(ok=False))
        self.assertIsNone(ce._fresh_corpus(["person@example.com"]))

    def test_non_catch_all_cache_is_not_a_corpus(self):
        self.write(corpus(catch_all=False))
        self.assertIsNone(ce._fresh_corpus(["person@example.com"]))

    def test_uncovered_term_falls_back(self):
        self.write(corpus())
        self.assertIsNone(ce._fresh_corpus(["person@example.com", "李华"]))

    def test_batch_prime_reuses_corpus(self):
        self.write(corpus())
        with mock.patch.object(ce.subprocess, "run", side_effect=AssertionError("swept")):
            m = ce.prime_slack_mentions([{"email": "person@example.com", "name": "PersonC"}])
        self.assertTrue(m["catch_all"])


if __name__ == "__main__":
    unittest.main()
