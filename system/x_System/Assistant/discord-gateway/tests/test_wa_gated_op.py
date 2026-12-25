#!/usr/bin/env python3
"""whatsapp_send: the gated WhatsApp operation.

Proves, without sending anything real:
  * the daemon builds the exact wa_send_gated.py argv (exact JID, full sha,
    group flag only when staged) and runs it with THE_SYSTEM_DISCORD_APPROVED=1;
  * the daemon reads the message id back as the sent proof, labels the
    destination, treats rc=2 as refused-before-send and never auto-retries an
    ambiguous WhatsApp result;
  * the gate refuses a wrong sha, a group without the flag, the linked account
    itself, a chat not in the store, a burst over the pacing caps, a repeat of
    the same text, an em dash, and any real send outside the daemon;
  * request_approval.py refuses an ambiguous name and builds the payload;
  * card_lifecycle keys one live card per WhatsApp chat.
"""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
import logging
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
GATEWAY = HERE.parent
VAULT = GATEWAY.parents[2]
WATCHER = GATEWAY / "marker-watcher.py"
GATE = VAULT / "x_System/Skills/utilities/api/whatsapp-api/scripts/wa_send_gated.py"
RA = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/request_approval.py"
LIFECYCLE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/card_lifecycle.py"

JID = "10000000001@s.whatsapp.net"
SELF = "10000000002@s.whatsapp.net"
STRANGER = "10000000003@s.whatsapp.net"
GROUP = "100000000000000001@g.us"
TEXT = "Hey, landed. Talk tomorrow?"
SHA = hashlib.sha256(TEXT.encode()).hexdigest()


def load(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(f"{name}_{random.random()}", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def pending(**wa) -> dict:
    return {"operation": "whatsapp_send", "full_sha": SHA, "sha_prefix": SHA[:12],
            "discord_prompt_channel_id": "1", "whatsapp": {"chat_jid": JID, "chat_name": "Sam",
                                                           "text": TEXT, **wa}}


class Daemon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = load("mw_wa", WATCHER)

    def test_argv_is_exact(self):
        cmd = self.w.build_whatsapp_send_cmd(pending(), {})
        self.assertEqual(Path(cmd[1]).name, "wa_send_gated.py")
        self.assertEqual(cmd[cmd.index("--chat") + 1], JID)
        self.assertEqual(cmd[cmd.index("--message") + 1], TEXT)
        self.assertEqual(cmd[cmd.index("--approval-sha") + 1], SHA)
        self.assertNotIn("--allow-group", cmd)
        self.assertIn("--allow-group", self.w.build_whatsapp_send_cmd(pending(allow_group=True), {}))

    def test_result_and_labels(self):
        out = 'noise\n{"ok": true, "id": "3EB0ABC", "chat": "%s"}\n' % JID
        self.assertEqual(self.w.parse_whatsapp_send_result(out)["id"], "3EB0ABC")
        self.assertEqual(self.w.parse_whatsapp_send_result('{"ok": false}'), {})
        self.assertIn("WhatsApp to Sam", self.w.destination_label(pending()))
        self.assertTrue(self.w.is_presend_failure(pending(), {"rc": 2}))
        self.assertFalse(self.w.is_presend_failure(pending(), {"rc": 3}))
        self.assertFalse(self.w.is_presend_failure(pending(), {"rc": 2, "timeout": True}))

    def test_missing_sender_never_counts_as_sent(self):
        with tempfile.TemporaryDirectory() as td:
            self.w.WA_SEND = Path(td, "not-installed.py")
            res = self.w.execute_send(SHA[:12], {}, pending(), logging.getLogger("t"), "", timeout_sec=30)
        self.assertFalse(res.get("ok"), res)
        self.assertFalse(res.get("whatsapp_message_id"), res)

    def test_execute_send_runs_gate_with_daemon_env(self):
        with tempfile.TemporaryDirectory() as td:
            stub = Path(td, "wa_send_gated.py")
            env_dump = Path(td, "env.json")
            stub.write_text(
                "import json, os, sys\n"
                f"open({str(env_dump)!r}, 'w').write(json.dumps({{'approved': os.environ.get('THE_SYSTEM_DISCORD_APPROVED'), 'argv': sys.argv[1:]}}))\n"
                "print(json.dumps({'ok': True, 'id': '3EB0STUB', 'chat': sys.argv[2]}))\n")
            self.w.WA_SEND = stub
            res = self.w.execute_send(SHA[:12], {}, pending(), logging.getLogger("t"), "", timeout_sec=30)
            self.assertTrue(res.get("ok"), res)
            self.assertEqual(res.get("whatsapp_message_id"), "3EB0STUB")
            dumped = json.loads(env_dump.read_text())
            self.assertEqual(dumped["approved"], "1")
            self.assertEqual(dumped["argv"][dumped["argv"].index("--approval-sha") + 1], SHA)


@unittest.skipUnless(GATE.is_file(), "the WhatsApp sender is not installed")
class Gate(unittest.TestCase):
    def setUp(self):
        self.g = load("wa_gate", GATE)
        self.td = tempfile.TemporaryDirectory()
        self.g.LEDGER = Path(self.td.name, "ledger.jsonl")
        self.chats = {JID: {"name": "Sam", "kind": "dm"}, GROUP: {"name": "Fam", "kind": "group"}}

        def fake(args, read_only=True, timeout=60):
            if args[0] == "doctor":
                return {"success": True, "data": {"authenticated": True, "session_revoked": False,
                                                  "linked_jid": SELF}}
            if args[:2] == ["chats", "show"]:
                jid = args[3]
                return {"success": jid in self.chats, "data": self.chats.get(jid)}
            raise AssertionError(args)
        self.g._wacli_json = fake

    def tearDown(self):
        self.td.cleanup()

    def check(self, chat=JID, text=TEXT, sha=SHA[:12], group=False):
        return self.g.check(chat, text, sha, group)[0]

    def test_pass(self):
        self.assertEqual(self.check(), "")

    def test_refusals(self):
        self.assertIn("does not match", self.check(sha="0" * 12))
        self.assertIn("12 to 64", self.check(sha="abc"))
        self.assertIn("exact person or group JID", self.check(chat="Sam"))
        self.assertIn("group chat", self.check(chat=GROUP, sha=SHA[:12]))
        self.assertEqual(self.check(chat=GROUP, group=True), "")
        self.assertIn("linked account", self.check(chat=SELF))
        self.assertIn("never to a stranger", self.check(chat=STRANGER))
        product_text = "Hi \u2014 there"
        self.assertIn("dash", self.check(text=product_text, sha=hashlib.sha256(product_text.encode()).hexdigest()))

    def test_pacing_and_duplicates(self):
        # The 30s gap is a queue wait, never a refusal. A repeat
        # of the same text to the same chat is still refused.
        self.g.record(JID, SHA, "id1")
        self.assertIn("duplicate", self.check())
        self.assertGreater(self.g.gap_wait(), 0)
        rows = [json.dumps({"ts": time.time() - 120, "chat": JID, "sha": SHA, "id": "x"})]
        self.g.LEDGER.write_text("\n".join(rows) + "\n")
        self.assertIn("duplicate", self.check())
        rows = [json.dumps({"ts": time.time() - 120 - i, "chat": f"{i}@s.whatsapp.net", "sha": "s", "id": "x"})
                for i in range(15)]
        self.g.LEDGER.write_text("\n".join(rows) + "\n")
        self.assertIn("cap 15", self.check())

    def test_real_send_needs_daemon(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("THE_SYSTEM_DISCORD_APPROVED", None)
            with mock.patch.object(self.g.subprocess, "run", side_effect=AssertionError("must not send")):
                rc = self.g.main(["--chat", JID, "--message", TEXT, "--approval-sha", SHA])
        self.assertEqual(rc, 2)

    def test_validate_only_never_sends(self):
        with mock.patch.object(self.g.subprocess, "run", side_effect=AssertionError("must not send")):
            rc = self.g.main(["--chat", JID, "--message", TEXT, "--approval-sha", SHA, "--validate-only"])
        self.assertEqual(rc, 0)


class Staging(unittest.TestCase):
    def test_ambiguous_name_refused_and_payload(self):
        ra = load("ra_wa", RA)
        amb = mock.Mock(returncode=0, stdout=json.dumps({"status": "ambiguous", "chat": None, "lookalikes": [
            {"name": "Sam A", "jid": "person@example.com", "kind": "dm"},
            {"name": "Sam B", "jid": "person@example.com", "kind": "dm"}]}), stderr="")
        with mock.patch.object(ra.subprocess, "run", return_value=amb):
            with self.assertRaises(SystemExit) as cm:
                ra.resolve_whatsapp_chat("Sam")
        self.assertIn("ambiguous", str(cm.exception))
        uniq = mock.Mock(returncode=0, stdout=json.dumps({"status": "unique", "chat": {"jid": JID, "name": "Sam"},
                                                          "lookalikes": []}), stderr="")
        with mock.patch.object(ra.subprocess, "run", return_value=uniq):
            self.assertEqual(ra.resolve_whatsapp_chat("Sam"), (JID, "Sam"))


class Lifecycle(unittest.TestCase):
    def test_one_card_per_chat(self):
        cl = load("cl_wa", LIFECYCLE)
        self.assertEqual(cl.intent_key(pending()), (f"whatsapp|{JID}", True))
        self.assertEqual(cl.draft_text(pending()), TEXT)


if __name__ == "__main__":
    unittest.main()
