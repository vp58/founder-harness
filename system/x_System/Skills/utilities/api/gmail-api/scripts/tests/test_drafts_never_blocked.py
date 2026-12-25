"""Creating a Gmail draft and sending an email are separate operations.
Draft creation does not authorize delivery.

create_html_draft.py turns every send-time check into a warning by default and
still writes the draft. --strict-gates keeps the old refusal. The send itself
stays fail closed (send_time_checks.py, tested in outbound-consistency).
"""
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import create_html_draft as chd  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "comms/outbound-consistency/scripts"))
import product_contact_screen  # noqa: E402


def run(strict, screen_result, thread_guard=""):
    body = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    body.write("Hi Sam,\n\nYourProduct can help your team with this.\n\nThanks,\n\nOwner\n")
    body.close()
    argv = ["create_html_draft.py", "--account", "work", "--from", "you@company.example",
            "--to", "sam@example.org", "--subject", "Hello", "--body-file", body.name,
            "--new-thread-reason", "test", "--no-hubspot-bcc-reason", "test",
            "--skip-voice-judge-reason", "test"]
    if strict:
        argv.append("--strict-gates")
    chd.GATE_WARNINGS.clear()
    chd.STRICT_GATES = False
    err = io.StringIO()
    with mock.patch.object(product_contact_screen, "screen_bounded", return_value=screen_result), \
            mock.patch.object(chd, "thread_reply_guard", return_value=thread_guard), \
            mock.patch.object(chd, "predraft_history_gate", return_value=""), \
            mock.patch.object(chd, "resolve_people_draft", return_value=("", []), create=True), \
            mock.patch.object(sys, "argv", argv), \
            mock.patch.object(chd, "create_or_update_draft", side_effect=SystemExit(99)), \
            mock.patch("sys.stderr", err):
        try:
            chd.main()
        except SystemExit as e:
            return e.code, err.getvalue()
    return 0, err.getvalue()


TIMEOUT = {"verdict": "error", "category": "screen timeout", "reason": "did not finish"}
SUPPRESS = {"verdict": "suppress", "category": "competitor", "reason": "x", "evidence": []}


class DraftsNeverBlocked(unittest.TestCase):
    def tearDown(self):
        chd.STRICT_GATES = False

    def test_screen_timeout_still_creates_draft(self):
        code, err = run(False, TIMEOUT)
        self.assertEqual(code, 99)  # reached the Gmail write
        self.assertIn("fix this before the owner sends", err)
        self.assertEqual([w["code"] for w in chd.GATE_WARNINGS], [11])

    def test_screen_suppress_warns_not_blocks(self):
        code, _ = run(False, SUPPRESS)
        self.assertEqual(code, 99)
        self.assertEqual([w["code"] for w in chd.GATE_WARNINGS], [10])

    def test_unreadable_history_warns_not_blocks(self):
        code, _ = run(False, {"verdict": "contact"},
                      thread_guard="could not read prior history with sam@example.org; FAIL CLOSED.")
        self.assertEqual(code, 99)
        self.assertEqual([w["code"] for w in chd.GATE_WARNINGS], [6])

    def test_strict_mode_still_refuses(self):
        self.assertEqual(run(True, TIMEOUT)[0], 11)
        self.assertEqual(run(True, SUPPRESS)[0], 10)

    def test_env_strict(self):
        with mock.patch.dict(os.environ, {"CREATE_DRAFT_STRICT_GATES": "1"}):
            import importlib
            m = importlib.reload(chd)
            try:
                self.assertTrue(m.STRICT_GATES)
            finally:
                os.environ.pop("CREATE_DRAFT_STRICT_GATES", None)
                importlib.reload(chd)


if __name__ == "__main__":
    unittest.main()
