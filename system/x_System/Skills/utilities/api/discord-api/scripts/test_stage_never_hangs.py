#!/usr/bin/env python3
"""Card staging never hangs, and the retrier is bounded and visible.

Incident: an email's Approve card never staged. A
check inside request_approval.py ran with no time limit, the retrier killed each try at its
10 minute timer, logged only "attempt timed out", and tried again at a fixed interval for two
hours. Nothing said which step was stuck, and the killed tries left their model judges running.

These tests replay that shape with stand-ins: a check that never returns, a staging run that
never returns, and a staging run that fails with a "could not check" error every time.
Run: python3 test_stage_never_hangs.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_never_hangs", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class BoundedChecks(unittest.TestCase):
    def setUp(self):
        self.ra = load("request_approval")
        self.ra._STAGE["t0"] = time.monotonic()

    def test_a_check_that_never_returns_is_cut_at_its_limit(self):
        t0 = time.time()
        state, why = self.ra.run_bounded("employment", lambda: time.sleep(60), 0.5)
        self.assertLess(time.time() - t0, 3)
        self.assertEqual(state, "timeout")
        self.assertIn("timed out", why)

    def test_a_fast_check_passes_its_value_through(self):
        self.assertEqual(self.ra.run_bounded("relationship", lambda: {"ok": True}, 5), ("ok", {"ok": True}))

    def test_an_error_inside_the_check_reaches_the_callers_own_handler(self):
        with self.assertRaises(ValueError):
            self.ra.run_bounded("employment", lambda: (_ for _ in ()).throw(ValueError("ledger unreadable")), 5)

    def test_a_used_up_budget_skips_the_check_and_says_so(self):
        self.ra._STAGE["t0"] = time.monotonic() - self.ra.STAGE_BUDGET_SEC  # budget gone
        ran = []
        state, why = self.ra.run_bounded("provenance", lambda: ran.append(1), 240)
        self.assertEqual(state, "skipped")
        self.assertEqual(ran, [])
        self.assertIn("timed out", why)  # the retrier reads this as "could not check"

    def test_a_gate_past_its_limit_is_killed_with_everything_it_started(self):
        with tempfile.TemporaryDirectory() as t:
            pidfile = Path(t) / "grandchild.pid"
            child = ("import subprocess, sys, time; "
                     "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)']); "
                     f"open({str(pidfile)!r}, 'w').write(str(p.pid)); time.sleep(120)")
            t0 = time.time()
            with self.assertRaises(subprocess.TimeoutExpired):
                self.ra.run_group([sys.executable, "-c", child], 2)
            self.assertLess(time.time() - t0, 15)
            pid = int(pidfile.read_text())
            for _ in range(50):
                if not alive(pid):
                    break
                time.sleep(0.1)
            self.assertFalse(alive(pid), "the gate's own child process must not be left running")

    def test_preflight_timeout_is_a_clear_timed_out_error(self):
        class FakeDaemon:
            @staticmethod
            def build_send_with_gate_cmd(payload, _):
                return [sys.executable, "-c", "import time, sys; time.sleep(120)", "--"]
        self.ra._load_module = lambda name, path: FakeDaemon
        with self.assertRaises(SystemExit) as cm:
            self.ra.preflight_validate({"operation": "gmail_send"}, timeout=1)
        self.assertIn("timed out", str(cm.exception))

    def test_every_step_lands_in_the_trace_file(self):
        with tempfile.TemporaryDirectory() as t:
            os.environ["STAGE_TRACE_FILE"] = str(Path(t) / "trace.jsonl")
            try:
                self.ra.run_bounded("employment", lambda: 1, 5)
                self.ra._stage_trace("preflight")
            finally:
                del os.environ["STAGE_TRACE_FILE"]
            steps = [json.loads(ln)["step"] for ln in (Path(t) / "trace.jsonl").read_text().splitlines()]
            self.assertEqual(steps, ["employment", "preflight"])


class Retrier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.swr = load("stage_when_ready")
        self.swr.FINAL_DIR = t / "final"
        self.swr.PENDING = t / "pending"
        self.posts = []
        self.swr._post = lambda channel, text: self.posts.append((channel, text)) or True
        self.swr._hand_back_to_worker = lambda *a, **k: False
        self.body = t / "body.txt"
        self.body.write_text("Hi Captain Example,\n\nHave the imaginary mooncakes been packed?\n\nThanks,\nOwner\n")
        self.lock = t / "stage.lock"
        self.args = ["--channel-id", "111", "--no-wait", "--send-operation", "gmail_send",
                     "--draft-file", str(self.body), "--email-body-file", str(self.body),
                     "--email-to", "person@example.com", "--email-subject", "Re: Example topic",
                     "--email-thread-id", "1a00000000f4d9e4", "--target", "person@example.com"]

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *opts):
        old = sys.argv
        sys.argv = ["stage_when_ready.py", "--lock", str(self.lock), *opts, "--", *self.args]
        try:
            return self.swr.main()
        finally:
            sys.argv = old

    def sha(self):
        return self.swr._draft_sha(self.args)

    def test_email_cards_share_the_staging_scripts_own_sha(self):
        want = hashlib.sha256(("person@example.com\nRe: Example topic\n" + self.body.read_text()
                               + "\n1a00000000f4d9e4").encode()).hexdigest()
        self.assertEqual(self.sha(), want)
        # So an email card that is already live ends the loop without a second card.
        self.swr.PENDING.mkdir()
        (self.swr.PENDING / f"{want[:12]}.json").write_text(json.dumps({"discord_token_message_id": "9"}))
        self.swr._run_attempt = lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not stage again"))
        self.assertEqual(self.run_main(), 0)

    def test_tonights_sequence_waits_grow_then_stop(self):
        """Every try fails with "could not check": waits grow by half up to the cap, the number
        of tries is bounded, the thread gets one note, and the status file says gave up."""
        pauses = []
        self.swr.time.sleep = lambda s: pauses.append(round(s))
        self.swr._run_attempt = lambda cmd, timeout, env, trace: (
            124, "attempt timed out after 600s in step prior_context:vault for person@example.com")
        rc = self.run_main("--interval", "120", "--max-interval", "900", "--max-attempts", "8", "--max-minutes", "600")
        self.assertEqual(rc, 1)
        self.assertEqual(pauses, [120, 180, 270, 405, 608, 900, 900])
        st = json.loads((self.swr.FINAL_DIR / f"{self.sha()[:12]}.status.json").read_text())
        self.assertEqual((st["state"], st["attempt"], st["max_attempts"]), ("gave_up", 8, 8))
        self.assertIn("prior_context:vault", st["last_error"])
        thread_notes = [p for p in self.posts if p[0] == "111"]
        self.assertEqual(len(thread_notes), 1, "one consolidated note in the thread, never one per try")
        self.assertNotIn("Is the form ready", thread_notes[0][1], "never the draft body")

    def test_a_staged_card_ends_the_loop_and_shows_as_staged(self):
        seen_env = {}

        def attempt(cmd, timeout, env, trace):
            seen_env.update(env)
            return 0, '{"status": "staged"}'
        self.swr._run_attempt = attempt
        self.assertEqual(self.run_main("--attempt-timeout", "780"), 0)
        st = json.loads((self.swr.FINAL_DIR / f"{self.sha()[:12]}.status.json").read_text())
        self.assertEqual(st["state"], "staged")
        self.assertEqual(self.posts, [], "a passing card posts nothing else")
        # The staging run is told to finish before the kill timer, and where to trace.
        self.assertEqual(seen_env["STAGE_BUDGET_SEC"], "600")
        self.assertTrue(seen_env["STAGE_TRACE_FILE"].endswith(".trace.jsonl"))
        self.assertEqual(seen_env["REQUEST_APPROVAL_UNDER_RETRIER"], "1")

    def test_a_hung_try_is_killed_with_its_children_and_names_its_step(self):
        t = Path(self.tmp.name)
        pidfile = t / "grandchild.pid"
        trace = t / "trace.jsonl"
        fake = t / "fake_request.py"
        fake.write_text(
            "import json, os, subprocess, sys, time\n"
            "open(os.environ['STAGE_TRACE_FILE'], 'a').write(json.dumps({'step': 'prior_context:judge', "
            "'addr': 'person@example.com'}) + '\\n')\n"
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            f"open({str(pidfile)!r}, 'w').write(str(p.pid))\n"
            "time.sleep(120)\n")
        env = {**os.environ, "STAGE_TRACE_FILE": str(trace)}
        t0 = time.time()
        rc, out = self.swr._run_attempt([sys.executable, str(fake)], 3, env, trace)
        self.assertLess(time.time() - t0, 20)
        self.assertEqual(rc, 124)
        self.assertIn("timed out", out)  # stays a "could not check" error for the loop
        self.assertIn("in step prior_context:judge for person@example.com", out)
        pid = int(pidfile.read_text())
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
        self.assertFalse(alive(pid), "a killed try must not leave its model judge running")

    def test_status_lists_retriers_and_flags_a_dead_one(self):
        self.swr._write_status("a" * 64, sha="a" * 12, channel="111", what="email to x", pid=os.getpid(),
                               state="waiting", attempt=2, max_attempts=12, next_try_at=time.time() + 60)
        self.swr._write_status("b" * 64, sha="b" * 12, channel="222", what="email to y", pid=999999,
                               state="trying", attempt=1, max_attempts=12)
        rows = {r["sha"]: r for r in self.swr.status_rows()}
        self.assertEqual(rows["a" * 12]["state"], "waiting")
        self.assertEqual(rows["b" * 12]["state"], "dead", "a retrier whose process is gone is shown as dead")
        self.assertEqual(self.swr.print_status(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
