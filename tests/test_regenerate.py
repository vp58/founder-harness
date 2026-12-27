"""Rebuilding the agent files: only our own unchanged files are replaced, only after the build worked, and never through a link."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from founder_harness import network, starter

BOOK = "x_System/Assistant/bootstrap/generated"
BOOT = "x_System/Assistant/bootstrap"
LIST = "x_System/Skills/skills.json"


class Rebuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One real install of the core, copied for each test."""
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.base = Path(cls.tmp.name).resolve()
        cls.root = cls.base / "co"
        env = unittest.mock.patch.dict(os.environ, {"HOME": str(cls.base / "home")})      # never the real home folder
        env.start()
        cls.addClassCleanup(env.stop)
        for name, value in (("system_name", lambda: "linux"), ("_cron", lambda: []), ("_set_cron", unittest.mock.Mock(side_effect=AssertionError("a test reached the scheduler")))):
            patch = unittest.mock.patch.object(network, name, value)
            patch.start()
            cls.addClassCleanup(patch.stop)
        with cls.quiet():
            starter.init_brain(cls.root, owner={"name": "Jonas Keller"})
        (cls.root / starter.VENV).parent.mkdir(parents=True)
        (cls.root / starter.VENV).symlink_to(sys.executable)
        (cls.root / ".venv" / starter.VENV_MARK).write_text("")      # as setup leaves it
        with cls.quiet(), unittest.mock.patch.object(starter, "_missing_packages", return_value=[]):
            starter.run_setup(cls.root)
        cls.clean = cls.base / "clean"
        shutil.copytree(cls.root, cls.clean, symlinks=True)

    @staticmethod
    @contextlib.contextmanager
    def quiet():
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            yield out

    def setUp(self):
        shutil.rmtree(self.root)
        shutil.copytree(self.clean, self.root, symlinks=True)
        self.book = self.root / BOOK

    def setup_again(self):
        with self.quiet() as out, unittest.mock.patch.object(starter, "_missing_packages", return_value=[]):
            self.assertEqual(starter.run_setup(self.root), 0)
        return out.getvalue()

    def record(self):
        return json.loads((self.root / starter.RECORD).read_text())

    def new_rule(self, words="Freight papers are checked twice."):
        """The owner's own rule: it lands in the core, so every full copy of the rules changes."""
        rules = self.root / starter.RULES
        text = rules.read_text()
        at = text.index("\nrules:\n") + len("\nrules:\n")
        rules.write_text(text[:at] + f"- id: my-own-rule\n  title: Mine\n  tier: T0\n  applies_to: [all]\n  sources: []\n  invariant: fact\n  statement: {words}\n" + text[at:])
        return words

    def files(self):
        return {p.relative_to(self.root).as_posix(): (p.read_bytes(), p.is_symlink()) for p in [self.root / "CLAUDE.md", *self.book.rglob("*"), *(self.root / "x_System/Skills").glob("*")] if p.is_file()}

    def test_a_rebuild_changes_only_what_the_rules_change(self):
        was = self.files()
        self.assertNotIn("You edited", self.setup_again())
        self.assertEqual(self.files(), was)
        words = self.new_rule()
        self.setup_again()
        for rel in ("CLAUDE.md", f"{BOOK}/claude-root.md", f"{BOOK}/core.md"):
            self.assertIn(words, (self.root / rel).read_text(), rel)
        self.assertTrue(any(words in p.read_text() for p in (self.book / "codex").glob("part-*.md")))
        record = self.record()
        for rel in self.files():
            if rel.startswith(BOOK):
                self.assertEqual(record[rel], starter._digest((self.root / rel).read_bytes(), self.root), rel)
        self.assertNotIn("You edited", self.setup_again())

    def test_a_skill_list_you_were_working_in_is_kept_when_nobody_can_read_it(self):
        mine = (self.root / LIST).read_text() + "\n, my half-finished line"
        (self.root / LIST).write_text(mine)
        said = self.setup_again()
        self.assertIsNotNone(starter._read_skills(self.root))
        kept = list((self.root / starter.PENDING / LIST).parent.glob("skills.json.yours-*"))
        self.assertEqual([p.read_text() for p in kept], [mine])
        self.assertIn(kept[0].name, said)

    def test_a_file_saved_while_an_update_runs_is_kept(self):
        record, rel, old = self.record(), "x_System/Skills/triage/SKILL.md", "x_System/Skills/triage/reference/principles.md"
        seen = {r: (self.root / r).read_bytes() for r in (rel, old)}
        for r in seen:
            (self.root / r).write_text("my edit")
        self.assertEqual(starter._publish(self.root, record, {rel: (b"new version", None)}, [old], seen), [rel, old])
        self.assertEqual([(self.root / r).read_text() for r in (rel, old)], ["my edit"] * 2)
        self.assertEqual((self.root / starter.PENDING / rel).read_text(), "new version")

    def test_an_edit_saved_while_the_rules_are_rebuilt_is_kept(self):
        self.new_rule()
        real = starter._publish

        def late(target, record, files, gone=(), seen=None):
            if "CLAUDE.md" in files:
                (self.root / "CLAUDE.md").write_text("saved just now")
            return real(target, record, files, gone, seen)
        with unittest.mock.patch.object(starter, "_publish", late):
            self.setup_again()
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "saved just now")
        self.assertTrue((self.root / starter.PENDING / "CLAUDE.md").is_file())

    def test_your_codex_file_stays_whatever_it_begins_with(self):
        mine = self.book / "codex/my-own.md"
        mine.write_text("<!-- GENERATED by my-script -->\nmine\n")
        self.setup_again()
        self.assertEqual(mine.read_text(), "<!-- GENERATED by my-script -->\nmine\n")

    def test_your_file_with_the_name_of_a_new_part_stays(self):
        last = sorted((self.book / "codex").glob("part-*.md"))[-1]
        record = self.record()
        del record[last.relative_to(self.root).as_posix()]
        (self.root / starter.RECORD).write_text(json.dumps(record))
        last.write_text("my own part\n")
        said = self.setup_again()
        self.assertEqual(last.read_text(), "my own part\n")
        self.assertIn(last.name, said)
        self.assertNotIn(last.relative_to(self.root).as_posix(), self.record())

    def test_your_private_file_keeps_its_permissions_and_your_link_stays_a_link(self):
        secret, note, link = self.book / "codex/private.md", self.base / "note.md", self.book / "codex/linked.md"
        secret.write_text("private")
        secret.chmod(0o600)
        note.write_text("outside note")
        link.symlink_to(note)
        self.setup_again()
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual(os.readlink(link), str(note))

    def test_nothing_is_written_through_a_linked_file(self):
        self.new_rule()
        for rel in ("CLAUDE.md", f"{BOOK}/claude-root.md", f"{BOOK}/rules/index.json", f"{BOOK}/codex/part-01.md", LIST):
            for place in (self.base / "outside.txt", self.root / "Atlas/inside.txt"):
                with self.subTest(rel=rel, place=place.name):
                    path = self.root / rel
                    real = path.read_bytes()
                    place.write_bytes(real)
                    path.unlink()
                    path.symlink_to(place)
                    if rel == LIST:
                        (self.root / "x_System/Skills/mine").mkdir(exist_ok=True)
                        (self.root / "x_System/Skills/mine/SKILL.md").write_text("---\nname: mine\ndescription: Use when asked\n---\n")
                    with contextlib.suppress(ValueError):
                        self.setup_again()
                    self.assertTrue(path.is_symlink())
                    self.assertEqual(place.read_bytes(), real)
                    path.unlink()
                    path.write_bytes(real)

    def test_a_link_to_nowhere_makes_no_file_elsewhere(self):
        path, away = self.book / "rules/index.json", self.base / "never.json"
        path.unlink()
        path.symlink_to(away)
        with contextlib.suppress(ValueError):
            self.setup_again()
        self.assertFalse(away.exists())

    def test_a_folder_linked_inside_the_install_is_left_alone(self):
        words = self.new_rule()
        (self.book / "codex").rename(self.root / "Atlas/codex")
        (self.book / "codex").symlink_to(self.root / "Atlas/codex")
        was = {p.name: p.read_bytes() for p in (self.root / "Atlas/codex").iterdir()}
        self.assertIn("link", self.setup_again())
        self.assertEqual({p.name: p.read_bytes() for p in (self.root / "Atlas/codex").iterdir()}, was)
        self.assertIn(words, (self.root / "CLAUDE.md").read_text())

    def test_settings_and_the_install_record_are_not_written_through_a_link(self):
        for rel in (starter.LOCAL, starter.RECORD):
            for place in (self.base / "outside.json", self.root / "Atlas/inside.json"):
                with self.subTest(rel=rel, place=place.name):
                    path = self.root / rel
                    real = path.read_bytes()
                    place.write_bytes(b"{}" if rel == starter.LOCAL else real)
                    was, before = place.read_bytes(), self.files()
                    path.unlink()
                    path.symlink_to(place)
                    with self.assertRaisesRegex(ValueError, "link"):
                        self.setup_again()
                    self.assertEqual(place.read_bytes(), was)
                    self.assertEqual(self.files(), before)
                    path.unlink()
                    path.write_bytes(real)

    def test_a_build_that_never_ends_or_cannot_start_leaves_every_rule(self):
        self.new_rule()
        was, record = self.files(), self.record()
        real = starter.subprocess.run
        for wrong in (starter.subprocess.TimeoutExpired("python3", 180), OSError("cannot start")):
            def run(cmd, *a, **k):
                if str(cmd[-1]).endswith(("build.py", "build_skills.py")):
                    raise wrong
                return real(cmd, *a, **k)
            with self.subTest(wrong=wrong), unittest.mock.patch.object(starter.subprocess, "run", run):
                self.assertIn("Warning", self.setup_again())
                self.assertEqual(self.files(), was)
                self.assertEqual(self.record(), record)

    def test_no_builder_or_a_changed_one_leaves_every_rule(self):
        for how in ("gone", "changed"):
            with self.subTest(how=how):
                self.setUp()
                builder = self.root / BOOT / "build.py"
                builder.unlink() if how == "gone" else builder.write_text(builder.read_text() + "\n# mine\n")
                was = self.files()
                self.setup_again()
                self.assertEqual(self.files(), was)

    def test_a_build_that_fails_half_way_changes_nothing(self):
        builder = self.root / BOOT / "build.py"
        builder.write_text(builder.read_text().replace("    for live, src in LIVE_TARGETS.items():\n        if", "    raise SystemExit(3)\n    for live, src in LIVE_TARGETS.items():\n        if"))
        record = self.record()
        record[f"{BOOT}/build.py"] = starter._digest(builder.read_bytes(), self.root)
        (self.root / starter.RECORD).write_text(json.dumps(record))
        self.new_rule()
        was = self.files()
        self.assertIn("Warning", self.setup_again())
        self.assertEqual({k: v for k, v in self.files().items() if k.startswith((BOOK, "CLAUDE"))}, {k: v for k, v in was.items() if k.startswith((BOOK, "CLAUDE"))})

    def test_a_rule_file_we_no_longer_make_goes_only_when_you_never_changed_it(self):
        old, edited = self.book / "rules/old.md", self.book / "codex/part-99.md"
        record = self.record()
        for p in (old, edited):
            p.write_text("<!-- GENERATED by x -->\n")
            record[p.relative_to(self.root).as_posix()] = starter._digest(p.read_bytes(), self.root)
        edited.write_text("<!-- GENERATED by x -->\nmy line\n")
        (self.root / starter.RECORD).write_text(json.dumps(record))
        self.setup_again()
        self.assertFalse(old.exists())
        self.assertIn("my line", edited.read_text())
        self.assertNotIn(f"{BOOK}/rules/old.md", self.record())

    def test_an_empty_skill_list_is_your_choice_and_a_broken_one_is_repaired(self):
        path = self.root / LIST
        for text in ('{"skills":[]}', "[]"):
            path.write_text(text)
            self.assertIn("You edited", self.setup_again())
            self.assertEqual(path.read_text(), text)
        for text in ("{}", "null", "[1]", '{"skills": 3}', "not json", ""):
            path.write_text(text)
            self.assertNotIn("You edited", self.setup_again())
            self.assertGreater(len(starter._listed_skills(self.root)), 20, text)

    def test_the_build_never_runs_in_your_folder(self):
        seen, real = [], starter.subprocess.run

        def run(cmd, *a, **k):
            if str(cmd[-1]).endswith(("build.py", "build_skills.py")):
                seen.append(Path(k["cwd"]).resolve())
            return real(cmd, *a, **k)
        with unittest.mock.patch.object(starter.subprocess, "run", run):
            self.setup_again()
        self.assertEqual(len(seen), 2)
        self.assertFalse([p for p in seen if p == self.root or self.root in p.parents])

    def test_vendored_skills_outside_git_stay_off_the_list(self):
        git = lambda *a: self.assertEqual(network._git(self.root, *a).returncode, 0)
        git("init", "-q")
        git("add", "-A")
        (self.root / "x_System/Skills/vendor-pack").mkdir()
        (self.root / "x_System/Skills/vendor-pack/SKILL.md").write_text("---\nname: vendor-pack\ndescription: x\n---\n")
        self.setup_again()
        self.assertNotIn("vendor-pack", starter._listed_skills(self.root))
        git("add", "x_System/Skills/vendor-pack")
        self.setup_again()
        self.assertIn("vendor-pack", starter._listed_skills(self.root))

    def test_a_new_skill_of_ours_is_listed_before_git_knows_it(self):
        git = lambda *a: self.assertEqual(network._git(self.root, *a).returncode, 0)
        git("init", "-q")
        git("add", "-A")
        rel, record = "x_System/Skills/from-a-pack/SKILL.md", self.record()
        (self.root / rel).parent.mkdir()
        (self.root / rel).write_text("---\nname: from-a-pack\ndescription: x\n---\n")
        record[rel] = starter._digest((self.root / rel).read_bytes(), self.root)
        (self.root / starter.RECORD).write_text(json.dumps(record))
        self.setup_again()
        self.assertIn("from-a-pack", starter._listed_skills(self.root))

    def test_a_file_of_yours_that_equals_ours_stays_yours(self):
        rel, record = f"{BOOK}/codex/part-01.md", self.record()
        del record[rel]
        (self.root / starter.RECORD).write_text(json.dumps(record))
        was = (self.root / rel).read_bytes()
        self.setup_again()
        self.assertNotIn(rel, self.record())
        self.new_rule("A rule. " * 1500)
        self.setup_again()
        self.assertEqual((self.root / rel).read_bytes(), was)

    def test_a_rebuild_that_stops_half_way_is_finished_by_the_next(self):
        self.new_rule("First words.")
        folder = self.book / "codex"
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o755)
        with self.assertRaises(OSError):
            self.setup_again()
        folder.chmod(0o755)
        self.assertIn("First words.", (self.root / "CLAUDE.md").read_text())
        rules = self.root / starter.RULES
        rules.write_text(rules.read_text().replace("First words.", "Second words."))
        self.assertNotIn("You edited", self.setup_again())
        self.assertIn("Second words.", (self.root / "CLAUDE.md").read_text())
        self.assertFalse((self.root / starter.JOURNAL).exists())

    def test_an_update_that_stops_half_way_is_finished_by_the_next(self):
        new, real, done = self.base / "newer", starter.os.replace, []
        repo = new / "repo"
        (repo / "system/Atlas").mkdir(parents=True)
        for n in ("a", "b"):
            (repo / f"system/Atlas/{n}.md").write_text("one")
        with self.quiet():
            starter.init_brain(new / "co", repo)
        for text in ("two", "three"):
            for n in ("a", "b"):
                (repo / f"system/Atlas/{n}.md").write_text(text)

            def replace(a, b):
                if text == "two" and Path(b).name == "b.md":
                    raise OSError("disk full")
                return real(a, b)
            with self.quiet(), unittest.mock.patch.object(starter.os, "replace", replace), contextlib.suppress(OSError):
                starter.init_brain(new / "co", repo, update=True)
        self.assertEqual([(new / f"co/Atlas/{n}.md").read_text() for n in "ab"], ["three", "three"])

    def test_an_update_keeps_built_files_when_the_builder_cannot_run(self):
        rel, record = f"{BOOK}/codex/part-88.md", self.record()
        (self.root / rel).write_text("<!-- GENERATED by x -->\n")
        record[rel] = starter._digest((self.root / rel).read_bytes(), self.root)
        (self.root / starter.RECORD).write_text(json.dumps(record))
        real = starter.subprocess.run

        def run(cmd, *a, **k):
            if str(cmd[-1]).endswith("build.py"):
                raise OSError("cannot start")
            return real(cmd, *a, **k)
        with self.quiet(), unittest.mock.patch.object(starter.subprocess, "run", run):
            starter.init_brain(self.root, update=True)
        self.assertTrue((self.root / rel).is_file())
        with self.quiet():
            starter.init_brain(self.root, update=True)
        self.assertFalse((self.root / rel).exists())

    def test_an_update_writes_nothing_through_a_link_inside_the_folder(self):
        rel = "x_System/Skills/comms/SKILL.md"
        for how in ("file", "folder", "waiting"):
            with self.subTest(how=how):
                self.setUp()
                path, place = self.root / rel, self.root / "Atlas/kept"
                place.mkdir()
                record = self.record()
                if how == "folder":
                    for p in path.parent.iterdir():
                        p.rename(place / p.name)
                    path.parent.rmdir()
                    path.parent.symlink_to(place)
                    away = place / "SKILL.md"
                else:
                    away = place / "x.md"
                    away.write_text("an older version")
                    link = path if how == "file" else self.root / starter.PENDING / rel
                    if how == "waiting":
                        path.write_text("edited by me")
                    link.parent.mkdir(parents=True, exist_ok=True)
                    link.unlink(missing_ok=True)
                    link.symlink_to(away)
                away.write_text("an older version")
                record[rel] = starter._digest(b"an older version", self.root)
                (self.root / starter.RECORD).write_text(json.dumps(record))
                with self.quiet(), contextlib.suppress(ValueError):
                    starter.init_brain(self.root, update=True)
                self.assertEqual(away.read_text(), "an older version")

    def test_setup_makes_nothing_in_a_linked_python_folder(self):
        away = self.base / "away-venv"
        away.mkdir(exist_ok=True)
        shutil.rmtree(self.root / ".venv")
        (self.root / ".venv").symlink_to(away)
        with self.quiet(), unittest.mock.patch.object(starter, "_missing_packages", return_value=[]), self.assertRaisesRegex(ValueError, "link"):
            starter.run_setup(self.root)
        self.assertEqual(list(away.iterdir()), [])

    def test_a_file_with_the_name_of_our_temporary_one_stays(self):
        mine = self.root / f".CLAUDE.md.new-{os.getpid()}"
        mine.write_text("mine")
        self.new_rule()
        with contextlib.suppress(OSError):
            self.setup_again()
        self.assertEqual(mine.read_text(), "mine")

    def test_every_part_of_the_rules_has_a_hook_and_no_more(self):
        def slots():
            hooks = json.loads((self.root / ".claude/settings.json").read_text())["hooks"]
            return {ev: [int(h["command"].split()[-1]) for g in groups for h in g["hooks"] if "rule-modules.py" in h["command"]] for ev, groups in hooks.items()}
        for words in ("Short.", "A long rule. " * 2500, "Short."):
            rules = self.root / starter.RULES
            rules.write_bytes((self.clean / starter.RULES).read_bytes())
            self.new_rule(words)
            self.setup_again()
            index = self.book / "rules/index.json"
            was = index.read_bytes()
            most = 0
            for broken in (False, True):      # when it fails it prints every rule
                index.write_bytes(b"broken" if broken else was)
                ask = [sys.executable, str(self.root / ".claude/hooks/userpromptsubmit-rule-modules.py"), "0"]
                event = json.dumps({"hook_event_name": "SessionStart", "source": "compact", "session_id": f"s{broken}{len(words)}"})
                out = starter.subprocess.run(ask, input=event, capture_output=True, text=True, env={**os.environ, "RULE_MODULES_STATE": str(self.base / "state")}).stdout
                most = max(most, int(out.split(" of ")[1].split()[0]))
            index.write_bytes(was)
            for ev in ("UserPromptSubmit", "SessionStart", "SubagentStart"):
                got = slots()[ev]
                self.assertEqual(got, list(range(len(got))), ev)
                self.assertGreaterEqual(len(got), most, ev)
                self.assertLessEqual(len(got), most + 1, ev)
            if words == "Short.":
                self.assertLessEqual(len(got), 6)

    def test_doctor_accepts_an_empty_skill_list(self):
        for text, good in (('{"skills":[]}', True), ("not json", False)):
            (self.root / LIST).write_text(text)
            with self.quiet() as out, unittest.mock.patch.object(starter, "_missing_packages", return_value=[]):
                starter.run_doctor(self.root)
            self.assertEqual("ok    the skill list matches" in out.getvalue(), good, text)


if __name__ == "__main__":
    unittest.main()
