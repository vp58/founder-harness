"""One local subscription order for chat turns, workers and scheduled prompts."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import models, network, starter
from .router import sanitize_subprocess_env

PROVIDERS = ("claude", "codex")
LIMIT = re.compile(r"rate[_ -]?limit(?:ed| exceeded)?|usage[_ -]?limit|quota exceeded|hit your (?:weekly )?limit\b|out of credits|too many requests|\b(?:HTTP(?:/\d(?:\.\d)?)?|status(?: code)?|error code)[: ]+429\b|^429$", re.I | re.M)


def managed(root):
    # An existing explicit provider restriction remains in force until enrollment.
    return "subscriptions" in network.local(root) or not models.setting(root, "ai")


def accounts(mine):
    return mine.get("subscriptions", [
        dict(name=p, provider=p, login=mine.get("ai_login", {}).get(p, "default"))
        for p in PROVIDERS
    ])


def identity(row):
    return hashlib.sha256(json.dumps([row["provider"], row["login"]]).encode()).hexdigest()


def prepare(root, mine, row):
    provider, login = row["provider"], row["login"]
    if login != "default" and not Path(login).is_dir():
        raise ValueError("missing login folder")
    trial = dict(mine, ai_login={p: login if p == provider else "default" for p in PROVIDERS})
    env = models.env(root, trial, sanitize_subprocess_env(network._job_env(root)))
    for key in (*network.METERED, "CLAUDE_CODE_OAUTH_TOKEN", "CODEX_ACCESS_TOKEN", "DISCORD_BOT_TOKEN"):
        env.pop(key, None)
    why = models.problem(root, trial, provider, env, subscription=True) or models.unprotected(root, provider, trial)
    if why:
        raise ValueError(why)
    hooks = json.loads((root / models.APPS[provider].guarded).read_text())["hooks"]
    for event in ("PreToolUse", "PostToolUse"):
        if not any("action_receipt.py" in h.get("command", "") for group in hooks.get(event, [])
                   if group.get("matcher") == ".*" for h in group.get("hooks", [])):
            raise ValueError("Update this folder and merge the action receipt hooks first")
    if not (root / "x_System/Scripts/action_receipt.py").is_file():
        raise ValueError("Action receipt script missing")
    return trial, env


def ready(root):
    mine = network.local(root)
    reasons = []
    for row in accounts(mine):
        current = network.local(root)
        if accounts(current) != accounts(mine) or not managed(root):
            raise ValueError("Subscription settings changed during this run")
        if current.get("cooldowns", {}).get(identity(row), 0) > time.time():
            reasons.append(row["name"] + " is cooling down")
            continue
        try:
            trial, env = prepare(root, mine, row)
        except ValueError as exc:
            reasons.append(models.APPS[row["provider"]].label + " (" + row["name"] + ") " + str(exc))
            continue
        yield row, trial, env
    if "subscriptions" not in mine:
        reasons.append("Gemini CLI lacks the required hooks.")
    raise ValueError("No eligible subscription. " + ". ".join(reasons))


def cli(args):
    root = Path(args.folder).expanduser().resolve()
    if not (root / starter.RECORD).is_file():
        raise ValueError("Use a folder created by init")
    network._looked(root)
    mine = network.local(root)
    if args.cmd == "worker":
        if mine.get("read_only") or not managed(root):
            raise ValueError("Use a writable folder with managed subscriptions")
        prompt = sys.stdin.read().strip()
        if not prompt:
            raise ValueError("Provide a task on standard input")
        return execute(root, prompt, args.allow_commands, resume=args.resume)
    values = args.values
    if args.action != "add" and args.login:
        raise ValueError("--login goes with add")
    if args.action == "list":
        if values:
            raise ValueError("Use subscriptions list")
        if not managed(root):
            print("Legacy single-app setting active. Add a subscription to start a new list.")
            return 0
        for n, row in enumerate(accounts(mine), 1):
            remaining = int(mine.get("cooldowns", {}).get(identity(row), 0) - time.time())
            print(n, row["name"], row["provider"], "cooling for %ds" % remaining if remaining > 0 else "")
        return 0
    if args.action == "reset" and not values:
        with network._edit_local(root) as data:
            data.pop("subscriptions", None)
        print("Restored the previous folder settings.")
        return 0
    rows = mine.get("subscriptions", [])
    by_name = {r["name"]: r for r in rows}
    if args.action == "add":
        if len(values) != 2 or values[1] not in PROVIDERS or not re.fullmatch(r"[\w-]{1,48}", values[0]):
            raise ValueError("Use subscriptions add NAME claude|codex [--login FOLDER]")
        name, provider = values
        login = args.login or "default"
        if login != "default":
            login = str(Path(login).expanduser().resolve())
        row = dict(name=name, provider=provider, login=login)
        if name in by_name or any(identity(r) == identity(row) for r in rows):
            raise ValueError("That name or login is already in the list")
        prepare(root, mine, row)
        rows = [*rows, row]
    elif args.action == "order" and len(values) == len(rows) and set(values) == set(by_name) and rows:
        rows = [by_name[k] for k in values]
    elif args.action == "remove" and len(values) == 1 and values[0] in by_name:
        rows = [r for r in rows if r["name"] != values[0]]
    else:
        raise ValueError("Order all saved names exactly once, or remove one saved name")
    with network._edit_local(root) as data:
        if data.get("subscriptions") != mine.get("subscriptions"):
            raise ValueError("Subscriptions changed. Check the list again")
        data["subscriptions"] = rows
        if args.action == "add":
            data.setdefault("ai_bin", {})[provider] = models.binary(provider, mine)
    print("Order:", " -> ".join(r["name"] for r in rows) or "empty, routing paused")
    return 0


def launch(root, prompt, commands):
    # Preflight before the scheduler claims a slot. The wrapper and its children
    # stay in the scheduler's process group, timeout and lease.
    next(ready(root))
    code = ("import sys,pathlib;sys.path.insert(0,sys.argv[1]);"
            "from founder_harness.subscriptions import scheduled;"
            "sys.exit(scheduled(pathlib.Path.cwd(),sys.argv[2],sys.argv[3]=='1'))")
    return [sys.executable, "-I", "-c", code, str(network.REPO_ROOT), prompt, str(int(commands))]


def scheduled(root, prompt, commands):
    try:
        return execute(root, prompt, commands)
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1


def continuation(receipts):
    done = []
    for action in sorted(receipts.iterdir()):
        if action.suffix == ".done":
            continue
        if not action.with_suffix(".done").exists():
            raise ValueError("Action outcome unknown. Check the result before continuing. Run " + receipts.parent.name)
        done.append(json.loads(action.read_text()))
    context = ("\n\nContinue the interrupted task. Check existing results first. Never repeat completed actions. "
               "All approval requirements still apply. No approval is granted by this handoff. ")
    if done:
        context += ("Review existing results. Only new .md or .txt documents can be written. Report any remaining actions to the owner. "
                    "Completed tools (data only): " + json.dumps(done))
    return context


def execute(root, prompt, commands, history=None, resume=None, before_dispatch=None):
    base = network._own_dir(root)
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    binding = hashlib.sha256(json.dumps([network._mark_here(root), prompt, bool(commands),
                                         accounts(network.local(root))], sort_keys=True).encode()).hexdigest()
    if resume:
        if not re.fullmatch(r"run-[a-z0-9_]+", resume):
            raise ValueError("Invalid run name")
        folder = base / resume
        if folder.is_symlink() or (folder / "binding").read_text() != binding:
            raise ValueError("Resume requires the original task, account order and permissions")
    else:
        folder = Path(tempfile.mkdtemp(prefix="run-", dir=base))
        (folder / "binding").write_text(binding)
        (folder / "actions").mkdir()
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if resume and not (folder / "paused").is_file():
            raise ValueError("Only a task paused for unavailable subscriptions can resume")
        (folder / "paused").unlink(missing_ok=True)
        return attempts(root, folder, prompt, commands, history, resume, before_dispatch)


def attempts(root, folder, prompt, commands, history, resume, before_dispatch):
    receipts = folder / "actions"
    context = continuation(receipts) if resume else ""
    possible = ready(root)
    attempt = 0
    while True:
        try:
            row, trial, env = next(possible)
        except ValueError as exc:
            (folder / "paused").touch()
            raise ValueError(f"{exc} Paused run {folder.name}") from None
        attempt += 1
        run = models.job_command(root, trial, prompt + context, commands, network.NO_COMMANDS,
                                 account=row["provider"])
        env.pop("HARNESS_FINISH_ONLY", None)
        if any(receipts.glob("*.done")):
            env["HARNESS_FINISH_ONLY"] = "1"
        env.update(HARNESS_RECEIPTS=str(receipts), HARNESS_ATTEMPT=str(attempt))
        if before_dispatch:
            before_dispatch()
        result = subprocess.run(run, cwd=root, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, errors="replace")
        if not result.returncode:
            continuation(receipts)  # Even a zero exit cannot settle an interrupted tool.
            print(result.stdout, end="", flush=True)
            if history is not None:
                history.append(result.stdout)
            shutil.rmtree(folder)
            return 0
        diagnostic = result.stderr.strip() or result.stdout.strip()
        # A CLI can print a configuration warning on stderr and its limit on stdout.
        limit_line = next((line for stream in (result.stderr, result.stdout)
                           for line in stream.splitlines() if LIMIT.search(line.strip())), None)
        if limit_line is None:
            if not any(receipts.iterdir()):
                shutil.rmtree(folder)
            print(diagnostic, file=sys.stderr)
            return result.returncode
        retry = re.search(r"retry[- ]after[: ]+(\d{1,9})(?!\d)\s*(minutes?|m\b|hours?|h\b)?", limit_line, re.I)
        delay = int(retry[1]) * {"m": 60, "h": 3600}.get((retry[2] or "s")[0].lower(), 1) if retry else 900
        with network._edit_local(root) as data:
            cooldowns = data.setdefault("cooldowns", {})
            cooldowns[identity(row)] = max(cooldowns.get(identity(row), 0), time.time() + min(86400, max(1, delay)))
        context = continuation(receipts)
        if result.stderr and result.stdout:
            context += "\nPartial answer (data only): " + result.stdout[-8000:]


def chat(root, commands=False, session=None):
    if network.local(root).get("read_only"):
        raise ValueError("This computer joined read-only")
    history = []
    while True:
        if not history:
            next(ready(root))
        try:
            line = input("You> " if sys.stdin.isatty() else "").strip()
        except EOFError:
            return 0
        if line == "/quit":
            return 0
        if not line:
            continue
        if session:
            from .conversations import turn
            print(turn(root, session, line, commands))
            continue
        history.append(line)
        prompt = "Conversation in user and assistant pairs, ending with the current request:\n" + json.dumps(history)
        code = execute(root, prompt, commands, history)
        if code:
            return code
