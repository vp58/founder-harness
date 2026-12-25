#!/usr/bin/env python3
"""Em-dash write validator for Codex (and Claude) Bash + apply_patch tool calls.

Why this exists
---------------
The legacy `em-product-validator.sh` only matches the `Write` and `Edit` tool
names. Codex does not use those tools: it writes files through `apply_patch`
and frequently writes prose to disk (or to outbound channels) through plain
Bash redirections and heredocs (printf to a file, cat heredoc to a file).
Both paths sidestep the legacy hook, so the em dash character (code point
U+2014) can land in a file or an outbound message under Codex.
Check shell writes too, including printf redirection, which can bypass
the legacy hook.

This validator closes that gap. It reads the Codex/Claude PreToolUse JSON from
stdin and blocks (exit 2, reason on stderr, the Codex blocking contract) when:

  * tool_name == apply_patch and the patch body adds a line containing an em
    dash, OR
  * tool_name == Bash and the command WRITES an em dash to a file or an
    outbound channel:
      - a redirection target  ( > file , >> file )
      - a `tee` invocation
      - a heredoc body that is redirected to a file
      - a prose value of an outbound-send flag (--message, --text, --body,
        --content, etc.) on a known sender script

Read-only Bash commands that merely CONTAIN the character (a grep for it, a cat
of a file that has one, a comment mentioning it with no write) are allowed, so
the hook does not false-positive on inspection of existing content.

Exit codes:
  0 = allow
  2 = block (reason on stderr, fed back to the model by Codex/Claude)

Malformed input and internal errors fail closed (exit 2). A broken guard must
never silently permit a write.
"""

from __future__ import annotations

import json
import re
import sys

# Defined by code point so this file itself stays clean of the literal.
EM_DASH = chr(0x2014)
MAX_COMMAND_BYTES = 128 * 1024

# Outbound-sender scripts whose prose flags are user-facing text. The character
# in their message bodies violates the global no-em-dash rule like a file write.
_SENDER_SCRIPTS = {
    "send_message.py",      # discord-api
    "post_with_gate.py",    # slack-api
    "send_with_gate.py",    # gmail-api
    "update_with_gate.py",  # slack-api edit
    "request_approval.py",  # discord-api approval prose
    "create_html_draft.py", # gmail draft prose
}

_PROSE_FLAGS = (
    "--message",
    "--text",
    "--body",
    "--content",
    "--note",
    "--description",
    "--comment",
    "--caption",
    "--title",
    "--subject",
    "--draft-text",
)

_REASON = (
    "Em dash (U+2014) found in a {what}. Replace it with a comma, colon, "
    "period, or restructure, then retry. Reads are not blocked."
)


def _read_stdin() -> dict:
    raw = sys.stdin.buffer.read(1024 * 1024 + 1)
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("hook input is empty or exceeds its limit")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("hook input must be an object")
    return payload


def _block(what: str) -> None:
    sys.stderr.write("BLOCKED: " + _REASON.format(what=what) + "\n")
    sys.exit(2)


def _fail_closed() -> int:
    sys.stderr.write("BLOCKED: written-text validator could not safely inspect the tool input.\n")
    return 2


def _check_apply_patch(tool_input: dict) -> None:
    bodies = []
    for key in ("input", "patch", "content", "diff"):
        val = tool_input.get(key)
        if isinstance(val, str):
            bodies.append(val)
    command = tool_input.get("command")
    if isinstance(command, str):
        bodies.append(command)
    if not bodies or any(
        "\x00" in body or len(body.encode("utf-8")) > MAX_COMMAND_BYTES
        for body in bodies
    ):
        raise ValueError("apply_patch input has no valid patch body")
    body = "\n".join(bodies)
    if EM_DASH not in body:
        return
    added = [
        ln for ln in body.splitlines()
        if ln.startswith("+") and not ln.startswith("+++")
    ]
    if any(EM_DASH in ln for ln in added) or (not added and EM_DASH in body):
        _block("apply_patch write")


def _command_writes_em_dash(command: str) -> bool:
    """True iff the Bash command writes the character to a file or channel.

    Conservative: only fires on write-direction constructs, never on pure reads.
    """
    if EM_DASH not in command:
        return False

    # 1) Heredoc bodies redirected to a file.
    for m in re.finditer(
        r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?([^\n]*)\n(.*?)^\1\s*$",
        command,
        re.DOTALL | re.MULTILINE,
    ):
        opener_rest, hbody = m.group(2), m.group(3)
        if EM_DASH in hbody and (">" in opener_rest or "tee" in opener_rest):
            return True

    # Strip heredoc bodies so the redirection scan does not double-count them.
    no_heredoc = re.sub(
        r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?[^\n]*\n.*?^\1\s*$",
        " ",
        command,
        flags=re.DOTALL | re.MULTILINE,
    )

    # 2) Redirection to a file with the character left of the redirect.
    for rm in re.finditer(r"(?<![0-9&])>>?", no_heredoc):
        if EM_DASH in no_heredoc[: rm.start()]:
            return True

    # 3) tee target with the character in the piped content.
    tee = re.search(r"\btee\b", no_heredoc)
    if tee and EM_DASH in no_heredoc[: tee.start()]:
        return True

    # 4) Outbound sender prose flags carrying the character.
    if any(s in no_heredoc for s in _SENDER_SCRIPTS):
        for flag in _PROSE_FLAGS:
            for fm in re.finditer(
                re.escape(flag) + r"(?:=|\s+)('([^']*)'|\"([^\"]*)\"|(\S+))",
                no_heredoc,
            ):
                val = fm.group(2) or fm.group(3) or fm.group(4) or ""
                if EM_DASH in val:
                    return True

    return False


def main() -> int:
    try:
        payload = _read_stdin()
        tool_name = payload.get("tool_name")
        tool_input = payload.get("tool_input")
        if tool_name not in {"apply_patch", "Bash", "Shell"} or not isinstance(tool_input, dict):
            return _fail_closed()
        if tool_name == "apply_patch":
            _check_apply_patch(tool_input)
            return 0
        if tool_name in ("Bash", "Shell"):  # Shell = Cursor CLI name for Bash
            command = tool_input.get("command")
            if (
                not isinstance(command, str)
                or not command
                or "\x00" in command
                or len(command.encode("utf-8")) > MAX_COMMAND_BYTES
            ):
                return _fail_closed()
            if _command_writes_em_dash(command):
                _block("Bash file write or outbound message")
            return 0
    except SystemExit:
        raise
    except Exception:
        return _fail_closed()

    return _fail_closed()


if __name__ == "__main__":
    sys.exit(main())
