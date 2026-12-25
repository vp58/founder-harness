#!/usr/bin/env python3
"""Post Google Drive activity to Discord #google-drive channel.

Usage as module:
    from notify_discord import notify_drive
    notify_drive("uploaded", "OldProduct Pitch Deck.pdf", "https://drive.google.com/...", "work")

Usage as CLI:
    python3 notify_discord.py --action uploaded --name "file.pdf" --link "https://..." --account work

All Discord posting is routed through send_message.py. No inline urllib/requests.
"""

import argparse
import os
import subprocess
import sys

_script_dir = os.path.dirname(os.path.abspath(__file__))
VAULT = _script_dir
for _ in range(6):
    VAULT = os.path.dirname(VAULT)

SEND_SCRIPT = os.path.join(VAULT, "x_System/Scripts/notify.py")
if not os.path.exists(SEND_SCRIPT):
    VAULT = "__HARNESS_HOME__"
    SEND_SCRIPT = os.path.join(VAULT, "x_System/Scripts/notify.py")

GOOGLE_DRIVE_CHANNEL = "100000000007313683"


def notify_drive(action, name, link=None, account=None):
    """Send a Drive activity notification to Discord #google-drive via send_message.py."""
    parts = [f"**Drive: {action}**", f"File: {name}"]
    if link:
        parts.append(f"Link: {link}")
    if account:
        parts.append(f"Account: {account}")
    content = "\n".join(parts)

    cmd = [
        sys.executable, SEND_SCRIPT,
        "--channel-id", GOOGLE_DRIVE_CHANNEL,
        "--message", content,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            print(f"[notify_discord] Posted to #google-drive via send_message.py")
        else:
            print(f"[notify_discord] send_message.py failed: {result.stderr}", file=sys.stderr)
        return result.returncode == 0
    except Exception as e:
        print(f"[notify_discord] Failed to run send_message.py: {e}", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(description="Notify Discord #google-drive")
    parser.add_argument("--action", required=True, help="What was done (uploaded, created, updated, shared, moved)")
    parser.add_argument("--name", required=True, help="File or folder name")
    parser.add_argument("--link", help="Google Drive link")
    parser.add_argument("--account", help="Account used (personal or work)")
    args = parser.parse_args()
    notify_drive(args.action, args.name, args.link, args.account)


if __name__ == "__main__":
    main()
