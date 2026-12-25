"""Batch card release hold: request_batch_approval.py --not-before.

    python3 -m unittest test_batch_card_hold
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[5] / "Assistant/discord-gateway"))      # batch_release.py
import request_approval as ra  # noqa: E402
import request_batch_approval as rba  # noqa: E402


class BatchCardHold(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pending = self.tmp / "pending"
        self.batches = self.tmp / "batches"
        self.pending.mkdir()
        self.members = []
        for i in range(3):
            full = (f"{i + 1:x}" * 64)[:64]
            (self.pending / f"{full[:12]}.json").write_text(json.dumps({"full_sha": full, "operation": "gmail_send"}))
            self.members.append(full[:12])
        (self.tmp / "manifest.txt").write_text("three emails, word for word\n")
        (self.tmp / "summary.txt").write_text("**Test batch**\n")
        (self.tmp / "members.txt").write_text("\n".join(self.members) + "\n")
        self.posted = []

        def fake_post(channel, chunks, sha):
            self.posted.append("\n".join(chunks))
            return ["111"], "222"

        self.patches = [mock.patch.object(ra, "PENDING_DIR", self.pending),
                        mock.patch.object(rba, "BATCHES_DIR", self.batches),
                        mock.patch.object(ra, "post_card_atomically", fake_post)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def run_card(self, *extra):
        argv = ["request_batch_approval.py", "--channel-id", "1", "--manifest-file", str(self.tmp / "manifest.txt"),
                "--summary-file", str(self.tmp / "summary.txt"), "--members-file", str(self.tmp / "members.txt"),
                *extra]
        with mock.patch.object(sys, "argv", argv), mock.patch("builtins.print"):
            return rba.main()

    def clear_anchors(self):
        for m in self.members:
            p = self.pending / f"{m}.json"
            d = json.loads(p.read_text())
            for k in list(d):
                if k.startswith("discord_"):
                    d.pop(k)
            p.write_text(json.dumps(d))

    def record(self):
        return json.loads(next(self.batches.glob("*.json")).read_text())

    def test_hold_is_recorded_and_shown(self):
        self.assertEqual(self.run_card("--not-before", "2026-12-09T09:45:00-05:00"), 0)
        self.assertEqual(self.record()["not_before"], "2026-12-09T09:45:00-05:00")
        self.assertIn("HOLD until Wed Dec 9, 9:45 AM ET", self.posted[-1])
        self.assertEqual(len(self.record()["members"]), 3)

    def test_members_keep_file_order(self):
        self.run_card("--not-before", "2026-12-09T09:45:00-05:00")
        self.assertEqual([m[:12] for m in self.record()["members"]], self.members)

    def test_rerun_keeps_the_hold(self):
        self.run_card("--not-before", "2026-12-09T09:45:00-05:00")
        self.clear_anchors()
        self.assertEqual(self.run_card(), 0)  # moved or repaired card, no flag passed
        self.assertEqual(self.record()["not_before"], "2026-12-09T09:45:00-05:00")
        self.assertIn("HOLD until", self.posted[-1])

    def test_no_hold_means_no_line(self):
        self.run_card()
        self.assertNotIn("not_before", self.record())
        self.assertNotIn("HOLD until", self.posted[-1])

    def test_time_without_offset_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_card("--not-before", "2026-12-09T09:45:00")
        self.assertEqual(self.posted, [])

    def test_unreadable_time_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_card("--not-before", "Wednesday morning")
        self.assertEqual(self.posted, [])


if __name__ == "__main__":
    unittest.main()
