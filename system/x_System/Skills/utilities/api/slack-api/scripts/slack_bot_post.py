#!/usr/bin/env python3
"""Post a Slack message as a registered YourProduct bot identity (BotA-YourProduct, BotB-YourProduct, ...).

Bot tokens live in macOS Keychain (service `harness-secret`, account
`slack-bot-token-<bot>`), read via x_System/Scripts/get-secret.sh.

Channel allowlist lives in ../bot-channels.json. Sending to a channel not on the
named bot's allowlist is a hard error before any Slack API call.

This script is intentionally separate from post_with_gate.py: that wrapper
enforces Owner's outbound consistency gate and per-message approval contract,
which apply to Owner's voice via their user OAuth token. Bot posts are generated
by agents and carry the bot's identity, so the consistency/approval gates do
not apply. Duplicate suppression and post-send integrity checks DO still apply
because Slack's auto-link behavior trips integrity equality regardless of
sender.
"""

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib import parse as urlparse, request


# ---- Shared post-integrity normalizer + #errors alert (canonical: post_with_gate.py) ----
# The bot-identity path and the user-voice path (post_with_gate.py) must share ONE
# definition of "did the live post match what we intended" so they can never silently
# diverge. We reuse post_with_gate.normalize_for_integrity (folds Slack's deterministic
# URL/email auto-linking AND unicode-emoji -> :shortcode: transforms before comparing)
# and post_with_gate._alert_integrity_mismatch (the loud Discord #errors escalation used
# when a genuine mismatch survives correction). These scripts run standalone rather than
# as an installed package, so the sibling module is loaded by file path. Importing it has
# no side effects (main() is guarded by __name__ == "__main__").
_PWG_PATH = Path(__file__).resolve().parent / "post_with_gate.py"
_pwg_spec = importlib.util.spec_from_file_location("post_with_gate", _PWG_PATH)
_pwg = importlib.util.module_from_spec(_pwg_spec)
_pwg_spec.loader.exec_module(_pwg)
normalize_for_integrity = _pwg.normalize_for_integrity
_alert_integrity_mismatch = _pwg._alert_integrity_mismatch


# ---- URL / email / domain pre-wrap detection (shape mirrored from post_with_gate.py) ----

_BARE_URL_RE = re.compile(r"(?<![<|@])\b((?:https?://|mailto:)[^\s<>|]+)")
_BARE_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,}\b"
)
_BARE_DOMAIN_RE = re.compile(
    r"(?<![<|@./\w-])"
    r"(?P<dom>(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"(?:com|org|net|io|co|ai|app|dev|st|me|xyz|biz|info|gov|edu|us|uk|de|fr|jp|cn|ru|tv|us|so))"
    r"(?:[/?#][^\s<>|]*)?"
    r"\b(?![|>])"
)


def _strip_already_wrapped(text: str) -> str:
    return re.sub(r"<[^<>]+>", "", text)


def find_unwrapped_link_risks(text: str) -> list:
    scan = _strip_already_wrapped(text)
    risks = []
    for m in _BARE_URL_RE.finditer(scan):
        risks.append({"kind": "bare_url", "value": m.group(1)})
    for m in _BARE_EMAIL_RE.finditer(scan):
        risks.append({"kind": "bare_email", "value": m.group(0)})
    for m in _BARE_DOMAIN_RE.finditer(scan):
        risks.append({"kind": "bare_domain", "value": m.group("dom")})
    return risks


# ---- vault root resolution ----

def xsystem_dir() -> Path:
    # scripts/slack_bot_post.py -> slack-api -> api -> utilities -> Skills -> x_System
    return Path(__file__).resolve().parents[5]


def slack_skill_dir() -> Path:
    return Path(__file__).resolve().parents[1]


# ---- Keychain token load ----

def load_bot_token(secret_name: str) -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        raise SystemExit(f"get-secret.sh not found at {get_secret}")
    result = subprocess.run(
        ["bash", str(get_secret), secret_name],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read Keychain secret '{secret_name}' (rc={result.returncode}): "
            f"{result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token.startswith("xoxb-"):
        raise SystemExit(
            f"Keychain secret '{secret_name}' did not return a bot token starting with 'xoxb-'. "
            "Check that the value stored is the Bot User OAuth Token from api.slack.com/apps, "
            "not the user OAuth or app-level token."
        )
    return token


# ---- Bot registry / allowlist ----

def load_bot_registry() -> dict:
    registry_path = slack_skill_dir() / "bot-channels.json"
    if not registry_path.exists():
        raise SystemExit(f"bot-channels.json not found at {registry_path}")
    return json.loads(registry_path.read_text())


def resolve_bot(registry: dict, bot: str) -> dict:
    bots = registry.get("bots", {})
    if bot not in bots:
        known = ", ".join(sorted(bots.keys())) or "<none>"
        raise SystemExit(f"Unknown bot '{bot}'. Known bots: {known}.")
    return bots[bot]


def enforce_channel_allowlist(bot_record: dict, channel: str) -> dict:
    allowed = {c["id"]: c for c in bot_record.get("channels", [])}
    if channel not in allowed:
        names = ", ".join(f"{c['id']} ({c['name']})" for c in bot_record.get("channels", []))
        raise SystemExit(
            f"Channel {channel} is not on the allowlist for bot "
            f"'{bot_record.get('display_name', '?')}'. Allowed: {names or '<none>'}. "
            "Edit bot-channels.json to add a channel; do not bypass."
        )
    return allowed[channel]


# ---- Slack API ----

_FORM_ENCODED_METHODS = {"conversations.replies"}


def slack_api(token: str, method: str, payload: dict) -> dict:
    if method in _FORM_ENCODED_METHODS:
        body = urlparse.urlencode(
            {k: ("" if v is None else v) for k, v in payload.items()}
        ).encode()
        content_type = "application/x-www-form-urlencoded"
    else:
        body = json.dumps(payload).encode()
        content_type = "application/json; charset=utf-8"
    req = request.Request(
        f"https://slack.com/api/{method}",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": content_type,
        },
    )
    # Bounded: an unbounded urlopen hangs forever on a black-holed TLS path.
    with request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    if not data.get("ok"):
        raise SystemExit(f"Slack API {method} failed: {data}")
    return data


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_bot_user_id(token: str) -> str:
    data = slack_api(token, "auth.test", {})
    return str(data.get("user_id", ""))


def has_recent_duplicate(
    token: str,
    channel: str,
    bot_user_id: str,
    text_hash: str,
    thread_ts: str,
    dedupe_window_sec: int,
) -> Optional[dict]:
    oldest = str(time.time() - max(0, dedupe_window_sec))
    payload = {
        "channel": channel,
        "limit": 50,
        "oldest": oldest,
        "inclusive": True,
    }
    if thread_ts:
        payload["latest"] = thread_ts

    data = slack_api(token, "conversations.history", payload)
    for msg in data.get("messages", []):
        if str(msg.get("user", "")) and str(msg.get("user", "")) != bot_user_id:
            continue
        if str(msg.get("bot_id", "")) and str(msg.get("user", "")) != bot_user_id:
            # Bot messages may have user set to the bot user id; skip if author mismatch.
            continue
        msg_thread = str(msg.get("thread_ts", ""))
        if str(thread_ts or "") != msg_thread:
            continue
        existing = str(msg.get("text", ""))
        if sha256_text(existing).lower() == text_hash.lower():
            return {
                "ts": str(msg.get("ts", "")),
                "thread_ts": msg_thread,
                "text": existing,
            }
    return None


def slack_post_message(token: str, channel: str, text: str, thread_ts: str) -> dict:
    payload = {"channel": channel, "text": text}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    return slack_api(token, "chat.postMessage", payload)


# Never use chat.delete for rollback,
# matching post_with_gate.py. A successfully-posted bot message is NEVER deleted by
# this script. A genuine post-integrity mismatch is left LIVE and escalated to a
# human via Discord #errors (see ensure_post_integrity below). There is deliberately
# no slack_delete_message / chat.delete helper here anymore so no future edit can
# quietly reintroduce a delete-on-send for the BotA-YourProduct / BotB-YourProduct bot identities.


def _get_permalink(token: str, channel: str, ts: str) -> str:
    """Best-effort chat.getPermalink. Returns '' on any failure; never raises.

    Local copy so the fake-Slack test can intercept it via this module's slack_api.
    Canonical copy: post_with_gate.py _get_permalink.
    """
    try:
        resp = slack_api(token, "chat.getPermalink", {"channel": channel, "message_ts": ts})
        return str(resp.get("permalink", "")) if isinstance(resp, dict) else ""
    except (SystemExit, Exception):
        return ""


def ensure_post_integrity(
    token: str, channel: str, ts: str, text: str, thread_ts: str
) -> dict:
    if thread_ts:
        history = slack_api(
            token,
            "conversations.replies",
            {
                "channel": channel,
                "ts": thread_ts,
                "latest": ts,
                "oldest": ts,
                "inclusive": "true",
                "limit": 1,
            },
        )
        msg = next(
            (m for m in (history.get("messages") or []) if str(m.get("ts", "")) == str(ts)),
            {},
        )
    else:
        history = slack_api(
            token,
            "conversations.history",
            {"channel": channel, "latest": ts, "oldest": ts, "inclusive": True, "limit": 1},
        )
        msg = (history.get("messages") or [{}])[0]
    got = str(msg.get("text", ""))
    if got == text:
        return {"status": "exact"}

    # Auto-link / emoji cosmetic-only diff: Slack rewrote bare URLs/emails into its
    # own <...> link syntax or folded a unicode emoji to :shortcode:. The live message
    # reads exactly as intended, so do NOT update and NEVER delete. Uses the CANONICAL
    # normalizer imported from post_with_gate.py so both send paths agree.
    if normalize_for_integrity(got) == normalize_for_integrity(text):
        return {"status": "exact_cosmetic_normalized"}

    # Genuine mismatch that survives cosmetic normalization. We NEVER delete a live
    # bot post. Make exactly ONE idempotent corrective chat.update (set the live text
    # to what we intended). If it converges, exactly or after cosmetic normalization,
    # the live message now reads as intended and the send is clean.
    update = slack_api(token, "chat.update", {"channel": channel, "ts": ts, "text": text})
    updated = str((update.get("message") or {}).get("text", ""))
    if updated == text or normalize_for_integrity(updated) == normalize_for_integrity(text):
        return {"status": "corrected", "ts": ts}

    # The one corrective update did not converge. Do NOT delete, do NOT loop another
    # update, and do NOT silently swallow it. Leave the message LIVE and LOUDLY alert a
    # human via Discord #errors so it can be fixed by hand. The send is reported
    # delivered (it IS live) with a non-fatal status, so main() exits 0 and never
    # blocks on a message that actually posted.
    permalink = _get_permalink(token, channel, ts)
    alerted = _alert_integrity_mismatch(channel, ts, permalink, intended=text, stored=got)
    return {
        "status": "integrity_mismatch_live_alerted",
        "detail": (
            "post integrity mismatch survived one corrective chat.update; the live "
            "message is LEFT IN PLACE (never deleted). A Discord #errors alert was "
            f"{'posted' if alerted else 'ATTEMPTED (dispatch failed)'} for manual review."
        ),
        "ts": ts,
        "channel": channel,
        "permalink": permalink,
        "alerted": alerted,
        "stored_text": got,
    }


# ---- Audit log ----

def append_audit_log(record: dict) -> None:
    log_dir = slack_skill_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    yyyymm = datetime.now(timezone.utc).strftime("%Y-%m")
    log_path = log_dir / f"bot-posts-{yyyymm}.jsonl"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


# ---- Main ----

def main() -> None:
    parser = argparse.ArgumentParser(description="Post a Slack message as a registered YourProduct bot.")
    parser.add_argument("--bot", required=True, help="Bot key in bot-channels.json (e.g. product_bot, product_bot2).")
    parser.add_argument("--channel", required=True, help="Slack channel ID (must be on bot's allowlist).")
    parser.add_argument("--text", required=True, help="Message text in Slack mrkdwn.")
    parser.add_argument("--thread-ts", default="", help="Reply in this thread root ts (optional).")
    parser.add_argument("--dedupe-window-sec", type=int, default=600)
    parser.add_argument("--skip-dedupe", action="store_true", help="Skip duplicate-suppression check.")
    args = parser.parse_args()

    if len(args.text) > 3500:
        raise SystemExit(
            "Bot send blocked: text exceeds 3500 characters. "
            "Split into a root summary plus threaded follow-up."
        )

    risks = find_unwrapped_link_risks(args.text)
    if risks:
        raise SystemExit(
            "Bot send blocked: text contains bare URL(s), email(s), or domain(s) that "
            "Slack will auto-link, breaking post integrity. Wrap them in mrkdwn before "
            "sending: <https://example.com/>, <http://domain|label>, "
            f"<mailto:person@example.com|person@example.com>. Offenders: {risks}"
        )

    registry = load_bot_registry()
    bot_record = resolve_bot(registry, args.bot)
    enforce_channel_allowlist(bot_record, args.channel)

    secret_name = bot_record.get("keychain_account")
    if not secret_name:
        raise SystemExit(
            f"Bot '{args.bot}' has no keychain_account in bot-channels.json. "
            "Add it before posting."
        )
    token = load_bot_token(secret_name)

    # Slack stores & as &amp;; pre-encode so sent text matches stored text.
    args.text = re.sub(r"&(?!amp;|lt;|gt;)", "&amp;", args.text)

    if not args.skip_dedupe:
        bot_user_id = get_bot_user_id(token)
        text_hash = sha256_text(args.text)
        duplicate = has_recent_duplicate(
            token=token,
            channel=args.channel,
            bot_user_id=bot_user_id,
            text_hash=text_hash,
            thread_ts=args.thread_ts,
            dedupe_window_sec=args.dedupe_window_sec,
        )
        if duplicate:
            print(
                json.dumps(
                    {"duplicate_blocked": True, "existing": duplicate},
                    indent=2,
                )
            )
            return

    result = slack_post_message(token, args.channel, args.text, args.thread_ts)
    ts = str(result.get("ts", ""))
    integrity = ensure_post_integrity(token, args.channel, ts, args.text, args.thread_ts)

    audit = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "bot": args.bot,
        "display_name": bot_record.get("display_name", ""),
        "channel": args.channel,
        "thread_ts": args.thread_ts or "",
        "post_ts": ts,
        "text_sha256": sha256_text(args.text),
        "char_count": len(args.text),
        "integrity_status": integrity.get("status"),
    }
    append_audit_log(audit)
    print(json.dumps({"ok": True, "send_result": result, "integrity": integrity, "audit": audit}, indent=2))


if __name__ == "__main__":
    main()
