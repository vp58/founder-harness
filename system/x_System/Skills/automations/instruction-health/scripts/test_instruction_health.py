#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("instruction_health", HERE / "instruction_health.py")
h = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(h)


class InstructionHealthTest(unittest.TestCase):
    def test_dead_path_finds_only_explicit_local_reference(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "SKILL.md"
            source.write_text("Use `x_System/Skills/missing/SKILL.md`. Ignore `https://example.com/a`.\n")
            old = h.VAULT
            h.VAULT = root
            try:
                got = h.dead_paths([source])
            finally:
                h.VAULT = old
            self.assertEqual([x["target"] for x in got], ["x_System/Skills/missing/SKILL.md"])

    def test_existing_path_is_not_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "x_System").mkdir()
            (root / "x_System/ok.md").write_text("ok")
            source = root / "SKILL.md"
            source.write_text("Read `x_System/ok.md`.\n")
            old = h.VAULT
            h.VAULT = root
            try:
                self.assertEqual(h.dead_paths([source]), [])
            finally:
                h.VAULT = old

    def test_templates_optional_credentials_and_outputs_are_not_reported(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "SKILL.md"
            source.write_text(
                "Read `x_System/Assistant/daily/YYYY-MM-DD.md`.\n"
                "If `x_System/Credentials/key.txt` exists, use it.\n"
                "Generate `Efforts/report.md`.\n"
            )
            old = h.VAULT
            h.VAULT = root
            try:
                self.assertEqual(h.dead_paths([source]), [])
            finally:
                h.VAULT = old

    def test_model_result_needs_json_array(self):
        units = {"rule:new": "Never send without approval.", "rule:old": "Send automatically."}
        got = h.model_review(["rule:new"], units, runner=lambda _p: '[{"changed":"rule:new","conflicts_with":"rule:old","changed_quote":"Never send","existing_quote":"Send automatically","reason":"opposite actions"}]')
        self.assertEqual(got[0]["conflicts_with"], "rule:old")

    def test_unchanged_finding_waits_a_day(self):
        item = {"kind": "dead_path", "source": "a", "line": 1, "target": "x_System/no.md", "quote": "q"}
        state = {"last_findings": {}}
        self.assertEqual(len(h.should_alert([item], state)), 1)
        self.assertEqual(h.should_alert([item], state), [])

    def test_no_alert_mode_does_not_mark_finding_alerted(self):
        item = {"kind": "dead_path", "source": "a", "line": 1, "target": "x_System/no.md", "quote": "q"}
        state = {"last_findings": {}}
        self.assertEqual(h.should_alert([item], state, mark_alerted=False), [])
        self.assertEqual(state["last_findings"][h.finding_key(item)]["last_alerted"], 0)


if __name__ == "__main__":
    unittest.main()

