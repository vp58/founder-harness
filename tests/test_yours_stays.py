"""Nothing here may delete, move or change a file the owner already had, also when it has the name of one of ours.

Each test fills a throwaway home with an owner's own files, runs the real tools, and compares every file before and after."""
import contextlib, hashlib, io, json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from founder_harness import models, network, starter  # noqa: E402

OLD = time.time() - 90 * 86400
VIDEO = "x_System/Skills/marketing/create/video/_contracts/scripts/preflight_check.py"


def photo(top: Path, skip=()) -> dict[str, str]:
    """Every file under top with its content and age."""
    out = {}
    for p in sorted(top.rglob("*")):
        rel = p.relative_to(top).as_posix()
        if not any(rel == s or rel.startswith(s + "/") for s in skip):
            out[rel] = "link " + os.readlink(p) if p.is_symlink() else "folder" if p.is_dir() else f"{hashlib.sha256(p.read_bytes()).hexdigest()} {p.stat().st_mtime_ns}"
    return out


class YoursStays(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.brain = self.home / "company"
        self.env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "HARNESS_HOME": str(self.brain), "TMPDIR": tmp.name, "PYTHONDONTWRITEBYTECODE": "1"}

    def mine(self, rel: str, text: str = "mine, written by hand\n", top: Path | None = None) -> Path:
        p = (top or self.home) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        os.utime(p, (OLD, OLD))
        return p

    def install(self, packs=()):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return starter.init_brain(self.brain, REPO, owner={"packs": list(packs)} if packs else None)

    def run_tool(self, rel: str, *args: str, code: int | None = 0, stdin: str | None = None) -> str:
        path = self.brain / rel
        done = subprocess.run([*(["/bin/bash"] if rel.endswith(".sh") else [sys.executable]), str(path), *args], cwd=self.brain, env=self.env, capture_output=True, text=True, timeout=300, input=stdin or "")
        if code is not None:
            self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def assertSame(self, before, after, but=()):
        lost = {k: v for k, v in before.items() if after.get(k) != v and k not in but and v != "folder" or k not in after}
        self.assertEqual(lost, {})

    def test_a_folder_full_of_files_with_our_names(self):
        """Every single file of the release already exists, and none of them is ours."""
        spec = starter._packs()
        names = [p.relative_to(REPO / "system").as_posix() for p in (REPO / "system").rglob("*") if p.is_file()]
        for rel in names:
            self.mine(rel, f"mine: {rel}\nMail you@company.example, YourCompany\n", self.brain)
        self.mine(".venv/bin/activate", top=self.brain)
        self.mine(".venv/.gitignore", "my own rules\n", self.brain)
        self.mine("Efforts/Big client/notes.md", "you@company.example\n", self.brain)
        before = photo(self.brain)
        settings = "x_System/Assistant/owner.yaml"      # ours to write: it holds the answers you give
        self.install()
        self.assertSame(before, photo(self.brain), {settings})
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            starter.init_brain(self.brain, REPO, update=True, owner={"packs": sorted(spec["packs"]) if spec else []})
            starter.run_fill(self.brain, "work-email", "ana@acme.example")
            starter.init_brain(self.brain, REPO, update=True, owner={"packs": []})
            with self.assertRaisesRegex(ValueError, "folder of your own"):
                starter.run_setup(self.brain)
        self.assertSame(before, photo(self.brain), {settings})

    def test_the_task_index_leaves_your_page_alone(self):
        self.install()
        tool, page = "x_System/Skills/task-management/scripts/regen-index.py", self.brain / "Efforts/Tasks/_Task Index.md"
        spare = page.with_name("_Task Index (made by task-management).md")
        self.run_tool(tool)      # the page init wrote is ours, so it is refreshed in place
        self.assertIn("No open tasks yet.", page.read_text())
        self.assertFalse(spare.exists())
        self.run_tool(tool)
        self.assertEqual(sorted(p.name for p in page.parent.glob("*.md")), ["_Task Index.md"])
        page.write_text(page.read_text() + "\nmy own line\n")      # yours in ours: kept in a copy
        self.run_tool(tool)
        self.assertIn("my own line", page.with_name("_Task Index (your copy 1).md").read_text())
        page.write_text("# Task Index\n\nmy own list\n")      # yours: never touched
        said = self.run_tool(tool)
        self.assertEqual(page.read_text(), "# Task Index\n\nmy own list\n")
        self.assertIn("is your own page", said)
        self.assertIn("No open tasks yet.", spare.read_text())
        spare.write_text("mine too\n")
        self.run_tool(tool, code=1)
        self.assertEqual((page.read_text(), spare.read_text()), ("# Task Index\n\nmy own list\n", "mine too\n"))

    def test_an_index_with_rows_from_an_older_version_is_copied_first(self):
        """A row changed by hand looks like one of ours, and older pages carry no seal."""
        self.install()
        tool, page = "x_System/Skills/task-management/scripts/regen-index.py", self.brain / "Efforts/Tasks/_Task Index.md"
        old = "# Task Index\n\nMade by `x_System/Skills/task-management/scripts/regen-index.py` on 2026-12-25. Change the task notes, not this page.\n\n## Overdue\n\n- [[Pay the printer]] | Call Ana first\n"
        page.write_text(old)
        self.run_tool(tool)
        self.assertEqual(page.with_name("_Task Index (your copy 1).md").read_text(), old)
        self.run_tool(tool)
        self.assertEqual(len(list(page.parent.glob("*.md"))), 2)

    def test_a_handbook_beside_the_tasks_is_not_a_task(self):
        self.install()
        note = self.mine("Efforts/Tasks/Active/README.md", "---\ntags: [handbook]\n---\nmine\n", self.brain)
        self.run_tool("x_System/Skills/task-management/scripts/regen-index.py")
        self.assertEqual(note.read_text(), "---\ntags: [handbook]\n---\nmine\n")
        note.write_text("---\ntask_status: active\n---\nwrite the readme\n")      # a real task may have that name
        self.assertIn("1 open", self.run_tool("x_System/Skills/task-management/scripts/regen-index.py"))

    def test_log_rotation_leaves_your_files(self):
        self.install(["system-maintenance"])
        logs = self.brain / "x_System/Assistant/logs"
        for name in ("client.log", "client.log.1", "client.log.1.gz", "client.log.2.gz", "rotate-logs.log.old", "cx-chat-headless/interview.txt"):
            self.mine(name, "x" * 3000, logs)
        out = self.home / ".local/state/harness/agent-browser/screens"
        self.mine("old/page-one.yml", top=out), self.mine("old/page-2026-01-01T00-00-00.yml", top=out), (out / "empty").mkdir()
        self.mine("disk-watchdog.log", "y" * 3000, logs)
        before = photo(logs)
        self.env["MAX_BYTES"] = "1000"
        self.run_tool("x_System/Assistant/scripts/rotate-logs.sh")
        self.assertSame(before, photo(logs), {"disk-watchdog.log"})
        self.assertTrue((logs / "disk-watchdog.log.1.gz").is_file())      # our own job's log is packed, not lost
        self.assertEqual(sorted(p.name for p in out.rglob("*")), ["empty", "old", "page-one.yml"])

    def test_compile_does_not_replace_your_instructions(self):
        self.mine("project/CLAUDE.md", "# My rules\n")
        run = lambda out: subprocess.run([sys.executable, "-m", "founder_harness", "compile", "--out", str(self.home / out)], cwd=REPO, env=self.env, capture_output=True, text=True)      # noqa: E731
        self.assertNotEqual(run("project").returncode, 0)
        self.assertEqual(photo(self.home / "project").keys(), {"CLAUDE.md"})
        self.assertEqual((self.home / "project/CLAUDE.md").read_text(), "# My rules\n")
        self.assertEqual([run("built").returncode, run("built").returncode], [0, 0])
        rules = self.mine("other/rules/index.json", '{"mine": 1}')
        self.assertNotEqual(run("other").returncode, 0)
        self.assertEqual(rules.read_text(), '{"mine": 1}')
        built = self.home / "built/rules/index.json"
        d = json.loads(built.read_text())
        next(iter(d.values()))["title"] = "Ask Bea"
        built.write_text(json.dumps(d))
        self.assertEqual(run("built").returncode, 0)
        self.assertIn("Ask Bea", built.with_name("index.json.before-1").read_text())
        built.write_text('{"mine": 1}')      # also beside our own pages
        self.assertNotEqual(run("built").returncode, 0)
        self.assertEqual(built.read_text(), '{"mine": 1}')

    def test_fill_does_not_change_your_settings(self):
        mine = self.mine(".claude/settings.json", '{"env": {"PRODUCT": "YourProduct"}}', self.brain)
        self.install()
        with contextlib.redirect_stdout(io.StringIO()):
            starter.init_brain(self.brain, REPO, update=True)
            starter.run_fill(self.brain, "product", "Rain")
        self.assertEqual(mine.read_text(), '{"env": {"PRODUCT": "YourProduct"}}')

    def test_the_wiki_index_leaves_your_page_alone(self):
        self.install(["skill-lab"] if not (REPO / "system/x_System/Skills/second-brain/llm-wiki").is_dir() else [])
        tool = self.brain / "x_System/Skills/second-brain/llm-wiki/scripts/build_wiki_index.py"
        if not tool.is_file():
            tool.parent.mkdir(parents=True, exist_ok=True)
            tool.write_bytes((REPO / "system/x_System/Skills/second-brain/llm-wiki/scripts/build_wiki_index.py").read_bytes())
        page = self.mine("Atlas/Wiki/index.md", "# Wiki\n\nmy own table of contents\n", self.brain)
        self.run_tool(tool.relative_to(self.brain).as_posix())
        self.assertEqual(page.read_text(), "# Wiki\n\nmy own table of contents\n")
        self.assertTrue((page.parent / "index (made by llm-wiki).md").is_file())
        page.unlink()
        self.run_tool(tool.relative_to(self.brain).as_posix())
        page.write_text(page.read_text() + "| [[Ada]] | 2026-12-26 | open | Call before paying |\n")
        self.run_tool(tool.relative_to(self.brain).as_posix())
        self.assertIn("Ada", (page.parent / "index (your copy 1).md").read_text())

    def test_disk_cleanup_deletes_nothing_of_yours(self):
        self.install(["system-maintenance", "video"])
        for rel in ("VideoWork/scratch/indie-client/original.mov", "VideoWork/scratch/loose.mov", "VideoWork/masters/film/final.mp4", ".codex/sessions/2026/chat.jsonl",
                    ".cache/python-pycache/x.pyc", "Library/Caches/CloudKit/com.apple.bird/a/MMCS/ClonedFiles/copy", ".cache/uv/x"):
            self.mine(rel)
        self.mine("VideoWork/scratch/copied/.made-by-harness", f"made by video_work_path.py: {self.home}/VideoWork/scratch/another\n")
        made = Path(self.run_tool("x_System/Scripts/video_work_path.py", "scratch", "our job").strip())
        self.mine("frame.png", top=made)
        for p in (made / ".made-by-harness", made):
            os.utime(p, (OLD, OLD))
        self.assertEqual(self.run_tool("x_System/Scripts/video_work_path.py", "scratch", "indie-client").strip(), str(self.home / "VideoWork/scratch/indie-client"))
        self.assertFalse((self.home / "VideoWork/scratch/indie-client/.made-by-harness").exists())      # it was yours before
        os.utime(self.home / "VideoWork/scratch/indie-client", (OLD, OLD))
        before = photo(self.home, skip=("company", ".local"))
        tool = "x_System/Scripts/disk_watchdog.py"
        # a full disk and the options of an older schedule: still nothing goes
        said = self.run_tool(tool, "--no-alert", "--threshold", "0", "--codex-session-days", "1", "--clone-min-age-minutes", "1")
        self.assertIn("our-job", said)
        self.assertNotIn("indie-client", said)
        self.assertIn("Nothing was deleted", self.run_tool(tool, "--clean", code=1))      # nobody there to say yes
        self.assertEqual(before, photo(self.home, skip=("company", ".local")))

    def test_cleaning_asks_and_takes_only_what_it_listed(self):
        import pty
        self.install(["system-maintenance", "video"])
        self.mine("VideoWork/scratch/indie-client/original.mov")
        made = Path(self.run_tool("x_System/Scripts/video_work_path.py", "scratch", "ours").strip())
        for p in (made / ".made-by-harness", made):
            os.utime(p, (OLD, OLD))
        for answer, left in (("n", True), ("yes", False)):
            ours, theirs = pty.openpty()
            run = subprocess.Popen([sys.executable, str(self.brain / "x_System/Scripts/disk_watchdog.py"), "--clean"], stdin=theirs, stdout=subprocess.PIPE, text=True, env=self.env)
            os.write(ours, (answer + "\n").encode())
            said = run.communicate(timeout=60)[0]
            os.close(ours), os.close(theirs)
            self.assertIn(str(made), said)
            self.assertNotIn("indie-client", said)
            self.assertEqual(made.exists(), left)
        self.assertTrue((self.home / "VideoWork/scratch/indie-client/original.mov").is_file())

    def test_old_session_branches_with_work_are_never_deleted(self):
        self.install(["system-maintenance"])
        repo = self.home / "repo"
        repo.mkdir()
        old = {**self.env, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00"}
        git = lambda *a: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "-C", str(repo), *a], check=True, capture_output=True, text=True, env=old).stdout
        git("init", "-q", "-b", "main"), git("commit", "-q", "--allow-empty", "-m", "a"), git("branch", "claude/merged")
        git("checkout", "-q", "-b", "claude/proposal"), git("commit", "-q", "--allow-empty", "-m", "only here"), git("checkout", "-q", "main")
        for args in ((str(repo),), ("--clean", str(repo))):
            said = self.run_tool("x_System/Assistant/scripts/auto-prune-sessions.sh", *args, code=None)
            self.assertIn("keeps its own work: claude/proposal", said)
        self.assertEqual(git("branch", "--format=%(refname:short)").split(), ["claude/merged", "claude/proposal", "main"])

    def test_the_inventory_never_replaces_your_folder(self):
        self.install(["system-maintenance"])
        for d in ("reports", "reports.old", "reports.building"):
            self.mine(f"{d}/notes.md")
        self.mine("made/README.md", "# Machine manifest: mine\n")
        before = photo(self.home, skip=("company",))
        for d in ("reports", "made"):
            self.assertIn("Nothing was changed", self.run_tool("x_System/Scripts/machine-manifest.py", "--out", str(self.home / d), code=1))
        self.assertEqual(before, photo(self.home, skip=("company",)))
        for _ in range(2):
            self.run_tool("x_System/Scripts/machine-manifest.py", "--out", str(self.home / "new"))
        self.assertTrue((self.home / "new/README.md").is_file())
        note = self.mine("new/claude/restore.md")      # yours, deep inside a result of ours
        self.run_tool("x_System/Scripts/machine-manifest.py", "--out", str(self.home / "new"), code=1)
        self.assertTrue(note.is_file())
        self.assertSame(before, photo(self.home, skip=("company",)))

    def test_the_memory_check_stops_no_program(self):
        text = (REPO / "system/x_System/Assistant/scripts/memory-watchdog.py").read_text()
        for word in ("os.kill", "SIGTERM", "SIGKILL", "pkill", "import signal"):
            self.assertNotIn(word, text)

    def test_masking_keys_stays_out_of_your_other_projects(self):
        text = (REPO / "system/x_System/Assistant/scripts/rotate-logs.sh").read_text()
        self.assertNotIn('"$HOME"/.claude*/projects "$LOG_DIR', text)
        self.assertNotIn(".codex/sessions", text)

    def test_frame_cleanup_leaves_your_folders(self):
        work = self.home / "work"
        self.mine("work/st1/frame_0001.png"), self.mine("work/st2/logo.png"), self.mine("work/st3/frame_0001.png"), self.mine("work/st3/notes.md")
        before = photo(work)
        done = subprocess.run([sys.executable, str(REPO / "system" / VIDEO), "--clean-scratch", str(work)], capture_output=True, text=True, env=self.env, input="", timeout=60)
        self.assertEqual(json.loads(done.stdout)["listed"], [str(work / "st1")], done.stderr)
        self.assertEqual(before, photo(work))

    def test_rebuilding_the_rules_keeps_lines_you_added(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("needs PyYAML")
        self.install()
        page, tool = self.brain / "CLAUDE.md", "x_System/Assistant/bootstrap/build.py"
        self.run_tool(tool)
        page.write_text(page.read_text() + "\nAlways greet Ana first.\n")
        mine = page.read_text()
        self.assertIn("was not changed", self.run_tool(tool, code=1))
        self.assertEqual(page.read_text(), mine)
        for _ in range(2):      # it knows what it made
            self.run_tool("x_System/Assistant/bootstrap/build_skills.py")
        rules = self.brain / "x_System/Assistant/bootstrap/generated/rules/index.json"
        built = rules.read_text()
        rules.write_text('{"contract": "mine"}')
        self.run_tool(tool, code=1)
        self.assertEqual(rules.read_text(), '{"contract": "mine"}')
        rules.write_text(built.replace('"modules": {', '"modules": {\n "mine": {"note": "Ask Bea"},', 1))
        self.run_tool(tool, code=1)      # 1: CLAUDE.md has the owner's line
        self.assertIn("Ask Bea", rules.with_name("index.json.before-1").read_text())
        self.assertEqual(rules.read_text(), built)
        draft = self.mine("x_System/Assistant/bootstrap/generated/codex/draft.md", "[[Client]] draft\n", self.brain)
        self.run_tool(tool, code=1)
        self.assertTrue(draft.is_file())
        lists = self.brain / "x_System/Skills/RESOLVER.md"
        thin = self.brain / "x_System/Skills/_index.md"
        kept = thin.read_text()
        thin.write_text("# Skills index\n\nMy hand-picked skills\n")
        self.run_tool("x_System/Assistant/bootstrap/build_skills.py", code=1)
        thin.write_text(kept)
        copies = lambda: [p.read_text() for p in thin.parent.glob("_index (your copy *")]      # noqa: E731
        for n in (1, 2):      # lines added to our own page stay in a copy, each time
            thin.write_text(thin.read_text() + f"\nAsk Ana {n}\n")
            self.run_tool("x_System/Assistant/bootstrap/build_skills.py")
            self.assertTrue(any(f"Ask Ana {n}" in c for c in copies()))
        had = len(copies())
        self.run_tool("x_System/Assistant/bootstrap/build_skills.py")
        self.assertEqual(len(copies()), had)
        lists.write_text("my own notes\n")
        self.run_tool("x_System/Assistant/bootstrap/build_skills.py", code=1)
        self.assertEqual(lists.read_text(), "my own notes\n")

    def test_setup_knows_its_own_python_folder(self):
        self.install()
        venv = self.brain / ".venv"
        self.assertFalse(starter._strange_venv(self.brain))
        self.mine(".venv/bin/python3", top=self.brain)
        self.mine(".venv/pyvenv.cfg", top=self.brain)
        self.assertTrue(starter._strange_venv(self.brain))
        (venv / ".gitignore").write_text("*\n")      # as versions before 0.5.1 left it
        self.assertFalse(starter._strange_venv(self.brain))
        (venv / ".gitignore").unlink()
        (venv / starter.VENV_MARK).write_text("x")
        self.assertFalse(starter._strange_venv(self.brain))

    def test_your_own_settings_are_named_as_not_protected(self):
        self.mine(".claude/settings.json", '{"env": {"LANG": "en_US.UTF-8"}}', self.brain)
        self.mine(".codex/hooks.json", '{"hooks": {}}', self.brain)
        self.install()
        for name, file in (("claude", ".claude/settings.json"), ("codex", ".codex/hooks.json")):
            why = models.unprotected(self.brain, name)
            self.assertTrue(why.startswith("NOT PROTECTED"), why)
            self.assertIn("sending messages, payments", why)
            self.assertIn(f"merge-pending/{file}", why)
            tool = self.home / "bin" / name
            self.mine(f"bin/{name}", "#!/bin/sh\necho --trust --dangerously-bypass-hook-trust\n")
            tool.chmod(0o755)
            mine = {"ai_bin": {name: str(tool)}}
            (self.brain / "x_System/Assistant/owner.yaml").write_text(f"ai: {name}\n")
            for commands in (True, False):
                with self.assertRaisesRegex(ValueError, "NOT PROTECTED"):
                    models.job_command(self.brain, mine, "hello", commands, "")
            self.assertEqual(json.loads((self.brain / file).read_text()), {"env": {"LANG": "en_US.UTF-8"}} if name == "claude" else {"hooks": {}})
            ours = (self.brain / models.PENDING / file).read_text()
            d = json.loads(ours)
            for g in d["hooks"]["PreToolUse"]:
                g["matcher"] = "Read"      # there by name, and never asked about a command
            (self.brain / file).write_text(json.dumps(d))
            self.assertIn("sending messages, payments", models.unprotected(self.brain, name))
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                starter.run_init(self.brain, update=True)
            self.assertIn("NOT PROTECTED", out.getvalue())
            (self.brain / file).write_text(ours)      # merged
            self.assertEqual(models.unprotected(self.brain, name), "")
        d = json.loads((self.brain / ".claude/settings.json").read_text())
        (self.brain / ".claude/settings.json").write_text(json.dumps({**d, "disableAllHooks": True}))      # every check is there, and none of them runs
        self.assertIn("NOT PROTECTED", models.unprotected(self.brain, "claude"))
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.home / ".codex")}):
            self.mine(".codex/config.toml", f'[projects."{self.brain}"]\ntrust_level = "untrusted"\n')
            self.assertIn("NOT PROTECTED", models.unprotected(self.brain, "codex"))

    def test_your_git_hook_is_not_replaced(self):
        self.install(["system-maintenance"])
        subprocess.run(["git", "init", "-q", str(self.brain)], check=True, env=self.env)
        hook = self.mine(".git/hooks/pre-commit", "#!/bin/sh\nmy-linter\n", self.brain)
        self.run_tool("x_System/Assistant/scripts/install-guard-hook.sh", code=1)
        self.assertEqual(hook.read_text(), "#!/bin/sh\nmy-linter\n")
        hook.unlink()
        self.run_tool("x_System/Assistant/scripts/install-guard-hook.sh")
        hook.write_text(hook.read_text() + "my-linter\n")
        self.run_tool("x_System/Assistant/scripts/install-guard-hook.sh")
        self.assertIn("my-linter", hook.with_name("pre-commit.before-1").read_text())

    def test_sync_keeps_a_private_file_where_a_folder_arrives(self):
        there, here = self.home / "there", self.home / "here"
        git = lambda at, *a: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "-C", str(at), *a], check=True, capture_output=True, text=True, env=self.env)      # noqa: E731
        there.mkdir()
        git(there, "init", "-q", "-b", "main"), git(there, "commit", "-q", "--allow-empty", "-m", "a")
        subprocess.run(["git", "clone", "-q", str(there), str(here)], check=True, env=self.env)
        self.mine("Inbox/Reports/Today.md", top=there), self.mine("Inbox/Plan", top=there)
        git(there, "add", "-A"), git(there, "commit", "-q", "-m", "b"), git(here, "fetch", "-q")
        self.mine("Inbox/Reports", "local list\n", here), self.mine("Inbox/Plan/private.md", top=here)
        (here / ".git/info/exclude").write_text("Inbox\n")
        self.assertEqual(network._only_here(here, "origin/main"), ["Inbox/Plan/private.md", "Inbox/Reports"])

    def test_a_note_beside_the_drafts_of_a_clash_stays(self):
        repo = self.home / "clash"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b.example", "-C", str(repo), *a], check=True, capture_output=True, text=True, env=self.env)      # noqa: E731
        git("init", "-q", "-b", "main"), git("config", "user.name", "a"), git("config", "user.email", "a@b.example"), self.mine("Inbox/Plan.md", top=repo), git("add", "-A"), git("commit", "-q", "-m", "a")
        spot = repo / ".harness/clash/abc"
        self.mine("Inbox/Plan.md", "both\n", spot), self.mine("Inbox/Plan.md.other-computer", top=spot)
        note = self.mine("Inbox/rationale.md", top=spot)
        (repo / ".git/MERGE_MSG").write_text("both\n")
        with contextlib.redirect_stdout(io.StringIO()):
            network._settle_clash(repo, spot, ["Inbox/Plan.md"])
        self.assertEqual((repo / "Inbox/Plan.md").read_text(), "both\n")
        self.assertEqual([p.name for p in spot.rglob("*") if p.is_file()], ["rationale.md"])
        self.assertTrue(note.is_file())

    def test_a_new_folder_is_protected(self):
        self.install()
        self.assertEqual([models.unprotected(self.brain, n) for n in models.APPS], ["", "", ""])


if __name__ == "__main__":
    unittest.main()
