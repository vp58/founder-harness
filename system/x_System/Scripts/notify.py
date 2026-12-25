#!/usr/bin/env python3
"""Tell the owner something, wherever they chose to hear it (owner.yaml `approval`).

Every script and schedule that reports to the owner calls this, never a chat app directly:

    python3 x_System/Scripts/notify.py --message "Morning brief is ready: Inbox/Daily Briefs/2027-01-04.md"

- approval: chat (the default) appends the message to Inbox/Notifications.md, which your agent reads and shows you.
- approval: discord forwards every argument unchanged to the Discord pack's sender, if that pack is on, the call names a
  channel or thread with --channel-id, and Discord confirms that it is in the owner's own server (owner.yaml
  `discord_server`). Any other place is refused.
Those are the only two choices. There is no Slack or Teams sender for these messages.
If the message cannot go to Discord, it still lands in Inbox/Notifications.md with the reason, so nothing is lost.
Nothing here sends anything to anyone but the owner.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_settings as owner  # noqa: E402

SENDERS = {
    "discord": "x_System/Skills/utilities/api/discord-api/scripts/send_message.py",
}


def local(text: str, note: str = "") -> int:
    inbox = owner.home() / "Inbox/Notifications.md"
    inbox.parent.mkdir(parents=True, exist_ok=True)
    try:
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo(owner.time_zone()))
    except Exception:
        now = dt.datetime.now()
    stamp = now.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ") + (" " + owner.time_label() if owner.time_label() else "")
    with inbox.open("a", encoding="utf-8") as f:
        f.write(f"\n## {stamp}\n\n{text.strip()}\n" + (f"\n_{note}_\n" if note else ""))
    print(f"Saved for the owner in {inbox.relative_to(owner.home())}")
    return 0


def channels(argv: list[str]) -> list[str]:
    """Every channel the arguments name. The sender also takes the option shortened, such as --chan."""
    out = []
    for i, a in enumerate(argv):
        flag, eq, given = a.partition("=")
        if len(flag) > 3 and "--channel-id".startswith(flag):
            out.append(given if eq else argv[i + 1] if i + 1 < len(argv) else "")
    return out


def token() -> str:
    if os.environ.get("DISCORD_BOT_TOKEN"):
        return os.environ["DISCORD_BOT_TOKEN"]
    r = subprocess.run([str(Path(__file__).resolve().parent / "get-secret.sh"), "discord-bot-token"], capture_output=True, text=True, timeout=30)
    return r.stdout.strip() if r.returncode == 0 else ""


def not_the_owners(channel: str) -> str:
    """Why this channel may not get a message meant for the owner, or an empty string. Discord itself is asked, and no answer means no.
    A thread is a channel too: Discord names its server the same way."""
    server = str(owner.get("discord_server") or "")
    if not re.fullmatch(r"\d{5,25}", server):
        return "discord_server is not set in owner.yaml. It is the id of your own Discord server: in Discord, right-click the server's name and choose Copy Server ID"
    if not re.fullmatch(r"\d{5,25}", channel):
        return f"'{channel}' is not a channel id"
    try:
        ask = urllib.request.Request(f"https://discord.com/api/v10/channels/{channel}", headers={
            "Authorization": "Bot " + token(), "User-Agent": "DiscordBot (https://github.com/vp58/founder-harness, 1.0)"})
        with urllib.request.urlopen(ask, timeout=20) as r:
            found = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return f"Discord would not say which server channel {channel} is in (code {e.code})"
    except Exception as e:
        return f"Discord could not be asked which server channel {channel} is in ({type(e).__name__})"
    if str(found.get("guild_id") or "") != server:
        return f"channel {channel} is not in your own Discord server (discord_server in owner.yaml)"
    return ""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--message", default=None)
    parser.add_argument("--message-file", default=None)
    parser.add_argument("text", nargs="*")
    known, _rest = parser.parse_known_args(argv)
    text = known.message or (Path(known.message_file).read_text(encoding="utf-8") if known.message_file else " ".join(known.text))
    if not text and not sys.stdin.isatty():
        text = sys.stdin.read()
    where = (owner.get("approval") or "chat").lower()
    sender = SENDERS.get(where)
    note = ""
    if sender:
        path = owner.home() / sender
        if not path.is_file():
            note = f"{where} is chosen in owner.yaml, but its pack is not on, so this was saved here instead."
        elif not channels(argv):
            note = f"{where} is chosen in owner.yaml, but this message names no channel (--channel-id), so it was saved here instead."
        elif len(channels(argv)) > 1:
            note = "This message named more than one Discord channel, so it was saved here instead."
        elif why := not_the_owners(channels(argv)[0]):
            note = f"Not sent to Discord: {why}. Saved here instead."
        else:
            code = subprocess.call([sys.executable, str(path), *argv], env=os.environ)
            if code:
                local(text or "(empty message)", f"Sending this to {where} failed (code {code}), so it was saved here instead.")
            return code
    elif where != "chat":
        note = f"owner.yaml says approval: {where}, which cannot receive these messages. Use chat or discord. Saved here instead."
    return local(text or "(empty message)", note)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
