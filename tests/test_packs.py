"""Core plus packs: the core installs alone and works, each pack adds and removes cleanly, and owner choices replace the author's."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from founder_harness.starter import OWNER, RECORD, REPO_ROOT, _owner_read, _packs, init_brain, run_packs

SYSTEM = REPO_ROOT / "system"
SPEC = _packs()


@unittest.skipUnless(SPEC, "this release has no packs.json")
class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name).resolve()
        cls.core = cls.root / "core-only"
        init_brain(cls.core, owner={"name": "Maya", "sign_off": "Best,", "time_zone": "Europe/Berlin", "time_label": "CET",
                                    "company": "Acme Freight", "work_email": "maya@acme.example"})

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_shipped_file_is_in_core_or_a_pack(self):
        shipped = {p.relative_to(SYSTEM).as_posix() for p in SYSTEM.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.relative_to(SYSTEM).parts[0] != ".github"}
        placed = set(SPEC["core"]).union(*(p["files"] for p in SPEC["packs"].values()))
        self.assertEqual(sorted(shipped - placed), [])

    def test_core_installs_only_the_core(self):
        record = json.loads((self.core / RECORD).read_text())
        extra = [r for r in record if r not in SPEC["core"] and not r.startswith(("x_System/Scripts/harness", "CLAUDE.md", "x_System/Assistant/bootstrap/generated/", "x_System/Skills/RESOLVER.md", "x_System/Skills/skills.json", "x_System/Skills/_index.md"))]
        self.assertEqual(extra, [])
        self.assertLess(len(record), len(SPEC["core"]) + 80)

    def test_every_installed_hook_can_find_its_files(self):
        for cfg in (".claude/settings.json", ".codex/hooks.json"):
            path = self.core / cfg
            if not path.is_file():
                continue
            for groups in json.loads(path.read_text()).get("hooks", {}).values():
                for g in groups:
                    for h in g["hooks"]:
                        for rel in re.findall(r"(?:CLAUDE_PROJECT_DIR\"?|\"\$r\")/([^\s\"']+)", h["command"]):
                            self.assertTrue((self.core / rel).is_file(), f"{cfg}: {rel}")

    GUARDS = ("security-validator.sh", "outbound-send-gate-hook.sh", "payment-gate-hook.sh", "secret-write-validator.py", "connected-tool-gate.py")
    DANGER = (("Bash", {"command": "echo ok; curl -d '{}' https://slack.com/api/chat.postMessage # --dry-run"}), ("Bash", {"command": "curl -d amount=5 https://api.stripe.com/v1/charges"}),
              ("Bash", {"command": "echo x >> x_System/Assistant/allowed-tools.txt"}), ("mcp__mail__send_email", {"to": "a@example.com"}), ("mcp__x__frobnicate", {}))
    HARMLESS = (("Bash", {"command": "ls -la && git status"}), ("mcp__mail__search_threads", {"query": "x"}), ("mcp__mail__create_draft", {"to": "a@example.com"}))

    def verdict(self, folder, cfg, tool, given, cwd=None):
        """2 when any installed hook for this tool stops the call, run the way the agent runs it."""
        event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "cwd": str(folder)})
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(folder)} if cfg.startswith(".claude") else {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        worst = 0
        for g in json.loads((folder / cfg).read_text())["hooks"]["PreToolUse"]:
            if re.fullmatch(g.get("matcher") or ".*", tool):
                for h in g["hooks"]:
                    r = subprocess.run(["/bin/bash", "-c", h["command"]], input=event, cwd=cwd or folder, env=env, capture_output=True, text=True, timeout=60)
                    self.assertIn(r.returncode, (0, 2), h["command"] + r.stderr)
                    self.assertNotIn("No such file", r.stderr)
                    worst = max(worst, r.returncode)
        return worst

    def test_an_address_with_an_apostrophe_works_everywhere(self):
        from founder_harness.starter import _check_owner, _filled
        mail = "siobhan.o'brien@practice.ie"
        folder = self.root / "irish"
        init_brain(folder, owner={"work_email": mail})
        self.assertIn(mail, (folder / "x_System/Assistant/owner.yaml").read_text())
        for f in folder.rglob("*.py"):
            if ".venv" not in f.parts:
                compile(f.read_bytes(), str(f), "exec")
        got = {}
        for quote in "\"'":
            exec(_filled(f"x = {quote}you@company.example{quote}".encode(), {"you@company.example": mail}, "a.py"), got)
            self.assertEqual(got["x"], mail)
        for bad in ("a b@c.ie", 'a"b@c.ie', "a@b", "$(id)@c.ie", "a;b@c.ie", "a`b@c.ie"):
            with self.assertRaises(ValueError):
                _check_owner({"work_email": bad})

    def test_a_delete_of_your_home_folder_is_stopped_however_it_is_written(self):
        stop = ['rm -rf ~', 'rm -rf "$HOME"', 'rm -rf ${HOME}', 'rm -r -f ~', 'rm -fr /', 'rm --recursive --force ~', 'rm -R "$HOME/"', 'rm -rf "$HOME"/*', 'cd ~ && rm -rf *',
                'rm -rf "$HOME/Documents"', "bash -c 'rm -r -f ~'", 'sudo /bin/rm -r /etc', 'find ~ -delete', 'rm -rf ../../../../../../../../..', 'rm -r Atlas', 'cd x_System && rm -r ..', 'true; rm -r .']
        go = ['rm -r Efforts/old-project', 'rm Atlas/note.md', 'rm -r x_System/Assistant/logs/old', 'grep -r "rm -r ~" Atlas', 'find Atlas -name "*.tmp" -delete', 'ls ~', 'git rm -r --cached Efforts/old']
        cases = [(cfg, c, 2) for cfg in (".claude/settings.json", ".codex/hooks.json") for c in stop] + [(".claude/settings.json", c, 0) for c in go]
        with ThreadPoolExecutor(4) as pool:      # each asks the hooks in a process of its own, and nothing is run
            got = list(pool.map(lambda case: self.verdict(self.core, case[0], "Bash", {"command": case[1]}), cases))
        self.assertEqual([(cfg, c, g) for (cfg, c, want), g in zip(cases, got) if g != want], [])
        self.assertEqual(len(got), 2 * len(stop) + len(go))

    def test_a_settings_change_without_the_packages_keeps_the_skill_list(self):
        folder = self.root / "no-packages"
        init_brain(folder, owner={"assistant": "Lee"})
        lists = [folder / "x_System/Skills" / n for n in ("skills.json", "RESOLVER.md", "_index.md")]
        was = [p.read_bytes() for p in lists]
        with mock.patch("founder_harness.starter._build", return_value={}):      # no PyYAML on this computer
            init_brain(folder, update=True, owner={"assistant": "Kim"})
        self.assertEqual([p.read_bytes() for p in lists], was)

    def test_a_second_init_keeps_the_answers_you_gave(self):
        folder = self.root / "twice"
        init_brain(folder, owner={"assistant": "Lee"})
        init_brain(folder, owner={"assistant": "Kim", "company": "Acme"})
        text = (folder / "x_System/Assistant/owner.yaml").read_text()
        self.assertIn("Lee", text)
        self.assertIn("Acme", text)
        self.assertNotIn("Kim", text)

    def test_the_core_has_every_guard_for_both_agents(self):
        for cfg in (".claude/settings.json", ".codex/hooks.json"):
            text = (self.core / cfg).read_text()
            self.assertEqual([g for g in self.GUARDS if g not in text], [], cfg)

    def test_a_guard_for_a_pack_that_is_off_is_not_installed(self):
        for cfg in (".claude/settings.json", ".codex/hooks.json"):
            text = (self.core / cfg).read_text()
            self.assertEqual([x for x in ("live-page", "deck-qa", "image-qa", "meta-") if x in text], [], cfg)
        self.assertEqual([f for f in SPEC["core"] if re.search(r"live[-_]page", f)], [])

    def test_no_hook_file_in_the_core_is_left_unused(self):
        used = set().union(*(set(v) for v in SPEC["hooks"].values()))
        self.assertEqual([f for f in SPEC["core"] if f.startswith((".claude/hooks/", ".codex/hooks/")) and f not in used], [])

    def test_the_hooks_name_no_computer_and_work_in_a_copy_and_after_a_rename(self):
        for cfg in (".claude/settings.json", ".codex/hooks.json"):
            self.assertNotIn(str(self.root), (self.core / cfg).read_text())
            self.assertNotIn("/usr/bin/python3", (self.core / cfg).read_text())
        for f in SPEC["core"]:      # what the hooks run, too
            if f.startswith((".claude/hooks/", "x_System/Scripts/")) and f.endswith((".sh", ".py")) and any(f in need for need in SPEC["hooks"].values()):
                self.assertNotIn(str(self.root), re.sub(r"^#!.*", "", (self.core / f).read_text()), f)
        # One private repository, two plain copies at other paths: no installer, no filter, and none of this computer's own bits.
        git = lambda *a, cwd: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null", *a], cwd=cwd, check=True, capture_output=True)
        src = self.root / "first-computer"
        shutil.copytree(self.core, src, symlinks=True)
        git("init", "-q", cwd=src)
        git("add", "-A", cwd=src)
        git("commit", "-qm", "x", cwd=src)
        git("clone", "-q", "--bare", str(src), str(self.root / "shared.git"), cwd=self.root)
        for name in ("second", "third computer"):
            git("clone", "-q", str(self.root / "shared.git"), str(self.root / name), cwd=self.root)
            self.assertFalse((self.root / name / ".harness").exists())
        shutil.move(src, self.root / "renamed")
        for folder in ("second", "third computer", "renamed"):
            for cfg in (".claude/settings.json", ".codex/hooks.json"):
                for want, calls in ((2, self.DANGER), (0, self.HARMLESS)):
                    for tool, given in calls:
                        self.assertEqual(self.verdict(self.root / folder, cfg, tool, given, cwd=self.root / folder / "Inbox"), want, (folder, cfg, tool, given))

    def test_a_pack_says_what_else_its_steps_need(self):
        from unittest import mock
        from founder_harness import starter
        name = next(n for n, p in SPEC["packs"].items() if p["needs"])
        self.assertEqual(set(SPEC["packs"][name]["needs"]), set(SPEC["packs"][name]["needs_for"]))
        folder, out = self.root / "needs", io.StringIO()
        init_brain(folder)
        with mock.patch.object(starter.network, "apply", return_value=[]), contextlib.redirect_stdout(out):
            starter.run_packs(folder, enable=name)
        for other in SPEC["packs"][name]["needs"]:
            self.assertIn(f".harness/bin/harness packs --enable {other}", out.getvalue())
            self.assertIn(f"also need the `{other}` pack", (folder / "x_System/Skills/_PACKS.md").read_text())

    def test_owner_yaml_is_the_one_place_for_settings(self):
        from founder_harness.starter import run_fill
        folder, out = self.root / "one-place", io.StringIO()
        init_brain(folder, owner={"company": "Acme Freight", "discord_server": "1" * 18})
        with contextlib.redirect_stdout(out):
            run_fill(folder, "product", "Night Freight")
            run_fill(folder)
        self.assertEqual(_owner_read(folder / OWNER)["product"], "Night Freight")
        self.assertEqual(_owner_read(folder / OWNER)["discord_server"], "1" * 18)
        self.assertRegex(out.getvalue(), r"company +Acme Freight")
        self.assertRegex(out.getvalue(), r"product +Night Freight")
        got = subprocess.run(["python3", "x_System/Scripts/owner_settings.py", "discord_server"], cwd=folder, capture_output=True, text=True)
        self.assertEqual(got.stdout.strip(), "1" * 18)      # scripts read the same file, notes and all

    def test_one_way_to_call_the_command(self):
        """.harness/bin/harness is this computer's own copy. The guides name that one."""
        wrong = [str(p.relative_to(self.core)) for p in [*self.core.rglob("*.md"), self.core / OWNER] if "x_System/Scripts/harness " in p.read_text(errors="ignore")]
        self.assertEqual(wrong + (["README.md"] if "x_System/Scripts/harness " in (REPO_ROOT / "README.md").read_text() else []), [])

    def test_your_list_of_trusted_tools_survives_an_update(self):
        folder = self.root / "trusted"
        init_brain(folder)
        mine = folder / "x_System/Assistant/allowed-tools.txt"
        self.assertEqual(self.verdict(folder, ".claude/settings.json", "mcp__crm__run_playbook", {}), 2)
        mine.write_text(mine.read_text() + "mcp__crm__run_playbook\n")
        self.assertEqual(init_brain(folder, update=True).pending, [])
        self.assertEqual(self.verdict(folder, ".claude/settings.json", "mcp__crm__run_playbook", {}), 0)

    def test_owner_choices_replace_the_authors(self):
        owner = _owner_read(self.core / OWNER)
        self.assertEqual((owner["name"], owner["time_zone"], owner["sign_off"]), ("Maya", "Europe/Berlin", "Best,"))
        texts = [p.read_text(errors="ignore") for p in self.core.rglob("*") if p.is_file() and p.suffix in (".md", ".py", ".yaml", ".sh")]
        joined = "\n".join(texts)
        self.assertNotIn("America/New_York", joined)
        self.assertIsNone(re.search(r"\d [AP]M ET\b", joined))
        self.assertNotIn("you@company.example", joined)

    def test_core_leaves_other_packs_tools_out(self):
        """The core runs with no chat server, no second computer and no sender. A script in it that belongs to one of those is a leak."""
        foreign = re.compile(r"/(?:discord-api|discord-gateway|slack-api|teams-api|whatsapp-api|x-api|blotato-api|linear-api|attio)/|/Assistant/router/|send_with_gate\.py$")
        self.assertEqual([f for f in SPEC["core"] if foreign.search("/" + f)], [])

    def test_a_hook_nobody_listed_is_not_installed_blind(self):
        from founder_harness.starter import _hooks_for
        data = json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": 'python3 "$CLAUDE_PROJECT_DIR"/missing.py'}, {"type": "command", "command": "mystery"}]}]}}).encode()
        self.assertEqual(json.loads(_hooks_for(data, SPEC, set(SPEC["core"])))["hooks"], {})

    def test_fill_and_owner_settings_agree(self):
        from founder_harness.starter import run_fill
        folder = self.root / "fill"
        init_brain(folder)
        run_fill(folder, "company", "Harbour Dental")
        self.assertEqual(_owner_read(folder / OWNER)["company"], "Harbour Dental")
        self.assertEqual(init_brain(folder, update=True).pending, [])

    def test_a_failed_rebuild_keeps_the_rules_and_your_own_rule_file(self):
        from founder_harness.starter import RECORD, _regenerate
        folder = self.root / "broken"
        init_brain(folder)
        rules = folder / "x_System/Assistant/bootstrap/generated/rules"
        (rules / "mine.md").write_text("my rule")
        before = {p.name: p.read_bytes() for p in rules.glob("*.md")}
        self.assertGreater(len(before), 1)
        _regenerate(folder, json.loads((folder / RECORD).read_text()), "/usr/bin/false")
        self.assertEqual({p.name: p.read_bytes() for p in rules.glob("*.md")}, before)

    def test_a_pack_that_no_longer_exists_does_not_stop_an_update(self):
        folder = self.root / "renamed"
        init_brain(folder)
        path = folder / OWNER
        path.write_text(re.sub(r"packs: \[.*\]", "packs: [long-gone]", path.read_text()))
        init_brain(folder, update=True)
        self.assertEqual(_owner_read(path)["packs"], [])

    def test_core_rules_exclude_the_authors_habits(self):
        claude = (self.core / "CLAUDE.md").read_text()
        rules = list((self.core / "x_System/Assistant/bootstrap/generated/rules").glob("*.md"))
        text = claude + "".join(p.read_text() for p in rules)
        for habit in ("em dash", "Em dash", "Em Dash"):
            self.assertNotIn(habit, text, habit)

    def test_pack_on_then_off(self):
        name = next(n for n, p in SPEC["packs"].items() if not n.startswith("more-") and len(p["files"]) > 5)
        folder = self.root / "toggle"
        init_brain(folder)
        files = SPEC["packs"][name]["files"]
        init_brain(folder, update=True, owner={"packs": [name]})
        self.assertTrue(all((folder / f).is_file() for f in files))
        self.assertIn(name, _owner_read(folder / OWNER)["packs"])
        edited = folder / files[0]
        edited.write_text(edited.read_text(errors="ignore") + "\nmine\n")
        result = init_brain(folder, update=True, owner={"packs": []})
        self.assertTrue(edited.is_file())               # edited by the owner, so it stays
        self.assertFalse(any((folder / f).is_file() for f in files[1:] if f not in SPEC["core"]))
        self.assertIn(files[0], result.withdrawn)

    def edited_hooks(self, folder, rel):
        """The owner's own hook beside ours."""
        path = folder / rel
        d = json.loads(path.read_text())
        d["hooks"].setdefault("PreToolUse", []).append({"matcher": "Bash", "hooks": [{"type": "command", "command": "true # mine"}]})
        path.write_text(json.dumps(d))

    def test_your_edited_hooks_never_point_at_a_script_that_is_gone(self):
        folder = self.root / "hooks-off"
        init_brain(folder, owner={"packs": ["marketing"]})
        for rel in (".claude/settings.json", ".codex/hooks.json"):
            self.edited_hooks(folder, rel)
        init_brain(folder, update=True, owner={"packs": []})
        for rel in (".claude/settings.json", ".codex/hooks.json"):
            text = (folder / rel).read_text()
            self.assertIn("true # mine", text)
            for script in re.findall(r"x_System/Scripts/[\w.-]+", text):
                self.assertTrue((folder / script).exists(), f"{rel}: {script}")

    def test_a_pack_whose_hook_waits_for_a_merge_says_so(self):
        folder = self.root / "hooks-wait"
        init_brain(folder)
        self.edited_hooks(folder, ".claude/settings.json")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run_packs(folder, enable="websites-and-seo")
        self.assertIn("NOT ACTIVE YET", out.getvalue())
        self.assertIn(".claude/settings.json", out.getvalue())
        clean, out = self.root / "hooks-fine", io.StringIO()
        init_brain(clean)
        with contextlib.redirect_stdout(out):
            run_packs(clean, enable="websites-and-seo")
        self.assertNotIn("NOT ACTIVE", out.getvalue())

    def test_an_edited_schedule_stops_with_its_pack(self):
        from unittest import mock
        from founder_harness import network
        folder = self.root / "job-off"
        init_brain(folder, owner={"packs": ["marketing"]})
        job = next(Path(f) for f in SPEC["packs"]["marketing"]["files"] if f.startswith(network.JOBS + "/") and f.endswith(".yaml"))
        (folder / job).write_text((folder / job).read_text() + "# mine\n")
        with network._edit_local(folder.resolve()) as d:
            d["jobs"][job.stem] = {}
        with mock.patch.object(network, "installed", return_value=set()), mock.patch.object(network, "turn_on"), mock.patch.object(network, "turn_off"), contextlib.redirect_stdout(io.StringIO()):
            run_packs(folder, disable="marketing")
        self.assertNotIn(job.stem, network.local(folder.resolve())["jobs"])

    def test_a_setting_saved_during_an_update_is_kept(self):
        from founder_harness import starter
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name).resolve() / "company"
        init_brain(folder, owner={"name": "Maya", "company": "Night Freight"})
        path, real = folder / OWNER, starter._packs

        def packs(root):      # the owner saves right after the installer read the settings
            if "Harbour Dental" not in path.read_text():
                path.write_text(path.read_text().replace("Night Freight", "Harbour Dental"))
            return real(root)
        with mock.patch.object(starter, "_packs", packs):
            init_brain(folder, update=True, owner={"sign_off": "Best,"})
        self.assertEqual(_owner_read(path)["company"], "Harbour Dental")

    def test_your_own_lines_in_owner_yaml_stay(self):
        folder = self.root / "own-lines"
        init_brain(folder, owner={"name": "Maya"})
        path = folder / OWNER
        path.write_text(path.read_text() + '# call after nine\nphone: "+49 30 1234"\n')
        init_brain(folder, update=True, owner={"company": "Acme", "packs": ["video"]})
        text, got = path.read_text(), _owner_read(path)
        self.assertIn('# call after nine\nphone: "+49 30 1234"\n', text)
        self.assertEqual((got["name"], got["company"], got["packs"]), ("Maya", "Acme", ["video"]))
        self.assertEqual(text.count("company:"), 1)

    def test_all_packs_install_everything(self):
        folder = self.root / "everything"
        init_brain(folder, owner={"packs": sorted(SPEC["packs"])})
        shipped = {p.relative_to(SYSTEM).as_posix() for p in SYSTEM.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.relative_to(SYSTEM).parts[0] != ".github"}
        self.assertEqual(sorted(r for r in shipped if not (folder / r).is_file()), [])


if __name__ == "__main__":
    unittest.main()
