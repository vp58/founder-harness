#!/usr/bin/env python3
"""Fail-closed outbound wrapper guard shared by Claude and Codex.

Any real invocation of a gated sender is blocked. This hook deliberately has
no credential, approval-file, marker, or network path. An external receipt
broker is required before sender authorization can be restored.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path


SCRIPT_DIRECTORY = Path(__file__).resolve().parent
DETECTOR = SCRIPT_DIRECTORY / "hook_command_detect.py"
GATED_SENDERS = {"post_with_gate.py", "update_with_gate.py", "send_with_gate.py",
                 "wa_send_gated.py", "sig_send_gated.py"}
# WhatsApp (wacli, if used). Agents may run wacli only to
# read: with --read-only / WACLI_READONLY=1, the read verbs below, or a quiet
# sync with no webhook. Every write to WhatsApp (send, edit, delete, react,
# mark-read, mute, groups, presence, profile, logout) goes only through the
# approval daemon's wa_send_gated.py after Owner taps Approve.
WACLI_WRITE = re.compile(
    r"\bwacli\b[^;&|\n]*?\s(send|presence|profile|poll|channels|labels|calls\s+\S*|"
    r"messages\s+(edit|delete|revoke|forward|purge)|"
    r"chats\s+(mark-read|mark-unread|archive|unarchive|mute|unmute|pin|unpin|cleanup)|"
    r"groups\s+(?!list\b|info\b)\S+|contacts\s+(save|import-system|alias|tags|check)|"
    r"auth(?!\s+status)\b|store|accounts|history\s+backfill|media\s+(retry|backfill))\b",
    re.IGNORECASE)
WACLI_READ_OK = re.compile(
    r"--read-only(?!=false)|WACLI_READONLY=1|\bwacli\b\s+(-v|--version|version|--help|help|docs|doctor)\b|"
    r"\bwacli\b[^;&|\n]*\s(--help|-h)\b",
    re.IGNORECASE)
WACLI_QUIET_SYNC = re.compile(r"\bwacli\b[^;&|\n]*\ssync\b(?=[^;&|\n]*--presence-mode[ =]quiet)(?![^;&|\n]*--webhook)",
                              re.IGNORECASE)
MAX_INPUT_BYTES = 1024 * 1024
MAX_COMMAND_BYTES = 128 * 1024
_DETECTOR_MODULE = None


class GateError(RuntimeError):
    pass


def _deny(reason: str) -> int:
    print(f"BLOCKED: {reason}", file=sys.stderr)
    return 2


def _read_payload() -> str:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise GateError("outbound hook input is empty or exceeds its limit")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GateError("outbound hook input is malformed JSON") from exc
    if not isinstance(payload, dict) or payload.get("tool_name") not in ("Bash", "Shell"):  # Shell = Cursor CLI name for Bash
        raise GateError("outbound hook received an unexpected tool")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise GateError("outbound hook received malformed tool input")
    command = tool_input.get("command")
    if (
        not isinstance(command, str)
        or not command
        or "\x00" in command
        or len(command.encode("utf-8")) > MAX_COMMAND_BYTES
    ):
        raise GateError("outbound hook received a malformed command")
    return command


def _is_gated_invocation(command: str) -> bool:
    return _first_token_is(command, GATED_SENDERS)


def _load_detector():
    global _DETECTOR_MODULE
    if _DETECTOR_MODULE is None:
        spec = importlib.util.spec_from_file_location("hook_command_detect", DETECTOR)
        if spec is None or spec.loader is None:
            raise GateError("outbound invocation detector failed")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _DETECTOR_MODULE = module
    return _DETECTOR_MODULE


def _first_token_is(command: str, names: set[str]) -> bool:
    detector = _load_detector()
    return detector.first_token_matches(command, set(names))


def _wacli_violation(command: str) -> str:
    """Empty when the command only reads WhatsApp; else the reason it is blocked."""
    if "wacli" not in command.lower():
        return ""  # cheap prefilter: no second detector run for ordinary commands
    invoked = _first_token_is(command, {"wacli"})
    # A script that shells out to wacli (subprocess list or string) counts too.
    embedded = re.search(r"""['"]wacli['"]|['"][^'"]*/wacli['"]""", command)
    if not invoked and not embedded:
        return ""
    single = not re.search(r"[;&|\n`]|\$\(", command)
    if single and re.search(r"\s(--help|-h)(\s|$)", command):
        return ""
    if re.search(r"read-only=false|WACLI_READONLY=0|--webhook", command, re.IGNORECASE):
        return "wacli with read-only switched off or a webhook"
    if WACLI_WRITE.search(command):
        return "a wacli write command"
    if WACLI_READ_OK.search(command) or WACLI_QUIET_SYNC.search(command):
        return ""
    return "wacli without --read-only (agents only read WhatsApp)"


def _signal_violation(command: str) -> str:
    """Agents never run signal-cli themselves: even its reads send receipts and it can
    message, unlink or re-register the account. sig.py reads, sig_pair.py links, the daemon sends."""
    if "signal-cli" not in command.lower():
        return ""
    invoked = _first_token_is(command, {"signal-cli"})
    embedded = re.search(r"""['"]signal-cli['"]|['"][^'"]*/signal-cli['"]""", command)
    if not invoked and not embedded:
        return ""
    single = not re.search(r"[;&|\n`]|\$\(", command)
    return "" if single and re.search(r"\s(--version|--help|-h)\s*$", command) else "signal-cli run directly"


def _unscanned_share(command: str) -> str:
    """Files for outside parties go only through share_gate.py, which scans them
    for exposed secrets before any external transfer."""
    if not re.search(r"permissions|\.(?:py|js|mjs|cjs|ts|sh)\b|dropbox\.com/request|Data Samples", command):
        return ""  # cheap prefilter for ordinary commands
    spec = importlib.util.spec_from_file_location(
        "share_gate_detect", SCRIPT_DIRECTORY / "share_gate_detect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.violation(command)


def main(argv: list[str]) -> int:
    if argv not in ([], ["--deny-only"]):
        return _deny("outbound hook mode is invalid")
    try:
        command = _read_payload()
        wa = _wacli_violation(command)
        if wa:
            return _deny(
                f"WhatsApp writes go only through the approval daemon ({wa}). Stage the exact draft "
                "with request_approval.py --send-operation whatsapp_send; Owner taps Approve. "
                "Reads use wa.py or wacli --read-only --json."
            )
        if _signal_violation(command):
            return _deny(
                "agents never run signal-cli directly. Reads use signal-api/scripts/sig.py, linking uses sig_pair.py, "
                "and a message is staged with request_approval.py --send-operation signal_send; Owner taps Approve."
            )
        gated = _is_gated_invocation(command)
        if not gated:
            leak = _unscanned_share(command)
            return _deny(leak) if leak else 0
        return _deny(
            "outbound Gmail or Slack wrappers require an external receipt broker; "
            "return the exact draft and wait for a separately reviewed capability"
        )
    except (GateError, OSError, subprocess.SubprocessError, ValueError):
        return _deny("outbound authorization could not be verified")
    except Exception:
        return _deny("outbound authorization could not be verified")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
