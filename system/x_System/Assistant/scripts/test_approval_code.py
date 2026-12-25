import datetime as dt, unittest, importlib.util, pathlib, json, tempfile, subprocess, sys
spec = importlib.util.spec_from_file_location("ac", pathlib.Path(__file__).with_name("approval_code.py"))
ac = importlib.util.module_from_spec(spec); spec.loader.exec_module(ac)
NOW = dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc)

def rec(code, status, days_ago):
    return {"code": code, "status": status, "issued_at": (NOW - dt.timedelta(days=days_ago)).isoformat()}

class T(unittest.TestCase):
    def test_active_blocked(self):
        self.assertNotIn("23", ac.available_codes({"approvals": [rec("23", "active", 2)]}, NOW))
    def test_recent_redeemed_blocked(self):
        self.assertNotIn("23", ac.available_codes({"approvals": [rec("23", "redeemed", 0.4)]}, NOW))
    def test_recent_expired_blocked(self):
        self.assertNotIn("18", ac.available_codes({"approvals": [rec("18", "expired", 1)]}, NOW))
    def test_old_redeemed_reusable(self):
        self.assertIn("23", ac.available_codes({"approvals": [rec("23", "redeemed", 30)]}, NOW))

    # Check that stale active codes and recently issued codes cannot
    # exhaust the approval code pool and block jobs.
    def test_dec9_exhaustion_still_issues(self):
        approvals = [rec(f"{n:02d}", "active", 37) for n in range(10, 60)]
        approvals += [rec(f"{n:02d}", "redeemed", 3 + (n % 10)) for n in range(60, 100)]
        data = {"approvals": approvals}
        code = ac.pick_code(data, NOW)
        self.assertTrue(10 <= int(code) <= 99)
        self.assertEqual(ac.expire_stale(data, NOW).__len__(), 50)
        self.assertTrue(all(a["status"] != "active" for a in approvals[:50]))
    def test_stale_active_never_redeemable(self):
        self.assertFalse(ac._is_live(rec("44", "active", 8), NOW))
        self.assertTrue(ac._is_live(rec("44", "active", 6), NOW))
    def test_live_code_never_reused(self):
        approvals = [rec(f"{n:02d}", "redeemed", 0.5) for n in range(10, 99)] + [rec("99", "active", 1)]
        with self.assertRaises(SystemExit) as cm:
            ac.pick_code({"approvals": approvals}, NOW)
        self.assertIn("Unblock", str(cm.exception))
    def test_48h_floor_and_lru_fallback(self):
        approvals = [rec(f"{n:02d}", "redeemed", 1) for n in range(10, 100)]
        approvals[5] = rec("15", "redeemed", 9)
        approvals[6] = rec("16", "redeemed", 4)
        self.assertEqual(ac.pick_code({"approvals": approvals}, NOW), "15")
    def test_preferred_before_fallback(self):
        approvals = [rec(f"{n:02d}", "redeemed", 5) for n in range(10, 99)]
        self.assertEqual(ac.pick_code({"approvals": approvals}, NOW), "99")
    def test_corrupt_ledger_is_loud(self):
        with tempfile.TemporaryDirectory() as d:
            ac.STATE = pathlib.Path(d) / "state.json"
            ac.STATE.write_text("{not json")
            with self.assertRaises(SystemExit) as cm:
                ac.load_state()
            self.assertIn("unreadable", str(cm.exception))
    def test_issue_redeem_single_use_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            ac.STATE_DIR = pathlib.Path(d); ac.STATE = ac.STATE_DIR / "state.json"; ac.LOCK = ac.STATE_DIR / "state.lock"
            m = pathlib.Path(d) / "m.txt"; m.write_text("Test item: a sample note\nNow: note says A\nAfter: note says B\nWhy: the test needs a clear manifest to issue\nAgainst: none, it is a test\nIf no: nothing changes\n")
            import io, contextlib
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ac.issue(str(m), "test")
                ac.issue(str(m), "test")  # same manifest returns the same live code
            first, second = out.getvalue().split()
            self.assertEqual(first, second)
            with contextlib.redirect_stdout(io.StringIO()):
                ac.redeem(first)
            with self.assertRaises(SystemExit):
                ac.redeem(first)



class ClarityGate(unittest.TestCase):
    """Rule approval-asks-stand-alone."""
    def test_unclear_manifest_refused(self):
        with tempfile.TemporaryDirectory() as d:
            ac.STATE_DIR = pathlib.Path(d); ac.STATE = ac.STATE_DIR / "state.json"; ac.LOCK = ac.STATE_DIR / "state.lock"
            m = pathlib.Path(d) / "m.txt"
            m.write_text("Live page change\nPage: https://company.example/x/\nNow: publish\nChange: categories:43,44\nReason: blog rule\n")
            with self.assertRaises(SystemExit) as cm:
                ac.issue(str(m), "test")
            self.assertIn("REFUSED", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
