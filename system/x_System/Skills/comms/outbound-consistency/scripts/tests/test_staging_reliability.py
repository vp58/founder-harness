#!/usr/bin/env python3
"""Approval card staging reliability (launch-readiness audit).

Staging reliability checks:
  * Do not treat an assistant transcript containing the same unsent draft
    as evidence of delivery.
  * Do not treat the task section "Staged Slack Draft" as evidence of delivery.
  * Retry transient Gmail credential failures (`rc=78 system_credential_unavailable`).
  * a hung non-core source held the whole sweep (no per-source deadline).
  * stage_when_ready stopped on "Prior-context check unavailable" as if it were a veto.
  * cards landing above the worker's reply.
No network: every external call is stubbed.
"""
from __future__ import annotations

import importlib.util as ilu
import json
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
VAULT = SCRIPTS.parents[4]
DISCORD = VAULT / "x_System/Skills/utilities/api/discord-api/scripts"


def load(name: str, path: Path):
    spec = ilu.spec_from_file_location(name, path)
    mod = ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PERSON_KFS_DRAFT = ("Hi PersonR, thanks for the homepage headline note. Let's use 'Sample tagline.' with "
                 "'Meet YourProduct, a helpful tool for your team.' under it, "
                 "and run your launch checks before launch morning.")


class OwnDraftExclusion(unittest.TestCase):
    def setUp(self):
        self.m = load("pcc_rel", SCRIPTS / "prior_context_check.py")
        self.tmp = Path(tempfile.mkdtemp())
        conv = self.tmp / "conv"
        conv.mkdir()
        (self.tmp / "tasks").mkdir()
        (conv / "Launch Checklist.md").write_text(
            "### 2026-11-27 12:10 EST, claude\n\n"
            "The card to PersonR is staged: " + PERSON_KFS_DRAFT + "\n\n"
            "### 2026-11-27 14:15 EST, claude\n\nPersonKFS YourProduct homepage headline launch checks still unsent.\n\n"
            "### 2026-11-27 15:27 EST, user\n\nI confirmed the homepage headline and launch checks with PersonR\n")
        self.m.CONV_DIR = conv
        self.m.TASK_DIR = self.tmp / "tasks"
        self.m.MEMORY_MD = self.tmp / "nope.md"

    def test_own_draft_copy_and_staging_note_dropped_owner_kept(self):
        terms = self.m.fan_out_terms("PersonR", PERSON_KFS_DRAFT, ["homepage", "headline"])
        snippets, log = self.m.vault_context(terms, draft=PERSON_KFS_DRAFT)
        blob = "\n".join(snippets)
        self.assertNotIn("The card to PersonR is staged", blob)
        self.assertNotIn("still unsent", blob)
        self.assertIn("OWNER SAID", blob)  # his own words always reach the judge
        self.assertTrue(any(x.get("own_draft_notes_excluded", 0) >= 1 for x in log))

    def test_proposal_mode_keeps_notes(self):
        terms = self.m.fan_out_terms("PersonR", "PersonR homepage headline launch checks")
        snippets, _ = self.m.vault_context(terms)  # no draft: proposal sweep keeps everything
        self.assertTrue(any("still unsent" in s for s in snippets))

    def test_staged_section_header_is_own_note(self):
        self.assertTrue(self.m.is_own_draft_note("the vendor receipt did come through",
                                                 "Follow Up With PersonI - Staged Slack Draft", set()))
        self.assertFalse(self.m.is_own_draft_note("PersonR said the long title crowds mobile",
                                                  "2026-11-27 claude", set()))
        # loose phrases are not delivery proof
        self.assertTrue(self.m.is_own_draft_note("staged card, message id 123", "claude", set()))


class GmailRetry(unittest.TestCase):
    def test_transient_rc78_then_pass(self):
        m = load("pcc_retry", SCRIPTS / "prior_context_check.py")
        m._gws_sleep = lambda s: None
        calls = {"n": 0}

        def fake_run(cmd, capture_output, text, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                return subprocess.CompletedProcess(cmd, 78, "", "gws unavailable: system_credential_unavailable")
            return subprocess.CompletedProcess(cmd, 0, '{"messages": []}', "")
        m.subprocess.run = fake_run
        self.assertEqual(m._gws("work", ["messages", "list"], {"q": "x"}), {"messages": []})
        self.assertEqual(calls["n"], 2)

    def test_persistent_failure_still_fails_closed(self):
        m = load("pcc_retry2", SCRIPTS / "prior_context_check.py")
        m._gws_sleep = lambda s: None
        m.subprocess.run = lambda cmd, **k: subprocess.CompletedProcess(cmd, 78, "", "denied")
        with self.assertRaises(RuntimeError):
            m._gws("work", ["messages", "list"], {"q": "x"})


class SweepDeadlines(unittest.TestCase):
    def setUp(self):
        self.c = load("cs_rel", SCRIPTS / "context_sources.py")
        self.c.PER_SOURCE_TIMEOUT = 1
        self.c._sweep_sleep = lambda s: None
        self.c.unregistered_skills = lambda: []

    def test_hung_noncore_is_warning_flaky_core_retried(self):
        n = {"k": 0}

        def flaky(t, p, d):
            n["k"] += 1
            if n["k"] == 1:
                raise RuntimeError("rc=78 system_credential_unavailable")
            return ["hit"]
        reg = [{"id": "gmail-work", "label": "G", "core": True, "search": flaky},
               {"id": "drive", "label": "D", "core": False, "search": lambda t, p, d: time.sleep(20)}]
        t0 = time.time()
        r = self.c.sweep(["a"], "", [], registry=reg)
        self.assertLess(time.time() - t0, 8)
        self.assertEqual(r["status"], "pass")
        self.assertTrue(any("drive" in w for w in r["warnings"]))

    def test_hung_core_fails_closed_fast(self):
        reg = [{"id": "attio", "label": "A", "core": True, "search": lambda t, p, d: time.sleep(20)}]
        t0 = time.time()
        r = self.c.sweep(["a"], "", [], registry=reg)
        self.assertLess(time.time() - t0, 8)
        self.assertEqual(r["status"], "unavailable")


class TeamsNeverHangs(unittest.TestCase):
    """Skip Teams during the cooldown window when it is broken so it never hangs operations."""

    def setUp(self):
        import tempfile
        self.c = load("cs_teams", Path(__file__).resolve().parents[1] / "context_sources.py")
        self.td = tempfile.TemporaryDirectory()
        self.c.TEAMS_HEALTH = Path(self.td.name) / "teams_health.json"
        self.c.TEAMS_TIMEOUT = 1

    def tearDown(self):
        self.td.cleanup()

    def test_teams_is_not_core(self):
        teams = [s for s in self.c.BUILTIN + self.c.load_registry() if s["id"] == "teams"]
        self.assertTrue(teams and not any(s.get("core") for s in teams))

    def test_hung_teams_times_out_then_skips_fast(self):
        self.c._teams_search = lambda t, p, d: time.sleep(10)
        t0 = time.time()
        with self.assertRaises(RuntimeError):
            self.c._teams(["a"], "", [])
        self.assertLess(time.time() - t0, 3)
        self.c._teams_search = lambda t, p, d: self.fail("broken Teams was called again inside the skip window")
        t0 = time.time()
        with self.assertRaises(RuntimeError) as cm:
            self.c._teams(["a"], "", [])
        self.assertLess(time.time() - t0, 0.5)
        self.assertIn("skipped", str(cm.exception))

    def test_broken_teams_sweep_passes_with_warning(self):
        self.c._teams_search = lambda t, p, d: (_ for _ in ()).throw(RuntimeError("graph_refresh_rejected"))
        reg = [s for s in self.c.BUILTIN + self.c.load_registry() if s["id"] == "teams"]
        r = self.c.sweep(["a"], "", [], registry=reg)
        self.assertEqual(r["status"], "pass")
        self.assertTrue(any(w.startswith("Teams unchecked") for w in r["warnings"]))


class RetrierClassification(unittest.TestCase):
    def test_core_source_errors_are_transient(self):
        s = load("swr", DISCORD / "stage_when_ready.py")
        for msg in ("Prior-context check unavailable (fail closed): core source gmail-work unreadable: rc=78",
                    "core source teams unreadable: no answer within 75s"):
            self.assertTrue(any(t in msg for t in s.TRANSIENT), msg)
        self.assertFalse(any(t in "Draft repeats what this person already has" for t in s.TRANSIENT))


class CardToBottom(unittest.TestCase):
    def test_only_fresh_unclaimed_older_cards_move(self):
        c = load("ctb", DISCORD / "card_to_bottom.py")
        tmp = Path(tempfile.mkdtemp())
        c.PENDING = tmp
        failed = tmp / "failed"
        failed.mkdir()
        c.DONE_DIRS = [failed]
        now = datetime.now(timezone.utc).isoformat()
        recs = {
            "aaaaaaaaaaaa": {"discord_prompt_message_ids": ["100", "101"], "created_at": now},
            "bbbbbbbbbbbb": {"discord_prompt_message_ids": ["100"], "created_at": "2026-01-01T00:00:00+00:00"},
            "cccccccccccc": {"discord_prompt_message_ids": ["300"], "created_at": now},
            "dddddddddddd": {"discord_prompt_message_ids": ["100"], "created_at": now, "claimed_at": now},
            "eeeeeeeeeeee": {"discord_prompt_message_ids": ["100"], "created_at": now},
        }
        for sha, d in recs.items():
            (tmp / f"{sha}.json").write_text(json.dumps({"sha_prefix": sha, "discord_prompt_channel_id": "5", **d}))
        (tmp / "aaaaaaaaaaaa.gate.json").write_text("{}")
        (failed / "eeeeeeeeeeee.json").write_text("{}")  # failed AFTER staging: settled
        self.assertEqual([p.stem for p, _ in c.candidates("5", 200)], ["aaaaaaaaaaaa"])


if __name__ == "__main__":
    unittest.main()
