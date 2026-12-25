"""golden tests for social_checks.py (rules no-utm-in-social-posts and every-skill-before-social-post)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import social_checks as sc  # noqa: E402

OLD_OPENING = "We talked about this being the year of proactive agents.\n\nRecently we launched one. His name is YourProduct."
NEW_OPENING = ("Over the past year I handed as much of YourCompany's work to AI agents as I could. "
               "I wanted to understand which tasks were a good fit for automation.")


class SocialChecks(unittest.TestCase):
    def test_utm_fails(self):
        p = sc.problems("Give him a try: https://product.example/?utm_source=x&utm_medium=social&utm_campaign=product_day5")
        self.assertEqual([x["rule"] for x in p], ["no-utm-in-social-posts"])

    def test_clean_link_passes(self):
        self.assertEqual(sc.problems("Give him a try: https://product.example/"), [])

    def test_strip_utm_keeps_other_params(self):
        self.assertEqual(sc.strip_utm("https://a.com/p?x=1&utm_source=li&utm_medium=o"), "https://a.com/p?x=1")
        self.assertEqual(sc.strip_utm("https://company.example/announcing-product/?utm_source=linkedin"),
                         "https://company.example/announcing-product/")

    def test_direction_as_copy_fails_old_launch_opening(self):
        p = sc.problems(OLD_OPENING)
        self.assertEqual([x["rule"] for x in p], ["their-wording-is-direction-not-copy"])

    def test_new_opening_passes(self):
        self.assertEqual(sc.problems(NEW_OPENING), [])

    def test_product_text_needs_brand_files(self):
        req = sc.required_files("linkedin", "His name is YourProduct.")
        self.assertIn("Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md", req)
        self.assertIn("x_System/Skills/marketing/create/linkedin/SKILL.md", req)
        self.assertTrue(sc.missing_skills({"skills_loaded": []}, "linkedin", "His name is YourProduct."))
        full = {"skills_loaded": [{"path": f} for f in req]}
        self.assertEqual(sc.missing_skills(full, "linkedin", "His name is YourProduct."), [])


if __name__ == "__main__":
    unittest.main()
