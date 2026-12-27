#!/usr/bin/env python3
"""A page is never marked announced because posting failed. No Slack, no WordPress, no Keychain."""
import datetime as dt, json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import slack_announce_watcher as w

PAGE = {"id": 9, "slug": "s", "title": "T", "permalink": "https://company.example/s/", "hub_slug": "h", "hub_title": "H"}


class T(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp()); self.posts, self.ok, self.seen, self.pages = [], False, False, [PAGE]
        for k, v in {"STATE_FILE": d / "s.json", "LOG_FILE": d / "l.log", "get_secret": lambda n: "x",
                     "list_all_published_bofus": lambda a: self.pages, "in_channel": lambda u: self.seen,
                     "post_to_slack": lambda m: (self.posts.append(m), (self.ok, "err"))[1]}.items():
            p = mock.patch.object(w, k, v); p.start(); self.addCleanup(p.stop)
        w.save_state({"announced_ids": [1]})

    def state(self):
        return json.loads(w.STATE_FILE.read_text())

    def age(self, hours):
        s = self.state(); s["last_try"]["9"] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).isoformat(); w.save_state(s)

    def test_failed_posts_stay_pending_then_one_try_a_day(self):
        for _ in range(5):
            self.assertEqual(w.main(), 0)
        self.assertEqual((len(self.posts), self.state()["announced_ids"]), (3, [1]))
        self.age(25); w.main(); w.main()
        self.assertEqual(len(self.posts), 4)
        self.age(25); self.ok = True; w.main()
        self.assertEqual((self.state()["announced_ids"], self.state()["retries"]), ([1, 9], {}))

    def test_a_post_that_landed_late_is_not_doubled(self):
        w.main(); self.seen = True; w.main()
        self.assertEqual((len(self.posts), self.state()["announced_ids"]), (1, [1, 9]))

    def test_no_repeat_when_the_channel_cannot_be_read(self):
        w.main(); self.seen = None; w.main()
        self.assertEqual((len(self.posts), self.state()["announced_ids"]), (1, [1]))

    def test_already_posted_by_main_runner_is_not_doubled(self):
        self.seen = True
        self.assertEqual(w.main(), 0)
        self.assertEqual((len(self.posts), self.state()["announced_ids"]), (0, [1, 9]))

    def test_unreadable_channel_on_first_try_skips_instead_of_doubling(self):
        self.seen = None
        self.assertEqual(w.main(), 0)
        self.assertEqual((len(self.posts), self.state()["announced_ids"]), (0, [1]))

    def test_secret_failure_and_empty_fetch_are_visible(self):
        self.pages = []; self.assertEqual(w.main(), 2)
        with mock.patch.object(w, "get_secret", side_effect=w.subprocess.CalledProcessError(1, "x")):
            self.assertEqual(w.main(), 2)
        self.assertEqual(self.posts, [])


if __name__ == "__main__":
    unittest.main()
