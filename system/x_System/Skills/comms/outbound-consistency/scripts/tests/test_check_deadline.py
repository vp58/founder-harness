#!/usr/bin/env python3
"""The prior-context check always comes back inside its deadline.

Regression case: one slow step
inside the check had no time limit, so card staging could hang until its kill timer
expired. These tests stub every source, hang one of them, and assert the check answers
`unavailable` with "timed out" and the step named, quickly. Run: python3 tests/test_check_deadline.py
"""
from __future__ import annotations

import importlib.util
import sys
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


def load():
    spec = importlib.util.spec_from_file_location("pcc_deadline", SCRIPTS / "prior_context_check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def stub_all(m, slack_sleep=0.0, judge_status="pass", vault_exc=None, gmail_err=None):
    m.JOIN_GRACE_SEC = 0.3
    m.gmail_history = lambda addr, name="": ([], [gmail_err]) if (gmail_err and addr.startswith("bad")) else ([], [])
    m.topic_terms = lambda *a, **k: ([], [], [])

    def slack(name, extra=None):
        time.sleep(slack_sleep)
        return [], "searched 1 terms"
    m.slack_mentions_checked = slack

    def vault(terms, **k):
        if vault_exc:
            raise vault_exc
        return [], [{"round": 1, "terms": terms, "new_snippets": 0}]
    m.vault_context = vault
    m.registry_sweep = lambda terms, person, addresses=None: {"status": "pass", "lines": [], "coverage": [], "errors": []}
    m._cov = lambda reg: "searched 0"

    def judge(draft, person, hist, slack_lines, vault_lines, mode="draft", other=None):
        st = judge_status(person) if callable(judge_status) else judge_status
        return {"status": st, "findings": [{"draft_phrase": "x", "already_in": "id 1", "evidence": "y"}] if st == "fail" else [],
                "suggestion": "", "errors": []}
    m.judge = judge


class Deadline(unittest.TestCase):
    def test_a_hung_step_times_out_and_names_the_step(self):
        m = load()
        stub_all(m, slack_sleep=30)
        t0 = time.time()
        res = m.check("person@example.com", "", "Hi PersonL", deadline_sec=1)
        took = time.time() - t0
        self.assertLess(took, 5, "the check must return at its deadline, not when the hung step ends")
        self.assertEqual(res["status"], "unavailable")
        joined = " ".join(res["errors"])
        self.assertIn("timed out", joined)
        self.assertIn("slack", joined)
        # The retrier and the card both key on these words.
        msg = m.failure_message(res)
        self.assertIn("Prior-context check unavailable", msg)
        self.assertIn("timed out", msg)

    def test_three_recipients_take_the_time_of_one(self):
        m = load()
        stub_all(m, slack_sleep=1.0)
        t0 = time.time()
        res = m.check("a@one.example", "b@two.example, c@three.example", "Hello", deadline_sec=30)
        took = time.time() - t0
        self.assertEqual(res["status"], "pass")
        self.assertEqual([r["email"] for r in res["results"]], ["a@one.example", "b@two.example", "c@three.example"])
        self.assertLess(took, 2.5, f"recipients must run in parallel, took {took:.1f}s")
        self.assertEqual(set(res["timings"]), {"a@one.example", "b@two.example", "c@three.example"})

    def test_vault_scan_timeout_fails_closed_fast_with_a_clear_error(self):
        m = load()
        stub_all(m, vault_exc=m.VaultSweepTimeout("vault scan timed out: round 1 did not finish within 60s"))
        res = m.check("person@example.com", "", "Hello", deadline_sec=30)
        self.assertEqual(res["status"], "unavailable")
        self.assertIn("core source vault unreadable", res["errors"][0])
        self.assertIn("timed out", res["errors"][0])

    def test_results_merge_in_recipient_order_with_the_old_rules(self):
        m = load()
        # First recipient's draft is vetoed, second recipient's Gmail cannot be read: the old
        # loop ended `unavailable` with the veto still listed. Same now.
        stub_all(m, judge_status=lambda person: "fail", gmail_err="personal: rc=78")
        res = m.check("good@one.example", "bad@two.example", "Hello", deadline_sec=30)
        self.assertEqual(res["status"], "unavailable")
        self.assertEqual([r["email"] for r in res["results"]], ["good@one.example"])
        self.assertTrue(any("bad@two.example gmail" in e for e in res["errors"]))
        # And the other way round: an unreadable first, a veto second, ends `fail`.
        m2 = load()
        stub_all(m2, judge_status=lambda person: "fail", gmail_err="personal: rc=78")
        res2 = m2.check("bad@two.example", "good@one.example", "Hello", deadline_sec=30)
        self.assertEqual(res2["status"], "fail")

    def test_a_crash_for_one_recipient_is_unavailable_not_an_exception(self):
        m = load()
        stub_all(m)
        m.registry_sweep = lambda *a, **k: (_ for _ in ()).throw(ValueError("boom"))
        res = m.check("person@example.com", "", "Hello", deadline_sec=30)
        self.assertEqual(res["status"], "unavailable")
        self.assertIn("step registry", res["errors"][0])

    def test_step_limits_shrink_to_the_time_left(self):
        m = load()
        self.assertEqual(m._cap(240), 240)  # no check running: the step's own limit
        m._ACTIVE.update(end=m._time.monotonic() + 30, seconds=30)
        try:
            self.assertLessEqual(m._cap(240), 30)
            self.assertGreaterEqual(m._cap(240), 25)
        finally:
            m._ACTIVE.update(end=None)

    def test_chat_check_past_its_deadline_answers_unavailable(self):
        m = load()
        stub_all(m)
        m.gmail_by_name = lambda name: ([], [])
        res = m.check_chat("PersonI (DM)", "Could you call the accountant?", deadline_sec=-1)
        self.assertEqual(res["status"], "unavailable")
        self.assertIn("timed out", " ".join(res["errors"]))
        self.assertIsNone(m._ACTIVE["end"], "the deadline is cleared after the check")


class GmailFallback(unittest.TestCase):
    def test_fast_reader_failure_falls_back_to_the_command(self):
        m = load()
        calls = []

        class Fast:
            class FastUnavailable(RuntimeError):
                pass

            @staticmethod
            def prefetch(accounts):
                return {a: "busy" for a in accounts}

            @staticmethod
            def messages_list(*a, **k):
                raise RuntimeError("fast path down")

        m._gmail_fast = lambda: Fast
        m._gws = lambda account, route, params, timeout=60: calls.append((account, tuple(route))) or {"messages": []}
        self.assertEqual(m._gmail("personal", ["messages", "list"], {"q": "x"}), {"messages": []})
        self.assertEqual(calls, [("personal", ("messages", "list"))])

    def test_fast_reader_is_used_when_it_works(self):
        m = load()

        class Fast:
            @staticmethod
            def prefetch(accounts):
                return {}

            @staticmethod
            def messages_get(account, mid, fmt, timeout):
                return {"id": mid, "via": "fast"}

        m._gmail_fast = lambda: Fast
        m._gws = lambda *a, **k: (_ for _ in ()).throw(AssertionError("the command must not run"))
        self.assertEqual(m._gmail("work", ["messages", "get"], {"id": "abc", "format": "full"})["via"], "fast")


if __name__ == "__main__":
    unittest.main(verbosity=2)
