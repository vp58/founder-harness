"""Regression tests verifying thread replies before claiming someone has not replied."""
import importlib.util, os, sys, unittest
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "waiting_claim_guard.py"
spec = importlib.util.spec_from_file_location("wcg", P); g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)

ASK = "https://yourcompany.slack.com/archives/C0000000001/p1000000000000003"
THREAD = [  # Sample recap thread with realistic timestamps
    {"ts": "1000000000.000001", "user": "U0EXJAE000", "text": "Daily recap"},
    {"ts": "1000000000.000002", "user": "U0000000000", "text": "Please adjust the file format"},
    {"ts": "1000000000.000003", "user": "U0000000000", "text": "Same for the second item"},
    {"ts": "1000000000.000004", "user": "U0EXJAE000", "text": "Hi Owner, I've updated both items."},
]

class RecapReplay(unittest.TestCase):
    def test_stale_claim_caught(self):
        r = g.check(f"- Alex has not replied yet on the updates. [thread]({ASK})", lambda c, t: THREAD)
        self.assertEqual(r["exit"], 2); self.assertEqual(r["results"][0]["reply_ts"], "1000000000.000004")

    def test_true_claim_passes(self):
        r = g.check(f"- No reply from Alex yet. [thread]({ASK})", lambda c, t: THREAD[:3])
        self.assertEqual(r["exit"], 0)

    def test_unsourced_claim_fails_closed(self):
        self.assertEqual(g.check("- Alex has not replied yet.", lambda c, t: [])["exit"], 3)

    def test_unreadable_source_fails_closed(self):
        def boom(c, t): raise TimeoutError()
        self.assertEqual(g.check(f"- waiting on Alex [t]({ASK})", boom)["exit"], 3)

    def test_owner_owes_lines_ignored(self):
        self.assertEqual(g.check("- Re: YourProduct from x. Waiting on your reply (Gmail YourCompany)", lambda c, t: [])["claims"], 0)

    @unittest.skipUnless(os.environ.get("LIVE"), "set LIVE=1 to read the real Slack thread")
    def test_live_recap_thread(self):
        self.assertEqual(g.check(f"- Alex has not replied yet [t]({ASK})")["exit"], 2)

if __name__ == "__main__":
    unittest.main()
