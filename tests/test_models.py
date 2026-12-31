"""The owner picks the AI: every job and chat obeys, one step changes it, and no app has to be the one installed."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from founder_harness import models, network as net
from founder_harness.cli import main

BODY = """#!/bin/sh
case "$*" in
  *--help*) echo "{options}"; exit 0;;
  "auth status") echo '{{"loggedIn":true,"authMethod":"claude.ai"}}'; exit {login};;
  "login status") echo "Logged in using ChatGPT"; exit {login};;
esac
printf '%s\\n' "{name}|$CLAUDE_CONFIG_DIR|$CODEX_HOME|$OPENAI_API_KEY|$*" >> "{log}"
"""


class ModelCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.bin, self.log, self.root = base / "bin", base / "ran", base / "company"
        self.bin.mkdir()
        (base / "home").mkdir()
        env = {"HOME": str(base / "home"), "PATH": f"{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin", "OPENAI_API_KEY": "made-up"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(name, None)
        self.assertEqual(self.run_cli("init", str(self.root), "--owner", "name=Maya")[0], 0)
        (self.root / net.JOBS / "tidy.yaml").write_text('prompt: "Tidy the inbox"\ncalendar: {"Hour": 7, "Minute": 0}\n')

    def app(self, name, login=0, options=None):
        path = self.bin / name
        needs = models.APPS[name].needs if name in models.APPS else ()
        path.write_text(BODY.format(name=name, log=self.log, login=login, options=" ".join(needs) if options is None else options))
        path.chmod(0o755)
        return path

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(list(args))
        return code, out.getvalue()

    def model(self, *args):
        return self.run_cli("model", *args, "--folder", str(self.root))

    def job(self, *args):
        return self.run_cli("schedules", "--run-now", "tidy", "--folder", str(self.root), *args)

    def ran(self):
        return self.log.read_text() if self.log.is_file() else ""

    def test_each_app_alone_runs_the_same_job(self):
        for name in models.APPS:
            with self.subTest(name):
                self.log.unlink(missing_ok=True)
                self.app(name)
                self.assertEqual(self.model(name)[0], 0)
                code, said = self.job()
                self.assertEqual(code, 0, said)
                self.assertTrue(self.ran().startswith(name + "|"))
                self.assertIn("Tidy the inbox", self.ran())
                (self.bin / name).unlink()

    def test_switching_moves_the_next_run_and_the_model_name_does_not_follow(self):
        self.app("claude"), self.app("codex")
        self.model("claude", "--model", "sonnet")
        self.job()
        self.model("codex")
        self.job()
        first, second = self.ran().split("\ncodex|")
        self.assertTrue(first.startswith("claude|") and "--model sonnet" in first)
        self.assertTrue(second and "--model" not in second)

    def test_the_login_you_pick_is_the_one_used(self):
        self.app("codex")
        work = Path(os.environ["HOME"]) / ".codex-work"
        self.assertIn("no login folder", self.model("codex", "--login", str(work))[1])
        work.mkdir()
        self.assertEqual(self.model("codex", "--login", str(work))[0], 0)
        self.job()
        self.assertIn(f"|{work}|", self.ran())
        self.assertNotIn("codex-work", (self.root / models.OWNER).read_text())      # a login is this computer's own

    def test_a_key_billed_per_use_never_reaches_it(self):
        self.app("codex")
        self.model("codex")
        self.job()
        self.assertNotIn("made-up", self.ran())

    def test_a_choice_that_cannot_work_changes_nothing(self):
        self.app("claude")
        self.model("claude")
        before = (self.root / models.OWNER).read_text()
        self.assertIn("not installed", self.model("codex")[1])
        self.app("codex", login=1)
        self.assertIn("not signed in", self.model("codex")[1])
        self.app("codex", options="--sandbox")
        self.assertIn("too old", self.model("codex")[1])
        self.assertIn("no AI called", self.model("parrot")[1])
        self.assertEqual(before, (self.root / models.OWNER).read_text())

    def test_no_app_at_all_names_no_favourite(self):
        code, said = self.job()
        self.assertEqual(code, 1)
        for app in models.APPS.values():
            self.assertIn(app.label, said)

    def test_the_hooks_always_run_or_the_job_does_not(self):
        self.app("codex"), self.app("gemini")
        self.model("codex")
        run = net.command(self.root, "tidy", net.load_job(self.root, "tidy"), True)
        for option in ("--trust", "--dangerously-bypass-hook-trust", "workspace-write"):
            self.assertIn(option, run)
        self.assertNotIn("danger-full-access", run)
        (Path(os.environ["HOME"]) / ".codex").mkdir()
        (Path(os.environ["HOME"]) / ".codex/config.toml").write_text(f'[projects."{self.root}"]\ntrust_level = "untrusted"\n')
        self.assertIn("safety hooks", self.job()[1])
        self.model("gemini")
        self.assertEqual(self.job()[0], 0)
        code, said = self.job("--allow-commands")
        self.assertEqual(code, 1)
        self.assertIn("safety checks", said)

    def test_your_own_command(self):
        self.app("my-agent")
        self.assertIn("{prompt}", self.model("custom", "--command", "my-agent run")[1])
        self.assertEqual(self.model("custom", "--command", "my-agent run {prompt}; touch bad")[0], 0)
        self.assertIn("--allow-commands", self.job()[1])
        self.assertEqual(self.job("--allow-commands")[0], 0)
        self.assertIn("run Tidy the inbox; touch bad", self.ran())
        self.assertFalse((self.root / "bad").exists())      # words for one program, never a shell line
        self.assertNotIn("my-agent", (self.root / models.OWNER).read_text())      # a shared file cannot name a program to run

    def test_a_shared_file_cannot_smuggle_in_a_command(self):
        self.app("codex")
        owner = self.root / models.OWNER
        owner.write_text(owner.read_text().replace('ai: ""', 'ai: "../../evil"'))
        self.assertIn("Pick one of", self.job()[1])

    def test_a_schedule_finds_the_app_on_a_short_path(self):
        self.app("codex")
        self.model("codex")
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}):
            run = net.command(self.root, "tidy", net.load_job(self.root, "tidy"), False)
            self.assertEqual(run[0], str(self.bin / "codex"))
            self.assertIn(str(self.bin), net._job_env(self.root)["PATH"])

    def test_chat_opens_the_same_choice(self):
        self.app("codex")
        self.model("codex", "--model", "some-model")
        with mock.patch.object(os, "execvpe") as opened, mock.patch.object(os, "chdir"):
            self.run_cli("chat", "--folder", str(self.root))
        self.assertEqual(opened.call_args[0][1], [str(self.bin / "codex"), "--model", "some-model"])
        self.assertNotIn("OPENAI_API_KEY", opened.call_args[0][2])

    def test_a_refused_switch_leaves_nothing_half_done(self):
        self.app("claude"), self.app("codex")
        self.model("claude")
        before = net.local(self.root)
        with mock.patch("founder_harness.starter.init_brain", side_effect=ValueError("offline")):
            self.assertEqual(self.model("codex")[0], 1)
        self.assertEqual(net.local(self.root), before)

    def test_owner_setting_drops_the_other_apps_model_too(self):
        self.app("claude")
        self.model("claude", "--model", "sonnet")
        code, said = self.run_cli("owner", "ai=codex", "--folder", str(self.root))
        self.assertIn("not installed", said)
        self.assertEqual(models.setting(self.root, "ai_model"), "")

    def test_the_schedule_uses_the_login_you_tested(self):
        """A schedule never sees this terminal's settings. A test run must not pass on another account than tomorrow's run."""
        self.app("codex")
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.bin)}):
            for run in (self.job, lambda: self.run_cli("chat", "--folder", str(self.root)), lambda: self.run_cli("schedules", "--enable", "tidy", "--folder", str(self.root))):
                code, said = run()      # nobody said which login this folder uses, so nothing starts on either
                self.assertIn("say which one this folder uses", said)
                self.assertNotEqual(code, 0)
            self.assertEqual(self.ran(), "")
            for word, login, seen in (("no", "default", ""), ("yes", str(self.bin), str(self.bin))):
                with net._edit_local(self.root) as d:
                    d.pop("ai_login", None)
                with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value=word):
                    self.assertEqual(self.job()[0], 0)
                self.assertEqual(net.local(self.root)["ai_login"], {"codex": login})
                self.assertTrue([l for l in self.ran().splitlines() if l.startswith("codex|")][-1].startswith(f"codex||{seen}||"), self.ran())
            with net._edit_local(self.root) as d:
                d.pop("ai_login", None)
            self.assertIn(str(self.bin), self.model("codex")[1])      # picked in a terminal with its own login: written down
        self.assertEqual(net.local(self.root)["ai_login"], {"codex": str(self.bin)})
        self.log.unlink()
        self.job()      # a terminal without that setting, as a schedule is
        self.assertTrue(self.ran().startswith(f"codex||{self.bin}||"), self.ran())

    def test_only_the_login_in_use_decides_whether_the_checks_are_on(self):
        self.app("claude")
        work, home = self.bin.parent / "work", self.bin.parent / "home/.claude"
        work.mkdir(), home.mkdir()
        (home / "settings.json").write_text('{"disableAllHooks": true}')
        self.assertEqual(self.model("claude", "--login", str(work))[0], 0)
        self.assertEqual(self.job()[0], 0)      # a private login with its hooks off does not stop the company's jobs
        (work / "settings.json").write_text('{"disableAllHooks": true}')
        self.assertIn("NOT PROTECTED", self.job()[1])

    def test_a_plain_python_finds_the_packages_everywhere(self):
        python = self.root / net.VENV
        python.parent.mkdir(parents=True)
        python.write_text("")
        self.assertNotIn(str(python.parent), net._job_env(self.root)["PATH"])      # another tool's folder, or a setup that did not finish
        (self.root / ".venv/lib/python3.14/site-packages/yaml").mkdir(parents=True)
        self.assertEqual(net._job_env(self.root)["PATH"].split(":")[0], str(python.parent))

    def test_back_to_the_usual_login(self):
        self.app("codex")
        work = Path(os.environ["HOME"]) / "work"
        work.mkdir()
        self.model("codex", "--login", str(work))
        with mock.patch.dict(os.environ, {"CODEX_HOME": "/elsewhere"}):
            self.assertEqual(self.model("codex", "--login", "default")[0], 0)
            self.assertNotIn("CODEX_HOME", net._job_env(self.root))

    def test_install_says_when_the_pick_cannot_run_and_does_not_pin_discovered_apps(self):
        said = self.run_cli("init", str(self.root.parent / "two"), "--owner", "ai=codex")[1]
        self.assertIn("Codex cannot run this folder yet", said)
        self.app("codex")
        self.run_cli("init", str(self.root.parent / "three"), "--owner", "name=Maya")
        self.assertEqual(models.setting(self.root.parent / "three", "ai"), "")
        self.app("claude")
        self.assertIn("Automatic job routing", self.run_cli("init", str(self.root.parent / "four"), "--owner", "name=Maya")[1])

    def test_auto_job_preferences_and_reset(self):
        self.app("claude")
        self.app("codex")
        self.assertEqual(self.job()[0], 0)
        self.assertTrue(self.ran().startswith("claude|"))
        self.log.unlink()
        self.assertEqual(self.job("--allow-commands")[0], 0)
        self.assertTrue(self.ran().startswith("claude|"))
        self.model("codex", "--model", "special")
        self.assertEqual(self.model("auto")[0], 0)
        self.assertEqual(models.setting(self.root, "ai"), "")
        self.assertEqual(models.setting(self.root, "ai_model"), "")

    def test_auto_checks_before_work_and_fails_closed(self):
        self.app("claude", login=1)
        self.app("codex")
        self.assertEqual(self.job()[0], 0)
        self.assertTrue(self.ran().startswith("codex|"))
        self.log.unlink()
        self.app("gemini")
        (self.root / models.APPS["codex"].guarded).unlink()
        self.assertIn("safety hooks are missing", self.job()[1])
        self.assertFalse(self.ran())

    def test_the_jobs_own_words_stay_as_they_are(self):
        self.app("my-agent")
        self.model("custom", "--command", "my-agent {model} {prompt}", "--model", "abc")
        (self.root / net.JOBS / "tidy.yaml").write_text('prompt: "Explain {model}"\ncalendar: {"Hour": 7, "Minute": 0}\n')
        self.assertEqual(net.command(self.root, "tidy", net.load_job(self.root, "tidy"), True)[1:], ["abc", "Explain {model}"])

    def test_a_folder_without_the_hooks_runs_nothing_until_they_are_back(self):
        for name in ("claude", "codex"):
            with self.subTest(name):
                self.app(name)
                self.model(name)
                (self.root / models.APPS[name].guarded).unlink()
                self.assertIn("safety hooks are missing", self.job()[1])
                self.assertIn("safety hooks are missing", self.model(name)[1])
                self.assertIn("safety hooks are missing", self.run_cli("chat", "--folder", str(self.root))[1])
                self.run_cli("update", str(self.root))
                self.assertEqual(self.job()[0], 0)


if __name__ == "__main__":
    unittest.main()
