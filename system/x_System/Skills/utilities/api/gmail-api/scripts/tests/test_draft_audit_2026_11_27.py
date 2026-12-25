"""Gmail draft regression tests.

1. Retry transient gws failures when reading thread history so the guard
   can distinguish temporary errors from persistent read failures.
2. Addresses with & and = (Substack reply addresses) are parsed whole.
Both keep fail-closed behavior: a read that never succeeds still refuses.
"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import create_html_draft as chd  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "comms/outbound-consistency/scripts"))
import employment_check  # noqa: E402
import relationship_check  # noqa: E402

SUBSTACK = "reply+2kq9x&p=181&s=9&u=person@example.com"


class GwsReadRetry(unittest.TestCase):
    def setUp(self):
        self.sleep = mock.patch.object(chd, "_gws_sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()

    def test_transient_failure_then_success(self):
        calls = [subprocess.CompletedProcess([], 78, "", "system_credential_unavailable"),
                 subprocess.CompletedProcess([], 0, '{"messages": []}', "")]
        with mock.patch.object(chd.subprocess, "run", side_effect=calls) as run:
            self.assertEqual(chd._gws_json("work", ["messages", "list"]), {"messages": []})
        self.assertEqual(run.call_count, 2)

    def test_persistent_failure_still_fails_closed(self):
        bad = subprocess.CompletedProcess([], 78, "", "system_credential_unavailable")
        with mock.patch.object(chd.subprocess, "run", return_value=bad) as run:
            self.assertIsNone(chd._gws_json("work", ["messages", "list"]))
        self.assertEqual(run.call_count, chd._GWS_READ_ATTEMPTS)
        with mock.patch.object(chd.subprocess, "run", return_value=bad):
            msg = chd.thread_reply_guard("work", "someone@example.org", "", "")
        self.assertIn("FAIL CLOSED", msg)

    def test_timeout_is_retried(self):
        calls = [subprocess.TimeoutExpired("gws", 90), subprocess.CompletedProcess([], 0, "{}", "")]
        with mock.patch.object(chd.subprocess, "run", side_effect=calls):
            self.assertEqual(chd._gws_json("work", ["messages", "get"]), {})


class AmpersandAddresses(unittest.TestCase):
    def test_draft_tool_keeps_whole_address(self):
        self.assertEqual(chd._addr_list(f"Andy <{SUBSTACK}>"), [SUBSTACK])

    def test_employment_and_relationship_checks_keep_whole_address(self):
        self.assertEqual(employment_check.EMAIL_RE.findall(f"<{SUBSTACK}>"), [SUBSTACK])
        self.assertEqual(relationship_check.EMAIL_RE.findall(f"<{SUBSTACK}>"), [SUBSTACK])


if __name__ == "__main__":
    unittest.main()
