#!/usr/bin/env python3
"""Tests for the read-only local Vault routine governor."""
from __future__ import annotations

import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[4]
sys.path.insert(0, str(HERE))

import check_vault_routines as gov  # noqa: E402


class RoutineGovernorTests(unittest.TestCase):
    def test_shipped_goal_driven_skills_pass_and_nothing_is_proposed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            empty = Path(td)
            report = gov.audit_vault(inst_la=empty / "la", repo_la=empty / "repo_la", logs_dir=empty / "logs")
        self.assertEqual(report["scope"], "vault_local_only")
        self.assertFalse(report["product_touched"])
        self.assertTrue(report["read_only"])
        self.assertGreater(report["migrated_total"], 0)
        self.assertEqual([m for m in report["migrated_results"] if not m["passed"]], [])
        self.assertEqual(report["findings"]["missing_goals_or_measures"], [])

    def test_detects_experiment_without_decision_date_and_unapplied_lesson(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skills = root / "x_System/Skills/sample"
            state = skills / "state"
            state.mkdir(parents=True)
            (state / "experiments.jsonl").write_text(
                json.dumps({
                    "hypothesis": "Shorter CTA improves clicks",
                    "baseline": "2%",
                    "changed_variable": "CTA length",
                    "primary_measure": "CTR",
                    "guardrail_measure": "bounce rate",
                    "review_date_or_min_sample": "",
                    "stop_rule": "revert if CTR drops 10%",
                    "result_and_next_decision": "running",
                }) + "\n",
                encoding="utf-8",
            )
            (state / "active-agent-learning.jsonl").write_text(
                json.dumps({
                    "move_id": "m1",
                    "pattern": "wall-of-text",
                    "status": "corrected",
                    "lesson": "keep push under 4 lines",
                }) + "\n",
                encoding="utf-8",
            )
            report = gov.audit_vault(
                vault=root,
                inst_la=root / "la",
                repo_la=root / "repo_la",
                skills_dir=root / "x_System/Skills",
                logs_dir=root / "logs",
            )
            self.assertEqual(len(report["findings"]["experiments_without_decision_date"]), 1)
            self.assertEqual(len(report["findings"]["lessons_not_applied"]), 1)
            self.assertLessEqual(len(report["proposals"]), 3)
            self.assertGreaterEqual(len(report["proposals"]), 1)

    def test_detects_deterministic_monitor_contaminated_with_experiment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            la = root / "la"
            la.mkdir()
            plist_data = {
                "Label": "com.harness.live-page-guard",
                "ProgramArguments": ["/bin/echo", "run bounded experiment"],
            }
            (la / "com.harness.live-page-guard.plist").write_bytes(plistlib.dumps(plist_data))
            res = gov.check_deterministic_boundary(inst_la=la)
            self.assertEqual(len(res), 1)
            self.assertFalse(res[0]["deterministic_preserved"])

    def test_governor_script_contains_no_dash_write_or_plist_mutation_calls(self) -> None:
        src = (HERE / "check_vault_routines.py").read_text(encoding="utf-8")
        self.assertNotIn("launchctl", src)
        self.assertNotIn("write_bytes", src)
        self.assertNotIn("write_text", src)
        self.assertNotIn("\u2014", src)


if __name__ == "__main__":
    unittest.main()
