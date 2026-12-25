#!/usr/bin/env python3
"""WhatsApp (wacli) rows of the outbound send gate hook.

Agents may only read WhatsApp. Every write (send, edit, delete, react,
mark-read, groups, presence, profile, logout) and every direct call of
wa_send_gated.py is blocked; the approval daemon runs the send after Owner's
Approve tap, outside the agent hook layer.
"""
import json
import subprocess
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "outbound_send_gate_hook.py"

ALLOW = [
    "wacli --read-only --json chats list --limit 5",
    "WACLI_READONLY=1 wacli --json messages search foo",
    "wacli doctor",
    "wacli --version",
    "wacli send --help",
    "wacli sync --once --presence-mode quiet --idle-exit 20s",
    "wacli --read-only groups list",
    "wacli --read-only --json auth status",
    "python3 x/whatsapp-api/scripts/wa.py awaiting --no-text",
    "echo the wacli store",
    "ls -la ~/.wacli",
    "printf safe",
]
BLOCK = [
    "wacli sync --once",
    "wacli sync --presence-mode quiet --webhook http://x",
    "wacli chats list",
    "wacli send text --to person@example.com --message hi",
    "wacli --read-only send text --to x --message hi",
    "wacli --json chats mark-read --jid x",
    "wacli --read-only=false chats list",
    "WACLI_READONLY=0 wacli chats list",
    "wacli auth",
    "wacli auth logout",
    "wacli groups leave --jid x",
    "wacli --read-only messages delete --id x",
    "wacli presence typing --to x",
    "wacli profile set-name x",
    "cd /tmp && wacli send react --to x --id y --reaction y",
    "__HOME__/.local/bin/wacli send text --to x --message hi",
    "python3 x/wa_send_gated.py --chat x --approval-sha aaa --validate-only",
    "python3 x/wa_send_gated.py --chat x --approval-sha aaa",
]


def run(cmd: str) -> int:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    return subprocess.run(["/usr/bin/python3", "-I", "-S", str(HOOK)], input=payload,
                          text=True, capture_output=True, timeout=20).returncode


class WhatsAppHookGuard(unittest.TestCase):
    def test_reads_allowed(self):
        for cmd in ALLOW:
            with self.subTest(cmd=cmd):
                self.assertEqual(run(cmd), 0, cmd)

    def test_writes_blocked(self):
        for cmd in BLOCK:
            with self.subTest(cmd=cmd):
                self.assertEqual(run(cmd), 2, cmd)


if __name__ == "__main__":
    unittest.main()
