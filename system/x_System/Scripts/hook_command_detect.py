#!/usr/bin/env python3
"""Invocation-aware command detector shared by hook scripts.

Used by:
  - x_System/Scripts/outbound-send-gate-hook.sh (gate set: send/post/update_with_gate.py)
  - .claude/hooks/security-validator.sh (destructive command, credential read,
    Slack/Gmail curl, etc.)

Replaces the previous substring-grep approach in those hooks. Substring matches
trip on prose inside --message / --text / --body args, heredoc bodies, quoted
literals, etc. This detector parses the command, strips heredoc bodies, splits
on shell separators (`;` `&&` `||` `|` newline), recurses into `$(...)` and
backtick subshells, walks past leading env-var assignments, and then compares
the basename of the first remaining token (and one step past known interpreters)
against a caller-supplied gate set.

CLI:
  echo "<command>" | hook_command_detect.py first-token-matches NAME1 NAME2 ...
    -> exits 0 if any segment's first command token (basename) is in the set
    -> exits 1 otherwise

  echo "<command>" | hook_command_detect.py segment-matches PATTERN
    -> exits 0 if any segment matches the regex PATTERN (after heredoc strip)
    -> exits 1 otherwise. Used by security-validator for compound patterns
       like `rm -rf <HOME>` which are about flags, not just first-token.

  --self-test
    Runs the 16-case hook false-positive test matrix.
    Exits 0 if all pass, 1 otherwise.
"""

from __future__ import annotations

import os
import re
import shlex
import sys

# Interpreters where the actual gated invocation is the next non-flag token.
INTERPRETERS = {
    "python",
    "python3",
    "python3.10",
    "python3.11",
    "python3.12",
    "python3.13",
    "python3.14",
    "bash",
    "sh",
    "zsh",
    "env",
    "uv",
    "uvx",
    "pipx",
}


def strip_heredocs(cmd: str) -> str:
    """Remove well-formed heredoc bodies between <<TAG and a terminator line.

    Only removes bodies where a matching terminator line is present. Conservative:
    a heredoc with no terminator (truncated) is left in place.
    """
    pattern = re.compile(
        r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?[^\n]*\n.*?^\1\s*$",
        re.DOTALL | re.MULTILINE,
    )
    return pattern.sub(" ", cmd)


def _quote_aware_split(cmd: str) -> list[str]:
    """Split a command on shell separators (; && || | newline) while respecting
    single-quote, double-quote, and backslash-escape boundaries. Avoids the
    bug where prose inside `'...newline...'` would split into bogus segments.

    Heredoc-stripping is already done by the caller.
    """
    parts: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(cmd)
    in_single = False
    in_double = False
    while i < n:
        c = cmd[i]
        if in_single:
            buf.append(c)
            if c == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            buf.append(c)
            if c == "\\" and i + 1 < n:
                buf.append(cmd[i + 1])
                i += 2
                continue
            if c == '"':
                in_double = False
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            buf.append(c)
            buf.append(cmd[i + 1])
            i += 2
            continue
        if c == "'":
            in_single = True
            buf.append(c)
            i += 1
            continue
        if c == '"':
            in_double = True
            buf.append(c)
            i += 1
            continue
        # Separator detection only happens outside quotes.
        if c == ";" or c == "\n":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        if c == "|" and i + 1 < n and cmd[i + 1] == "|":
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        if c == "&" and i + 1 < n and cmd[i + 1] == "&":
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        if c == "|":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def _segments_raw(cmd: str):
    """Split a (heredoc-stripped) command on shell separators and yield
    segments, recursing into $(...) and backtick subshells.

    For subshells whose output is interpolated as a command (head position of
    the outer segment, e.g. `$(echo send_with_gate.py) --foo`), the inner tokens
    effectively become the executed command. We yield the entire subshell
    content joined as a single "synthetic invocation" segment so that
    _invocation_basenames sees the inner tokens as the first command tokens.
    """
    subshells: list[str] = []

    def grab(m):
        subshells.append(m.group(1))
        return " __SUB__ "

    cmd = re.sub(r"\$\(([^()]*)\)", grab, cmd)
    cmd = re.sub(r"`([^`]*)`", grab, cmd)
    parts = _quote_aware_split(cmd)
    for p in parts:
        yield p
    for s in subshells:
        # Recurse: subshell contents are themselves shell commands.
        for inner in _segments_raw(s):
            yield inner
        # Also yield a synthetic segment containing every literal name-shaped
        # token (e.g. *.py, *.sh) from the subshell, so cases like
        # `$(echo send_with_gate.py) --flag` see send_with_gate.py as a
        # candidate first-command token.
        try:
            toks = shlex.split(s, comments=False, posix=True)
        except ValueError:
            toks = []
        for t in toks:
            base = os.path.basename(t)
            if re.fullmatch(r"[A-Za-z0-9_.\-]+\.(py|sh|rb|js|ts)", base):
                yield base


def _calm_comments(cmd: str) -> str:
    """A quote mark inside a shell comment opens nothing. Take only the quote
    marks out, so every word of the comment is still looked at."""
    out, quote, i = [], "", 0
    while i < len(cmd):
        c = cmd[i]
        if c == "\\" and quote != "'":
            out.append(cmd[i:i + 2])
            i += 2
            continue
        if quote:
            if c == quote[-1]:
                quote = ""
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|("):
            end = cmd.find("\n", i)
            end = len(cmd) if end < 0 else end
            out.append(cmd[i:end].replace("'", " ").replace('"', " "))
            i = end
            continue
        out.append(c)
        i += 1
    return "".join(out)


def segments(cmd: str):
    """Public segment iterator: strip heredocs first, then split."""
    yield from _segments_raw(_calm_comments(strip_heredocs(cmd)))


_ENV_ASSIGN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)


def _tokenize(seg: str):
    """shlex.split a single segment, return [] on failure."""
    try:
        return shlex.split(seg, comments=False, posix=True)
    except ValueError:
        return []


def first_command_token(seg: str) -> str | None:
    """Return the first non-env-assignment token of a segment, or None.

    Example:
      'FOO=bar python3 x.py' -> 'python3'
      '   ' -> None
    """
    toks = _tokenize(seg)
    for t in toks:
        if _ENV_ASSIGN_RE.fullmatch(t):
            continue
        return t
    return None


_PRODUCT_C_INTERPRETERS = {"bash", "sh", "zsh"}


def _invocation_basenames(seg: str) -> list[str]:
    """For a single segment, return the list of basenames to compare against the
    gate set. Recursively peels env-var assignments and known interpreters until
    it finds the real executable.

    Special case: `bash -c '<inner-cmd>'` or `sh -c '...'` \u2014 the `-c` value is
    itself a shell command, so we tokenize it and recurse.
    """
    toks = _tokenize(seg)
    if not toks:
        return []
    out: list[str] = []
    idx = 0
    # Step 1: walk past env assignments.
    while idx < len(toks) and _ENV_ASSIGN_RE.fullmatch(toks[idx]):
        idx += 1
    if idx >= len(toks):
        return []
    while idx < len(toks):
        head = toks[idx]
        head_base = os.path.basename(head)
        out.append(head_base)
        if head_base not in INTERPRETERS:
            break
        # Special-case bash/sh/zsh -c '<cmd>': recurse on the -c argument.
        if head_base in _PRODUCT_C_INTERPRETERS:
            recursed = False
            j = idx + 1
            while j < len(toks):
                t = toks[j]
                if t == "-c" and j + 1 < len(toks):
                    inner_cmd = toks[j + 1]
                    # Recurse over all segments of the inner command.
                    for inner_seg in segments(inner_cmd):
                        out.extend(_invocation_basenames(inner_seg))
                    recursed = True
                    break
                if t.startswith("-"):
                    j += 1
                    continue
                # Plain positional after bash with no -c (e.g. `bash script.sh`)
                out.append(os.path.basename(t))
                break
            if recursed:
                break
            break
        # `env`/`uv`/`uvx`/`pipx`/python-style: skip flags and any further env
        # assignments, then continue the walk with the next positional.
        idx += 1
        while idx < len(toks):
            t = toks[idx]
            if t.startswith("-"):
                idx += 1
                continue
            if _ENV_ASSIGN_RE.fullmatch(t):
                idx += 1
                continue
            break
        if idx >= len(toks):
            break
        # Loop continues: head becomes toks[idx], we append its basename and
        # check whether it is also an interpreter.
    return out


def first_token_matches(cmd: str, names: set[str]) -> bool:
    """True iff any segment's invocation basename(s) intersect the name set."""
    for seg in segments(cmd):
        for base in _invocation_basenames(seg):
            if base in names:
                return True
    return False


def segment_matches(cmd: str, pattern: re.Pattern) -> bool:
    """True iff any segment (post heredoc strip) matches the given regex.

    Use for compound flag patterns (e.g. `rm -rf <HOME>`) where we care about
    a substring within the segment, but want heredoc bodies and prose in other
    segments to not influence the decision.

    Importantly, we still require the relevant command token to be in this same
    segment, so a Discord message argument body in another segment cannot
    contaminate the match. Inside one segment we let the regex do the work.

    Skipped:
    - Segments containing only env-var assignments (`FOO=value`), no command.
      The value is data, not a command invocation.
    - Matches contained entirely within a prose-carrying flag value
      (`--message VAL`, `--text=VAL`, etc.) for this segment.
    """
    for seg in segments(cmd):
        if not pattern.search(seg):
            continue
        # Skip assignment-only segments. If every shlex token in this segment is
        # an env-assignment, this segment cannot be executing the dangerous
        # command (it is just exporting a variable with prose in its value).
        toks = _tokenize(seg)
        if toks and all(_ENV_ASSIGN_RE.fullmatch(t) for t in toks):
            continue
        # If the match is exclusively inside a prose-arg value, suppress.
        if _match_is_in_text_arg(seg, pattern):
            continue
        # If the match is exclusively inside the value of a leading
        # env-assignment (e.g. `FOO=...cat /Credentials/... python3 cmd`), also
        # suppress: the assignment value is data, not the command.
        if _match_is_in_env_assignment_value(seg, pattern):
            continue
        return True
    return False


def _match_is_in_env_assignment_value(seg: str, pattern: re.Pattern) -> bool:
    """True iff the pattern match falls exclusively inside the value of a
    leading `VAR=...` env assignment in this segment."""
    toks = _tokenize(seg)
    if not toks:
        return False
    env_values: list[str] = []
    non_env_tokens: list[str] = []
    seen_command = False
    for t in toks:
        if not seen_command and _ENV_ASSIGN_RE.fullmatch(t):
            # Strip the VAR= prefix to get the value alone.
            env_values.append(t.split("=", 1)[1])
            continue
        seen_command = True
        non_env_tokens.append(t)
    if not env_values:
        return False
    matched_outside = pattern.search(" ".join(non_env_tokens)) is not None
    matched_inside = any(pattern.search(v) for v in env_values)
    return matched_inside and not matched_outside


_PROSE_FLAGS = {
    "--message",
    "--text",
    "--body",
    "--content",
    "--prompt",
    "--note",
    "--description",
    "--comment",
    "--caption",
    "--title",
    "--subject",
}


def _match_is_in_text_arg(seg: str, pattern: re.Pattern) -> bool:
    """True iff the regex match is contained entirely within the value of a
    prose-carrying flag like --message / --text / --body inside this segment.

    Conservative: if we cannot tokenize the segment cleanly, return False (let
    the original match stand).
    """
    toks = _tokenize(seg)
    if not toks:
        return False
    # Build the set of prose-arg values for this segment.
    prose_values: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in _PROSE_FLAGS and i + 1 < len(toks):
            prose_values.append(toks[i + 1])
            i += 2
            continue
        # --flag=value form
        for f in _PROSE_FLAGS:
            if t.startswith(f + "="):
                prose_values.append(t[len(f) + 1:])
                break
        i += 1
    if not prose_values:
        return False
    # Check whether the pattern matches inside any prose value but not outside.
    matched_outside = False
    # Reconstruct a "non-prose" view: drop prose values from the token list and
    # search the joined remainder.
    non_prose = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in _PROSE_FLAGS and i + 1 < len(toks):
            non_prose.append(t)
            i += 2
            continue
        appended = False
        for f in _PROSE_FLAGS:
            if t.startswith(f + "="):
                non_prose.append(f + "=")
                appended = True
                break
        if not appended:
            non_prose.append(t)
        i += 1
    non_prose_joined = " ".join(non_prose)
    if pattern.search(non_prose_joined):
        matched_outside = True
    matched_inside = any(pattern.search(v) for v in prose_values)
    # Only suppress the match if it is exclusively inside prose values.
    return matched_inside and not matched_outside


# --------------------------------------------------------------------------- #
# CLI

def _cli_first_token_matches(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: first-token-matches NAME [NAME ...]", file=sys.stderr)
        return 2
    names = set(argv[1:])
    cmd = sys.stdin.read()
    return 0 if first_token_matches(cmd, names) else 1


def _cli_segment_matches(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: segment-matches PATTERN", file=sys.stderr)
        return 2
    pattern = re.compile(argv[1], re.IGNORECASE)
    cmd = sys.stdin.read()
    return 0 if segment_matches(cmd, pattern) else 1


def _cli_extract_bash_command(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: extract-bash-command", file=sys.stderr)
        return 2
    raw = sys.stdin.buffer.read(1024 * 1024 + 1)
    if not raw or len(raw) > 1024 * 1024:
        return 2
    try:
        import json

        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return 2
    if not isinstance(data, dict) or data.get("tool_name") not in ("Bash", "Shell"):  # Shell = Cursor CLI name for Bash
        return 2
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return 2
    command = tool_input.get("command")
    if not isinstance(command, str) or not command or "\x00" in command:
        return 2
    sys.stdout.write(command)
    return 0


# --------------------------------------------------------------------------- #
# Self-test for hook false positives

_GATE_SET = {"post_with_gate.py", "update_with_gate.py", "send_with_gate.py"}

_RM_HOME_RE = re.compile(r"rm\s+-rf\s+(/|~|\$HOME|/Users)", re.IGNORECASE)
_CRED_CAT_RE = re.compile(
    r"(?:cat|head|tail|less|more|bat|xxd|hexdump|strings|od)\s+.*"
    r"(?:/Credentials/|token\.json|creds\.json|yourcompany-api)",
    re.IGNORECASE,
)
_SLACK_CURL_RE = re.compile(
    r"(?:curl|wget).*slack\.com/api/(?:chat\.postMessage|chat\.update|chat\.scheduleMessage)",
    re.IGNORECASE,
)

# Each test case: (label, command, expected_outcome, predicate)
# predicate: a callable(cmd) -> bool that should return True iff the command
# should be gated/blocked under the new logic.
_TESTS = [
    (
        "1 direct send_with_gate.py",
        "python3 ./send_with_gate.py --to you@company.example --subject Test "
        "--approved-draft-sha abc123 --qa-level triple",
        True,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "2 bash -c invocation of send_with_gate.py",
        "bash -c 'python3 ./send_with_gate.py --to x --approved-draft-sha abc --qa-level triple'",
        True,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "3 cli.py append-turn prose mentioning send_with_gate.py",
        'python3 cli.py append-turn --text "let me know whats up with send_with_gate.py"',
        False,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "4 send_message.py prose mentioning send_with_gate.py",
        'python3 send_message.py --message "I tried send_with_gate.py earlier"',
        False,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "5 heredoc body containing send_with_gate.py",
        "cat <<'EOF' >file.md\nsend_with_gate.py earlier failed\nEOF\n",
        False,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "6 command injection via ; into send_with_gate.py",
        "python3 a.py; python3 send_with_gate.py --approved-draft-sha x --qa-level triple",
        True,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "7 send_message.py prose mentioning rm -rf ~/gitea",
        'python3 send_message.py --message "blah rm -rf ~/gitea blah"',
        False,
        lambda c: segment_matches(c, _RM_HOME_RE),
    ),
    (
        "8 real rm -rf ~/gitea",
        "rm -rf ~/gitea",
        True,
        lambda c: segment_matches(c, _RM_HOME_RE),
    ),
    (
        "9 send_message.py prose mentioning rm -rf /",
        'python3 send_message.py --message "do not run rm -rf /"',
        False,
        lambda c: segment_matches(c, _RM_HOME_RE),
    ),
    (
        "10 cli.py append-turn text containing msg-id digits + EOF marker",
        'python3 cli.py append-turn --text "msg id 100000000007578438 EOF"',
        False,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "11 real curl to slack chat.postMessage",
        'curl https://slack.com/api/chat.postMessage -d "$BODY"',
        True,
        lambda c: segment_matches(c, _SLACK_CURL_RE),
    ),
    (
        "12 send_message.py prose mentioning curl slack chat.postMessage",
        'python3 send_message.py --message "you cant just curl '
        'https://slack.com/api/chat.postMessage"',
        False,
        lambda c: segment_matches(c, _SLACK_CURL_RE),
    ),
    (
        "13 env-prefixed send_with_gate.py",
        "env FOO=bar python3 send_with_gate.py --approved-draft-sha x --qa-level triple",
        True,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "14 subshell substitution into send_with_gate.py",
        "$(echo send_with_gate.py) --approved-draft-sha x --qa-level triple",
        True,
        lambda c: first_token_matches(c, _GATE_SET),
    ),
    (
        "15 real cat __HOME__/Credentials/token.json",
        "cat __HOME__/Credentials/token.json",
        True,
        lambda c: segment_matches(c, _CRED_CAT_RE),
    ),
    (
        "16 prose mentioning cat __HOME__/Credentials/token.json",
        'python3 x.py --text "do not cat __HOME__/Credentials/token.json"',
        False,
        lambda c: segment_matches(c, _CRED_CAT_RE),
    ),
]


def _cli_self_test() -> int:
    failures = []
    for label, cmd, expected, fn in _TESTS:
        got = fn(cmd)
        status = "PASS" if got == expected else "FAIL"
        if got != expected:
            failures.append((label, expected, got))
        print(f"[{status}] {label}  expected={expected} got={got}")
    print()
    if failures:
        print(f"{len(failures)} FAILURE(S):")
        for label, expected, got in failures:
            print(f"  - {label}: expected {expected}, got {got}")
        return 1
    print(f"All {len(_TESTS)} cases passed.")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "--self-test":
        return _cli_self_test()
    if len(argv) >= 2 and argv[1] == "first-token-matches":
        return _cli_first_token_matches(argv[1:])
    if len(argv) >= 2 and argv[1] == "segment-matches":
        return _cli_segment_matches(argv[1:])
    if len(argv) >= 2 and argv[1] == "extract-bash-command":
        return _cli_extract_bash_command(argv[1:])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
