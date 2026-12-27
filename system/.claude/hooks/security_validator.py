#!/usr/bin/env python3
"""Hermetic fail-closed Bash command guard shared by Claude and Codex."""

from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import argparse
import importlib.util
import json
import re
import shlex
import sys
from pathlib import Path


MAX_INPUT_BYTES = 1024 * 1024
MAX_COMMAND_BYTES = 128 * 1024


class GuardError(RuntimeError):
    pass


def deny(reason: str) -> int:
    print(f"BLOCKED: {reason}", file=sys.stderr)
    return 2


def read_command() -> str:
    return read_payload()[0]


def read_payload() -> tuple[str, str]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if not raw or len(raw) > MAX_INPUT_BYTES:
        raise GuardError("security hook input is empty or exceeds its limit")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GuardError("security hook input is malformed") from exc
    if not isinstance(payload, dict) or payload.get("tool_name") not in ("Bash", "Shell"):  # Shell = Cursor CLI name for Bash
        raise GuardError("security hook received an unexpected tool")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise GuardError("security hook received malformed tool input")
    command = tool_input.get("command")
    if (
        not isinstance(command, str)
        or not command
        or "\x00" in command
        or len(command.encode("utf-8")) > MAX_COMMAND_BYTES
    ):
        raise GuardError("security hook received a malformed command")
    cwd = payload.get("cwd")
    return command, cwd if isinstance(cwd, str) else ""


def load_detector(path: Path):
    if not path.is_absolute() or ".." in path.parts:
        raise GuardError("security detector path is unsafe")
    spec = importlib.util.spec_from_file_location("secret_hook_detector", path)
    if spec is None or spec.loader is None:
        raise GuardError("security detector could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not callable(getattr(module, "segment_matches", None)) or not callable(
        getattr(module, "first_token_matches", None)
    ):
        raise GuardError("security detector API is malformed")
    return module


RULES = (
    (
        r"(cat|head|tail|less|more|bat|xxd|hexdump|strings|od)\s+.*"
        r"(/Credentials/|token\.json|creds\.json|yourcompany-api)",
        "Direct reading of credential files is not allowed.",
    ),
    (
        r"(cat|head|tail|less|more|bat|xxd|hexdump|strings|od)\s+.*"
        r"(\.env($|\s)|\.npmrc|\.netrc|\.ssh/(id_|authorized_keys|known_hosts)|"
        r"\.aws/(credentials|config)|\.config/gcloud/(credentials|application_default))",
        "Direct reading of sensitive dotfiles is not allowed.",
    ),
    (
        r"(curl|wget|nc|ncat)\s+.*(-d|--data|--upload-file)\s+.*"
        r"(token|creds|Credentials|secret|password)",
        "Sending credential data to external services is not allowed.",
    ),
    (
        r"(cat|head|tail)\s+.*(token|creds|Credentials).*\|\s*(curl|wget|nc|ncat)",
        "Piping credential files to network tools is not allowed.",
    ),
    (
        r"base64.*(/Credentials/|token\.json|creds\.json)",
        "Encoding credential files is not allowed.",
    ),
    (
        r"(bash|sh|zsh)\s+-i\s+.*(/dev/tcp|/dev/udp)",
        "Reverse shell detected.",
    ),
    (r"mkfifo|nc\s+-e|ncat\s+-e|socat\s+exec", "Reverse shell detected."),
    (
        # A named folder inside the temporary ones may go: the rules ask agents to clean those up.
        r"rm\s+-rf\s+(?!(?:(?:/private)?/(?:tmp|var/folders)/(?!\S*\.\.)[\w.-][^\s;&|*?]*\s*)+$)(/|~|\$HOME|/Users)",
        "Deleting a folder by its full path is not allowed, except a named one inside /tmp. Ask the owner to do it.",
    ),
    (r"chmod\s+(777|a\+rwx)", "World-writable permissions are not allowed."),
    (
        r"(curl|wget)\s+.*\|\s*(bash|sh|zsh|python)",
        "Piping downloaded content to an interpreter is not allowed.",
    ),
    (
        r"(curl|wget).*(slack\.com/api/(chat\.postMessage|chat\.update|chat\.scheduleMessage))",
        "Direct Slack send calls are not allowed.",
    ),
    (
        r"(curl|wget).*(gmail\.googleapis\.com/gmail/v1/users/me/(messages/send|drafts/send))",
        "Direct Gmail send calls are not allowed.",
    ),
)


def interactive_auth_reason(command, detector, aliases=None, depth=0):
    """Inspect direct invocations, shell wrappers, and literal aliases only.

    This is a command guard, not a sandbox for arbitrary Python or shell code.
    Native no-UI readers remain callable; their argv is not a new invocation.
    """
    if depth > 12:
        raise GuardError('shell wrapper nesting exceeds inspection limit')
    aliases = dict(aliases or {})
    for segment in detector.segments(command):
        tokens = shlex.split(segment, posix=True)
        while tokens and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', tokens[0], re.DOTALL):
            tokens.pop(0)
        if not tokens:
            continue
        if tokens[0] == 'alias':
            for item in tokens[1:]:
                if '=' in item:
                    key, value = item.split('=', 1)
                    aliases[key] = value
            continue
        if tokens[0] in aliases:
            reason = interactive_auth_reason(
                aliases[tokens[0]] + ' ' + shlex.join(tokens[1:]), detector, {}, depth + 1)
            if reason:
                return reason
            continue
        # Peel common direct-execution wrappers. No command is executed here.
        while tokens and Path(tokens[0]).name in ('env', 'command', 'builtin', 'exec', 'sudo'):
            wrapper = Path(tokens.pop(0)).name
            while tokens and (tokens[0].startswith('-') or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', tokens[0])):
                flag = tokens.pop(0)
                if flag in ('-u', '--unset', '-C', '--chdir', '-g', '--group', '--user') and tokens:
                    tokens.pop(0)
            if not tokens:
                break
        if not tokens:
            continue
        executable, arguments = tokens[0], tokens[1:]
        name = Path(executable).name
        if name in ('bash', 'sh', 'zsh'):
            for index, item in enumerate(arguments):
                if item.startswith('-') and 'c' in item.lstrip('-') and index + 1 < len(arguments):
                    reason = interactive_auth_reason(arguments[index + 1], detector, aliases, depth + 1)
                    if reason:
                        return reason
                    break
        if name == 'security' and any(arg in {
            'find-generic-password', 'find-internet-password', 'unlock-keychain',
            'show-keychain-info', 'dump-keychain', 'add-generic-password',
            'add-internet-password', 'set-keychain-settings', 'set-key-partition-list',
            'set-generic-password-partition-list', 'import', 'export',
        } for arg in arguments):
            return 'Direct Keychain access may prompt. Use the shared no-UI credential reader; never unlock interactively.'
        if name == 'op':
            # Distinguish attended credential reads from automatic fallbacks.
            # Use 1Password only as a last resort.
            # Repeated authentication prompts can result from
            # automatic, unattended 1Password fallbacks in get-secret.sh,
            # not from a deliberate attended administrative read. So: `op signin` and
            # any interactive unlock stay blocked, attended `op item get` / `op read`
            # are permitted. Keep get-secret.sh's automatic fallback disabled.
            return 'Password vaults are off limits to agents. Ask the owner.'
        if name == 'gws':
            if '/Cellar/' in executable or '/libexec/' in executable:
                return 'Direct gws binary bypass is prohibited. Use the approved credential wrapper.'
            if 'auth' in arguments and any(arg in {'login', 'status', 'export', 'setup'} for arg in arguments):
                return 'Direct gws authentication may prompt. Use existing no-UI credential access.'
    return None


# Vault git stash / autostash guard. Avoid running
# `git pull --rebase --autostash` in a shared vault.
# Reapplying a stash can collide with other sessions' work and leave
# conflict markers. Read-only `git stash list|show` stays allowed.
# Scope: accident prevention for agents; unparseable nesting fails closed.
VAULT_ROOT = _HARNESS
SAFE_PULL_HINT = (
    "In the shared vault, never git stash or pull --rebase/--autostash. "
    "Commit your own paths, then run x_System/Scripts/safe-pull.sh."
)
SAFE_MERGE_HINT = (
    "It can reset files other sessions are writing. Commit your own paths, run "
    "git fetch origin main, then x_System/Scripts/safe-merge.sh origin/main, then git push. "
    "If it says an unsaved edit is in the way, stop and tell the owner the commit is not pushed yet."
)
_GIT_VALUE_OPTS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
                   "--exec-path", "--config-env", "--super-prefix"}
_WRAPPERS = {"env", "command", "builtin", "exec", "nohup", "time", "sudo", "nice", "caffeinate"}
_WRAPPER_VALUE_OPTS = {
    "sudo": {"-u", "-g", "-p", "-C", "-U", "-h", "-r", "-t"},
    "env": {"-u", "-C", "-S", "-P"},
    "nice": {"-n"},
    "caffeinate": {"-t", "-w"},
}
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.S)


def _resolve(path: str, base: str) -> str:
    import os
    path = path.strip()
    for prefix in ("~", "$HOME", "${HOME}"):
        if path == prefix or path.startswith(prefix + "/"):
            path = "__HOME__" + path[len(prefix):]
            break
    if not path.startswith("/"):
        path = os.path.join(base or "/", path)
    try:
        return os.path.realpath(os.path.normpath(path))
    except (OSError, ValueError):
        return os.path.normpath(path)


def _in_vault(path: str) -> bool:
    import os
    roots = {VAULT_ROOT}
    try:
        roots.add(os.path.realpath(VAULT_ROOT))
    except OSError:
        pass
    return any(path == r or path.startswith(r + "/") for r in roots)


def _is_shared_checkout(path: str) -> bool:
    """True when the nearest .git above path is the vault's own folder."""
    import os
    while path and path != "/":
        if os.path.exists(os.path.join(path, ".git")):
            return path in {VAULT_ROOT, os.path.realpath(VAULT_ROOT)}
        path = os.path.dirname(path)
    return False


def _peel(tokens: list[str]) -> list[str]:
    while tokens:
        if _ASSIGN.fullmatch(tokens[0]):
            tokens = tokens[1:]
            continue
        head = tokens[0].rsplit("/", 1)[-1]
        if head not in _WRAPPERS:
            break
        tokens = tokens[1:]
        while tokens and (tokens[0].startswith("-") or _ASSIGN.fullmatch(tokens[0])):
            flag = tokens[0]
            tokens = tokens[1:]
            if flag == "--":
                break
            if flag in _WRAPPER_VALUE_OPTS.get(head, set()) and tokens:
                tokens = tokens[1:]
    return tokens


def _git_reason(tokens: list[str], cwd: str) -> str | None:
    i, target = 1, cwd
    cfg: list[str] = []
    while i < len(tokens) and tokens[i].startswith("-"):
        key, eq, val = tokens[i].partition("=")
        if key in _GIT_VALUE_OPTS and not eq:
            val = tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 1
        if key == "-C":
            target = _resolve(val, target)
        elif key in {"--git-dir", "--work-tree"}:
            target = _resolve(val, target)
        elif key == "-c":
            cfg.append(val.lower())
        i += 1
    if not _in_vault(target) or i >= len(tokens):
        return None
    for item in cfg:
        if "autostash" in item or item.startswith("alias.") or (
            item.startswith("pull.rebase") and not re.search(r"=\s*(false|no|off|0)$", item)
        ):
            return "git -c " + item.split("=")[0] + " is blocked here. " + SAFE_PULL_HINT
    sub, rest = tokens[i], tokens[i + 1:]
    if sub == "stash":
        action = next((t for t in rest if not t.startswith("-")), "push")
        if action not in {"list", "show"}:
            return f"git stash {action} is blocked. " + SAFE_PULL_HINT
        return None
    if sub in {"push", "send-pack"} and not {"--dry-run", "-n", "-h", "--help"} & set(rest) and _is_shared_checkout(target):
        import os
        if os.path.isfile(os.path.join(VAULT_ROOT, "x_System/Assistant/network.json")):      # a plain push checks nothing, and takes older saved versions along
            return "this folder is shared by several computers. Share it with .harness/bin/harness network sync, which looks for keys and private files in everything that would leave."
    if sub in {"pull", "rebase", "merge"}:
        rebase_on = False
        for t in rest:
            k = t.split("=", 1)[0]
            if len(k) >= 7 and "--autostash".startswith(k):
                return f"git {sub} --autostash is blocked. " + SAFE_PULL_HINT
            if sub == "pull":
                if t == "-r" or (len(k) >= 5 and "--rebase".startswith(k)):
                    v = t.split("=", 1)[1].lower() if "=" in t else "true"
                    rebase_on = v not in {"false", "no", "off", "0"}
                elif k in {"--no-rebase", "--no-reb"} or (len(k) >= 8 and "--no-rebase".startswith(k)):
                    rebase_on = False
        if rebase_on:
            return "git pull --rebase is blocked. " + SAFE_PULL_HINT
        # A plain merge or pull that cannot land hard-resets the folder and can lose
        # every unsaved edit. Worktrees and nested repos are fine.
        if sub in {"pull", "merge"} and _is_shared_checkout(target):
            opts = {t.split("=", 1)[0] for t in rest if t.startswith("-")}
            import os
            together = os.path.isfile(os.path.join(VAULT_ROOT, "x_System/Assistant/network.json"))
            if together and "--ff-only" in opts:      # it would bring in scripts nobody here looked at
                return "this folder is shared by several computers. Take in changes with .harness/bin/harness network sync, so new scripts wait for a yes."
            if not opts & {"--abort", "--quit", "--continue", "--ff-only", "-h", "--help"}:
                return f"git {sub} is blocked in the shared vault. " + SAFE_MERGE_HINT
    return None


def vault_git_reason(command: str, cwd: str, detector, depth: int = 0) -> str | None:
    if depth > 4:
        return "Nested shell too deep to inspect for vault git safety. " + SAFE_PULL_HINT
    import os
    if not cwd:
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = VAULT_ROOT
    cwd = _resolve(cwd, "/")
    for segment in detector.segments(command):
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()
        tokens = _peel(tokens)
        if not tokens:
            continue
        head = tokens[0].rsplit("/", 1)[-1]
        if head in {"cd", "pushd"}:
            args = [t for t in tokens[1:] if t != "--" and not re.fullmatch(r"-[LP@e]+", t)]
            cwd = _resolve(args[0], cwd) if args else "__HOME__"
            continue
        if head in _SHELLS:
            for idx, t in enumerate(tokens[1:], 1):
                if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", t) and idx + 1 < len(tokens):
                    inner = vault_git_reason(tokens[idx + 1], cwd, detector, depth + 1)
                    if inner:
                        return inner
                    break
            continue
        if head == "eval":
            inner = vault_git_reason(" ".join(tokens[1:]), cwd, detector, depth + 1)
            if inner:
                return inner
            continue
        if head == "git":
            reason = _git_reason(tokens, cwd)
            if reason:
                return reason
    return None

_SECRET_READ = re.compile(
    r"(?:^|[;\n&|({])\s*(?:(?:do|then|else|if|(?:/usr/bin/)?time(?:\s+-\w+)?|timeout\s+\S+|nice(?:\s+-n\s*\S+)?|env|command|bash|zsh|sh|/bin/bash|!|\w+=\S*)\s+)*"
    r"(?:(?:['\"](?=[^'\"]*/))?[^\s'\"|;&()<>=]*get-secret\.sh['\"]?\s+(?:(?=[\w.\"'{}]*[-$])[\w.$\"'{}-]+|[\w.\"']+(?=\s*(?:$|[\n;|&<>)]|\d>)))"
    r"|pass\s+show\s+[^\s|;&<>()]+|secret-tool\s+lookup(?:\s+[^\s|;&<>()]+)+)")
_PRINTERS = {"head", "tail", "cat", "tee", "less", "more", "xxd", "od", "hexdump", "strings", "base64",
             "cut", "sed", "awk", "nl", "fold", "rev", "echo", "sort", "uniq", "tr", "fmt", "jq", "pbcopy"}


def secret_print_reason(command: str) -> str | None:
    """Block a credential read whose value would land in the session log.

    Avoid combining credential output redirection with a pipe.
    In zsh, stdout can reach both the file and the pipe, exposing the secret.
    Captured reads ($(...), <(...)), /dev/null and `| wc -c` stay allowed.
    secret_output_guard.py is the second layer: it masks what gets past here.
    """
    for match in _SECRET_READ.finditer(command):
        before = command[:match.start()] + (command[match.start()] if command[match.start()] in "(;|&{" else "")
        if re.search(r"[\w\]]\($", before):
            continue  # a function call in embedded code, not a shell command
        # Inside an open $( or <( the value is captured, not printed.
        stack = []
        for i, char in enumerate(before):
            if char == "(":
                stack.append(i > 0 and before[i - 1] in "$<=")
            elif char == ")" and stack:
                stack.pop()
        if any(stack) or before.count("`") % 2:
            after = re.split(r"[;\n]|&&|\|\|", command[match.end():], maxsplit=1)[0]
            if re.search(r"(?:^|[;&|\n(])\s*(?:echo|printf)\b[^;&|\n]*(?:\$\(|`)\s*$", before) and not re.search(r"\||(?<!\d)1?>", after):
                return ("This would print a credential into the session log. Check it with "
                        "`get-secret.sh NAME 2>/dev/null | wc -c`, or hand it straight to the program that needs it.")
            continue
        rest = re.sub(r"\d?>&\d|&>>?", lambda m: " >" if m.group().startswith("&") else " ", command[match.end():])
        rest = re.split(r"[;\n)]|&&|\|\||&", rest, maxsplit=1)[0]
        stages = rest.split("|")
        words = stages[-1].split()
        if len(stages) > 1:
            name = Path(words[0]).name if words else ""
            quiet = any(re.fullmatch(r"-\w*[cq]\w*", w) for w in words[1:])
            printed = name in _PRINTERS or (name in {"grep", "egrep", "rg"} and not quiet)
        else:
            printed = not re.search(r"(?<!\d)1?>\s*\S", rest)
        if re.search(r"(?<!\d)1?>{1,2}\|?\s*(?!/dev/(?:null|fd/)|\(|[>|\s])\S", rest):
            return ("This would write a credential to a plain file. Keys stay in the computer's key store. "
                    "Hand it straight to the program that needs it, with $(...) or a pipe.")
        if printed:
            return ("This would print a credential into the session log. Check it with "
                    "`get-secret.sh NAME 2>/dev/null | wc -c`, or capture it with $(...).")
    return None


# Broad kill guard. Avoid commands such as
# `pkill -f "<pattern>" -u $USER -l`. macOS pkill stops reading options at the
# first pattern, so the user name can become another pattern and match
# unrelated processes. Block only command forms that can reach processes the
# caller never named; an exact pid or one narrow pattern stays allowed.
KILL_HINT = (
    "This can stop processes you did not start. Run `pgrep -fl PATTERN`, check the list, "
    "then `kill PID` for the exact pids that are yours."
)
_KILL_VALUE_FLAGS = {"pkill": "FGPUgtu", "killall": "utc"}
_KILL_SAMPLES = (
    (_HARNESS + "/x_System/Scripts/x.py"),
    "/opt/homebrew/bin/claude --dangerously-skip-permissions",
    "/Applications/Slack.app/Contents/MacOS/Slack",
)
_KILL_PREFIXES = {"do", "then", "else", "if", "while", "until", "!", "{", "("}


def _broad_pattern(pattern: str, full: bool) -> bool:
    if re.fullmatch(r"\$\{?(USER|HOME|LOGNAME)\}?/?", pattern) or pattern in {"", "owner"}:
        return True
    if not full:
        return pattern in {".", ".*"}
    try:
        return sum(bool(re.search(pattern, sample)) for sample in _KILL_SAMPLES) > 1 or bool(
            re.search(pattern, "__HOME__/"))
    except re.error:
        return False


# Agents and the button daemon. A pattern that reaches one of these
# stops someone else's work. An agent started as `claude -p "<prompt>"` carries its
# whole prompt on its command line, so matching a script name can stop unrelated
# workers. The live process list is the test; the fixed lines cover an idle Mac.
_AGENT_LINES = (
    ("claude", "claude -p --model opus --dangerously-skip-permissions"),
    ("claude", "/opt/homebrew/bin/claude --dangerously-skip-permissions --channels plugin:discord"),
    ("codex", "/opt/homebrew/bin/codex exec --skip-git-repo-check"),
    ("Python", f"Python {_HARNESS}/x_System/Assistant/discord-gateway/marker-watcher.py"),
)


def _live_agent_lines() -> list[tuple[str, str]]:
    import os
    import subprocess
    if os.environ.get("KILL_GUARD_PS_FILE"):  # tests
        with open(os.environ["KILL_GUARD_PS_FILE"]) as handle:
            text = handle.read()
    else:
        try:
            text = subprocess.run(["/bin/ps", "-ww", "-axo", "command="], capture_output=True,
                                  text=True, errors="replace", timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return []
    found = []
    for line in text.splitlines():
        first = line.split(" ", 1)[0].rsplit("/", 1)[-1]
        if first in {"claude", "codex"} or "/.prompt-" in line or "discord-gateway/marker-watcher.py" in line:
            found.append((first, line))
    return found


def _reaches_agent(patterns: list[str], full: bool, exact: bool) -> bool:
    lines = None
    for pattern in patterns:
        if lines is None:
            lines = [*_AGENT_LINES, *_live_agent_lines()]
        for name, line in lines:
            if exact:
                if pattern == name:
                    return True
            else:
                try:
                    if re.search(pattern, line if full else name):
                        return True
                except re.error:
                    if pattern in (line if full else name):
                        return True
    return False


AGENT_KILL_REASON = "this pattern also matches another agent or the approval-button daemon. " + KILL_HINT


def _pgrep_kill_reason(command: str) -> str | None:
    """`kill $(pgrep -f X)` and `pgrep -f X | xargs kill` are pkill by another name."""
    shapes = (r"\bkill\b[^;|&\n]*(?:\$\(|`)\s*pgrep\s+([^)`|]*)",
              r"\bpgrep\s+([^;|&\n]*)\|[^;&\n]*\bxargs\b[^;&\n]*\bkill\b")
    for shape in shapes:
        for match in re.finditer(shape, command):
            try:
                args = shlex.split(match.group(1))
            except ValueError:
                args = match.group(1).split()
            if any(re.match(r"-[a-zA-Z]*[PgtF]", a) for a in args):
                continue
            full = any(re.match(r"-[a-zA-Z]*f", a) for a in args)
            words = [a for a in args if not a.startswith("-") and not re.match(r"\d*[<>]", a)]
            if _reaches_agent(words, full, False):
                return AGENT_KILL_REASON
    return None


def broad_kill_reason(command: str, detector, depth: int = 0) -> str | None:
    if depth > 4:
        return None
    if depth == 0:
        piped = _pgrep_kill_reason(command)
        if piped:
            return piped
    for segment in detector.segments(command):
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()
        while tokens and tokens[0] in _KILL_PREFIXES:
            tokens = tokens[1:]
        tokens = _peel(tokens)
        if not tokens:
            continue
        name = tokens[0].rsplit("/", 1)[-1]
        if name in _SHELLS:
            for idx, t in enumerate(tokens[1:], 1):
                if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", t) and idx + 1 < len(tokens):
                    inner = broad_kill_reason(tokens[idx + 1], detector, depth + 1)
                    if inner:
                        return inner
                    break
            continue
        # Redirections are not arguments.
        args = [t for t in tokens[1:] if not re.match(r"\d*[<>]", t) and t != "&"]
        if name == "kill":
            if "-1" in args[1:]:
                return "kill with pid -1 signals every process you own. " + KILL_HINT
            continue
        if name not in _KILL_VALUE_FLAGS:
            continue
        flags, i = "", 0
        by_user = narrowed = False
        while i < len(args) and args[i].startswith("-") and args[i] != "--":
            flag = args[i][1:]
            if not re.fullmatch(r"\d+|(SIG)?[A-Z][A-Z0-9]{2,}", flag):
                for at, char in enumerate(flag):
                    if char in _KILL_VALUE_FLAGS[name]:
                        by_user |= char in "uU"
                        narrowed |= char in "FPgt"
                        if at == len(flag) - 1:
                            i += 1
                        break
                    flags += char
            i += 1
        if i < len(args) and args[i] == "--":
            i += 1
        patterns = args[i:]
        if name == "pkill" and any(t.startswith("-") for t in patterns[1:]):
            return ("on macOS, pkill options after the first pattern are read as more patterns. "
                    + KILL_HINT)
        if name == "pkill" and "v" in flags:
            return "pkill -v stops everything except the match. " + KILL_HINT
        if by_user and not patterns and not narrowed:
            return name + " by user name alone stops everything you run. " + KILL_HINT
        full = name == "pkill" and "f" in flags
        if any(_broad_pattern(t, full) for t in patterns):
            return name + " with a pattern this wide matches unrelated processes. " + KILL_HINT
        if not narrowed and _reaches_agent(patterns, full, name == "killall"):
            return AGENT_KILL_REASON
    return None


def _would_lose(target: str, cwd: str) -> bool:
    """Is this path a whole disk, home folder, system folder or this whole harness, or one of the main folders in them?"""
    import os
    path = re.sub(r"^\$\{HOME[^}]*\}", "$HOME", target)
    path = re.sub(r"^(?:\$PWD|\$\{PWD\}|\$\(pwd\))(?=/|$)", lambda _: cwd or ".", path)
    while (cut := re.sub(r"(?:^|/)(?:\*+|\.\*|\.|)$", "", path)) != path:      # ~/*, ~/**, ~/. and ~/ are all of ~
        if not cut:
            path = "/" if path.startswith("/") else "."
            break
        path = cut
    path = _resolve(path, cwd)
    home, harness = os.path.realpath(os.path.expanduser("~")), os.path.realpath(_HARNESS)
    whole = {"/"}
    for keep in (home, harness):
        while keep != "/":
            whole.add(keep)
            keep = os.path.dirname(keep)
    system = ("/etc", "/usr", "/bin", "/sbin", "/lib", "/boot", "/root", "/System", "/Library", "/Applications", "/private/etc")
    low = str.casefold      # on a Mac, inbox and Inbox are the same folder
    path, home, harness, whole, system = low(path), low(home), low(harness), {low(w) for w in whole}, tuple(low(s) for s in system)
    if os.path.dirname(path) == harness:      # node_modules or build in here can be made again; these cannot
        return os.path.basename(path) in {"atlas", "calendar", "efforts", "inbox", "x_system", ".claude", ".codex", ".git", ".harness"}
    return path in whole or os.path.dirname(path) in {"/", "/private", home, os.path.dirname(home)} or any(path == s or path.startswith(s + "/") for s in system)


def _drops_work(rest: list, cwd: str) -> str:
    """The git command that would drop all unsaved work in this harness, or an empty string."""
    import os
    while rest and rest[0].startswith("-"):
        if rest[0] == "-C" and len(rest) > 1:
            cwd = _resolve(rest[1], cwd)
        rest = rest[2:] if rest[0] in ("-C", "-c", "--git-dir", "--work-tree") else rest[1:]
    harness, here = os.path.realpath(_HARNESS), os.path.realpath(cwd or _HARNESS)
    if not rest or not (here == harness or here.startswith(harness + "/")):
        return ""
    while here != harness and not os.path.exists(here + "/.git"):
        here = os.path.dirname(here)
    if here != harness:      # a project of its own inside this folder
        return ""
    what, given = rest[0], rest[1:]
    everything = any(t in (".", "./", ":/", "*") or _resolve(t, cwd) == harness for t in given if not t.startswith("-"))
    if what == "reset" and any(t in ("--hard", "--merge") for t in given):
        return "reset --hard"
    short = "".join(t[1:] for t in given if t.startswith("-") and not t.startswith("--"))
    if what == "clean" and ("f" in short or "--force" in given) and not ("n" in short or "--dry-run" in given):
        return "clean"
    if what == "switch" and ("f" in short or "--force" in given or "--discard-changes" in given):
        return "switch"
    if what == "rm" and "--cached" not in given and "r" in short and any(_would_lose(t, cwd) for t in given if not t.startswith("-")):
        return "rm"
    if what == "checkout" and (everything or "f" in short or "--force" in given):
        return "checkout"
    if what == "restore" and everything and ("--staged" not in given and "S" not in short or "--worktree" in given or "W" in short):
        return "restore"
    return ""


def _braces(place: str) -> list:
    """{Atlas,Inbox} is two folders."""
    m = re.fullmatch(r"([^{}]*)\{([^{}]*,[^{}]*)\}([^{}]*)", place)
    return [m[1] + part + m[3] for part in m[2].split(",")] if m else [place]


def delete_reason(command: str, cwd: str, detector, depth: int = 0) -> str | None:
    found: list = []      # where the last find looked, for: find Atlas | xargs rm
    if depth > 12:
        raise GuardError("shell wrapper nesting exceeds inspection limit")
    for segment in detector.segments(command):
        try:
            tokens = _peel(shlex.split(segment, posix=True))
        except ValueError:
            continue      # not a plain command; the text patterns above still read it
        if not tokens:
            continue
        head, rest = tokens[0].rsplit("/", 1)[-1], tokens[1:]
        inner = None
        if head in _SHELLS:
            inner = next((rest[i + 1] for i, t in enumerate(rest[:-1]) if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", t)), None)
        elif head == "eval":
            inner = " ".join(rest)
        if inner:
            if reason := delete_reason(inner, cwd, detector, depth + 1):
                return reason
        elif head == "xargs" and "rm" in rest and (lost := next((p for p in found if _would_lose(p, cwd)), None)) or head == "rsync" and any(t.startswith("--del") for t in rest) and (lost := rest[-1] if _would_lose(rest[-1], cwd) else None):
            return f"This would delete what is in {lost}, which nobody can undo. Name the exact folder inside it, or ask the owner to do it."
        elif head == "cd":
            cwd = _resolve(next((t for t in rest if not t.startswith("-")), "~"), cwd)
        elif head == "git" and (what := _drops_work(rest, cwd)):
            return f"git {what} would throw away every change in this folder that was not saved in git yet, and nobody can undo that. Name the one file you mean, or ask the owner to do it."
        elif head in ("rm", "find"):
            if head == "rm":
                deep = any(re.fullmatch(r"-[a-zA-Z]*[rR][a-zA-Z]*|--r[a-z]*", t) for t in rest)
                places = [t for t in rest if not t.startswith("-")]
            else:
                first = next((i for i, t in enumerate(rest) if t.startswith(("-", "(", "!"))), len(rest))
                runs = next((rest[i + 1].rsplit("/", 1)[-1] for i, t in enumerate(rest[:-1]) if t in ("-exec", "-execdir")), "")
                deep = ("-delete" in rest or runs == "rm") and not any(re.fullmatch(r"-i?(name|path|regex|wholename)|-size|-newer|-[mac](time|min)|-empty", t) for t in rest)
                places = rest[:first] or ["."]
                found = [] if deep else places if not any(re.fullmatch(r"-i?(name|path|regex|wholename)|-size|-newer|-[mac](time|min)|-empty", t) for t in rest) else []
            places = [q for p in places for q in _braces(p)]
            if deep and (lost := next((p for p in places if _would_lose(p, cwd)), None)):
                return f"This would delete {lost} and everything in it, which nobody can undo. Name the exact folder inside it, or ask the owner to do it."
    return None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--detector", required=True)
    try:
        arguments = parser.parse_args(argv)
        command, cwd = read_payload()
        detector = load_detector(Path(arguments.detector))
        git_reason = vault_git_reason(command, cwd, detector)
        if git_reason:
            return deny(git_reason)
        kill_reason = broad_kill_reason(command, detector)
        if kill_reason:
            return deny(kill_reason)
        lost_reason = delete_reason(command, cwd, detector)
        if lost_reason:
            return deny(lost_reason)
        print_reason = secret_print_reason(command)
        if print_reason:
            return deny(print_reason)
        auth_reason = interactive_auth_reason(command, detector)
        if auth_reason:
            return deny(auth_reason)
        if "|" in command:
            if detector.first_token_matches(
                command, {"curl", "wget"}
            ) and detector.first_token_matches(
                command, {"bash", "sh", "zsh", "python", "python3"}
            ):
                return deny("Piping downloaded content to an interpreter is not allowed.")
            if detector.first_token_matches(
                command, {"cat", "head", "tail"}
            ) and detector.first_token_matches(
                command, {"curl", "wget", "nc", "ncat"}
            ) and re.search(
                r"token|creds|Credentials|secret|password", command, re.IGNORECASE
            ):
                return deny("Piping credential files to network tools is not allowed.")
        for expression, reason in RULES:
            if detector.segment_matches(command, re.compile(expression, re.IGNORECASE)):
                return deny(reason)
        if detector.first_token_matches(command, {"send_with_gate.py"}):
            if "--approved-draft-sha" not in command:
                return deny("send_with_gate.py requires --approved-draft-sha.")
            if not re.search(r"--qa-level(?:=|\s+)triple(?:\s|$)", command):
                return deny("send_with_gate.py requires --qa-level triple.")
            if "--allow-qa-override" in command or "--allow-unapproved-draft" in command:
                return deny("Outbound approval or QA override flags are not permitted.")
        return 0
    except (GuardError, OSError, ValueError, re.error):
        return deny("Security validator could not safely inspect the command.")
    except BaseException:
        return deny("Security validator failed unexpectedly.")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
