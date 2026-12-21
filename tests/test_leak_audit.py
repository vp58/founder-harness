"""Security unit tests for the hardened scripts/leak_audit.py scanner."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("leak_audit", REPO_ROOT / "scripts" / "leak_audit.py")
assert SPEC and SPEC.loader
leak_audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(leak_audit)


class LeakAuditSecurityTests(unittest.TestCase):
    def test_missing_directory_fails_closed(self) -> None:
        hits, count = leak_audit.scan_repo(Path("/nonexistent/path/that/does/not/exist"))
        self.assertEqual(count, 0)
        self.assertTrue(any("does not exist" in h for h in hits))

    def test_secrets_are_detected_and_redacted_never_echoed_raw(self) -> None:
        fake_stripe = "_".join(["sk", "live", "ABCDEF1234567890abcd"])
        fake_google = "AI" + "zaSyA1234567890abcdefghijklmnopqrstuv"
        fake_slack_wh = "https://" + "hooks.slack.com/" + "services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX"
        fake_jwt = ".".join(["eyJhbGciOiJIUzI1NiJ9", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", "abc123def456ghi789"])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "leak.txt"
            p.write_text(
                f"a={fake_stripe}\nb={fake_google}\nc={fake_slack_wh}\nd={fake_jwt}\n",
                encoding="utf-8",
            )
            hits, count = leak_audit.scan_repo(Path(tmp))
            self.assertEqual(count, 1)
            joined = "\n".join(hits)
            for rule in ("stripe-key", "google-api-key", "slack-webhook", "jwt-token"):
                self.assertIn(rule, joined)
            for raw_secret in (fake_stripe, fake_google, fake_slack_wh, fake_jwt):
                self.assertNotIn(raw_secret, joined)

    def test_arbitrary_nested_leak_audit_filename_is_not_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / "other" / "leak_audit.py"
            nested.parent.mkdir(parents=True)
            nested.write_text("token = '" + "_".join(["sk", "live", "ABCDEF1234567890abcd"]) + "'\n", encoding="utf-8")
            hits, _ = leak_audit.scan_repo(Path(tmp))
            self.assertTrue(any("stripe-key" in h for h in hits))

    def test_symlink_is_blocked_and_never_followed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            secret_file = Path(outside) / "outside.txt"
            secret_file.write_text("outside secret", encoding="utf-8")
            link = Path(tmp) / "sneaky.txt"
            link.symlink_to(secret_file)
            hits, _ = leak_audit.scan_repo(Path(tmp))
            self.assertTrue(any("symlink-blocked" in h for h in hits))


if __name__ == "__main__":
    unittest.main()
