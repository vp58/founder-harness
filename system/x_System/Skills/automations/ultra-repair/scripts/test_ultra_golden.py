import json
import os
import pwd
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import check


class Proof(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        root = patch.object(check, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        self.gpu = self.root / "gpu.json"
        now = time.time()
        account = "you@personal.example"
        self.data = dict(stdout=json.dumps(dict(device="Tesla T4", sum_squares=sum(i*i for i in range(1024)))),
                         exit_code=0, account=account, runtime=dict(name="runtimes/test", endpoint=None),
                         finished_at=now-2, after=dict(source="server", complete=True, account=account,
                         observed_at=now-1, assignmentsCount=0, runtimes=[]))
        self.gpu.write_text(json.dumps(self.data))

    def row(self, lane, path):
        return dict(lane=lane, status="verified", account_match=True, included_only=True,
                    end_to_end=True, reusable=True, artifact=str(path),
                    **dict.fromkeys(check.PROOFS[lane], True), **check.proof(lane, path))

    def test_recovery_and_skip(self):
        video = self.root / "fixture.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=1280x720:rate=8:duration=4", "-c:v", "mpeg4", str(video)], check=True)
        rows = [self.row("flow", video), self.row("colab", self.gpu)]
        self.assertEqual(check.outstanding(rows), [])
        for status in ("failed", "revoked", "corrected"):
            held = rows + [dict(lane="flow", status=status)]
            self.assertEqual(check.outstanding(held), ["flow"])
            self.assertEqual(check.outstanding(held + rows[:1]), [])
        self.assertEqual(check.outstanding(rows + [dict(rows[1], session_closed=False)]), ["colab"])
        video.write_bytes(b"not video")
        self.assertEqual(check.outstanding(rows), ["flow"])

    def test_capture_and_replay(self):
        row = self.row("colab", self.gpu)
        with patch("check.time.time", return_value=time.time()+86400):
            self.assertTrue(check.valid(row))
            with self.assertRaises(ValueError):
                check.proof("colab", self.gpu)
        self.gpu.write_text(json.dumps(self.data)+" ")
        self.assertFalse(check.valid(row))

    def test_false_proofs(self):
        row = self.row("colab", self.gpu)
        for path in (Path(__file__), self.root / "absent", self.root / "link.json"):
            if path.name == "link.json":
                path.symlink_to(self.gpu)
            self.assertFalse(check.valid(dict(row, artifact=str(path))))
        self.assertFalse(check.valid(dict(row, included_only=1)))
        for change in (dict(stdout="{}"), dict(account="wrong"), dict(after=dict(
                self.data["after"], assignmentsCount=1, runtimes=[self.data["runtime"]]))):
            self.gpu.write_text(json.dumps(dict(self.data, **change)))
            with self.assertRaises(ValueError):
                check.proof("colab", self.gpu)

    def test_inconclusive(self):
        self.assertEqual(check.outstanding([dict(lane="flow", status="account-visible"),
                                          dict(lane="colab", status="installed")]), ["colab", "flow"])

    def test_proof_root_ignores_isolated_home(self):
        expected = Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/Application Support/Harness/ultra-proof"
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            self.assertEqual(check._proof_root(), expected)


if __name__ == "__main__":
    unittest.main()
