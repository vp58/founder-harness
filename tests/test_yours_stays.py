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
        tool = "x_System/Skills/task-management/scripts/regen-index.py"
        self.assertIn("1 open", self.run_tool(tool))
        policy = self.mine("Efforts/Tasks/Active/Policy.md", "---\ntags: [handbook]\npriority: high\n---\nmine\n", self.brain)
        self.run_tool(tool)
        self.assertEqual(policy.read_text(), "---\ntags: [handbook]\npriority: high\n---\nmine\n")
        fresh = self.mine("Efforts/Tasks/Active/Call Ana.md", "---\ntask_status: active\n---\n", self.brain)
        for page in ("_Task Index.md", "_Task Index (made by task-management).md"):
            self.mine(f"Efforts/Tasks/{page}", "my own page\n", self.brain)
        before = photo(self.brain / "Efforts")
        self.assertIn("Nothing was written", self.run_tool(tool, code=1))
        self.assertEqual(before, photo(self.brain / "Efforts"))      # refused before any note was touched
        self.assertNotIn("task_id", fresh.read_text())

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
        for answer, left, extra in (("yes", True, ["--dry-run"]), ("n", True, []), ("yes", False, [])):
            ours, theirs = pty.openpty()
            run = subprocess.Popen([sys.executable, str(self.brain / "x_System/Scripts/disk_watchdog.py"), "--clean", *extra], stdin=theirs, stdout=subprocess.PIPE, text=True, env=self.env)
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

    def test_the_inventory_copies_your_files_only_when_asked(self):
        self.install(["system-maintenance"])
        self.mine(".claude/skills/pricing/SKILL.md"), self.mine(".claude/skills/pricing/private-notes.txt"), self.mine(".claude/skills/pricing/demo.sqlite")
        tool = "x_System/Scripts/machine-manifest.py"
        self.run_tool(tool, "--out", str(self.home / "list"))
        self.assertEqual([p for p in (self.home / "list").rglob("*") if p.name in ("private-notes.txt", "demo.sqlite")], [])
        self.assertIn('"files": 3', (self.home / "list/skills-manifest.json").read_text())
        self.mine(".claude/CLAUDE.md"), self.run_tool(tool, "--out", str(self.home / "list"))
        self.assertFalse((self.home / "list/claude/CLAUDE.md").exists())
        for args in (["--with-contents"], []):      # once copied, a later run keeps that copy and adds nothing to it
            self.run_tool(tool, *args, "--out", str(self.home / "all"))
            self.assertFalse((self.home / "all/home-only-skills/pricing/customers.txt").exists())
            self.mine(".claude/skills/pricing/customers.txt")
            self.assertTrue((self.home / "all/home-only-skills/pricing/private-notes.txt").is_file())
            self.assertTrue((self.home / "all/claude/CLAUDE.md").is_file())

    def load(self, rel: str):
        import importlib.util
        path = REPO / "system/x_System/Skills" / rel
        spec = importlib.util.spec_from_file_location("tool_" + path.stem, path)
        tool = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(path.parent), *sys.path]):
            spec.loader.exec_module(tool)
        return tool

    def test_a_film_render_touches_only_its_own_film(self):
        tool = self.load("marketing/channels/youtube/automation/yourco-daily/modules/videogen/studio-kit-v1/studio_videogen.py")
        film, other = self.mine("films/launch.mp4"), self.mine("films/launch.rendering.mp4")
        before = photo(self.home / "films")
        with mock.patch.object(tool, "sh", return_value=subprocess.CompletedProcess([], 1, "", "no")):
            self.assertIn("failed", tool.render(self.home, film, "x"))
        self.assertEqual(before, photo(self.home / "films"))

        def works(run, **_):
            Path(run[run.index("-o") + 1]).write_text("new film")
            return subprocess.CompletedProcess(run, 0, "", "")
        with mock.patch.object(tool, "sh", side_effect=works):
            self.assertIsNone(tool.render(self.home, film, "x"))
        self.assertEqual((film.read_text(), other.read_text()), ("new film", "mine, written by hand\n"))
        self.assertEqual(len(list((self.home / "films").iterdir())), 2)

    def test_the_phone_build_replaces_only_a_folder_with_its_mark(self):
        tool = REPO / "system/x_System/Skills/utilities/api/asc-api/scripts/feed_testflight_build.sh"
        self.mine("app/apps/mobile/metro.config.js"), self.mine("app/.git/info/exclude", "")
        run = lambda: subprocess.run(["/bin/bash", str(tool), "7"], env={**self.env, "FEED_REPO": str(self.home / "app"), "ASC_TEAM_ID": "T"}, capture_output=True, text=True)      # noqa: E731
        built = self.home / "app/apps/feed-prod-build"
        for _ in range(2):
            self.assertIn("set FEED_BRIDGE_URL", run().stderr)      # the copy is made, then it stops before any build
        self.assertTrue((built / "metro.config.js").is_file())
        built.rename(built.with_name("aside"))
        self.mine("app/.git/info/exclude", "")
        self.mine("app/apps/feed-prod-build/notes.md")
        before = photo(self.home / "app")
        self.assertIn("nothing was changed", run().stderr)
        self.assertEqual(before, photo(self.home / "app"))

    def test_only_the_approved_words_go_out(self):
        tool = self.load("personal/batch-content-publish/run.py")
        for rel in ("li.md", "x.md"):
            self.mine(rel, "---\ntitle: a\n---\nFirst draft\n")
        self.mine("sites/blog/src/content/posts/a.md", "First post")
        queue = self.mine("queue.json", json.dumps({"queue": [{"slot_id": "s1", "idea_id": "i", "idea_title": "a", "status": "approved", "scheduled_at": "2026-01-01T00:00:00Z",
                          "linkedin_working_doc": "li.md", "tweet_working_doc": "x.md", "al_post_file": "blog/src/content/posts/a.md"}]}))
        out, told, now = [], [], {"account": "a", "x": "a", "picture": "a"}
        for name, value in (("VAULT_ROOT", self.home), ("WEBSITES_ROOT", self.home / "sites"), ("QUEUE_FILE", queue), ("run_al_deploy", lambda s, dry_run=False: "https://a.example"),
                            ("run_blotato", lambda p, text, media_url="", dry_run=False: out.append(text) or "https://b.example"),
                            ("send_discord", lambda _c, m, mention_owner=False: told.append(m)), ("record_publication_receipts", lambda *_: []),
                            ("accounts", lambda: {"linkedin": now["account"], "twitter": now["x"]}), ("picture", lambda _url: now["picture"])):
            patch = mock.patch.object(tool, name, value)
            patch.start(), self.addCleanup(patch.stop)

        def go(*args):
            with mock.patch.object(sys, "argv", ["run.py", *args]), contextlib.redirect_stdout(io.StringIO()) as said:
                code = tool.main()
            now["mark"] = said.getvalue().partition("Mark: ")[2].partition("\n")[0]
            return code

        def yes():      # shown first, then approved by its mark
            go("--approve", "s1", "--dry-run")
            return go("--approve", "s1", "--expect", now["mark"])
        status = lambda: json.loads(queue.read_text())["queue"][0]["status"]      # noqa: E731
        was = queue.read_bytes()
        self.assertEqual(go("--dry-run"), 1)      # nobody ever said yes to these words
        self.assertEqual((queue.read_bytes(), out, told), (was, [], []))
        self.assertEqual((go("--approve", "s1", "--dry-run"), queue.read_bytes()), (0, was))
        self.assertIn("X (a)", tool.shown(tool.content_of(json.loads(was)["queue"][0])))      # the account is named
        self.assertEqual((go("--approve", "s1"), queue.read_bytes()), (1, was))      # never without the mark of what was shown
        self.assertEqual((yes(), status()), (0, "approved"))
        (self.home / "li.md").write_text("---\ntitle: a\n---\nRevised draft\n")
        self.assertEqual((go(), status(), out), (1, "pending_review", []))
        self.assertIn("not exactly what you said yes to", told[0])
        go("--approve", "s1", "--dry-run")
        now["picture"] = "other"      # shown, then another picture
        self.assertEqual((go("--approve", "s1", "--expect", now["mark"]), status()), (1, "pending_review"))
        now["picture"] = "a"
        self.assertEqual(yes(), 0)
        slots = json.loads(queue.read_text())["queue"]
        queue.write_text(json.dumps({"queue": [*slots, {**slots[0], "slot_id": "s2", "status": "pending_review", "scheduled_at": "2099-01-01T00:00:00Z"}, {**slots[0], "slot_id": "s3", "status": "pending_review", "scheduled_at": None}]}))
        self.assertEqual(go("--approve", "s3"), 1)      # without a time it would never go out

        def busy(_slot, dry_run=False):      # while the blog goes out, a draft is saved again and tomorrow's post is approved
            (self.home / "li.md").write_text("---\ntitle: a\n---\nNobody approved this\n")
            tool.change_slot("s2", {"status": "approved"})
            return "https://a.example"
        with mock.patch.object(tool, "run_al_deploy", busy):
            self.assertEqual((go(), status()), (0, "published"))
        self.assertEqual(out, ["Revised draft", "First draft"])
        self.assertEqual(json.loads(queue.read_text())["queue"][1]["status"], "approved")

        # skipped, or taken by a second start, while an earlier post goes out: it stays here
        what = tool.fingerprint(tool.content_of(slots[0]))
        for change in ({"status": "skipped"}, {"status": "publishing"}, {"scheduled_at": "2099-01-01T00:00:00Z"}):
            out.clear()
            queue.write_text(json.dumps({"queue": [{**slots[0], "slot_id": s, "status": "approved", "approved_content": what} for s in ("s1", "s2")]}))
            with mock.patch.object(tool, "run_al_deploy", lambda _s, dry_run=False, change=change: tool.change_slot("s2", change) and "https://a.example"):
                go()
            self.assertEqual(len(out), 2, change)      # LinkedIn and X, once
        # another picture at the same address, or another account: before the run it waits, during the run the rest stays here
        ready = {"queue": [{**slots[0], "status": "approved", "approved_content": what}]}
        for part, sent, missing in (("picture", 1, ["twitter"]), ("account", 1, ["linkedin"]), ("x", 1, ["twitter"])):
            for during in (False, True):
                now.update(account="a", x="a", picture="a"), out.clear(), queue.write_text(json.dumps(ready))
                if not during:
                    now[part] = "other"
                with mock.patch.object(tool, "run_al_deploy", lambda _s, dry_run=False, part=part: now.update({part: "other"}) or "https://a.example"):
                    go()
                self.assertEqual((len(out), status()), (sent, "partial_publish") if during else (0, "pending_review"), (part, during))
                if during:      # a new yes sends only the missing one, and nothing sends it twice
                    go("--force")
                    self.assertEqual((len(out), json.loads(queue.read_text())["queue"][0]["not_sent"]), (1, missing))
                    deployed = mock.Mock(side_effect=AssertionError("the article is out already"))
                    with mock.patch.object(tool, "run_al_deploy", deployed):
                        self.assertEqual((yes(), go(), go("--force"), status(), len(out)), (0, 0, 0, "published", 2))
                    self.assertEqual(sorted(k for k, v in json.loads(queue.read_text())["queue"][0]["published_urls"].items() if v), ["linkedin", "owner-blog", "twitter"])
                    self.assertEqual(yes(), 1)
        now.update(account="a", x="a", picture="a")
        # the owner was told to post by hand, then the run wakes up
        out.clear(), queue.write_text(json.dumps(ready))
        with mock.patch.object(tool, "run_al_deploy", lambda _s, dry_run=False: tool.change_slot("s1", {"notes": "cut off"}) and "https://a.example"):
            go()
        self.assertEqual((out, json.loads(queue.read_text())["queue"][0]["notes"], yes()), ([], "cut off", 1))      # the owner may have posted it by hand
        # the last look at the picture fails: X was not sent, and the notice says so
        out.clear(), told.clear(), queue.write_text(json.dumps(ready))
        looks = iter(("a", None))

        def fails(_url):
            if (seen := next(looks)) is None:
                raise TimeoutError("no answer")
            return seen
        with mock.patch.object(tool, "picture", fails):
            go()
        self.assertEqual((len(out), status()), (1, "partial_publish"))
        self.assertIn("Twitter: not sent", told[0]), self.assertNotIn("may be there already", told[0])
        # LinkedIn gave no answer and X was stopped: X alone goes out, its finished neighbour can be gone, and nobody hears "published"
        now["x"] = "a"
        out.clear(), told.clear(), queue.write_text(json.dumps(ready))

        def silent(p, text, media_url="", dry_run=False):
            now["x"] = "other"
            raise RuntimeError("no answer yet")
        with mock.patch.object(tool, "run_blotato", silent):
            go()
        self.assertEqual(json.loads(queue.read_text())["queue"][0]["not_sent"], ["twitter"])
        (self.home / "li.md").rename(self.home / "archived.md")
        self.assertEqual((yes(), go(), out), (0, 1, ["First draft"]))
        (self.home / "archived.md").rename(self.home / "li.md")
        slot = json.loads(queue.read_text())["queue"][0]
        self.assertEqual((slot["status"], slot["not_sent"], yes()), ("partial_publish", [], 1))
        self.assertIn("LinkedIn: no link has come back", slot["notes"]), self.assertIn("proves nothing", told[-1])
        now["x"] = "a"
        # it wakes up after the advice to post by hand, and its last look fails too: it offers nothing
        out.clear(), told.clear(), queue.write_text(json.dumps(ready))
        looks = iter(("a", None))
        with mock.patch.object(tool, "picture", fails), mock.patch.object(tool, "run_blotato", lambda *_a, **_k: tool.change_slot("s1", {"notes": "cut off"}) and "https://b.example"):
            go()
        slot = json.loads(queue.read_text())["queue"][0]
        self.assertEqual((slot["status"], slot["notes"], yes()), ("publishing", "cut off", 1))
        self.assertNotIn("Safe to send", told[-1])
        # a run that could not read the picture leaves a post alone that another run sent meanwhile
        out.clear(), told.clear(), queue.write_text(json.dumps(ready))

        def overtaken(_url):
            with mock.patch.object(tool, "picture", lambda _u: "a"):
                go()
            raise TimeoutError("no answer")
        with mock.patch.object(tool, "picture", overtaken):
            go()
        self.assertEqual((len(out), status(), len([t for t in told if "was not published" in t])), (2, "published", 0))
        # a second yes that is still reading while the post goes out does not open it again
        out.clear(), queue.write_text(json.dumps(ready))

        def reading(_url):
            if not out:
                with mock.patch.object(tool, "picture", lambda _u: "a"):
                    go()
            return "a"
        go("--approve", "s1", "--dry-run")
        with mock.patch.object(tool, "picture", reading):
            self.assertEqual(go("--approve", "s1", "--expect", now["mark"]), 1)
        go()
        self.assertEqual((len(out), status()), (2, "published"))
        # no answer from the service: it may be there already, so it is not sent again
        out.clear()
        queue.write_text(json.dumps({"queue": [{**slots[0], "status": "approved", "approved_content": what}]}))

        def slow(p, text, media_url="", dry_run=False):
            out.append(text)
            raise RuntimeError("no answer yet")
        with mock.patch.object(tool, "run_blotato", slow):
            go(), go()
        self.assertEqual((len(out), status(), yes()), (2, "partial_publish", 1))
        # an answer without a link confirms nothing
        out.clear(), told.clear(), queue.write_text(json.dumps(ready))
        with mock.patch.object(tool, "run_blotato", lambda p, text, media_url="", dry_run=False: "Published" if p == "linkedin" else "https://b.example"):
            go()
        self.assertEqual((status(), yes(), told[-1].count("LinkedIn: no link")), ("partial_publish", 1, 1))
        # cut off halfway: told once, never sent again
        out.clear(), told.clear()
        queue.write_text(json.dumps({"queue": [{**slots[0], "status": "publishing", "notes": "Going out since 2026-01-01T00:00:00Z"}]}))
        self.assertEqual((go(), go(), out, len(told)), (0, 0, [], 1))
        queue.write_text(json.dumps({"queue": [{**slots[0], "status": "pending_review", "scheduled_at": "2026-01-01T09:00:00"}]}))
        self.assertEqual(yes(), 1)      # no time zone

    def test_a_post_stopped_by_our_own_check_was_not_sent(self):
        tool = self.load("personal/batch-content-publish/run.py")
        for code, said, sent in ((1, "", False), (1, "Posting to twitter...\nSubmitted: n1\n" + "Status: wait\n" * 99, True), (-9, "", True), (1, "Posting to twitter...", True)):
            with mock.patch.object(tool.subprocess, "run", lambda *_a, code=code, said=said, **_k: subprocess.CompletedProcess([], code, said, "no")):
                with self.assertRaises(RuntimeError if sent else tool.Held) as stopped:
                    tool.run_blotato("twitter", "words")
            self.assertEqual("n1" in str(stopped.exception), "n1" in said)

    def test_a_page_is_not_a_picture(self):
        tool = self.load("personal/batch-content-publish/run.py")
        for data, good in ((b"\x89PNG\r\n", True), (b"\xff\xd8\xff\xe0", True), (b"RIFF\0\0\0\0WEBP", True), (b"<html>a share page</html>", False)):
            with mock.patch.object(tool.urllib.request, "urlopen", lambda *_a, data=data, **_k: io.BytesIO(data)):
                if good:
                    self.assertEqual(len(tool.picture("https://a.example/a")), 64)
                else:
                    self.assertRaises(ValueError, tool.picture, "https://a.example/a")

    def test_a_queue_with_an_empty_path_is_not_ready(self):
        tool = self.load("personal/content-queue/scripts/validate_queue.py")
        slot = {k: "x" for k in tool.REQUIRED_FOR_APPROVAL} | {"status": "approved", "scheduled_at": "2026-01-01T00:00:00Z", "learning_applied": ["a"]}
        self.assertEqual(tool.validate({"queue": [slot]}), [])
        self.assertIn("tweet_working_doc", tool.validate({"queue": [{**slot, "tweet_working_doc": None}]})[0])

    def test_masking_leaves_the_notes_your_agent_keeps(self):
        text = (REPO / "system/x_System/Scripts/secret_output_guard.py").read_text()
        self.assertIn("if s != 'memory'", text)
        self.assertNotIn("'.md'", text)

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
        (venv / ".gitignore").write_text("*\n")      # another tool may write this line too
        self.assertTrue(starter._strange_venv(self.brain))
        (self.brain / starter.LOCAL).write_text(json.dumps({"env": {"PATH": f"{venv / 'bin'}:/usr/bin"}}))      # as versions before 0.5.1 left it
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
