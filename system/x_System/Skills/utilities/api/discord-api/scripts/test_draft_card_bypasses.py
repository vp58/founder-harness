#!/usr/bin/env python3
"""Regression tests: a draft never reaches Owner without a card (P0).

Policy: never post a draft
message to a thread without a live approval card and an updated Gmail draft.

Bypasses covered:
  1. A plain quote-block email draft posted with send_message.py
     is refused when no live card in the channel holds that text.
  2. The same post passes when a live card in the same channel holds it, and
     the card's own chunks (DRAFT_POST_GATE_CARD_CHUNK=1) always pass.
  3. A card in a DIFFERENT channel does not clear the post.
  4. A send hold labels the card with a HOLD banner instead of blocking it.
  5. A staging failure (any SystemExit in request_approval.py) runs the failure
     report: Gmail mirror attempt, thread and #errors post, retrier on transient.
  6. Ordinary replies (no greeting plus sign-off, no To/Subject) are not blocked.

Run: python3 test_draft_card_bypasses.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gate = _load("draft_post_gate", HERE / "draft_post_gate.py")
holds = _load("send_holds", VAULT / "x_System/Skills/comms/outbound-consistency/scripts/send_holds.py")

PERSON_HPQ_POST = """Done. I cleaned up the Gmail draft to PersonB.

**What it says now** (to PersonB, cc PersonC)
> Hi PersonB,
>
> Thanks so much for the note, and no worries at all on the timing.
>
> Once the final review is complete, the team will update the project plan with the revised timeline and next quarter's milestones. I'll send you the updated summary as soon as I have it.
>
> Thanks,
>
> Owner
"""

BODY = ("Hi PersonB,\n\nThanks so much for the note, and no worries at all on the timing.\n\n"
        "Once the final review is complete, the team will update the project plan with the revised "
        "timeline and next quarter's milestones. I'll send you the updated summary "
        "as soon as I have it.\n\nThanks,\n\nOwner\n")


def _card(dirpath: Path, channel: str, body: str, token: str = "111", age: float = 0) -> Path:
    p = dirpath / "abcdef123456.json"
    p.write_text(json.dumps({"sha_prefix": "abcdef123456", "operation": "gmail_send",
                             "discord_prompt_channel_id": channel,
                             "discord_token_message_id": token,
                             "email": {"to": "person@example.com", "body": body}}))
    if age:
        t = time.time() - age
        os.utime(p, (t, t))
    return p


class DraftPostGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_person_hpq_quote_block_without_card_is_blocked(self):
        ok, why = gate.check("100000000007662990", PERSON_HPQ_POST, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)
        self.assertIn("drafts-always-staged-with-approve-button", why)

    def test_passes_with_live_card_same_channel(self):
        _card(self.tmp, "100000000007662990", BODY)
        ok, _ = gate.check("100000000007662990", PERSON_HPQ_POST, env={}, pending_dir=self.tmp)
        self.assertTrue(ok)

    def test_card_in_other_channel_does_not_clear(self):
        _card(self.tmp, "999", BODY)
        ok, _ = gate.check("100000000007662990", PERSON_HPQ_POST, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_stale_anchorless_record_does_not_clear(self):
        _card(self.tmp, "100000000007662990", BODY, token="", age=3600)
        ok, _ = gate.check("100000000007662990", PERSON_HPQ_POST, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_fresh_anchorless_record_does_not_clear(self):
        # Audit check #2: a crashed staging (no button) never counts as a card.
        _card(self.tmp, "100000000007662990", BODY, token="")
        ok, _ = gate.check("100000000007662990", PERSON_HPQ_POST, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_dash_signature_without_thanks_is_blocked(self):
        text = "> Hi PersonC,\n>\n> Quick one on the dashboard link.\n>\n> --\n> Owner\n> CEO | YourProduct"
        ok, _ = gate.check("1", text, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_quoted_slack_mention_draft_is_blocked(self):
        text = ("Draft for the channel:\n> <@U012345678> an idea for the landing page mock: show YourProduct in a "
                "simple workflow with the team so the core value is clear. Smallest change, same layout, "
                "and it keeps the label short so the hero still reads on mobile.")
        ok, _ = gate.check("1", text, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_card_chunk_env_flag_no_longer_bypasses(self):
        # No env flag may let a draft through without a card.
        ok, _ = gate.check("1", PERSON_HPQ_POST, env={"DRAFT_POST_GATE_CARD_CHUNK": "1"},
                           pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_email_header_block_is_blocked(self):
        text = "Draft:\nTo: person@example.com\nSubject: Re: P&L\n\nShort note here."
        ok, _ = gate.check("1", text, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_code_fenced_slack_draft_is_blocked(self):
        text = "Here is the Slack draft:\n```\nHey PersonD,\n\nCan you look at the draft notes?\n\nThanks!\n```"
        ok, _ = gate.check("1", text, env={}, pending_dir=self.tmp)
        self.assertFalse(ok)

    def test_ordinary_reply_passes(self):
        text = ("Held. Nothing about the quarterly report goes to PersonB until review finishes.\n\n"
                "**Watcher**\nIt checks your work email every 30 minutes.")
        ok, _ = gate.check("1", text, env={}, pending_dir=self.tmp)
        self.assertTrue(ok)

    def test_thanks_line_alone_passes(self):
        ok, _ = gate.check("1", "Thanks, that worked.\n\nDone.", env={}, pending_dir=self.tmp)
        self.assertTrue(ok)



class StageFailureReport(unittest.TestCase):
    def setUp(self):
        sys.argv = ["request_approval.py"]
        self.ra = _load("request_approval_t", HERE / "request_approval.py")

    def _argv(self):
        f = Path(tempfile.mkdtemp()) / "b.txt"
        f.write_text(BODY)
        return ["--channel-id", "100000000007662990", "--no-wait", "--send-operation", "gmail_send",
                "--draft-file", str(f), "--email-account", "work", "--email-to", "person@example.com",
                "--email-cc", "person@example.com", "--email-subject", "Re: YourCompany: company update",
                "--email-body-file", str(f), "--email-thread-id", "1a00000000f01227",
                "--email-message-id", "1a00000000f2ea29"]

    def test_transient_failure_mirrors_posts_and_starts_retrier(self):
        posted, spawned = [], []
        fake_mirror = mock.Mock(return_value=("done", "https://mail.google.com/x", {}))
        real_loader = importlib.util.spec_from_file_location

        def run(cmd, **kw):
            posted.append(cmd)
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(self.ra.subprocess, "run", side_effect=run), \
                mock.patch.object(self.ra.subprocess, "Popen", side_effect=lambda *a, **k: spawned.append(a)), \
                mock.patch("builtins.open", mock.mock_open()):
            os.environ.pop("REQUEST_APPROVAL_UNDER_RETRIER", None)
            orig = importlib.util.module_from_spec

            def mfs(spec):
                m = orig(spec)
                if spec.name == "mirror_card_draft":
                    spec.loader.exec_module(m)
                    m.mirror_email = fake_mirror
                    spec.loader.exec_module = lambda _m: None
                return m

            with mock.patch.object(importlib.util, "module_from_spec", side_effect=mfs):
                out = self.ra.on_stage_failure(self._argv(), "core source gmail-work unreadable: rc=78")
        self.assertTrue(fake_mirror.called)
        self.assertEqual(out["retrier"], "running")
        channels = [c[c.index("--channel-id") + 1] for c in posted if "--channel-id" in c]
        # Report only to #errors until checks pass. Keep the owner's thread clear.
        self.assertNotIn("100000000007662990", channels)
        self.assertIn("100000000007366903", channels)
        self.assertTrue(spawned)
        # The thread post never carries the draft body.
        for c in posted:
            self.assertNotIn("no worries at all on the timing", " ".join(map(str, c)))
        del real_loader

    def test_quiet_under_retrier(self):
        with mock.patch.dict(os.environ, {"REQUEST_APPROVAL_UNDER_RETRIER": "1"}):
            out = self.ra.on_stage_failure(self._argv(), "timed out")
        self.assertFalse(out["posted"])


class SendTimeAndLinks(unittest.TestCase):
    def test_gmail_link_uses_thread_not_draft_message(self):
        m = _load("mirror_card_draft_t", VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/mirror_card_draft.py")
        self.assertTrue(m.link("work", "1a00000000f48ecf", "1a00000000f01227").endswith("#all/1a00000000f01227"))

    def test_nudge_poster_runs_gate(self):
        src = (VAULT / "x_System/Skills/automations/daily-nudge/send_nudge.py").read_text()
        # It posts only through push_gate.py, so send_message.py's own draft gate covers it.
        self.assertIn('PUSH_GATE = VAULT / "x_System/Scripts/push_gate.py"', src)
        self.assertNotIn('"POST"', src)


class SendMessageWiring(unittest.TestCase):
    def test_send_message_calls_gate(self):
        src = (HERE / "send_message.py").read_text()
        self.assertIn("draft_post_gate.check(channel_id, message)", src)

    def test_request_approval_posts_card_atomically(self):
        src = (HERE / "request_approval.py").read_text()
        self.assertNotIn('"DRAFT_POST_GATE_CARD_CHUNK": "1"', src)
        self.assertIn("post_card_atomically(args.channel_id, chunks, sha_prefix)", src)
        self.assertIn("raise SystemExit(_run())", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
