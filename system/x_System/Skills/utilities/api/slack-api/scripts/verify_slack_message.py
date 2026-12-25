#!/usr/bin/env python3
"""Post-send verification for approved Slack sends, with Discord report-back.

After EVERY approved Slack send,
confirm the message is live in Slack by READING Slack, then report the outcome
back to the originating Discord thread. No approved send may complete
silently. This covers three outcomes, each of which produces a Discord message:

  1. Verified live    -> "Verified live in Slack" with channel + ts (+ permalink).
  2. Send failed      -> "NOT live" with the exact error (rc, stderr, missing args).
  3. Verify not found  -> send claimed success but the message was not found on
                         read-back -> "NOT live" with the not-found detail.

A send can fail before Slack receives the request.
For example, if a worker builds a post_with_gate.py call missing
--token-keychain-account, argument parsing can exit with rc=2 and leave the operation in
failed/<sha>.json without notifying the requester. This verifier prevents that by
always posting to Discord, including on the send-failure path.

READ path: direct Slack Web API only (conversations.history for root posts,
conversations.replies for thread replies). The verifier uses a direct API
read. The configured Slack token is read from Keychain via get-secret.sh and only
ever placed in the Authorization header, never on a command line.

REPORT path: Discord only, via send_message.py. This script sends NO new
outbound Slack/third-party message. It reads Slack and reports to Discord.

Two ways to call it:

  A) After a successful send, when you already have the ts:
       verify_slack_message.py \
         --discord-channel-id <thread_id> \
         --channel <slack_channel> [--thread-ts <ts>] \
         --expect-ts <returned_message_ts> \
         --expect-text-file <path-to-sent-text> \
         [--token-keychain-account <keychain_account>] \
         [--wait-sec 60]

  B) After a FAILED send (no ts), to guarantee a Discord report:
       verify_slack_message.py \
         --discord-channel-id <thread_id> \
         --send-failed \
         --fail-reason "<exact error string>" \
         [--channel <slack_channel>] [--wait-sec 0]

If --expect-ts is absent and --send-failed is not set, the verifier falls back
to content matching: it scans recent history/replies for a message whose text
sha256 matches --expect-text(-file). This makes it usable even when the caller
could not capture the returned ts.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib import parse as urlparse
from urllib import error, request

SCRIPT_DIR = Path(__file__).resolve().parent
# scripts -> slack-api -> api -> utilities -> Skills -> x_System
XSYSTEM_DIR = SCRIPT_DIR.parents[4]
GET_SECRET = XSYSTEM_DIR / "Scripts" / "get-secret.sh"
SEND_MESSAGE = (
    XSYSTEM_DIR
    / "Skills" / "utilities" / "api" / "discord-api" / "scripts" / "send_message.py"
)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_user_token(account: str) -> str:
    if not GET_SECRET.exists():
        raise SystemExit(f"get-secret.sh not found at {GET_SECRET}")
    try:
        res = subprocess.run(
            ["bash", str(GET_SECRET), account],
            capture_output=True,
            text=True,
            env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"},
            check=False,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"Timed out after 60s reading Keychain secret '{account}'")
    if res.returncode != 0:
        raise SystemExit(
            f"Could not read Keychain secret '{account}' "
            f"(rc={res.returncode}): {res.stderr.strip()}"
        )
    token = res.stdout.strip()
    if not token.startswith("xox"):
        raise SystemExit(
            f"Keychain secret '{account}' did not return a Slack OAuth token "
            "(expected to start with 'xox')."
        )
    return token


def slack_get(token: str, method: str, params: dict) -> dict:
    qs = urlparse.urlencode({k: v for k, v in params.items() if v is not None})
    url = f"https://slack.com/api/{method}?{qs}"
    req = request.Request(url, headers={"Authorization": f"Bearer {token}"})
    # A Slack rate limit is transient. Back off and retry instead of reporting
    # a live message as missing.
    data: dict = {}
    for delay in (3.0, 7.0, 10.0, 15.0, None):
        try:
            with request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except error.HTTPError as exc:
            if exc.code != 429:
                raise
            data = {"ok": False, "error": "ratelimited"}
        if data.get("error") != "ratelimited" or delay is None:
            return data
        print(f"[verify-slack] {method} rate limited; retry in {delay:.0f}s", file=sys.stderr)
        time.sleep(delay)
    return data


def fetch_root(token: str, channel: str, ts: str) -> dict | None:
    """Return the message dict at ts in channel history, or None."""
    data = slack_get(
        token,
        "conversations.history",
        {"channel": channel, "latest": ts, "oldest": ts, "inclusive": "true", "limit": 1},
    )
    if not data.get("ok"):
        return {"_error": data.get("error")}
    msgs = data.get("messages") or []
    return msgs[0] if msgs else None


def resolve_root_thread_ts(token: str, channel: str, thread_ts: str) -> str:
    """Resolve the canonical root thread_ts when `thread_ts` is itself a reply.

    Slack attaches any reply sent with a non-root `thread_ts` to the parent
    thread's root `thread_ts`, so `conversations.replies(ts=reply_ts)` with
    oldest/latest filters misses sibling replies. Querying `limit=1` on
    `reply_ts` returns that reply with its canonical root `thread_ts`.
    """
    if not thread_ts:
        return ""
    data = slack_get(
        token,
        "conversations.replies",
        {"channel": channel, "ts": thread_ts, "limit": 1},
    )
    if not data.get("ok"):
        return thread_ts
    msgs = data.get("messages") or []
    if msgs:
        root = str(msgs[0].get("thread_ts") or "")
        if root:
            return root
    return thread_ts


def _fetch_reply_under(token: str, channel: str, thread_ts: str, ts: str) -> dict | None:
    data = slack_get(
        token,
        "conversations.replies",
        {"channel": channel, "ts": thread_ts, "latest": ts, "oldest": ts,
         "inclusive": "true", "limit": 50},
    )
    if not data.get("ok"):
        return {"_error": data.get("error")}
    for m in data.get("messages") or []:
        if str(m.get("ts", "")) == str(ts):
            return m
    return None


def fetch_reply(token: str, channel: str, thread_ts: str, ts: str) -> dict | None:
    """Return the reply at ts within thread_ts, or None.

    If `thread_ts` was itself a reply inside a parent thread (Slack silently
    re-parents replies to the root thread), resolve the canonical root
    `thread_ts` and retry, then fall back to looking up `ts` directly.
    """
    hit = _fetch_reply_under(token, channel, thread_ts, ts)
    if hit is not None:
        return hit

    root_ts = resolve_root_thread_ts(token, channel, thread_ts)
    if root_ts and root_ts != thread_ts:
        hit = _fetch_reply_under(token, channel, root_ts, ts)
        if hit is not None:
            return hit

    # Direct lookup by reply ts: Slack returns the exact reply message for ts.
    direct = slack_get(
        token,
        "conversations.replies",
        {"channel": channel, "ts": ts, "limit": 1},
    )
    if direct.get("ok"):
        for m in direct.get("messages") or []:
            if str(m.get("ts", "")) == str(ts):
                return m
    return None


def scan_for_text(token: str, channel: str, thread_ts: str, text_hash: str,
                  window_sec: int = 1200) -> dict | None:
    """Fallback: find a recent message whose text sha256 matches text_hash."""
    oldest = f"{time.time() - max(0, window_sec):.6f}"
    if thread_ts:
        tried: list[str] = [thread_ts]
        root_ts = resolve_root_thread_ts(token, channel, thread_ts)
        if root_ts and root_ts != thread_ts:
            tried.append(root_ts)
        for target_ts in tried:
            data = slack_get(
                token, "conversations.replies",
                {"channel": channel, "ts": target_ts, "oldest": oldest, "limit": 100},
            )
            if not data.get("ok"):
                return {"_error": data.get("error")}
            for m in data.get("messages") or []:
                if sha256_text(str(m.get("text", ""))).lower() == text_hash.lower():
                    return m
        return None
    data = slack_get(
        token, "conversations.history",
        {"channel": channel, "oldest": oldest, "limit": 100},
    )
    if not data.get("ok"):
        return {"_error": data.get("error")}
    for m in data.get("messages") or []:
        if sha256_text(str(m.get("text", ""))).lower() == text_hash.lower():
            return m
    return None


def get_permalink(token: str, channel: str, ts: str) -> str:
    try:
        data = slack_get(token, "chat.getPermalink", {"channel": channel, "message_ts": ts})
        if data.get("ok"):
            return str(data.get("permalink", ""))
    except Exception:
        pass
    return ""


def split_message(text: str, limit: int = 1850) -> list[str]:
    if len(text) <= limit:
        return [text]
    out, rem = [], text
    while rem:
        chunk = rem[:limit]
        out.append(chunk)
        rem = rem[limit:]
    return out


APPROVER_MENTION = "<@000000000000000000>"
ERRORS_CHANNEL_ID = "100000000007366903"


def report_to_discord(discord_channel_id: str, message: str) -> bool:
    """Post a fresh message to the originating Discord thread. Returns success.

    Any "NOT live" report pings the approver and is mirrored to the errors channel
    so a failed verification is easier to notice.
    """
    if message.startswith("NOT live"):
        message = f"{APPROVER_MENTION} {message}"
        if discord_channel_id != ERRORS_CHANNEL_ID:
            report_to_discord(ERRORS_CHANNEL_ID, ":rotating_light: " + message[len(APPROVER_MENTION) + 1:]
                              + f"\nThread: <#{discord_channel_id}>")
    ok = True
    for chunk in split_message(message):
        cmd = [sys.executable, str(SEND_MESSAGE),
               "--channel-id", discord_channel_id, "--message", chunk]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if res.returncode != 0:
            sys.stderr.write(
                f"Discord report-back failed: {res.stderr.strip() or res.stdout.strip()}\n"
            )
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
    p.add_argument("--channel", default="", help="Slack channel/group id of the send.")
    p.add_argument("--thread-ts", default="", help="Slack parent thread_ts if a reply.")
    p.add_argument("--expect-ts", default="", help="Slack message ts returned by the send.")
    p.add_argument("--expect-text", default="")
    p.add_argument("--expect-text-file", default="")
    p.add_argument("--token-keychain-account", default="slack-user-token")
    p.add_argument("--wait-sec", type=int, default=60,
                   help="Seconds to wait before reading Slack (default 60).")
    p.add_argument("--label", default="Slack send",
                   help="Short label for the Discord report (e.g. the channel name).")
    # Failure path: guarantees a Discord report even when no send occurred.
    p.add_argument("--send-failed", action="store_true",
                   help="The send itself failed (rc!=0 or never ran). Report the error.")
    p.add_argument("--fail-reason", default="", help="Exact error string for --send-failed.")
    args = p.parse_args()

    # ---- Failure path: report immediately, no Slack read needed. ----
    if args.send_failed:
        reason = args.fail_reason.strip() or "unknown error (send did not run or returned no detail)"
        msg = (
            f"NOT live in Slack ({args.label}). The send did not succeed.\n"
            f"Error: {reason}"
        )
        if args.channel:
            msg += f"\nTarget channel: {args.channel}"
        ok = report_to_discord(args.discord_channel_id, msg)
        print(json.dumps({"verified": False, "reported": ok, "path": "send_failed"}))
        return 0 if ok else 3

    if not args.channel:
        # Cannot verify without a channel; still report so we never go silent.
        ok = report_to_discord(
            args.discord_channel_id,
            f"NOT verifiable ({args.label}): no Slack channel id was provided to the "
            "verifier, so the message could not be read back. Investigate.",
        )
        print(json.dumps({"verified": False, "reported": ok, "path": "no_channel"}))
        return 0 if ok else 3

    if args.wait_sec > 0:
        time.sleep(args.wait_sec)

    try:
        token = load_user_token(args.token_keychain_account)
    except SystemExit as exc:
        ok = report_to_discord(
            args.discord_channel_id,
            f"NOT verifiable ({args.label}): could not load the Slack token to read "
            f"back the message. Error: {exc}",
        )
        print(json.dumps({"verified": False, "reported": ok, "path": "token_error"}))
        return 0 if ok else 3

    expect_text = build_expect_text(args)
    msg = None
    lookup_error = ""

    try:
        if args.expect_ts:
            if args.thread_ts:
                msg = fetch_reply(token, args.channel, args.thread_ts, args.expect_ts)
            else:
                msg = fetch_root(token, args.channel, args.expect_ts)
            if isinstance(msg, dict) and msg.get("_error"):
                lookup_error = str(msg.get("_error"))
                msg = None
        elif expect_text:
            hit = scan_for_text(token, args.channel, args.thread_ts, sha256_text(expect_text))
            if isinstance(hit, dict) and hit.get("_error"):
                lookup_error = str(hit.get("_error"))
                msg = None
            else:
                msg = hit
        else:
            lookup_error = "no --expect-ts and no --expect-text provided"
    except Exception as exc:  # noqa: BLE001
        lookup_error = f"read-back exception: {exc}"
        msg = None

    if msg and str(msg.get("ts", "")):
        live_ts = str(msg.get("ts", ""))
        permalink = get_permalink(token, args.channel, live_ts)
        loc = f"{args.channel} ts {live_ts}"
        body = f"Verified live in Slack ({args.label}): {loc}"
        if permalink:
            body += f"\n{permalink}"
        # If we have expected text, note whether stored text matched exactly.
        if expect_text:
            match = sha256_text(str(msg.get("text", ""))).lower() == sha256_text(expect_text).lower()
            body += f"\nIntegrity: {'exact' if match else 'live but text differs from approved draft'}"
        ok = report_to_discord(args.discord_channel_id, body)
        print(json.dumps({"verified": True, "reported": ok, "ts": live_ts, "path": "found"}))
        return 0 if ok else 3

    # Not found.
    detail = lookup_error or "message not found on read-back"
    body = (
        f"NOT live in Slack ({args.label}). The send reported success but the "
        f"message could not be confirmed on read-back.\nDetail: {detail}"
    )
    if args.expect_ts:
        body += f"\nExpected ts: {args.expect_ts} in {args.channel}"
    ok = report_to_discord(args.discord_channel_id, body)
    print(json.dumps({"verified": False, "reported": ok, "path": "not_found", "detail": detail}))
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
