#!/usr/bin/env python3
"""Post-send verification for approved Teams sends, with Discord report-back.

Mirror of slack-api/scripts/verify_slack_message.py for Microsoft Teams.. After EVERY approved Teams channel send the daemon spawns this
script, which READS the channel back through read_channel.py and reports the
outcome to the originating Discord thread. Three outcomes, each of which
produces a Discord message:

  1. Verified live    -> "Verified live in Teams" with the message id + webUrl.
  2. Send failed      -> "NOT live" with the exact error (rc, stderr).
  3. Verify not found -> send claimed success but the message was not found on
                         read-back -> "NOT live" with the not-found detail.

READ path: read_channel.py --json (delegated Graph, no per-message billing).
The Graph refresh token is referenced by Keychain ACCOUNT NAME only, passed as
an environment variable to read_channel.py; the value never enters argv.

REPORT path: Discord only, via send_message.py. This script sends NO new
outbound Teams or third-party message.

  A) After a successful send, when you have the returned message id:
       verify_teams_message.py --discord-channel-id <thread_id> \
         --team-id <id> --channel-id <id> [--reply-to <parentId>] \
         --expect-id <returned_message_id> --expect-text-file <sent_text> \
         [--refresh-keychain-account microsoft-teams-signin] \
         [--tenant-id <id>] [--client-id <id>] [--wait-sec 30]

  B) After a FAILED send (no id), to guarantee a Discord report:
       verify_teams_message.py --discord-channel-id <thread_id> \
         --send-failed --fail-reason "<exact error>" [--wait-sec 0]

If --expect-id is absent and --send-failed is not set, the verifier falls back
to content matching over the recent channel (or reply) history.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# scripts -> teams-api -> api -> utilities -> Skills -> x_System
XSYSTEM_DIR = SCRIPT_DIR.parents[4]
READ_CHANNEL = SCRIPT_DIR / "read_channel.py"
SEND_MESSAGE = (
    XSYSTEM_DIR
    / "Skills" / "utilities" / "api" / "discord-api" / "scripts" / "send_message.py"
)
DEFAULT_REFRESH_ACCOUNT = "microsoft-teams-signin"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    """Collapse whitespace the way read_channel.py's plain() does."""
    return re.sub(r"\s+", " ", text or "").strip()


def graph_env(args) -> dict:
    env = {**os.environ}
    account = (args.refresh_keychain_account or "").strip()
    if account:
        env["MS_GRAPH_REFRESH_ACCOUNT"] = account
    if args.tenant_id:
        env["MS_GRAPH_TENANT_ID"] = args.tenant_id
    if args.client_id:
        env["MS_GRAPH_CLIENT_ID"] = args.client_id
    if args.scopes:
        env["MS_GRAPH_SCOPES"] = args.scopes
    return env


def read_channel_rows(args, want_replies: bool) -> list[dict]:
    cmd = [sys.executable, str(READ_CHANNEL),
           "--team-id", args.team_id, "--channel-id", args.channel_id,
           "--top", "50", "--json"]
    if want_replies:
        cmd.append("--replies")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                         env=graph_env(args))
    if res.returncode != 0:
        raise RuntimeError(
            f"read_channel.py rc={res.returncode}: "
            f"{(res.stderr or res.stdout).strip()[:500]}")
    start = res.stdout.find("[")
    return json.loads(res.stdout[start:]) if start >= 0 else []


def find_message(rows: list[dict], reply_to: str, expect_id: str,
                 expect_hash: str) -> dict | None:
    """Locate the sent message by id (preferred) or by normalized text hash."""
    def matches(m: dict) -> bool:
        if expect_id:
            return str(m.get("id", "")) == str(expect_id)
        return expect_hash and sha256_text(normalize(m.get("text", ""))) == expect_hash

    if reply_to:
        for root in rows:
            if str(root.get("id", "")) != str(reply_to):
                continue
            for r in root.get("replies", []) or []:
                if matches(r):
                    return r
        return None
    for m in rows:
        if matches(m):
            return m
    return None


def split_message(text: str, limit: int = 1850) -> list[str]:
    if len(text) <= limit:
        return [text]
    out, rem = [], text
    while rem:
        out.append(rem[:limit])
        rem = rem[limit:]
    return out


def report_to_discord(discord_channel_id: str, message: str) -> bool:
    ok = True
    for chunk in split_message(message):
        cmd = [sys.executable, str(SEND_MESSAGE),
               "--channel-id", discord_channel_id, "--message", chunk]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if res.returncode != 0:
            sys.stderr.write(
                f"Discord report-back failed: {res.stderr.strip() or res.stdout.strip()}\n")
            ok = False
    return ok


def build_expect_text(args) -> str:
    if args.expect_text_file:
        return Path(args.expect_text_file).read_text()
    return args.expect_text or ""


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--discord-channel-id", required=True,
                   help="Discord thread/channel id to report the result back to.")
    p.add_argument("--team-id", default="")
    p.add_argument("--channel-id", default="")
    p.add_argument("--reply-to", default="", help="Parent message id if the send was a reply.")
    p.add_argument("--expect-id", default="", help="Teams message id returned by the send.")
    p.add_argument("--expect-text", default="")
    p.add_argument("--expect-text-file", default="")
    p.add_argument("--refresh-keychain-account", default=DEFAULT_REFRESH_ACCOUNT,
                   help="Keychain ACCOUNT NAME of the Graph refresh token (name only).")
    p.add_argument("--tenant-id", default="")
    p.add_argument("--client-id", default="")
    p.add_argument("--scopes", default="")
    p.add_argument("--wait-sec", type=int, default=30,
                   help="Seconds to wait before reading Teams (default 30).")
    p.add_argument("--label", default="Teams send")
    p.add_argument("--send-failed", action="store_true",
                   help="The send itself failed (rc!=0 or never ran). Report the error.")
    p.add_argument("--fail-reason", default="")
    args = p.parse_args()

    if args.send_failed:
        reason = args.fail_reason.strip() or "unknown error (send did not run or returned no detail)"
        msg = (f"NOT live in Teams ({args.label}). The send did not succeed.\n"
               f"Error: {reason}")
        if args.team_id and args.channel_id:
            msg += f"\nTarget: team {args.team_id}, channel {args.channel_id}"
        ok = report_to_discord(args.discord_channel_id, msg)
        print(json.dumps({"verified": False, "reported": ok, "path": "send_failed"}))
        return 0 if ok else 3

    if not args.team_id or not args.channel_id:
        ok = report_to_discord(
            args.discord_channel_id,
            f"NOT verifiable ({args.label}): no Teams team/channel id was provided "
            "to the verifier, so the message could not be read back. Investigate.")
        print(json.dumps({"verified": False, "reported": ok, "path": "no_channel"}))
        return 0 if ok else 3

    if args.wait_sec > 0:
        time.sleep(args.wait_sec)

    expect_text = build_expect_text(args)
    expect_hash = sha256_text(normalize(expect_text)) if expect_text else ""
    found = None
    lookup_error = ""
    try:
        rows = read_channel_rows(args, want_replies=bool(args.reply_to))
        found = find_message(rows, args.reply_to, args.expect_id, expect_hash)
        if found is None and not args.expect_id and not expect_hash:
            lookup_error = "no --expect-id and no --expect-text provided"
    except Exception as exc:  # noqa: BLE001
        lookup_error = f"read-back exception: {exc}"

    if found and not found.get("deleted"):
        live_id = str(found.get("id", ""))
        body = f"Verified live in Teams ({args.label}): message id {live_id}"
        if found.get("webUrl"):
            body += f"\n{found['webUrl']}"
        if expect_text:
            match = sha256_text(normalize(found.get("text", ""))) == expect_hash
            body += f"\nIntegrity: {'exact' if match else 'live but text differs from approved draft'}"
        ok = report_to_discord(args.discord_channel_id, body)
        print(json.dumps({"verified": True, "reported": ok, "id": live_id,
                          "webUrl": found.get("webUrl"), "path": "found"}))
        return 0 if ok else 3

    detail = lookup_error or ("message read back as deleted" if found else
                              "message not found on read-back")
    body = (f"NOT live in Teams ({args.label}). The send reported success but the "
            f"message could not be confirmed on read-back.\nDetail: {detail}")
    if args.expect_id:
        body += f"\nExpected id: {args.expect_id} in team {args.team_id}, channel {args.channel_id}"
    ok = report_to_discord(args.discord_channel_id, body)
    print(json.dumps({"verified": False, "reported": ok, "path": "not_found", "detail": detail}))
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
