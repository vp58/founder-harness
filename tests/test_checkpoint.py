import os
import stat
import tempfile
import unittest
from pathlib import Path

from founder_harness.checkpoint import (
    CheckpointRun,
    RetryCapExceeded,
    StepFreezeError,
    run_checkpoint_demo,
)
from founder_harness.cli import main


class TestCheckpointFreeze(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory(prefix="fh-cp-test-")
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)

    def test_freeze_locks_readonly_and_skips_on_retry(self) -> None:
        cp = CheckpointRun("run-001", self.root / "state")
        out = self.root / "artifact.txt"
        calls = {"n": 0}

        def work() -> None:
            calls["n"] += 1
            out.write_text("verified output", encoding="utf-8")

        r1 = cp.run_step("step-1", work, artifacts=[out], verifier=lambda: True, inputs={"v": 1})
        self.assertFalse(r1["skipped"])
        self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o444)

        r2 = cp.run_step("step-1", work, artifacts=[out], verifier=lambda: True, inputs={"v": 1})
        self.assertTrue(r2["skipped"])
        self.assertEqual(r2["reason"], "frozen_valid")
        self.assertEqual(calls["n"], 1)

    def test_verifier_failure_refuses_freeze_fail_closed(self) -> None:
        cp = CheckpointRun("run-002", self.root / "state")
        out = self.root / "draft.md"
        out.write_text("bad citation", encoding="utf-8")

        with self.assertRaises(StepFreezeError):
            cp.freeze("draft", artifacts=[out], verifier=lambda: False, inputs={"id": 42})

        rec = cp.get_step("draft")
        self.assertIsNotNone(rec)
        assert rec is not None
        self.assertEqual(rec.status, "failed")
        self.assertEqual(rec.attempt_count, 1)
        self.assertTrue(bool(stat.S_IMODE(out.stat().st_mode) & stat.S_IWUSR))

    def test_tampered_artifact_detected_and_rerun(self) -> None:
        cp = CheckpointRun("run-003", self.root / "state")
        out = self.root / "report.json"
        out.write_text('{"ok":true}', encoding="utf-8")
        cp.freeze("report", artifacts=[out], inputs={"k": "a"})

        os.chmod(out, 0o644)
        out.write_text('{"ok":false}', encoding="utf-8")
        skip, reason = cp.should_skip("report", inputs={"k": "a"})
        self.assertFalse(skip)
        self.assertIn("artifact_tampered", reason)

    def test_input_change_cascades_thaw_preserving_upstream(self) -> None:
        cp = CheckpointRun("run-004", self.root / "state")
        order = ["extract", "transform", "publish"]
        files = {name: self.root / f"{name}.txt" for name in order}
        for name, p in files.items():
            p.write_text(f"data-{name}", encoding="utf-8")
            cp.freeze(name, artifacts=[p], inputs={"stage": name, "rev": 1})

        # Transform input changes: transform and publish thaw, extract stays frozen
        ran = {"transform": 0}
        cp.run_step(
            "transform",
            lambda: (ran.__setitem__("transform", ran["transform"] + 1), files["transform"].write_text("data-v2")),
            artifacts=[files["transform"]],
            inputs={"stage": "transform", "rev": 2},
            cascade_steps=order,
        )
        self.assertEqual(ran["transform"], 1)
        self.assertEqual(cp.get_step("extract").status, "frozen")  # type: ignore[union-attr]
        self.assertEqual(cp.get_step("transform").status, "frozen")  # type: ignore[union-attr]
        self.assertEqual(cp.get_step("publish").status, "thawed")  # type: ignore[union-attr]
        self.assertEqual(stat.S_IMODE(files["extract"].stat().st_mode), 0o444)
        self.assertTrue(bool(stat.S_IMODE(files["publish"].stat().st_mode) & stat.S_IWUSR))

    def test_retry_cap_raises_structured_escalation(self) -> None:
        cp = CheckpointRun("run-005", self.root / "state", max_attempts=2)
        out = self.root / "bad.txt"
        out.write_text("x", encoding="utf-8")

        with self.assertRaises(StepFreezeError):
            cp.freeze("check", artifacts=[out], verifier=lambda: False)
        with self.assertRaises(RetryCapExceeded) as ctx:
            cp.freeze("check", artifacts=[out], verifier=lambda: False)

        self.assertEqual(ctx.exception.report["attempts"], 2)
        self.assertEqual(ctx.exception.report["status"], "exhausted")
        self.assertTrue(ctx.exception.report["dead_ends"])

    def test_cli_checkpoint_demo_exits_zero(self) -> None:
        self.assertEqual(run_checkpoint_demo(), 0)
        self.assertEqual(main(["checkpoint", "--demo"]), 0)


if __name__ == "__main__":
    unittest.main()
