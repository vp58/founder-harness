import tempfile
import unittest
from pathlib import Path

from founder_harness.approval_gate import ApprovalGate, GateBlockedError, OutboundDraft


class TestApprovalGate(unittest.TestCase):
    def test_sha_pinned_happy_path_and_replay_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate = ApprovalGate(Path(tmp))
            draft = OutboundDraft(
                channel="email",
                recipients=("alex@acme.example",),
                subject="Q1 follow-up",
                body="Agenda attached for Thursday.",
            )
            rec = gate.stage(draft)
            self.assertEqual(rec.status, "pending")

            # Unapproved execution must fail closed
            with self.assertRaises(GateBlockedError):
                gate.execute(draft, approved_sha=rec.sha, sender=lambda d: {"ok": True})

            gate.approve(rec.sha, approver="founder")
            sent = gate.execute(
                draft,
                approved_sha=rec.sha,
                sender=lambda d: {"id": "msg_1", "labels": ["SENT"]},
                verifier=lambda r: "SENT" in r["labels"],
            )
            self.assertEqual(sent.status, "executed")
            self.assertTrue(sent.receipt["verified"])

            # Replay must fail closed
            with self.assertRaises(GateBlockedError):
                gate.execute(draft, approved_sha=rec.sha, sender=lambda d: {"id": "msg_2"})

    def test_tampered_bytes_after_approval_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate = ApprovalGate(Path(tmp))
            draft = OutboundDraft("email", ("vendor@acme.example",), "Quote", "Please clarify pricing.")
            rec = gate.stage(draft)
            gate.approve(rec.sha, approver="founder")

            tampered = OutboundDraft("email", ("vendor@acme.example",), "Quote", "We accept pricing.")
            with self.assertRaises(GateBlockedError):
                gate.execute(tampered, approved_sha=rec.sha, sender=lambda d: {"ok": True})

    def test_failed_live_readback_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate = ApprovalGate(Path(tmp))
            draft = OutboundDraft("email", ("sam@acme.example",), "Intro", "Hello Sam.")
            rec = gate.stage(draft)
            gate.approve(rec.sha, approver="founder")

            with self.assertRaises(GateBlockedError):
                gate.execute(
                    draft,
                    approved_sha=rec.sha,
                    sender=lambda d: {"labels": ["DRAFT"]},
                    verifier=lambda r: "SENT" in r["labels"],
                )


if __name__ == "__main__":
    unittest.main()
