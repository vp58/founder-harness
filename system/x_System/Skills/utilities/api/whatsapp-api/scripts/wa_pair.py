#!/usr/bin/env python3
"""Link wacli to Owner's WhatsApp by posting the rotating QR code to a Discord thread.

Runs `wacli auth` (terminal QR mode), turns each QR it prints into a PNG,
posts it to the given Discord thread, and deletes the previous QR message so
only the current code is visible. When the phone links, or the window ends,
the last QR message is deleted and one plain status line is posted.

Safety:
- Refuses to run if the store is already linked.
- QR images live only in ~/.wacli-pair (0700) and are deleted right after upload.
- QR contents are never printed or logged.
- It never sends a WhatsApp message. Pairing happens only if Owner scans.

Usage:
  wa_pair.py --channel-id <discord thread id> [--minutes 10] [--account NAME]
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

from PIL import Image

VAULT = "__HARNESS_HOME__"
sys.path.insert(0, os.path.join(VAULT, "x_System/Skills/utilities/api/discord-api/scripts"))
from send_message import load_token, send_message  # noqa: E402

WACLI = os.path.expanduser("~/.local/bin/wacli")
PAIR_DIR = os.path.expanduser("~/.wacli-pair")
QR_CHARS = set("█▀▄ ")  # full, upper half, lower half, space
# qrterminal half-block mapping (top, bottom); True means white.
CELL = {"█": (True, True), "▀": (True, False), "▄": (False, True), " ": (False, False)}
INSTRUCTIONS = (
    "**Link WhatsApp to the server:** on your phone open WhatsApp, Settings, "
    "Linked devices, Link a device, then scan this code. It refreshes about every 20 seconds."
)


def wacli_base(account):
    cmd = [WACLI]
    if account:
        cmd += ["--account", account]
    return cmd


def is_linked(account):
    try:
        r = subprocess.run(wacli_base(account) + ["--read-only", "--json", "auth", "status"],
                           capture_output=True, text=True, timeout=60)
        data = json.loads(r.stdout or "{}")
    except Exception:
        return False
    payload = data.get("data", data)
    return bool(payload.get("authenticated"))


def render_png(rows, path, scale=8):
    width = max(len(r) for r in rows)
    height = len(rows) * 2
    img = Image.new("L", (width, height), 255)
    px = img.load()
    for y, row in enumerate(rows):
        row = row.ljust(width, "█")
        for x, ch in enumerate(row):
            top, bottom = CELL.get(ch, (True, True))
            px[x, 2 * y] = 255 if top else 0
            px[x, 2 * y + 1] = 255 if bottom else 0
    border = 4
    out = Image.new("L", (width + 2 * border, height + 2 * border), 255)
    out.paste(img, (border, border))
    out = out.resize((out.width * scale, out.height * scale), Image.NEAREST)
    out.save(path)


def delete_message(token, channel_id, message_id):
    if not message_id:
        return
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
        method="DELETE",
        headers={"Authorization": f"Bot {token}", "User-Agent": "HarnessBot (wa_pair, 1.0)"},
    )
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as exc:  # deleting an old QR is best effort
        print(f"could not delete old QR message: {type(exc).__name__}")


def run_auth_once(args, token, deadline, state):
    proc = subprocess.Popen(
        wacli_base(args.account) + ["auth", "--idle-exit", "60s"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    )
    collecting, rows, timed_out = False, [], False
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if time.time() > deadline:
                timed_out = True
                break
            if "Scan this QR code" in line:
                collecting, rows = True, []
                continue
            if collecting:
                if line and set(line) <= QR_CHARS:
                    rows.append(line)
                    continue
                collecting = False
                if len(rows) >= 10:
                    state["count"] += 1
                    path = os.path.join(PAIR_DIR, f"wa-qr-{os.getpid()}-{state['count']}.png")
                    render_png(rows, path)
                    try:
                        resp = send_message(args.channel_id, INSTRUCTIONS, token, files=[path])
                        new_id = (resp or {}).get("id")
                    finally:
                        try:
                            os.unlink(path)
                        except FileNotFoundError:
                            pass
                    delete_message(token, args.channel_id, state["last_msg"])
                    state["last_msg"] = new_id
                    print(f"posted QR #{state['count']}", flush=True)
                rows = []
                if not line:
                    continue
            # Non-QR output: safe status text from wacli.
            if line.strip():
                print(f"wacli: {line[:200]}", flush=True)
    finally:
        if proc.poll() is None:
            if timed_out:
                proc.terminate()
            try:
                # After a scan, auth keeps running its first sync until idle.
                proc.wait(timeout=20 if timed_out else 900)
            except subprocess.TimeoutExpired:
                proc.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel-id", required=True)
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--account", default="")
    args = ap.parse_args()

    if is_linked(args.account):
        print("already linked; nothing to do")
        return 0

    os.makedirs(PAIR_DIR, mode=0o700, exist_ok=True)
    os.chmod(PAIR_DIR, 0o700)
    token = load_token()
    deadline = time.time() + args.minutes * 60
    state = {"last_msg": None, "count": 0}
    attempts = 0
    try:
        # wacli exits when one QR series times out (about 160 seconds), so
        # restart it until the phone links or the window ends.
        while time.time() < deadline and attempts < 12:
            attempts += 1
            run_auth_once(args, token, deadline, state)
            if is_linked(args.account):
                break
    finally:
        delete_message(token, args.channel_id, state["last_msg"])

    if is_linked(args.account):
        send_message(args.channel_id, "WhatsApp is linked on the server. Sending stays off until it has an Approve card.", token)
        print("linked")
        return 0
    send_message(args.channel_id,
                 "The WhatsApp link code expired before it was scanned. Reply **pair WhatsApp** for a fresh one.",
                 token)
    print("not linked")
    return 1


if __name__ == "__main__":
    sys.exit(main())
