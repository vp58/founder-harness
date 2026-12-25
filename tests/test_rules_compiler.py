import tempfile
import unittest
from pathlib import Path

from founder_harness.rules_compiler import compile_rules, load_rules_config, write_compiled

ROOT = Path(__file__).resolve().parents[1]


class TestRulesCompiler(unittest.TestCase):
    def test_compile_example_rules_and_drift_check(self) -> None:
        data = load_rules_config(ROOT / "config" / "rules.example.yaml")
        outputs = compile_rules(data)
        self.assertIn("CLAUDE.md", outputs)
        self.assertIn("AGENTS.md", outputs)
        self.assertIn("rules/comms.md", outputs)
        self.assertIn("rules/ops.md", outputs)
        self.assertIn("Hard Send Gate", outputs["CLAUDE.md"])

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            write_compiled(data, out_dir, check_only=False)
            self.assertEqual(write_compiled(data, out_dir, check_only=True), [])
            mine, old = out_dir / "rules/mine.md", out_dir / "rules/gone.md"
            mine.write_text("# mine\n", encoding="utf-8")
            old.write_text(outputs["rules/ops.md"], encoding="utf-8")      # a module that left the rules
            self.assertEqual(write_compiled(data, out_dir, check_only=True), ["rules/gone.md"])
            write_compiled(data, out_dir, check_only=False)
            self.assertEqual((mine.exists(), old.exists()), (True, False))
            (out_dir / "CLAUDE.md").write_text("tampered", encoding="utf-8")
            self.assertEqual(write_compiled(data, out_dir, check_only=True), ["CLAUDE.md"])

    def test_missing_invariant_fails_closed(self) -> None:
        data = load_rules_config(ROOT / "config" / "rules.example.yaml")
        bad = dict(data)
        bad["rules"] = list(data["rules"]) + [
            {"id": "bad-rule", "title": "Bad", "tier": "P0", "statement": "Do something"}
        ]
        with self.assertRaises(ValueError):
            compile_rules(bad)


if __name__ == "__main__":
    unittest.main()
