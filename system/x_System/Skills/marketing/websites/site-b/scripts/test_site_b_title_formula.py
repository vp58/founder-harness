"""Offline tests: the title modifier can never be defaulted."""
import unittest
from site_b_title_formula import build_title, check_title, modifier_volume

GLEAN = [{"keyword": "glean alternatives", "volume": 300},
         {"keyword": "glean alternatives for enterprise search", "volume": 70},
         {"keyword": "best alternatives to glean for enterprise search", "volume": 20}]
BARDEEN = [{"keyword": "bardeen alternatives", "volume": 10}]


class TitleFormula(unittest.TestCase):
    def test_plain_without_evidence(self):
        self.assertEqual(build_title(6, "Bardeen", BARDEEN, "for Small Business"), ("6 Best Bardeen Alternatives", 0))

    def test_no_modifier_is_plain(self):
        self.assertEqual(build_title(6, "Bardeen", BARDEEN)[0], "6 Best Bardeen Alternatives")

    def test_evidenced_modifier_kept(self):
        self.assertEqual(build_title(4, "Glean", GLEAN, "for Enterprise Search"), ("4 Best Glean Alternatives for Enterprise Search", 90))

    def test_defaulted_modifier_fails_check(self):
        self.assertFalse(check_title("6 Best Bardeen Alternatives & Competitors for Small Business", BARDEEN)[0])

    def test_modifier_fails_closed_without_ahrefs(self):
        self.assertFalse(check_title("4 Best Glean Alternatives for Enterprise Search", None)[0])

    def test_plain_passes_even_without_ahrefs(self):
        self.assertTrue(check_title("6 Best Bardeen Alternatives", None)[0])

    def test_countless_fails(self):
        self.assertFalse(check_title("Bardeen Alternatives for Safer Automation", BARDEEN)[0])

    def test_volume_sum(self):
        self.assertEqual(modifier_volume("for Enterprise Search", GLEAN), 90)


if __name__ == "__main__":
    unittest.main()
