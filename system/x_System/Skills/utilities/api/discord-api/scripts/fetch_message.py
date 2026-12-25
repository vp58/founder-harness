#!/usr/bin/env python3
"""Read one Discord message through the Harness bot API."""

import argparse
import json
import subprocess
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel-id", required=True)
    parser.add_argument("--message-id", required=True)
    args = parser.parse_args()

    vault = Path(__file__).resolve().parents[6]
    token = subprocess.run(
        [str(vault / "x_System/Scripts/get-secret.sh"), "discord-bot-token"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    request = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{args.channel_id}/messages/{args.message_id}",
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "HarnessDiscordVerifier/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        print(json.dumps(json.load(response)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
