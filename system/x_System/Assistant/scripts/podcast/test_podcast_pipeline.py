#!/usr/bin/env python3
"""
test_podcast_pipeline.py - QA suite for the self-healing podcast pipeline.

Covers the enumerated failure modes with real, deterministic assertions (no live
NotebookLM/Cloudflare calls). Run:  python3 test_podcast_pipeline.py

Failure modes covered:
  - append-only feed (never drop back-catalogue) + idempotent re-insert
  - slug/date math (which Friday, which week) so self-heal targets the right episode
  - staleness detection (a missed weekly run is caught)
  - resume: an already-produced mp3 is not regenerated
  - missing curated brief -> hard, explicit error (creative step, not deterministic)
  - empty / zero-byte mp3 rejected
  - live verification requires feed 200 AND item present AND mp3 200 (+cover)
  - duration formatting from a real audio file
  - healthcheck presence, and audio files are never committed to git
"""
import datetime as dt
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

DIR = os.path.dirname(os.path.abspath(__file__))
HEALTHCHECK = os.path.join(os.path.dirname(DIR), "healthcheck", "podcast-feed-healthcheck.py")
FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
    <title>Example podcast</title>
    <item>
      <title>Second episode</title>
      <guid isPermaLink="false">owner-pages-private-podcast-2026-08-01-to-08-07</guid>
    </item>
    <item>
      <title>First episode</title>
      <guid isPermaLink="false">owner-pages-private-podcast-2026-07-25-to-07-31</guid>
    </item>
</channel></rss>
"""


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pub = load("publish_episode", os.path.join(DIR, "publish_episode.py"))
heal = load("podcast_selfheal", os.path.join(DIR, "podcast_selfheal.py"))


def make_silence_mp3(path, seconds=2):
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    f"anullsrc=r=44100:cl=mono", "-t", str(seconds),
                    "-b:a", "32k", path], capture_output=True, timeout=60)


class DateMath(unittest.TestCase):
    def test_human_range_and_friday(self):
        hr, end = pub.human_range("2026-08-01-to-08-07")
        self.assertEqual(hr, "Aug 1 to Aug 7, 2026")
        self.assertEqual(end, dt.date(2026, 8, 7))

    def test_most_recent_friday(self):
        # Aug 9 2026 is a Sunday -> most recent Friday is Aug 7.
        self.assertEqual(heal.most_recent_friday(dt.date(2026, 8, 9)), dt.date(2026, 8, 7))
        # On the Friday itself it returns that Friday.
        self.assertEqual(heal.most_recent_friday(dt.date(2026, 8, 7)), dt.date(2026, 8, 7))

    def test_slug_for_friday(self):
        slug, start, end = heal.slug_for_friday(dt.date(2026, 8, 7))
        self.assertEqual(slug, "2026-08-01-to-08-07")
        self.assertEqual(start, dt.date(2026, 8, 1))

    def test_default_pubdate(self):
        pd = pub.default_pubdate(dt.date(2026, 8, 7))
        self.assertEqual(pd, "Fri, 07 Aug 2026 20:00:00 -0400")


class FeedAppendOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pubdir = os.path.join(self.tmp, "pub")
        os.makedirs(self.pubdir)
        # An invented feed with two older episodes is the starting point.
        self.feed = os.path.join(self.pubdir, "feed.xml")
        with open(self.feed, "w") as f:
            f.write(FEED)
        # Synthetic slug that is NOT already in the feed, so the insert path runs
        # regardless of what is currently published.
        self.slug = "2099-03-01-to-03-07"
        self.mp3 = os.path.join(self.pubdir, f"episode-{self.slug}.mp3")
        make_silence_mp3(self.mp3)
        self._save = (pub.FEED_FILE, pub.PUBDIR)
        pub.FEED_FILE = self.feed
        pub.PUBDIR = self.pubdir

    def tearDown(self):
        pub.FEED_FILE, pub.PUBDIR = self._save
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _count(self):
        return open(self.feed).read().count("<item>")

    def test_insert_adds_one_and_preserves_catalogue(self):
        import re as _re
        before = open(self.feed).read()
        before_guids = _re.findall(r"<guid[^>]*>([^<]+)</guid>", before)
        first_existing_guid = before_guids[0]
        n0 = self._count()
        pub.update_feed(self.slug, "Weekly Brief: synthetic",
                        None, "Fri, 01 Mar 2099 20:00:00 -0400", self.mp3, cover_exists=False)
        after = open(self.feed).read()
        self.assertEqual(self._count(), n0 + 1)
        after_guids = set(_re.findall(r"<guid[^>]*>([^<]+)</guid>", after))
        self.assertTrue(set(before_guids).issubset(after_guids), "back-catalogue guids dropped")
        self.assertIn(f"owner-pages-private-podcast-{self.slug}", after)
        # New item must be first (newest): its guid line precedes the previously-newest.
        self.assertLess(after.find(f"private-podcast-{self.slug}</guid>"),
                        after.find(f"{first_existing_guid}</guid>"))

    def test_idempotent_reinsert(self):
        args = (self.slug, "Weekly Brief: synthetic", None,
                "Fri, 01 Mar 2099 20:00:00 -0400", self.mp3)
        pub.update_feed(*args, cover_exists=False)
        n1 = self._count()
        pub.update_feed(*args, cover_exists=False)   # run again
        self.assertEqual(self._count(), n1, "re-insert duplicated the item")


class AudioGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pubdir = os.path.join(self.tmp, "pub")
        os.makedirs(self.pubdir)
        self._save = (pub.PUBDIR, pub.ATTACH)
        pub.PUBDIR = self.pubdir
        pub.ATTACH = self.tmp

    def tearDown(self):
        pub.PUBDIR, pub.ATTACH = self._save
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_resume_skips_when_mp3_exists(self):
        target = os.path.join(self.pubdir, "episode-2026-08-01-to-08-07.mp3")
        make_silence_mp3(target, seconds=3)  # > 500k? 3s@32k is small; pad instead
        # ensure > 500k so the resume guard fires
        with open(target, "ab") as f:
            f.write(b"\0" * 600_000)
        got = pub.ensure_audio("2026-08-01-to-08-07", notebook=None, audio_timeout=10)
        self.assertEqual(got, target)

    def test_missing_brief_raises(self):
        with self.assertRaises(RuntimeError) as ctx:
            pub.ensure_audio("2099-01-01-to-01-07", notebook=None, audio_timeout=10)
        self.assertIn("NO CURATED BRIEF", str(ctx.exception))


class VerifyLive(unittest.TestCase):
    def test_all_200_and_in_feed_passes(self):
        orig = pub.http_status
        pub.http_status = lambda url, timeout=45: (
            (200, b"...owner-pages-private-podcast-2026-08-01-to-08-07...") if "feed.xml" in url else (200, b"x"))
        try:
            self.assertTrue(pub.verify_live("2026-08-01-to-08-07", cover_exists=True, attempts=1))
        finally:
            pub.http_status = orig

    def test_mp3_404_fails(self):
        orig = pub.http_status
        def fake(url, timeout=45):
            if "feed.xml" in url:
                return (200, b"...private-podcast-2026-08-01-to-08-07...")
            if url.endswith(".mp3"):
                return (404, b"")
            return (200, b"x")
        pub.http_status = fake
        try:
            self.assertFalse(pub.verify_live("2026-08-01-to-08-07", cover_exists=True, attempts=1))
        finally:
            pub.http_status = orig

    def test_item_absent_from_feed_fails(self):
        orig = pub.http_status
        pub.http_status = lambda url, timeout=45: (200, b"<rss>no such slug</rss>") if "feed.xml" in url else (200, b"x")
        try:
            self.assertFalse(pub.verify_live("2026-08-01-to-08-07", cover_exists=False, attempts=1))
        finally:
            pub.http_status = orig


class Duration(unittest.TestCase):
    def test_duration_format(self):
        tmp = tempfile.mkdtemp()
        try:
            p = os.path.join(tmp, "s.mp3")
            make_silence_mp3(p, seconds=5)
            self.assertEqual(pub.ffprobe_duration(p), "0:05")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SelfHealStaleness(unittest.TestCase):
    def test_fresh_feed_needs_no_heal(self):
        recent = (dt.datetime.now(dt.timezone.utc)).strftime("%a, %d %b %Y %H:%M:%S +0000")
        feed = f"<rss><channel><item><pubDate>{recent}</pubDate></item></channel></rss>"
        self.assertLess((dt.datetime.now(dt.timezone.utc) - heal.newest_live(feed)).days, heal.STALE_DAYS)

    def test_stale_feed_detected(self):
        old = "Fri, 31 Jul 2026 20:00:00 -0400"
        feed = f"<rss><channel><item><pubDate>{old}</pubDate></item></channel></rss>"
        newest = heal.newest_live(feed)
        age = (dt.datetime.now(dt.timezone.utc) - newest).total_seconds() / 86400.0
        self.assertGreater(age, heal.STALE_DAYS)


class StaticGuards(unittest.TestCase):
    def test_healthcheck_exists_and_checks_staleness(self):
        self.assertTrue(os.path.exists(HEALTHCHECK))
        s = open(HEALTHCHECK).read()
        self.assertIn("STALE_DAYS", s)
        self.assertIn("HTTP", s)

    def test_publisher_never_commits_audio(self):
        # Git is replaced. Only the feed and the cover may be added, never the audio.
        calls = []

        def fake_run(cmd, *args, **kwargs):
            calls.append(list(cmd))
            return 0, "feed.xml", ""

        orig = pub.run
        pub.run = fake_run
        try:
            pub.commit_feed_assets("2026-08-01-to-08-07", True)
        finally:
            pub.run = orig
        added = [c for c in calls if c[:2] == ["git", "add"]]
        self.assertEqual(len(added), 1)
        self.assertTrue(any(str(x).endswith("feed.xml") for x in added[0]))
        self.assertFalse([x for c in calls for x in c if str(x).endswith((".mp3", ".m4a", ".wav"))])


if __name__ == "__main__":
    unittest.main(verbosity=2)
