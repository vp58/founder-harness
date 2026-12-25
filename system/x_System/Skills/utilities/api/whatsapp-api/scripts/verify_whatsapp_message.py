#!/usr/bin/env python3
"""Post-send check for approved WhatsApp sends, with Discord report-back.

The approval daemon spawns this after every whatsapp_send, success or failure.
Proof is the RECIPIENT's receipt, never our own copy. wacli stores every
message it sends, so finding our message in the local store proves nothing
(Incident: the owner could not see an approved reply in WhatsApp, and the
old check had only read our own copy). It reports to the Discord thread:

  1. Read / delivered -> the recipient's phone confirmed it.
  2. Accepted         -> WhatsApp took it, no receipt yet. Says exactly that. A
                         detached read-only watcher posts once if it arrives
                         within 45 minutes (the 20-minute sync brings it in).
  3. Send failed      -> "Not sent" with the exact error.
  4. Not found        -> the send reported success but there is no record.

It cannot see Owner's own phone, so it never claims a message shows there.

Sends nothing to WhatsApp. Reports to Discord only, via send_message.py.

  verify_whatsapp_message.py --discord-channel-id <thread> --chat <JID> \
      --expect-id <id> --expect-text-file <path> [--wait-sec 5]
  verify_whatsapp_message.py --discord-channel-id <thread> --send-failed \
      --fail-reason "<exact error>"
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPT_DIR = Path(__file__).resolve().parent
SEND_MESSAGE = SCRIPT_DIR.parents[1] / "discord-api" / "scripts" / "send_message.py"
WATCH_SEC = 45 * 60
WACLI = shutil.which("wacli") or str(Path.home() / ".local/bin/wacli")


def report(channel: str, text: str) -> bool:
    # Outcome notes never move cards or re-post
    # a card the owner has already tapped. Only a worker's reply moves a card down.
    res = subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", channel,
                          "--message", text], capture_output=True, text=True, timeout=45,
                         env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
    if res.returncode != 0:
        sys.stderr.write(f"Discord report-back failed: {res.stderr.strip() or res.stdout.strip()}\n")
    return res.returncode == 0


def delivery_state(m: dict) -> str:
    """read | delivered | accepted, from the recipient's receipts only."""
    if int(m.get("ReadBy") or 0) > 0:
        return "read"
    if int(m.get("DeliveredTo") or 0) > 0:
        return "delivered"
    return "accepted"


def outcome(name: str, at: str, state: str) -> str:
    if state == "read":
        return f"Delivered to {name}, sent {at}. Their phone shows it as read."
    if state == "delivered":
        return f"Delivered to {name}, sent {at}. Their phone confirmed it."
    return (f"WhatsApp accepted the message to {name} at {at}, but their phone has not confirmed it yet. "
            "I'll post here if it does.")


def watch(a) -> int:
    """Read-only poll of the local store; posts once, only when a receipt lands."""
    end = time.time() + WATCH_SEC
    while time.time() < end:
        time.sleep(60)
        try:
            verdict, info = read_back(a.chat, a.expect_id, "")
        except Exception:  # noqa: BLE001
            continue
        if verdict and info["state"] != "accepted":
            msg = outcome(person(a.label, info["chat_name"]), et(info["at"]), info["state"])
            return 0 if report(a.discord_channel_id, msg) else 1
    return 1


def start_watch(a, msg_id: str) -> None:
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--discord-channel-id", a.discord_channel_id,
                      "--chat", a.chat, "--label", a.label, "--expect-id", msg_id, "--watch"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def read_back(chat: str, expect_id: str, expect_text: str) -> tuple[bool | None, dict]:
    env = {**os.environ, "WACLI_READONLY": "1"}
    proc = subprocess.run([WACLI, "--json", "--read-only", "messages", "list", "--chat", chat,
                           "--from-me", "--limit", "10"], capture_output=True, text=True,
                          timeout=60, env=env)
    out = proc.stdout
    i = out.find("{")
    if i < 0:
        return None, {"detail": f"read failed rc={proc.returncode}: {(proc.stderr or out)[-300:]}"}
    doc = json.loads(out[i:])
    if not doc.get("success"):
        return None, {"detail": f"read failed: {doc.get('error')}"}
    msgs = (doc.get("data") or {}).get("messages", [])
    for m in msgs:
        if (expect_id and m.get("MsgID") == expect_id) or (
                not expect_id and expect_text and (m.get("Text") or "").strip() == expect_text.strip()):
            return True, {"id": m.get("MsgID"), "at": m.get("Timestamp"), "chat_name": m.get("ChatName") or chat,
                          "state": delivery_state(m)}
    return False, {"detail": f"message {expect_id or '(by text)'} not among the last {len(msgs)} sent in this chat"}


def person(label: str, chat_name: str = "") -> str:
    """The person's name, once. The daemon passes label "WhatsApp message to X";
    avoid repeating the recipient's name in the outcome note."""
    lab = (label or "").strip()
    for pre in ("WhatsApp message to ", "WhatsApp message"):
        if lab.startswith(pre):
            lab = lab[len(pre):].strip()
            break
    return (chat_name or lab or "this chat").strip()


def et(ts: str) -> str:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ZoneInfo("UTC"))
        return dt.strftime("%-I:%M %p ET")
    except Exception:  # noqa: BLE001
        return ts


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--discord-channel-id", required=True)
    p.add_argument("--chat", default="")
    p.add_argument("--label", default="WhatsApp message")
    p.add_argument("--expect-id", default="")
    p.add_argument("--expect-text", default="")
    p.add_argument("--expect-text-file", default="")
    p.add_argument("--send-failed", action="store_true")
    p.add_argument("--fail-reason", default="")
    p.add_argument("--wait-sec", type=int, default=5)
    p.add_argument("--no-report", action="store_true", help="print only (tests)")
    p.add_argument("--watch", action="store_true", help="internal: wait for a late receipt, post once")
    a = p.parse_args(argv)
    if a.watch:
        return watch(a)
    text = Path(a.expect_text_file).read_text() if a.expect_text_file else a.expect_text

    if a.send_failed:
        msg = f"Not sent to {person(a.label)}. Reason: {a.fail_reason[:1500] or 'unknown'}"
        print(msg)
        return 0 if a.no_report else (0 if report(a.discord_channel_id, msg) else 1)

    if a.wait_sec:
        time.sleep(a.wait_sec)
    verdict, info = read_back(a.chat, a.expect_id, text)
    if verdict is True:
        msg = outcome(person(a.label, info.get("chat_name") or ""), et(info.get("at", "")), info["state"])
    elif verdict is False:
        msg = f"{person(a.label)}: the send reported success but I found no record of the message. {info.get('detail')}"
    else:
        msg = f"{person(a.label)}: I could not confirm this message in the chat. {info.get('detail')}"
    print(msg)
    if a.no_report:
        return 0 if verdict else 1
    ok = report(a.discord_channel_id, msg)
    if verdict is True and info["state"] == "accepted":
        start_watch(a, info["id"])
    return 0 if (ok and verdict) else 1


if __name__ == "__main__":
    sys.exit(main())
