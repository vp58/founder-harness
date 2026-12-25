"""The owner may sit at another computer than the one with the problem, or at a computer whose engine is gone."""
import subprocess
import unittest
import zipfile
from unittest import mock

from founder_harness import network as net
from tests.test_network import NetworkCase, morning


class ToldEverywhere(NetworkCase):
    def inbox(self, c):
        path = c.root / net.TOLD
        return path.read_text() if path.is_file() else ""

    def tellers(self, *computers):      # the pretend folders have no notify.py: one that only writes the message down
        for c in computers:
            tool = c.root / "x_System/Scripts/notify.py"
            tool.parent.mkdir(parents=True, exist_ok=True)
            tool.write_text("import os, sys\nfrom pathlib import Path\np = Path(os.environ['HARNESS_HOME']) / 'Inbox/Notifications.md'\np.parent.mkdir(exist_ok=True)\np.open('a').write('\\n' + sys.argv[2] + '\\n')\n")

    def test_changes_that_wait_and_the_job_they_pause_are_told_on_the_other_computer(self):
        a = self.first()
        self.tellers(a)
        a.sync()
        b = self.more("server-1")
        with b.on():
            net.sync(b.root, "Europe/Berlin")
            if (net._own_dir(b.root) / "joined").is_file():
                net.review(b.root)
                net.sync(b.root, "Europe/Berlin", accept=True)
        self.allow(b)
        b.sync()
        a.sync()
        brief = a.root / "x_System/Assistant/schedules/brief.yaml"
        brief.write_text(brief.read_text().replace("Write the brief", "Write a short brief"))
        a.sync()
        b.sync()      # holds it for a yes there
        for _ in range(2):
            b.job(now=morning(1))
        with b.on():
            net.report(b.root)
        a.sync()
        said = self.inbox(a)
        self.assertIn("server-1 is holding changes", said)
        self.assertEqual(said.count("The brief job is paused on server-1"), 1)
        self.assertEqual(self.ran(), [])
        b.sync(accept=True)
        b.job(now=morning(1))
        self.assertEqual(self.ran(), ["server-1"])

    def test_what_waits_is_told_once_and_not_at_every_note(self):
        a = self.first()
        self.tellers(a)
        a.sync()
        b = self.more("server-1")
        with b.on():
            net.sync(b.root, "Europe/Berlin")
            if (net._own_dir(b.root) / "joined").is_file():
                net.review(b.root)
                net.sync(b.root, "Europe/Berlin", accept=True)
        tool = a.root / "x_System/Scripts/tool.py"
        said, tell = [], net._tell_far      # counted where it is said: the other computer's copy arrives here too
        with mock.patch.object(net, "_tell_far", lambda root, text: (said.append(text), tell(root, text))):
            self.waits(a, b, tool, lambda: sum("server-1 is holding changes" in s for s in said))

    def waits(self, a, b, tool, told):
        tool.write_text(tool.read_text() + "# one\n")
        for n in range(3):
            (a.root / f"Atlas/note-{n}.md").write_text(f"{n}\n")
            a.sync()
            b.sync()
        self.assertEqual(told(), 1)
        brief = a.root / "x_System/Assistant/schedules/brief.yaml"
        brief.write_text(brief.read_text().replace("Write the brief", "Write a short brief"))
        a.sync()
        b.sync()      # something else waits now
        self.assertEqual(told(), 2)
        with b.on():
            net.review(b.root)
        b.sync(accept=True)
        tool.write_text(tool.read_text() + "# two\n")
        a.sync()
        b.sync()      # after a yes, a new change to the same file is news
        self.assertEqual(told(), 3)

    def test_a_clash_is_told_on_the_other_computer(self):
        a = self.first()
        self.tellers(a)
        a.sync()
        b = self.more("server-1", guard=False)
        for c, word in ((a, "ours"), (b, "theirs")):
            (c.root / "Atlas/note.md").write_text(f"one\n{word}\nthree\n")
        a.sync()
        with self.assertRaises(ValueError):
            b.sync()
        a.sync()
        self.assertIn("server-1 stopped sharing", self.inbox(a))

    def test_a_missing_engine_is_told_once_in_the_inbox(self):
        a = self.first()
        (a.root / "Inbox").mkdir(exist_ok=True)
        was = (a.root / ".harness/engine").read_text()
        (a.root / ".harness/engine").write_text(str(self.base / "gone") + "\n")
        for _ in range(2):
            r = subprocess.run([str(a.root / ".harness/bin/harness"), "schedules"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
        self.assertEqual(self.inbox(a).count("Founder Harness cannot start on this computer"), 1)
        self.assertIn(str(a.root), self.inbox(a))
        (a.root / ".harness/engine").write_text(was)
        with a.on():
            net.prepare(a.root, net.sys.executable)
        self.assertFalse((a.root / ".harness/engine-gone").exists())

    def test_a_talk_that_ends_like_a_key_file_is_named(self):
        a = self.first()
        (a.root / ".git/info").mkdir(exist_ok=True)
        with (a.root / ".gitignore").open("a") as f:
            f.write("*.key\n")
        (a.root / "Efforts").mkdir(exist_ok=True)
        with zipfile.ZipFile(a.root / "Efforts/Talk.key", "w") as z:
            z.writestr("slides", "a talk")
        (a.root / "Efforts/plain.key").write_text("words\n")
        said = "\n".join(a.sync())
        self.assertIn("Efforts/Talk.key", said)
        self.assertNotIn("plain.key", said)
        self.assertNotIn("Talk.key", subprocess.run(["git", "ls-files"], cwd=a.root, capture_output=True, text=True).stdout)


if __name__ == "__main__":
    unittest.main()
