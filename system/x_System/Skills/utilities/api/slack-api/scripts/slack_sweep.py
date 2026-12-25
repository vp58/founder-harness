#!/usr/bin/env python3
"""Workspace-wide Slack keyword sweep WITHOUT the search:read scopes.

Why this exists
---------------
`search.messages` and `assistant.search.*` require message-search scopes the
configured Slack user token does not have, and granting them is a
security-sensitive decision reserved for the workspace owner.
The recording/transcript sweep does not actually need
workspace search: it needs "everything Owner can see in the last N hours".

That is fully reachable with scopes the token ALREADY has:
  users.conversations  (channels:read, groups:read, im:read, mpim:read)
  conversations.history (channels:history, groups:history, im:history,
                         mpim:history)

So this script enumerates every conversation Owner is a member of, pulls the
recent history window for each, and keyword-matches client side.

Workspace sweep performance notes:
  Enumerating hundreds of conversations typically takes only a few seconds.
  947/947 histories readable, 0 failures, 0 rate-limit errors
  24h window: 486 messages scanned, 711s wall clock

Scope and limits (read these before relying on it)
--------------------------------------------------
- This is a BOUNDED-WINDOW scan, not a replacement for workspace search.
  It answers "what was said in the last N hours". It cannot cheaply answer
  "find that thread from April" without scanning a correspondingly huge window.
- It only covers conversations Owner is a member of. Public channels they have
  not joined are invisible here; real `search.messages` would see them.
- Bot firehose channels dominate naive keyword matching. A single
  integration feed channel can generate most keyword hits, all
  historical Salesforce notes replayed by an integration, none of them
  meeting notes. DEFAULT_DENY exists for exactly this.

READ ONLY. This script cannot post. Sending stays on post_with_gate.py.

SECURITY: the token is read inside this process via get-secret.sh and only
ever placed in the Authorization header. It is never passed on a command line.

Usage:
  python3 slack_sweep.py --hours 24
  python3 slack_sweep.py --hours 24 --terms "transcript,meeting notes" --json
  python3 slack_sweep.py --hours 48 --types public_channel,private_channel

Wall-clock budget
------------------------------------
A healthy 24h sweep of ~950 conversations takes ~12 minutes, and on hosts
where a share of outbound TLS handshakes black-hole, each stalled request can
cost 30s x 4 attempts. Callers run this inside a 600s tool timeout; without
a budget, long sweeps get pushed to the background mid-read and can stall
(for example, a scheduled briefing or outreach job, which can then hit its
45 minute cron cap). --deadline-seconds (default 480) stops the sweep cleanly
before any 600s caller cap and reports it as INCOMPLETE: ok=false,
incomplete=true, conversations_unscanned=N, exit 1. Partial coverage is never
reported as a clean zero.

Activity-first scan order
--------------------------------------------
Short-budget callers (such as a four-minute midday-ping run) cannot finish
a large workspace in one pass; without ordering, scans stop partway through,
with the cut falling wherever the API listing order happens to put it. The
sweep now remembers the newest message timestamp it has seen per
conversation (host-local state, never the vault) and scans in this order:
  1. conversations active in the last 14 days, newest activity first
  2. conversations never seen before (DMs, then group DMs, private, public)
  3. older or never-active conversations, newest activity first
Coverage reporting is unchanged: anything unscanned is still reported as
INCOMPLETE with a count. The unscanned tail is now the least active part of
the workspace instead of an arbitrary slice.

Cold-conversation check cache
------------------------------------------------
Slack's conversations.history is rate limited to about
90 calls a minute sustained for this token (HTTP 429, Retry-After 10 after a
burst of ~100). A full pass over ~950 conversations therefore needs about
10.5 minutes, and a 480-second budget cannot finish a full live sweep on a
large workspace. Morning
Pulse, the nightly helper, follow-up driver (21 days) and relationship
nudge (7 days) all stopped at 718 to 751 of ~952. Parallel requests do not
help: the limit is per method, not per connection. search.messages is not an
option because the default token does not include the search:read scope.

Only ~140 conversations had any message in the last 14 days. So each
history call now asks for the newest page WITHOUT an oldest bound and filters
the window client side, which costs nothing extra and records the
conversation's true newest top-level message timestamp. That exact fact is
kept per conversation with the time it was checked (host-local state, ids and
timestamps only, never message text). A conversation is COLD when its newest
message, as of a check made within --cold-cache-hours (default 12), predates
both the requested window and the last 14 days. When the deadline arrives,
cold conversations not re-read in this pass are covered by that recent
empty check instead of being reported unscanned. Live reading order: active
in the last 14 days first, then never-checked conversations, then cold ones
with the oldest check first, so successive passes rotate through the cold set.
Cold conversations checked within the last hour are not re-read at all, so
back-to-back sweeps finish early.
The output reports conversations_live, conversations_cold_cached and
cold_cache_max_age_seconds so callers can see exactly what was reused; the
only unverified gap is a message posted to a dormant conversation after its
last check. --cold-cache-hours 0 disables reuse (strict live-only mode).
Pagination follows has_more until the window is covered (max 20 pages), so
busy channels are no longer silently cut at --limit messages.

Thread reply cache and parallel replies
----------------------------------------------------------
Without caching, a 90-day sweep on a large workspace can stall
after only a handful of active conversations; serial fetching makes only a few dozen
history calls and 415 conversations.replies calls (173 of 180 seconds) for
just 8 busy conversations: every thread parent in a 90-day window was
re-expanded serially on every run. Each thread is now cached by
(conversation, thread ts) with its latest_reply and reply_count; a thread
whose parent still shows the same latest_reply and reply_count is served
from the cache and only new or changed threads are fetched, by
--reply-workers parallel readers (default 6, one keep-alive connection
each). The cache is host-local, 0600, outside the vault, never committed,
and prunes threads with no reply in 120 days. A thread that cannot be read
leaves its conversation unverified (not marked checked), never silently
partial. --no-reply-cache forces every thread live.

Resume mode (reading only leftover conversations on a second pass and
reporting ok for that subset) is intentionally unsupported because it makes a
partial pass look complete. --no-resume is still accepted and ignored.
"""
from __future__ import annotations
import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib import parse as urlparse

API = "https://slack.com/api/"

# Recording / transcript sweep vocabulary. Override with --terms.
DEFAULT_TERMS = [
    "meeting note", "meeting notes", "transcript", "recording", "huddle",
    "recap", "action item", "otter", "fathom", "granola", "fireflies",
    "zoom.us/rec", "gong.io",
]

# Integration firehoses that replay historical records and swamp keyword hits.
# See the module docstring for rationale.
DEFAULT_DENY = ["feed-productboard-feedback"]


def xsystem_dir() -> Path:
    return Path(__file__).resolve().parents[5]


def load_user_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), "slack-user-token"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read Keychain secret 'slack-user-token' "
            f"(rc={result.returncode}): {result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token.startswith("xox"):
        raise SystemExit("'slack-user-token' did not return a Slack OAuth token")
    return token


class _KeepAlive:
    """One reused HTTPS connection to slack.com for the whole sweep.

    Fresh TCP connects to
    slack.com can stall at SYN, and urllib opens a new connection per
    request while its timeout applies per socket operation and per resolved
    address, so single calls took 20s and 40s and a ~950 conversation sweep
    read only 14 conversations in 60s. Reusing one keep-alive connection pays
    the handshake once; a failed connect is dropped and retried quickly.
    """

    def __init__(self, host: str = "slack.com", timeout: float = 10.0):
        self.host, self.timeout, self.conn = host, timeout, None

    def get(self, path: str, token: str, timeout: float):
        if self.conn is None or self.timeout != timeout:
            self.close()
            self.timeout = timeout
            self.conn = http.client.HTTPSConnection(self.host, timeout=timeout)
        try:
            self.conn.request("GET", path, headers={
                "Authorization": "Bearer " + token, "Connection": "keep-alive"})
            resp = self.conn.getresponse()
            body = resp.read()
            return resp.status, resp.getheader("Retry-After"), body
        except Exception:
            self.close()
            raise

    def close(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
        self.conn = None


import threading
_TLS = threading.local()


class _PerThread:
    """One keep-alive connection per worker thread (http.client is not thread safe)."""

    def get(self, path, token, timeout):
        conn = getattr(_TLS, "conn", None)
        if conn is None:
            conn = _TLS.conn = _KeepAlive()
        return conn.get(path, token, timeout)


_HTTP = _PerThread()


# Seconds to wait before the one re-read of rate-limited conversations.
RATELIMIT_RETRY_PAUSE = 30.0


def _pause(seconds: float, deadline: float | None) -> None:
    if deadline is not None:
        seconds = min(seconds, max(0.0, deadline - time.time()))
    if seconds > 0:
        time.sleep(seconds)


def call(token: str, method: str, params: dict, attempts: int = 4,
         deadline: float | None = None, timeout: float = 10) -> dict:
    path = "/api/" + method
    if params:
        path += "?" + urlparse.urlencode(params)
    err = "unknown"
    for attempt in range(attempts):
        if deadline is not None and time.time() >= deadline:
            return {"ok": False, "error": "deadline_exceeded"}
        try:
            status, retry_after, raw = _HTTP.get(path, token, timeout)
        except Exception as exc:  # connect/TLS/read stall, keep the sweep alive
            err = f"{type(exc).__name__}: {exc}"
            _pause(1 + attempt, deadline)
            continue
        if status == 429:
            _pause(float(retry_after or 2), deadline)
            err = "ratelimited"
            continue
        if status != 200:
            return {"ok": False, "error": f"http{status}"}
        data = json.loads(raw.decode())
        if data.get("error") == "ratelimited":
            _pause(2 + attempt * 2, deadline)
            err = "ratelimited"
            continue
        return data
    return {"ok": False, "error": err}


def list_conversations(token: str, types: str) -> list:
    out, cursor = [], None
    while True:
        params = {"types": types, "limit": 200, "exclude_archived": "true"}
        if cursor:
            params["cursor"] = cursor
        data = call(token, "users.conversations", params, attempts=6)
        if not data.get("ok"):
            raise SystemExit(f"users.conversations failed: {data.get('error')}")
        out += data.get("channels", [])
        cursor = data.get("response_metadata", {}).get("next_cursor")
        if not cursor:
            return out


ACTIVITY_STATE = Path(os.environ.get(
    "SLACK_SWEEP_ACTIVITY_STATE",
    str(Path.home() / ".local" / "state" / "harness" / "slack-sweep-activity.json")))
RECENT_WINDOW_SECONDS = 14 * 86400
_TYPE_RANK = {"im": 0, "mpim": 1, "private": 2, "public": 3}


def load_activity(path: Path) -> dict:
    """Newest message ts seen per conversation id. Missing or corrupt state
    is not an error: the sweep simply falls back to type order."""
    try:
        data = json.loads(path.read_text())
        return {k: float(v) for k, v in data.get("latest", {}).items()}
    except Exception:
        return {}


def save_activity(path: Path, latest: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"schema_version": 1, "latest": latest}))
        os.replace(tmp, path)
    except Exception as exc:  # ordering hint only; never fail the sweep on it
        print(f"slack_sweep: activity state not saved: {exc}", file=sys.stderr)


def load_checked(path: Path) -> dict:
    """Per conversation [checked_at, newest_ts] from the activity state file.
    newest_ts is the conversation's true newest top-level message timestamp at
    checked_at (0.0 for an empty conversation). Missing or corrupt state means
    no cache, which only costs coverage speed, never correctness."""
    try:
        data = json.loads(path.read_text())
        out = {}
        for key, value in data.get("checked", {}).items():
            out[key] = (float(value[0]), float(value[1]))
        return out
    except Exception:
        return {}


def save_state(path: Path, latest: dict, checked: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({
            "schema_version": 2,
            "latest": latest,
            "checked": {k: [v[0], v[1]] for k, v in checked.items()},
        }))
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception as exc:  # cache only; never fail the sweep on it
        print(f"slack_sweep: activity state not saved: {exc}", file=sys.stderr)


def is_cold(conv_id: str, checked: dict, now: float, oldest: float,
            max_age_seconds: float) -> bool:
    """True when a recent check proved no message inside the window and no
    activity in the last 14 days. See the module doc."""
    if max_age_seconds <= 0 or conv_id not in checked:
        return False
    checked_at, newest = checked[conv_id]
    if now - checked_at > max_age_seconds:
        return False
    return newest < oldest and newest < now - RECENT_WINDOW_SECONDS


def order_for_scan(convs: list, latest: dict, checked: dict, now: float,
                   oldest: float, max_age_seconds: float) -> list:
    """Live-read order: anything that might have window messages first (by
    activity), then cold conversations with the oldest check first."""
    warm, cold = [], []
    for conv in convs:
        (cold if is_cold(conv["id"], checked, now, oldest, max_age_seconds)
         else warm).append(conv)
    cold.sort(key=lambda c: checked[c["id"]][0])
    return order_by_activity(warm, latest, now) + cold


MAX_PAGES = 20
# A cold conversation checked within this long is not re-read in a new pass.
COLD_REFRESH_SECONDS = 3600

# Thread reply cache. See the module doc.
REPLY_CACHE = Path(os.environ.get(
    "SLACK_SWEEP_REPLY_CACHE",
    str(Path.home() / ".local" / "state" / "harness" / "slack-sweep-replies.json")))
REPLY_CACHE_KEEP_SECONDS = 120 * 86400
REPLY_FIELDS = ("ts", "thread_ts", "user", "text")


def load_reply_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
        return data.get("threads", {}) if data.get("schema_version") == 1 else {}
    except Exception:
        return {}


def save_reply_cache(path: Path, threads: dict) -> None:
    cutoff = time.time() - REPLY_CACHE_KEEP_SECONDS
    keep = {k: v for k, v in threads.items() if float(v.get("latest_reply") or 0) >= cutoff}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump({"schema_version": 1, "threads": keep}, fh)
        os.replace(tmp, path)
    except Exception as exc:  # cache only; never fail the sweep on it
        print(f"slack_sweep: reply cache not saved: {exc}", file=sys.stderr)


def fetch_replies(token: str, conv_id: str, msg: dict, deadline: float) -> dict:
    """All replies of one thread, following cursors. {ok, replies, error}."""
    out, cursor = [], None
    for _ in range(MAX_PAGES):
        params = {"channel": conv_id, "ts": msg.get("ts"), "limit": 200}
        if cursor:
            params["cursor"] = cursor
        rep = call(token, "conversations.replies", params, attempts=8, deadline=deadline)
        if not rep.get("ok"):
            if rep.get("error") == "thread_not_found":  # parent deleted: no replies to read
                return {"ok": True, "replies": out}
            return {"ok": False, "error": rep.get("error", "unknown"), "replies": out}
        out += [{k: r.get(k) for k in REPLY_FIELDS} for r in rep.get("messages", [])
                if r.get("ts") != msg.get("ts")]
        cursor = (rep.get("response_metadata") or {}).get("next_cursor")
        if not rep.get("has_more") or not cursor:
            return {"ok": True, "replies": out}
    return {"ok": True, "replies": out}


def read_window(token: str, conv_id: str, oldest: float, limit: int,
                deadline: float) -> dict:
    """Read every top-level message at or after `oldest`, newest first.

    No `oldest` is sent to Slack, so the first page also reveals the true
    newest message even when the window is empty (same one call).
    Returns {status: ok|error|deadline, error, messages, newest, truncated}.
    """
    messages, newest, cursor = [], None, None
    for page in range(MAX_PAGES):
        params = {"channel": conv_id, "limit": limit}
        if cursor:
            params["cursor"] = cursor
        data = call(token, "conversations.history", params, deadline=deadline)
        if data.get("error") == "deadline_exceeded":
            return {"status": "deadline", "messages": messages, "newest": newest}
        if not data.get("ok"):
            return {"status": "error", "error": data.get("error", "unknown"),
                    "messages": messages, "newest": newest}
        page_msgs = data.get("messages", [])
        reached_older = False
        for msg in page_msgs:
            try:
                ts = float(msg.get("ts") or 0)
            except (TypeError, ValueError):
                ts = 0.0
            if newest is None or ts > newest:
                newest = ts
            try:
                latest_reply = float(msg.get("latest_reply") or 0)
            except (TypeError, ValueError):
                latest_reply = 0.0
            if ts >= oldest or latest_reply >= oldest:
                messages.append(msg)
            if ts < oldest:
                reached_older = True
        cursor = (data.get("response_metadata") or {}).get("next_cursor")
        if reached_older or not data.get("has_more") or not cursor or not page_msgs:
            return {"status": "ok", "messages": messages,
                    "newest": newest if newest is not None else 0.0,
                    "truncated": False}
    return {"status": "ok", "messages": messages,
            "newest": newest if newest is not None else 0.0, "truncated": True}


def _conv_type(conv: dict) -> str:
    if conv.get("is_im"):
        return "im"
    if conv.get("is_mpim"):
        return "mpim"
    if conv.get("is_private"):
        return "private"
    return "public"


def order_by_activity(convs: list, latest: dict, now: float) -> list:
    """Recently active first, then never-seen, then stale (see module doc)."""
    def key(conv):
        ts = latest.get(conv.get("id"))
        rank = _TYPE_RANK[_conv_type(conv)]
        if ts is not None and now - ts <= RECENT_WINDOW_SECONDS:
            return (0, -ts, rank)
        if ts is None:
            return (1, 0.0, rank)
        return (2, -ts, rank)
    return sorted(convs, key=key)


def conv_label(conv: dict) -> str:
    name = conv.get("name")
    if name:
        return name
    if conv.get("is_im"):
        return "DM:" + (conv.get("user") or conv["id"])
    return conv["id"]


# Stored hit text length. Full-corpus builders (e.g. a corpus script using
# --build-corpus) need full text so a mention past 500 chars is found.
HIT_TEXT_CHARS = int(os.environ.get("SLACK_SWEEP_HIT_TEXT_CHARS", "500"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float, default=24.0)
    ap.add_argument("--terms", help="comma-separated keywords (default: recording vocabulary)")
    ap.add_argument("--all", action="store_true",
                    help="return every human message in the window, no keyword filter (readers that judge everything, e.g. the team spark coach)")
    ap.add_argument("--types", default="public_channel,private_channel,mpim,im")
    ap.add_argument("--deny", help="comma-separated conversation names to skip")
    ap.add_argument("--no-deny", action="store_true", help="disable the default denylist")
    ap.add_argument("--limit", type=int, default=200, help="max messages per conversation")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--deadline-seconds", type=float, default=480.0,
                    help="total wall-clock budget; the sweep stops and reports "
                         "incomplete coverage when it is reached (default 480)")
    ap.add_argument("--no-resume", action="store_true",
                    help="accepted for compatibility; resume mode is unsupported")
    ap.add_argument("--cold-cache-hours", type=float, default=12.0,
                    help="reuse a check younger than this for conversations with no "
                         "message in the window or the last 14 days (0 = live only)")
    ap.add_argument("--reply-workers", type=int, default=6,
                    help="parallel conversations.replies readers (default 6)")
    ap.add_argument("--no-reply-cache", action="store_true",
                    help="fetch every thread live and do not read or write the reply cache")
    args = ap.parse_args()

    # --all: an empty pattern matches every message. Without it, no --terms means the
    # recording vocabulary, NOT "everything".
    terms = [] if args.all else ([t.strip() for t in args.terms.split(",")] if args.terms else DEFAULT_TERMS)
    terms = [t for t in terms if t]
    deny = [] if args.no_deny else list(DEFAULT_DENY)
    if args.deny:
        deny += [d.strip() for d in args.deny.split(",") if d.strip()]
    rx = re.compile("|".join(re.escape(t) for t in terms), re.I)

    token = load_user_token()
    started = time.time()
    convs = list_conversations(token, args.types)
    latest = load_activity(ACTIVITY_STATE)
    checked = load_checked(ACTIVITY_STATE)
    oldest = time.time() - args.hours * 3600
    max_age = args.cold_cache_hours * 3600
    deadline = started + args.deadline_seconds

    hits, failures, scanned, readable, skipped = [], {}, 0, 0, 0
    candidates = []
    for conv in convs:
        if conv_label(conv) in deny:
            skipped += 1
        else:
            candidates.append(conv)
    candidates = order_for_scan(candidates, latest, checked, time.time(),
                                oldest, max_age)

    stopped_at = len(candidates)
    truncated = 0
    reply_cache = {} if args.no_reply_cache else load_reply_cache(REPLY_CACHE)
    reply_stats = {"cached": 0, "fetched": 0, "failed": 0}
    reply_errors = {}
    last_cache_save = time.time()
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=max(1, args.reply_workers))
    refresh_age = min(max_age, COLD_REFRESH_SECONDS)
    counts = {"readable": 0, "truncated": 0, "scanned": 0, "last_cache_save": time.time()}

    def scan_one(conv: dict) -> str:
        """Read one conversation live. Returns "ok", "deadline" or an error name."""
        label = conv_label(conv)
        res = read_window(token, conv["id"], oldest, args.limit, deadline)
        if res["status"] == "deadline":
            return "deadline"
        if res["status"] == "error":
            return res.get("error", "unknown")
        counts["readable"] += 1
        if res.get("truncated"):
            counts["truncated"] += 1
        newest = res["newest"]
        checked[conv["id"]] = (time.time(), newest)
        if newest and newest > latest.get(conv["id"], 0.0):
            latest[conv["id"]] = newest
        # Expand every thread (P0: read every reply).
        # conversations.history returns parents only; replies come from
        # conversations.replies. Parents on the pages read whose latest
        # reply is in the window are included above.
        # A thread whose latest_reply and reply_count match the cache is
        # served from the cache; only new or changed threads are fetched,
        # in parallel. A thread that cannot be read leaves the
        # conversation unverified, never silently skipped.
        expanded, todo = [], []
        for msg in res["messages"]:
            expanded.append(msg)
            if not msg.get("reply_count"):
                continue
            key = conv["id"] + ":" + str(msg.get("ts"))
            hit = reply_cache.get(key)
            if (hit and hit.get("latest_reply") == msg.get("latest_reply")
                    and hit.get("reply_count") == msg.get("reply_count")):
                expanded += hit["replies"]
                reply_stats["cached"] += 1
            else:
                todo.append((key, msg))
        thread_failed = False
        if todo:
            futs = {pool.submit(fetch_replies, token, conv["id"], m, deadline): (k, m)
                    for k, m in todo}
            for fut in futs:
                key, msg = futs[fut]
                rep = fut.result()
                if rep["ok"]:
                    reply_cache[key] = {"latest_reply": msg.get("latest_reply"),
                                        "reply_count": msg.get("reply_count"),
                                        "replies": rep["replies"]}
                    expanded += rep["replies"]
                    reply_stats["fetched"] += 1
                else:
                    thread_failed = True
                    reply_stats["failed"] += 1
                    reply_errors[rep.get("error", "unknown")] = reply_errors.get(rep.get("error", "unknown"), 0) + 1
        if thread_failed:
            # Deadline or error mid-conversation: do not mark it checked.
            checked.pop(conv["id"], None)
            counts["readable"] -= 1
            if time.time() >= deadline:
                return "deadline"
            return "thread_replies"
        if time.time() - counts["last_cache_save"] > 60:
            save_reply_cache(REPLY_CACHE, reply_cache)
            counts["last_cache_save"] = time.time()
        for msg in expanded:
            counts["scanned"] += 1
            text = msg.get("text") or ""
            if rx.search(text):
                hits.append({
                    "conversation": label,
                    "channel_id": conv["id"],
                    "ts": msg.get("ts"),
                    "thread_ts": msg.get("thread_ts"),
                    "user": msg.get("user"),
                    "text": text[:HIT_TEXT_CHARS],
                    "permalink": None,
                })
        return "ok"

    # A conversation whose history read was still rate limited after call()'s
    # own retries is not failed on the spot: it gets one more read after the
    # main pass, once the per-method window has cooled (otherwise a
    # full-corpus sweep can fail on a few rate-limited channels with
    # 1,000+ seconds of budget left). Still rate limited, or no budget left,
    # means a counted failure and ok=false, exactly as before.
    rl_retry = []
    for index, conv in enumerate(candidates):
        if time.time() >= deadline:
            stopped_at = index
            break
        # Cold conversations come last, oldest check first; once one was
        # checked very recently, so were all the rest. Stop re-reading.
        if is_cold(conv["id"], checked, time.time(), oldest, refresh_age):
            stopped_at = index
            break
        status = scan_one(conv)
        if status == "deadline":
            stopped_at = index
            break
        if status == "ratelimited":
            rl_retry.append(conv)
        elif status != "ok":
            failures[status] = failures.get(status, 0) + 1
    if rl_retry:
        _pause(RATELIMIT_RETRY_PAUSE, deadline)
        for conv in rl_retry:
            status = scan_one(conv) if time.time() < deadline else "ratelimited"
            if status == "deadline":
                status = "ratelimited"
            if status != "ok":
                failures[status] = failures.get(status, 0) + 1
    readable, truncated, scanned = counts["readable"], counts["truncated"], counts["scanned"]

    # The tail not read live: covered only if a recent check proved it cold.
    now = time.time()
    cold_cached, unscanned, cache_ages = 0, 0, []
    for conv in candidates[stopped_at:]:
        if is_cold(conv["id"], checked, now, oldest, max_age):
            cold_cached += 1
            cache_ages.append(now - checked[conv["id"]][0])
        else:
            unscanned += 1

    pool.shutdown(wait=False, cancel_futures=True)
    save_state(ACTIVITY_STATE, latest, checked)
    if not args.no_reply_cache:
        save_reply_cache(REPLY_CACHE, reply_cache)

    result = {
        "ok": not failures and not unscanned,
        "scan_order": "recent_activity_first_then_cold_oldest_check",
        "incomplete": bool(unscanned),
        "conversations_unscanned": unscanned,
        "deadline_seconds": args.deadline_seconds,
        "hours": args.hours,
        "conversations_total": len(convs),
        "conversations_readable": readable,
        "conversations_live": readable,
        "conversations_cold_cached": cold_cached,
        "cold_cache_hours": args.cold_cache_hours,
        "cold_cache_max_age_seconds": round(max(cache_ages), 1) if cache_ages else 0.0,
        "conversations_skipped_denylist": skipped,
        "conversations_truncated": truncated,
        "failures": failures,
        "messages_scanned": scanned,
        "threads_from_cache": reply_stats["cached"],
        "threads_fetched": reply_stats["fetched"],
        "threads_failed": reply_stats["failed"],
        "thread_errors": reply_errors,
        "hits": len(hits),
        "elapsed_seconds": round(time.time() - started, 1),
        "terms": terms,
        "results": hits,
    }

    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print(f"Slack sweep: {len(convs)} conversations, {args.hours}h window, "
              f"{result['elapsed_seconds']}s")
        print(f"  live={readable} cold_cached={cold_cached} skipped={skipped} "
              f"failures={failures or 'none'}")
        print(f"  messages scanned={scanned}  hits={len(hits)}")
        if unscanned:
            print(f"  INCOMPLETE: deadline {args.deadline_seconds}s reached, "
                  f"{unscanned} conversations NOT scanned; this is partial coverage, not zero")
        for hit in hits:
            print(f"  - #{hit['conversation']}: {hit['text'][:120]}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
