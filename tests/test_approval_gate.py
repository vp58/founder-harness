import tempfile
import unittest
from pathlib import Path

from founder_harness.approval_gate import ApprovalGate, GateBlockedError, OutboundDraft


class TestApprovalGate(unittest.TestCase):
    def test_the_channel_counts_as_written(self) -> None:
        make = lambda channel: OutboundDraft(channel=channel, recipients=("alex@acme.example",), subject="s", body="b").sha256()
        self.assertNotEqual(make("Email"), make("email"))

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
            with self.assertRaises(GateBlockedError):      # staging the same words again is no way around it
                gate.stage(draft)
            self.assertEqual(gate.stage(draft, send_again=True).status, "pending")

    def test_a_sent_draft_keeps_its_record_and_an_amount_has_whole_cents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate = ApprovalGate(Path(tmp))
            draft = OutboundDraft("email", ("sam@acme.example",), "Intro", "Hello Sam.", spend_usd=10.1)
            sha = gate.stage(draft).sha
            gate.approve(sha, approver="founder")
            gate.execute(draft, approved_sha=sha, sender=lambda d: {"id": "1"})
            with self.assertRaises(GateBlockedError):
                gate.void(sha, "start over")
            with self.assertRaises(GateBlockedError):
                gate.stage(draft)
            for amount in (10.001, float("nan"), float("inf")):
                with self.assertRaises(GateBlockedError):
                    gate.stage(OutboundDraft("email", ("sam@acme.example",), "Intro", "Hello Sam.", spend_usd=amount))

    def test_tampered_bytes_after_approval_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate = ApprovalGate(Path(tmp))
            draft = OutboundDraft("email", ("vendor@acme.example",), "Quote", "Please clarify pricing.")
            rec = gate.stage(draft)
            gate.approve(rec.sha, approver="founder")

            tampered = OutboundDraft("email", ("vendor@acme.example",), "Quote", "We accept pricing.")
            with self.assertRaises(GateBlockedError):
                gate.execute(tampered, approved_sha=rec.sha, sender=lambda d: {"ok": True})

    def test_one_approval_sends_once_even_with_two_workers_or_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gate, sent = ApprovalGate(Path(tmp)), []
            draft = OutboundDraft("email", ("sam@acme.example",), "Intro", "Hello Sam.")
            sha = gate.stage(draft).sha
            gate.approve(sha, approver="founder")

            def slow(d):
                sent.append(1)
                with self.assertRaises(GateBlockedError):      # a second worker, while the first is still sending
                    gate.execute(draft, approved_sha=sha, sender=lambda x: sent.append(2))
                raise OSError("cut off")

            with self.assertRaises(OSError):
                gate.execute(draft, approved_sha=sha, sender=slow)
            for again in (lambda: gate.execute(draft, approved_sha=sha, sender=slow), lambda: gate.approve(sha, "founder"), lambda: gate.stage(draft)):
                with self.assertRaises(GateBlockedError):
                    again()
            self.assertEqual(sent, [1])
            gate.void(sha, "checked: it did not arrive")
            gate.stage(draft)
            gate.approve(sha, approver="founder")
            self.assertEqual(gate.execute(draft, approved_sha=sha, sender=lambda d: {"id": "2"}).status, "executed")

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
