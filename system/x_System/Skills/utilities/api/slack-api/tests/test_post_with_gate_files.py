"""Offline tests for approved Slack file attachments (no network, no sends)."""
import importlib.machinery
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT.parent


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


pwg = _load("pwg_files_test", ROOT / "scripts" / "post_with_gate.py")
ra = _load("ra_files_test", API / "discord-api" / "scripts" / "request_approval.py")


def _approval(tmp_path, text, manifest):
    data = {"approved": True, "operation": "post", "channel": "C1", "thread_ts": "1.2",
            "text_sha256": pwg.sha256_text(text)}
    if manifest:
        data["files"] = manifest
        data["payload_sha256"] = ra.slack_payload_sha(text, manifest)
    p = tmp_path / "approval.json"
    p.write_text(json.dumps(data))
    return p


class ApprovedFiles(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_payload_sha_parity(self):
        f = self.tmp / "v.mp4"
        f.write_bytes(b"video-bytes")
        manifest = ra.slack_file_manifest([str(f)])
        files = pwg.load_attachment_files([str(f)])
        assert manifest == [m for (_, _, m) in files]
        assert ra.slack_payload_sha("hi", manifest) == pwg.payload_sha256("hi", manifest)
        assert ra.slack_payload_sha("hi", []) == pwg.sha256_text("hi")
        assert pwg.payload_sha256("hi", manifest) != pwg.sha256_text("hi")

    def test_matching_files_pass(self):
        f = self.tmp / "v.mp4"
        f.write_bytes(b"abc")
        files = pwg.load_attachment_files([str(f)])
        ap = _approval(self.tmp, "hi", [m for (_, _, m) in files])
        pwg.enforce_file_approval(str(ap), "hi", files)

    def test_changed_bytes_block(self):
        f = self.tmp / "v.mp4"
        f.write_bytes(b"abc")
        ap = _approval(self.tmp, "hi", [m for (_, _, m) in pwg.load_attachment_files([str(f)])])
        f.write_bytes(b"abd")
        with self.assertRaises(pwg.BlockedSend) as e:
            pwg.enforce_file_approval(str(ap), "hi", pwg.load_attachment_files([str(f)]))
        assert e.exception.exit_code == pwg.EXIT_APPROVAL

    def test_unapproved_file_blocks(self):
        f = self.tmp / "v.mp4"
        f.write_bytes(b"abc")
        ap = _approval(self.tmp, "hi", [])
        with self.assertRaises(pwg.BlockedSend):
            pwg.enforce_file_approval(str(ap), "hi", pwg.load_attachment_files([str(f)]))

    def test_approved_file_missing_at_send_blocks(self):
        f = self.tmp / "v.mp4"
        f.write_bytes(b"abc")
        ap = _approval(self.tmp, "hi", [m for (_, _, m) in pwg.load_attachment_files([str(f)])])
        with self.assertRaises(pwg.BlockedSend):
            pwg.enforce_file_approval(str(ap), "hi", [])

    def test_marker_watcher_passes_files(self):
        mw = _load("mw_files_test", ROOT.parents[3] / "Assistant" / "discord-gateway" / "marker-watcher.py")
        pending = {"slack": {"channel": "C1", "text": "hi", "thread_ts": "1.2",
                             "token_keychain_account": "slack-user-token",
                             "files": ["/a/v1.mp4", "/a/v2.mp4"]},
                   "gate_json": "g", "approval_json": "a"}
        cmd = mw.build_post_with_gate_cmd(pending, {})
        assert cmd.count("--file") == 2 and "/a/v2.mp4" in cmd


if __name__ == "__main__":
    unittest.main()
