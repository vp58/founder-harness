#!/usr/bin/env python3
"""Secret write validator: block credential-shaped strings from landing on disk.

Why this exists
---------------
Without a write-time guard, a live OAuth or API token can end up in a
git-tracked daily log and get pushed to a remote repo when a conversation log
captures a pasted credentials screen verbatim. Before this hook existed,
nothing in the hook
layer objected: the em-dash validator guards prose style and the security
validator guards network/credential-READ commands, but no guard stopped a
credential VALUE from being written into the repo.

The vault's P0 rule is that credentials live only in the macOS Keychain and are
NEVER written in plaintext to disk. This closes the enforcement gap for the
write direction, in the same shape as `em-product-write-validator.py`:

  * tool_name == apply_patch and an ADDED line contains a credential-shaped
    token, OR
  * tool_name in {Write, Edit} and the new content does, OR
  * tool_name == Bash and the command WRITES one to a file (redirection, tee,
    or a heredoc body) or passes one as outbound message prose.

Read-only commands that merely contain or match a token (a grep, a keychain
lookup, an existence check) are NOT blocked, so real secret handling still
works. Retrieval into an environment variable is fine; persisting the value is
not.

Exit codes:
  0 = allow
  2 = block (reason on stderr, fed back to the model)

Failure to parse fails CLOSED (exit 2). A broken secrets guard must never
silently permit a write.
"""

from __future__ import annotations

import json
import re
import sys

MAX_COMMAND_BYTES = 128 * 1024

# Credential shapes that are unambiguous enough to block on. Each is a real
# vendor token format, not a generic high-entropy string, so false positives on
# hashes/UUIDs/git SHAs stay near zero.
_PATTERNS = (
    ("Slack token",              re.compile(r"\bxox[bpasre]-[A-Za-z0-9-]{10,}")),
    ("Atlassian API token",      re.compile(r"\bATATT[A-Za-z0-9_\-=]{20,}")),
    ("GitHub token",             re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("OpenAI key",               re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{30,}")),
    ("Anthropic key",            re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{30,}")),
    ("AWS access key id",        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API key",           re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe key",               re.compile(r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{20,}")),
    ("private key block",        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Google client secret",      re.compile(r"\bGOCSPX-[A-Za-z0-9_\-]{20,}")),
    ("Google access token",       re.compile(r"\bya29\.[A-Za-z0-9_\-]{40,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("sign-in token",            re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{16,}")),
    ("Google client secret",      re.compile(r"\bGOCSPX-[A-Za-z0-9_\-]{20,}")),
    ("Google access token",       re.compile(r"\bya29\.[A-Za-z0-9_\-]{40,}")),
    ("GitHub fine-grained token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("sign-in token",            re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{16,}")),
    ("OAuth refresh token",      re.compile(r"\b1//[A-Za-z0-9_\-]{30,}")),
)

# A write that is obviously a placeholder/example is allowed through, so docs
# and heal instructions can still show the SHAPE of a credential.
_PLACEHOLDER = re.compile(
    r"(?i)(x{6,}|REDACTED|PLACEHOLDER|EXAMPLE|YOUR[_-]?(TOKEN|KEY|SECRET)|(?:^|[_-])(?:dummy|fake|sample)(?:[_-]|$))"
)

_SENDER_SCRIPTS = {
    "send_message.py", "post_with_gate.py", "send_with_gate.py",
    "update_with_gate.py", "request_approval.py", "create_html_draft.py",
}

_PROSE_FLAGS = (
    "--message", "--text", "--body", "--content", "--note",
    "--description", "--comment", "--caption", "--title", "--subject",
    "--draft-text",
)


def _find(text: str) -> str | None:
    """Return the NAME of the first credential shape found, never the value."""
    for name, rx in _PATTERNS:
        for m in rx.finditer(text):      # every one: a made-up key may stand before a real one
            if name == "private key block":
                if re.search(r"[A-Za-z0-9+/]{40}", text[m.end():m.end() + 400]):      # the heading alone is not a key
                    return name
            elif not _PLACEHOLDER.search(m.group(0)):      # only the value itself counts, never the words around it
                return name
    return None


def _read_stdin() -> dict:
    raw = sys.stdin.buffer.read(1024 * 1024 + 1)
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("hook input is empty or exceeds its limit")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("hook input must be an object")
    return payload


def _block(kind: str, what: str) -> None:
    # Deliberately reports only the KIND of credential, never the value.
    sys.stderr.write(
        f"BLOCKED: a {kind} appears to be written to disk in this {what}. "
        "Credentials live ONLY in the macOS Keychain (service harness-secret) "
        "and are never written in plaintext to a file, log, note, or message. "
        "Read it at runtime via x_System/Scripts/get-secret.sh instead, or "
        "redact the value. Reads and existence checks are not blocked.\n"
    )
    sys.exit(2)


def _fail_closed() -> int:
    sys.stderr.write(
        "BLOCKED: secret-write validator could not safely inspect the tool input.\n"
    )
    return 2


def _strip_heredocs(command: str) -> tuple[str, list[str]]:
    bodies: list[str] = []

    def _cut(m: re.Match) -> str:
        bodies.append(m.group(3))
        return ""

    rest = re.sub(
        r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?([^\n]*)\n(.*?)^\1\s*$",
        _cut, command, flags=re.DOTALL | re.MULTILINE,
    )
    return rest, bodies


def _command_writes_secret(command: str) -> str | None:
    no_heredoc, heredocs = _strip_heredocs(command)

    # 1) Heredoc bodies that are redirected into a file.
    if re.search(r">\s*\S", command) or " tee " in command or command.startswith("tee "):
        for body in heredocs:
            hit = _find(body)
            if hit:
                return hit

    # 2) Direct redirection / tee of inline text.
    if re.search(r">>?\s*\S", no_heredoc) or re.search(r"\btee\b", no_heredoc):
        hit = _find(no_heredoc)
        if hit:
            return hit

    # 3) Outbound message prose on a known sender script.
    if any(s in no_heredoc for s in _SENDER_SCRIPTS):
        for flag in _PROSE_FLAGS:
            for fm in re.finditer(
                re.escape(flag) + r"(?:=|\s+)('([^']*)'|\"([^\"]*)\"|(\S+))",
                no_heredoc,
            ):
                val = fm.group(2) or fm.group(3) or fm.group(4) or ""
                hit = _find(val)
                if hit:
                    return hit

    return None


def main() -> int:
    try:
        payload = _read_stdin()
        tool_name = payload.get("tool_name")
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return _fail_closed()

        if tool_name in {"Write", "Edit", "MultiEdit", "NotebookEdit"}:
            blob = "\n".join(
                v for part in (tool_input, *(tool_input.get("edits") or [])) for k, v in part.items()
                if isinstance(v, str) and k in
                ("content", "new_string", "new_source", "file_text")
            )
            hit = _find(blob)
            if hit:
                _block(hit, f"{tool_name} call")
            return 0

        if tool_name == "apply_patch":
            bodies = [v for k, v in tool_input.items() if isinstance(v, str)]
            body = "\n".join(bodies)
            if "\x00" in body or len(body.encode("utf-8")) > MAX_COMMAND_BYTES:
                return _fail_closed()
            added = [
                ln for ln in body.splitlines()
                if ln.startswith("+") and not ln.startswith("+++")
            ]
            target = "\n".join(added) if added else body
            hit = _find(target)
            if hit:
                _block(hit, "apply_patch write")
            return 0

        if tool_name in ("Bash", "Shell"):  # Shell = Cursor CLI name for Bash
            command = tool_input.get("command")
            if (
                not isinstance(command, str) or not command
                or "\x00" in command
                or len(command.encode("utf-8")) > MAX_COMMAND_BYTES
            ):
                return _fail_closed()
            hit = _command_writes_secret(command)
            if hit:
                _block(hit, "Bash file write or outbound message")
            return 0

        # Any other tool is out of scope for this guard.
        return 0
    except SystemExit:
        raise
    except Exception:
        return _fail_closed()


if __name__ == "__main__":
    sys.exit(main())
