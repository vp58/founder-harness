#!/usr/bin/env python3
"""Regression tests for the in-process outbound and payment detectors."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
DETECTOR = SCRIPT_DIRECTORY / "hook_command_detect.py"
OUTBOUND_HOOK = SCRIPT_DIRECTORY / "outbound_send_gate_hook.py"
PAYMENT_HOOK = SCRIPT_DIRECTORY / "payment_gate_hook.py"
PYTHON = "/usr/bin/python3"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OUTBOUND = load_module("outbound_gate_under_test", OUTBOUND_HOOK)


PLAIN_COMMANDS = [
    "echo hi",
    "ls",
    "git status",
    "python3 foo.py",
    "grep send_with_gate file.md",
]

OUTBOUND_EXTRA_COMMANDS = [
    "pwd",
    "date",
    "printf hello",
    "git diff --stat",
    "python3 -m unittest",
    "FOO=send_with_gate.py echo safe",
    "echo send_with_gate.py",
    "grep post_with_gate.py notes.md",
    'python3 helper.py --text "send_with_gate.py failed"',
    "cat <<'EOF'\nsend_with_gate.py\nEOF",
    "cd /var && echo hi",
    "true || echo update_with_gate.py",
    "bash -c 'echo safe'",
    "env FOO=1 echo hi",
    "python3 ./not_send_with_gate.py",
]

PAYMENT_COMMANDS = [
    "curl -X POST https://googleads.googleapis.com/v23/customers/1234567890/googleAds:mutate",
    "curl https://googleads.googleapis.com/v23/customers/1234567890/campaigns:mutate -d @x.json",
    "curl -X POST https://api.stripe.com/v1/charges",
    "stripe payment_intents create",
    "curl -X POST https://api.brex.com/v1/payments",
    "paypal checkout",
    "curl -X POST https://api.mercury.com/v1/payments",
    "plaid transfer create",
    "curl -X POST https://squareup.com/payments",
    "curl -X POST https://api.wise.com/v1/transfers",
    "curl -X POST https://ramp.com/developer/payments",
    "curl -X POST https://api.revolut.com/payments",
    "curl -X POST https://vendor.test/v2/payments",
    "curl -X POST https://vendor.test/payment_intents",
    "tool buy_credits",
    "tool purchase_credits",
    "tool top_up",
    "curl -X POST https://vendor.test/subscriptions/create",
    "curl -X POST https://vendor.test/billing/upgrade",
    "curl -X POST https://vendor.test/domains/example.com/register",
    "namecheap renew example.com",
    "tool campaign_budget_update",
    "curl https://graph.facebook.com/123 -d status=active",
    "curl https://graph.facebook.com/123 -d daily_budget=100",
    "curl -X POST https://quickbooks.api.intuit.com/v3/company/1/billpayment",
]

PAYMENT_SAFE_EXTRA_COMMANDS = [
    'python3 helper.py --message "stripe payment"',
    "FOO=stripe echo safe",
    "echo ordinary billing report",
    "grep paypal notes.md",
    "git grep payment_intents",
    "python3 report.py --title 'namecheap renewal'",
    "curl https://example.com/status",
    "curl https://api.stripe.com/v1/charges",
    "stripe charges list",
    "echo campaign budget",
    "python3 x_System/Skills/marketing/google-ads/scripts/gads_apply.py --plan p.csv --customer 1234567890 --approval-code 90 --apply",
    "python3 x_System/Skills/marketing/google-ads/scripts/gads.py gaql --customer 1234567890 \"SELECT campaign.name FROM campaign\"",
    "ls billing",
    "python3 foo.py",
    "cat <<'EOF'\napi.stripe.com\nEOF",
    "env NOTE=paypal echo hi",
]


class GateHookInProcessTests(unittest.TestCase):
    maxDiff = None

    def run_hook(self, hook: Path, command: str) -> subprocess.CompletedProcess:
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": command}}
        ).encode()
        return subprocess.run(
            [PYTHON, "-I", "-S", str(hook)],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def oracle(self, mode: str, argument: str | list[str], command: str) -> bool:
        arguments = [argument] if isinstance(argument, str) else argument
        result = subprocess.run(
            [PYTHON, "-I", "-S", str(DETECTOR), mode, *arguments],
            input=command.encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr.decode())
        return result.returncode == 0

    def assert_matches_oracle(
        self, hook: Path, command: str, mode: str, argument: str | list[str]
    ) -> None:
        expected_block = self.oracle(mode, argument, command)
        result = self.run_hook(hook, command)
        expected_code = 2 if expected_block else 0
        self.assertEqual(
            result.returncode,
            expected_code,
            f"command={command!r}\nstderr={result.stderr.decode()}",
        )

    def test_plain_commands_pass_both_hooks_when_oracle_allows(self):
        for command in PLAIN_COMMANDS:
            with self.subTest(hook="outbound", command=command):
                self.assert_matches_oracle(
                    OUTBOUND_HOOK,
                    command,
                    "first-token-matches",
                    sorted(OUTBOUND.GATED_SENDERS),
                )
            with self.subTest(hook="payment", command=command):
                self.assertEqual(self.run_hook(PAYMENT_HOOK, command).returncode, 0)

    def test_every_gated_sender_is_blocked_in_all_required_positions(self):
        templates = [
            "{name} --example",
            "/opt/tools/{name} --example",
            "cd /var && {name} --example",
            "env VAR=1 {name} --example",
        ]
        for name in sorted(OUTBOUND.GATED_SENDERS):
            for template in templates:
                command = template.format(name=name)
                with self.subTest(name=name, command=command):
                    self.assertTrue(
                        self.oracle(
                            "first-token-matches",
                            sorted(OUTBOUND.GATED_SENDERS),
                            command,
                        )
                    )
                    self.assertEqual(self.run_hook(OUTBOUND_HOOK, command).returncode, 2)

    def test_outbound_corpus_matches_old_cli_oracle(self):
        commands = PLAIN_COMMANDS + OUTBOUND_EXTRA_COMMANDS
        for command in commands:
            with self.subTest(command=command):
                self.assert_matches_oracle(
                    OUTBOUND_HOOK,
                    command,
                    "first-token-matches",
                    sorted(OUTBOUND.GATED_SENDERS),
                )

    def test_reading_and_ordinary_commands_pass_the_payment_check(self):
        for command in PLAIN_COMMANDS + PAYMENT_SAFE_EXTRA_COMMANDS:
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(PAYMENT_HOOK, command).returncode, 0)

    def test_all_payment_examples_are_blocked(self):
        for command in PAYMENT_COMMANDS:
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(PAYMENT_HOOK, command).returncode, 2)

    def test_detector_self_test(self):
        result = subprocess.run(
            [PYTHON, "-I", "-S", str(DETECTOR), "--self-test"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
