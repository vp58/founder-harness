#!/usr/bin/env python3
"""Read-only Slack reads via the direct Slack Web API (NOT MCP).

This is the canonical read path for pulse / digest / company-pulse steps.
Store the Slack user OAuth token in macOS Keychain
and retrieve it via x_System/Scripts/get-secret.sh.

SECURITY: the token is read inside this process and only ever placed in the
Authorization header. It is NEVER passed on a shell command line, so the
vault security-validator hook does not trip.

This script does READS ONLY. It cannot post. Sending stays on
post_with_gate.py / post_to_auto_approved_channel.py per the standing rule.

Subcommands:
  channel-id   --name general
                 Resolve a channel name to its ID (lists public channels).
  history      --channel C123 [--oldest <unix>] [--hours 24] [--limit 50]
                 conversations.history for a channel id.
  scan         --channels general,sales,product [--hours 24] [--limit 30]
                 Resolve names, pull recent history for each, emit JSON.
  thread       --channel C123 --ts 1700000000.000100
                 Every message in one thread (parent plus all replies).

THREAD REPLIES ARE ON BY DEFAULT. Read each discussion in full
before drafting. conversations.history returns parents only,
so history and scan now call conversations.replies on every parent that has
replies, and also pull OLDER parents (up to --thread-lookback-days back) whose
latest reply falls inside the window. A draft can repeat an announcement
when research covers the parent message but misses updates in its
replies. --no-replies exists for health checks only, never for research or
before a draft.

Examples:
  python3 slack_read.py channel-id --name general
  python3 slack_read.py scan --channels general,sales,product --hours 24
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib import parse as urlparse
from urllib import request


def xsystem_dir() -> Path:
    # scripts/slack_read.py -> slack-api -> api -> utilities -> Skills -> x_System
    return Path(__file__).resolve().parents[5]


def load_user_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), "slack-user-token"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read the configured Slack OAuth secret from Keychain "
            f"(rc={result.returncode}): {result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token.startswith("xox"):
        raise SystemExit(
            "The configured Keychain secret did not return a Slack OAuth "
            "token (expected to start with 'xox')."
        )
    return token


def slack_get(token: str, method: str, params: dict) -> dict:
    qs = urlparse.urlencode({k: v for k, v in params.items() if v is not None})
    url = f"https://slack.com/api/{method}?{qs}"
    # Slack rate limits (HTTP 429) carry Retry-After. Honor it with a bounded
    # number of retries so a channel with many threads (one conversations.replies
    # call per thread) does not fail the whole read. Read-only; total wait capped.
    from urllib.error import HTTPError
    waited = 0.0
    for attempt in range(6):
        req = request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except HTTPError as e:
            if e.code != 429 or attempt == 5 or waited >= 120:
                raise
            try:
                delay = float(e.headers.get("Retry-After") or 5)
            except (TypeError, ValueError):
                delay = 5.0
            delay = max(1.0, min(delay, 60.0, 120 - waited))
            time.sleep(delay)
            waited += delay


def list_public_channels(token: str) -> dict:
    """Return {name: id} for channels the user can see (public and private)."""
    out = {}
    cursor = ""
    while True:
        data = slack_get(
            token,
            "conversations.list",
            {
                "limit": 1000,
                "types": "public_channel,private_channel",
                "exclude_archived": "true",
                "cursor": cursor or None,
            },
        )
        if not data.get("ok"):
            raise SystemExit(f"conversations.list failed: {data.get('error')}")
        for c in data.get("channels", []):
            out[c["name"]] = c["id"]
        cursor = (data.get("response_metadata") or {}).get("next_cursor") or ""
        if not cursor:
            break
    return out


def cmd_channel_id(token: str, args) -> None:
    chans = list_public_channels(token)
    cid = chans.get(args.name)
    if not cid:
        print(json.dumps({"ok": False, "error": "channel_not_found", "name": args.name}))
        sys.exit(1)
    print(json.dumps({"ok": True, "name": args.name, "id": cid}))


def fetch_history(token: str, channel: str, oldest: float, limit: int) -> dict:
    data = slack_get(
        token,
        "conversations.history",
        {"channel": channel, "oldest": f"{oldest:.6f}", "limit": limit},
    )
    return data


def fetch_replies(token: str, channel: str, ts: str) -> list:
    """All replies in a thread (excluding the parent), paginated."""
    out, cursor = [], None
    while True:
        data = slack_get(token, "conversations.replies",
                         {"channel": channel, "ts": ts, "limit": 200, "cursor": cursor})
        if not data.get("ok"):
            return [{"error": data.get("error", "unknown")}]
        for m in data.get("messages", []):
            if m.get("ts") != ts:
                out.append({"ts": m.get("ts"), "user": m.get("user"), "text": m.get("text", "")})
        cursor = (data.get("response_metadata") or {}).get("next_cursor")
        if not cursor or not data.get("has_more"):
            return out


def fetch_with_threads(token: str, channel: str, oldest: float, limit: int,
                       replies: bool = True, lookback_days: float = 45.0) -> dict:
    """History plus every thread reply. Parents older than `oldest` are kept
    when their latest reply is inside the window, so new replies on old
    threads are never missed."""
    if not replies:
        data = fetch_history(token, channel, oldest, limit)
        if not data.get("ok"):
            return data
        return {"ok": True, "messages": [
            {"ts": m.get("ts"), "user": m.get("user"), "text": m.get("text", "")}
            for m in data.get("messages", []) if m.get("type") == "message"]}
    wide = oldest - lookback_days * 86400
    raw, cursor = [], None
    while True:
        data = slack_get(token, "conversations.history",
                         {"channel": channel, "oldest": f"{wide:.6f}", "limit": 200, "cursor": cursor})
        if not data.get("ok"):
            return data
        raw += data.get("messages", [])
        cursor = (data.get("response_metadata") or {}).get("next_cursor")
        if not cursor or not data.get("has_more") or len(raw) >= max(limit, 1000):
            break
    msgs = []
    for m in raw:
        if m.get("type") != "message":
            continue
        ts = float(m.get("ts") or 0)
        latest = float(m.get("latest_reply") or 0)
        if ts < oldest and latest < oldest:
            continue
        row = {"ts": m.get("ts"), "user": m.get("user"), "text": m.get("text", ""),
               "reply_count": m.get("reply_count", 0)}
        if m.get("reply_count"):
            row["replies"] = fetch_replies(token, channel, m["ts"])
        msgs.append(row)
    return {"ok": True, "messages": msgs[:limit] if limit else msgs}


def cmd_thread(token: str, args) -> None:
    data = slack_get(token, "conversations.replies",
                     {"channel": args.channel, "ts": args.ts, "limit": 1})
    if not data.get("ok"):
        print(json.dumps({"ok": False, "error": data.get("error"), "channel": args.channel}))
        sys.exit(1)
    parent = (data.get("messages") or [{}])[0]
    print(json.dumps({"ok": True, "channel": args.channel,
                      "parent": {"ts": parent.get("ts"), "user": parent.get("user"), "text": parent.get("text", "")},
                      "replies": fetch_replies(token, args.channel, args.ts)}))


def cmd_history(token: str, args) -> None:
    oldest = args.oldest if args.oldest is not None else time.time() - args.hours * 3600
    data = fetch_with_threads(token, args.channel, oldest, args.limit,
                              replies=not args.no_replies, lookback_days=args.thread_lookback_days)
    if not data.get("ok"):
        print(json.dumps({"ok": False, "error": data.get("error"), "channel": args.channel}))
        sys.exit(1)
    msgs = data["messages"]
    print(json.dumps({"ok": True, "channel": args.channel, "count": len(msgs),
                      "replies_included": not args.no_replies, "messages": msgs}))


def cmd_scan(token: str, args) -> None:
    names = [n.strip().lstrip("#") for n in args.channels.split(",") if n.strip()]
    chans = list_public_channels(token)
    oldest = time.time() - args.hours * 3600
    result = {"ok": True, "hours": args.hours, "channels": {}}
    for name in names:
        cid = chans.get(name)
        if not cid:
            result["channels"][name] = {"status": "not_found_or_not_member"}
            continue
        data = fetch_with_threads(token, cid, oldest, args.limit,
                                  replies=not args.no_replies, lookback_days=args.thread_lookback_days)
        if not data.get("ok"):
            result["channels"][name] = {"status": "error", "error": data.get("error")}
            continue
        msgs = data["messages"]
        result["channels"][name] = {"status": "ok", "id": cid, "count": len(msgs), "messages": msgs}
    print(json.dumps(result))


def main() -> None:
    p = argparse.ArgumentParser(description="Read-only Slack reads via direct Slack Web API.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pc = sub.add_parser("channel-id")
    pc.add_argument("--name", required=True)

    ph = sub.add_parser("history")
    ph.add_argument("--channel", required=True)
    ph.add_argument("--oldest", type=float, default=None)
    ph.add_argument("--hours", type=float, default=24.0)
    ph.add_argument("--limit", type=int, default=50)
    ph.add_argument("--no-replies", action="store_true")
    ph.add_argument("--thread-lookback-days", type=float, default=45.0)

    ps = sub.add_parser("scan")
    ps.add_argument("--channels", required=True)
    ps.add_argument("--hours", type=float, default=24.0)
    ps.add_argument("--limit", type=int, default=30)
    ps.add_argument("--no-replies", action="store_true")
    ps.add_argument("--thread-lookback-days", type=float, default=45.0)

    pt = sub.add_parser("thread")
    pt.add_argument("--channel", required=True)
    pt.add_argument("--ts", required=True)

    args = p.parse_args()
    token = load_user_token()
    if args.cmd == "channel-id":
        cmd_channel_id(token, args)
    elif args.cmd == "history":
        cmd_history(token, args)
    elif args.cmd == "scan":
        cmd_scan(token, args)
    elif args.cmd == "thread":
        cmd_thread(token, args)


if __name__ == "__main__":
    main()
