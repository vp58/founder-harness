#!/usr/bin/env python3
"""Approve-means-sent regression tests.

When an approved Slack reply includes a PDF, the gate child may stall.
A timeout must trigger visible notification and safe recovery without
duplicate delivery. These tests cover:

  * transient vs policy failure classification
  * automatic retry of a provably-unsent transient failure (same claim, so one
    tap is still at most one delivery), and NO retry when the destination
    shows the message already landed or the failure is a policy block
  * partial stderr (the stalled step) kept on timeout
  * a final transient failure re-arms the send behind a FRESH Approve card that
    becomes the new approval anchor, with a mention so it pushes
  * a text-only success for a send that carried a file is reported loudly
  * the unsent-approvals watchdog finds approved-but-unsent records

Run:
    python3 -m unittest x_System/Assistant/discord-gateway/tests/test_approve_means_sent.py -v
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
GATEWAY = HERE.parent
WATCHER_PATH = GATEWAY / "marker-watcher.py"
WATCHDOG_PATH = GATEWAY / "scripts" / "unsent_watchdog.py"
APPROVER = "000000000000000000"
SHA = "abcdef123456" + "0" * 52


def load_module(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="approve-sent-"))
        w = load_module(f"w_ams_{random.random()}", WATCHER_PATH)
        for attr, sub in (("APPROVALS_DIR", "approvals"), ("PENDING_DIR", "pending"),
                          ("INFLIGHT_DIR", "inflight"), ("COMPLETED_DIR", "completed"),
                          ("FAILED_DIR", "failed"), ("VOIDED_DIR", "voided"),
                          ("PROCESSED_MARKERS_DIR", "processed-markers"), ("LOG_DIR", "logs")):
            setattr(w, attr, self.tmp / sub)
        w.LOG_PATH = w.LOG_DIR / "mw.log"
        w.ensure_dirs()
        w._retry_sleep = lambda s: None
        w.VERIFY_SETTLE_SEC = 0
        w.HEARTBEAT_PATH = self.tmp / "heartbeat.json"
        self.w = w
        self.logger = w.setup_logging()
        self.posts: list[tuple[str, str]] = []
        self.cards: list[tuple[str, str]] = []
        w.post_discord_message = lambda ch, c, t, l: self.posts.append((ch, c)) or True
        w.post_discord_card = lambda ch, c, sha, t, l: self.cards.append((ch, c)) or "999000"
        w.edit_discord_message = lambda *a, **k: True
        w.fetch_message_content = lambda *a, **k: "card"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stage(self, files=None) -> Path:
        pending = {
            "sha_prefix": SHA[:12], "full_sha": SHA, "operation": "slack_post",
            "approver_user_id": APPROVER, "discord_prompt_channel_id": "100000000004934306",
            "discord_prompt_message_id": "100", "created_at": "2026-11-25T20:00:00+00:00",
            "gate_json": "g.json", "approval_json": "a.json", "task": "TH-x",
            "slack": {"channel": "C0EXLFV000", "text": "hi", "thread_ts": "1.2",
                      "token_keychain_account": "slack-user-token", "files": files or []},
        }
        path = self.w.PENDING_DIR / f"{SHA[:12]}.json"
        path.write_text(json.dumps(pending))
        return path

    def marker(self) -> dict:
        return {"channel_id": "100000000004934306", "message_id": "200", "via": "button-click"}


class ClassificationTests(Base):
    def test_timeout_is_transient(self):
        self.assertTrue(self.w.is_transient_failure({"ok": False, "timeout": True}))

    def test_ratelimit_is_transient(self):
        self.assertTrue(self.w.is_transient_failure(
            {"ok": False, "rc": 8, "stdout": "Slack API conversations.history failed: ratelimited"}))

    def test_network_exit_is_transient(self):
        self.assertTrue(self.w.is_transient_failure({"ok": False, "rc": 9, "stdout": ""}))

    def test_hash_mismatch_never_retries(self):
        self.assertFalse(self.w.is_transient_failure(
            {"ok": False, "rc": 5, "stdout": '{"reason": "approval_payload_hash_mismatch", "detail": "timed out"}'}))

    def test_gate_block_never_retries(self):
        self.assertFalse(self.w.is_transient_failure(
            {"ok": False, "rc": 4, "stdout": '{"reason": "consistency_gate_failed"}'}))

    def test_last_phase(self):
        self.assertEqual(self.w._last_phase("[phase] 10:00:00 keychain_token\nnoise\n[phase] 10:00:01 dedupe_check\n"),
                         "10:00:01 dedupe_check")


class GmailVersionWinsTests(Base):
    """When a Gmail edit supersedes a staged message,
    a Discord tap must never send the card's older text."""
    def tap(self, diffs):
        path = self.stage()
        rec = json.loads(path.read_text())
        rec.update(operation="gmail_send", email={"to": "a@example.com", "body": "x"})
        if diffs:
            rec["gmail_mirror_differs"] = {"at": 1, "diffs": diffs}
        path.write_text(json.dumps(rec))
        sent = []
        self.w.execute_send = lambda *a, **k: sent.append(1) or {"ok": True, "stdout": ""}
        self.w.has_destination_confirmation = lambda *a: True
        self.w.finalize = lambda sha, pend, m, res, *a, **k: self.results.append(res)
        self.results = []
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        return sent, self.results[0]

    def test_wording_edit_is_refused(self):
        sent, res = self.tap(["body"])
        self.assertEqual(sent, [])
        self.assertIn("changed this email in Gmail", res["error"])

    def test_match_or_spacing_only_sends_the_approved_text(self):
        for diffs in ([], ["spacing"]):
            sent, res = self.tap(diffs)
            self.assertEqual(sent, [1])


class RetryTests(Base):
    def test_transient_presend_failure_retries_then_sends(self):
        path = self.stage()
        results = [
            {"ok": False, "rc": 9, "stdout": '{"reason": "slack_network_error"}', "stderr": ""},
            {"ok": True, "rc": 0, "slack_ts": "1795.1", "stdout": '{"send_result": {"ts": "1795.1"}}', "stderr": ""},
        ]
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or results[len(calls) - 1]
        self.w.verify_destination = lambda *a, **k: (False, {"detail": "absent"})
        self.w.spawn_slack_verifier = lambda *a, **k: None
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 2)
        self.assertTrue((self.w.COMPLETED_DIR / f"{SHA[:12]}.json").exists())
        self.assertTrue(any("Retrying automatically" in c for _, c in self.posts))

    def test_timeout_retries_only_after_destination_shows_absent(self):
        path = self.stage()
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or {"ok": False, "timeout": True, "error": "stalled"}
        # Destination shows the message already landed: never resend.
        self.w.verify_destination = lambda *a, **k: (True, {"slack_ts": "1795.2"})
        self.w.spawn_slack_verifier = lambda *a, **k: None
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 1)
        self.assertTrue((self.w.COMPLETED_DIR / f"{SHA[:12]}.json").exists())

    def test_unreadable_destination_never_retries(self):
        path = self.stage()
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or {"ok": False, "timeout": True, "error": "stalled"}
        self.w.verify_destination = lambda *a, **k: (None, {"detail": "read failed"})
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 1)
        self.assertTrue((self.w.INFLIGHT_DIR / f"{SHA[:12]}.json").exists())

    def test_policy_block_not_retried_and_not_rearmed(self):
        path = self.stage()
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or {
            "ok": False, "rc": 4, "stdout": '{"reason": "consistency_gate_failed", "detail": "blocked"}', "stderr": ""}
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.cards, [])
        self.assertFalse((self.w.PENDING_DIR / f"{SHA[:12]}.json").exists())
        thread = [c for ch, c in self.posts if ch == "100000000004934306"]
        self.assertTrue(thread and thread[-1].startswith(f"<@{APPROVER}>"))

    def test_exhausted_transient_failure_rearms_behind_fresh_card(self):
        path = self.stage()
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or {"ok": False, "timeout": True, "error": "stalled"}
        self.w.verify_destination = lambda *a, **k: (False, {"detail": "absent"})
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 1 + len(self.w.AUTO_RETRY_BACKOFF_SEC))
        self.assertEqual(len(self.cards), 1)
        self.assertIn(f"<@{APPROVER}>", self.cards[0][1])
        rearmed = json.loads((self.w.PENDING_DIR / f"{SHA[:12]}.json").read_text())
        # The fresh card is the new anchor: the old click (msg 200) is before it.
        self.assertEqual(rearmed["discord_prompt_message_id"], "999000")
        self.assertEqual(rearmed["rearm_count"], 1)
        self.assertTrue((self.w.FAILED_DIR / f"{SHA[:12]}.json").exists())

    def test_rearm_is_capped(self):
        path = self.stage()
        data = json.loads(path.read_text()); data["rearm_count"] = 3; path.write_text(json.dumps(data))
        self.w.execute_send = lambda *a, **k: {"ok": False, "timeout": True, "error": "stalled"}
        self.w.verify_destination = lambda *a, **k: (False, {"detail": "absent"})
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(self.cards, [])
        self.assertFalse((self.w.PENDING_DIR / f"{SHA[:12]}.json").exists())

    def test_text_live_but_file_missing_is_loud(self):
        path = self.stage(files=["/x/receipt.pdf"])
        self.w.execute_send = lambda *a, **k: {"ok": True, "rc": 0, "slack_ts": "1795.3",
                                               "stdout": '{"send_result": {"ts": "1795.3"}}', "stderr": ""}
        self.w.spawn_slack_verifier = lambda *a, **k: None
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertTrue(any("could not confirm the attachment" in c for _, c in self.posts))


class TimeoutEvidenceTests(Base):
    def test_partial_stderr_kept_on_timeout(self):
        cmd = [sys.executable, "-c",
               "import sys,time;sys.stderr.write('[phase] 10:00:00 read_attachments\\n');"
               "sys.stderr.flush();time.sleep(5)"]
        self.w.SLOW_SEND_NOTICE_SEC = 0.3
        out = self.w._run_gate_child(cmd, {}, 1, SHA[:12], {"discord_prompt_channel_id": "1"},
                                     self.logger, "tok")
        self.assertTrue(out["timeout"])
        self.assertEqual(self.w._last_phase(out["stderr"]), "10:00:00 read_attachments")
        self.assertTrue(any("Still sending" in c for _, c in self.posts))


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="watchdog-"))
        wd = load_module(f"wd_{random.random()}", WATCHDOG_PATH)
        for attr in ("PENDING", "INFLIGHT", "COMPLETED", "VOIDED", "FAILED"):
            d = self.tmp / attr.lower(); d.mkdir(); setattr(wd, attr, d)
        wd.ROUTER_LOG = self.tmp / "router.log"
        wd.heal_gateway = lambda *a: None  # never touch the live service from a test
        wd.daemon_alive = lambda *a: (True, "ok")
        wd.HEARTBEAT = self.tmp / "heartbeat.json"
        wd.HEARTBEAT.write_text(json.dumps({"at": time.time()}))
        self.wd = wd

    def test_missing_heartbeat_is_unhealthy(self):
        # A running PID without a readable heartbeat counts as down.
        self.wd.HEARTBEAT.unlink()
        self.assertEqual([p["key"] for p in self.wd.find_problems(time.time())], ["daemon-down"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _failed(self, sha, **pend):
        now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        (self.wd.FAILED / f"{sha}.json").write_text(json.dumps({
            "sha_prefix": sha, "failed_at": now, "reason": "stalled",
            "pending": {"operation": "slack_post", "discord_prompt_channel_id": "77",
                        "slack": {"channel": "C1", "text": "hello"}, **pend}}))

    def test_unsent_flagged(self):
        self._failed("aaaaaaaaaaaa")
        keys = [p["key"] for p in self.wd.find_problems(time.time())]
        self.assertEqual(keys, ["unsent:aaaaaaaaaaaa"])

    def test_rearmed_is_awaiting(self):
        self._failed("bbbbbbbbbbbb")
        (self.wd.PENDING / "bbbbbbbbbbbb.json").write_text(json.dumps({"discord_prompt_channel_id": "77"}))
        keys = [p["key"] for p in self.wd.find_problems(time.time())]
        self.assertEqual(keys, ["awaiting:bbbbbbbbbbbb"])

    def test_completed_or_resolved_cleared(self):
        self._failed("cccccccccccc"); (self.wd.COMPLETED / "cccccccccccc.json").write_text("{}")
        self._failed("dddddddddddd"); (self.wd.FAILED / "dddddddddddd.resolved").write_text("x")
        self.assertEqual(self.wd.find_problems(time.time()), [])

    def test_stale_resolved_does_not_mask_later_failure(self):
        # A .resolved written for an earlier failure on the same sha must never hide
        # a subsequent failure of the restaged card.
        import os
        self._failed("eeeeeeeeeeee")
        r = self.wd.FAILED / "eeeeeeeeeeee.resolved"
        r.write_text("x")
        old = time.time() - 3600
        os.utime(r, (old, old))
        keys = [p["key"] for p in self.wd.find_problems(time.time())]
        self.assertEqual(keys, ["unsent:eeeeeeeeeeee"])

    def test_daemon_down_flagged(self):
        self.wd.daemon_alive = lambda *a: (False, "not loaded")
        self.assertEqual([p["key"] for p in self.wd.find_problems(time.time())], ["daemon-down"])

    def test_click_never_executed(self):
        (self.wd.PENDING / "eeeeeeeeeeee.json").write_text(json.dumps(
            {"discord_prompt_channel_id": "77", "created_at": "2026-01-01T00:00:00+00:00"}))
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
        self.wd.ROUTER_LOG.write_text(f"{ts},1 INFO approve click sha=eeeeeeeeeeee durable-record status=204\n")
        self.assertEqual([p["key"] for p in self.wd.find_problems(time.time())], ["click:eeeeeeeeeeee"])

    def test_lost_click_plain_words_and_errors_only(self):
        """When Discord refuses the tap reply (404), the
        router tells the thread at once, so the watchdog note goes to #errors only,
        in plain words with the next step."""
        (self.wd.PENDING / "0a6fb8a10241.json").write_text(json.dumps(
            {"discord_prompt_channel_id": "77", "created_at": "2026-01-01T00:00:00+00:00",
             "operation": "gmail_send", "email": {"to": "sam@example.com", "subject": "Re: hi"}}))
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
        self.wd.ROUTER_LOG.write_text(
            f"{ts},1 INFO approve click sha=0a6fb8a10241 durable-record status=404 elapsed_ms=6751\n")
        probs = self.wd.find_problems(time.time())
        self.assertEqual([p["key"] for p in probs], ["click:0a6fb8a10241"])
        self.assertEqual(probs[0]["channel"], "")
        self.assertIn("did not go through", probs[0]["text"])
        self.assertIn("Tap Approve on the card again", probs[0]["text"])
        self.assertNotIn("daemon", probs[0]["text"])


    def test_stale_heartbeat_is_daemon_down(self):
        self.wd.HEARTBEAT.write_text(json.dumps({"at": time.time() - 3600}))
        self.assertEqual([p["key"] for p in self.wd.find_problems(time.time())], ["daemon-down"])

    def test_failed_post_is_not_stamped_and_exits_nonzero(self):
        self._failed("ffffffffffff")
        self.wd.STATE = self.tmp / "state.json"
        self.wd.post = lambda ch, text, dry: False
        with mock.patch.object(sys, "argv", ["wd"]):
            rc = self.wd.main()
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(self.wd.STATE.read_text())["last_reported"], {})


class FableFindingTests(Base):
    def test_gmail_ambiguous_timeout_never_retried_or_rearmed(self):
        path = self.stage()
        data = json.loads(path.read_text()); data["operation"] = "gmail_send"
        data["email"] = {"to": "person@example.com", "subject": "s"}; path.write_text(json.dumps(data))
        calls = []
        self.w.execute_send = lambda *a, **k: calls.append(1) or {"ok": False, "timeout": True, "error": "stalled"}
        self.w.verify_destination = lambda *a, **k: (False, {"detail": "absent"})
        self.w.claim_and_execute(SHA[:12], path, self.marker(), self.logger, "tok")
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.cards, [])

    def test_click_on_second_page_is_found(self):
        page1 = [{"id": str(1000 + i), "author": {"id": "1"}, "content": "chat"} for i in range(50)]
        page2 = [{"id": "2000", "author": {"id": APPROVER}, "content": f"send sha:{SHA[:12]}"}]
        pages = {"100": page1, "1049": page2}
        self.w.fetch_channel_messages = lambda ch, tok, after, limit=50: pages.get(after, [])
        msgs = self.w.fetch_all_messages_after("c", "tok", "100")
        self.assertEqual(len(msgs), 51)
        self.assertEqual(msgs[-1]["id"], "2000")

    def test_timeout_kills_grandchildren(self):
        marker_file = self.tmp / "grandchild-ran"
        grandchild = self.tmp / "grandchild.py"
        grandchild.write_text(f"import time\ntime.sleep(3)\nopen({str(marker_file)!r}, 'w').write('x')\n")
        gate = self.tmp / "gate.py"
        gate.write_text(f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, {str(grandchild)!r}])\ntime.sleep(30)\n")
        with self.assertRaises(subprocess.TimeoutExpired):
            self.w._default_gate_run([sys.executable, str(gate)], None, 1)
        time.sleep(4)
        self.assertFalse(marker_file.exists(), "grandchild must die with the gate")


class SlackGateBoundsTests(unittest.TestCase):
    def test_attachment_read_is_bounded(self):
        pwg_path = GATEWAY.parents[1] / "Skills" / "utilities" / "api" / "slack-api" / "scripts" / "post_with_gate.py"
        pwg = load_module(f"pwg_{random.random()}", pwg_path)
        pwg.ATTACHMENT_READ_TIMEOUT_SEC = 0.2
        slow = mock.Mock()
        slow.read_bytes = lambda: time.sleep(2) or b"x"
        with self.assertRaises(pwg.BlockedSend) as ctx:
            pwg._read_bytes_bounded(slow, "/icloud/receipt.pdf")
        self.assertEqual(ctx.exception.exit_code, pwg.EXIT_CONFIG)
        self.assertIn(pwg.EXIT_CONFIG, pwg.PRESEND_EXIT_CODES)


if __name__ == "__main__":
    unittest.main()
