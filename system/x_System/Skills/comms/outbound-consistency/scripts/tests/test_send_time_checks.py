"""send_time_checks: checks a card did not clear at staging re-run at the tap,
fail closed. A Gmail draft does not count as a send. Sending stays gated."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import send_time_checks as stc  # noqa: E402

SHA = "a" * 64
CTX = {"account": "work", "to": "sam@example.org", "cc": "", "subject": "Hi",
       "body": "Hi Sam", "thread_id": "", "topic": ""}


class SendTimeChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(stc, "RECORD_DIR", Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_no_record_passes(self):
        self.assertEqual(stc.run(SHA), (True, []))

    def test_nothing_owed_passes(self):
        stc.write(SHA, [], CTX)
        self.assertTrue(stc.record_path(SHA).exists())
        self.assertEqual(stc.run(SHA), (True, []))

    def test_missing_record_for_recorded_card_blocks(self):
        gw = Path(self.tmp.name) / "gw"
        (gw / "pending").mkdir(parents=True)
        (gw / "pending" / f"{SHA[:12]}.json").write_text('{"send_time_checks_recorded": true}')
        with mock.patch.object(stc, "GATEWAY", gw):
            ok, fails = stc.run(SHA)
        self.assertFalse(ok)
        self.assertIn("missing", fails[0])

    def test_missing_record_for_old_card_passes(self):
        gw = Path(self.tmp.name) / "gw"
        (gw / "pending").mkdir(parents=True)
        (gw / "pending" / f"{SHA[:12]}.json").write_text('{"operation": "gmail_send"}')
        with mock.patch.object(stc, "GATEWAY", gw):
            self.assertEqual(stc.run(SHA), (True, []))

    def test_owed_check_that_fails_blocks(self):
        stc.write(SHA, ["employment"], CTX)
        with mock.patch.object(stc, "_one", return_value="left the company"):
            ok, fails = stc.run(SHA)
        self.assertFalse(ok)
        self.assertIn("employment", fails[0])

    def test_owed_check_that_passes_allows(self):
        stc.write(SHA, ["employment", "prior_context"], CTX)
        with mock.patch.object(stc, "_one", return_value=""):
            self.assertEqual(stc.run(SHA), (True, []))

    def test_crash_blocks(self):
        stc.write(SHA, ["relationship"], CTX)
        with mock.patch.object(stc, "_one", side_effect=RuntimeError("keychain busy")):
            ok, fails = stc.run(SHA)
        self.assertFalse(ok)
        self.assertIn("could not run", fails[0])

    def test_unreadable_record_blocks(self):
        stc.write(SHA, ["employment"], CTX)
        stc.record_path(SHA).write_text("{not json")
        self.assertFalse(stc.run(SHA)[0])

    def test_dnc_error_and_suppress_block(self):
        rec = dict(CTX, subject="YourProduct", body="YourProduct helps")
        fake = mock.Mock()
        for verdict in ("error", "suppress"):
            fake.screen_bounded.return_value = {"verdict": verdict, "category": "c", "reason": "r"}
            with mock.patch.object(stc, "_load", return_value=fake):
                self.assertIn(verdict, stc._one("dnc", rec))
        fake.screen_bounded.return_value = {"verdict": "contact"}
        with mock.patch.object(stc, "_load", return_value=fake):
            self.assertEqual(stc._one("dnc", rec), "")

    def test_unknown_check_rejected(self):
        with self.assertRaises(ValueError):
            stc.write(SHA, ["employmnet"], CTX)

    def test_append_dnc(self):
        stc.write(SHA, [], CTX)
        self.assertTrue(stc.append(SHA, "dnc"))
        with mock.patch.object(stc, "_one", return_value="suppress"):
            self.assertFalse(stc.run(SHA)[0])
        self.assertFalse(stc.append("b" * 64, "dnc"))

    def test_dnc_skips_non_dash_and_internal(self):
        self.assertEqual(stc._one("dnc", CTX), "")
        self.assertEqual(stc.external("a@company.example, person@example.com"), ["person@example.com"])
        self.assertEqual(stc.external("reply+2k&p=person@example.com"), ["reply+2k&p=person@example.com"])


class Preclear(unittest.TestCase):
    """A check the card still owes can be run ahead of the tap. Only a
    pass is recorded, it expires, and a failure keeps the send refused."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = mock.patch.object(stc, "RECORD_DIR", Path(self.tmp.name))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_pass_is_recorded_and_the_send_no_longer_reruns_it(self):
        stc.write(SHA, ["prior_context", "dnc"], CTX)
        with mock.patch.object(stc, "_one", return_value="") as one:
            res = stc.preclear(SHA)
        self.assertEqual(res["still_owed"], [])
        self.assertEqual(sorted(res["cleared"]), ["dnc", "prior_context"])
        self.assertEqual(one.call_args.kwargs["dnc_budget_sec"], 1500)
        with mock.patch.object(stc, "_one", return_value="would fail") as one:
            self.assertEqual(stc.run(SHA), (True, []))
        one.assert_not_called()

    def test_failure_stays_owed_and_still_blocks(self):
        stc.write(SHA, ["prior_context", "dnc"], CTX)
        with mock.patch.object(stc, "_one", side_effect=lambda c, r, **k: "" if c == "dnc" else "already shared"):
            res = stc.preclear(SHA)
        self.assertEqual(res["still_owed"], ["prior_context"])
        self.assertEqual(res["cleared"], ["dnc"])
        with mock.patch.object(stc, "_one", return_value="already shared"):
            ok, fails = stc.run(SHA)
        self.assertFalse(ok)
        self.assertIn("prior_context", fails[0])

    def test_crash_stays_owed(self):
        stc.write(SHA, ["prior_context"], CTX)
        with mock.patch.object(stc, "_one", side_effect=RuntimeError("boom")):
            res = stc.preclear(SHA)
        self.assertEqual(res["still_owed"], ["prior_context"])
        self.assertIn("could not run", res["failures"][0])

    def test_old_preclear_is_owed_again(self):
        import json
        stc.write(SHA, ["prior_context"], CTX)
        with mock.patch.object(stc, "_one", return_value=""):
            stc.preclear(SHA)
        path = stc.record_path(SHA)
        rec = json.loads(path.read_text())
        rec["cleared"][0]["at"] = "2026-01-01T00:00:00+00:00"
        path.write_text(json.dumps(rec))
        with mock.patch.object(stc, "_one", return_value="stale and failing") as one:
            ok, fails = stc.run(SHA)
        self.assertFalse(ok)
        one.assert_called_once()

    def test_unreadable_preclear_date_is_owed_again(self):
        import json
        stc.write(SHA, [], CTX)
        path = stc.record_path(SHA)
        rec = json.loads(path.read_text())
        rec["cleared"] = [{"check": "dnc", "at": "not a date", "by": "preclear"}]
        path.write_text(json.dumps(rec))
        with mock.patch.object(stc, "_one", return_value="refused"):
            ok, _ = stc.run(SHA)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
