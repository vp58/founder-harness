#!/usr/bin/env python3
"""Safety-net Slack announce watcher for blog-refresh runs (YourCompany + BM lanes).

Modeled on the BOFU watcher
(bofu-page/scripts/slack_announce_watcher.py). Catches any blog refresh that
COMPLETED (wrapper log says so) but whose Slack root announcement is NOT live
in the channel (a possible failure mode is that a cleanup process
deletes the live root after posting, so the wrapper logs success while the
channel contains no announcement).

Enable announcements only with the owner's approval and verify the configured channels for both lanes:
  - YourCompany: run-blog-refresh.sh -> the configured YourCompany refresh channel
  - site-b:     run-site-b-blog-refresh.sh -> the configured site-b refresh channel

How it works, per lane:
  1. Parse the wrapper log for "Completed successfully: <url>" lines within
     LOOKBACK_DAYS.
  2. Read the live Slack channel history (conversations.history, read-only)
     for the same window.
  3. If the completed run's post URL appears in a live message: mark verified,
     no-op, quiet.
  4. If it is missing AND the run is recent (<= MAX_BACKFILL_AGE_HOURS): post
     ONE concise backfill root note through the auto-approved gated path
     (post_to_auto_approved_channel.py, which never deletes) and record it.
  5. If it is missing but older than MAX_BACKFILL_AGE_HOURS: HOLD (status
     stale_hold, logged, never posted). Historical drops are backfilled only
     on Owner's explicit word, in a batch, not by this watcher.

Guarantees:
  - Idempotent / never double-posts: state file keyed on lane|url|completed-at,
    checked before posting, AND presence is re-verified against the live
    channel in the same run before any post. Max 2 backfills per lane per run.
  - Fail-open: any error logs + alerts #errors and exits 0. The watcher can
    never break a refresh run (it is a separate launchd job anyway).
  - Never deletes anything, anywhere.

State file: .slack_watcher_state.json next to this skill.
Schedule: launchd com.harness.blog-refresh-slack-watcher (30 min interval),
mirroring com.harness.bofu-slack-watcher.

Run offline tests: python3 tests/test_slack_announce_watcher.py (in this skill).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
POST_SCRIPT = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
STATE_FILE = VAULT / "x_System/Skills/marketing/websites/yourcompany/blog-refresh/.slack_watcher_state.json"
LOG_FILE = VAULT / "x_System/Assistant/logs/blog-refresh-slack-watcher.log"

TOKEN_ACCOUNT = "slack-product-bot-token"
LOOKBACK_DAYS = 7
MAX_BACKFILL_AGE_HOURS = 48
MAX_BACKFILLS_PER_LANE_PER_RUN = 2

LANES = [
    {
        "name": "ps",
        "log": VAULT / "x_System/Assistant/logs/blog-refresh.log",
        "channel": "C0EXANJ000",  # YourCompany refresh channel
        "calling_skill": "marketing/websites/yourcompany/blog-refresh",
        "log_name": "blog-refresh.log",
    },
    {
        "name": "site-b",
        "log": VAULT / "x_System/Assistant/logs/site-b-blog-refresh.log",
        "channel": "C0EXMRD000",  # site-b refresh channel
        "calling_skill": "marketing/websites/site-b/blog-refresh",
        "log_name": "site-b-blog-refresh.log",
    },
]

_COMPLETED_RE = re.compile(
    r"^\[(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) [A-Z]+\] Completed successfully: (?P<url>\S+)"
)


def log(line: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(f"[{ts}] {line}\n")


def get_secret(name: str) -> str:
    return subprocess.run(
        [str(GET_SECRET), name], check=True, capture_output=True, text=True,
    ).stdout.strip()


# ---- pure decision logic (unit-tested offline) ----

def normalize_url(url: str) -> str:
    """Scheme-less, trailing-slash-less form used for presence matching."""
    u = url.strip().rstrip("/")
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    return u


def parse_completions(log_text: str, now: dt.datetime,
                      lookback_days: int = LOOKBACK_DAYS) -> list[dict]:
    """Extract completed refresh runs within the lookback window."""
    cutoff = now - dt.timedelta(days=lookback_days)
    out = []
    for line in log_text.splitlines():
        m = _COMPLETED_RE.match(line)
        if not m:
            continue
        try:
            when = dt.datetime.strptime(m.group("ts"), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if when < cutoff:
            continue
        out.append({"url": m.group("url"), "completed_at": when})
    return out


def url_present_in_messages(url: str, message_texts: list[str]) -> bool:
    needle = normalize_url(url)
    return any(needle in t for t in message_texts if t)


def plan_actions(lane_name: str, completions: list[dict],
                 message_texts: list[str], state: dict, now: dt.datetime,
                 max_backfill_age_hours: int = MAX_BACKFILL_AGE_HOURS) -> list[dict]:
    """Decide per completed run: verified | backfill | stale_hold | skip.

    Terminal statuses in state are never revisited (idempotency). Returns
    action dicts: {key, url, completed_at, action}.
    """
    seen = state.get("seen", {})
    actions = []
    for c in completions:
        key = f"{lane_name}|{c['url']}|{c['completed_at'].strftime('%Y-%m-%d %H:%M:%S')}"
        prior = seen.get(key, {}).get("status")
        if prior in ("verified", "backfilled", "stale_hold", "gave_up"):
            continue
        if url_present_in_messages(c["url"], message_texts):
            actions.append({"key": key, "action": "verified", **c})
        elif (now - c["completed_at"]) > dt.timedelta(hours=max_backfill_age_hours):
            actions.append({"key": key, "action": "stale_hold", **c})
        else:
            actions.append({"key": key, "action": "backfill", **c})
    return actions


def build_backfill_message(url: str, completed_at: dt.datetime, log_name: str) -> str:
    slug = normalize_url(url).rstrip("/").split("/")[-1] or "post"
    title = " ".join(w.capitalize() for w in re.split(r"[-.]", slug) if w and w != "html")
    wrapped = f"<{url}|{title}>"
    return (
        f":memo: Blog refresh: {wrapped} was refreshed and published "
        f"{completed_at.strftime('%Y-%m-%d %H:%M')} ET. The run completed and the "
        f"post is live, but its Slack notification did not land in this channel. "
        f"This is the announce watcher's backfill note; the full change log is in "
        f"the run output (`{log_name}`)."
    )


# ---- live side effects ----

def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"seen": {}, "last_run": None}
    try:
        d = json.loads(STATE_FILE.read_text())
        d.setdefault("seen", {})
        return d
    except (json.JSONDecodeError, OSError):
        return {"seen": {}, "last_run": None}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str))


def fetch_channel_texts(token: str, channel: str, oldest_epoch: float) -> list[str]:
    """Read-only conversations.history within the lookback window."""
    texts: list[str] = []
    cursor = ""
    for _ in range(5):  # max 5 pages x 200
        params = {"channel": channel, "oldest": f"{oldest_epoch:.6f}", "limit": "200"}
        if cursor:
            params["cursor"] = cursor
        req = urllib.request.Request(
            "https://slack.com/api/conversations.history?" + urllib.parse.urlencode(params),
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
        if not data.get("ok"):
            raise RuntimeError(f"conversations.history failed for {channel}: {data.get('error')}")
        texts.extend(str(m.get("text", "")) for m in data.get("messages", []))
        cursor = (data.get("response_metadata") or {}).get("next_cursor", "")
        if not cursor:
            break
    return texts


def post_backfill(lane: dict, text: str) -> tuple[bool, str]:
    env = dict(os.environ)
    env["CALLING_SKILL"] = lane["calling_skill"]
    r = subprocess.run(
        [
            "python3", str(POST_SCRIPT),
            "--token-keychain-account", TOKEN_ACCOUNT,
            "--channel", lane["channel"],
            "--allow-multi-root",
            "--text", text,
        ],
        env=env, capture_output=True, text=True, timeout=90,
    )
    out = r.stdout + r.stderr
    ok = '"ok": true' in out or '"ok":true' in out
    return ok, out[-500:]


def alert_errors(text: str) -> None:
    try:
        subprocess.run(
            ["python3", str(SEND_MSG), "--channel-id", "errors", "--message", text],
            capture_output=True, text=True, timeout=60,
        )
    except Exception:
        pass  # alerting is best-effort; the watcher stays fail-open


def run_lane(lane: dict, token: str, state: dict, now: dt.datetime) -> None:
    if not lane["log"].exists():
        log(f"{lane['name']}: wrapper log missing ({lane['log']}), skipping lane")
        return
    completions = parse_completions(lane["log"].read_text(errors="replace"), now)
    if not completions:
        log(f"{lane['name']}: no completed runs in lookback window")
        return
    oldest = (now - dt.timedelta(days=LOOKBACK_DAYS)).timestamp()
    texts = fetch_channel_texts(token, lane["channel"], oldest)
    actions = plan_actions(lane["name"], completions, texts, state, now)
    backfills_done = 0
    for a in actions:
        entry = {"status": a["action"], "url": a["url"],
                 "decided_at": now.strftime("%Y-%m-%d %H:%M:%S")}
        if a["action"] == "backfill":
            if backfills_done >= MAX_BACKFILLS_PER_LANE_PER_RUN:
                log(f"{lane['name']}: backfill cap reached, deferring {a['url']} to next run")
                continue
            # Re-verify presence right before posting (double-post guard).
            if url_present_in_messages(a["url"], texts):
                entry["status"] = "verified"
            else:
                msg = build_backfill_message(a["url"], a["completed_at"], lane["log_name"])
                ok, snippet = post_backfill(lane, msg)
                if ok:
                    backfills_done += 1
                    entry["status"] = "backfilled"
                    log(f"{lane['name']}: BACKFILLED missing announcement for {a['url']}")
                else:
                    retries = state["seen"].get(a["key"], {}).get("retries", 0) + 1
                    entry["status"] = "gave_up" if retries >= 3 else "retry_pending"
                    entry["retries"] = retries
                    log(f"{lane['name']}: backfill post FAILED for {a['url']} "
                        f"(retry {retries}) - {snippet[-200:]}")
                    if entry["status"] == "gave_up":
                        alert_errors(
                            f":warning: blog-refresh Slack watcher gave up backfilling "
                            f"{a['url']} in <#{lane['channel']}> after 3 attempts. "
                            f"Check `blog-refresh-slack-watcher.log`."
                        )
        elif a["action"] == "stale_hold":
            log(f"{lane['name']}: HOLD (older than {MAX_BACKFILL_AGE_HOURS}h, not "
                f"backfilling without explicit go): {a['url']}")
        else:
            log(f"{lane['name']}: verified live: {a['url']}")
        state["seen"][a["key"]] = entry


def main() -> int:
    now = dt.datetime.now()
    state = load_state()
    try:
        token = get_secret(TOKEN_ACCOUNT)
    except Exception as exc:
        log(f"secret fetch failed, fail-open exit: {exc}")
        return 0
    for lane in LANES:
        try:
            run_lane(lane, token, state, now)
        except Exception as exc:
            log(f"{lane['name']}: lane error (fail-open): {exc}")
            alert_errors(
                f":warning: blog-refresh Slack announce watcher hit an error in the "
                f"{lane['name']} lane: {exc}. Nothing was posted for that lane. "
                f"Check `blog-refresh-slack-watcher.log`."
            )
    state["last_run"] = now.isoformat()
    try:
        save_state(state)
    except OSError as exc:
        log(f"state save failed: {exc}")
    log("run complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
