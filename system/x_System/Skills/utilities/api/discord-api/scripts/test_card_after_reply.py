#!/usr/bin/env python3
"""Card after reply (card_hold.py).

Posting a draft before the worker replies can make the response hard to find
between repeated draft previews. This can happen when a
worker stages its card while it is still
working, so the card shows before the reply and then moves below it.

These tests replay that sequence against a fake Discord thread, the way it runs
today (switch off) and the way it runs with the switch on, and pin the rules
that keep a held card from ever being lost. The switch ships OFF.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNER = "000000000000000000"
BOT = "999"
THREAD = "100000000007547671"
ENV_KEYS = ("CARD_AFTER_REPLY", "CX_DISPATCH_SELF", "CARD_HOLD_SKIP", "CARD_HOLD_NO_WATCH",
            "THREAD_POST_LOCK_DIR", "THREAD_POST_LOCK_HELD")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ch = load("card_hold_t", HERE / "card_hold.py")
cl = load("card_lifecycle_h", HERE / "card_lifecycle.py")
ctb = load("card_to_bottom_h", HERE / "card_to_bottom.py")


class FakeDiscord:
    def __init__(self):
        self.msgs: list[dict] = []
        self.next_id = 1000
        self.deletes = 0
        self.fail_posts = 0
        self.post_delay = 0.0

    def say(self, author: str, content: str, components=None) -> str:
        self.next_id += 1
        self.msgs.append({"id": str(self.next_id), "content": content,
                          "components": components or [],
                          "author": {"id": author, "bot": author == BOT}})
        return str(self.next_id)

    def http(self, method, path, token, body=None):
        m = re.match(r"^/channels/(\d+)/messages(?:/(\d+))?(?:\?after=(\d+).*)?$", path)
        assert m, path
        _ch, mid, after = m.groups()
        if method == "POST":
            return {"id": self.say(BOT, body.get("content", ""), body.get("components"))}
        if method == "GET" and after:
            return [x for x in self.msgs if int(x["id"]) > int(after)]
        hit = next((x for x in self.msgs if x["id"] == mid), None)
        if hit is None:
            raise urllib.error.HTTPError(path, 404, "Not Found", None, None)
        if method == "GET":
            return hit
        if method == "PATCH":
            hit.update(body)
            return hit
        if method == "DELETE":
            self.msgs.remove(hit)
            self.deletes += 1
            return {}
        raise AssertionError(method)

    def shape(self) -> list[str]:
        out = []
        for x in self.msgs:
            if x["author"]["id"] == OWNER:
                out.append("owner")
            elif x["components"]:
                out.append("buttons")
            elif x["content"].startswith("**Approval requested"):
                out.append("draft")
            else:
                out.append("reply")
        return out


class FakeRA:
    """The two request_approval.py functions the release reuses."""

    def __init__(self, d: FakeDiscord):
        self.d = d
        self.posts = 0

    def post_card_atomically(self, channel_id, chunks, sha_prefix, token=None):
        if self.d.post_delay:
            time.sleep(self.d.post_delay)
        if self.d.fail_posts > 0:
            self.d.fail_posts -= 1
            raise SystemExit("Card post temporarily unavailable, rolled back 0 of 0 draft messages")
        self.posts += 1
        ids = [self.d.say(BOT, c) for c in chunks]
        btn = self.d.say(BOT, f"send sha:{sha_prefix}", [{"type": 1, "components": [
            {"type": 2, "label": "Approve", "custom_id": f"approve:{sha_prefix}"},
            {"type": 2, "label": "Reject", "custom_id": f"reject:{sha_prefix}"}]}])
        return ids, btn

    @staticmethod
    def atomic_write_json_fsync(path, payload):
        Path(path).write_text(json.dumps(payload))


KIND = ("Hi PersonA,\n\nThank you for helping coordinate the workshop and for "
        "sharing the agenda. When you have a moment, could you let me know whether the venue has "
        "been confirmed?\n\nThanks,\nOwner")


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        self.tmp = tempfile.TemporaryDirectory()
        gw = Path(self.tmp.name)
        for d in ("pending", "voided", "completed", "failed", "inflight", "processed-markers",
                  "approvals", "cancelled", "batches", "workers", "locks"):
            (gw / d).mkdir()
        self.gw = gw
        os.environ["CARD_HOLD_NO_WATCH"] = "1"
        os.environ["THREAD_POST_LOCK_DIR"] = str(gw / "locks")
        self.d = FakeDiscord()
        self.ra = FakeRA(self.d)
        ch.HELD = gw / "held-cards"
        ch.FLAG = gw / "card-after-reply.on"
        ch.WORKERS = gw / "workers"
        for mod in (cl, ctb):
            mod.GW = gw
            mod.PENDING = gw / "pending"
            mod._http = self.d.http
            mod._token = lambda: "t"
        cl.VOIDED = gw / "voided"
        cl.CLICKED_DIRS = [gw / n for n in ("completed", "failed", "inflight", "processed-markers",
                                            "approvals", "cancelled")]
        ctb.DONE_DIRS = cl.CLICKED_DIRS + [gw / "voided"]

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    # -- the two actors -----------------------------------------------------
    def worker(self, alive=True, thread=THREAD):
        """A thread worker in the dispatch registry."""
        os.environ["CX_DISPATCH_SELF"] = "/x/dispatch_headless.py"
        pid = os.getpid()
        if not alive:
            p = subprocess.Popen([sys.executable, "-c", "pass"])
            p.wait()
            pid = p.pid
        (self.gw / "workers" / f"{pid}.json").write_text(json.dumps({"pid": pid, "thread_id": thread}))

    def stage(self, sha: str, body: str = KIND, *, no_wait=True, prev=None) -> dict:
        """What request_approval.py does at its post step, hold hook included."""
        chunks = ["**Approval requested: email send**\n" + body]
        rec = {"sha_prefix": sha, "operation": "gmail_send", "approver_user_id": OWNER,
               "discord_prompt_channel_id": THREAD,
               "created_at": datetime.now(timezone.utc).isoformat(),
               "email": {"account": "personal", "to": "person@example.com",
                         "subject": "Re: Workshop venue", "body": body,
                         "thread_id": "100000000007888355"}}
        path = self.gw / "pending" / f"{sha}.json"
        path.write_text(json.dumps(rec))
        if ch.should_hold(no_wait=no_wait, channel_id=THREAD):
            ch.hold(channel_id=THREAD, sha_prefix=sha, chunks=chunks, pending_path=str(path),
                    prev_card_ids=prev or [])
            return {"held": True}
        ids, btn = self.ra.post_card_atomically(THREAD, chunks, sha)
        rec.update({"discord_prompt_message_id": ids[-1], "discord_draft_message_id": ids[-1],
                    "discord_token_message_id": btn, "discord_prompt_message_ids": ids + [btn]})
        path.write_text(json.dumps(rec))
        cl.after_stage(rec, prev or [])
        return {"held": False}

    def reply(self, text="The kinder email is staged below.") -> list[dict]:
        """What send_message.py does: reply, release held cards, move fresh cards below."""
        mid = self.d.say(BOT, text)
        out = ch.release(THREAD, reason="reply posted", ra=self.ra, after_stage=cl.after_stage)
        for p, rec in ctb.candidates(THREAD, int(mid)):
            ctb.move(p, rec, THREAD, "t")
        return out

    def pending(self, sha) -> dict:
        return json.loads((self.gw / "pending" / f"{sha}.json").read_text())


class Dec8Sequence(Base):
    def test_today_the_card_shows_before_the_reply_then_moves(self):
        """Switch off: verify the original card ordering and subsequent move."""
        self.worker()
        self.d.say(OWNER, "be kinder")
        self.assertFalse(self.stage("01244b15e472")["held"])
        self.assertEqual(self.d.shape(), ["owner", "draft", "buttons"])   # card before any reply
        self.reply()
        self.assertEqual(self.d.shape(), ["owner", "reply", "draft", "buttons"])
        self.assertGreater(self.d.deletes, 0)                              # it had to move

    def test_with_the_switch_on_reply_then_card_and_nothing_moves(self):
        os.environ["CARD_AFTER_REPLY"] = "1"
        self.worker()
        self.d.say(OWNER, "be kinder")
        self.assertTrue(self.stage("01244b15e472")["held"])
        self.assertEqual(self.d.shape(), ["owner"])                        # nothing shows mid-run
        self.assertNotIn("discord_token_message_id", self.pending("01244b15e472"))
        out = self.reply()
        self.assertEqual(out[0]["status"], "posted")
        self.assertEqual(self.d.shape(), ["owner", "reply", "draft", "buttons"])
        self.assertEqual(self.d.deletes, 0)                                # no move, no flicker
        rec = self.pending("01244b15e472")
        self.assertEqual(rec["discord_prompt_message_ids"][-1], rec["discord_token_message_id"])
        self.assertEqual(rec["held_release_reason"], "reply posted")
        self.assertEqual(ch.held(THREAD), [])
        self.assertEqual(self.ra.posts, 1)

    def test_a_revised_card_replaces_the_old_one_at_release(self):
        """Maintain one live card per send."""
        self.worker()
        self.stage("44e16e6d6539", "Hi PersonA,\n\nHas the workshop venue been confirmed?\n\nThanks,\nOwner")
        os.environ["CARD_AFTER_REPLY"] = "1"
        self.assertTrue(self.stage("01244b15e472")["held"])
        self.assertEqual(self.d.shape(), ["draft", "buttons"])            # old card stays until then
        out = self.reply()
        self.assertEqual(out[0]["superseded"][0]["status"], "retired")
        self.assertEqual(self.d.shape().count("buttons"), 1)
        self.assertEqual(self.d.shape()[-2:], ["draft", "buttons"])
        self.assertFalse((self.gw / "pending" / "44e16e6d6539.json").exists())


class SwitchAndScope(Base):
    def test_off_by_default(self):
        self.worker()
        self.assertFalse(ch.enabled())
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))
        self.assertEqual(ch.release(THREAD), [])                           # inert in send_message.py
        self.assertFalse(ch.HELD.exists())

    def test_flag_file_turns_it_on_and_env_zero_wins(self):
        self.worker()
        ch.FLAG.write_text("{}")
        self.assertTrue(ch.should_hold(no_wait=True, channel_id=THREAD))
        os.environ["CARD_AFTER_REPLY"] = "0"
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))

    def test_only_a_live_thread_worker_with_no_wait_is_held(self):
        os.environ["CARD_AFTER_REPLY"] = "1"
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))   # a cron: no worker env
        self.worker(alive=False)
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))   # worker already ended
        self.worker(thread="42")
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))   # worker of another thread
        self.worker()
        self.assertFalse(ch.should_hold(no_wait=False, channel_id=THREAD))  # a waiting stage
        os.environ["CARD_HOLD_SKIP"] = "1"
        self.assertFalse(ch.should_hold(no_wait=True, channel_id=THREAD))
        os.environ.pop("CARD_HOLD_SKIP")
        self.assertTrue(ch.should_hold(no_wait=True, channel_id=THREAD))

    def test_cli_on_off_status(self):
        env = {**os.environ, "CARD_HOLD_FLAG": str(self.gw / "flag.on"),
               "CARD_HOLD_DIR": str(self.gw / "held-cli")}
        run = lambda *a: json.loads(subprocess.run(  # noqa: E731
            [sys.executable, str(HERE / "card_hold.py"), *a], env=env, capture_output=True,
            text=True, timeout=60).stdout)
        self.assertEqual(run("status")["switch"], "off")
        self.assertEqual(run("on", "--note", "after launch")["switch"], "on")
        self.assertTrue((self.gw / "flag.on").exists())
        self.assertEqual(run("off")["switch"], "off")
        self.assertFalse((self.gw / "flag.on").exists())

    def test_request_approval_and_send_message_carry_the_hook(self):
        ra_src = (HERE / "request_approval.py").read_text()
        hook = ra_src.index("card_hold.should_hold(")
        self.assertLess(hook, ra_src.index('_stage_trace("post_card")'))    # decided before the post
        self.assertIn("except Exception:  # noqa: BLE001  a hold problem never blocks a card", ra_src)
        sm_src = (HERE / "send_message.py").read_text()
        self.assertLess(sm_src.index("card_hold.release("), sm_src.index('"card_to_bottom.py"'))


class NeverLost(Base):
    def setUp(self):
        super().setUp()
        os.environ["CARD_AFTER_REPLY"] = "1"
        self.worker()
        self.now = [time.time()]
        self.slept: list[float] = []

    def clock(self):
        return self.now[0]

    def sleep(self, s):
        self.slept.append(s)
        self.now[0] += s

    def watch(self, sha, **kw):
        return ch.watch(sha, sleep=self.sleep, clock=self.clock, ra=self.ra,
                        after_stage=cl.after_stage, max_loops=400, **kw)

    def test_worker_dies_without_a_reply_and_the_card_still_posts(self):
        self.stage("01244b15e472")
        for f in (self.gw / "workers").glob("*.json"):
            f.unlink()                                                    # the worker is gone
        self.assertEqual(self.watch("01244b15e472"), 0)
        self.assertEqual(self.d.shape(), ["draft", "buttons"])
        self.assertEqual(self.pending("01244b15e472")["held_release_reason"],
                         "the worker ended without a reply")
        self.assertLess(sum(self.slept), 30)

    def test_no_reply_within_the_limit_and_the_card_posts(self):
        self.stage("01244b15e472")
        self.assertEqual(self.watch("01244b15e472"), 0)                   # the worker stays alive
        self.assertEqual(self.d.shape(), ["draft", "buttons"])
        self.assertIn("no reply within", self.pending("01244b15e472")["held_release_reason"])
        self.assertGreaterEqual(sum(self.slept), ch.MAX_HOLD_SEC - 5)
        self.assertLess(sum(self.slept), ch.MAX_HOLD_SEC + 10)

    def test_watcher_exits_once_the_reply_released_the_card(self):
        self.stage("01244b15e472")
        self.reply()
        self.assertEqual(self.watch("01244b15e472"), 0)
        self.assertEqual(self.ra.posts, 1)
        self.assertEqual(self.slept, [])

    def test_discord_failure_keeps_the_record_and_a_retry_posts_it(self):
        self.stage("01244b15e472")
        self.d.fail_posts = 2
        out = self.reply()
        self.assertEqual(out[0]["status"], "failed")
        self.assertEqual(len(ch.held(THREAD)), 1)                         # still queued
        self.assertEqual(ch.held(THREAD)[0][1]["attempts"], 1)
        for f in (self.gw / "workers").glob("*.json"):
            f.unlink()
        self.assertEqual(self.watch("01244b15e472"), 0)                   # one more failure, then out
        self.assertEqual(self.d.shape(), ["reply", "draft", "buttons"])
        self.assertEqual(self.ra.posts, 1)

    def test_retries_run_out_one_alert_and_the_next_post_still_releases(self):
        self.stage("01244b15e472")
        for f in (self.gw / "workers").glob("*.json"):
            f.unlink()
        self.d.fail_posts = 10 ** 6
        alerts = []
        self.assertEqual(self.watch("01244b15e472", alert=lambda rec, why: alerts.append(why)), 1)
        self.assertEqual(len(alerts), 1)
        self.assertIn("temporarily unavailable", alerts[0])
        self.assertGreaterEqual(sum(self.slept), ch.GIVE_UP_SEC)
        self.assertEqual(len(ch.held(THREAD)), 1)                         # never dropped
        self.d.fail_posts = 0
        self.assertEqual(self.reply("Later reply.")[0]["status"], "posted")
        self.assertEqual(self.d.shape(), ["reply", "draft", "buttons"])

    def test_a_card_voided_while_held_never_posts(self):
        self.stage("01244b15e472")
        os.replace(self.gw / "pending" / "01244b15e472.json", self.gw / "voided" / "01244b15e472.json")
        out = self.reply()
        self.assertEqual(out[0]["status"], "dropped")
        self.assertEqual(self.d.shape(), ["reply"])
        self.assertEqual(ch.held(THREAD), [])

    def test_reply_and_watcher_racing_post_the_card_once(self):
        self.stage("01244b15e472")
        self.d.post_delay = 0.3
        results = []
        ts = [threading.Thread(target=lambda: results.append(
            ch.release_one(ch.HELD / "01244b15e472.json", "race", ra=self.ra,
                           after_stage=cl.after_stage))) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(sorted(r["status"] for r in results),
                         ["posted", "skipped", "skipped", "skipped"])
        self.assertEqual(self.ra.posts, 1)
        self.assertEqual(self.d.shape(), ["draft", "buttons"])

    def test_a_releaser_that_died_mid_claim_does_not_strand_the_card(self):
        self.stage("01244b15e472")
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        os.rename(ch.HELD / "01244b15e472.json",
                  ch.HELD / f"01244b15e472.json.releasing.{p.pid}.{int(time.time())}")
        self.assertEqual(ch.held(THREAD), [])
        self.assertTrue(ch._recover_stale("01244b15e472"))
        self.assertEqual(self.reply()[0]["status"], "posted")

    def test_turning_the_switch_off_posts_what_was_held(self):
        self.stage("01244b15e472")
        os.environ["CARD_AFTER_REPLY"] = "0"
        self.assertEqual(self.watch("01244b15e472"), 0)
        self.assertEqual(self.pending("01244b15e472")["held_release_reason"],
                         "the switch was turned off")


if __name__ == "__main__":
    unittest.main(verbosity=1)
