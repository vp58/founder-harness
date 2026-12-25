"""Code 31 regression tests for reviewer reuse and repeated outreach.

1. After a card is shown, the send step skips the AI reviewers only when the exact
   draft, recipients and thread are unchanged and a fresh Gmail read matches the
   snapshot taken before the reviewers ran. Any doubt re-runs them.
2. The repeats-old-news reviewer blocks only a sentence already sent, or the same
   ask within 14 days; short thank-you notes pass criteria 1 and 7.
Rules ai-reviewers-not-rerun-after-card and repeats-old-news-sentence-or-same-ask.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prior_context_check as pcc  # noqa: E402
import reviewer_fingerprint as rf  # noqa: E402
import send_time_checks as stc  # noqa: E402

SHA = "b" * 64
CTX = {"account": "work", "to": "sam@example.org", "cc": "", "subject": "Re: launch",
       "body": "Hi Sam,\n\nThanks again.\n\nBest,\nOwner", "thread_id": "t1", "topic": ""}
SNAP = {"ok": True, "version": rf.VERSION, "account": "work", "thread_id": "t1",
        "thread": ["m1", "m2"], "people": {"sam@example.org": {"personal": [], "work": ["m2", "m1"]}}}


def args(**over):
    base = dict(account="work", to=CTX["to"], cc="", subject=CTX["subject"], body=CTX["body"], thread_id="t1")
    base.update(over)
    return base


class SkipDecision(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(stc, "RECORD_DIR", Path(self.tmp.name))
        self.p.start()
        stc.write(SHA, [], CTX)

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def decide(self, snap_now=SNAP, **over):
        a = args(**over)
        return stc.ai_review_current(SHA, a["account"], a["to"], a["cc"], a["subject"], a["body"],
                                     a["thread_id"], _capture=lambda *x: dict(snap_now))

    def test_unchanged_skips(self):
        self.assertTrue(stc.record_ai_review(SHA, SNAP))
        self.assertEqual(self.decide(), (True, "unchanged"))

    def test_no_record_runs_reviewers(self):
        self.assertFalse(self.decide()[0])

    def test_new_thread_message_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        self.assertFalse(self.decide({**SNAP, "thread": ["m1", "m2", "m3"]})[0])

    def test_new_mail_with_recipient_elsewhere_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        snap = {**SNAP, "people": {"sam@example.org": {"personal": ["x9"], "work": ["m2", "m1"]}}}
        self.assertFalse(self.decide(snap)[0])

    def test_gmail_unreadable_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        self.assertFalse(self.decide({"ok": False, "error": "rc=78"})[0])

    def test_cc_added_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        self.assertFalse(self.decide(cc="new@example.org")[0])

    def test_body_changed_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        self.assertFalse(self.decide(body="Hi Sam, something else")[0])

    def test_owed_check_blocks_recording_and_skip(self):
        stc.write(SHA, ["prior_context"], CTX)
        self.assertFalse(stc.record_ai_review(SHA, SNAP))
        self.assertFalse(self.decide()[0])

    def test_late_flag_appended_runs_reviewers(self):
        stc.record_ai_review(SHA, SNAP)
        stc.append(SHA, "dnc")
        self.assertFalse(self.decide()[0])

    def test_bad_snapshot_records_nothing(self):
        self.assertFalse(stc.record_ai_review(SHA, {"ok": False}))

    def test_owed_checks_still_run_when_skipping(self):
        stc.write(SHA, ["dnc"], CTX)
        with mock.patch.object(stc, "_one", return_value="opted out") as one:
            ok, fails = stc.run(SHA, skip_ai=True)
        self.assertFalse(ok)
        one.assert_called_once()

    def test_stale_ai_clear_not_rerun_when_skipping(self):
        rec = stc.record_path(SHA)
        import json
        d = json.loads(rec.read_text())
        d["cleared"] = [{"check": "prior_context", "at": "2026-01-01T00:00:00+00:00"},
                        {"check": "employment", "at": "2026-01-01T00:00:00+00:00"}]
        rec.write_text(json.dumps(d))
        with mock.patch.object(stc, "_one", return_value="") as one:
            stc.run(SHA, skip_ai=True)
        self.assertEqual([c.args[0] for c in one.call_args_list], ["employment"])
        with mock.patch.object(stc, "_one", return_value="") as one:
            stc.run(SHA, skip_ai=False)
        self.assertEqual(sorted(c.args[0] for c in one.call_args_list), ["employment", "prior_context"])


class RepeatBar(unittest.TestCase):
    NOW = 1_800_000_000_000
    SENT = {"sent": True, "body": "Quick update: YourProduct is now live in Slack and Microsoft Teams for every team.",
            "ts": NOW - 3 * 86400000}

    def run_filter(self, draft, findings, history):
        with mock.patch.object(pcc, "_now_ms", return_value=self.NOW):
            return pcc.filter_repeat_findings({"verdict": "fail", "findings": findings}, draft, history)

    def test_new_words_about_old_news_pass(self):
        draft = ("Hi PersonJ,\n\nWe launched YourProduct publicly this week and the example below shows how it "
                 "handles recurring operations reporting.\n\nOwner")
        out = self.run_filter(draft, [{"criterion": 1, "draft_phrase": "launched YourProduct"}], [self.SENT])
        self.assertEqual(out["verdict"], "pass")

    def test_sentence_already_sent_blocks(self):
        draft = "Hi PersonJ,\n\nYourProduct is now live in Slack and Microsoft Teams for every team.\n\nOwner"
        out = self.run_filter(draft, [{"criterion": 1, "draft_phrase": "YourProduct is now live"}], [self.SENT])
        self.assertEqual(out["verdict"], "fail")

    def test_short_thanks_passes_repeat_criteria(self):
        draft = "Hi PersonM,\n\nThanks so much, YourProduct is now live in Slack and Microsoft Teams for every team.\n\nBest,\nOwner"
        out = self.run_filter(draft, [{"criterion": 1}, {"criterion": 7}], [self.SENT])
        self.assertEqual(out["verdict"], "pass")

    def test_short_thanks_still_fails_other_criteria(self):
        draft = "Hi PersonM,\n\nThanks for the intro to PersonN.\n\nOwner"
        out = self.run_filter(draft, [{"criterion": 4, "evidence": "no intro happened"}], [self.SENT])
        self.assertEqual(out["verdict"], "fail")

    def test_same_ask_within_14_days_blocks(self):
        draft = "Hi PersonO,\n\nWould you be up for sharing the launch post with your network this week?\n\nOwner"
        out = self.run_filter(draft, [{"criterion": 7}], [self.SENT])
        self.assertEqual(out["verdict"], "fail")

    def test_same_ask_after_14_days_passes(self):
        old = {**self.SENT, "ts": self.NOW - 20 * 86400000}
        draft = "Hi PersonO,\n\nWould you be up for sharing the launch post with your network this week?\n\nOwner"
        out = self.run_filter(draft, [{"criterion": 7}], [old])
        self.assertEqual(out["verdict"], "pass")

    def test_scheduled_send_counts_as_sent(self):
        # Regression case: the first introduction was scheduled (no SENT label, future time)
        # when a reworded second intro with the same ask was staged. Still a real repeat.
        sched = {"sent": False, "from": "the owner <you@company.example>", "ts": self.NOW + 86400000,
                 "body": "Would it be useful to compare project notes and agree on the next steps?"}
        draft = ("Hi PersonP,\n\nOwner here. Would it be useful to compare notes and agree on the "
                 "next steps?\n\nCheers,\nOwner")
        self.assertEqual(self.run_filter(draft, [{"criterion": 1}], [sched])["verdict"], "fail")
        self.assertEqual(self.run_filter(draft, [{"criterion": 7}], [sched])["verdict"], "fail")

    def test_unnumbered_finding_kept(self):
        draft = "Hi PersonO,\n\nSomething new and long enough to count as a real sentence here.\n\nOwner"
        out = self.run_filter(draft, [{"draft_phrase": "x"}], [self.SENT])
        self.assertEqual(out["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
