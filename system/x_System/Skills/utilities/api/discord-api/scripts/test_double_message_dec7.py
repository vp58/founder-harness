#!/usr/bin/env python3
"""Golden tests for keeping a worker's reply from landing between two cards.

Keep replies readable by preventing them from being
inserted in the middle of
two email templates.

What the real thread showed, in order:
  10:39 PM  email card v1 to the accountant (three messages, Approve and Reject)
  10:42 PM  the same worker staged a shorter v2 and voided v1 by hand: it moved
            the record and added one "[Voided ...]" line. v1 kept its full draft
            and its buttons.
  10:43 PM  the reply, then v2 moved below it.
Result: dead card v1, the reply, live card v2. The answer sat between two drafts.

These tests replay that sequence against a fake Discord thread, old way and new
way, and pin the rules that keep it fixed.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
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


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cl = load("card_lifecycle_t", HERE / "card_lifecycle.py")
ctb = load("card_to_bottom_t", HERE / "card_to_bottom.py")
tl = load("thread_lock_t", HERE / "thread_lock.py")


class FakeDiscord:
    """An in-memory thread that speaks the four REST calls the card code uses."""

    def __init__(self):
        self.msgs: list[dict] = []
        self.next_id = 1000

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
            new = self.say(BOT, body.get("content", ""), body.get("components"))
            return {"id": new}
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
            return {}
        raise AssertionError(method)

    def shape(self) -> list[str]:
        """The thread as Owner reads it, top to bottom."""
        out = []
        for x in self.msgs:
            if x["author"]["id"] == OWNER:
                out.append("owner")
            elif x["components"]:
                out.append("buttons")
            elif x["content"].startswith("**Approval requested") or x["content"].startswith("Approve re-runs"):
                out.append("draft")
            elif x["content"].startswith("**Earlier version") or x["content"].startswith("**Voided"):
                out.append("label")
            else:
                out.append("reply")
        return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        gw = Path(self.tmp.name)
        for d in ("pending", "voided", "completed", "failed", "inflight", "processed-markers",
                  "approvals", "cancelled", "batches"):
            (gw / d).mkdir()
        self.gw = gw
        self.d = FakeDiscord()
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
        self.tmp.cleanup()

    def stage(self, sha: str, body: str, *, parts: int = 2, op="gmail_send", extra=None,
              supersede=True, thread_id="1a00000000f4d9e4") -> dict:
        """What request_approval.py does: post the card, write the record, then
        (new behavior) retire what the card replaces."""
        ids = [self.d.say(BOT, "**Approval requested: email send**\n" + body)]
        if parts == 3:
            ids.append(self.d.say(BOT, "Approve re-runs the checks above at send time."))
        btn = self.d.say(BOT, f"send sha:{sha}", [{"type": 1, "components": [
            {"type": 2, "label": "Approve", "custom_id": f"approve:{sha}"},
            {"type": 2, "label": "Reject", "custom_id": f"reject:{sha}"}]}])
        rec = {"sha_prefix": sha, "operation": op, "approver_user_id": OWNER,
               "discord_prompt_channel_id": THREAD,
               "discord_prompt_message_id": ids[-1], "discord_draft_message_id": ids[-1],
               "discord_token_message_id": btn, "discord_prompt_message_ids": ids + [btn],
               "created_at": datetime.now(timezone.utc).isoformat()}
        if op == "gmail_send":
            rec["email"] = {"account": "personal", "to": "person@example.com",
                            "subject": "Re: Example topic", "body": body, "thread_id": thread_id}
        rec.update(extra or {})
        (self.gw / "pending" / f"{sha}.json").write_text(json.dumps(rec))
        rec["_superseded"] = cl.after_stage(rec) if supersede else []
        return rec

    def reply(self, text="No strong reason. An email is faster, so it is staged below.") -> str:
        """What send_message.py does: post the reply, then move fresh cards below it."""
        mid = self.d.say(BOT, text)
        for p, rec in ctb.candidates(THREAD, int(mid)):
            ctb.move(p, rec, THREAD, "t")
        return mid

    def live_buttons(self) -> int:
        return sum(1 for x in self.d.msgs if x["components"])


V1 = ("Hi Captain Example,\n\nThank you again for organizing the imaginary moon picnic. Could you let me know whether "
      "the mooncakes are packed, and whether you need anything else from me?\n\nThanks,\nOwner")
V2 = ("Hi Captain Example,\n\nThank you again for organizing the imaginary moon picnic. Could you let me know whether "
      "the mooncakes are packed?\n\nThanks,\nOwner")


class Dec7Sequence(Base):
    def test_before_the_fix_the_answer_sits_between_two_drafts(self):
        """Replay the previous behavior using a fictional conversation."""
        self.d.say(OWNER, "Why should we do that and not email Captain Example directly?")
        v1 = self.stage("04452bd37a0f", V1, parts=3, supersede=False)
        self.stage("44e16e6d6539", V2, supersede=False)
        # The hand void: move the record, add one line to the middle message.
        os.replace(self.gw / "pending" / "04452bd37a0f.json", self.gw / "voided" / "04452bd37a0f.json")
        self.d.http("PATCH", f"/channels/{THREAD}/messages/{v1['discord_prompt_message_ids'][1]}", "t",
                    {"content": "Approve re-runs the checks above at send time.\n[Voided: replaced by a shorter version below.]"})
        self.reply()
        shape = self.d.shape()
        self.assertEqual(shape, ["owner", "draft", "draft", "buttons", "reply", "draft", "buttons"])
        at = shape.index("reply")
        self.assertIn("draft", shape[:at])        # an email draft above the answer
        self.assertIn("draft", shape[at:])        # and another below it
        self.assertEqual(self.live_buttons(), 2)  # two Approve rows, one of them dead

    def test_after_the_fix_one_reply_then_one_card(self):
        self.d.say(OWNER, "Why should we do that and not email Captain Example directly?")
        self.stage("04452bd37a0f", V1, parts=3)
        v2 = self.stage("44e16e6d6539", V2)
        self.assertEqual(v2["_superseded"][0]["status"], "retired")
        self.assertEqual(v2["_superseded"][0]["display"], "delete")
        self.reply()
        # The answer first, then exactly one card, at the bottom.
        self.assertEqual(self.d.shape(), ["owner", "reply", "draft", "buttons"])
        self.assertEqual(self.live_buttons(), 1)
        self.assertFalse((self.gw / "pending" / "04452bd37a0f.json").exists())
        voided = json.loads((self.gw / "voided" / "04452bd37a0f.json").read_text())
        self.assertEqual(voided["superseded_by"], "44e16e6d6539")
        self.assertTrue((self.gw / "pending" / "44e16e6d6539.json").exists())

    def test_cleanup_of_a_card_voided_by_hand(self):
        """The fix for the live thread: the dead v1 card is removed whole."""
        v1 = self.stage("04452bd37a0f", V1, parts=3, supersede=False)
        os.replace(self.gw / "pending" / "04452bd37a0f.json", self.gw / "voided" / "04452bd37a0f.json")
        self.stage("44e16e6d6539", V2, supersede=False)
        out = cl.void("04452bd37a0f", "replaced by a shorter version")
        self.assertEqual(out["deleted"], 3)
        left = {x["id"] for x in self.d.msgs}
        self.assertFalse(left & set(v1["discord_prompt_message_ids"]))
        self.assertEqual(self.live_buttons(), 1)


class OneLiveCardPerSend(Base):
    def test_version_owner_asked_to_change_stays_as_history_without_buttons(self):
        """Draft Version History: he saw v1 and asked for an edit, so its text stays."""
        self.stage("aaaaaaaaaaaa", V1)
        self.reply("Staged below.")
        self.d.say(OWNER, "make it shorter")
        v2 = self.stage("bbbbbbbbbbbb", V2)
        self.assertEqual(v2["_superseded"][0]["display"], "history")
        self.reply("Shorter version below.")
        self.assertEqual(self.d.shape(), ["reply", "draft", "label", "owner", "reply", "draft", "buttons"])
        self.assertEqual(self.live_buttons(), 1)

    def test_same_draft_staged_again_leaves_one_copy(self):
        first = self.stage("cccccccccccc", V2)
        self.d.say(OWNER, "status?")
        old_ids = first["discord_prompt_message_ids"]
        second = self.stage("cccccccccccc", V2, supersede=False)
        cl.after_stage(second, old_ids)
        self.assertEqual(self.d.shape(), ["owner", "draft", "buttons"])

    def test_a_different_send_is_never_touched(self):
        self.stage("dddddddddddd", V1)
        other = self.stage("eeeeeeeeeeee", "Hi Scout Example, could you please call the mooncake bakery?", op="slack_post",
                           extra={"slack": {"channel": "CEXAMPLE01", "thread_ts": "",
                                            "text": "Hi Scout Example, could you please call the mooncake bakery?"}})
        self.assertEqual(other["_superseded"], [])
        self.assertEqual(self.live_buttons(), 2)

    def test_two_separate_root_posts_to_one_slack_channel_both_stay(self):
        a = {"slack": {"channel": "C1", "thread_ts": "", "text": "The Q4 board deck is ready for review, link inside."}}
        b = {"slack": {"channel": "C1", "thread_ts": "", "text": "Reminder that payroll closes on Friday at noon."}}
        self.stage("ffffffffffff", a["slack"]["text"], op="slack_post", extra=a)
        second = self.stage("111111111111", b["slack"]["text"], op="slack_post", extra=b)
        self.assertEqual(second["_superseded"], [])
        self.assertEqual(self.live_buttons(), 2)

    def test_a_reworded_root_post_replaces_the_old_card(self):
        a = {"slack": {"channel": "C1", "thread_ts": "", "text": "Hi Scout Example, could you please call the bakery and ask if the mooncakes are packed? Thank you!"}}
        b = {"slack": {"channel": "C1", "thread_ts": "", "text": "Hi Scout Example, could you please call the bakery and ask whether the mooncakes are packed? Thank you so much!"}}
        self.stage("222222222222", a["slack"]["text"], op="slack_post", extra=a)
        second = self.stage("333333333333", b["slack"]["text"], op="slack_post", extra=b)
        self.assertEqual(second["_superseded"][0]["status"], "retired")
        self.assertEqual(self.live_buttons(), 1)

    def test_clicked_batch_and_sequence_cards_are_left_alone(self):
        self.stage("444444444444", V1)
        (self.gw / "inflight" / "444444444444.json").write_text("{}")   # Owner tapped it
        self.stage("555555555555", V1, extra={"batch_full_sha": "b" * 64})
        self.stage("666666666666", V1, extra={"sequence": {"id": "s", "index": 1}})
        newest = self.stage("777777777777", V2)
        self.assertEqual(newest["_superseded"], [])
        for sha in ("444444444444", "555555555555", "666666666666"):
            self.assertTrue((self.gw / "pending" / f"{sha}.json").exists(), sha)

    def test_void_removes_the_buttons_every_time(self):
        self.stage("888888888888", V1)
        self.d.say(OWNER, "actually never mind")
        out = cl.void("888888888888", "Owner dropped it")
        self.assertEqual(out["display"], "history")
        self.assertEqual(self.live_buttons(), 0)
        self.assertIn("label", self.d.shape())
        self.assertTrue((self.gw / "voided" / "888888888888.json").exists())

    def test_discord_down_still_kills_the_card(self):
        self.stage("999999999999", V1)

        def boom(*_a, **_k):
            raise OSError("network down")
        cl._http = boom
        out = cl.void("999999999999", "no longer needed")
        self.assertEqual(out["status"], "retired")
        self.assertFalse((self.gw / "pending" / "999999999999.json").exists())
        self.assertTrue((self.gw / "voided" / "999999999999.json").exists())


class ThreadLock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["THREAD_POST_LOCK_DIR"] = self.tmp.name
        os.environ.pop(tl.ENV, None)

    def tearDown(self):
        os.environ.pop("THREAD_POST_LOCK_DIR", None)
        os.environ.pop(tl.ENV, None)
        self.tmp.cleanup()

    def test_second_poster_waits_for_the_first(self):
        order = []

        def poster(name, hold):
            # Each thread opens its own file handle, as two processes do.
            with tl.channel_lock("123", timeout=5) as state:
                order.append((name, "in", state))
                time.sleep(hold)
                order.append((name, "out", state))
        os.environ.pop(tl.ENV, None)
        t1 = threading.Thread(target=poster, args=("card", 0.4))
        t1.start()
        time.sleep(0.1)
        os.environ.pop(tl.ENV, None)   # a different process would not inherit it
        t2 = threading.Thread(target=poster, args=("reply", 0.0))
        t2.start()
        t1.join()
        t2.join()
        self.assertEqual([x[:2] for x in order],
                         [("card", "in"), ("card", "out"), ("reply", "in"), ("reply", "out")])

    def test_never_blocks_past_the_timeout_and_child_inherits(self):
        with tl.channel_lock("456", timeout=1) as outer:
            self.assertEqual(outer, "locked")
            with tl.channel_lock("456", timeout=1) as inner:      # a child of the holder
                self.assertEqual(inner, "inherited")
            held = os.environ.pop(tl.ENV)                          # an unrelated process
            start = time.monotonic()
            with tl.channel_lock("456", timeout=0.5) as other:
                self.assertEqual(other, "unlocked")
            self.assertLess(time.monotonic() - start, 3)
            os.environ[tl.ENV] = held


if __name__ == "__main__":
    unittest.main(verbosity=2)
