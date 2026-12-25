"""Run: python3 -m unittest discover -s <this folder>. No network and no sign-in."""
import importlib.util, json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve()
SCRIPTS, ROOT = HERE.parents[1], HERE.parents[7]
sys.path.insert(0, str(SCRIPTS))
import image_truth as rule  # noqa: E402


class ImageTruth(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.image = Path(self.tmp.name) / "picture.png"
        self.image.write_bytes(b"\x89PNG plain test bytes")

    def record(self, kind, **source):
        r = rule.template(kind)
        r.update(image_sha256=rule.sha256(self.image), looked_at_full_size=True, generated=kind == "illustration",
                 what_is_visible="A plain test picture with nothing in it",
                 alt_text="Illustration of a boat" if kind == "illustration" else "The order list screen",
                 caption="Illustration" if kind == "illustration" else "Source: Example App, captured 3 May")
        good = {"own_capture": dict(screen="Order list", captured_on="2026-05-03", account="demo", private_data_removed=True),
                "third_party_capture": dict(url="https://app.example/x", captured_on="2026-05-03", right="press_kit",
                                            right_proof="https://app.example/press", private_data_removed=True),
                "photo": {"from": "the customer", "right": "written_permission", "right_proof": "email of 3 May",
                          "people_agreed": "signed_release"},
                "diagram": dict(facts_from="section 2", drawn_with="svg"), "illustration": dict(made_with="image tool")}
        r["source"].update(good[kind], **source)
        if kind == "illustration":
            r["shows_real"] = dict.fromkeys(rule.REAL_THINGS, False)
        return r

    def bad(self, record):
        return " ".join(rule.check_record(record, self.image))

    def test_an_honest_picture_of_each_kind_passes(self):
        for kind in rule.KINDS:
            self.assertEqual(rule.check_record(self.record(kind), self.image), [], kind)

    def test_an_empty_template_never_passes(self):
        for kind in rule.KINDS:
            self.assertTrue(rule.check_record(rule.template(kind), self.image), kind)

    def test_a_generated_picture_is_only_ever_an_illustration(self):
        for kind in set(rule.KINDS) - {"illustration"}:
            r = self.record(kind); r["generated"] = True
            self.assertIn("can never be", self.bad(r), kind)

    def test_a_generator_mark_in_the_file_beats_the_record(self):
        self.image.write_bytes(b"\x89PNG ... trainedAlgorithmicMedia ...")
        self.assertIn("generator's mark", self.bad(self.record("own_capture")))
        self.assertEqual(rule.check_record(self.record("illustration"), self.image), [])

    def test_an_illustration_must_say_so_and_show_nothing_real(self):
        r = self.record("illustration"); r["alt_text"] = "Our product dashboard"
        self.assertIn("start with 'Illustration'", self.bad(r))
        r = self.record("illustration"); r["caption"] = "Our dashboard"
        self.assertIn("caption", self.bad(r))
        for thing in rule.REAL_THINGS:
            r = self.record("illustration"); r["shows_real"][thing] = True
            self.assertIn(f"real {thing}", self.bad(r))

    def test_other_peoples_products_need_a_right_and_a_source(self):
        for change in ({"right": ""}, {"right": "found_online"}, {"right_proof": ""}, {"url": ""}):
            self.assertTrue(self.bad(self.record("third_party_capture", **change)), change)
        r = self.record("third_party_capture"); r["caption"] = "Example App"
        self.assertIn("name the source", self.bad(r))

    def test_a_capture_may_not_be_repainted_or_leak(self):
        self.assertIn("never repaint", self.bad(self.record("own_capture", edits=["changed the numbers"])))
        self.assertIn("private data", self.bad(self.record("own_capture", private_data_removed=False)))

    def test_people_in_a_photo_must_have_agreed(self):
        self.assertIn("people_agreed", self.bad(self.record("photo", people_agreed="")))

    def test_old_types_a_changed_file_and_a_missing_record_fail(self):
        r = self.record("diagram"); r["kind"] = "competitor_product_ui_inline"
        self.assertIn("kind must be", self.bad(r))
        r = self.record("diagram"); self.image.write_bytes(b"different")
        self.assertIn("does not match", self.bad(r))
        self.assertIn("no record", " ".join(rule.check_file(self.image)))

    def test_the_hooks_ask_the_same_question(self):
        for folder in (".claude", ".codex"):
            path = ROOT / folder / "hooks" / "product-inline-image-validator.py"
            if not path.exists():
                continue
            spec = importlib.util.spec_from_file_location("hook" + folder.strip("."), path)
            hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
            self.assertIn("no record", " ".join(hook.problems_with(self.image)))
            Path(str(self.image) + ".qa.json").write_text(json.dumps(self.record("own_capture")))
            self.assertEqual(hook.problems_with(self.image), [])
            Path(str(self.image) + ".qa.json").unlink()


if __name__ == "__main__":
    unittest.main()
