#!/usr/bin/env python3
"""Edit a Slack message after the outbound check and a recorded approval.

What this proves and what it does not: the approval file must match the exact channel, message, old
text and new text. It is a local file, so any program running as you could write one. It stops
mistakes, not a program that sets out to lie. --discord-approval-message-id and
--discord-approver-user-id are kept as a record and are not checked with Discord.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib import parse as urlparse, request

# Reuse the same bare URL/email/domain pre-flight detector that post_with_gate
# uses, so an update can't introduce auto-link mutations any more than a fresh
# post can. Both scripts live in the same directory and Python adds the script
# dir to sys.path on direct invocation.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from post_with_gate import (  # noqa: E402
    SlackNetworkError,
    find_unwrapped_link_risks,
    load_token_from_keychain,
    slack_http,
)



def enforce_gate(require_script: str, gate_json: str, allow_override: bool) -> None:
    cmd = [sys.executable, require_script, "--gate-json", gate_json]
    if allow_override:
        cmd.append("--allow-override")
    try:
        subprocess.check_call(cmd)
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Outbound blocked by consistency gate (exit {exc.returncode}).")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path: str) -> dict:
    # An IsADirectoryError can occur when an empty path string
    # is passed straight to Path(), since Path("") normalizes to Path(".")
    # (the current directory), which exists and is a directory, so the
    # exists() check alone can pass and read_text() can fail on a
    # directory instead of failing closed with a clear message. Guard the
    # empty/blank case explicitly, before any Path() conversion, so a
    # missing required JSON path always fails with "path is empty" rather
    # than a directory-read traceback.
    if not (path or "").strip():
        raise SystemExit("Required JSON path is empty. Nothing was sent.")
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"JSON file not found: {path}")
    if p.is_dir():
        raise SystemExit(f"JSON path is a directory, not a file: {path}")
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}")


# conversations.replies rejects JSON bodies with invalid_arguments and only
# accepts form-encoded payloads. Route those calls through form encoding.
_FORM_ENCODED_METHODS = {"conversations.replies"}


def slack_api(token: str, method: str, payload: dict) -> dict:
    # Bounded connect/read deadlines via post_with_gate.slack_http (shared with
    # the post path, which also form-encodes conversations.replies). A network
    # failure fails closed with a clear error; on chat.update it states that
    # delivery is unknown so nobody retries blindly.
    try:
        data = slack_http(token, method, payload)
    except SlackNetworkError as exc:
        raise SystemExit(str(exc))
    if not data.get("ok"):
        raise SystemExit(f"Slack API {method} failed: {data}")
    return data


def fetch_message_text(token: str, channel: str, message_ts: str, thread_ts: str) -> str:
    """Read the live text of message_ts. conversations.history does not return
    thread replies, so when thread_ts is provided we use conversations.replies."""
    if thread_ts:
        history = slack_api(
            token,
            "conversations.replies",
            {"channel": channel, "ts": thread_ts, "latest": message_ts, "oldest": message_ts, "inclusive": "true", "limit": 1},
        )
        msg = next(
            (m for m in (history.get("messages") or []) if str(m.get("ts", "")) == str(message_ts)),
            None,
        )
        if msg is None:
            raise SystemExit(
                "Slack update blocked: target reply not found in thread "
                f"(thread_ts={thread_ts}, message_ts={message_ts})."
            )
        return str(msg.get("text", ""))

    history = slack_api(
        token,
        "conversations.history",
        {"channel": channel, "latest": message_ts, "oldest": message_ts, "inclusive": True, "limit": 1},
    )
    msgs = history.get("messages") or []
    if not msgs:
        raise SystemExit(
            "Slack update blocked: target message not found in channel history. "
            "If this is a thread reply, pass --thread-ts <parent_ts>."
        )
    return str(msgs[0].get("text", ""))


def enforce_approval(
    approval_json: str,
    channel: str,
    message_ts: str,
    text: str,
    current_text: str,
) -> None:
    data = load_json(approval_json)

    if data.get("approved") is not True:
        raise SystemExit("Slack update blocked: approval file missing approved=true.")

    operation = str(data.get("operation", "")).lower()
    if operation != "update":
        raise SystemExit(
            "Slack update blocked: approval operation must be 'update'. "
            "Use post_with_gate.py for new messages."
        )

    approved_channel = str(data.get("channel", ""))
    if approved_channel != channel:
        raise SystemExit(
            f"Slack update blocked: channel mismatch (approved={approved_channel}, send={channel})."
        )

    approved_message_ts = str(data.get("message_ts", ""))
    if approved_message_ts != message_ts:
        raise SystemExit(
            "Slack update blocked: message_ts mismatch "
            f"(approved={approved_message_ts}, send={message_ts})."
        )

    approved_hash = str(data.get("text_sha256", "")).lower()
    send_hash = sha256_text(text).lower()
    if approved_hash != send_hash:
        raise SystemExit(
            "Slack update blocked: outgoing text does not match approved draft hash."
        )

    # Concurrency/manual-edit guard:
    # Approval must include the hash of the currently visible message text.
    approved_current_hash = str(data.get("current_text_sha256", "")).lower()
    if not approved_current_hash:
        raise SystemExit(
            "Slack update blocked: approval file missing current_text_sha256."
        )
    live_current_hash = sha256_text(current_text).lower()
    if approved_current_hash != live_current_hash:
        raise SystemExit(
            "Slack update blocked: message changed since approval review. "
            "Re-read current message, re-approve, then retry."
        )


def get_current_text(token: str, channel: str, message_ts: str, thread_ts: str = "") -> str:
    return fetch_message_text(token, channel, message_ts, thread_ts)


def slack_update_message(token: str, channel: str, message_ts: str, text: str, thread_ts: str = "") -> dict:
    # No-op guard to avoid accidental duplicate update churn.
    existing = fetch_message_text(token, channel, message_ts, thread_ts)
    if existing == text:
        return {"ok": True, "noop": True, "channel": channel, "ts": message_ts, "text": existing}
    return slack_api(token, "chat.update", {"channel": channel, "ts": message_ts, "text": text})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--token-keychain-account",
        required=True,
        help="Name of the saved Slack token (service=harness-secret). Tokens in plain files are not accepted.",
    )
    parser.add_argument("--channel", required=True)
    parser.add_argument("--message-ts", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--gate-json", required=True)
    parser.add_argument("--approval-json", required=True)
    parser.add_argument("--discord-approval-message-id", default="")
    parser.add_argument("--discord-approver-user-id", default="")
    parser.add_argument(
        "--thread-ts",
        default="",
        help="Parent thread_ts when --message-ts points at a thread reply. Required for editing replies; conversations.history does not return them.",
    )
    parser.add_argument("--allow-override", action="store_true", help="ignored: a failed check always blocks")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help=(
            "Run EVERY pre-update check (length, link-risk, gate, token load, "
            "live target-message fetch, approval hash + current-text hash match) "
            "and exit WITHOUT updating. Exit 0 means the only remaining "
            "operation at execute time is the raw chat.update call."
        ),
    )
    args = parser.parse_args()

    if len(args.text) > 3500:
        raise SystemExit(
            "Slack update blocked: text exceeds 3500 characters. "
            "Shorten message or move long content into thread replies."
        )

    # Pre-flight: catch bare URLs / emails / domains that Slack would
    # auto-link on chat.update, silently mutating the stored text away from
    # what the caller approved. Same gate post_with_gate enforces.
    risks = find_unwrapped_link_risks(args.text)
    if risks:
        raise SystemExit(
            "Slack update blocked: text contains bare URL(s), email(s), or "
            "domain(s) that Slack will auto-link, breaking edit integrity. "
            "Wrap them in mrkdwn before sending, or remove them: "
            "<https://example.com/>, <http://domain|label>, or "
            "<mailto:person@example.com|person@example.com>. "
            f"Offenders: {risks}"
        )

    require_script = (
        Path(__file__).resolve().parents[4]
        / "comms"
        / "outbound-consistency"
        / "scripts"
        / "require_gate_pass.py"
    )
    token = load_token_from_keychain(args.token_keychain_account)

    from slack_link_access import find_inaccessible_links
    inaccessible = find_inaccessible_links(args.text, args.channel, token)
    if inaccessible:
        sys.stderr.write("BLOCKED: links recipients cannot open: " + "; ".join(inaccessible) + "\n")
        raise SystemExit(2)
    current_text = get_current_text(token, args.channel, args.message_ts, args.thread_ts)
    enforce_gate(str(require_script), args.gate_json, args.allow_override)
    enforce_approval(
        approval_json=args.approval_json,
        channel=args.channel,
        message_ts=args.message_ts,
        text=args.text,
        current_text=current_text,
    )

    if args.validate_only:
        print(json.dumps({
            "validate_only": True,
            "ok": True,
            "checks": [
                "length", "link_risk", "consistency_gate", "keychain_token",
                "target_message_live_fetch", "approval_match",
                "current_text_hash_match",
            ],
            "note": "all pre-update checks passed; only the raw chat.update remains at execute time",
        }, indent=2))
        return

    result = slack_update_message(
        token=token,
        channel=args.channel,
        message_ts=args.message_ts,
        text=args.text,
        thread_ts=args.thread_ts,
    )
    print(json.dumps({"update_result": result}, indent=2))


if __name__ == "__main__":
    main()
