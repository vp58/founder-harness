"""What the outside readers found on Dec 24, 2026, in the noon reads: one test for each engine fix."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from founder_harness import network as net, portable, starter
from tests.test_network import NetworkCase


class NoonReads(NetworkCase):
    def test_a_change_to_the_list_during_a_sync_stays(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        with b.on():
            net.change(b.root, "server-1", ["always"], None)
        b.sync()
        real, done = net._fetch, []

        def fetch(root):
            out = real(root)
            if not done:      # the owner changes a label here while the sync has what the other computer shared
                done.append(1)
                list_now = net.roster(root)      # by hand, in the file: the commands wait for the sync
                list_now["computers"]["studio"]["labels"] = ["desk"]
                net._save_roster(root, list_now)
            return out
        with a.on(), mock.patch.object(net, "_fetch", fetch):
            net.sync(a.root, "Europe/Berlin")
        a.sync()
        with a.on():
            now = net.roster(a.root)["computers"]
        self.assertEqual((now["studio"]["labels"], now["server-1"]["labels"]), (["desk"], ["always"]))

    def test_a_key_billed_per_use_needs_a_yes(self):
        a = self.first()
        with a.on(), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up", "KEEP_ME": "1"}):
            env = net._job_env(a.root)
            self.assertFalse("ANTHROPIC_API_KEY" in env)
            self.assertEqual((env["KEEP_ME"], env["HARNESS_HOME"]), ("1", str(a.root)))
            settings = a.root / "x_System/Assistant/owner.yaml"
            was = settings.read_text()
            for unclear in ("yes\npay_per_use: no", "no\npay_per_use: yes", "yes, but only for testing", '"yes, but only for testing"', "yesterday", "no"):
                settings.write_text(was + f"pay_per_use: {unclear}\n")
                self.assertFalse("ANTHROPIC_API_KEY" in net._job_env(a.root), unclear)
            settings.write_text(was + 'pay_per_use: "yes"   # my choice\n')
            net.sync(a.root, "Europe/Berlin")
            self.assertTrue("ANTHROPIC_API_KEY" in net._job_env(a.root))
            settings.write_text(was + "pay_per_use: yes\n")
            net.sync(a.root, "Europe/Berlin")
            self.assertTrue("ANTHROPIC_API_KEY" in net._job_env(a.root))

    def test_a_yes_to_pay_that_was_taken_back_elsewhere_counts_at_once(self):
        a = self.first()
        settings = a.root / "x_System/Assistant/owner.yaml"
        with a.on(), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            settings.write_text(settings.read_text() + "pay_per_use: yes\n")
            net.sync(a.root, "Europe/Berlin")
            self.assertTrue("ANTHROPIC_API_KEY" in net._job_env(a.root))
        b = self.more("server-1")
        with b.on(), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            self.assertTrue("ANTHROPIC_API_KEY" in net._job_env(b.root))
        with a.on():
            settings.write_text(settings.read_text().replace("pay_per_use: yes\n", ""))
        a.sync()
        b.sync()      # held there, because it is a setting
        with b.on(), mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            self.assertIn("pay_per_use: yes", (b.root / "x_System/Assistant/owner.yaml").read_text())
            self.assertFalse("ANTHROPIC_API_KEY" in net._job_env(b.root))

    def test_a_run_by_hand_asks_whether_the_yes_to_pay_still_stands(self):
        a = self.first()
        settings = a.root / "x_System/Assistant/owner.yaml"
        with a.on():
            settings.write_text(settings.read_text() + "pay_per_use: yes\n")
            net.sync(a.root, "Europe/Berlin")
            with mock.patch.object(net, "_fetch", return_value=""), mock.patch.object(net, "_run") as ran, self.assertRaisesRegex(ValueError, "still stands"):
                net.run_now(a.root, "brief")
            ran.assert_not_called()

    def test_turning_a_job_on_again_takes_the_path_of_this_terminal(self):
        a = self.first()
        with a.on():
            net.assign(a.root, "brief", None, False, "Europe/Berlin")
            with mock.patch.object(net, "turn_on") as on:
                net.apply(a.root, "Europe/Berlin")
                self.assertEqual({c.kwargs.get("reload") for c in on.call_args_list if c.args[1] == "brief"}, {False})
                on.reset_mock()
                net.assign(a.root, "brief", None, False, "Europe/Berlin")
                self.assertEqual({c.kwargs.get("reload") for c in on.call_args_list if c.args[1] == "brief"}, {True})

    def test_settings_that_are_not_flat_are_never_joined_piece_by_piece(self):
        flat = 'name: "A"\n# a note\npacks:\n  - ads\n\nphone: "1"\n'
        self.assertFalse(portable._not_flat(flat))
        base = 'name: "A"\nclinic: |\n  one\n  two\n'
        with tempfile.TemporaryDirectory() as t:
            def join(*texts):
                paths = [Path(t) / n for n in "bot"]
                for p, text in zip(paths, texts):
                    p.write_text(text)
                return portable.main(["owner", *map(str, paths)]), paths[1].read_text()
            code, text = join(base, base.replace("two", "ours"), base.replace("two", "theirs"))
            self.assertEqual((code, "<<<<<<<" in text), (1, True))
            twice = "pay_per_use: no\na: 1\nb: 1\nc: 1\nd: 1\npay_per_use: yes\n"
            code, text = join(twice, twice.replace("a: 1", "a: 2"), twice.replace("d: 1", "d: 2"))
            self.assertEqual((code, text), (0, twice.replace("a: 1", "a: 2").replace("d: 1", "d: 2")))

    def test_a_job_says_in_one_way_when_it_runs(self):
        a = self.first()
        f = a.root / net.JOBS / "brief.yaml"
        f.write_text(f.read_text() + "\ninterval: 3600\n")
        with self.assertRaisesRegex(ValueError, "more than one way"):
            net.load_job(a.root, "brief")

    def test_a_login_header_without_a_digit_is_known(self):
        self.assertTrue(net.KEYS.search(b"Authorization: Basic " + b"bWF5YTpvcGVu" + b"IHNlc2FtZQ=="))
        self.assertTrue(net.KEYS.search(b"authorization: basic " + b"abCdefGhijKlmnop"))
        self.assertFalse(net.KEYS.search(b"Authorization: Basic YOUR_ENCODED_LOGIN"))

    def test_a_removed_read_only_computer_downloads_nothing_more(self):
        a = self.first()
        with a.on():
            net.add(a.root, "reader", [], "")
        a.sync()
        r = self.more("reader", read_only=True)
        with a.on():
            net.remove(a.root, "reader")
            (a.root / "Atlas/later.md").write_text("only for the others")
        a.sync()
        newest = net._git(a.root, "rev-parse", "HEAD").stdout.strip()
        r.sync()
        self.assertTrue(net._git(r.root, "cat-file", "-e", newest).returncode)

    def test_joining_a_repository_anyone_can_read_is_refused(self):
        with mock.patch.object(net, "_public", return_value=True), self.assertRaisesRegex(ValueError, "anyone can read"):
            net.join("https://github.com/maya/notes.git", self.base / "new", "python3", "laptop")
        self.assertFalse((self.base / "new").exists())

    def test_a_start_never_replaces_a_network_that_is_there(self):
        a = self.first()
        old = a.root / net.ROSTER
        old.unlink()
        with a.on(), self.assertRaisesRegex(ValueError, "already holds a network"):
            net._start(a.root, self.url, "studio", [], False, True)

    def test_a_token_in_a_link_is_known_and_a_small_document_stays(self):
        self.assertTrue(net.KEYS.search(b"https://app.example.com/x?access_" + b"token=" + b"a1b2" * 6))
        self.assertFalse(net.KEYS.search(b"https://app.example.com/x?access_token=YOUR_TOKEN"))
        self.assertTrue(net._is_heavy("x_System/Templates/consent.pdf", 4000, b"%PDF-1.7"))
        self.assertFalse(net._is_heavy("x_System/Templates/logo.png", 4000, b"\x89PNG\0"))

    def test_a_review_of_an_address_is_for_the_computer_it_showed(self):
        a = self.first()
        with a.on():
            net.change(a.root, "studio", None, "maya@studio.example")
        a.sync()
        b = self.more("server-1")
        with b.on():
            net.review(b.root)
            list_now = net.roster(b.root)
            list_now["computers"]["studio"]["id"] = "another"
            net._save_roster(b.root, list_now)
            net._look_at_addresses(b.root, True)
            self.assertEqual(net.new_addresses(b.root), {"studio": "maya@studio.example"})
            net.review(b.root)
            net._look_at_addresses(b.root, True)
            self.assertEqual(net.new_addresses(b.root), {})

    def test_the_last_computer_does_not_bring_back_a_job_that_was_turned_off_elsewhere(self):
        a = self.first()
        self.allow(a)
        a.sync()
        b = self.more("server-1")
        with b.on():      # a is switched off meanwhile
            net.unassign(b.root, "brief", None, "Europe/Berlin")
            (b.root / "x_System/Scripts/tool.py").write_text("print('new')\n")
            net.sync(b.root, "Europe/Berlin")
            net.remove(b.root, "server-1")
        with a.on():
            old = (a.root / "x_System/Scripts/tool.py").read_text()
            try:
                net.remove(a.root, "studio")
            except ValueError as exc:
                self.assertIn("wait for your yes", str(exc))
                self.assertEqual((a.root / "x_System/Scripts/tool.py").read_text(), old)      # not in unseen
                net.review(a.root)
                net.accept(a.root, "Europe/Berlin") if hasattr(net, "accept") else net.sync(a.root, "Europe/Berlin", accept=True)
                net.remove(a.root, "studio")
            self.assertNotIn("brief", net.local(a.root)["jobs"])

    def test_a_database_password_without_a_digit_is_a_password(self):
        for kind in ("postgresql", "mysql", "redis", "smtp"):
            self.assertTrue(net.KEYS.search((kind + "://practice:Winter" + "Sunshine@db.example.org/practice").encode()), kind)
        self.assertTrue(net.KEYS.search(("redis" + "://:Winter" + "Sunshine@db.example.org").encode()))
        for fine in ("://user:password@host/db", "://localhost:5432/app", "://postgres:postgres@localhost/app", "://user:<password>@host", "://user:your-password@host", "://db.example.org:5432/app"):
            self.assertIsNone(net.KEYS.search(("postgres" + fine).encode()), fine)

    def test_a_job_without_commands_is_told_how_to_report(self):
        a, job = self.first(), {"prompt": "Do it, then run notify.py", "interval": 60}
        with a.on(), mock.patch.object(net.shutil, "which", return_value="/bin/claude"):
            without, given = net.command(a.root, "x", job, False), net.command(a.root, "x", job, True)
        self.assertIn("Inbox/Notifications.md", without[2])
        self.assertIn("--disallowedTools", without)
        self.assertEqual(given[2], job["prompt"])

    def test_an_update_leaves_the_owners_own_settings_as_written(self):
        a = self.first()
        with a.on():
            settings = a.root / "x_System/Assistant/owner.yaml"
            settings.write_text(settings.read_text() + 'supplier_time_zone: "America/New_York"      # ask before 5 PM ET\nsupplier: you@company.example\n')
            starter.init_brain(a.root, self.repo, update=True)
            now = settings.read_text()
        self.assertIn('supplier_time_zone: "America/New_York"      # ask before 5 PM ET\nsupplier: you@company.example\n', now)

    def test_a_schedule_nobody_can_read_is_told_on_the_other_computers(self):
        a = self.first()
        with a.on(), mock.patch.object(net, "_tell_far") as far:
            net._unreadable(a.root, "brief", "brief has no time set")
            net._unreadable(a.root, "brief", "brief has no time set")
        far.assert_called_once()

    def test_no_key_the_router_calls_billed_per_use_reaches_a_job(self):
        from founder_harness.router import METERED_API_ENV_VARS
        a = self.first()
        with a.on(), mock.patch.dict(os.environ, dict.fromkeys(METERED_API_ENV_VARS, "made-up")):
            self.assertEqual(set(METERED_API_ENV_VARS) & set(net._job_env(a.root)), set())

    def test_a_new_time_keeps_the_path_the_job_was_turned_on_with(self):
        a, lines = self.first(), []

        def edit(change):
            lines[:] = change(list(lines))
        with a.on(), mock.patch.object(net, "system_name", lambda: "linux"), mock.patch.object(net, "_edit_cron", edit):
            with mock.patch.dict(os.environ, {"PATH": "/home/maya/.claude/bin:/usr/bin"}):
                net.turn_on(a.root, "brief", [{"Hour": 9, "Minute": 0}])
            with mock.patch.dict(os.environ, {"PATH": "/usr/bin"}):
                net.turn_on(a.root, "brief", [{"Hour": 11, "Minute": 0}], reload=False)
                self.assertEqual(len(lines), 1)
                self.assertTrue(lines[0].startswith("0 11 "), lines)
                self.assertIn("/home/maya/.claude/bin", lines[0])
                net.turn_on(a.root, "brief", [{"Hour": 11, "Minute": 0}])      # turned on again by hand
                self.assertNotIn("/home/maya/.claude/bin", lines[0])

    def test_a_new_computer_asks_about_the_addresses_it_finds(self):
        a = self.first()
        with a.on():
            net.change(a.root, "studio", None, "maya@studio.example")
        a.sync()
        b = self.more("server-1")
        with b.on():
            self.assertEqual(net.new_addresses(b.root), {"studio": "maya@studio.example"})

    def test_a_yes_to_an_address_is_for_that_computer_only(self):
        a = self.first()
        with a.on():
            net.change(a.root, "studio", None, "maya@studio.example")
            self.assertEqual(net.new_addresses(a.root), {})
            list_now = net.roster(a.root)
            list_now["computers"]["studio"]["id"] = "another"
            net._save_roster(a.root, list_now)
            self.assertEqual(net.new_addresses(a.root), {"studio": "maya@studio.example"})

    def test_a_new_backup_says_when_it_starts(self):
        a, b = self.first(), self.more("server-1")
        a.sync()
        self.allow(a)
        a.sync()
        b.sync()
        self.assertIn("backup from the next time on", self.allow(b, on=["studio", "server-1"]))

    def test_a_removed_computer_reports_nothing(self):
        a = self.first()
        with a.on(), mock.patch.object(net, "_gone", lambda root: True), mock.patch.object(net, "_write_ref") as wrote:
            net.report(a.root)
        wrote.assert_not_called()

    def test_a_file_and_a_folder_with_one_name(self):
        self.assertEqual(net._same_on_a_mac(["Inbox/Rota", "Inbox/rota/Monday.md", "b.md"]), {("Inbox/Rota", "Inbox/rota/Monday.md")})
        self.assertEqual(net._same_on_a_mac(["Inbox/a.md", "Inbox/b.md"]), set())


if __name__ == "__main__":
    unittest.main()
