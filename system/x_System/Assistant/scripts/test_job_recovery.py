#!/usr/bin/env python3
"""Isolated regression fixtures; no providers, credentials or production jobs."""
import datetime as dt
import errno
import json
import subprocess
import unittest
from unittest.mock import Mock, patch

import job_recovery as recovery


class FailureClassificationTests(unittest.TestCase):
    def classify(self, stderr, code=1, **kwargs):
        return recovery.classify_failure(code, stderr=stderr, backend="codex", **kwargs)

    def test_quota_prose_and_warning_are_not_authoritative(self):
        for text in ("approaching usage limit", "429", "Claude usage limit reached",
                     "You've hit your usage limit", "ERROR: You've hit your usage limit.",
                     'Read this example: "Error: Authentication failed"',
                     "ERROR: claude usage limit reached\nError: Authentication failed"):
            with self.subTest(text=text):
                self.assertEqual(self.classify(text)["cause"], "unknown")

    def test_current_auth_error_does_not_inherit_prior_quota(self):
        # There is deliberately no log/history argument or stdout argument.
        prior = self.classify("ERROR: You've hit your usage limit.")
        current = self.classify("Error: Authentication failed")
        self.assertEqual(prior["cause"], "unknown")
        self.assertEqual(current["cause"], "auth_unavailable")
        self.assertEqual(recovery.decide(current, allowed_fallback=True)["action"], "stop")

    def test_provider_codes_disambiguate_http_429(self):
        for code, expected in (("insufficient_quota", "quota_exhausted"),
                               ("rate_limit_exceeded", "throttled"),
                               ("invalid_api_key", "auth_unavailable")):
            with self.subTest(code=code):
                result = self.classify("arbitrary", provider={"http_status": 429, "error_code": code})
                self.assertEqual(result["cause"], expected)

    def test_generic_transport_codes(self):
        for status, expected in ((401, "auth_unavailable"), (403, "permission_denied"),
                                 (429, "throttled"), (503, "transient_transport"),
                                 (400, "unknown"), (404, "unknown"), (413, "unknown")):
            with self.subTest(status=status):
                self.assertEqual(self.classify("", provider={"status": status})["cause"], expected)

    def test_provider_metadata_is_whitelisted(self):
        result = self.classify("token secret body", provider={
            "status": 429, "error_code": "insufficient_quota", "dependency": "model:subscription",
            "retry_after": "120", "reset_at": "2030-01-01T00:00:00Z",
            "token": "SECRET", "body": "SECRET", "repair_command": "delete all files",
            "classification_source": "SECRET"})
        self.assertEqual(result["dependency"], "model:subscription")
        self.assertEqual(result["retry_after_seconds"], 120)
        self.assertIsInstance(result["reset_at"], float)
        self.assertNotIn("SECRET", json.dumps(result))
        self.assertNotIn("stderr", result)

    def test_malformed_provider_metadata_is_ignored(self):
        for provider in ([], "auth_unavailable", True, {"status": True},
                         {"status": "401", "error_code": []},
                         {"error_code": "Error: Authentication failed"}):
            with self.subTest(provider=provider):
                self.assertEqual(self.classify("", provider=provider)["cause"], "unknown")
        result = self.classify("", provider={"status": 429, "dependency": "secret value\ncommand",
                                            "retry_after": "NaN", "reset_at": float("inf")})
        self.assertNotIn("dependency", result)
        self.assertNotIn("retry_after_seconds", result)
        self.assertNotIn("reset_at", result)

    def test_context_budget_and_backend_missing_diagnostics(self):
        for text, expected in (("Error: Reached max turns (100)", "budget_exhausted"),
                               ("ERROR: Context length exceeded", "context_exhausted"),
                               ("codex.sh: no executable codex binary found", "backend_missing")):
            with self.subTest(text=text):
                result = self.classify(text)
                self.assertEqual(result["cause"], expected)
                self.assertEqual(recovery.decide(result)["action"],
                                 "stop" if expected == "budget_exhausted" else "reconcile_only")

    def test_watchdog_and_signals_never_claim_clean_start(self):
        self.assertEqual(self.classify("", code=124)["cause"], "unknown")
        self.assertEqual(self.classify("", code=124, watchdog=True)["cause"], "interrupted")
        for code in (130, 137, 143):
            result = self.classify("", code=code)
            self.assertEqual(result["cause"], "interrupted")
            self.assertEqual(recovery.decide(result, allowed_fallback=True)["action"], "reconcile_only")

    def test_successful_exit_does_not_turn_diagnostics_into_failure(self):
        for code in (0, 3):
            self.assertEqual(self.classify("Error: Authentication failed", code=code)["cause"], "unknown")

    def test_exit_127_alone_cannot_prove_backend_never_started(self):
        self.assertEqual(self.classify("", code=127)["cause"], "unknown")

    def test_diagnostics_must_be_anchored_and_bounded(self):
        for text in ("The tool said: Error: Authentication failed",
                     "Error: Authentication failed\nHere are my findings.",
                     "Error: Authentication failed" + " " * 65536):
            self.assertEqual(self.classify(text)["cause"], "unknown")

    def test_policy_gates_preserved(self):
        for code in ("policy_refusal", "approval_required", "policy_blocked"):
            result = self.classify("", provider={"error_code": code})
            self.assertEqual(result["cause"], "permission_denied")
            self.assertIs(result["policy_gate"], True)
            self.assertEqual(recovery.decide(result, effects="not_started", allowed_fallback=True)["action"], "stop")

    def test_malformed_scalars_stay_unknown(self):
        for value in (None, [], {}, True, "secret"):
            with self.subTest(value=value):
                result = recovery.classify_failure(value, phase=value, backend=value, stderr=value)
                self.assertEqual(result["cause"], "unknown")


class RecoveryDecisionTests(unittest.TestCase):
    def decision(self, cause, effects="read_only", **kwargs):
        return recovery.decide({"cause": cause}, effects=effects, **kwargs)["action"]

    def test_transient_read_retries(self):
        for cause in ("transient_transport", "throttled"):
            self.assertEqual(self.decision(cause), "retry_read")

    def test_unknown_and_write_effects_never_replay(self):
        for cause in recovery.CAUSES - {"auth_unavailable", "permission_denied", "state_unavailable", "budget_exhausted"}:
            for effects in ("unknown", "write_intent", "confirmed_effect"):
                with self.subTest(cause=cause, effects=effects):
                    self.assertEqual(self.decision(cause, effects, allowed_fallback=True), "reconcile_only")

    def test_hard_stops_never_fallback(self):
        for cause in ("auth_unavailable", "permission_denied", "state_unavailable", "budget_exhausted"):
            for effects in recovery.EFFECTS:
                self.assertEqual(self.decision(cause, effects, allowed_fallback=True), "stop")

    def test_missing_backend_fallback_only_before_start(self):
        self.assertEqual(self.decision("backend_missing", "not_started", allowed_fallback=True), "fallback_safe_step")
        self.assertEqual(self.decision("backend_missing", "read_only", allowed_fallback=True), "stop")
        self.assertEqual(self.decision("backend_missing", "not_started"), "stop")

    def test_quota_defers_or_uses_explicitly_permitted_independent_backend(self):
        self.assertEqual(self.decision("quota_exhausted"), "defer")
        self.assertEqual(self.decision("quota_exhausted", allowed_fallback=True), "fallback_safe_step")
        self.assertEqual(self.decision("quota_exhausted", allowed_fallback="yes"), "defer")

    def checkpoint(self):
        return {"validated": True, "supported": True, "fresh": True, "approval_valid": True,
                "occurrence_id": "occ-1", "operation_id": "op-1", "resource_id": "artifact-1",
                "input_hash": "ab01", "contract_hash": "ab02", "resume_step": "reduce_input",
                "effects": "local_artifact"}

    def test_only_validated_checkpoints_can_resume(self):
        for cause in ("context_exhausted", "invalid_output"):
            self.assertEqual(self.decision(cause, "verified_checkpoint", checkpoint=self.checkpoint()), "resume_checkpoint")
            self.assertEqual(self.decision(cause, "verified_checkpoint"), "stop")
            for missing in self.checkpoint():
                checkpoint = self.checkpoint()
                checkpoint.pop(missing)
                with self.subTest(cause=cause, missing=missing):
                    self.assertEqual(self.decision(cause, "verified_checkpoint", checkpoint=checkpoint), "stop")

    def test_checkpoint_flags_cannot_be_truthy_worker_strings(self):
        checkpoint = self.checkpoint()
        checkpoint["validated"] = "true"
        self.assertEqual(self.decision("context_exhausted", "verified_checkpoint", checkpoint=checkpoint), "stop")

    def test_valid_checkpoint_does_not_enable_arbitrary_failure_resume(self):
        self.assertEqual(self.decision("interrupted", "verified_checkpoint", checkpoint=self.checkpoint()), "stop")

    def test_malformed_decision_inputs_cannot_authorize_action(self):
        for failure in (None, [], "retry_read", {"cause": []}, {"cause": {}, "policy_gate": True}):
            for effects in (None, [], {}, "everything_safe"):
                with self.subTest(failure=failure, effects=effects):
                    self.assertIn(recovery.decide(failure, effects=effects, allowed_fallback=True)["action"],
                                  ("stop", "reconcile_only"))


class RetryTimingTests(unittest.TestCase):
    NOW = dt.datetime(2015, 10, 21, 7, 27, 0, tzinfo=dt.timezone.utc)

    def test_delta_seconds(self):
        for value, expected in (("0", 0), ("120", 120), (15, 15), (" 1 ", 1)):
            self.assertEqual(recovery.parse_retry_after(value, self.NOW), expected)

    def test_http_date_and_past_date(self):
        self.assertEqual(recovery.parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT", self.NOW), 60)
        self.assertEqual(recovery.parse_retry_after("Wed, 21 Oct 2015 07:26:00 GMT", self.NOW), 0)

    def test_malformed_timing_stays_unknown(self):
        for value in (None, True, -1, "-1", "1.5", 1.5, "NaN", "Inf", "", [], {},
                      "Wednesday", "Wed, 21 Oct 2015 07:28:00", "9" * 200):
            with self.subTest(value=value):
                self.assertIsNone(recovery.parse_retry_after(value, self.NOW))

    def test_jitter_exponent_and_cap(self):
        for attempt, ceiling in ((1, 2), (2, 4), (3, 8), (4, 16), (5, 20), (1000000, 20)):
            self.assertEqual(recovery.retry_delay(attempt, {}, random_fn=lambda: 1), ceiling)
            self.assertEqual(recovery.retry_delay(attempt, {}, random_fn=lambda: 0), 0)
            self.assertEqual(recovery.retry_delay(attempt, {}, random_fn=lambda: 0.5), ceiling / 2)

    def test_provider_delay_never_shortened_by_cap(self):
        self.assertEqual(recovery.retry_delay(5, {"retry_after_seconds": 3600}, random_fn=lambda: 1), 3600)
        self.assertEqual(recovery.retry_delay(1, {"reset_at": self.NOW.timestamp() + 120},
                                             now=self.NOW, random_fn=lambda: 0), 120)

    def test_larger_retry_after_or_reset_wins(self):
        self.assertEqual(recovery.retry_delay(1, {"retry_after_seconds": 120,
                                                "reset_at": self.NOW.timestamp() + 180},
                                             now=self.NOW, random_fn=lambda: 1), 180)

    def test_invalid_attempt_cannot_reset_budget(self):
        for value in (0, -1, True, "1", None, float("nan")):
            with self.assertRaises(ValueError):
                recovery.retry_delay(value, {})

    def test_invalid_random_source_rejected(self):
        for value in (-1, 1.1, True, float("nan"), float("inf"), "1"):
            with self.assertRaises(ValueError):
                recovery.retry_delay(1, {}, random_fn=lambda: value)


class ProcessOwnershipTests(unittest.TestCase):
    START = "Sat Sep 12 12:00:00 2026"

    def identity(self):
        return {"host": "host", "boot_id": "boot-1", "pid": 123, "started": self.START}

    @patch.object(recovery, "_local_context", return_value=("host", "boot-1"))
    def test_live_and_pid_reuse(self, context):
        with patch.object(recovery, "_lookup_process", return_value=("live", self.START)):
            self.assertEqual(recovery.owner_status(self.identity()), "live")
        with patch.object(recovery, "_lookup_process", return_value=("live", "Sat Sep 12 12:05:00 2026")):
            self.assertEqual(recovery.owner_status(self.identity()), "dead")

    @patch.object(recovery, "_local_context", return_value=("host", "boot-1"))
    def test_verified_dead_and_failed_lookup(self, context):
        with patch.object(recovery, "_lookup_process", return_value=("dead", None)):
            self.assertEqual(recovery.owner_status(self.identity()), "dead")
        with patch.object(recovery, "_lookup_process", return_value=("unknown", None)):
            self.assertEqual(recovery.owner_status(self.identity()), "unknown")

    @patch.object(recovery, "_local_context", return_value=("host", "boot-1"))
    @patch.object(recovery, "_lookup_process")
    def test_foreign_host_or_boot_not_looked_up(self, lookup, context):
        for key, value in (("host", "remote"), ("boot_id", None),
                           ("started", None), ("started", "malformed"), ("pid", -1),
                           ("pid", True), ("pid", 10 ** 50)):
            identity = self.identity()
            identity[key] = value
            self.assertEqual(recovery.owner_status(identity), "unknown")
        lookup.assert_not_called()

    @patch.object(recovery, "_local_context", return_value=("host", "boot-1"))
    @patch.object(recovery, "_lookup_process")
    def test_same_host_prior_boot_is_dead_without_lookup(self, lookup, context):
        identity = self.identity()
        identity["boot_id"] = "old-boot"
        self.assertEqual(recovery.owner_status(identity), "dead")
        identity["host"] = "remote"
        self.assertEqual(recovery.owner_status(identity), "unknown")
        lookup.assert_not_called()

    @patch.object(recovery, "_local_context", return_value=("host", None))
    @patch.object(recovery, "_lookup_process")
    def test_unavailable_local_boot_is_unknown(self, lookup, context):
        self.assertEqual(recovery.owner_status(self.identity()), "unknown")
        lookup.assert_not_called()

    @patch.object(recovery.os, "kill")
    @patch.object(recovery.subprocess, "run")
    def test_failed_yourco_and_timeout_are_unknown(self, run, kill):
        run.return_value = Mock(returncode=1, stdout="", stderr="")
        self.assertEqual(recovery._lookup_process(123), ("unknown", None))
        run.side_effect = subprocess.TimeoutExpired("ps", 2)
        self.assertEqual(recovery._lookup_process(123), ("unknown", None))
        self.assertEqual(run.call_args.kwargs["timeout"], 2)

    @patch.object(recovery.os, "kill")
    @patch.object(recovery.subprocess, "run")
    def test_only_esrch_proves_absence(self, run, kill):
        kill.side_effect = OSError(errno.ESRCH, "absent")
        self.assertEqual(recovery._lookup_process(123), ("dead", None))
        kill.side_effect = OSError(errno.EPERM, "denied")
        self.assertEqual(recovery._lookup_process(123), ("unknown", None))
        run.assert_not_called()

    @patch.object(recovery.os, "kill")
    @patch.object(recovery.subprocess, "run")
    def test_yourco_result_validates_start_and_state(self, run, kill):
        run.return_value = Mock(returncode=0, stdout="Sat Sep 12 12:00:00 2026 Ss\n", stderr="")
        self.assertEqual(recovery._lookup_process(123), ("live", self.START))
        run.return_value.stdout = "Sat Sep 12 12:00:00 2026 Z\n"
        self.assertEqual(recovery._lookup_process(123), ("dead", self.START))
        run.return_value.stdout = "malformed SS\n"
        self.assertEqual(recovery._lookup_process(123), ("unknown", None))
        kill.assert_called_with(123, 0)

    @patch.object(recovery, "_local_context", return_value=("host", "boot-1"))
    @patch.object(recovery, "_lookup_process", return_value=("unknown", None))
    def test_process_identity_retains_missing_observation(self, lookup, context):
        self.assertEqual(recovery.process_identity(123), {"host": "host", "boot_id": "boot-1", "pid": 123, "started": None})
        lookup.reset_mock()
        self.assertIsNone(recovery.process_identity("123")["pid"])
        self.assertIsNone(recovery.process_identity(10 ** 50)["pid"])
        lookup.assert_not_called()

    @patch.object(recovery.platform, "system", return_value="Darwin")
    @patch.object(recovery.socket, "gethostname", return_value="host")
    @patch.object(recovery.subprocess, "run")
    def test_boot_identity_lookup_is_bounded_and_failure_is_explicit(self, run, host, system):
        run.return_value = Mock(returncode=0, stdout="boot-1\n", stderr="")
        self.assertEqual(recovery._local_context(), ("host", "boot-1"))
        self.assertEqual(run.call_args.args[0], ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"])
        self.assertEqual(run.call_args.kwargs["timeout"], 2)
        run.side_effect = subprocess.TimeoutExpired("sysctl", 2)
        self.assertEqual(recovery._local_context(), ("host", None))


if __name__ == "__main__":
    unittest.main()
