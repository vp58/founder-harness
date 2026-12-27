import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from founder_harness import starter
from founder_harness.starter import PACKAGES, REPO_ROOT, VENV, VENV_MARK, _owner_read, _packs, _render, init_brain, run_doctor, run_fill, run_schedules

ALL = {"packs": sorted(_packs()["packs"])} if _packs() else None      # these tests cover the full install: core plus every pack

SYSTEM = REPO_ROOT / "system"


class InstallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.brain = Path(cls._tmp.name).resolve() / "my-company"
        cls.result = init_brain(cls.brain, owner=ALL)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_everything_in_system_is_installed(self):
        shipped = [p.relative_to(SYSTEM) for p in SYSTEM.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.relative_to(SYSTEM).parts[0] != ".github"]
        self.assertEqual([str(r) for r in shipped if not (self.brain / r).is_file()], [])
        for rel in ("Atlas/People", "Calendar", "Efforts/Tasks/Active", "Inbox/Daily Briefs", "x_System/Skills", "x_System/Assistant/schedules"):
            self.assertTrue((self.brain / rel).is_dir(), rel)
        for rel in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", "x_System/Assistant/USER.md", "x_System/Assistant/SOUL.md", "x_System/Skills/RESOLVER.md"):
            self.assertTrue((self.brain / rel).is_file(), rel)
        self.assertGreater(self.result.skills, 100)

    def test_no_unfilled_path_is_left(self):
        left = [str(p) for p in self.brain.rglob("*") if p.is_file() and re.search(rb"__HARNESS_HOME__|__HOME__", p.read_bytes())]
        self.assertEqual(left, [])

    def test_every_wired_hook_exists(self):
        hooks = json.loads((self.brain / ".claude/settings.json").read_text())["hooks"]
        for groups in hooks.values():
            for command in (h["command"] for g in groups for h in g["hooks"]):
                for rel in re.findall(r'"\$CLAUDE_PROJECT_DIR"/([^\s"\']+)', command):
                    self.assertTrue((self.brain / rel).is_file(), rel)

    def test_every_codex_hook_exists(self):
        rows = [h["command"] for g in json.loads((self.brain / ".codex/hooks.json").read_text())["hooks"]["PreToolUse"] for h in g["hooks"]]
        named = [p for c in rows for p in re.findall(r"\"\$r\"/([^\s\"']+)", c)]
        self.assertGreater(len(named), 5)
        self.assertEqual([p for p in named if not (self.brain / p).is_file()], [])

    def test_everyday_actions_pass_every_safety_hook(self):
        """A hook that calls a missing file blocks everything. Run each one the way Claude Code does."""
        hooks = json.loads((self.brain / ".claude/settings.json").read_text())["hooks"].get("PreToolUse", [])
        for tool, args in (("Bash", {"command": "ls -la"}), ("Write", {"file_path": str(self.brain / "Inbox/note.md"), "content": "hello"})):
            event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": args, "cwd": str(self.brain)})
            for g in hooks:
                if g.get("matcher") and not re.fullmatch(g["matcher"], tool):
                    continue
                for h in g["hooks"]:
                    r = subprocess.run(["/bin/bash", "-c", h["command"]], input=event, cwd=self.brain, capture_output=True, text=True, timeout=60,
                                       env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.brain)})
                    self.assertEqual(r.returncode, 0, h["command"] + "\n" + r.stdout + r.stderr)
                    self.assertNotIn('"deny"', r.stdout, h["command"])

    def test_rules_rebuild_without_drift(self):
        build = self.brain / "x_System/Assistant/bootstrap/build.py"
        r = subprocess.run([sys.executable, str(build), "--check"], cwd=self.brain, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_skill_finder_works(self):
        r = subprocess.run([sys.executable, "x_System/Assistant/bootstrap/resolver.py", "prepare me for a sales call"], cwd=self.brain, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertIn("meeting-prep", r.stdout)

    def test_doctor_finds_only_the_blank_profile_on_a_fresh_install(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            run_doctor(self.brain)
        fixes = [l for l in out.getvalue().splitlines() if "FIX" in l and "no agent found" not in l and "harness setup" not in l and "harness fill" not in l and "harness owner" not in l]
        self.assertEqual(len(fixes), 1, out.getvalue())
        self.assertIn("profile is still blank", fixes[0])

    def test_doctor_notices_a_safety_hook_that_is_gone(self):
        from founder_harness.starter import _guards_off
        for rel in (".claude/settings.json", ".codex/hooks.json"):
            path = self.brain / rel
            was = path.read_text()
            self.assertEqual(_guards_off(self.brain, rel), [])
            try:
                path.write_text(was.replace("connected-tool-gate.py", "gone.py"))
                self.assertEqual(_guards_off(self.brain, rel), ["connected tools", "changes to your own list of trusted tools"])
                if "claude" in rel:      # a hook that is there and does nothing is found too
                    path.write_text(was.replace("secret_output_guard.py", "secret_output_guard.py --help #"))
                    self.assertEqual(_guards_off(self.brain, rel), ["hiding keys in output"])
            finally:
                path.write_text(was)

    def test_a_mistyped_address_can_be_corrected(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out:
            root = Path(tmp).resolve() / "mine"
            init_brain(root)
            starter.run_owner(root, ["work_email=wrnog@agency.test"])
            (root / "Atlas/mine.md").write_text("write to wrnog@agency.test")
            starter.run_owner(root, ["work_email=right@agency.test"])
            still = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not p.is_symlink() and b"wrnog@agency.test" in p.read_bytes()]
        self.assertEqual(still, ["Atlas/mine.md"])
        self.assertIn("1 files still say wrnog@agency.test", out.getvalue())

    def test_schedules_list_and_unknown_name(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(run_schedules(self.brain), 0)
        self.assertIn("schedules, 0 on", out.getvalue())
        with self.assertRaises(ValueError):
            run_schedules(self.brain, enable="no-such-job")


class PythonTests(unittest.TestCase):
    def test_times_follow_this_computer(self):
        self.assertEqual(_render(b'ZoneInfo("America/New_York")', Path("/x"), zone="Europe/Berlin"), b'ZoneInfo("Europe/Berlin")')

    def test_jobs_use_the_python_that_setup_makes(self):
        self.assertEqual(_render(b"__HOME__/.local/share/harness/bin/python3 a.py", Path("/x")), b"/x/.venv/bin/python3 a.py")

    def test_every_package_names_the_module_to_check(self):
        lines = [l for l in PACKAGES.read_text().splitlines() if l and not l.startswith("#")]
        self.assertTrue(lines and all(re.search(r"\s+# [a-zA-Z0-9_.]+$", l) for l in lines))

    def test_hooks_use_a_python_that_exists(self):
        self.assertEqual(_render(b"/usr/bin/python3 -I hook.py", Path("/x"), "/opt/py"), b"/opt/py -I hook.py")
        self.assertEqual(_render(b"/usr/bin/python3 -I hook.py", Path("/x")), b"/usr/bin/python3 -I hook.py")


class SafetyTests(unittest.TestCase):
    """Uses a tiny stand-in repository, so each case is fast."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo, self.brain = root / "repo", root / "brain"
        (self.repo / "system/Atlas").mkdir(parents=True)
        (self.repo / "system/CLAUDE.md").write_text("v1 __HARNESS_HOME__")
        (self.repo / "system/Atlas/a.md").write_text("v1")

    def init(self, **kw):
        return init_brain(self.brain, self.repo, **kw)

    def test_setup_finishes_the_rules_when_init_ran_without_the_packages(self):
        """A new Mac's Python has no PyYAML. The core must not end up listing skills from packs that are off."""
        from founder_harness import starter
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "co"
            bare = Path(tmp).resolve() / "bare-python"
            bare.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I -S "$@"\n')
            bare.chmod(0o755)
            with unittest.mock.patch.object(starter, "_system_python", return_value=str(bare)), contextlib.redirect_stderr(io.StringIO()) as err:
                init_brain(root, owner={"name": "Jonas Keller"})
            self.assertIn("harness setup", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            absent = lambda: [s for s in starter._listed_skills(root) if not (root / "x_System/Skills" / s / "SKILL.md").is_file()]
            self.assertTrue(absent(), "this case no longer reproduces the fault")
            venv = root / VENV
            venv.parent.mkdir(parents=True)
            venv.symlink_to(sys.executable)
            (root / ".venv" / VENV_MARK).write_text("")      # as setup leaves it
            with unittest.mock.patch.object(starter, "_missing_packages", return_value=[]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(starter.run_setup(root), 0)
            self.assertEqual(absent(), [])
            self.assertGreater(len(starter._listed_skills(root)), 20)

    def _ready(self, tmp):
        """An installed folder whose own Python is this one, and a quiet way to run setup on it."""
        from founder_harness import starter
        root = Path(tmp).resolve() / "co"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            init_brain(root, owner={"name": "Jonas Keller"})
        (root / VENV).parent.mkdir(parents=True)
        (root / VENV).symlink_to(sys.executable)
        (root / ".venv" / VENV_MARK).write_text("")      # as setup leaves it

        def setup():
            with unittest.mock.patch.object(starter, "_missing_packages", return_value=[]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(starter.run_setup(root), 0)
            return out.getvalue()
        return starter, root, setup

    def test_setup_never_deletes_a_rule_file_you_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            _starter, root, setup = self._ready(tmp)
            book = root / "x_System/Assistant/bootstrap/generated"
            mine = [book / "rules/my-own.md", book / "codex/my-own.md", book / "my-own.md"]
            for p in mine:
                p.write_text("# mine\n")
            for _ in range(3):
                setup()
                self.assertEqual([p.read_text() for p in mine], ["# mine\n"] * 3)

    def test_setup_never_writes_through_a_link_that_leaves_the_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            _starter, root, setup = self._ready(tmp)
            rules, outside = root / "x_System/Assistant/bootstrap/generated/rules", Path(tmp) / "outside"
            rules.rename(outside)
            rules.symlink_to(outside)
            was = {p.name: p.read_bytes() for p in outside.iterdir()}
            with self.assertRaisesRegex(ValueError, "outside"):
                setup()
            self.assertEqual({p.name: p.read_bytes() for p in outside.iterdir()}, was)

    def test_setup_in_a_git_folder_with_nothing_saved_keeps_the_skill_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            starter, root, setup = self._ready(tmp)
            setup()
            was = starter._listed_skills(root)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            setup()
            self.assertEqual(starter._listed_skills(root), was)
            self.assertGreater(len(was), 20)

    def test_setup_repairs_the_skill_list_when_you_edited_another_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            starter, root, setup = self._ready(tmp)
            setup()
            for name, text in (("CLAUDE.md", "\nMy own line.\n"),):
                (root / name).write_text((root / name).read_text() + text)
            listing = root / "x_System/Skills/skills.json"
            was = listing.read_text()
            (root / "x_System/Skills/mine").mkdir()
            (root / "x_System/Skills/mine/SKILL.md").write_text("---\nname: mine\ndescription: Use when asked for mine\n---\n")
            for _ in range(2):
                self.assertIn("You edited CLAUDE.md", setup())
                self.assertIn("My own line.", (root / "CLAUDE.md").read_text())
            self.assertNotEqual(listing.read_text(), was)
            self.assertIn("mine", starter._listed_skills(root))

    def test_setup_repairs_a_skill_list_that_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            starter, root, setup = self._ready(tmp)
            (root / "x_System/Skills/skills.json").write_text("{}")
            self.assertNotIn("You edited", setup())
            self.assertGreater(len(starter._listed_skills(root)), 20)

    def test_a_broken_skill_list_is_reported_not_a_crash(self):
        from founder_harness import starter
        with tempfile.TemporaryDirectory() as tmp:
            listing = Path(tmp) / "x_System/Skills/skills.json"
            listing.parent.mkdir(parents=True)
            for text in ("{}", "null", "[{}]", "[1]", '{"skills": 3}', "not json"):
                listing.write_text(text)
                self.assertEqual(starter._listed_skills(Path(tmp)), [], text)

    def test_a_time_zone_this_computer_cannot_use_is_offered_once(self):
        from founder_harness import starter
        with tempfile.TemporaryDirectory() as tmp:
            asked = [q for q in starter.OWNER_QUESTIONS if q[0] == "time_zone"]
            said = iter(["", ""])
            with unittest.mock.patch.object(starter, "OWNER_QUESTIONS", asked), unittest.mock.patch.object(starter, "_time_zone", return_value="Mars/Base"), \
                 unittest.mock.patch("builtins.input", lambda *_: next(said)), unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(starter._ask_owner(Path(tmp)), {})

    def test_a_typo_in_the_questions_does_not_cost_the_other_answers(self):
        from founder_harness import starter
        with tempfile.TemporaryDirectory() as tmp:
            said = iter(["Maya", "EST", "Asia/Kolkata"])
            pick = {"name": "Maya", "time_zone": None}
            asked = [q for q in starter.OWNER_QUESTIONS if q[0] in pick]
            with unittest.mock.patch.object(starter, "OWNER_QUESTIONS", asked), unittest.mock.patch("builtins.input", lambda *_: next(said)), \
                 unittest.mock.patch.object(sys, "stdin", unittest.mock.Mock(isatty=lambda: True)), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(starter._ask_owner(Path(tmp)), {"name": "Maya", "time_zone": "Asia/Kolkata"})
            self.assertIn("Try again", out.getvalue())

    def test_existing_files_are_never_overwritten(self):
        self.brain.mkdir()
        (self.brain / "CLAUDE.md").write_text("mine")
        self.assertIn("CLAUDE.md", self.init().kept)
        (self.repo / "system/CLAUDE.md").write_text("v2")
        self.init(update=True)
        self.assertEqual((self.brain / "CLAUDE.md").read_text(), "mine")

    def test_update_refreshes_only_untouched_files(self):
        self.init()
        self.assertEqual((self.brain / "CLAUDE.md").read_text(), f"v1 {self.brain}")
        (self.brain / "Atlas/a.md").write_text("edited by me")
        for f in ("CLAUDE.md", "Atlas/a.md"):
            (self.repo / "system" / f).write_text("v2")
        done = self.init(update=True)
        self.assertEqual((done.updated, done.pending), (["CLAUDE.md"], ["Atlas/a.md"]))
        self.assertEqual((self.brain / "x_System/Assistant/state/merge-pending/Atlas/a.md").read_text(), "v2")
        self.assertEqual(self.init(update=True).pending, [])      # offered once
        self.assertEqual((self.brain / "CLAUDE.md").read_text(), "v2")
        self.assertEqual((self.brain / "Atlas/a.md").read_text(), "edited by me")

    def test_update_removes_withdrawn_files_only_when_untouched(self):
        for n in ("old", "edited"):
            (self.repo / f"system/Atlas/{n}.md").write_text("v1")
        self.init()
        (self.brain / "Atlas/edited.md").write_text("mine")
        (self.brain / "Atlas/my-note.md").write_text("mine")
        for n in ("old", "edited"):
            (self.repo / f"system/Atlas/{n}.md").unlink()
        self.assertEqual(self.init().retired, [])      # init only ever adds
        done = self.init(update=True)
        self.assertEqual((done.retired, done.withdrawn), (["Atlas/old.md"], ["Atlas/edited.md"]))
        self.assertEqual(sorted(p.name for p in (self.brain / "Atlas").iterdir()), ["a.md", "edited.md", "my-note.md"])

    def test_fill_puts_the_owner_in_and_updates_keep_working(self):
        a, b = self.repo / "system/Atlas/a.md", self.repo / "system/Atlas/b.md"
        a.write_text("Write to you@company.example at company.example. YourCompany keeps Efforts/YourCompany/x.md")
        b.write_text("YourCompany")
        self.init()
        (self.brain / "Atlas/b.md").write_text("YourCompany and my own line")
        with contextlib.redirect_stdout(io.StringIO()):
            for k, v in (("work-email", "ana@acme.example"), ("domain", "acme.example"), ("company", "Acme & Co")):
                run_fill(self.brain, k, v, self.repo)
        self.assertEqual((self.brain / "Atlas/a.md").read_text(), "Write to ana@acme.example at acme.example. Acme & Co keeps Efforts/YourCompany/x.md")
        self.assertEqual((self.brain / "Atlas/b.md").read_text(), "Acme & Co and my own line")
        a.write_text("v2 YourCompany")
        done = self.init(update=True)
        self.assertEqual((done.updated, done.pending), (["Atlas/a.md"], []))
        self.assertEqual((self.brain / "Atlas/a.md").read_text(), "v2 Acme & Co")
        for k, v in (("work-email", "nope"), ("discord-id", "12"), ("company", 'x"; rm')):
            with self.assertRaises(ValueError):
                run_fill(self.brain, k, v)

    def test_a_kept_agent_file_gets_a_ready_copy_to_merge(self):
        self.brain.mkdir()
        (self.brain / "CLAUDE.md").write_text("mine")
        self.assertEqual(self.init().pending, ["CLAUDE.md"])
        self.assertEqual((self.brain / "x_System/Assistant/state/merge-pending/CLAUDE.md").read_text(), f"v1 {self.brain}")

    def test_your_own_rules_keep_the_files_built_from_them(self):
        rules = "x_System/Assistant/bootstrap/rules.yaml"
        (self.repo / "system" / rules).parent.mkdir(parents=True)
        (self.repo / "system" / rules).write_text("v1")
        self.init()
        (self.brain / rules).write_text("mine")
        for f in (rules, "CLAUDE.md"):
            (self.repo / "system" / f).write_text("v2")
        done = self.init(update=True)
        self.assertEqual((done.updated, done.pending), ([], [rules]))
        self.assertEqual((self.brain / "CLAUDE.md").read_text(), f"v1 {self.brain}")

    def test_update_restores_the_run_permission(self):
        tool = self.repo / "system/tool.sh"
        tool.write_text("v1")
        self.init()
        tool.write_text("v2")
        tool.chmod(0o755)
        self.init(update=True)
        self.assertTrue(os.access(self.brain / "tool.sh", os.X_OK))

    def test_update_restores_a_run_permission_that_was_missing_from_the_start(self):
        tool = self.repo / "system/tool.sh"
        tool.write_text("v1")
        self.init()
        tool.chmod(0o755)
        self.init(update=True)
        self.assertTrue(os.access(self.brain / "tool.sh", os.X_OK))

    def test_schedules_turn_on_only_when_they_can_run(self):
        jobs = self.repo / "system/x_System/Assistant/schedules"
        jobs.mkdir(parents=True)
        (jobs / "script.yaml").write_text('name: "script"\ncommand: ["/usr/bin/python3", "a.py"]\ninterval: 60\n')
        (jobs / "notime.yaml").write_text('name: "notime"\nprompt: "hello"\n')
        self.init()
        for kw, words in (({"enable": "script"}, "--allow-commands"), ({"enable": "script", "commands": True}, "harness setup"), ({"enable": "notime"}, "no time set")):
            with self.assertRaisesRegex(ValueError, words):
                run_schedules(self.brain, **kw)
        (self.brain / VENV).parent.mkdir(parents=True)
        (self.brain / VENV).write_text("")
        with unittest.mock.patch("founder_harness.network.turn_on") as on, contextlib.redirect_stdout(io.StringIO()):      # never this computer's own scheduler
            self.assertEqual(run_schedules(self.brain, enable="script", commands=True), 0)
        self.assertEqual(on.call_args[0][1], "script")

    def test_packs_can_be_listed_one_per_line(self):
        f = self.repo / "owner.yaml"
        f.write_text('name: "A"\npacks:\n  - ads\n  - video # mine\ncompany: B\n')
        self.assertEqual(_owner_read(f), {"packs": ["ads", "video"], "name": "A", "company": "B"})

    def test_refuses_repo_and_links_that_escape(self):
        with self.assertRaises(ValueError):
            init_brain(self.repo / "brain", self.repo)
        outside = self.brain.parent / "outside"
        outside.mkdir()
        self.brain.mkdir()
        os.symlink(outside, self.brain / "Atlas")
        with self.assertRaises(ValueError):
            self.init()
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual([p.name for p in self.brain.iterdir()], ["Atlas"])

    def test_copies_waiting_for_a_merge_never_leave_the_folder(self):
        from founder_harness.starter import PENDING
        outside = self.brain.parent / "outside-pending"
        outside.mkdir()
        self.init()
        waiting = self.brain / PENDING
        self.assertFalse(waiting.exists())
        waiting.parent.mkdir(parents=True, exist_ok=True)
        waiting.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.init()
        self.assertEqual(list(outside.iterdir()), [])

    def test_colleagues_are_known_by_the_work_address(self):
        from founder_harness.starter import _owner_fills
        self.assertEqual(_owner_fills({"work_email": "ana@acme.example"})["company.example"], "acme.example")
        self.assertEqual(_owner_fills({"work_email": "ana@acme.example", "domain": "group.example"})["company.example"], "group.example")
        self.assertNotIn("company.example", _owner_fills({"work_email": "ana@gmail.com"}))      # everybody has one of those

    def test_missing_system_folder_is_explained(self):
        shutil.rmtree(self.repo / "system")
        with self.assertRaises(ValueError):
            self.init()


if __name__ == "__main__":
    unittest.main()
