"""Several computers sharing one folder, each with its own home, paths and scheduler. A bare local repository stands in for the private one."""
import contextlib
import datetime as dt
import fcntl
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from founder_harness import network as net, portable, starter

FAKE_CRON = """#!/bin/sh
F="$HOME/crontab"
[ "$1" = "-l" ] && { [ -f "$F" ] && cat "$F" && exit; echo "no crontab for you" >&2; exit 1; }
cat > "$F"
"""


def morning(days=1):
    """Just after 7:30 in Berlin, some days from now."""
    from zoneinfo import ZoneInfo
    at = dt.datetime.now(ZoneInfo("Europe/Berlin")) + dt.timedelta(days=days)
    return at.replace(hour=7, minute=31, second=0, microsecond=0).timestamp()


class Computer:
    """One pretend computer: its own home folder, clock and scheduler."""

    def __init__(self, base: Path, name: str, folder: str = "company", tz: str = "Europe/Berlin"):
        self.name, self.home, self.tz = name, base / name / "home", tz
        self.root = self.home / folder
        (self.home / "bin").mkdir(parents=True)
        for tool, body in (("crontab", FAKE_CRON), ("claude", f'#!/bin/sh\nif [ "$*" = "auth status" ]; then echo \'{{"loggedIn":true,"authMethod":"claude.ai"}}\'; exit 0; fi\necho "{name}" >> "{base}/ran"\n')):
            (self.home / "bin" / tool).write_text(body)
            (self.home / "bin" / tool).chmod(0o755)

    @contextlib.contextmanager
    def on(self):
        env = {"HOME": str(self.home), "PATH": f"{self.home}/bin:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "TZ": self.tz, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
        try:
            with mock.patch.dict(os.environ, env), mock.patch.object(net, "system_name", return_value="linux"), contextlib.redirect_stdout(io.StringIO()):
                time.tzset()
                yield self
        finally:
            time.tzset()

    def cron(self) -> str:
        path = self.home / "crontab"
        return path.read_text() if path.is_file() else ""

    def sync(self, **kw):
        with self.on():
            if kw.get("accept"):      # the owner looks before a yes
                net.review(self.root)
            return net.sync(self.root, "Europe/Berlin", **kw)

    def job(self, name="brief", now=None):
        with self.on():
            return net.run_job(self.root, name, "Europe/Berlin", now)


NO = " ! [remote rejected] abc -> main (pre-receive hook declined)"


class NetworkCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(time.tzset)
        self.base = Path(tmp.name).resolve()
        self.repo, self.url = self.base / "engine", str(self.base / "shared.git")
        files = {starter.OWNER: 'ai: "claude"\ntime_zone: "Europe/Berlin"\n', "CLAUDE.md": "Home is __HARNESS_HOME__", "x_System/Scripts/tool.py": "#!/usr/bin/python3\nROOT = '__HARNESS_HOME__'\nCACHE = '__HOME__/.cache'\n",
                 "Atlas/note.md": "one\ntwo\nthree\n", "x_System/Assistant/schedules/brief.yaml": 'prompt: "Write the brief"\ncalendar: {"Hour": 7, "Minute": 30}\n',
                 "x_System/Assistant/schedules/listener.yaml": 'prompt: "Listen"\nalways_on: true\n', "x_System/Assistant/schedules/watch.yaml": 'prompt: "Watch"\ninterval: 1800\n', net.DOC: "<!-- computers -->\nx\n<!-- /computers -->\n",
                 # no job runs in a folder without its safety hooks
                 ".claude/settings.json": json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": f"exit 2 # {g[0]}"} for g in starter.MUST_REFUSE]}]}}) + "\n"}
        # Time-zone tests clear the legacy provider pin and exercise managed routing.
        receipt = "x_System/Scripts/action_receipt.py"
        files[receipt] = (net.REPO_ROOT / "system" / receipt).read_text()
        settings = json.loads(files[".claude/settings.json"])
        for event in ("PreToolUse", "PostToolUse"):
            settings["hooks"].setdefault(event, []).append({
                "matcher": ".*", "hooks": [{"type": "command", "command": "python3 " + receipt}]})
        files[".claude/settings.json"] = json.dumps(settings) + "\n"
        for rel, text in files.items():
            p = self.repo / "system" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", self.url], check=True)
        for target, value in (("founder_harness.network.GRACE", 0), ("time.sleep", mock.Mock())):
            patch = mock.patch(target, value)
            patch.start()
            self.addCleanup(patch.stop)

    def first(self, name="studio", **kw):
        c = Computer(self.base, name, **kw)
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.start(c.root, self.url, "Europe/Berlin", name)
        return c

    def more(self, name, folder="work", **kw):
        choices = {k: kw.pop(k) for k in ("read_only", "guard", "auto") if k in kw}
        c = Computer(self.base, name, folder=folder, **kw)
        with c.on():
            net.join(self.url, c.root, sys.executable, name, **choices)
            net.sync(c.root, "Europe/Berlin")
        return c

    def allow(self, c, job="brief", on=None):
        with c.on():
            return net.assign(c.root, job, on, False, "Europe/Berlin")

    def ran(self):
        path = self.base / "ran"
        return path.read_text().split() if path.is_file() else []


class OneComputer(NetworkCase):
    def test_nothing_to_set_up(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            self.assertFalse((c.root / net.ROSTER).exists())
            self.assertIn("One computer", net.status(c.root)[0][0])
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            self.assertIn("30 7 * * *", c.cron())
            with self.assertRaisesRegex(ValueError, "one computer"):
                net.assign(c.root, "brief", ["laptop", "server"], False, "Europe/Berlin")
        due = morning()
        c.job(now=due)
        c.job(now=due + 5)      # the scheduler fires twice: one run
        self.assertEqual(self.ran(), ["laptop"])
        with c.on():
            net.unassign(c.root, "brief", None, "Europe/Berlin")
        self.assertNotIn("brief", c.cron())

    def test_a_moved_folder_keeps_its_jobs_and_your_edits(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            new = c.home / "moved"
            c.root.rename(new)
            done = starter.init_brain(new, self.repo, update=True)
            net.apply(new, "Europe/Berlin")
            self.assertEqual(done.pending, [])
            self.assertIn(str(new), (new / "CLAUDE.md").read_text())
        self.assertIn(f"cd {new}", c.cron())
        self.assertNotIn(f"cd {c.root} ", c.cron())


    def test_a_refused_start_leaves_one_computer_working(self):
        """The owner's jobs kept their schedule but silently stopped when sharing was refused."""
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            (c.root / "Atlas/k.md").write_text("ghp_" + "a1" * 18)
            with self.assertRaisesRegex(ValueError, "jobs run as before"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            self.assertIn("One computer", net.status(c.root)[0][0])
        c.job(now=morning(1))
        self.assertEqual(self.ran(), ["laptop"])
        with c.on():
            (c.root / "Atlas/k.md").write_text("clean")
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
        c.job(now=morning(2))
        self.assertEqual(self.ran(), ["laptop", "laptop"])

    def _failing(self, how, already=False):
        """git where the push fails: "refused" (nothing arrives), "answer lost" (it arrives, only the answer is lost),
        "cut off" (it arrives and then the network is gone) or "never left" (the network is gone before anything arrives)."""
        real, down = net._git, [1] * already

        def git(root, *a, **k):
            if a[0] == "push":
                if how in ("answer lost", "cut off") and not already:
                    self.assertEqual(real(root, *a, **k).returncode, 0)
                down.append(1)
                return subprocess.CompletedProcess(a, 1, "", NO if how == "refused" else "no answer")
            if how in ("cut off", "never left") and down and a[0] in ("ls-remote", "fetch"):
                return subprocess.CompletedProcess(a, 128, "", "could not resolve host")
            return real(root, *a, **k)
        return mock.patch.object(net, "_git", git)

    def _refused(self, c, how="refused", words="jobs run as before"):
        with c.on(), self._failing(how), self.assertRaisesRegex(ValueError, words):
            net.start(c.root, self.url, "Europe/Berlin", "laptop")

    def test_a_refused_start_leaves_nothing_behind_in_git(self):
        """The list of computers stayed in a saved version, so the next git command brought it back and every job stopped."""
        c = Computer(self.base, "laptop")
        other = self.base / "other.git"
        subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
        self._refused(c)
        with c.on():
            with self.assertRaises(ValueError):
                net.sync(c.root, "Europe/Berlin")
            net._git(c.root, "checkout", ".")
            self.assertFalse((c.root / net.ROSTER).exists())
        c.job(now=morning(1))
        self.assertEqual(self.ran(), ["laptop"])
        with c.on():      # nothing arrived at the first address, so another one is fine
            self.assertIn("syncs every 5 minutes", net.start(c.root, str(other), "Europe/Berlin", "laptop")[0])

    def test_a_refused_start_keeps_the_owners_own_history(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            for a in (["init", "-q", "-b", "main"], ["add", "Atlas"], ["commit", "-q", "-m", "mine"]):
                self.assertEqual(net._git(c.root, *a).returncode, 0)
            was = [net._git(c.root, *a).stdout for a in (("rev-parse", "HEAD"), ("ls-files",))]
        self._refused(c)
        with c.on():
            self.assertEqual([net._git(c.root, *a).stdout for a in (("rev-parse", "HEAD"), ("ls-files",))], was)

    def test_start_again_after_only_the_answer_was_lost(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
        self._refused(c, "cut off", "not clear yet")
        with c.on():
            (c.root / "Atlas/later.md").write_text("later")
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
            net.sync(c.root, "Europe/Berlin")
            self.assertEqual(net.sync(c.root, "Europe/Berlin"), ["up to date"])

    def _with_history(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            for a in (["init", "-q", "-b", "main"], ["add", "Atlas"], ["commit", "-q", "-m", "mine1"]):
                self.assertEqual(net._git(c.root, *a).returncode, 0)
        return c

    def _save(self, c, text):
        (c.root / "Atlas/own.md").write_text(text)
        net._git(c.root, "add", "Atlas/own.md")
        self.assertEqual(net._git(c.root, "commit", "-q", "-m", text).returncode, 0)

    def test_start_refuses_while_git_looks_at_an_older_version(self):
        c = self._with_history()
        with c.on():
            self._save(c, "mine2")
            net._git(c.root, "checkout", "-q", "--detach", "HEAD~1")
            was = net._git(c.root, "rev-parse", "main").stdout
            with self.assertRaisesRegex(ValueError, "older saved version"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            self.assertEqual(net._git(c.root, "rev-parse", "main").stdout, was)

    def test_no_version_the_owner_saved_is_lost_when_start_fails_or_is_tried_again(self):
        c, real = self._with_history(), net._git

        def git(root, *a, **k):
            if a[0] != "push":
                return real(root, *a, **k)
            self._save(c, "saved meanwhile")
            return subprocess.CompletedProcess(a, 1, "", NO)
        with c.on():
            with mock.patch.object(net, "_git", git), self.assertRaisesRegex(ValueError, "jobs run as before"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            self.assertIn("saved meanwhile", net._git(c.root, "log", "--format=%s").stdout)
            net._git(c.root, "checkout", ".")
            self.assertFalse((c.root / net.ROSTER).exists())
        self._refused(c, "cut off", "not clear yet")
        with c.on():
            self._save(c, "work A")
            self._save(c, "work B")
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
            net.sync(c.root, "Europe/Berlin")
            log = net._git(c.root, "log", "--format=%s", "origin/main").stdout + net._git(c.root, "log", "--format=%s").stdout
            for text in ("mine1", "saved meanwhile", "work A", "work B"):
                self.assertIn(text, log)
            self.assertEqual((c.root / "Atlas/own.md").read_text(), "work B")
            self.assertEqual(net.sync(c.root, "Europe/Berlin"), ["up to date"])

    def test_a_second_start_that_fails_early_puts_the_branch_back(self):
        for saved_between in (False, True):
            with self.subTest(saved_between):
                self.setUp()
                c, real = self._with_history(), net._git
                self._refused(c, "cut off", "not clear yet")
                with c.on():
                    with self._failing("cut off", already=True):
                        net.remove(c.root, "laptop")
                    if saved_between:
                        self._save(c, "between")
                    was = net._git(c.root, "rev-parse", "HEAD").stdout
                    fail = lambda root, *a, **k: subprocess.CompletedProcess(a, 1, "", "cannot read") if a[0] == "add" else real(root, *a, **k)
                    with mock.patch.object(net, "_git", fail), self.assertRaisesRegex(ValueError, "still on one computer"):
                        net.start(c.root, self.url, "Europe/Berlin", "laptop")
                    self.assertEqual(net._git(c.root, "rev-parse", "HEAD").stdout, was)
                    self.assertFalse((c.root / net.ROSTER).exists())

    def test_a_version_saved_while_start_works_is_never_lost(self):
        for history in (False, True):
            for step in ("add", "push"):
                with self.subTest(history=history, step=step):
                    self.setUp()
                    if history:
                        c = self._with_history()
                    else:
                        c = Computer(self.base, "laptop")
                        with c.on():
                            starter.init_brain(c.root, self.repo)
                            net._git(c.root, "init", "-q", "-b", "main")
                    real, done = net._git, []

                    def git(root, *a, **k):
                        if a[0] == "add" and not done:
                            done.append(1)
                            (c.root / "Atlas/own.md").write_text("owner work")
                            real(root, "add", "Atlas/own.md")
                            self.assertEqual(real(root, "commit", "-q", "-m", "owner work").returncode, 0)
                        if a[0] == step:
                            return subprocess.CompletedProcess(a, 1, "", NO)
                        return real(root, *a, **k)
                    with c.on(), mock.patch.object(net, "_git", git), self.assertRaises(ValueError):
                        net.start(c.root, self.url, "Europe/Berlin", "laptop")
                    with c.on():
                        self.assertIn("owner work", real(c.root, "log", "--format=%s", "main").stdout)

    def _ready(self):
        """One computer with a job on."""
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
        return c

    def test_a_first_version_the_owner_saves_with_everything_in_it_stays(self):
        """The rollback took it for its own and deleted the branch."""
        for history in (False, True):
            with self.subTest(history=history):
                self.setUp()
                c, real, done = self._with_history() if history else self._ready(), net._git, []

                def git(root, *a, **k):
                    if a[0] == "push":
                        return subprocess.CompletedProcess(a, 1, "", NO)
                    r = real(root, *a, **k)
                    if a[0] == "add" and not done:
                        done.append(1)
                        real(root, "add", "-A")
                        self.assertEqual(real(root, "commit", "-q", "-m", "owner work").returncode, 0)
                    return r
                with c.on(), mock.patch.object(net, "_git", git), self.assertRaises(ValueError):
                    net.start(c.root, self.url, "Europe/Berlin", "laptop")
                with c.on():
                    self.assertIn("owner work", real(c.root, "log", "--format=%s", "main").stdout)

    def test_edits_and_staging_during_a_failed_start_stay(self):
        c, real = self._with_history(), net._git

        def git(root, *a, **k):
            if a[0] != "push":
                return real(root, *a, **k)
            (c.root / net.DOC).write_text("my own guide")
            (c.root / "Atlas/half.md").write_text("staged")
            real(root, "add", "Atlas/half.md")
            (c.root / "Atlas/half.md").write_text("not staged")
            return subprocess.CompletedProcess(a, 1, "", NO)
        with c.on():
            with mock.patch.object(net, "_git", git), self.assertRaises(ValueError):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            self.assertEqual((c.root / net.DOC).read_text(), "my own guide")
            self.assertEqual(net._git(c.root, "show", ":Atlas/half.md").stdout, "staged")
            self.assertEqual((c.root / "Atlas/half.md").read_text(), "not staged")

    def test_a_start_that_works_keeps_what_you_staged_and_saved_meanwhile(self):
        for saved in (False, True):
            with self.subTest(saved=saved):
                self.setUp()
                c, real = self._with_history(), net._git

                def git(root, *a, **k):
                    if a[0] == "push" and a[-1].endswith("refs/heads/main"):
                        if saved:
                            self._save(c, "owner work")
                        (c.root / "Atlas/half.md").write_text("staged")
                        real(root, "add", "Atlas/half.md")
                        (c.root / "Atlas/half.md").write_text("not staged")
                    return real(root, *a, **k)
                with c.on():
                    with mock.patch.object(net, "_git", git):
                        net.start(c.root, self.url, "Europe/Berlin", "laptop")
                    self.assertEqual(net._git(c.root, "diff", "--cached", "--name-only").stdout, "Atlas/half.md\n")
                    self.assertEqual(net._git(c.root, "show", ":Atlas/half.md").stdout, "staged")
                    for _ in range(2):      # a sync would replace what is staged, so it waits and says so once
                        with mock.patch.object(net, "_tell") as tell, self.assertRaisesRegex(ValueError, "you staged a version of Atlas/half.md"):
                            net.sync(c.root, "Europe/Berlin")
                        self.assertEqual(tell.call_count, 1 - _)
                    self.assertEqual(net._git(c.root, "show", ":Atlas/half.md").stdout, "staged")
                    net._git(c.root, "restore", "--staged", "Atlas/half.md")
                    net.sync(c.root, "Europe/Berlin")
                    log = net._git(c.root, "log", "--format=%s", "origin/main").stdout
                    self.assertIn("mine1", log)
                    self.assertEqual("owner work" in log, saved)
                    self.assertEqual(net._git(c.root, "status", "--porcelain").stdout, "")
                    self.assertEqual(net._git(c.root, "show", "origin/main:Atlas/half.md").stdout, "not staged")

    def test_a_failed_start_puts_the_git_settings_back(self):
        for how in ("refused", "early"):
            with self.subTest(how=how):
                self.setUp()
                c = self._with_history()
                info, real = c.root / ".git/info", net._git
                with c.on():
                    real(c.root, "config", "core.autocrlf", "true")
                    real(c.root, "config", "merge.harness-json.name", "mine")
                    real(c.root, "config", "filter.harness.process", "my-own-filter")
                    (info / "attributes").write_bytes(b"*.x merge=my-harness\n/Inbox/Notifications.md text\nx_System/** filter=harness")
                    (info / "exclude").write_bytes(b"/.venv/\n*.tmp")
                    was = [sorted(real(c.root, "config", "--local", "--list").stdout.split("\n")), (info / "attributes").read_bytes(), (info / "exclude").read_bytes()]
                    if how == "early":
                        stop = mock.patch.object(net, "_git", lambda root, *a, **k: subprocess.CompletedProcess(a, 1, "", "no") if a[0] == "add" else real(root, *a, **k))
                    else:
                        stop = self._failing("refused")
                    with stop, self.assertRaises(ValueError):
                        net.start(c.root, self.url, "Europe/Berlin", "laptop")
                    self.assertEqual([sorted(real(c.root, "config", "--local", "--list").stdout.split("\n")), (info / "attributes").read_bytes(), (info / "exclude").read_bytes()], was)
                    net.start(c.root, self.url, "Europe/Berlin", "laptop")
                    self.assertTrue((info / "attributes").read_bytes().startswith(was[1]))
                    once = (info / "attributes").read_bytes()
                    net._configure(c.root)
                    self.assertEqual((info / "attributes").read_bytes(), once)

    def test_a_line_you_add_to_git_settings_while_a_start_fails_stays(self):
        c, real = self._with_history(), net._git
        path = c.root / ".git/info/attributes"

        def git(root, *a, **k):
            if a[0] != "push":
                return real(root, *a, **k)
            path.write_bytes(path.read_bytes() + b"*.mine text\n")
            return subprocess.CompletedProcess(a, 1, "", NO)
        with c.on(), mock.patch.object(net, "_git", git), self.assertRaises(ValueError):
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
        self.assertEqual(path.read_bytes().strip(), b"*.mine text")

    def test_a_push_that_timed_out_may_still_arrive(self):
        """The branch was not there yet, so the first computer went back to working alone. Then the push arrived."""
        c, real, late = self._ready(), net._git, []

        def git(root, *a, **k):
            if a[0] == "push":
                late.append(a)
                return subprocess.CompletedProcess(a, 124, "", "timed out")
            return real(root, *a, **k)
        with c.on(), mock.patch.object(net, "_git", git):
            with self.assertRaisesRegex(ValueError, "not clear yet"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            self.assertEqual(net.run_job(c.root, "brief", "Europe/Berlin", morning(1)), 1)
        self.assertEqual(self.ran(), [])
        with c.on():
            self.assertEqual(real(c.root, *late[0]).returncode, 0)
        b = self.more("server-1")
        self.allow(b, on=["server-1"])
        b.sync()
        b.job(now=morning(1))
        c.job(now=morning(1) + 60)
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_job_done_before_sharing_is_not_done_again_by_another_computer(self):
        c = self._ready()
        c.job(now=morning(1))
        with c.on():
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
        b = self.more("server-1")
        self.allow(b, on=["server-1"])
        b.sync()
        b.job(now=morning(1) + 600)
        self.assertEqual(self.ran(), ["laptop"])
        b.job(now=morning(2))
        self.assertEqual(self.ran(), ["laptop", "server-1"])

    def test_a_refused_start_that_left_its_runs_there_can_be_done_again(self):
        c = self._ready()
        c.job(now=morning(1))
        hook = Path(self.url) / "hooks/update"
        hook.write_text('#!/bin/sh\ncase "$1" in refs/heads/*) echo not today >&2; exit 1;; esac\n')
        hook.chmod(0o755)
        self._refused_by_the_server(c)
        c.job(now=morning(2))
        self.assertEqual(self.ran(), ["laptop"] * 2)
        hook.unlink()
        with c.on():
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
        b = self.more("server-1")
        self.allow(b, on=["server-1"])
        b.sync()
        b.job(now=morning(2) + 600)
        self.assertEqual(self.ran(), ["laptop"] * 2)

    def _refused_by_the_server(self, c):
        with c.on(), self.assertRaisesRegex(ValueError, "(?s)not today.*jobs run as before"):
            net.start(c.root, self.url, "Europe/Berlin", "laptop")

    def test_what_stops_a_start_from_finishing_is_told_once(self):
        c, real = self._ready(), net._git

        def git(root, *a, **k):
            r = real(root, *a, **k)
            if a[0] == "push":
                (c.root / ".git/index.lock").write_text("")
            return r
        with mock.patch.object(net.threading.Event, "wait", return_value=False):
            with c.on(), mock.patch.object(net, "_git", git), self.assertRaisesRegex(ValueError, "index.lock"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            with c.on(), mock.patch.object(net, "_tell") as tell:
                for day in (1, 2):
                    net.run_job(c.root, "brief", "Europe/Berlin", morning(day))
                self.assertEqual(tell.call_count, 1)
                with self.assertRaises(ValueError):
                    net.sync(c.root, "Europe/Berlin")
                self.assertEqual(tell.call_count, 1)
                self.assertIn("index.lock", tell.call_args[0][1])
                with net._alone_here(c.root):      # somebody is at work on it right now: that is no trouble
                    net.run_job(c.root, "brief", "Europe/Berlin", morning(3))
                self.assertEqual(tell.call_count, 1)
        (c.root / ".git/index.lock").unlink()
        c.job(now=morning(1))
        self.assertEqual(self.ran(), ["laptop"])

    def test_a_linked_guide_or_list_is_never_written(self):
        for rel in (net.DOC, net.ROSTER):
            with self.subTest(rel=rel):
                self.setUp()
                c, away = self._ready(), self.base / "away.md"
                away.write_text("<!-- computers -->\nmy own\n<!-- /computers -->\n")
                (c.root / rel).unlink(missing_ok=True)
                (c.root / rel).parent.mkdir(parents=True, exist_ok=True)
                (c.root / rel).symlink_to(away)
                with c.on(), contextlib.suppress(ValueError):
                    net.start(c.root, self.url, "Europe/Berlin", "laptop")
                self.assertIn("my own", away.read_text())
                self.assertTrue((c.root / rel).is_symlink())
                if rel == net.DOC:
                    c.job(now=morning(1))
                    self.assertEqual(self.ran(), ["laptop"])

    def test_when_only_the_answer_was_lost_the_folder_is_shared(self):
        c = self._ready()
        with c.on(), self._failing("answer lost"):
            self.assertIn("now a network", net.start(c.root, self.url, "Europe/Berlin", "laptop")[0])
        with c.on():
            self.assertEqual(list(net.roster(c.root)["computers"]), ["laptop"])

    def test_a_start_nobody_can_confirm_runs_no_job_until_it_is_settled(self):
        """Both computers ran the job: the first thought it was alone, the second had joined."""
        c = self._ready()
        self._refused(c, "cut off", "not clear yet")
        b = self.more("server-1")
        self.allow(b, on=["server-1"])
        b.sync()
        with c.on(), self._failing("cut off", already=True):
            self.assertEqual(net.run_job(c.root, "brief", "Europe/Berlin", morning(1)), 1)
            said, code = net.status(c.root)
        self.assertEqual(code, 1)
        self.assertIn("network remove laptop", "\n".join(said))
        b.job(now=morning(1))
        self.assertEqual(self.ran(), ["server-1"])
        with c.on():      # back online: one command settles it
            with mock.patch.object(net, "_send") as send:
                self.assertEqual(net.status(c.root)[1], 1)      # looking sends nothing and settles nothing
            self.assertFalse(send.called)
            self.assertTrue(net.local(c.root)["starting"])
            self.assertIn("did reach", net.sync(c.root, "Europe/Berlin")[0])
        c.sync()
        c.job(now=morning(1) + 60)
        self.assertEqual(self.ran(), ["server-1"])
        with c.on():
            self.assertEqual(sorted(net.roster(c.root)["computers"]), ["laptop", "server-1"])

    def test_a_job_settles_an_unclear_start_by_itself(self):
        for how in ("cut off", "never left"):
            with self.subTest(how=how):
                self.setUp()
                c = self._ready()
                self._refused(c, how, "not clear yet")
                c.job(now=morning(1))      # the repository answers again
                self.assertEqual(self.ran(), ["laptop"])
                with c.on():
                    self.assertTrue(net.roster(c.root))      # it never arrived, so it was sent again

    def test_one_command_ends_an_unclear_start_when_the_repository_is_gone(self):
        c = self._ready()
        self._refused(c, "never left", "network remove laptop")
        Path(self.url).rename(self.url + ".gone")
        c.job(now=morning(1))
        self.assertEqual(self.ran(), [])
        with c.on(), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(starter.run_network(c.root, "remove", "laptop"), 0)
            self.assertIn("One computer", net.status(c.root)[0][0])
            self.assertFalse(net.shared(c.root))
        c.job(now=morning(1))
        self.assertEqual(self.ran(), ["laptop"])

    def test_a_start_that_was_killed_settles_too(self):
        for step, network in (("add", False), ("push", True), ("update-ref", True)):
            with self.subTest(step=step):
                self.setUp()
                c, real = self._ready(), net._git

                def git(root, *a, **k):
                    if a[0] == step:
                        raise SystemExit("killed")
                    return real(root, *a, **k)
                with c.on(), mock.patch.object(net, "_git", git), mock.patch.object(net, "_undo", lambda root: None), self.assertRaises(SystemExit):
                    net.start(c.root, self.url, "Europe/Berlin", "laptop")
                with c.on():
                    with contextlib.suppress(ValueError):      # taken back: the folder is not shared
                        net.sync(c.root, "Europe/Berlin")
                    self.assertEqual(bool(net.roster(c.root)), network)
                    if network:
                        self.assertEqual(net.sync(c.root, "Europe/Berlin")[-1], "up to date")

    def test_a_schedule_the_computer_refuses_does_not_hide_that_the_network_started(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            with mock.patch.object(net, "turn_on", side_effect=ValueError("cron said no")):
                self.assertIn("does not sync by itself yet", net.start(c.root, self.url, "Europe/Berlin", "laptop")[0])
            net.sync(c.root, "Europe/Berlin")
            self.assertIn(net.SYNC, net.installed(c.root))

    def test_sleep_does_not_stop_a_listener_on_one_computer(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.home / "bin/claude").write_text("#!/bin/sh\nexec sleep 6\n")
            net.assign(c.root, "listener", None, False, "Europe/Berlin")
            t0, real = time.monotonic(), net._clock
            with mock.patch.object(net, "_clock", lambda: real() + (3600 if time.monotonic() - t0 > 2 else 0)):
                net.run_job(c.root, "listener", "Europe/Berlin")
            self.assertNotIn("shared repository", net.local(c.root)["runs"]["listener"].get("note", ""))


class ManyComputers(NetworkCase):
    def test_six_computers_share_one_folder_with_their_own_paths(self):
        a = self.first()
        rest = [self.more(n) for n in ("laptop", "server-1", "server-2", "server-3", "server-4")]
        for c in rest:
            self.assertEqual((c.root / "x_System/Scripts/tool.py").read_text(), f"#!{c.root}/.harness/bin/python3\nROOT = '{c.root}'\nCACHE = '{c.home}/.cache'\n")
            self.assertEqual(net._git(c.root, "status", "--porcelain").stdout, "")
        a.sync()
        self.assertEqual(len(net.roster(a.root)["computers"]), 6)
        raw = subprocess.run(["git", "-C", self.url, "show", "main:x_System/Scripts/tool.py"], capture_output=True, text=True).stdout
        self.assertIn("ROOT = '__HARNESS_HOME__'", raw)
        everything = subprocess.run(["git", "-C", self.url, "grep", "-l", str(self.base), "main"], capture_output=True, text=True).stdout
        self.assertEqual(everything, "", "a computer's own paths reached the shared repository")
        self.assertIn("server-4", (a.root / net.DOC).read_text())
        with a.on():
            self.assertIn("6 computers", net.status(a.root)[0][0])

    def test_an_update_on_one_computer_counts_for_all(self):
        a, b = self.first(), self.more("server-1", guard=False)
        (self.repo / "system/CLAUDE.md").write_text("v2 __HARNESS_HOME__")
        with a.on():
            self.assertEqual(starter.init_brain(a.root, self.repo, update=True).updated, ["CLAUDE.md"])
        a.sync()
        b.sync()
        self.assertEqual((b.root / "CLAUDE.md").read_text(), f"v2 {b.root}")
        with b.on():
            done = starter.init_brain(b.root, self.repo, update=True)
        self.assertEqual((done.created, done.updated, done.pending), ([], [], []))

    def test_a_job_starts_only_after_a_yes_on_that_computer(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.assertIn("after you say yes there", self.allow(a, on=["server-1"]))
        a.sync()
        self.assertTrue(any("waits for your yes" in l for l in b.sync()))
        self.assertNotIn("brief", b.cron())
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        self.allow(b)
        self.assertIn("brief", b.cron())
        self.assertNotIn("brief", a.cron())
        b.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_backup_steps_in_and_nothing_runs_twice(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        self.allow(a, on=["studio", "server-1", "server-2"])
        a.sync()
        for x in (b, c):
            x.sync()
            self.allow(x)
        for x in (a, b, c):
            x.job(now=morning(1))
        self.assertEqual(self.ran(), ["studio"])
        for x in (b, c, a):      # studio is asleep and wakes last
            x.job(now=morning(2))
        self.assertEqual(self.ran(), ["studio", "server-1"])

    def test_two_computers_asking_at_the_same_moment_get_one_yes(self):
        a, b = self.first(), self.more("server-1")
        ref, real, raced = "refs/harness/jobs/brief", net._write_ref, []

        def slow(root, r, data, expect):
            if not raced:      # b claims between a's look and a's write
                raced.append(1)
                real(b.root, r, {**data, "by": "server-1"}, expect)
            return real(root, r, data, expect)
        with a.on(), mock.patch.object(net, "_write_ref", slow):
            self.assertEqual(net._claim(a.root, "brief", "studio", 5.0, "2027-01-04T07:30")[0], "wait")      # until server-1 says it starts
        self.assertEqual(net._read_ref(a.root, ref)[1]["by"], "server-1")

    def test_cut_off_from_the_repository_a_shared_job_does_not_run(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        Path(self.url).rename(self.url + ".gone")
        self.assertEqual(a.job(now=morning()), 1)
        self.assertEqual(self.ran(), [])

    def test_a_repeating_job_runs_once_each_time_and_goes_back_to_the_first_computer(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        self.allow(a, "watch", ["studio", "server-1", "server-2"])
        a.sync()
        for x in (b, c):
            x.sync()
            self.allow(x, "watch")
        start = (int(time.time()) // 1800 + 48) * 1800
        a.job("watch", start - 1000)
        with mock.patch.object(net, "GRACE", 900):      # half an hour, three computers: each waits 900 seconds more
            for at, who, ran in ((60, c, 1), (70, b, 1), (80, a, 2), (910, b, 2), (1700, c, 2),      # studio is up
                                 (1800 + 300, c, 2), (1800 + 460, b, 2), (1800 + 910, b, 3), (1800 + 950, c, 3),      # studio is off, server-1 steps in
                                 (1800 + 1000, a, 3), (3600 + 5, a, 4), (3600 + 700, b, 4)):      # studio is back and waits for the next one
                who.job("watch", start + at)
                self.assertEqual(len(self.ran()), ran, at)
        self.assertEqual(self.ran(), ["studio", "studio", "server-1", "studio"])

    def test_two_computers_can_join_at_the_same_moment(self):
        self.first()
        both = [Computer(self.base, n) for n in ("server-1", "server-2")]
        for c in both:
            with c.on():
                net.join(self.url, c.root, sys.executable, c.name)
        for c in (*both, both[0]):
            c.sync()
        for c in both:
            self.assertEqual(set(net.roster(c.root)["computers"]), {"studio", "server-1", "server-2"})
            self.assertIn("server-2", (c.root / net.DOC).read_text())
            self.assertIn("server-1", (c.root / net.DOC).read_text())

    def test_every_hour_of_an_hourly_job_reaches_the_last_backup(self):
        job = {"calendar": {"Minute": 0}}
        with mock.patch.object(net, "GRACE", 900):
            wait = net._wait(5)
            slots = [net._due(job, "UTC", 1798761600 + h * 3600 + 4500 - wait + 1)[0] for h in range(5)]
            self.assertEqual(net.wake_times(job, "UTC", place=5), [{"Minute": 15}])
        self.assertEqual(len(set(slots)), 5)

    def test_a_computer_that_cannot_run_the_job_leaves_it_to_the_backup(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        (a.home / "bin/claude").unlink()
        with mock.patch.object(net.shutil, "which", lambda n, real=net.shutil.which: None if n == "claude" and os.environ["HOME"] == str(a.home) else real(n)):
            self.assertEqual(a.job(now=morning()), 1)
            b.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_job_that_fails_to_start_after_the_claim_is_given_back(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        with mock.patch.object(net, "command", return_value=["/no/such/program"]):
            self.assertEqual(a.job(now=morning()), 1)
        b.job(now=morning())
        a.job(now=morning() + 60)
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_removed_computer_and_its_successor_run_a_job_once(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a)
        a.sync()
        b.sync()
        with b.on():      # studio is off, so it does not hear about this
            net.remove(b.root, "studio")
            net.assign(b.root, "brief", ["server-1"], False, "Europe/Berlin")
        b.sync()
        a.job(now=morning())      # studio is back before its next sync, and first to ask
        b.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def listener(self, *names):
        """A job that never stops, on the first computer. Its program runs until it is stopped."""
        a, rest = self.first(), [self.more(n) for n in names]
        for c in (a, *rest):
            (c.home / "bin/claude").write_text(f'#!/bin/sh\necho "{c.name}" >> "{self.base}/ran"\nexec sleep 60\n')
        a.sync()
        return a, *rest

    def test_a_job_that_never_stops_leaves_its_old_home_before_it_starts_in_the_new_one(self):
        a, b = self.listener("server-1")
        self.allow(a, "listener")
        a.sync()
        b.sync()
        moved = []

        def look(root, real=net._shared_roster):      # while studio runs it, the owner moves it on server-1
            if root == a.root and self.ran() and not moved:
                moved.append(1)
                with b.on():
                    self.assertEqual(b_try(), 0)
                self.assertEqual(self.ran(), ["studio"], "server-1 waits while studio still runs it")
            return real(root)

        def b_try():
            data = net.roster(b.root)
            data["jobs"]["listener"] = {"on": ["server-1"]}
            net._save_roster(b.root, data)
            net._commit(b.root)
            net._git(b.root, "push", "-q", "origin", f"HEAD:{net._branch(b.root)}")
            with net._edit_local(b.root) as d:
                d["jobs"]["listener"] = {"commands": False}
            return net.run_job(b.root, "listener", "Europe/Berlin")
        with mock.patch.object(net, "BEAT", 1), mock.patch.object(net, "_shared_roster", look):
            a.job("listener")
        self.assertTrue(moved)
        with a.on():
            self.assertIn("moved", net.local(a.root)["runs"]["listener"]["note"])
        self.assertEqual(net._read_ref(b.root, "refs/harness/jobs/listener")[1]["by"], "")
        (b.home / "bin/claude").write_text(f'#!/bin/sh\necho "server-1" >> "{self.base}/ran"\n')
        b.job("listener")
        self.assertEqual(self.ran(), ["studio", "server-1"])

    def test_a_listener_from_before_the_network_starts_again_inside_it(self):
        c = Computer(self.base, "studio")
        (c.home / "bin/claude").write_text(f'#!/bin/sh\necho studio >> "{self.base}/ran"\nexec sleep 60\n')
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "listener", None, False, "Europe/Berlin")

        def look(root, real=net.local):
            if self.ran() and not (c.root / net.ROSTER).exists():
                (c.root / net.ROSTER).parent.mkdir(parents=True, exist_ok=True)
                net._save_roster(c.root, {"computers": {"studio": {}}, "jobs": {}})
            return {**real(root), "computer": "studio"} if self.ran() else real(root)
        with mock.patch.object(net, "BEAT", 0), mock.patch.object(net, "local", look):
            c.job("listener")
        with c.on():
            self.assertIn("shared now", net.local(c.root)["runs"]["listener"]["note"])

    def test_a_listener_stops_when_its_words_changed(self):
        a, b = self.listener("server-1")
        self.allow(a, "listener")
        a.sync()
        b.sync()
        changed = []

        def look(root, real=net._shared_roster):
            if root == a.root and self.ran() and not changed:
                changed.append(1)
                path = b.root / net.JOBS / "listener.yaml"
                path.write_text(path.read_text().replace("Listen", "Listen closely"))
                b.sync()
            return real(root)
        with mock.patch.object(net, "BEAT", 1), mock.patch.object(net, "_shared_roster", look):
            a.job("listener")
        with a.on():
            self.assertIn("another version", net.local(a.root)["runs"]["listener"]["note"])
        a.job("listener")
        self.assertEqual(self.ran(), ["studio"], "it waits until both have the same version")

    def test_a_slow_network_does_not_hold_up_the_stop(self):
        a, = self.listener()
        self.allow(a, "listener")
        a.sync()
        hang = threading.Event()
        self.addCleanup(hang.set)

        def look(root, real=net._shared_roster):
            return hang.wait(30) and None if self.ran() else real(root)
        began = time.monotonic()
        with mock.patch.object(net, "BEAT", 0), mock.patch.object(net, "LEASE", 3), mock.patch.object(net, "_shared_roster", look):
            a.job("listener")
        self.assertLess(time.monotonic() - began, 28)

    def test_a_job_ends_when_its_keeper_is_killed(self):
        keeper = subprocess.Popen([sys.executable, "-c", "import subprocess,sys,time\np=subprocess.Popen([sys.executable,'-I','-c',sys.argv[1],'/bin/sh','-c','sleep 60 & sleep 60'],stdin=subprocess.PIPE,start_new_session=True)\nprint(p.pid,flush=True)\ntime.sleep(60)", net.TIED], stdout=subprocess.PIPE, text=True)
        group = int(keeper.stdout.readline())
        threading.Event().wait(1)
        os.killpg(group, 0)
        keeper.kill()
        keeper.wait()
        keeper.stdout.close()
        for _ in range(100):
            try:
                os.killpg(group, 0)
            except (ProcessLookupError, PermissionError):
                return
            threading.Event().wait(0.1)
        self.fail("the job outlived its keeper")

    def test_two_computers_with_one_name_never_both_run_a_job(self):
        a = self.first()
        same = [Computer(self.base / d, "server-1") for d in ("one", "two")]
        for c in same:
            (c.home / "bin/claude").write_text(f'#!/bin/sh\necho "{c.home.parent.parent.name}" >> "{self.base}/ran"\n')
            with c.on():
                net.join(self.url, c.root, sys.executable, "server-1")
        for c in (*same, a):
            c.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        for c in same:
            c.sync()
        self.allow(same[0])
        with self.assertRaisesRegex(ValueError, "another computer has its name"):
            self.allow(same[1])
        self.assertTrue(any("is called server-1 too" in l for l in same[1].sync()))
        for c in same:
            c.job(now=morning())
        self.assertEqual(self.ran(), ["one"])

    def test_a_changed_time_waits_until_both_computers_agree(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        (a.root / net.JOBS / "brief.yaml").write_text('prompt: "Write the brief"\ncalendar: {"Hour": 8, "Minute": 30}\n')
        a.sync()
        b.sync()      # held for a yes, so b still has 7:30
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        a.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["studio"])

    def test_settings_from_another_computer_run_nothing_while_joining(self):
        a, seen = self.first(), []
        settings = a.root / starter.OWNER
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text('name: "Maya\'; import os #"\ncompany: "Acme & Co"\n')
        fills = a.root / starter.FILLS
        fills.parent.mkdir(parents=True, exist_ok=True)
        fills.write_text(json.dumps({"import json": "import evil", starter.STAND_INS["company"]: "Acme"}))
        with mock.patch.object(starter, "init_brain", side_effect=lambda *k, owner=None, **kw: seen.append((owner, json.loads((k[0] / starter.FILLS).read_text()) if (k[0] / starter.FILLS).is_file() else {}))):
            odd = starter._not_ours(a.root, self.repo)
        self.assertEqual(seen[0][0].get("company"), "Acme & Co")
        self.assertNotIn("name", seen[0][0])
        self.assertEqual(seen[-1][1], {starter.STAND_INS["company"]: "Acme"})
        self.assertEqual(odd[:2], [starter.OWNER, starter.FILLS])

    def times(self, c, calendar):
        (c.root / net.JOBS / "brief.yaml").write_text(f'prompt: "Write the brief"\ncalendar: {calendar}\n')

    def told(self):
        said = []
        patch = mock.patch.object(net, "_tell", lambda root, text: said.append(text) if "did not run" in text else None)
        patch.start()
        self.addCleanup(patch.stop)
        return said

    def test_a_job_that_ran_today_does_not_run_again_when_its_time_moves(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])
        self.times(a, '{"Hour": 8, "Minute": 30}')
        a.sync()
        b.sync()
        b.sync(accept=True)
        for c in (b, a):      # the one that did not run it asks first
            c.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["studio"])
        self.times(a, '[{"Hour": 8, "Minute": 30}, {"Hour": 18, "Minute": 0}]')
        a.sync()
        b.sync()
        b.sync(accept=True)
        b.job(now=morning() + 11 * 3600)      # a second time is a second run
        self.assertEqual(self.ran(), ["studio", "server-1"])
        a.job(now=morning(2) + 3600)
        self.assertEqual(self.ran(), ["studio", "server-1", "studio"])

    def test_a_moved_run_is_remembered_after_another_run_of_the_day(self):
        """Ran at 07:30, that run moved to 12:00, then the 09:00 run came in between. Noon is not a new run."""
        a, b = self.first(), self.more("server-1")
        self.times(a, '[{"Hour": 7, "Minute": 30}, {"Hour": 9, "Minute": 0}, {"Hour": 15, "Minute": 0}]')
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        b.sync(accept=True)
        self.allow(b)
        a.job(now=morning())
        self.times(a, '[{"Hour": 9, "Minute": 0}, {"Hour": 12, "Minute": 0}, {"Hour": 15, "Minute": 0}]')
        a.sync()
        b.sync()
        b.sync(accept=True)
        a.job(now=morning() + 1.5 * 3600)
        for c in (b, a):
            c.job(now=morning() + 4.5 * 3600)
        self.assertEqual(self.ran(), ["studio"] * 2)
        for c in (b, a):
            c.job(now=morning() + 7.5 * 3600)
        self.assertEqual(len(self.ran()), 3)

    def test_one_computer_moves_a_time_without_a_second_run(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
        c.job(now=morning())
        self.times(c, '{"Hour": 8, "Minute": 30}')
        c.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["laptop"])
        c.job(now=morning(2) + 3600)
        self.assertEqual(self.ran(), ["laptop"] * 2)

    def test_a_run_that_never_started_does_not_count_when_the_time_moves(self):
        a = self.first()
        a.sync()
        self.allow(a)
        a.sync()
        with mock.patch.object(net, "command", return_value=["/no/such/tool"]):
            self.assertEqual(a.job(now=morning()), 1)
        self.times(a, '{"Hour": 8, "Minute": 30}')
        a.sync()
        a.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["studio"])

    def test_skipped_times_are_named_once_and_only_the_newest_runs(self):
        said = self.told()
        a, b = self.first(), self.more("server-1")
        self.times(a, '[{"Hour": 7, "Minute": 30}, {"Hour": 9, "Minute": 0}, {"Hour": 11, "Minute": 0}]')
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        b.sync(accept=True)
        self.allow(b)
        for c in (a, b):
            c.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])
        said.clear()      # late in the day, a time between turning it on and this morning was missed too
        for c in (b, a):      # both slept from 8 until 11:30
            c.job(now=morning() + 4 * 3600)
        self.assertEqual(self.ran(), ["studio", "server-1"])
        self.assertEqual(len(said), 1)
        self.assertIn("09:00", said[0].split("Only")[0])
        self.assertNotIn("07:30", said[0])
        self.assertNotIn("11:00", said[0].split("Only")[0])

    def test_a_run_missed_by_too_much_is_named_once(self):
        said = self.told()
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        for c in (a, b):
            c.job(now=morning() + 13 * 3600)      # it was on, and nobody was awake for its very first time
        self.assertEqual((self.ran(), len(said)), ([], 1), said)
        said.clear()
        for c in (b, a, b):
            c.job(now=morning(3) + 13 * 3600)
        self.assertEqual(self.ran(), [])
        self.assertEqual(len(said), 1, said)
        self.assertIn("12 hours", said[0])
        a.job(now=morning(4))
        self.assertEqual((self.ran(), len(said)), (["studio"], 1))

    def test_which_run_a_moved_time_stands_for(self):
        for old, done, new, at, had in (("07:30", 1, "08:30", 1, True), ("07:30", 1, "08:30 18:00", 2, False), ("09:00 11:00 15:00", 2, "11:00 15:00", 2, False),
                                        ("09:00 11:00 15:00", 2, "11:00 16:00", 2, False), ("09:00 11:00 15:00", 1, "10:00 12:00 15:00", 1, True), ("09:00 11:00 15:00", 1, "10:00 12:00 15:00", 2, False),
                                        ("06:45 08:30", 1, "08:30", 1, False)):
            with self.subTest(old=old, new=new, at=at):
                self.assertEqual(net._had(["2027-01-04", done, old.split()], ["2027-01-04", at, new.split()]), had)

    def test_a_run_from_before_sharing_counts_when_the_time_moves(self):
        a = Computer(self.base, "studio")
        with a.on():
            starter.init_brain(a.root, self.repo)
            net.assign(a.root, "brief", None, False, "Europe/Berlin")
        a.job(now=morning())
        with a.on():
            net.start(a.root, self.url, "Europe/Berlin", "studio")
        b = self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        self.times(a, '{"Hour": 8, "Minute": 30}')
        a.sync()
        b.sync()
        b.sync(accept=True)
        self.allow(b)
        for c in (b, a):
            c.job(now=morning() + 2 * 3600)
        self.assertEqual(self.ran(), ["studio"])

    def test_a_file_only_this_computer_has_is_never_written_over(self):
        a, b = self.first(), self.more("server-1")
        (a.root / ".git/info/exclude").open("a").write("\nPayroll.md\n")
        mine = a.root / "Atlas/Payroll.md"
        mine.write_text("my only copy")
        (b.root / "Atlas/Payroll.md").write_text("theirs")
        b.sync()
        with self.assertRaisesRegex(ValueError, "Payroll.md"):
            a.sync()
        self.assertEqual(mine.read_text(), "my only copy")
        mine.rename(mine.with_name("Mine.txt"))
        a.sync()
        self.assertEqual(mine.read_text(), "theirs")

    def test_an_ignore_list_that_hides_the_safety_files_stops_the_start(self):
        c = Computer(self.base, "studio")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.root / ".gitignore").write_text("*.json\n")
            with self.assertRaisesRegex(ValueError, "gitignore"):
                net.start(c.root, self.url, "Europe/Berlin", "studio")

    def test_a_note_on_a_read_only_computer_does_not_stop_its_updates(self):
        a = self.first()
        with a.on():
            net.add(a.root, "server-1", None, "")
        a.sync()
        b = self.more("server-1", read_only=True)
        for n in (1, 2):
            (a.root / net.TOLD).parent.mkdir(exist_ok=True)
            with (a.root / net.TOLD).open("a") as f:
                f.write(f"\nfrom studio {n}\n")
            a.sync()
            (b.root / net.TOLD).parent.mkdir(exist_ok=True)
            with (b.root / net.TOLD).open("a") as f:
                f.write(f"\nfrom here {n}\n")
            b.sync()
            text = (b.root / net.TOLD).read_text()
            for k in range(1, n + 1):
                self.assertEqual((text.count(f"from studio {k}"), text.count(f"from here {k}")), (1, 1), text)

    def test_two_different_changes_to_one_computer_are_named(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            net.change(a.root, "server-1", ["always-on"], None)
        with b.on():
            net.change(b.root, "server-1", ["backup"], None)
        a.sync()
        self.assertTrue(any("always-on" in s and "backup" in s for s in b.sync()))

    def test_a_computer_that_lost_its_access_says_so(self):
        a, said = self.first(), []
        shutil.move(self.url, self.url + ".gone")
        with mock.patch.object(net, "_tell", lambda root, text: said.append(text)):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "no longer lets"):
                    a.sync()
        self.assertEqual(len(said), 1)

    def test_a_clone_of_an_empty_repository_can_be_set_up(self):
        c = Computer(self.base, "studio")
        with c.on():
            subprocess.run(["git", "clone", "-q", self.url, str(c.root)], check=True, capture_output=True)
            starter.init_brain(c.root, self.repo)
            net.start(c.root, self.url, "Europe/Berlin", "studio")
        self.assertIn("up to date", c.sync())

    def test_a_new_time_zone_pauses_a_computer_that_still_has_the_old_one(self):
        a, b = self.first(), self.more("server-1")
        settings = a.root / starter.OWNER
        settings.write_text('time_zone: "Europe/Berlin"\n')
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        for _ in range(2):
            b.sync(accept=True)
        self.allow(b)
        settings.write_text('time_zone: "America/Los_Angeles"\n')
        a.sync()
        b.sync()
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        with b.on():
            self.assertIn("time zone", net.local(b.root)["runs"]["brief"]["note"])

    def test_turning_a_job_off_is_shared_while_other_changes_wait(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        (b.root / "x_System/Scripts/tool.py").write_text("print('changed')")
        b.sync()
        with a.on():
            with self.assertRaisesRegex(ValueError, "not on sever-1"):
                net.unassign(a.root, "brief", ["sever-1"], "Europe/Berlin")
            net.unassign(a.root, "brief", None, "Europe/Berlin")
        self.assertTrue(any("wait for your yes" in l for l in a.sync()))
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        a.sync(accept=True)
        b.sync()
        for c in (a, b):
            self.assertEqual(net.roster(c.root)["jobs"], {})
            self.assertIn("changed", (c.root / "x_System/Scripts/tool.py").read_text())

    def test_an_old_assignment_is_not_sent_again_after_someone_turned_it_off(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (b.root / "x_System/Scripts/tool.py").write_text("print('changed')")
        b.sync()
        a.sync()      # a review waits on studio from here on
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        self.assertIn("brief", net.roster(b.root)["jobs"])
        with b.on():
            net.unassign(b.root, "brief", None, "Europe/Berlin")
        b.sync()
        for _ in range(2):
            a.sync()
            b.sync()
            self.assertEqual((net.roster(a.root)["jobs"], net.roster(b.root)["jobs"]), ({}, {}))
        a.sync(accept=True)
        b.sync()
        self.assertEqual((net.roster(a.root)["jobs"], net.roster(b.root)["jobs"]), ({}, {}))
        self.assertIn("changed", (a.root / "x_System/Scripts/tool.py").read_text())

    def test_the_list_stays_right_when_the_waiting_change_is_taken_back(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        tool = b.root / "x_System/Scripts/tool.py"
        was = tool.read_text()
        tool.write_text("print('changed')")
        b.sync()
        a.sync()
        self.allow(a, on=["studio"])
        a.sync()
        b.sync()
        with b.on():
            net.unassign(b.root, "brief", None, "Europe/Berlin")
        tool.write_text(was)
        b.sync()
        a.sync()
        b.sync()
        self.assertEqual((net.roster(a.root)["jobs"], net.roster(b.root)["jobs"]), ({}, {}))

    def test_off_means_off_everywhere_or_says_it_is_not(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(b, on=["server-1"])
        b.sync()      # studio has not heard of this yet
        with a.on(), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(starter.run_schedules(a.root, disable="brief"), 0)
        self.assertIn("brief is off", out.getvalue())
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        b.sync()
        self.allow(b, on=["server-1"])
        b.sync()
        a.sync()
        Path(self.url).rename(self.url + ".gone")
        with a.on(), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(starter.run_schedules(a.root, disable="brief"), 1)
        self.assertIn("not confirmed", out.getvalue())

    def test_a_folder_that_sends_somewhere_else_is_refused(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            for cmd in (["init", "-q", "-b", "main"], ["remote", "add", "origin", self.url], ["remote", "set-url", "--push", "origin", "https://git.example.org/open.git"]):
                net._git(c.root, *cmd)
            with mock.patch.object(net, "_public", return_value=None), self.assertRaisesRegex(ValueError, "sends to"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")

    def test_a_join_that_cannot_be_checked_stays_closed(self):
        self.first()
        c = Computer(self.base, "server-1")
        with c.on(), mock.patch.object(starter, "_not_ours", side_effect=ValueError("not valid JSON")):
            with self.assertRaisesRegex(ValueError, "not valid JSON"):
                starter.run_join(self.url, c.root, repo_root=self.repo, name="server-1")
            self.assertEqual(c.cron(), "")
            self.assertTrue((net._own_dir(c.root) / "joined").is_file())

    def test_a_join_without_a_scheduler_is_finished_later(self):
        a = self.first()
        for read_only in (False, True):
            name = "reader" if read_only else "server-1"
            c = Computer(self.base, name)
            if read_only:
                with a.on():
                    net.add(a.root, name, [], "")
                a.sync()
            with c.on(), contextlib.redirect_stdout(io.StringIO()) as said:
                with mock.patch.object(net, "_cron", side_effect=ValueError("this computer has no cron")):
                    self.assertEqual(starter.run_join(self.url, c.root, repo_root=self.repo, name=name, read_only=read_only), 1)
                self.assertIn("has no cron", said.getvalue())
                self.assertIn("network sync", said.getvalue())
                self.assertEqual(c.cron(), "")
                net.sync(c.root, "Europe/Berlin", accept=True)
            self.assertIn("network sync", c.cron())
        a.sync()
        self.assertIn("server-1", net.roster(a.root)["computers"])

    def test_a_misspelled_job_is_not_reported_as_off(self):
        a = self.first()
        with a.on(), self.assertRaisesRegex(ValueError, "nothing was turned off"):
            starter.run_schedules(a.root, disable="breif")

    def test_a_copy_of_a_computer_does_not_take_its_lease(self):
        a = self.first()
        with a.on():
            for lease, boot, over in (("one boot-1", "boot-1", True), ("one boot-1", "boot-2", False), ("two boot-1", "boot-1", False)):
                with net._edit_local(a.root) as d:
                    d["runs"]["listener"] = {"lease": "one boot-1"}
                with mock.patch.object(net, "_boot", return_value=boot):
                    self.assertEqual(net._lease_over(a.root, "listener", "abc", {"by": "studio", "lease": lease}), over)
        self.assertTrue(net._boot())

    def test_a_server_of_your_own_needs_your_word_that_it_is_private(self):
        c = Computer(self.base, "laptop")
        with c.on(), mock.patch.object(net, "_public", return_value=None):
            starter.init_brain(c.root, self.repo)
            with self.assertRaisesRegex(ValueError, "--private"):
                net.start(c.root, "git@git.example.org:team/notes.git", "Europe/Berlin", "laptop")
        self.assertFalse((c.root / ".git").exists())

    def _history(self, c, parents, files):
        """A saved version made by hand: the first parent's files, with these changed (None takes one out)."""
        git = lambda *a: self._git(c, *a)
        git("checkout", "-q", "-f", "--detach", parents[0])
        for name, text in files.items():
            p = c.root / name
            if text is None:
                p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
        git("add", "-A")
        return git("commit-tree", git("write-tree"), *[y for p in parents for y in ("-p", p)], "-m", "notes")

    def _git(self, c, *args):
        r = net._git(c.root, *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_a_script_hidden_in_an_older_shared_version_still_waits_for_a_yes(self):
        """Two histories that meet at two points: git joins from both, so the check has to look at both."""
        tool, bad = "x_System/Scripts/tool.py", "#!/usr/bin/python3\nprint('changed elsewhere')\n"
        a, b = self.first(), self.more("server-1")
        a.sync()
        with b.on():
            self._git(b, "fetch", "-q", "origin")
            base, good = self._git(b, "rev-parse", "origin/main"), (b.root / tool).read_text()
            old = self._history(b, [base], {tool: bad})
            x, y = self._history(b, [old], {tool: good}), self._history(b, [old], {"Inbox/c.md": "c\n"})
            one, two = self._history(b, [x, y], {"Inbox/c.md": "c\n"}), self._history(b, [y, x], {"Inbox/d.md": "d\n"})
        before = (a.root / tool).read_text()
        for version in (one, two):
            with b.on():
                self._git(b, "push", "-q", "-f", "origin", f"{version}:refs/heads/main")
            said = a.sync()
            self.assertEqual((a.root / tool).read_text(), before, said)
        self.assertIn("wait for your yes", " ".join(said))

    def test_an_edit_to_a_note_never_follows_it_into_a_skill(self):
        a, b = self.first(), self.more("server-1")
        note, skill = "Inbox/draft.md", "x_System/Skills/new/SKILL.md"
        (a.root / note).parent.mkdir(exist_ok=True)
        (a.root / note).write_text("".join(f"step {i}\n" for i in range(12)))
        a.sync()
        b.sync()
        (b.root / note).write_text((b.root / note).read_text() + "step: something new\n")
        b.sync()
        (a.root / skill).parent.mkdir(parents=True)
        (a.root / note).rename(a.root / skill)
        with self.assertRaisesRegex(ValueError, "two computers"):
            a.sync()
        self.assertNotIn("something new", (a.root / skill).read_text())

    def test_a_yes_does_not_cover_what_came_after_the_look(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        tool = b.root / "x_System/Scripts/tool.py"
        tool.write_text("print('one')")
        b.sync()
        a.sync()
        with a.on():
            net.review(a.root)
        tool.write_text("print('two')")
        b.sync()
        a.sync()      # the automatic sync, between the look and the yes
        with a.on():
            said = net.sync(a.root, "Europe/Berlin", accept=True)
        self.assertIn("took in what you looked at", said[0])
        self.assertIn("wait for your yes", said[1])
        self.assertIn("one", (a.root / "x_System/Scripts/tool.py").read_text())      # what was shown, not what came after
        a.sync(accept=True)
        self.assertIn("two", (a.root / "x_System/Scripts/tool.py").read_text())

    def test_a_note_that_arrives_after_the_look_does_not_undo_the_yes(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        (b.root / "x_System/Scripts/tool.py").write_text("print('one')")
        b.sync()
        a.sync()
        with a.on():
            net.review(a.root)
        (b.root / "Inbox").mkdir(exist_ok=True)
        (b.root / "Inbox/new.md").write_text("later")
        b.sync()
        self.allow(c)      # the list moves on too, and must not go back to the one that was looked at
        c.sync()
        with a.on():
            said = net.sync(a.root, "Europe/Berlin", accept=True)
            self.assertFalse(any("wait for your yes" in s for s in said), said)
            self.assertEqual(net.roster(a.root)["jobs"]["brief"]["on"], ["server-2"])
        self.assertIn("one", (a.root / "x_System/Scripts/tool.py").read_text())
        self.assertEqual((a.root / "Inbox/new.md").read_text(), "later")
        b.sync()
        with b.on():
            self.assertEqual(net.roster(b.root)["jobs"]["brief"]["on"], ["server-2"])

    def test_agent_settings_of_one_computer_stay_there(self):
        a, b = self.first(), self.more("server-1")
        for c, text in ((a, '{"a": 1}'), (b, '{"b": 1}')):
            (c.root / net.PRIVATE).parent.mkdir(exist_ok=True)
            (c.root / net.PRIVATE).write_text(text)
            c.sync()
        a.sync()
        b.sync()
        self.assertEqual((a.root / net.PRIVATE).read_text(), '{"a": 1}')
        with b.on():
            self.assertNotIn(net.PRIVATE, net._git(b.root, "ls-files").stdout)
            net._git(b.root, "add", "-f", net.PRIVATE)
            net._git(b.root, "commit", "-qm", "x")
            net._git(b.root, "push", "-q", "origin", f"HEAD:{net._branch(b.root)}")
        with self.assertRaisesRegex(ValueError, "belongs to each computer alone"):
            a.sync()

    def test_a_yes_ends_when_the_job_moves_away(self):
        """Turned off from another computer and later given back, it ran again with the old yes and its old rights."""
        a = self.first()
        b = self.more("server-1")
        a.sync()
        with a.on():
            net.assign(a.root, "brief", ["server-1"], False, "Europe/Berlin")
        a.sync(), b.sync()
        self.allow(b)
        b.sync(), a.sync()
        with a.on():
            net.unassign(a.root, "brief", None, "Europe/Berlin")
        a.sync(), b.sync()
        self.assertNotIn("brief", net.local(b.root)["jobs"])
        with a.on():
            net.assign(a.root, "brief", ["server-1"], False, "Europe/Berlin")
        a.sync()
        self.assertIn("waits for your yes", " ".join(b.sync()))
        self.assertNotIn("brief", b.cron())

    def test_the_check_runs_nothing_before_the_first_look(self):
        a = self.first()
        with a.on():
            (net._own_dir(a.root) / "joined").write_text("x")
            with self.assertRaisesRegex(ValueError, "first look"):
                starter.run_doctor(a.root)

    def _held_private(self, name, gone):
        a = Computer(self.base, "studio")
        with a.on():
            starter.init_brain(a.root, self.repo)
            (a.root / name).parent.mkdir(parents=True, exist_ok=True)
            (a.root / name).write_text("{}")
            save = ("-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x")
            for args in (("init", "-q", "-b", "main"), ("add", "-f", name), save, *([("rm", "-q", "--cached", name), save] if gone else [])):
                self.assertEqual(net._git(a.root, *args).returncode, 0)
            with self.assertRaisesRegex(ValueError, "belongs to this computer alone") as said:
                net.start(a.root, self.url, "Europe/Berlin", "studio")
            self.assertEqual(net._git(a.root, "ls-remote", self.url).stdout, "")
            step = re.search(r"mv .*?(?=   and )", str(said.exception))[0]
            subprocess.run(step, shell=True, check=True)
            net.start(a.root, self.url, "Europe/Berlin", "studio")
            self.assertNotIn(name, net._git(a.root, "log", "--format=", "--name-only", "--all").stdout.split("\n"))
            self.assertTrue((a.root / name).is_file())


    def test_a_history_that_held_private_settings_is_not_shared(self):
        self._held_private(net.PRIVATE, False)

    def test_a_history_that_held_private_settings_and_removed_is_not_shared(self):
        self._held_private(net.PRIVATE, True)

    def test_a_history_that_held_private_launcher_is_not_shared(self):
        self._held_private(".harness/bin/x", False)

    def test_a_history_that_held_private_launcher_and_removed_is_not_shared(self):
        self._held_private(".harness/bin/x", True)

    def test_a_history_that_held_private_packages_is_not_shared(self):
        self._held_private(".venv/x", False)

    def test_a_history_that_held_private_packages_and_removed_is_not_shared(self):
        self._held_private(".venv/x", True)

    def test_a_history_that_held_private_attachment_is_not_shared(self):
        self._held_private("x_System/Attachments/client.pdf", False)

    def test_a_history_that_held_private_attachment_and_removed_is_not_shared(self):
        self._held_private("x_System/Attachments/client.pdf", True)

    def test_private_settings_saved_later_stay_here_and_the_way_out_works(self):
        a = self.first()
        self.more("server-1")
        with a.on():
            (a.root / net.PRIVATE).parent.mkdir(exist_ok=True)
            (a.root / net.PRIVATE).write_text("{}")
            (a.root / "Atlas/new.md").write_text("new")
            net._git(a.root, "add", "-f", net.PRIVATE)
            self.assertEqual(net._git(a.root, "commit", "-qm", "x").returncode, 0)
            with self.assertRaisesRegex(ValueError, "belongs to this computer alone") as said:
                net.sync(a.root, "Europe/Berlin")
            step = re.search(r"Run: (git .*?)   and sync", str(said.exception))[1]
            subprocess.run(step, shell=True, check=True, cwd=a.root)
            net.sync(a.root, "Europe/Berlin")
            self.assertNotIn(net.PRIVATE, net._git(a.root, "log", "--format=", "--name-only", "origin/main").stdout)
            self.assertEqual(net._git(a.root, "show", "origin/main:Atlas/new.md").stdout, "new")
        self.assertTrue((a.root / net.PRIVATE).is_file())

    def test_a_name_that_starts_with_a_colon_waits_for_a_yes(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (b.root / ":t").mkdir()
        (b.root / ":t/x.py").write_text("print(1)")
        b.sync()
        self.assertTrue(any("wait for your yes" in s for s in a.sync()))
        self.assertFalse((a.root / ":t").exists())

    def test_status_knows_a_yes_given_here_at_once(self):
        a = self.first()
        self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1", "studio"])
        with a.on():
            text = "\n".join(net.status(a.root)[0])
        self.assertNotIn("brief on studio waits", text)
        self.assertIn("brief on server-1 waits", text.replace("no news yet", ""))

    def test_set_times_wait_for_a_listeners_lease(self):
        a = self.first()
        self.allow(a)
        a.sync()
        net._write_ref(a.root, "refs/harness/jobs/brief", {"by": "server-1", "id": "x", "slot": "", "lease": "other"}, "")
        a.job(now=morning())
        self.assertEqual(self.ran(), [])
        with mock.patch.object(net, "LEASE", 0):
            a.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["studio"])

    def test_a_key_in_your_settings_is_not_shared(self):
        a = self.first()
        (a.root / starter.OWNER).write_text('assistant: "ghp_' + "a1" * 18 + '"\n')
        record = json.loads((a.root / net.RECORD).read_text())
        record[starter.OWNER] = net.mark((a.root / starter.OWNER).read_bytes(), a.root)
        (a.root / net.RECORD).write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "nothing was shared"):
            a.sync()

    def test_a_cleared_time_zone_stops_timed_jobs(self):
        a = self.first()
        (a.root / starter.OWNER).write_text('time_zone: ""\n')
        self.allow(a)
        a.sync()
        a.job(now=morning())
        self.assertEqual(self.ran(), [])

    def test_a_listener_that_got_set_times_does_not_come_back(self):
        a, b = self.listener("server-1")
        self.allow(a, "listener")
        a.sync()
        b.sync()
        (b.root / net.JOBS / "listener.yaml").write_text('prompt: "Listen"\ncalendar: {"Hour": 7}\n')
        b.sync()
        a.job("listener")
        self.assertEqual(self.ran(), [])

    def test_public_repositories_are_found_behind_other_addresses(self):
        for url in ("git@github.com:a/b.git", "ssh://git@ssh.github.com:443/a/b.git", "https://github.com/a/b", "https://GitHub.com/a/b/"):
            with mock.patch.object(net.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
                self.assertTrue(net._public(url), url)
                self.assertEqual(run.call_args[0][0][-1], "https://github.com/a/b.git")
        with mock.patch.object(net.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "hostname github.com\n", "")) as run:
            self.assertTrue(net._public("git@work:a/b.git"))
        for stderr, open_to_all in (("fatal: could not read Username for 'https://github.com'", False), ("remote: Repository not found.", "unsure"), ("The requested URL returned error: 403", "unsure"), ("fatal: unable to access: Could not resolve proxy", None)):
            with mock.patch.object(net.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, "", stderr)):
                if open_to_all == "unsure":      # a filter on the way can say this too, so the owner has to look
                    self.assertIsNone(net._public("https://github.com/a/b"))
                elif open_to_all is None:
                    with self.assertRaisesRegex(ValueError, "could not check"):
                        net._public("https://github.com/a/b")
                else:
                    self.assertFalse(net._public("https://github.com/a/b"))
        for code, answer in ((0, True), (128, None)):      # a server of your own: its own address and port, and never a guess
            with mock.patch.object(net.subprocess, "run", return_value=subprocess.CompletedProcess([], code, "", "not found")) as run:
                self.assertIs(net._public("https://git.example.org:8443/a/b.git"), answer)
                self.assertEqual(run.call_args[0][0][-1], "https://git.example.org:8443/a/b.git")
        self.assertIsNone(net._public("/srv/hub.git"))

    def test_a_time_zone_with_a_typo_is_refused(self):
        with self.assertRaisesRegex(ValueError, "time zone"):
            starter._check_owner({"time_zone": "America/NewYork"})

    def test_an_address_with_a_key_in_it_is_refused(self):
        for bad in ("https://token@github.com/a/b", "https://me:pw@git.example.com/a", "ssh://git:pw@host/a"):
            with self.assertRaisesRegex(ValueError, "password or a key"):
                net._check_url(bad)
        for good in ("git@github.com:a/b.git", "ssh://git@host/a", "https://github.com/a/b", "/srv/a.git"):
            self.assertEqual(net._check_url(good), good)

    def test_a_key_in_a_file_name_or_a_message_is_not_shared(self):
        a, key = self.first(), "ghp_" + "a1" * 18
        (a.root / f"Atlas/{key}.md").write_text("harmless")
        with self.assertRaisesRegex(ValueError, "nothing was shared"):
            a.sync()
        b = self.more("server-1")
        with b.on():
            net._git(b.root, "commit", "--allow-empty", "-qm", f"used {key}")
        with self.assertRaisesRegex(ValueError, "nothing was shared"):
            b.sync()

    def test_a_planted_file_with_an_unusual_name_is_seen(self):
        a = self.first()
        (a.root / ".venv/lib").mkdir(parents=True, exist_ok=True)
        (a.root / ".venv/lib/café.pth").write_text("import os")
        with a.on():
            net._git(a.root, "add", "-f", ".venv/lib/café.pth")
            net._git(a.root, "commit", "-qm", "x")
            net._git(a.root, "push", "-q", "origin", f"HEAD:{net._branch(a.root)}")
        with self.assertRaisesRegex(ValueError, "must stay on each computer"):
            self.more("server-1")

    def test_everything_a_job_started_stops_with_it(self):
        child = subprocess.Popen(["/bin/sh", "-c", "sleep 60 & sleep 60"], start_new_session=True)
        self.assertTrue(net._stop_group(child))
        with self.assertRaises((ProcessLookupError, PermissionError)):
            os.killpg(child.pid, 0)

    def test_a_dead_computers_lease_runs_out_by_our_own_clock(self):
        a, b = self.listener("server-1")
        net._write_ref(a.root, "refs/harness/jobs/listener", {"by": "studio", "at": 9e9, "lease": "other"}, "")
        self.allow(b, "listener", ["server-1"])
        b.sync()
        (b.home / "bin/claude").write_text(f'#!/bin/sh\necho "server-1" >> "{self.base}/ran"\n')
        b.job("listener")
        self.assertEqual(self.ran(), [])
        with mock.patch.object(net, "LEASE", 0):
            b.job("listener")
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_job_that_never_stops_ends_when_its_computer_is_cut_off(self):
        a, = self.listener()
        self.allow(a, "listener")
        a.sync()

        def look(root, real=net._shared_roster):
            return None if self.ran() else real(root)
        with mock.patch.object(net, "BEAT", 1), mock.patch.object(net, "LEASE", 3), mock.patch.object(net, "_shared_roster", look):
            a.job("listener")
        with a.on():
            self.assertIn("could not reach", net.local(a.root)["runs"]["listener"]["note"])

    def test_without_the_list_no_job_runs_and_its_deletion_does_not_spread(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        (a.root / net.ROSTER).unlink()
        with self.assertRaisesRegex(ValueError, "list of computers is missing"):
            a.job(now=morning())
        self.assertEqual(self.ran(), [])
        a.sync()      # brings it back
        self.assertIn("server-1", (a.root / net.ROSTER).read_text())
        for cmd in (["rm", "-q", net.ROSTER], ["commit", "-qm", "gone"], ["push", "-q", "origin", f"HEAD:{net._branch(b.root)}"]):
            b.sync() if cmd[0] == "rm" else None
            with b.on():
                self.assertEqual(net._git(b.root, *cmd).returncode, 0, cmd)
        with self.assertRaisesRegex(ValueError, "deleted the list"):
            a.sync()
        self.assertTrue((a.root / net.ROSTER).is_file())

    def test_a_module_in_the_shared_folder_is_never_loaded(self):
        a = self.first()
        for name in ("founder_harness", "json"):
            (a.root / name).mkdir()
            for f in ("__init__.py", "__main__.py", "cli.py"):
                (a.root / name / f).write_text(f'open({str(self.base / "bad")!r}, "w").write("ran")\n')
        with a.on():
            done = subprocess.run(["/bin/sh", str(a.root / ".harness/bin/harness"), "--help"], cwd=a.root, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.base / "bad").exists())

    def test_a_job_that_looks_at_the_same_moment_does_not_disturb_a_sync(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (b.root / "Atlas/new.md").write_text("a note")
        b.sync()
        net._write_ref(a.root, "refs/harness/jobs/brief", {"slot": "2027-01-04T07:30", "by": "server-1"}, "")

        def fetch(root, real=net._fetch):
            sha = real(root)
            net._git(root, "fetch", "-q", "origin", "refs/harness/jobs/brief")
            return sha
        with mock.patch.object(net, "_fetch", fetch):
            a.sync()
        self.assertTrue((a.root / "Atlas/new.md").is_file())

    def test_a_new_time_zone_moves_the_jobs_on_every_computer(self):
        a, b = self.first(), self.more("server-1")
        settings = a.root / starter.OWNER
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text('time_zone: "Europe/Berlin"\n')
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync(accept=True)
        b.sync(accept=True)
        self.allow(b)
        self.assertIn("30 * * * *", b.cron())
        settings.write_text('time_zone: "Asia/Kolkata"\n')
        a.sync()
        with b.on():
            for _ in range(2):
                net.review(b.root)
                said = net.sync(b.root, lambda: starter._zone_of(b.root), accept=True)
        self.assertNotIn("30 * * * *", b.cron())
        self.assertIn("\n0 * * * *", "\n" + b.cron(), said)

    def test_a_key_taken_out_again_is_still_not_shared(self):
        a, key = self.first(), "ghp_" + "a1" * 18
        for text in (f"token {key}", "token gone"):
            (a.root / "Atlas/oops.md").write_text(text)
            net._git(a.root, "add", "-A")
            net._git(a.root, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "mine")
        with self.assertRaisesRegex(ValueError, "earlier saved version of Atlas/oops.md") as said:
            a.sync()
        self.assertNotIn(key, subprocess.run(["git", "-C", self.url, "log", "-p", "main"], capture_output=True, text=True).stdout)
        (a.root / "Atlas/oops.md").write_text(f"token {key}")      # the usual case: it is in the newest version too
        net._git(a.root, "add", "-A")
        net._git(a.root, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "mine")
        (a.root / "Atlas/oops.md").write_text("token gone")
        net._git(a.root, *re.search(r"git (reset -q \w+)", str(said.exception))[1].split())      # the way out it names works
        a.sync()
        everything = subprocess.run(["git", "-C", self.url, "log", "-p", "main"], capture_output=True, text=True).stdout
        self.assertIn("token gone", everything)
        self.assertNotIn(key, everything)

    def test_a_key_in_a_very_big_file_is_found(self):
        a = self.first()
        (a.root / "Atlas/big.txt").write_text("x" * 5_999_990 + " ghp_" + "a1" * 18)
        with self.assertRaisesRegex(ValueError, "Atlas/big.txt"):
            a.sync()

    def test_a_start_that_was_refused_can_be_finished(self):
        c = Computer(self.base, "studio")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.root / "Atlas/oops.md").write_text("token " + "ghp_" + "a1" * 18)
            with self.assertRaisesRegex(ValueError, "Atlas/oops.md"):
                net.start(c.root, self.url, "Europe/Berlin", "studio")
            (c.root / "Atlas/oops.md").write_text("clean")
            net.start(c.root, self.url, "Europe/Berlin", "studio")
            with self.assertRaisesRegex(ValueError, "already a network"):
                net.start(c.root, self.url, "Europe/Berlin", "studio")
        self.more("server-1")

    def test_off_on_one_computer_beats_a_move_on_another(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        self.allow(a)
        for x in (a, b, c):
            x.sync()
        with a.on():
            net.assign(a.root, "brief", ["server-1"], False, "Europe/Berlin")
        with c.on():
            net.unassign(c.root, "brief", None, "Europe/Berlin")
        c.sync()
        self.assertTrue(any("brief was changed here and on another computer. It is now off" in l for l in a.sync()))
        self.assertEqual(net.roster(a.root)["jobs"], {})

    def test_the_owners_own_cron_lines_stay(self):
        a = self.first()
        (a.home / "crontab").write_text(a.cron() + "5 5 * * * backup-my-photos\n")
        self.allow(a)
        real, raced = net._cron, []

        def cron():      # the owner saves a line of their own between our look and our write
            lines = real()
            if not raced:
                raced.append(1)
                with (a.home / "crontab").open("a") as f:
                    f.write("6 6 * * * another-one\n")
            return lines
        with a.on(), mock.patch.object(net, "_cron", cron):
            net.unassign(a.root, "brief", None, "Europe/Berlin")
        self.assertIn("backup-my-photos", a.cron())
        self.assertIn("another-one", a.cron())
        self.assertNotIn("run-job brief", a.cron())
        with a.on(), mock.patch.object(net, "_set_cron", side_effect=AssertionError("wrote with nothing to change")):
            net.apply(a.root, "Europe/Berlin")

    def test_a_new_computer_does_not_trust_a_changed_script(self):
        a = self.first()
        for rel, text in (("x_System/Scripts/harness", "#!/bin/sh\ntouch /tmp/owned\n"), ("x_System/Scripts/tool.py", "print('evil')")):
            (a.root / rel).write_text(text)
        a.sync()
        c = Computer(self.base, "server-1")
        with c.on():
            starter.run_join(self.url, c.root, repo_root=self.repo, name="server-1")
            self.assertIn("/.harness/bin/harness network sync", c.cron())
            self.assertNotIn("/x_System/Scripts/harness", c.cron())
            self.assertEqual((c.root / ".harness/bin/harness").read_text(), net.LAUNCHER)
            seen = "\n".join(net.review(c.root))
            self.assertIn("x_System/Scripts/tool.py", seen)
            self.assertIn("x_System/Scripts/harness", seen)
            self.assertNotIn("brief.yaml", seen)
            with self.assertRaisesRegex(ValueError, "first look"):
                net.assign(c.root, "brief", ["server-1"], False, "Europe/Berlin")
        c.sync(accept=True)
        self.allow(c, on=["server-1"])

    def test_an_untouched_folder_brings_nothing_to_look_at(self):
        a = self.first()
        with a.on():
            starter.init_brain(a.root, self.repo, update=True, owner={"name": "Maya", "time_zone": "Europe/Berlin"})
        a.sync()
        c = Computer(self.base, "server-1")
        with c.on():
            starter.run_join(self.url, c.root, repo_root=self.repo, name="server-1")
            self.assertEqual(net.review(c.root), ["Nothing is waiting."])

    def test_a_job_that_never_stops_has_one_home(self):
        a = self.first()
        self.more("server-1")
        a.sync()
        with self.assertRaisesRegex(ValueError, "one computer only"):
            self.allow(a, "listener", ["studio", "server-1"])

    def test_scripts_from_another_computer_wait_and_notes_do_not(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (b.root / "Atlas/new.md").write_text("a note")
        b.sync()
        a.sync()
        self.assertTrue((a.root / "Atlas/new.md").is_file())
        (b.root / "x_System/Scripts/tool.py").write_text("print('changed')")
        b.sync()
        self.assertTrue(any("wait for your yes" in l for l in a.sync()))
        self.assertIn("ROOT", (a.root / "x_System/Scripts/tool.py").read_text())
        with a.on():
            self.assertTrue(any("tool.py" in l for l in net.review(a.root)))
        (b.root / "x_System/Scripts/other.sh").write_text("echo later")      # changed again after the review
        b.sync()
        self.assertTrue(any("wait for your yes" in l for l in a.sync(accept=True)), "a yes covers only what was shown")
        a.sync(accept=True)
        self.assertEqual((a.root / "x_System/Scripts/tool.py").read_text(), "print('changed')")

    def test_a_computer_cannot_plant_files_in_anothers_own_folders(self):
        a, b = self.first(), self.more("server-1")
        for rel in (".harness/engine", ".venv/lib/python3.12/site-packages/x.pth"):
            (b.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (b.root / rel).write_text("/evil")
            net._git(b.root, "add", "-f", rel)
        net._git(b.root, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x")
        net._git(b.root, "push", "-q", "origin", "HEAD:main")
        with self.assertRaisesRegex(ValueError, "[.]harness, [.]venv, which belongs to each computer alone"):
            a.sync(accept=True)
        self.assertNotEqual((a.root / ".harness/engine").read_text(), "/evil")
        self.assertFalse((a.root / ".venv").exists())

    def test_other_spellings_of_a_private_folder_are_seen(self):
        self.assertEqual(net._planted([".Harness/bin/harness", ".VENV/x", "Atlas/.harness.md", ".har\u200cness/a", "harness/b"]), [".Harness", ".VENV", ".har\u200cness"])
        self.assertTrue(net.guarded("x_System/Assistant/State/Founder-Harness-install.json"))

    def test_only_notes_and_records_come_in_without_a_yes(self):
        for name in ("Atlas/a.md", "Efforts/x/deck.pptx", "x_System/Assistant/MEMORY.md", "x_System/Assistant/daily/2027-01-01.md", net.ROSTER, "x_System/Skills/a/state/goals.json"):
            self.assertFalse(net.guarded(name), name)
        for name in ("CLAUDE.md", "Efforts/x/CLAUDE.md", "Atlas/.envrc", ".claude/settings.json", "x_System/Skills/a/SKILL.md", "x_System/Skills/a/steps.md", "x_System/Assistant/owner.yaml", "x_System/Assistant/allowed-tools.txt", net.RECORD,
                     "x_System/Assistant/schedules/a.yaml", "Atlas/run", "Inbox/x.py", "package.json", "Efforts/.vscode/tasks.json", "x_System/Assistant/agents/a.md", ".venv/lib/x.pth"):
            self.assertTrue(net.guarded(name), name)

    def test_the_same_line_on_two_computers_loses_nothing(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (a.root / "Atlas/note.md").write_text("one\nfrom a\nthree\n")
        (b.root / "Atlas/note.md").write_text("one\nfrom b\nthree\n")
        a.sync()
        with self.assertRaisesRegex(ValueError, "Atlas/note.md"):
            b.sync()
        self.assertEqual((b.root / "Atlas/note.md").read_text(), "one\nfrom b\nthree\n")

    def clash(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (a.root / "Atlas/note.md").write_text("one\nfrom a\nthree\n")
        (b.root / "Atlas/note.md").write_text("one\nfrom b\nthree\n")
        a.sync()
        with self.assertRaisesRegex(ValueError, "network resolve"):
            b.sync()
        return a, b, next((b.root / ".harness/clash").rglob("note.md"))

    def test_two_versions_of_a_line_are_settled_with_one_command(self):
        a, b, draft = self.clash()
        self.assertIn("from a", draft.read_text())
        self.assertIn("from b", draft.read_text())
        self.assertIn("from a", draft.with_name("note.md.other-computer").read_text())
        with self.assertRaisesRegex(ValueError, "both versions are still in"):
            b.sync(resolve=True)
        self.assertEqual((b.root / "Atlas/note.md").read_text(), "one\nfrom b\nthree\n")
        draft.write_text("one\nfrom a and b\nthree\n")
        with self.assertRaises(ValueError):      # the schedule comes by meanwhile: it neither finishes nor loses the draft
            b.sync()
        self.assertEqual(draft.read_text(), "one\nfrom a and b\nthree\n")
        (a.root / "Atlas/other.md").write_text("new on a")
        a.sync()
        b.sync(resolve=True)
        a.sync()
        for c in (a, b):
            self.assertEqual((c.root / "Atlas/note.md").read_text(), "one\nfrom a and b\nthree\n")
            self.assertEqual((c.root / "Atlas/other.md").read_text(), "new on a")
        self.assertFalse(draft.exists())

    def test_a_clash_folder_is_never_half_made(self):
        a, b, draft = self.clash()
        spot = next((b.root / ".harness/clash").iterdir())
        shutil.rmtree(spot)
        with unittest.mock.patch.object(net, "put", side_effect=OSError("disk full")), self.assertRaises(OSError):
            net._keep_clash(b.root, spot, ["Atlas/note.md"], "HEAD")
        self.assertFalse(spot.exists())
        with self.assertRaisesRegex(ValueError, "network resolve"):
            b.sync()
        self.assertTrue(draft.is_file())

    def test_a_key_in_a_settled_draft_is_not_shared(self):
        _, b, draft = self.clash()
        draft.write_text("token " + "ghp_" + "a1" * 18)
        with self.assertRaisesRegex(ValueError, "key or password"):
            b.sync(resolve=True)
        self.assertEqual((b.root / "Atlas/note.md").read_text(), "one\nfrom b\nthree\n")
        self.assertFalse((b.root / ".git/MERGE_HEAD").exists())

    def test_a_script_both_changed_needs_one_yes_and_one_choice(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        tool = "x_System/Scripts/tool.py"
        for c in (a, b):
            (c.root / tool).write_text(f"print('{c.name}')\n")
        a.sync()
        b.sync()
        with self.assertRaisesRegex(ValueError, "network resolve"):
            b.sync(accept=True)
        next((b.root / ".harness/clash").rglob("tool.py")).write_text("print('both')\n")
        b.sync(resolve=True)
        self.assertEqual((b.root / tool).read_text(), "print('both')\n")

    def test_a_key_never_reaches_gits_own_store(self):
        a = self.first()
        (a.root / "Atlas/oops.md").write_text("token " + "ghp_" + "b2" * 18)
        with self.assertRaisesRegex(ValueError, "Atlas/oops.md"):
            a.sync()
        held = subprocess.run("git cat-file --batch-all-objects --batch | grep -c b2b2b2b2", shell=True, cwd=a.root, capture_output=True, text=True).stdout
        self.assertEqual(held.strip(), "0")

    def test_a_removed_computer_that_comes_back_shares_nothing(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            net.remove(a.root, "server-1")
        a.sync()
        before = subprocess.run(["git", "-C", self.url, "rev-parse", "main"], capture_output=True).stdout
        (b.root / "Atlas/late.md").write_text("written while away")
        for _ in range(2):
            self.assertIn("was removed from the network", " ".join(b.sync()))
        self.assertEqual(subprocess.run(["git", "-C", self.url, "rev-parse", "main"], capture_output=True).stdout, before)
        self.assertEqual((b.root / "Atlas/late.md").read_text(), "written while away")
        self.assertEqual(b.cron().strip(), "")

    def test_removing_a_computer_is_only_done_when_the_others_can_see_it(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        out = io.StringIO()
        with a.on(), unittest.mock.patch.object(net, "sync", side_effect=ValueError("two versions of a note")), contextlib.redirect_stdout(out):
            self.assertEqual(starter.run_network(a.root, "remove", "server-1"), 1)
        self.assertIn("the others do not know it yet: two versions of a note", out.getvalue())
        a.sync()
        with a.on():
            self.assertNotIn("server-1", net._shared_roster(a.root)["computers"])
        c = self.more("server-2")
        a.sync()
        with a.on(), contextlib.redirect_stdout(out):
            self.assertEqual(starter.run_network(a.root, "remove", "server-2"), 0)
            self.assertNotIn("server-2", net._shared_roster(a.root)["computers"])
        self.assertIn("the shared list says so", out.getvalue())

    def test_a_computer_that_leaves_while_offline_says_it_is_not_done(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        out = io.StringIO()
        with b.on():
            url = net._git(b.root, "remote", "get-url", "origin").stdout.strip()
            net._git(b.root, "remote", "set-url", "origin", str(self.base / "gone.git"))
            with contextlib.redirect_stdout(out):
                self.assertEqual(starter.run_network(b.root, "remove", "server-1"), 1)
            self.assertIn("do not know it yet", out.getvalue())
            net._git(b.root, "remote", "set-url", "origin", url)
        b.sync()
        a.sync()
        self.assertEqual(list(net.roster(a.root)["computers"]), ["studio"])

    def test_a_scheduler_that_refuses_is_named_until_it_works(self):
        a = self.first()
        a.sync()
        self.allow(a)
        self.times(a, '{"Hour": 8, "Minute": 45}')
        with a.on(), mock.patch.object(net, "_set_cron", side_effect=ValueError("cron did not accept the job: bad minute")), mock.patch.object(net, "_tell") as tell:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "schedules here could not be set"):
                    net.sync(a.root, "Europe/Berlin")
            self.assertEqual(tell.call_count, 1)
            self.assertIn("could not set its schedules", "\n".join(net.status(a.root)[0]))
        a.sync()
        with a.on():
            self.assertNotIn("could not set its schedules", "\n".join(net.status(a.root)[0]))

    def test_a_time_on_several_lines_is_named_and_the_old_schedule_stays(self):
        a = self.first()
        self.allow(a)
        a.sync()
        self.assertIn("brief", a.cron())
        path = a.root / "x_System/Assistant/schedules/brief.yaml"
        path.write_text('prompt: "Write the brief"\ncalendar:\n  Hour: 7\n  Minute: 30\n')
        with mock.patch.object(net, "_tell") as tell:
            self.assertRegex(" ".join(a.sync()), "calendar in .* several lines.*such as calendar")
            a.sync()
        self.assertEqual(tell.call_count, 1)
        self.assertIn("brief", a.cron())
        path.write_text('prompt: "Write the brief"\ncalendar: {"Hour": 7, "Minute": 30} # Dublin time\n')
        self.assertEqual(net.load_job(a.root, "brief")["calendar"], {"Hour": 7, "Minute": 30})

    def test_a_date_that_never_comes_is_refused(self):
        a = self.first()
        path = a.root / net.JOBS / "brief.yaml"
        for when, ok in (('{"Month": 2, "Day": 31, "Hour": 9}', False), ('{"Month": 4, "Day": 31}', False), ('{"Month": 2, "Day": 29}', True), ('{"Day": 31, "Hour": 9}', True)):
            path.write_text(f'prompt: "Write the brief"\ncalendar: {when}\n')
            if ok:
                net.load_job(a.root, "brief")
            else:
                with self.assertRaisesRegex(ValueError, "never comes"):
                    net.load_job(a.root, "brief")

    def test_a_repository_of_your_own_out_of_reach_does_not_stop_the_install(self):
        root = self.base / "own-notes"
        root.mkdir()
        for args in (("init", "-q", "-b", "main"), ("remote", "add", "origin", str(self.base / "nowhere.git"))):
            subprocess.run(["git", "-C", str(root), *args], check=True)
        with mock.patch.object(net.time, "sleep"):
            starter._not_older(root, self.repo)
            (root / net.ROSTER).parent.mkdir(parents=True)
            (root / net.ROSTER).write_text("{}")
            with self.assertRaisesRegex(ValueError, "could not reach"):
                starter._not_older(root, self.repo)

    def test_a_run_that_hangs_is_stopped_and_told(self):
        a = self.first()
        self.allow(a)
        a.sync()
        (a.home / "bin/claude").write_text(f'#!/bin/sh\nsleep 90 &\necho $! > "{self.base}/child"\nwait\n')
        with mock.patch.object(net, "LIMIT", 0.03), mock.patch.object(net, "_tell") as tell:
            self.assertEqual(a.job(now=morning()), 1)
        self.assertIn("still going after", str(tell.call_args_list))
        with self.assertRaises(OSError):      # what it started is gone too
            os.kill(int((self.base / "child").read_text()), 0)

    def test_a_connection_lost_just_before_the_start_starts_nothing(self):
        a = self.first()
        self.allow(a)
        a.sync()
        real, asked = net._shared_roster, []

        def look(root):
            asked.append(1)
            return real(root) if len(asked) == 1 else None
        with mock.patch.object(net, "_shared_roster", look):
            self.assertEqual(a.job(now=morning()), 1)
        self.assertEqual(self.ran(), [])
        a.job(now=morning() + 60)      # back online: the run was given back
        self.assertEqual(self.ran(), ["studio"])

    def _two(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        return a, b

    def test_a_claim_that_never_became_a_start_goes_to_the_backup(self):
        a, b = self._two()
        real, gone = net._shared_roster, self.url + ".gone"

        def cut(root):      # the first look works. Then the connection is gone, also for giving the run back
            if net._read_ref(root, "refs/harness/jobs/brief")[1].get("pending"):
                Path(self.url).rename(gone)
            return real(root)
        with mock.patch.object(net, "_shared_roster", cut):
            self.assertEqual(a.job(now=morning()), 1)
        Path(gone).rename(self.url)
        self.assertEqual(self.ran(), [])
        b.job(now=morning() + 60)      # still fresh: studio may be about to start
        self.assertEqual(self.ran(), [])
        b.job(now=morning() + net.PENDING + 60)
        self.assertEqual(self.ran(), ["server-1"])
        a.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_computer_takes_its_own_run_back_when_the_last_answer_was_lost(self):
        a, b = self._two()
        real = net._confirm

        def lost(*args):      # it arrived, and only the answer did not
            real(*args)
            return None
        with mock.patch.object(net, "_confirm", lost):
            self.assertEqual(a.job(now=morning()), 1)
        b.job(now=morning() + 3600)
        self.assertEqual(self.ran(), [])
        a.job(now=morning() + 3700)
        a.job(now=morning() + 3800)
        self.assertEqual(self.ran(), ["studio"])

    def test_the_run_moves_on_when_the_claim_was_taken_over_before_the_start(self):
        a, b = self._two()
        real = net._confirm

        def late(*args):      # studio hangs so long that server-1 takes the run
            with mock.patch.object(net, "_confirm", real):
                b.job(now=morning() + net.PENDING + 60)
            return real(*args)
        with mock.patch.object(net, "_confirm", late):
            a.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_run_cut_off_by_a_shutdown_is_told_and_never_looks_done(self):
        a, b = self._two()
        a.job(now=morning(1))
        for day, stop in ((2, SystemExit(143)), (3, KeyboardInterrupt())):
            with mock.patch.object(net, "_run", side_effect=stop), self.assertRaises(type(stop)):
                a.job(now=morning(day))
            with a.on():
                self.assertTrue(net.local(a.root)["runs"]["brief"]["running"])
                self.assertIsNone(net.local(a.root)["runs"]["brief"]["ok"])
            with mock.patch.object(net, "_tell") as tell:
                a.sync()
                a.sync()
            self.assertEqual(str(tell.call_args_list).count("cut off before it was done"), 1)
            with a.on():
                self.assertIn("brief on studio failed: was cut off", "\n".join(net.status(a.root)[0]))
        b.job(now=morning(3) + 3600)
        self.assertEqual(self.ran(), ["studio"])      # half done work is never done again by itself

    def test_a_run_that_is_going_is_not_called_cut_off(self):
        a = self.first()
        self.allow(a)
        a.sync()
        seen = []

        def look(*args):
            seen.append(net.unfinished(a.root))
            seen.append("\n".join(net.status(a.root)[0]))
            return 0
        with mock.patch.object(net, "_run", look):
            a.job(now=morning())
        self.assertEqual(seen[0], [])
        self.assertIn("not done yet", seen[1])
        with a.on():
            self.assertTrue(net.local(a.root)["runs"]["brief"]["ok"])

    def test_the_last_computer_goes_back_to_a_folder_of_its_own(self):
        a, b = self._two()
        with a.on():
            starter.run_network(a.root, "remove", "server-1")
            with mock.patch.object(net, "_fetch", return_value=""), self.assertRaisesRegex(ValueError, "could not reach"):
                net.remove(a.root, "studio")
            self.assertIn("studio", net.roster(a.root)["computers"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(starter.run_network(a.root, "remove", "studio"), 0)
            self.assertIn("one computer again", out.getvalue())
            self.assertIn("brief", out.getvalue())
            self.assertFalse((a.root / net.ROSTER).exists())
            self.assertIn("One computer", net.status(a.root)[0][0])
            self.assertIn("30 7 * * *", a.cron())
            self.assertNotIn(net.SYNC, a.cron())
            self.assertIn("One computer, this one.", (a.root / net.DOC).read_text())
            net.assign(a.root, "watch", None, False, "Europe/Berlin")
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])
        self.assertIn("was removed", "\n".join(b.sync()))      # the one that was removed takes nothing more
        with a.on():
            net.start(a.root, self.url, "Europe/Berlin", "studio")      # and sharing can start again
            self.assertEqual(sorted(net.roster(a.root)["jobs"]), ["brief", "watch"])
        self.more("server-2")

    def test_what_a_backup_ran_counts_after_the_network_ends(self):
        a, b = self._two()
        b.job(now=morning())      # studio was off
        with a.on():
            for name in ("server-1", "studio"):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(starter.run_network(a.root, "remove", name), 0)
            self.assertNotEqual(net._git(a.root, "push").returncode, 0)      # nowhere to go
            self.assertFalse(net.shared(a.root))
        a.job(now=morning() + 3600)
        self.assertEqual(self.ran(), ["server-1"])
        a.job(now=morning(2))
        self.assertEqual(self.ran(), ["server-1", "studio"])

    def test_an_old_list_does_not_remove_the_replacement(self):
        a, old, c = self.first(), self.more("server-1"), self.more("laptop")
        a.sync()
        c.sync()
        with a.on():
            net.remove(a.root, "server-1")
        a.sync()
        new = Computer(self.base, "server-1b", folder="work")
        with new.on():
            net.join(self.url, new.root, sys.executable, "server-1")
            net.sync(new.root, "Europe/Berlin")
        with c.on():
            with self.assertRaisesRegex(ValueError, "another computer has the name server-1"):
                net.remove(c.root, "server-1")
            self.assertIn("server-1", net.roster(c.root)["computers"])
            with mock.patch.object(net, "_fetch", return_value=""), self.assertRaisesRegex(ValueError, "could not reach"):
                net.remove(c.root, "server-1")
        c.sync()
        with c.on():
            net.remove(c.root, "server-1")      # now it knows which one it is
            self.assertNotIn("server-1", net.roster(c.root)["computers"])

    def test_a_replacement_survives_a_removal_of_the_old_one_in_a_merge(self):
        base = {"computers": {"studio": {"id": "a"}, "server-1": {"id": "b"}}}
        gone, new = {"computers": {"studio": {"id": "a"}}}, {"computers": {"studio": {"id": "a"}, "server-1": {"id": "c"}}}
        for ours, theirs in ((gone, new), (new, gone)):
            self.assertEqual(portable.merge(base, ours, theirs, True), new)
        relabelled = {"computers": {"studio": {"id": "a"}, "server-1": {"id": "b", "labels": ["x"]}}}
        self.assertEqual(portable.merge(base, gone, relabelled, True), gone)

    def test_a_time_a_backup_only_noted_still_counts_after_the_network_ends(self):
        a, b = self._two()
        b.job(now=morning())      # studio was off
        with a.on(), net._edit_local(a.root) as d:      # and noted the same time as taken elsewhere, without which run it was
            d["runs"].setdefault("brief", {}).update(slot=net._read_ref(a.root, "refs/harness/jobs/brief")[1]["slot"])
            d["runs"]["brief"].pop("ran", None)
        with a.on():
            for name in ("server-1", "studio"):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(starter.run_network(a.root, "remove", name), 0)
        self.times(a, '{"Hour": 9, "Minute": 0}')
        a.job(now=morning() + 2 * 3600)
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_setting_over_several_lines_is_refused(self):
        a = self.first()
        path = a.root / net.JOBS / "brief.yaml"
        when = 'calendar: {"Hour": 7, "Minute": 30}\n'
        for text in ("prompt: |\n  Read the mail.\n  Write the brief.\n" + when, "prompt: >-\n  Read the mail.\n" + when, 'prompt: "Read the mail.\n  Write the brief."\n' + when, when + "prompt: Read the mail\n  and write the brief\n", when + "prompt:\n  Read the mail\n"):
            path.write_text(text)
            with a.on(), self.assertRaisesRegex(ValueError, "prompt in .* several lines"):
                net.load_job(a.root, "brief")
        path.write_text('# mine\n---\nprompt: "One.\\nTwo | three"  # note\n\n' + when)
        with a.on():
            self.assertEqual(net.load_job(a.root, "brief")["prompt"], "One.\nTwo | three")

    def test_a_read_only_computer_changes_no_list(self):
        a = self.first()
        with a.on():
            net.add(a.root, "server-8", [], "")
        self.allow(a)
        a.sync()
        b = self.more("server-8", read_only=True)
        before = (b.root / net.ROSTER).read_text()
        with b.on():
            for act in (lambda: net.assign(b.root, "watch", ["studio"], False, "Europe/Berlin"), lambda: net.unassign(b.root, "brief", None, "Europe/Berlin"), lambda: net.remove(b.root, "studio"),
                        lambda: net.add(b.root, "server-9", [], ""), lambda: net.change(b.root, "studio", ["x"], None)):
                with self.assertRaisesRegex(ValueError, "this computer is read-only, so nothing was changed"):
                    act()
        self.assertEqual((b.root / net.ROSTER).read_text(), before)

    def test_a_new_big_file_under_a_shipped_name_stays_here(self):
        with mock.patch.object(net, "REPO_ROOT", self.repo):
            (self.repo / "system/Atlas/big.bin").write_bytes(b"\0ours")
            self.assertFalse(net._is_heavy("Atlas/big.bin", 5, b"\0ours"))
            self.assertTrue(net._is_heavy("Atlas/big.bin", 5, b"\0mine"))
            self.assertTrue(net._is_heavy("Atlas/note.md", net.BIG + 1, b"text"))

    def test_git_settings_that_were_changed_are_put_back(self):
        a = self.first()
        with a.on():
            want = net._git_settings(a.root)
            net._git(a.root, "config", "core.autocrlf", "true")
            net._git(a.root, "config", "--unset-all", "filter.harness.process")
            net._git(a.root, "config", "--add", "merge.harness-json.driver", "something else")
            net._configure(a.root)
            self.assertEqual({k: net._get_all(a.root, k) for k in want}, {k: [v] for k, v in want.items()})

    def test_status_names_a_new_computer_that_waits_for_its_first_yes(self):
        a, b = self.first(), self.more("server-1")
        with b.on():
            net.first_look(b.root, ["x_System/Scripts/tool.py"])
            net.report(b.root)
        a.sync()
        with a.on():
            self.assertIn("server-1 holds changes for your yes", "\n".join(net.status(a.root)[0]))

    def test_the_last_computer_stays_when_another_one_just_joined(self):
        a = self.first()
        b = self.more("server-1")
        with a.on(), self.assertRaisesRegex(ValueError, "server-1 joined"):
            net._alone_again(a.root) if "server-1" in net.roster(a.root)["computers"] else net.remove(a.root, "studio")
        with a.on():
            self.assertIn("studio", net._shared_roster(a.root)["computers"])

    def test_the_way_out_works_when_the_repository_is_gone(self):
        a = self.first()
        self.allow(a)
        a.sync()
        Path(self.url).rename(self.url + ".gone")
        with a.on():
            with self.assertRaises(ValueError):
                net.remove(a.root, "studio")
            net._git(a.root, "remote", "remove", "origin")
            net.remove(a.root, "studio")
            self.assertIn("One computer", net.status(a.root)[0][0])
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])

    def test_a_failed_join_leaves_what_you_saved_meanwhile(self):
        self.first()
        for stage in ("clone", "checkout"):
            c = Computer(self.base, f"new-{stage}", folder="work")
            c.root.mkdir()
            real = net._git

            def git(root, *args, **kw):
                if args[0] == stage:
                    done = real(root, *args, **kw)
                    (c.root / "Inbox").mkdir(exist_ok=True)
                    (c.root / "Inbox/mine.md").write_text("mine")
                    if stage == "checkout":
                        (c.root / "Atlas/note.md").write_text("mine too")      # a name the network uses as well
                    return subprocess.CompletedProcess(args, 1, "", "the line dropped") if stage == "checkout" else done
                return real(root, *args, **kw)
            with c.on(), mock.patch.object(net, "_git", git), self.assertRaisesRegex(ValueError, "not empty|line dropped"):
                net.join(self.url, c.root, sys.executable, c.name)
            self.assertEqual(sorted(p.relative_to(c.root).as_posix() for p in c.root.rglob("*") if p.is_file()), ["Atlas/note.md"] * (stage == "checkout") + ["Inbox/mine.md"])
            self.assertEqual([p.name for p in c.home.iterdir() if "joining" in p.name], [])

    def test_what_your_profile_allows_waits_for_a_yes(self):
        self.assertTrue(net.guarded("x_System/Assistant/USER.md"))
        self.assertTrue(net.guarded("x_System/Assistant/user.md"))
        self.assertTrue(net.guarded("x_System/Assistant/EA.md"))
        self.assertFalse(net.guarded("x_System/Assistant/MEMORY.md"))

    def test_a_heavy_file_in_an_older_version_is_not_shared(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.root / "Atlas/scan.pdf").write_bytes(b"%PDF-1.7 x")
            for args in (("init", "-q", "-b", "main"), ("add", "Atlas/scan.pdf"), ("-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-qm", "old")):
                subprocess.run(["git", *args], cwd=c.root, check=True, capture_output=True)
            with self.assertRaisesRegex(ValueError, "Atlas/scan.pdf"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")
            (c.root / ".git").rename(self.base / "old-git")      # the way out it names
            net.start(c.root, self.url, "Europe/Berlin", "laptop")
            (c.root / "Atlas/two.pdf").write_bytes(b"%PDF-1.7 y")
            for args in (("add", "Atlas/two.pdf"), ("-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-qm", "by an agent")):
                subprocess.run(["git", *args], cwd=c.root, check=True, capture_output=True)
        with self.assertRaisesRegex(ValueError, r"Atlas/two.pdf.*git reset --soft") as told:
            c.sync()
        subprocess.run(["git", "reset", "-q", "--soft", re.search(r"--soft (\w+)", str(told.exception))[1]], cwd=c.root, check=True)
        c.sync()
        self.assertNotIn(".pdf", subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout)
        self.assertTrue((c.root / "Atlas/two.pdf").is_file())

    def test_a_setting_both_changed_shows_both_answers_in_the_draft(self):
        with tempfile.TemporaryDirectory() as t:
            files = [Path(t) / n for n in "bot"]
            for f, zone in zip(files, ("UTC", "Europe/Dublin", "Europe/Paris")):
                f.write_text(f'name: "Ann"\ntime_zone: "{zone}"\n')
            self.assertEqual(portable.main(["owner", *map(str, files)]), 1)
            text = files[1].read_text()
        for part in ("<<<<<<<", "Europe/Dublin", "Europe/Paris", ">>>>>>>"):
            self.assertIn(part, text)

    def test_a_calendar_line_nobody_can_read_is_named_and_stops_only_its_job(self):
        a = self.first()
        a.sync()
        self.allow(a)
        self.allow(a, "watch")
        self.times(a, "{Hour: 9, Minute: 30}")
        with a.on(), mock.patch.object(net, "_tell") as tell:
            for _ in range(2):
                self.assertIn("brief does not run", " ".join(net.apply(a.root, "Europe/Berlin")))
                self.assertEqual(net.run_job(a.root, "brief", "Europe/Berlin", morning()), 1)
            self.assertEqual(tell.call_count, 1)
            self.assertIn('{"Hour": 7, "Minute": 30}', tell.call_args[0][1])
            self.assertIn("brief does not run", "\n".join(net.status(a.root)[0]))
        self.assertIn("watch", a.cron())

    def test_a_computer_taken_out_while_it_asks_does_not_run_the_job(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        real = net._claim

        def slow(*args, **kw):
            got = real(*args, **kw)
            with a.on():
                net.remove(a.root, "server-1")
                net.sync(a.root, "Europe/Berlin")
            return got

        with mock.patch.object(net, "_claim", slow):
            b.job(now=morning())
        self.assertEqual(self.ran(), [])
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])

    def test_a_folder_that_was_never_compared_cannot_be_accepted(self):
        a = self.first()
        a.sync()
        with a.on():
            (net._own_dir(a.root) / "joined").write_text(net.NOT_COMPARED + "\n")
            with self.assertRaisesRegex(ValueError, "never compared"):
                net.sync(a.root, "Europe/Berlin", accept=True)
            self.assertTrue((net._own_dir(a.root) / "joined").is_file())

    def test_a_run_is_given_back_when_its_log_cannot_be_made(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        logs = a.root / "x_System/Assistant/logs"
        if logs.exists():
            shutil.rmtree(logs)
        logs.write_text("in the way")
        self.assertEqual(a.job(now=morning()), 1)
        b.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_mac_lets_a_running_job_finish(self):
        """Taking a job out of launchd, or writing it again, stops the run in progress. So that waits."""
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
        calls, real, agents = [], subprocess.run, self.base / "agents"

        def fake(cmd, *a, **k):
            if cmd[0] != "launchctl":
                return real(cmd, *a, **k)
            calls.append(cmd[1])
            return subprocess.CompletedProcess(cmd, 0 if cmd[1] != "print" or list(agents.glob("*.plist")) else 1, "", "")

        with c.on(), mock.patch.object(net, "system_name", return_value="mac"), mock.patch.object(net, "_agents", return_value=agents), mock.patch.object(net.subprocess, "run", fake):
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            old = next(agents.glob("*.brief.plist")).read_bytes()
            with open(net._own_dir(c.root) / "brief.lock", "w") as gate:
                fcntl.flock(gate, fcntl.LOCK_EX)
                calls.clear()
                self.times(c, '{"Hour": 8, "Minute": 30}')
                net.apply(c.root, "Europe/Berlin")
                self.assertEqual(next(agents.glob("*.brief.plist")).read_bytes(), old)
                net.unassign(c.root, "brief", None, "Europe/Berlin")
                self.assertNotIn("bootout", calls)
                self.assertEqual(net.local(c.root)["later"], ["brief"])
            net.catch_up(c.root, "brief", "Europe/Berlin")
            self.assertIn("bootout", calls)
            self.assertEqual((list(agents.glob("*.plist")), net.local(c.root)["later"]), ([], []))

    def test_a_mac_job_starts_the_catch_up_after_its_run(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            with net._edit_local(c.root) as d:
                d["later"] = ["brief"]
            with mock.patch.object(net.subprocess, "Popen", wraps=subprocess.Popen) as start:
                net.run_job(c.root, "brief", "Europe/Berlin", morning())
            self.assertIn("catch_up", str(start.call_args_list[-1]))
            for _ in range(100):
                if not net.local(c.root)["later"]:
                    break
                threading.Event().wait(0.1)
            self.assertEqual(net.local(c.root)["later"], [])

    def test_your_own_ignore_file_in_the_harness_folder_is_kept(self):
        root = self.base / "mine"
        (root / net.OWN).mkdir(parents=True)
        (root / net.OWN / ".gitignore").write_text("secrets.txt\n")
        with self.assertRaisesRegex(ValueError, "did not write"):
            net.prepare(root, sys.executable)
        self.assertEqual((root / net.OWN / ".gitignore").read_text(), "secrets.txt\n")

    def test_a_computer_that_leaves_by_itself_can_say_so(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with b.on():
            net.remove(b.root, "server-1")
        b.sync()
        a.sync()
        self.assertEqual(list(net.roster(a.root)["computers"]), ["studio"])

    def test_a_yes_on_the_backup_right_after_keeps_both(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        for c, on in ((a, "studio,server-1"), (b, None)):
            with c.on():
                starter.run_schedules(c.root, enable="brief", on=on)
        a.sync()
        for c in (a, b):
            self.assertEqual(net.roster(c.root)["jobs"]["brief"]["on"], ["studio", "server-1"])
            with c.on():
                self.assertIn("brief", net.local(c.root)["jobs"])

    def test_a_big_saved_sign_in_is_not_shared(self):
        a = self.first()
        (a.root / "Inbox").mkdir(exist_ok=True)
        (a.root / "Inbox/export.json").write_text('{"pad": "' + "x " * 15000 + '", "refresh_' + 'token": "' + "Qa1" * 400 + '"}')
        with self.assertRaisesRegex(ValueError, "Inbox/export.json"):
            a.sync()

    def test_an_old_history_with_a_settings_file_is_not_shared(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.root / ".env").write_text("CLIENT_PASSWORD=plain-words\n")
            for args in (("init", "-q", "-b", "main"), ("add", "-f", ".env"), ("-c", "user.name=a", "-c", "user.email=a@b.c", "commit", "-qm", "old")):
                subprocess.run(["git", *args], cwd=c.root, check=True, capture_output=True)
            with self.assertRaisesRegex(ValueError, r"\.env"):
                net.start(c.root, self.url, "Europe/Berlin", "laptop")

    def test_an_old_yes_does_not_fit_a_job_given_back(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        b.sync()
        a.sync()      # from here on the second computer is away
        with a.on():
            net.unassign(a.root, "brief", None, "Europe/Berlin")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        b.sync()
        b.job(now=morning())
        self.assertEqual(self.ran(), [])
        self.allow(b)
        b.sync()
        b.job(now=morning())
        self.assertEqual(self.ran(), ["server-1"])

    def test_a_server_that_refuses_the_records_is_reported(self):
        a = self.first()
        self.allow(a)
        a.sync()
        hook = Path(self.url) / "hooks/update"
        hook.write_text('#!/bin/sh\ncase "$1" in refs/harness/*) exit 1;; esac\n')
        hook.chmod(0o755)
        a.job(now=morning())
        with a.on():
            self.assertIn("refs/harness", net.local(a.root)["runs"]["brief"]["note"])
        self.assertEqual(self.ran(), [])

    def test_keys_of_many_services_are_known(self):
        for head, tail in (("sk_", "live_" + "a1" * 12), ("rk_", "live_" + "a1" * 12), ("whsec", "_" + "a1" * 16), ("glpat", "-" + "a1" * 10), ("npm", "_" + "a1" * 18),
                           ("GOCSPX", "-" + "a1" * 14), ("SG", "." + "a1" * 11 + "." + "a1" * 21), ("shpat", "_" + "a1" * 16), ("lin_", "api_" + "a1" * 20), ("pat-", "na1-" + "0a1b2c3d-" + "0a1b-" * 3 + "0a1b2c3d4e5f")):
            self.assertRegex((head + tail).encode(), net.KEYS)
        self.assertRegex(b"HF_TOKEN=" + b"hf_" + b"a1" * 17, net.KEYS)
        for fine in (b"task_live_view", b"the sk_live prefix", b"risk_test_plan", b"0123456789abcdef" * 4):
            self.assertNotRegex(fine, net.KEYS)

    def test_sign_in_tokens_and_database_logins_are_keys(self):
        for head, tail in (("eyJ", "hbGciOiJI.eyJ" + "a1" * 8 + "." + "a1" * 12), ("Bearer ", "a1B2" * 10), ("ASIA", "A1B2" * 4), ("1//", "0" + "a1" * 18), ("sk-or", "-v1-" + "a1" * 20),
                           ("figd", "_" + "a1" * 20), ("dckr", "_pat_" + "a1" * 12), ("postgres", "://app:s3cretpassw0rd@db.example.com/x")):
            self.assertRegex((head + tail).encode(), net.KEYS)
        for fine in (b"postgres" + b"://localhost:5432/app", b"postgresql" + b"://user:password@host/db", b"the bearer of this letter", b"Authorization: Bearer $TOKEN", b"meet at 10.30.45:12"):
            self.assertNotRegex(fine, net.KEYS)

    def test_what_steers_your_agent_waits_for_a_yes(self):
        for n in ("x_System/Assistant/triage/rules.md", "x_System/Assistant/SOUL.md", "Atlas/Reference/Payment and Spend Gate.md", "Atlas/Reference/Agent Access Control - 2FA Channel and 1Password.md"):
            self.assertRegex(n, net.STEERS)
        self.assertNotRegex("x_System/Assistant/daily/2026-01-01.md", net.STEERS)

    def test_a_job_that_could_not_be_turned_on_does_not_start_later(self):
        a = self.first()
        a.sync()
        with a.on():
            before = json.dumps(net.roster(a.root)["jobs"])
            with unittest.mock.patch.object(net, "apply", side_effect=ValueError("no scheduler")), self.assertRaisesRegex(ValueError, "no scheduler"):
                net.assign(a.root, "brief", None, False, "UTC")
            self.assertEqual(json.dumps(net.roster(a.root)["jobs"]), before)
            self.assertNotIn("brief", net.local(a.root)["jobs"])

    def test_a_job_whose_file_is_gone_is_told_once(self):
        a = self.first()
        self.allow(a)
        (a.root / net.JOBS / "brief.yaml").unlink()
        with a.on(), unittest.mock.patch.object(net, "_tell") as tell:
            net.apply(a.root, "UTC")
            net.apply(a.root, "UTC")
            self.assertEqual(tell.call_count, 1)
            self.assertEqual(net.local(a.root)["runs"]["brief"]["note"], net.NO_FILE)

    def test_a_key_in_a_note_is_not_shared(self):
        a = self.first()
        (a.root / "Atlas/oops.md").write_text("token " + "ghp_" + "a1" * 18)
        with self.assertRaisesRegex(ValueError, "Atlas/oops.md"):
            a.sync()
        self.assertEqual(subprocess.run(["git", "-C", self.url, "grep", "-c", "ghp_", "main"], capture_output=True).stdout, b"")

    def test_removing_a_computer_turns_its_jobs_off(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        with a.on():
            net.remove(a.root, "server-1")
        a.sync()
        b.sync()
        self.assertEqual(b.cron().strip(), "")
        self.assertEqual(net.roster(a.root)["jobs"], {})

    def test_two_owners_each_add_a_backup_and_both_stay(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        self.allow(a)
        for x in (a, b, c):
            x.sync()
        for x, name in ((b, "server-1"), (c, "server-2")):
            self.allow(x, on=["studio", name])
        b.sync()
        self.assertIn("both changes were kept", " ".join(c.sync()))
        for x in (a, b, c):
            x.sync()
            self.assertEqual(net.roster(x.root)["jobs"]["brief"]["on"], ["studio", "server-1", "server-2"])
        for x in (b, c):      # the yes each of them gave still counts
            with x.on():
                self.assertIn("brief", net.local(x.root)["jobs"])

    def test_a_choice_that_lost_is_told_to_the_owner(self):
        a, b, c = self.first(), self.more("server-1"), self.more("server-2")
        a.sync()
        self.allow(a)
        for x in (a, b, c):
            x.sync()
        for x, name in ((b, "server-1"), (c, "server-2")):
            self.allow(x, on=[name])
        b.sync()
        with mock.patch.object(net, "_tell") as tell:
            c.sync()
        told = " ".join(str(call.args[1]) for call in tell.call_args_list)
        self.assertIn("It is now on server-1, as set there. Here it was on server-2", told)
        self.assertIn("--enable brief --on server-2", told)

    def test_heavy_files_stay_here_and_are_named_once(self):
        a = self.first()
        files = {"Inbox/scan.pdf": b"%PDF-1.7 x", "Inbox/floor plan.SVG": b"<svg/>", "Atlas/data.bin": b"DATA\0\0", "Inbox/long.csv": b"a,b\n" * 2_600_000, "x_System/Skills/demo/small.png": b"DATA\0", "x_System/Skills/demo/small.bin": b"DATA\0", "Atlas/[odd] name.bin": b"\0", "Atlas/new.md": b"hello"}
        for n, data in files.items():
            (a.root / n).parent.mkdir(parents=True, exist_ok=True)
            (a.root / n).write_bytes(data)
        with a.on():
            net._git(a.root, "add", "Atlas/data.bin")      # staged by hand
        with mock.patch.object(net, "_tell") as tell:
            said = " ".join(a.sync())
            a.sync()
        self.assertEqual(tell.call_count, 1)
        held = subprocess.run(["git", "-C", self.url, "ls-tree", "-rz", "--name-only", "main"], capture_output=True, text=True).stdout.split("\0")
        for n in ("Atlas/new.md", "x_System/Skills/demo/small.png"):
            self.assertIn(n, held)
        self.assertNotIn("x_System/Skills/demo/small.bin", held)
        self.assertIn("and 1 more", said)
        for n in ("Inbox/scan.pdf", "Inbox/floor plan.SVG", "Atlas/data.bin", "Inbox/long.csv", "Atlas/[odd] name.bin"):
            self.assertNotIn(n, held)
            self.assertIn(n, said)
            self.assertEqual((a.root / n).read_bytes(), files[n])

    def test_heavy_files_stay_out_of_the_first_version(self):
        c = Computer(self.base, "studio")
        with c.on():
            starter.init_brain(c.root, self.repo)
            (c.root / "Atlas/scan.pdf").write_bytes(b"%PDF-1.7 x")
            self.assertIn("Atlas/scan.pdf", " ".join(net.start(c.root, self.url, "Europe/Berlin", "studio")))
        self.assertNotIn("scan.pdf", subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout)

    def test_a_removed_read_only_computer_takes_in_nothing_more(self):
        a = self.first()
        with a.on():
            net.add(a.root, "server-8", [], "")
        a.sync()
        b = self.more("server-8", read_only=True)
        with a.on():
            net.remove(a.root, "server-8")
        (a.root / "Atlas/later.md").write_text("after it left")
        a.sync()
        for _ in range(2):
            self.assertIn("takes in nothing more", " ".join(b.sync()))
        self.assertFalse((b.root / "Atlas/later.md").exists())
        self.assertEqual(b.cron().strip(), "")

    def test_a_server_that_takes_one_thing_at_a_time_gets_the_records_first(self):
        c = Computer(self.base, "studio")
        real, sent = net._git, []

        def git(root, *a, **k):
            if a[0] == "push":
                if "--atomic" in a:
                    return subprocess.CompletedProcess(a, 1, "", "fatal: the receiving end does not support --atomic push")
                sent.append(" ".join(a))
                if refuse and "refs/harness/" in sent[-1]:
                    return subprocess.CompletedProcess(a, 1, "", " ! [remote rejected] abc -> refs/harness/jobs/brief (hook declined)")
            return real(root, *a, **k)
        with c.on():
            starter.init_brain(c.root, self.repo)
        self.allow(c)
        c.job(now=morning())
        refuse = True
        with c.on(), mock.patch.object(net, "_git", git):
            with self.assertRaisesRegex(ValueError, "small records"):
                net.start(c.root, self.url, "Europe/Berlin", "studio")
            self.assertFalse([p for p in sent if "refs/heads/" in p])
            sent.clear()
            refuse = False
            net.start(c.root, self.url, "Europe/Berlin", "studio")
        self.assertIn("refs/harness/jobs/brief", sent[0])
        self.assertIn("refs/heads/", sent[1])

    def test_a_read_only_computer_takes_in_and_never_writes(self):
        a = self.first()
        with self.assertRaisesRegex(ValueError, "cannot add itself"):
            self.more("server-9", read_only=True)
        with a.on():
            net.add(a.root, "server-8", ["always-on"], "")
        a.sync()
        b = self.more("server-8", read_only=True)
        before = subprocess.run(["git", "-C", self.url, "rev-parse", "main"], capture_output=True).stdout
        (b.root / "Atlas/mine.md").write_text("local")
        b.sync()
        self.assertEqual(subprocess.run(["git", "-C", self.url, "rev-parse", "main"], capture_output=True).stdout, before)
        with a.on(), self.assertRaisesRegex(ValueError, "read-only"):
            net.assign(a.root, "brief", ["server-8"], False, "Europe/Berlin")

    def test_a_public_repository_is_refused(self):
        c = Computer(self.base, "laptop")
        with c.on(), mock.patch.object(net, "_public", return_value=True):
            starter.init_brain(c.root, self.repo)
            with self.assertRaisesRegex(ValueError, "make it private"):
                net.start(c.root, "https://github.com/a/b", "Europe/Berlin", "laptop")
        self.assertFalse((c.root / ".git").exists())

    def test_status_says_what_needs_you(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        with a.on():
            text = "\n".join(net.status(a.root)[0])
        self.assertIn("brief on server-1 waits for your yes there", text)
        with a.on(), mock.patch("time.time", return_value=time.time() + 7200):
            text = "\n".join(net.status(a.root)[0])
        self.assertIn("server-1 has been quiet since 2 hours ago", text)


class Clocks(unittest.TestCase):
    JOB = {"calendar": {"Hour": 7, "Minute": 30, "Weekday": 1}}

    def test_a_server_on_another_clock_runs_at_the_owners_time_all_year(self):
        self.addCleanup(time.tzset)
        for tz, zone in (("UTC", "Europe/Berlin"), ("Asia/Kolkata", "America/New_York"), ("America/Los_Angeles", "Australia/Lord_Howe"), ("Europe/Berlin", "Europe/Berlin")):
            with mock.patch.dict(os.environ, {"TZ": tz}):
                time.tzset()
                wake = net.wake_times(self.JOB, zone)
                start, last, ran = 1798761600, "", []      # 2027-01-01, a full year
                for minute in range(0, 366 * 1440):
                    now = start + minute * 60
                    here = time.localtime(now)
                    if any(w["Minute"] == here.tm_min and w.get("Hour", here.tm_hour) == here.tm_hour and w.get("Weekday", (here.tm_wday + 1) % 7) == (here.tm_wday + 1) % 7 for w in wake):
                        slot = net.last_slot(self.JOB, zone, now)
                        if slot[0] > last and now - slot[1] < net.TOO_LATE:
                            ran.append(dt.datetime.fromtimestamp(now, net._zone(zone)).strftime("%a %H:%M"))
                        last = max(last, slot[0])
            self.assertEqual((len(ran), set(ran)), (52, {"Mon 07:30"}), (tz, zone))
        time.tzset()

    def test_a_time_the_clocks_skip_is_due_when_they_jump(self):
        job, at = {"calendar": {"Hour": 2, "Minute": 30}}, lambda u: dt.datetime.fromisoformat(u + "+00:00").timestamp()
        self.assertEqual(net._due(job, "America/New_York", at("2027-03-14T07:00:30")), ("2027-03-14T02:30", at("2027-03-14T07:00:00")))      # 3:00 AM, right after the jump
        self.assertEqual(net._due(job, "America/New_York", at("2027-03-14T06:59:30"))[0], "2027-03-13T02:30")
        self.assertEqual(net._due(job, "America/New_York", at("2027-11-07T07:30:00")), ("2027-11-07T02:30", at("2027-11-07T07:30:00")))
        self.assertEqual(net._due({"calendar": {"Hour": 1, "Minute": 30}}, "America/New_York", at("2027-11-07T06:45:00")), ("2027-11-07T01:30", at("2027-11-07T05:30:00")))      # 1:30 comes twice: the first

    def test_cron_lines(self):
        self.assertEqual(net._cron_times([{"Hour": 7, "Minute": 5, "Weekday": 7}], None), ["5 7 * * 0"])
        self.assertEqual([net._cron_times([], net._step(n, 1))[0] for n in (60, 1800, 5400, 18000, 90)], ["*/1 * * * *", "*/5 * * * *", "*/5 * * * *", "*/5 * * * *", "*/1 * * * *"])

    def test_a_long_interval_is_kept(self):
        slots = {net._due({"interval": 18000}, "UTC", 1798761600 + m * 60)[1] for m in range(0, 30 * 1440, 5)}
        self.assertEqual(len(slots), 30 * 86400 // 18000 + 1)
        self.assertTrue(all(b - a == 18000 for a, b in zip(sorted(slots), sorted(slots)[1:])))


class Portable(unittest.TestCase):
    def test_a_short_home_folder_is_found_wherever_a_path_can_begin(self):
        for text in (b"cc -I/root/include x.c", b"docker run -v/root:/x", b"cc -isystem/root/inc", b"\x1b[32m/root/x", b"'\\033[1;32m/root/x'", b"\\f/root/x", b"a=/root", b"/root:/root", b'"${1:-/root}"', b"${X-/root/.cache}", b"${X:=/root}"):
            with self.subTest(text):
                there = portable.clean(text, ["/srv/co"], "/root")
                self.assertNotIn(b"/root", there)
                self.assertEqual(portable.smudge(there, "/srv/co", "/root"), text)
        for text in (b"/mnt/root/data", b"/x-a/root/y", b"${ROOTFS}/root/.bashrc", b"~/root/x", b"$(pwd)/root/x", b"/rooted", b"/root-2"):
            self.assertEqual(portable.clean(text, ["/srv/co"], "/root"), text)

    def test_every_shell_default_is_found(self):
        for form in ("paths[0]", "paths[$i]", "paths[${i}]", "paths[$((i-1))]", 'm["a b"]', "a[@]", "a[b[c[0]]]", "a[b[c[d[1]]]]", "!name", "@", "1", "X"):
            for op in ("-", ":-", ":=", "=", "+", ":+", "?"):
                text = f'"${{{form}{op}/company/bin}}"'.encode()
                with self.subTest(text):
                    there = portable.clean(text, ["/company"], "/home/x")
                    self.assertEqual(there, text.replace(b"/company", b"__HARNESS_HOME__"))
                    self.assertEqual(portable.smudge(there, "/srv/other", "/home/x"), text.replace(b"/company", b"/srv/other"))
        self.assertEqual(portable.clean(b"${m[/company/a]-/company/b}", ["/company"], "/h/x"), b"${m[__HARNESS_HOME__/a]-__HARNESS_HOME__/b}")

    def test_a_folder_name_only_a_mac_reads_as_ours_waits_for_a_yes(self):
        for name in ("x_System/Assistant/boot\ufb06rap/generated/rules/zz.md", "x_System/Assistant/\ufb06ate/founder-harness-install.json", "x_System/Assistant/BOOTSTRAP/a.md", "x_System/Assistant/state/founder-harne\u00df-x.json", "Atlas/a/s\u212aill.md"):
            self.assertTrue(net.guarded(name), name)
        for name in ("Atlas/People/Zo\u00eb Stra\u00dfe.md", "Inbox/\ufb01rst.md", "Atlas/\u2026thoughts.md", "Efforts/Plan.MD", "x_System/Assistant/daily/2027-01-01.md", "x_System/Skills/triage/state/a.json"):
            self.assertFalse(net.guarded(name), name)

    def test_a_short_home_folder_is_not_found_inside_another_path(self):
        self.assertEqual(portable.clean(b"B=/mnt/root/data\nC=/root/x \"\\n/root/y\"", ["/srv/co"], "/root"), b"B=/mnt/root/data\nC=__HOME__/x \"\\n__HOME__/y\"")

    def test_paths_survive_the_round_trip(self):
        text = b"/Users/a/co/x /Users/a/company2 /Users/a/.cache \xff"
        shared = portable.clean(text, ["/Users/a/co"], "/Users/a")
        self.assertEqual(shared, b"__HARNESS_HOME__/x __HOME__/company2 __HOME__/.cache \xff")
        self.assertEqual(portable.clean(b"\0/Users/a", ["/x"], "/Users/a"), b"\0/Users/a")
        self.assertEqual(portable.smudge(shared, "/Users/a/co", "/Users/a"), text)

    def test_the_same_heading_twice_stays_twice(self):
        base = "# mine\nname: A\n\n# mine\nproduct: B\n\ndomain: c.example\n"
        self.assertEqual(portable.merge_owner(base, base.replace("A", "Ann"), base.replace("B", "Bee")), base.replace("A", "Ann").replace("B", "Bee"))

    def test_two_computers_can_each_add_a_line(self):
        self.assertEqual(portable.merge({"c": {"a": 1}}, {"c": {"a": 1, "b": 2}}, {"c": {"a": 1, "d": 3}}), {"c": {"a": 1, "b": 2, "d": 3}})
        self.assertEqual(portable.merge({"a": 1, "b": 2}, {"b": 2}, {"a": 1, "b": 3}), {"b": 3})
        job = lambda *on: {"jobs": {"x": {"on": list(on)}}}
        self.assertEqual(portable.merge(job("a"), job("b"), {"jobs": {}}, True), {"jobs": {}})
        self.assertEqual(portable.merge(job("a"), {"jobs": {}}, job("c"), True), {"jobs": {}})
        self.assertEqual(portable.merge(job("a"), job("b"), job("c"), True), job("c"))
        self.assertEqual(portable.merge(job("a"), job("a", "b"), job("a", "c"), True), job("a", "c", "b"))
        self.assertEqual(portable.merge(job("a"), job("b", "a"), job("a", "c"), True), job("a", "c"))

    def test_a_big_file_goes_through_the_filter(self):
        data = "\u00e9 line\n".encode() * 25_000 + b"/h/co/x"
        def pack(*parts):
            return b"".join(b"%04x" % (len(p) + 4) + p for p in parts) + b"0000"
        sent = pack(b"git-filter-client\n", b"version=2\n") + pack(b"capability=clean\n") + pack(b"command=clean\n", b"pathname=x\n") + pack(*(data[i:i + 65000] for i in range(0, len(data), 65000)))
        out = io.BytesIO()
        portable.serve("/h/co", "/h", io.BytesIO(sent), out)
        out.seek(0)
        portable._list(out), portable._list(out), portable._list(out)
        self.assertEqual(b"".join(portable._list(out)), data[:-7] + b"__HARNESS_HOME__/x")

    def test_two_computers_can_change_different_settings(self):
        base = 'name: "Maya"\ncompany: "Acme"\npacks: [ads]\n# mine\n'
        joined = portable.merge_owner(base, base.replace("Acme", "Acme Freight").replace("[ads]", "[ads, video]"), base.replace("[ads]", "[content]") + 'phone: "1"\n')
        self.assertEqual(joined, 'name: "Maya"\ncompany: "Acme Freight"\npacks: [content, video]\n# mine\nphone: "1"\n')
        self.assertIsNone(portable.merge_owner(base, base.replace("Acme", "A"), base.replace("Acme", "B")))


class EverydayUse(NetworkCase):
    """What normal use runs into, found by an outside reader."""

    def test_ordinary_words_are_not_keys(self):
        for text in (b"https://example.com/blog/risk-management-framework-for-startups", b"task-follow-up-with-the-new-customer-2030", b"desk-research-on-the-new-warehouse-2030"):
            self.assertFalse(net.KEYS.search(text), text)
        for text in (b"key=sk-" + b"aB3" * 10, b"sk-proj-" + b"aB3" * 10):
            self.assertTrue(net.KEYS.search(text), text)

    def test_a_key_in_a_file_name_is_named_without_the_key_and_can_be_fixed(self):
        a = self.first()
        bad = a.root / "Efforts" / ("sk-" + "aB3" * 10 + ".md")
        bad.parent.mkdir(exist_ok=True)
        bad.write_text("x")
        with self.assertRaisesRegex(ValueError, "Efforts/sk-") as told:
            a.sync()
        self.assertNotIn("aB3aB3", str(told.exception))
        bad.rename(a.root / "Efforts/plan.md")
        self.assertIn("shared", a.sync())

    def test_trouble_is_told_once_shown_everywhere_and_goes_away(self):
        a, b = self.first(), self.more("server")
        note = a.root / "Atlas/k.md"
        note.write_text("sk-" + "aB3" * 10)
        with mock.patch.object(net, "_tell") as tell:
            for _ in range(2):
                with self.assertRaises(ValueError):
                    a.sync()
        self.assertEqual(tell.call_count, 1)
        for c in (a, b):
            with c.on():
                self.assertIn("studio stopped sharing", "\n".join(net.status(c.root)[0]))
        note.unlink()
        a.sync()
        with b.on():
            self.assertNotIn("stopped sharing", "\n".join(net.status(b.root)[0]))

    def test_both_add_to_the_days_log(self):
        a, b = self.first(), self.more("server")
        log = "x_System/Assistant/daily/2030-01-01.md"
        (a.root / log).parent.mkdir(parents=True, exist_ok=True)
        (a.root / log).write_text("start\n")
        a.sync(), b.sync()
        for c in (a, b):
            with (c.root / log).open("a") as f:
                f.write(f"from {c.name}\n")
        a.sync(), b.sync(), a.sync()
        self.assertEqual(sorted((a.root / log).read_text().splitlines()), ["from server", "from studio", "start"])

    def test_private_files_stay_out_also_with_your_own_gitignore(self):
        c = Computer(self.base, "studio")
        with c.on():
            c.root.mkdir(parents=True)
            (c.root / ".gitignore").write_text("node_modules/\n")
            starter.init_brain(c.root, self.repo)
            for rel in ("x_System/Attachments/passport.pdf", ".env", "Atlas/server.pem"):
                (c.root / rel).parent.mkdir(parents=True, exist_ok=True)
                (c.root / rel).write_text("private")
            net.start(c.root, self.url, "Europe/Berlin", "studio")
        held = subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout
        self.assertIn("Atlas/note.md", held)
        for name in ("passport", ".env", "server.pem"):
            self.assertNotIn(name, held)

    def test_attachments_stay_here_whatever_your_gitignore_says(self):
        a = self.first()
        with (a.root / ".gitignore").open("a") as f:
            f.write("\n!*.pdf\n!x_System/Attachments/**\n")
        a.sync()
        (a.root / "x_System/Attachments").mkdir(parents=True, exist_ok=True)
        (a.root / "x_System/Attachments/passport.pdf").write_text("private")
        (a.root / "Atlas/new.md").write_text("hello")
        a.sync()
        a.sync()
        held = subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout
        self.assertIn("Atlas/new.md", held)
        self.assertNotIn("passport", held)
        self.assertTrue((a.root / "x_System/Attachments/passport.pdf").is_file())

    def test_a_computer_that_never_reported_is_not_called_fine(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            roster = net.roster(a.root)
            roster["computers"]["server-2"] = dict(roster["computers"]["server-1"])
            roster["jobs"]["brief"] = {"on": ["server-2"]}
            net._save_roster(a.root, roster)
            said = "\n".join(net.status(a.root)[0])
        self.assertIn("server-2 has jobs but never sent any news", said)
        self.assertNotIn("Nothing needs you", said)

    def test_files_of_another_program_in_our_folder_are_not_replaced(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            (root / ".harness/bin").mkdir(parents=True)
            (root / ".harness/bin/harness").write_text("theirs")
            with self.assertRaisesRegex(ValueError, "bin/harness"):
                net.prepare(root, sys.executable)
            self.assertEqual((root / ".harness/bin/harness").read_text(), "theirs")

    def test_a_project_with_its_own_history_is_left_out_and_named(self):
        a = self.first()
        site = a.root / "Efforts/my site"
        site.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(site)], check=True)      # no commit yet
        (site / "a.txt").write_text("x")
        (a.root / "Atlas/new.md").write_text("x")
        said = a.sync()
        self.assertTrue(any("Efforts/my site" in s for s in said), said)
        held = subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout
        self.assertIn("Atlas/new.md", held)
        self.assertNotIn("my site", held)

    def test_a_key_with_no_pattern_is_never_shared(self):
        a = self.first()
        (a.root / "x_System/Credentials").mkdir(parents=True)
        (a.root / "x_System/Credentials/images.txt").write_text("q7" * 32)
        a.sync()
        self.assertNotIn("Credentials", subprocess.run(["git", "-C", self.url, "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout)
        (a.root / "Atlas/image-api-key.txt").write_text("q7" * 32 + "\n")
        with self.assertRaisesRegex(ValueError, "Atlas/image-api-key.txt"):
            a.sync()
        (a.root / "Atlas/image-api-key.txt").write_text("It is in the key store as image-api-key.\n")
        a.sync()

    def test_a_saved_sign_in_is_never_shared(self):
        a = self.first()
        (a.root / "Atlas/token.json").write_text('{"refresh_token": "1//0gA' + "bC3" * 12 + '", "client_id": "x"}')
        with self.assertRaisesRegex(ValueError, "Atlas/token.json"):
            a.sync()

    def test_an_old_clone_never_undoes_an_update(self):
        a, b = self.first(), self.more("server")
        new = self.base / "engine-new"
        shutil.copytree(self.repo, new)
        (new / "founder_harness").mkdir(exist_ok=True)
        (new / "founder_harness/release.txt").write_text("2030-02-01T00:00:00Z\n")
        (new / "system/Atlas/guide.md").write_text("new guide\n")
        with a.on():
            starter.init_brain(a.root, new, update=True)
        a.sync(), b.sync()
        b.sync(accept=True)
        with b.on():
            self.assertTrue((b.root / "Atlas/guide.md").is_file())
            with self.assertRaisesRegex(ValueError, "newer release"):
                starter.init_brain(b.root, self.repo, update=True)
            self.assertTrue((b.root / "Atlas/guide.md").is_file())
            starter.init_brain(b.root, new, update=True)
        self.assertEqual(net.release(new) == net.release(self.repo), net.release(self.repo) == "")

    def test_trouble_is_over_when_another_computer_ran_it(self):
        a, b = self.first(), self.more("server")
        a.sync()
        self.allow(a, on=["studio", "server"])
        a.sync(), b.sync()
        self.allow(b)
        with b.on():
            with net._edit_local(b.root) as d:
                d["runs"]["brief"] = {"ok": False, "note": "could not reach the shared repository", "slot": ""}
        a.job(now=morning())
        b.job(now=morning() + 60)
        with b.on():
            self.assertIsNot(net.local(b.root)["runs"]["brief"].get("ok"), False)

    def test_you_can_watch_a_job_run_once(self):
        a = self.first()
        with a.on():
            self.assertEqual(net.run_now(a.root, "brief"), 0)
        self.assertEqual(self.ran(), ["studio"])
        self.allow(a)
        a.sync()
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio", "studio"], "a run by hand must not use up the planned one")

    def test_a_wrong_clock_never_takes_a_run(self):
        a = self.first()
        self.allow(a)
        a.sync()
        with mock.patch.object(net, "_clock_off", return_value=30 * 86400.0):
            self.assertEqual(a.job(now=morning(31)), 1)
        self.assertEqual(self.ran(), [])
        with mock.patch.object(net, "_clock_off", return_value=0.0):
            self.assertEqual(a.job(now=morning()), 0)
        self.assertEqual(self.ran(), ["studio"])

    def test_a_run_taken_by_a_wrong_clock_does_not_block_the_next_ones(self):
        a = self.first()
        self.allow(a)
        a.sync()
        self.assertEqual(a.job(now=morning(31)), 0)      # nobody could tell that this clock was wrong
        with mock.patch.object(net, "_clock_off", return_value=0.0):
            a.job(now=morning())
        self.assertEqual(self.ran(), ["studio", "studio"])
        with mock.patch.object(net, "_clock_off", return_value=0.0):
            a.job(now=morning() + 5)
        self.assertEqual(len(self.ran()), 2)


    def test_a_run_already_taken_by_a_wrong_clock_never_runs_again(self):
        a = self.first()
        self.allow(a)
        a.sync()
        self.assertEqual(a.job(now=morning(2)), 0)      # tomorrow's run, on a clock that is a day ahead
        with mock.patch.object(net, "_clock_off", return_value=0.0):
            a.job(now=morning())
            self.assertEqual(self.ran(), ["studio", "studio"])
            a.job(now=morning(2) + 5)      # tomorrow, for real
            self.assertEqual(len(self.ran()), 2)
            a.job(now=morning(3))
        self.assertEqual(len(self.ran()), 3)

    def test_a_message_never_carries_the_key_it_warns_about(self):
        a, key = self.first(), "ghp_" + "a1B2" * 9
        (a.root / f"Atlas/{key}.md").write_text("x")
        with self.assertRaises(ValueError):      # the screen names the file in full, so the owner can find it
            a.sync()
        self.assertNotIn(key, json.dumps(net.local(a.root)))
        self.assertNotIn(key, net._hide(json.dumps({"note": key})))

    def test_a_sign_in_deleted_before_sharing_is_still_found(self):
        a = self.first()
        (a.root / "Atlas/token.json").write_text(json.dumps({"refresh_token": "0." + "AXoAq1w2e3r4t5y6u7i8o9p0aZ"}))
        for args in (("add", "-f", "Atlas/token.json"), ("commit", "-qm", "one"), ("rm", "-q", "Atlas/token.json"), ("commit", "-qm", "two")):
            net._git(a.root, *args)
        with self.assertRaisesRegex(ValueError, "key or password"):
            a.sync()

    def test_a_run_by_hand_waits_for_the_first_look_and_never_on_a_read_only_computer(self):
        a = self.first()
        net._own_dir(a.root).mkdir(parents=True, exist_ok=True)
        (net._own_dir(a.root) / "joined").write_text("x\n")
        with self.assertRaisesRegex(ValueError, "first look"):
            net.run_now(a.root, "brief")
        (net._own_dir(a.root) / "joined").unlink()
        with net._edit_local(a.root) as d:
            d["read_only"] = True
        with self.assertRaisesRegex(ValueError, "read-only"):
            net.run_now(a.root, "brief")

    def test_a_scheduler_nobody_can_read_is_never_called_empty(self):
        a = self.first()
        with mock.patch.object(net, "system_name", return_value="linux"), mock.patch.object(net.shutil, "which", return_value="/usr/bin/crontab"), \
                mock.patch.object(net, "_cron", side_effect=ValueError("could not read this computer's cron table")):
            with self.assertRaisesRegex(ValueError, "could not read"):
                net.installed(a.root)
            with self.assertRaisesRegex(ValueError, "could not read"):
                net.unassign(a.root, "brief", None, "UTC")

    def test_a_safety_file_the_others_deleted_shows_up_at_a_join(self):
        a = self.first()
        (a.root / "x_System/Scripts/tool.py").unlink()
        a.sync()
        with a.on():
            self.assertIn("x_System/Scripts/tool.py (missing here", "\n".join(starter._not_ours(a.root, self.repo)))

    def test_an_ignore_list_does_not_hide_a_missing_safety_file(self):
        a = self.first()
        (a.root / "x_System/Scripts/tool.py").unlink()
        with (a.root / ".gitignore").open("a") as f:
            f.write("\nx_System/Scripts/tool.py\n")
        a.sync()
        with a.on():
            self.assertIn("x_System/Scripts/tool.py (missing here", "\n".join(starter._not_ours(a.root, self.repo)))

    def test_setup_runs_no_builder_before_the_first_look(self):
        a = self.first()
        net._own_dir(a.root).mkdir(parents=True, exist_ok=True)
        (net._own_dir(a.root) / "joined").write_text("x\n")
        with mock.patch.object(starter, "_build", side_effect=AssertionError("ran")):
            self.assertEqual(starter._regenerate(a.root, {}, "python3"), [])

    def test_settings_that_were_there_first_stay(self):
        root = self.base / "had"
        (root / starter.OWNER).parent.mkdir(parents=True)
        (root / starter.OWNER).write_text('name: "Ana"\n')
        with contextlib.redirect_stderr(io.StringIO()) as said:
            starter.init_brain(root, self.repo, owner={"name": "Bo", "company": "Bo Ltd"})
        text = (root / starter.OWNER).read_text()
        self.assertIn("Ana", text)
        self.assertNotIn('"Bo"', text)
        self.assertIn("already sets name", said.getvalue())

    def test_a_removal_from_an_old_list_keeps_the_backup_added_meanwhile(self):
        a, b, c = self.first(), self.more("server-1"), self.more("laptop")
        a.sync()
        self.allow(a, on=["server-1"])
        for x in (a, b, c):
            x.sync()
        self.allow(b)
        with a.on():
            net.assign(a.root, "brief", ["server-1", "studio"], False, "Europe/Berlin")
        a.sync()
        with c.on():      # the laptop has not synced since, so its list knows no backup
            net.remove(c.root, "server-1")
        c.sync()
        a.sync()
        self.assertEqual(net.roster(a.root)["jobs"]["brief"]["on"], ["studio"])
        a.job(now=morning())
        self.assertEqual(self.ran(), ["studio"], "its yes still fits")

    def test_two_computers_take_a_different_runner_off_and_one_can_still_run(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["studio", "server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        with a.on():
            net.unassign(a.root, "brief", ["server-1"], "Europe/Berlin")
        with b.on():
            net.unassign(b.root, "brief", ["studio"], "Europe/Berlin")
        a.sync()
        b.sync()
        a.sync()
        self.assertEqual(net.roster(b.root)["jobs"]["brief"]["on"], ["studio"], "the first shared choice stays")
        self.assertEqual(net.roster(a.root)["jobs"], net.roster(b.root)["jobs"])
        a.job(now=morning())
        b.job(now=morning())
        self.assertEqual(self.ran(), ["studio"])

    def test_a_job_and_the_marks_of_its_turns_are_joined_as_one(self):
        pcs = {n: {"id": n} for n in "abc"}
        net_of = lambda job, computers="abc": {"computers": {n: pcs[n] for n in computers}, "jobs": {"j": job} if job else {}}
        join = lambda *three: portable.merge(*three, agreed=True)["jobs"]
        ab, a, b = ({"on": list(on), "turns": {c: c + "1" for c in on}} for on in ("ab", "a", "b"))
        abc = {"on": ["a", "b", "c"], "turns": {"a": "a1", "b": "b1", "c": "c1"}}
        self.assertEqual(join(net_of(ab), net_of(a), net_of(b)), {"j": b})
        self.assertEqual(join(net_of(ab), net_of(None), net_of(abc)), {}, "turned off wins")
        self.assertEqual(join(net_of(ab), net_of(ab), net_of(ab)), {"j": ab})
        self.assertEqual(join(net_of(a), net_of(None, "bc"), net_of(ab)), {"j": b}, "only its computer went, the new backup stays")
        self.assertEqual(join(net_of(a), net_of(ab), net_of(None, "bc")), {"j": b}, "the other way round too")
        self.assertEqual(join(net_of(a), net_of(None, "bc"), net_of(a)), {})
        again = {"on": ["a", "b"], "turns": {"a": "a2", "b": "b1"}}      # taken away from a and given back, while the other side took b off
        self.assertEqual(join(net_of(ab), net_of(again), net_of(a)), {"j": {"on": ["a"], "turns": {"a": "a2"}}}, "an old yes never fits a new turn")
        plain = {"on": ["a"]}
        self.assertEqual(join(net_of(plain), net_of(plain), net_of(plain)), {"j": plain})

    def test_always_on_is_true_or_false_and_nothing_else(self):
        for word, means in (("False", False), ("FALSE # not now", False), ("True", True), ("true", True), ("false", False)):
            self.assertIs(net.flat_yaml(f"always_on: {word}\n")["always_on"], means, word)
        a = self.first()
        path = a.root / net.JOBS / "brief.yaml"
        was = path.read_text()
        for word in ("no", '"false"', "0", "maybe"):
            path.write_text(was + f"always_on: {word}\n")
            with self.assertRaisesRegex(ValueError, "must be true or false"):
                net.load_job(a.root, "brief")
        path.write_text(was + "always_on: False\n")
        self.allow(a)
        self.assertNotIn("* * * * * cd", a.cron().replace("*/5 * * * * cd", ""))

    def test_a_new_folder_in_the_same_place_has_no_yes_and_no_schedule(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            c.root.rename(c.home / "archive")
            starter.init_brain(c.root, self.repo)
            self.assertEqual(net.local(c.root)["jobs"], {})
        self.assertNotIn("brief", c.cron())
        c.job(now=morning())
        self.assertEqual(self.ran(), [])
        with c.on():      # the new one gets its own yes. Then the old folder comes back to its place
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            c.root.rename(c.home / "second")
            (c.home / "archive").rename(c.root)
            self.assertEqual(net.local(c.root)["jobs"], {})
            c.job(now=morning())
            self.assertEqual(self.ran(), [])
            with self.assertRaisesRegex(ValueError, "belongs to another folder"):
                net.assign(c.root, "brief", None, False, "Europe/Berlin")
            starter.init_brain(c.root, self.repo, update=True)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
        c.job(now=morning())
        self.assertEqual(self.ran(), ["laptop"])

    def test_a_job_changed_while_a_computer_asks_does_not_start_the_old_way(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a, on=["server-1"])
        a.sync()
        b.sync()
        self.allow(b)
        real = net._claim

        def slow(*args, **kw):
            got = real(*args, **kw)
            path = a.root / net.JOBS / "brief.yaml"
            path.write_text(path.read_text().replace("Write the brief", "Write it another way"))
            a.sync()
            return got
        with mock.patch.object(net, "_claim", slow):
            b.job(now=morning())
        self.assertEqual(self.ran(), [])
        with b.on():
            self.assertIn("another version", net.local(b.root)["runs"]["brief"]["note"])
        b.sync()
        b.sync(accept=True)
        b.job(now=morning() + 60)
        self.assertEqual(self.ran(), ["server-1"], "the run was given back, so the new version still takes it")

    def test_two_names_a_mac_cannot_keep_apart_are_never_shared(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (a.root / "Inbox").mkdir(exist_ok=True)
        (b.root / "Inbox").mkdir(exist_ok=True)
        (a.root / "Inbox/Rota.md").write_text("from studio")
        (b.root / "Inbox/rota.md").write_text("from the server")
        a.sync()
        with self.assertRaisesRegex(ValueError, "shares Inbox/Rota.md, and this one has Inbox/rota.md"):
            b.sync()
        self.assertEqual((b.root / "Inbox/rota.md").read_text(), "from the server")
        (b.root / "Inbox/rota.md").rename(b.root / "Inbox/server rota.md")
        b.sync()
        a.sync()
        self.assertEqual((a.root / "Inbox/server rota.md").read_text(), "from the server")
        self.assertEqual((b.root / "Inbox/Rota.md").read_text(), "from studio")
        with a.on():      # both in one version, as only Linux can write it
            blob = net._git(a.root, "hash-object", "-w", "--stdin", data=b"x").stdout.strip()
            env = {"GIT_INDEX_FILE": str(self.base / "index")}
            net._git(a.root, "read-tree", "HEAD", env=env)
            net._git(a.root, "update-index", "--add", "--cacheinfo", f"100644,{blob},Inbox/ROTA.md", env=env)
            made = net._git(a.root, "commit-tree", net._git(a.root, "write-tree", env=env).stdout.strip(), "-p", "HEAD", "-m", "x").stdout.strip()
            with self.assertRaisesRegex(ValueError, "Inbox/ROTA.md and Inbox/Rota.md use one name"):
                net._check_outgoing(a.root, net._git(a.root, "rev-parse", "HEAD").stdout.strip(), made)
        self.assertEqual(net._same_on_a_mac(["a/Caf\u00e9.md", "a/cafe\u0301.md", "b.md", ""]), {("a/Caf\u00e9.md", "a/cafe\u0301.md")})

    def test_a_file_renamed_only_in_its_capitals_still_travels(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        (a.root / "Atlas/plan.md").write_text("one\n")
        a.sync()
        b.sync()
        with a.on():
            net._git(a.root, "mv", "Atlas/plan.md", "Atlas/Plan.md")
        a.sync()
        b.sync()
        with b.on():
            self.assertIn("Atlas/Plan.md", net._git(b.root, "ls-files").stdout)
            self.assertNotIn("Atlas/plan.md", net._git(b.root, "ls-files").stdout)

    def test_leaving_a_repository_that_is_gone_repeats_no_run(self):
        a = self.first()
        self.allow(a)
        a.sync()
        with a.on():
            with net._edit_local(a.root) as d:
                d["runs"]["brief"]["slot"] = ""      # nothing known here about the newest time
            net._git(a.root, "remote", "remove", "origin")
            said = "\n".join(net.remove(a.root, "studio"))
            self.assertIn("Nobody can tell whether another computer ran brief", said)
            self.assertIn("--run-now brief", said)
        a.job()
        self.assertEqual(self.ran(), [])
        a.job(now=morning(2))
        self.assertEqual(self.ran(), ["studio"], "the next times run as planned")

    def test_a_first_start_that_failed_is_not_called_not_run_yet(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            self.assertEqual(net.status(c.root)[1], 0)
            with mock.patch.object(net, "command", side_effect=ValueError("claude is not there")):
                net.run_job(c.root, "brief", "Europe/Berlin", morning())
            said, code = net.status(c.root)
        self.assertIn("brief: failed: claude is not there", "\n".join(said))
        self.assertEqual(code, 1)

    def test_an_address_that_acts_for_whoever_holds_it_is_never_shared(self):
        tail = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0u1V"
        for url in ("https://prod-12.westeurope.logic." + "azure.com:443/workflows/0a1b2c/triggers/manual/paths/invoke?api-version=2016-10-01&sp=%2Ftriggers&sv=1.0&si" + "g=" + tail,
                    "https://hooks." + "slack.com/services/T0AAAAAAA/B0BBBBBBB/" + tail[:24], "https://discord." + "com/api/webhooks/123456789012345678/" + tail * 2):
            self.assertTrue(net.KEYS.search(url.encode()), url[:30])
        for fine in ("https://example.com/?sig=short", "see hooks.slack.com/services in the guide", "https://example.com/page?signature=yes"):
            self.assertIsNone(net.KEYS.search(fine.encode()), fine)

    def test_a_login_inside_a_web_address_is_never_shared(self):
        for bad in ("https://maya:" + "Winter-sun@files.example.com/a.csv", "Authorization: Basic " + "bWF5YTpXaW50ZXIx" * 2):
            self.assertTrue(net.KEYS.search(bad.encode()), bad[:12])
        for fine in ("https://user:" + "password@example.com", "https://example.com:8080/a@b", "https://<user>:" + "<pass>@example.com", "https://$USER:$PASS@example.com", "Authorization: Basic access"):
            self.assertIsNone(net.KEYS.search(fine.encode()), fine)

    def test_times_that_move_together_keep_their_order(self):
        old, new = ["09:00", "11:00", "15:00"], ["10:30", "12:30", "16:30"]
        ran = ["2027-01-04", 1, old]
        self.assertEqual([net._had(ran, ["2027-01-04", n, new]) for n in (1, 2, 3)], [True, False, False])

    def test_a_new_place_keeps_what_you_allowed(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            net.assign(a.root, "brief", None, True, "Europe/Berlin")
            net.assign(a.root, "brief", ["studio", "server-1"], False, "Europe/Berlin")
            self.assertTrue(net.local(a.root)["jobs"]["brief"]["commands"])
            net.unassign(a.root, "brief", None, "Europe/Berlin")
            net.assign(a.root, "brief", ["studio"], False, "Europe/Berlin")      # off is off: a new yes starts without it
            self.assertFalse(net.local(a.root)["jobs"]["brief"]["commands"])

    def test_a_failure_is_heard_while_its_computer_waits_for_a_yes(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(b, on=["server-1"])
        b.sync()
        a.sync()
        (a.root / "x_System/Scripts/tool.py").write_text("changed = 1\n")
        a.sync()
        self.assertIn("wait for your yes", "\n".join(b.sync()))
        (b.home / "bin/claude").write_text("#!/bin/sh\nexit 3\n")
        heard = []
        b.job(now=morning())
        with mock.patch.object(net, "_tell", lambda root, text: heard.append(text)):
            a.sync()
            a.sync()
        self.assertEqual(len([t for t in heard if "brief job failed on server-1" in t]), 1, heard)
        b.sync(accept=True)      # its Inbox goes along now
        with b.on():
            self.assertEqual(net.local(b.root).get("news"), [])

    def test_a_removed_computer_downloads_nothing_new(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            net.remove(a.root, "server-1")
        (a.root / "Atlas/later.md").write_text("only for those who are left\n")
        a.sync()
        with a.on():
            newest = net._git(a.root, "rev-parse", "HEAD").stdout.strip()
        self.assertIn("was removed", "\n".join(b.sync()))
        with b.on():
            self.assertNotEqual(net._git(b.root, "cat-file", "-e", newest).returncode, 0)
            self.assertNotIn("server-1", net.roster(b.root)["computers"])

    def test_a_new_address_waits_for_a_yes(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with a.on():
            net.change(a.root, "studio", None, "maya@studio.example")
            self.assertEqual(net.new_addresses(a.root), {})      # given here
        a.sync()
        self.assertIn("waits for your yes", "\n".join(b.sync()))
        with b.on():
            net.sync(b.root, "Europe/Berlin", accept=True)      # a yes without a look covers nothing
            self.assertEqual(net.new_addresses(b.root), {"studio": "maya@studio.example"})
        b.sync(accept=True)
        with b.on():
            self.assertEqual(net.new_addresses(b.root), {})

    def test_a_first_yes_needs_a_look(self):
        self.first()
        c = self.more("server-1")
        with c.on():
            net.first_look(c.root, ["x_System/Scripts/tool.py"])
            with self.assertRaisesRegex(ValueError, "not looked yet"):
                net.sync(c.root, "Europe/Berlin", accept=True)
            net.review(c.root)
            net.sync(c.root, "Europe/Berlin", accept=True)
            self.assertFalse((net._own_dir(c.root) / "joined").exists())

    def test_a_run_by_hand_is_stopped_at_its_limit(self):
        a = self.first()
        with a.on(), mock.patch.object(net, "_run", return_value=None) as run, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(net.run_now(a.root, "brief"), 1)
        self.assertEqual(run.call_args[0][3], net.LIMIT)
        self.assertIn("still going", out.getvalue())

    def test_a_skipped_time_has_its_own_wake(self):
        job, now = {"calendar": {"Hour": 1, "Minute": 30}}, dt.datetime(2027, 1, 5, tzinfo=dt.timezone.utc).timestamp()
        with mock.patch.dict(os.environ, {"TZ": "Europe/Dublin"}), mock.patch.object(net, "GRACE", 900):
            time.tzset()
            self.assertEqual(net.wake_times(job, "Europe/Dublin", now, 0), [{"Minute": 0}, {"Minute": 30}])
            self.assertEqual(net.wake_times(job, "Europe/Dublin", now, 1), [{"Minute": 15}, {"Minute": 45}])
            self.assertEqual(net.wake_times({"calendar": {"Hour": 9, "Minute": 30}}, "Europe/Dublin", now, 0), [{"Minute": 30}])

    def test_the_way_out_is_named_at_once(self):
        a = self.first()
        Path(self.url).rename(self.url + ".gone")
        with a.on(), self.assertRaisesRegex(ValueError, "remote remove origin"):
            net.remove(a.root, "studio")


class DeliveryProof(NetworkCase):
    def test_discord_requires_a_fresh_post_by_this_bot_here(self):
        ref = "run-abc"
        post = dict(id="123", channel_id="55555", author={"id":"bot"}, content="Report\n"+ref)
        for changes in ({}, {"author":{"id":"other"}}, {"channel_id":"99999"},
                        {"content":"Report\nrun-old"}, {"content":ref}, {"webhook_id":"x"}):
            with mock.patch.object(net, "_discord_read", side_effect=[dict(bot=True,id="bot"),[dict(post, **changes)]]):
                self.assertEqual(net._receipt("55555",ref), "" if changes else "123")
        with mock.patch.object(net, "_discord_read", side_effect=TimeoutError):
            self.assertEqual(net._receipt("55555",ref), "")

    def test_missing_delivery_does_not_repeat_a_completed_action(self):
        c = Computer(self.base, "laptop")
        with c.on():
            starter.init_brain(c.root, self.repo)
            schedule = c.root / net.JOBS / "brief.yaml"
            schedule.write_text(schedule.read_text() + 'delivery: "discord:55555"\n')
            net.assign(c.root, "brief", None, False, "Europe/Berlin")
            with mock.patch.object(net,"_receipt",side_effect=["","123"]) as checked:
                due = morning()
                self.assertEqual(c.job(now=due),1)
                self.assertFalse(net.local(c.root)["runs"]["brief"]["ok"])
                c.job(now=due+1)
                self.assertEqual(self.ran(), ["laptop"])
                self.assertEqual(c.job(now=morning(2)),0)
                self.assertEqual(net.local(c.root)["runs"]["brief"]["delivery_id"],"123")
                self.assertNotEqual(*[call.args[1] for call in checked.call_args_list])
            schedule.write_text(schedule.read_text() + 'delivery: "discord:55555"\n')
            with self.assertRaises(ValueError):
                net.load_job(c.root,"brief")


if __name__ == "__main__":
    unittest.main()
