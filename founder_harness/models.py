"""Which AI runs this folder: the one the owner picked, with the subscription it is signed in to.

One choice, kept in owner.yaml (`ai` and `ai_model`), decides who answers in `harness chat` and who does every scheduled job.
Which login it uses, and a command of your own, stay on this computer: a login folder differs per computer, and a shared
file must never be able to name a program to run here.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

OWNER = "x_System/Assistant/owner.yaml"
CUSTOM = "custom"


@dataclass(frozen=True)
class App:
    label: str
    login_env: str            # the setting that points it at another login
    signed_in: tuple[str, ...]      # asks it whether it is signed in. Empty when it has no such question
    guarded: str              # the file in your folder that gives it this package's safety hooks. Empty: they do not run in it
    needs: tuple[str, ...] = ()      # options its --help must list. An older version would run a job without the hooks
    help_of: tuple[str, ...] = ("--help",)


APPS = {
    "claude": App("Claude Code", "CLAUDE_CONFIG_DIR", ("auth", "status"), ".claude/settings.json"),
    "codex": App("Codex", "CODEX_HOME", ("login", "status"), ".codex/hooks.json", ("--trust", "--dangerously-bypass-hook-trust"), ("exec", "--help")),
    "gemini": App("Gemini CLI", "GEMINI_CLI_HOME", (), "", ("--skip-trust", "--approval-mode")),
}
NAMES = (*APPS, CUSTOM)
MODEL = r"[\w.:/@\[\]-]{0,80}"


def setting(root: Path, key: str) -> str:
    """One plain setting from owner.yaml."""
    path = root / OWNER
    said = re.search(rf"""^{key}:[ \t]*(?:"([^"\n]*)"|'([^'\n]*)'|([^#\n]*))""", path.read_text(encoding="utf-8"), re.M) if path.is_file() else None
    return next((g.strip() for g in said.groups() if g is not None), "") if said else ""


def binary(name: str, mine: dict) -> str:
    """Where it is on this computer. A schedule has a short PATH, so the place found when you picked it counts too."""
    kept = (mine.get("ai_bin") or {}).get(name, "")
    return shutil.which(name) or (kept if kept and os.access(kept, os.X_OK) else "")


def picked(root: Path, mine: dict) -> tuple[str, bool]:
    """The AI that runs this folder, and whether the owner chose it. Without a choice: the first one installed here."""
    name = setting(root, "ai")
    if name:
        if name not in NAMES:
            raise ValueError(f"owner.yaml says ai: {name}. Pick one of {', '.join(NAMES)} with: .harness/bin/harness model <name>")
        return name, True
    return next((n for n in APPS if binary(n, mine)), ""), False


def env(root: Path, mine: dict, base: dict[str, str]) -> dict[str, str]:
    """The environment it runs in: the login you picked for it, and a PATH that finds it."""
    out = dict(base)
    for name, folder in (mine.get("ai_login") or {}).items():
        if name in APPS and folder == "default":      # back to the usual login, whatever this terminal was set to
            out.pop(APPS[name].login_env, None)
        elif name in APPS and folder:
            out[APPS[name].login_env] = folder
    places = [str(Path(p).parent) for p in (mine.get("ai_bin") or {}).values() if p]
    if places:
        out["PATH"] = ":".join(dict.fromkeys([*out.get("PATH", "/usr/bin:/bin").split(":"), *places]))
    return out


def unguarded(root: Path, name: str) -> str:
    """Why this folder has no safety hooks for it. An AI app that set up its own folder may not have been allowed to write them."""
    file = APPS[name].guarded
    if not file or (root / file).is_file():
        return ""
    return f"its safety hooks are missing from this folder ({file}). In your own terminal, go into the founder-harness folder you downloaded and run: python3 -m founder_harness update {shlex.quote(str(root))}"


# The checks that stop a send, a payment, an unsafe command and an unknown connected tool, by the names doctor gives them.
GUARDS = ("sending messages", "payments", "connected tools", "unsafe commands")
PENDING = "x_System/Assistant/state/merge-pending"


def unprotected(root: Path, name: str) -> str:
    """What this folder's own settings leave unchecked for this AI, and how to put it right. "" when the checks are in place.
    Someone who already had settings here keeps them, and then the checks are not in them until they are merged."""
    file = APPS[name].guarded if name in APPS else ""
    if not file or not (root / file).is_file():
        return ""
    from founder_harness import network, starter
    if name == "codex" and _codex_refuses(root, network.local(root)):
        return f"NOT PROTECTED: Codex is told not to trust {root}, so it would skip this folder's safety hooks. Set trust_level to trusted for it in Codex's config.toml"
    off = starter._guards_off(root, file)      # each check gets a call it must refuse, as in doctor
    if not (off := list(GUARDS) if off == ["all of them"] else [what for what in GUARDS if what in off]):
        return ""
    new = f"{PENDING}/{file}" if (root / PENDING / file).is_file() else f"system/{file} in the founder-harness folder you downloaded"
    return (f"NOT PROTECTED: in this folder {file} has no working check on {', '.join(off)}, because it is your own file, was changed, or a setting turns every hook off (disableAllHooks). Nothing in this folder stops {APPS[name].label} from doing those. "
            f"To fix it, ask your agent: \"Add the hooks from {new} to {file}, keep everything I have in it, and show me the change first.\" Then run: .harness/bin/harness doctor")


def _codex_refuses(root: Path, mine: dict) -> bool:
    """Did the owner tell Codex not to trust this folder? Then it would run without this folder's safety hooks."""
    home = Path(env(root, mine, dict(os.environ)).get("CODEX_HOME") or Path.home() / ".codex")
    try:
        text = (home / "config.toml").read_text(encoding="utf-8")
    except OSError:
        return False
    for folder in (root, *root.parents):
        said = re.search(rf"""^\[projects\.["']{re.escape(str(folder))}["']\]\s*\n(?:(?!\[).*\n)*?\s*trust_level\s*=\s*["'](\w+)["']""", text + "\n", re.M)
        if said:
            return said[1] == "untrusted"
    return False


# Codex reads files with shell commands, so "no commands" would leave it blind. Its sandbox does the limiting: no internet,
# and changes only inside this folder.
CODEX_NOTE = ("\n\nThis run has no internet and may change files only in this folder. Use the shell only to list, read and search files here, and do not run scripts. "
              "To tell the owner something, do not run notify.py: add it at the end of Inbox/Notifications.md yourself, as a line with ## and the date and time, "
              "then the message. When another step needs a script, do what you can by reading files, and name the step you could not do.")


def job_command(root: Path, mine: dict, prompt: str, commands: bool, no_commands: str) -> list[str]:
    """The command that has the picked AI do one job by itself, or a plain reason it cannot."""
    name, chosen = picked(root, mine)
    if not name:
        raise ValueError(f"no AI app was found on this computer. Install one ({', '.join(a.label for a in APPS.values())}), then pick it: .harness/bin/harness model <name>")
    model = setting(root, "ai_model") if chosen else ""
    said = prompt + ("" if commands else CODEX_NOTE if name == "codex" else no_commands)
    if name == CUSTOM:
        own = mine.get("ai_command") or []
        if not own:
            raise ValueError("your own AI command is not set on this computer. Set it: .harness/bin/harness model custom --command 'my-agent --prompt {prompt}'")
        if not commands:
            raise ValueError("this folder uses your own AI command, and nothing here can limit what that command does. Read the job, then add --allow-commands")
        fill = {"{prompt}": said, "{model}": model}
        return [re.sub(r"\{prompt\}|\{model\}", lambda m: fill[m[0]], w) for w in own]      # in one go: the job's own text is never filled in
    app, path = APPS[name], binary(name, mine)
    if not path:
        raise ValueError(f"{app.label} is not installed on this computer, or not on its PATH. Install it, or pick another: .harness/bin/harness model")
    if commands and not app.guarded:
        raise ValueError(f"this job runs commands, and the safety checks that stop sending and paying do not run in {app.label} yet. Pick another AI for it: .harness/bin/harness model")
    if why := unguarded(root, name) or unprotected(root, name):
        raise ValueError(f"{app.label} cannot run this job: {why}")
    pick = ["--model", model] if model else []
    if name == "claude":
        return [path, "-p", said, *pick, "--permission-mode", "acceptEdits", *(["--allowedTools", "Bash"] if commands else ["--disallowedTools", "Bash"])]
    if name == "codex":
        if _codex_refuses(root, mine):
            raise ValueError(f"Codex is told not to trust {root}, so it would skip this folder's safety hooks. Set trust_level to trusted for it in Codex's config.toml")
        # Both trust options are what makes Codex run this folder's own safety hooks without a person at the keyboard.
        net = ["-c", "sandbox_workspace_write.network_access=true"] if commands else ["-c", "sandbox_workspace_write.network_access=false"]
        return [path, "exec", "--skip-git-repo-check", "--trust", "--dangerously-bypass-hook-trust", "--sandbox", "workspace-write", "-c", 'approval_policy="never"', *net, *pick, said]
    return [path, "--skip-trust", "--approval-mode", "auto_edit", *pick, "-p", said]


def chat_command(root: Path, mine: dict) -> list[str]:
    name, chosen = picked(root, mine)
    if name == CUSTOM:
        raise ValueError("this folder uses your own AI command. Open that app in this folder yourself")
    path = binary(name, mine) if name else ""
    if not path:
        raise ValueError((APPS[name].label + " is not installed here" if name else "no AI app was found on this computer") + ". Pick one: .harness/bin/harness model")
    if why := unguarded(root, name):
        raise ValueError(f"{APPS[name].label} was not opened: {why}")
    model = setting(root, "ai_model") if chosen else ""
    return [path, *(["--model", model] if model else [])]


def _ask(path: str, args: tuple[str, ...], around: dict[str, str]) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run([path, *args], capture_output=True, text=True, timeout=30, env=around, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None


def problem(root: Path, mine: dict, name: str, around: dict[str, str]) -> str:
    """Why this AI cannot run the folder here, or "" when it can."""
    if name == CUSTOM:
        own = mine.get("ai_command") or []
        return "" if own and shutil.which(own[0], path=around.get("PATH")) else "its command is not set, or its program was not found on this computer"
    app, path = APPS[name], binary(name, mine)
    if not path:
        return "it is not installed on this computer"
    if why := unguarded(root, name):
        return why
    if app.needs:
        told = _ask(path, app.help_of, around)
        if told is None or any(w not in told.stdout + told.stderr for w in app.needs):
            return "this version is too old. Update it"
    if app.signed_in:
        said = _ask(path, app.signed_in, around)
        if said is None or said.returncode:
            return "it is not signed in. Open it once and sign in"
    return ""
