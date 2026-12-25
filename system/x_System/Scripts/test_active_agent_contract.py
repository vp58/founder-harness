#!/usr/bin/env python3
"""Automated test suite for the Vault active-agent contract and migrated routines.

Uses local fixtures only (zero live YourProduct data, zero outbound sends, zero spend).
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
VAULT = SCRIPTS_DIR.parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

import active_agent_contract as aac  # noqa: E402


class ActiveAgentContractTests(unittest.TestCase):
    def test_golden_fixture_matches_all_expectations(self) -> None:
        data = json.loads(aac.GOLDEN_PATH.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(data["cases"]), 10)
        for case in data["cases"]:
            verdict, reasons = aac.evaluate_run(case["run"])
            self.assertEqual(
                verdict,
                case["expect"],
                f"Case {case['id']} failed: expected {case['expect']}, got {verdict} ({reasons})",
            )

    def test_status_only_pulse_always_fails_and_deterministic_monitor_passes(self) -> None:
        status_only = {
            "job": "example-pulse",
            "routine_type": "goal_driven",
            "outcome_spec": {
                "outcome": "Close open blockers",
                "owner_role": "CEO",
                "primary_measure": "blockers closed per week",
                "review_horizon": "7 days",
                "harm_if_stalled": "launch slips",
            },
            "read_prior_state": True,
            "silent": False,
            "output_text": "Status update: checked 5 trackers, no readiness change.",
            "moves": [],
        }
        v_bad, reasons = aac.evaluate_run(status_only)
        self.assertEqual(v_bad, "fail")
        self.assertTrue(any("status-only" in r for r in reasons))

        det_clear = {
            "job": "deadline-guard",
            "routine_type": "deterministic",
            "has_finding": False,
            "silent": True,
            "output_text": "",
            "experiment": None,
        }
        v_det, det_reasons = aac.evaluate_run(det_clear)
        self.assertEqual(v_det, "pass", det_reasons)

    def test_learning_loop_direct_correction_and_two_run_repeat(self) -> None:
        # 1 ignored run should not yet change playbook
        one_ignored = aac.evaluate_learning_loop([
            {"move_id": "m1", "pattern": "cold-intro", "status": "ignored"}
        ])
        self.assertTrue(one_ignored["valid"])
        self.assertFalse(one_ignored["should_update_playbook"])

        # 2 ignored runs on same pattern triggers playbook update
        two_ignored = aac.evaluate_learning_loop([
            {"move_id": "m1", "pattern": "cold-intro", "status": "ignored"},
            {"move_id": "m2", "pattern": "cold-intro", "status": "ignored", "lesson": "stop proposing cold intros"},
        ])
        self.assertTrue(two_ignored["valid"])
        self.assertTrue(two_ignored["should_update_playbook"])
        self.assertEqual(two_ignored["playbook_updates"][0]["runs"], 2)
        self.assertEqual(two_ignored["playbook_updates"][0]["trigger"], "repeated_ignored")

        # Direct correction updates playbook immediately in 1 run
        corrected = aac.evaluate_learning_loop([
            {"move_id": "m3", "pattern": "cta-surface", "status": "corrected", "lesson": "app only, drop website mockups"}
        ])
        self.assertTrue(corrected["valid"])
        self.assertTrue(corrected["should_update_playbook"])
        self.assertTrue(corrected["playbook_updates"][0]["apply_immediately"])

    def test_proactive_skill_design_contains_shared_contract(self) -> None:
        doc = (VAULT / "x_System/Skills/thinking/proactive-skill-design/SKILL.md").read_text(encoding="utf-8")
        for block in ("Outcome", "Move", "Experiment", "Learning", "Discovery", "Output"):
            self.assertIn(f"**{block}.**", doc)
        for field in ("hypothesis", "baseline", "changed_variable", "primary_measure", "guardrail_measure",
                      "review_date_or_min_sample", "stop_rule", "result_and_next_decision"):
            self.assertIn(f"`{field}`", doc)
        self.assertNotIn("\u2014", doc)

    def test_every_goal_driven_skill_has_a_valid_contract(self) -> None:
        checked = 0
        for path in sorted((VAULT / "x_System/Skills").rglob("SKILL.md")):
            text = path.read_text(encoding="utf-8")
            if not re.search(r"^##\s+Active-agent contract", text, re.I | re.M):
                continue
            if "routine_type: goal_driven" not in text:
                continue
            checked += 1
            self.assertEqual(aac.validate_skill_text(text), [], str(path))
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
