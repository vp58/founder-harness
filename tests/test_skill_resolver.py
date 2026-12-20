import unittest
from pathlib import Path

from founder_harness.skill_resolver import resolve_skills

ROOT = Path(__file__).resolve().parents[1]


class TestSkillResolver(unittest.TestCase):
    def test_resolves_matching_starter_skills(self) -> None:
        hits = resolve_skills("Triage unread gmail inbox and check slack before replying", ROOT / "skills")
        names = [h.name for h in hits]
        self.assertIn("inbox-triage", names)
        self.assertIn("pre-send-check", names)

    def test_entity_pass_prioritized(self) -> None:
        hits = resolve_skills("Prep for my calendar meeting tomorrow", ROOT / "skills")
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0].name, "meeting-prep")


if __name__ == "__main__":
    unittest.main()
