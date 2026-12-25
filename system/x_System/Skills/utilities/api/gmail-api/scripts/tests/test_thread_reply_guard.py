"""Hard rule: replies are always nested in the original thread."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import create_html_draft as c  # noqa: E402

c._SELF_ADDRS = {"you@company.example"}      # the made-up owner in these tests


def make_lister(messages):
    """messages: list of (id, threadId, headers dict)."""
    by_id = {m[0]: m for m in messages}

    def lister(account, args):
        params = json.loads(args[args.index("--params") + 1])
        if args[:2] == ["messages", "list"]:
            q = params["q"]
            addr = q.split("from:")[1].split(" ")[0]
            hits = [m for m in messages
                    if addr in (m[2].get("From", "") + m[2].get("To", "") + m[2].get("Cc", "")).lower()]
            return {"messages": [{"id": m[0], "threadId": m[1]} for m in hits]}
        if args[:2] == ["messages", "get"]:
            m = by_id[params["id"]]
            return {"id": m[0], "threadId": m[1],
                    "payload": {"headers": [{"name": k, "value": v} for k, v in m[2].items()]}}
        if args[:2] == ["threads", "get"]:
            return {"messages": [{"payload": {"headers": [{"name": k, "value": v} for k, v in m[2].items()]}}
                                 for m in messages if m[1] == params["id"]]}
        raise AssertionError(args)
    return lister


DIRECT = [("m1", "t1", {"From": "Ann <ann@customer.example>", "To": "you@company.example", "Subject": "Question"})]
GROUP_ONLY = [
    ("g1", "tg", {"From": "Org <org@group.example>", "To": "a@group.example, ann@customer.example, you@company.example",
                  "Subject": "Re: Core group next steps"}),
    ("c1", "tc", {"From": "Org <org@group.example>", "To": "ann@customer.example", "Subject": "Invitation: Dinner @ Tue"}),
    ("b1", "tb", {"From": "Ann <ann@customer.example>", "To": "you@company.example", "Subject": "News",
                  "List-Unsubscribe": "<mailto:u@customer.example>"}),
    ("r1", "tr", {"From": "Ann <ann@customer.example>", "To": "you@company.example",
                  "Cc": "j@group.example, k@one.example, l@two.example", "Subject": "Re: Moving the core group meeting"}),
]


class ThreadGuardTests(unittest.TestCase):
    def test_unthreaded_reply_to_direct_contact_is_blocked(self):
        r = c.thread_reply_guard("work", "ann@customer.example", "", "", lister=make_lister(DIRECT))
        self.assertIn("UNTHREADED REPLY BLOCKED", r)

    def test_threaded_reply_passes(self):
        self.assertEqual(c.thread_reply_guard("work", "ann@customer.example", "t1", "m1", lister=make_lister(DIRECT)), "")

    def test_wrong_thread_blocked(self):
        self.assertIn("WRONG THREAD", c.thread_reply_guard("work", "ann@customer.example", "tz", "mz", lister=make_lister(DIRECT)))

    def test_missing_in_reply_to_blocked(self):
        self.assertIn("IN-REPLY-TO MISSING", c.thread_reply_guard("work", "ann@customer.example", "t1", "", lister=make_lister(DIRECT)))

    def test_documented_reason_allows_new_thread(self):
        self.assertEqual(c.thread_reply_guard("work", "ann@customer.example", "", "", "Owner asked for a new topic",
                                              lister=make_lister(DIRECT)), "")

    def test_group_calendar_and_bulk_only_history_allows_new_thread(self):
        self.assertEqual(c.thread_reply_guard("work", "ann@customer.example", "", "", lister=make_lister(GROUP_ONLY)), "")

    def test_we_wrote_to_them_counts_as_direct(self):
        msgs = [("s1", "ts", {"From": "the owner <you@company.example>", "To": "ann@customer.example", "Subject": "Hi"})]
        self.assertIn("UNTHREADED", c.thread_reply_guard("work", "ann@customer.example", "", "", lister=make_lister(msgs)))

    def test_unreadable_history_fails_closed(self):
        self.assertIn("FAIL CLOSED", c.thread_reply_guard("work", "ann@customer.example", "", "", lister=lambda a, b: None))

    def test_blocks_to_text_uses_values_not_keys(self):
        blocks, _ = c.split_body_file("Hello there.\n\nLook:\nhttps://a.com")
        self.assertEqual(c.blocks_to_text(blocks), "Hello there.\n\nLook:\nhttps://a.com")


class BulkThreadTests(unittest.TestCase):
    def _thread(self, extra_from_human):
        msgs = [{"labelIds": ["INBOX"], "payload": {"headers": [
            {"name": "From", "value": "'PersonF' via YourProduct <team@product.example>"},
            {"name": "List-Unsubscribe", "value": "<mailto:u@x>"}]}}]
        if extra_from_human:
            msgs.insert(0, {"labelIds": ["INBOX"], "payload": {"headers": [
                {"name": "From", "value": "Alex <person@example.com>"}, {"name": "Subject", "value": "Follow-up"}]}})

        def fake(account, args):
            if args[:2] == ["messages", "list"]:
                return {"messages": []}
            if args[:2] == ["threads", "get"]:
                return {"messages": msgs}
            return {}
        return fake

    def test_bulk_thread_allows_reply_to_human_sender(self):
        orig = c._gws_json
        try:
            c._gws_json = self._thread(True)
            self.assertEqual(c.predraft_history_gate("work", ["person@example.com"], "t", "Hi Alex"), "")
            c._gws_json = self._thread(False)
            self.assertIn("BULK", c.predraft_history_gate("work", ["person@example.com"], "t", "Hi Alex"))
        finally:
            c._gws_json = orig


if __name__ == "__main__":
    unittest.main()
