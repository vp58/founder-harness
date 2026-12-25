#!/usr/bin/env python3
"""Launch a Task Helper item into the Claude or ChatGPT Discord lane.

The Discord button click is authenticated by the interaction router.  This
script creates a one-time manifest before posting the bot-authored seed so the
receiving orchestrator can distinguish it from ordinary bot traffic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

VAULT = Path("__HARNESS_HOME__")
TASKS_ROOT = VAULT / "Efforts/Tasks"
MANIFEST_DIR = VAULT / "x_System/Assistant/task-session-launches/pending"
LEDGER_DIR = VAULT / "x_System/Assistant/task-session-launches/ledger"
DISCORD_API = "https://discord.com/api/v10"
GUILD_ID = "100000000004640619"
CLAUDE_CHANNEL_ID = "100000000004857199"
CHATGPT_CHANNEL_ID = "100000000004956441"
LAUNCHER_BOT_ID = "100000000003999820"
TASK_ID_RE = re.compile(r"^TH-[a-z0-9]{8}$")


def load_token() -> str:
    helper = VAULT / "x_System/Scripts/get-secret.sh"
    proc = subprocess.run(
        [str(helper), "discord-bot-token"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=10,
        env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"},
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError("Discord bot token unavailable")
    return proc.stdout.strip()


def find_task(task_id: str) -> Path:
    for folder in ("Active", "Completed", "Someday"):
        for path in (TASKS_ROOT / folder).glob("*.md"):
            head = path.read_text(encoding="utf-8", errors="replace")[:3000]
            if re.search(rf"(?m)^task_id:\s*{re.escape(task_id)}\s*$", head):
                return path
    raise FileNotFoundError(f"task not found: {task_id}")


def title_from_task(path: Path) -> str:
    return path.stem[:100]


def build_prompt(task_id: str, task_path: Path, source_post: str, nonce: str) -> str:
    relative = task_path.relative_to(VAULT)
    return (
        f"[TASK SESSION {nonce}]\n"
        f"Start working on this task in Harness.\n\n"
        f"Task: {title_from_task(task_path)} ({task_id})\n"
        f"Task file: {relative}\n"
        f"Task Helper post: {source_post.strip()}\n\n"
        "Research or prepare everything needed to start working on this task. "
        "Suggest the best next steps or action items for Owner.\n\n"
        "Read the complete task file and its linked resources before acting. "
        "Complete every safe, reversible preparation step you can. Preserve all "
        "approval gates. Do not send messages, publish, pay, delete, upload files, "
        "or perform another gated action without Owner's later explicit approval "
        "of the exact action."
    )


def write_manifest(*, nonce: str, provider: str, task_id: str, channel_id: str,
                   source_message_id: str, content: str) -> Path:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = MANIFEST_DIR / f"{nonce}.json"
    payload = {
        "version": 1,
        "nonce": nonce,
        "provider": provider,
        "task_id": task_id,
        "guild_id": GUILD_ID,
        "channel_id": channel_id,
        "author_id": LAUNCHER_BOT_ID,
        "source_message_id": source_message_id,
        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "created_at": int(time.time()),
        "expires_at": int(time.time()) + 300,
    }
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, sort_keys=True)
        handle.write("\n")
    return path


def post(channel_id: str, content: str, token: str) -> dict:
    req = urllib.request.Request(
        f"{DISCORD_API}/channels/{channel_id}/messages",
        data=json.dumps({"content": content, "allowed_mentions": {"parse": []}}).encode(),
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "HarnessTaskSessionLauncher/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Discord post failed ({exc.code})") from exc


def discord_get_channel(channel_id: str, token: str) -> dict | None:
    req = urllib.request.Request(
        f"{DISCORD_API}/channels/{channel_id}",
        headers={"Authorization": f"Bot {token}",
                 "User-Agent": "HarnessTaskSessionLauncher/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return json.loads(response.read())
    except (urllib.error.HTTPError, urllib.error.URLError):
        return None


def wait_for_thread(message_id: str, parent_channel_id: str, token: str,
                    timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        channel = discord_get_channel(message_id, token)
        if channel and str(channel.get("parent_id")) == parent_channel_id:
            return True
        time.sleep(0.5)
    return False


def launch_claude(message_id: str, content: str, title: str) -> dict:
    dispatch = VAULT / "x_System/Assistant/conversations/scripts/dispatch.py"
    proc = subprocess.run(
        [sys.executable, str(dispatch), "top-level",
         "--channel-id", CLAUDE_CHANNEL_ID,
         "--message-id", message_id,
         "--user", "Owner via Task Helper",
         "--title", title[:100],
         "--message", content],
        capture_output=True, text=True, timeout=45,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Claude dispatch failed: {proc.stderr.strip()[:300]}")
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    prompt_dir = VAULT / "x_System/Assistant/task-session-launches/prompts"
    prompt_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    prompt_path = prompt_dir / f"{message_id}.txt"
    prompt_path.write_text(content, encoding="utf-8")
    os.chmod(prompt_path, 0o600)
    worker = VAULT / "x_System/Assistant/scripts/task-session-claude-worker.py"
    subprocess.Popen(
        [sys.executable, str(worker),
         "--session-id", result["session_id"],
         "--thread-id", result["thread_id"],
         "--prompt-file", str(prompt_path)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        cwd=VAULT,
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("claude", "chatgpt"), required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--source-message-id", required=True)
    parser.add_argument("--source-post", required=True)
    args = parser.parse_args()
    if not TASK_ID_RE.fullmatch(args.task_id):
        parser.error("task id must match TH-<8 lowercase alphanumeric>")

    task_path = find_task(args.task_id)
    channel_id = CLAUDE_CHANNEL_ID if args.provider == "claude" else CHATGPT_CHANNEL_ID
    LEDGER_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    ledger_path = LEDGER_DIR / f"{args.source_message_id}-{args.provider}.json"
    if ledger_path.exists():
        print(ledger_path.read_text(encoding="utf-8").strip())
        return 0
    reservation = ledger_path.with_suffix(".pending")
    try:
        fd = os.open(reservation, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
    except FileExistsError:
        raise RuntimeError("an identical task-session launch is already in progress")
    nonce = secrets.token_hex(12)
    content = build_prompt(args.task_id, task_path, args.source_post, nonce)
    manifest = write_manifest(
        nonce=nonce,
        provider=args.provider,
        task_id=args.task_id,
        channel_id=channel_id,
        source_message_id=args.source_message_id,
        content=content,
    )
    try:
        token = load_token()
        message = post(channel_id, content, token)
        message_id = str(message["id"])
        if args.provider == "claude":
            dispatched = launch_claude(message_id, content, title_from_task(task_path))
            thread_id = str(dispatched["thread_id"])
            consumed = manifest.parent.parent / "consumed"
            consumed.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.replace(manifest, consumed / manifest.name)
        else:
            if not wait_for_thread(message_id, channel_id, token):
                raise RuntimeError("ChatGPT bridge did not create the Discord thread")
            thread_id = message_id
    except Exception:
        manifest.unlink(missing_ok=True)
        reservation.unlink(missing_ok=True)
        raise
    result = {
        "provider": args.provider,
        "task_id": args.task_id,
        "message_id": message_id,
        "thread_id": thread_id,
        "channel_id": channel_id,
        "thread_url": f"https://discord.com/channels/{GUILD_ID}/{thread_id}",
        "verified": True,
    }
    ledger_path.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(ledger_path, 0o600)
    reservation.unlink(missing_ok=True)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
