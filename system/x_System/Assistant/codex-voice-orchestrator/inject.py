#!/usr/bin/env python3
"""Voice -> shared-queue bridge for the Codex Voice Orchestrator.

This is the ONE command the Codex voice orchestrator calls to hand a piece of
work to the Claude worker pipeline. It does NOTHING except durably record a
confirmed spoken intent into the SAME message queue the Discord cx-chat listener
already drains (conversations/state/mq.sqlite3). It reuses the existing queue
module (conversations/scripts/queue/mq.py); it does not fork or duplicate it.

WHY THIS EXISTS (the security reason, read this):
    Treat hook enforcement as a property of the execution environment. For
    file writes, edits, and script invocations, require the em-dash guard
    and the outbound send-gates (send_with_gate.py / post_with_gate.py) to
    run in a verified worker environment. Therefore the Codex voice
    orchestrator must NEVER perform an outbound send (Gmail/Slack) or a gated
    vault write itself. Instead it enqueues the intent here, and the existing
    Claude worker pipeline (where the hooks DO fire, and the Discord `send sha:`
    approval gate is live) does the actual gated work. This script is the
    delegation boundary.

WHAT IT DOES / DOES NOT DO:
    DOES:  synthesize a unique message_id, INSERT one durable row into the shared
           queue (idempotent, per-lane ordered), print JSON. No LLM, no network.
    DOES NOT: post to Discord, add an eye reaction, create a thread, spawn a
           worker, or send anything. Those are the drainer's / worker's job, run
           under the Claude listener with full hook enforcement and supervision.

THREAD ANCHORING (the accepted design):
    A voice-origin row has a synthetic message_id, not a real Discord message, so
    it cannot anchor a brand-new Discord thread (dispatch.py top-level needs a
    real message to open a thread off). So by default a voice intent is routed as
    a REPLY into ONE standing "Codex Voice" Discord thread, registered once via
    register_standing_thread.py (writes standing_thread.json next to this file).
    That standing thread is a real, owned thread, so the existing reply path
    dispatches it unchanged and voice work shares ONE unified conversation with
    the rest of the system. Two separate orchestrators (Discord + voice), one
    shared queue, one standing voice thread, one hook-enforced Claude worker pool.

Routing precedence (highest first):
    --top-level            -> a genuine top-level #chat post (rarely what you want
                              for voice; only valid if a real message anchor
                              exists downstream).
    --thread-id <id>       -> reply into that specific owned thread.
    standing_thread.json   -> reply into the standing "Codex Voice" thread (the
                              default once registered).
    (none of the above)    -> falls back to a top-level #chat row and warns; run
                              register_standing_thread.py to set up the standing
                              thread so voice intents route cleanly.

Usage:
    # a fresh spoken intent (routes into the standing Codex Voice thread)
    python3 inject.py --intent "draft a follow-up email to Captain Example about the imaginary moon picnic and show it to me"

    # a follow-up spoken in the context of a specific owned thread
    python3 inject.py --intent "yes send it" --thread-id 100000000005414144

    # tag why it is being delegated (audit only)
    python3 inject.py --intent "..." --reason outbound-send
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path

# Reuse the existing queue module. Resolve it RELATIVE TO THIS FILE (not from the
# data VAULT_ROOT) so the code path is stable even when VAULT_ROOT is repointed
# at a throwaway data dir for testing.
_HERE = Path(__file__).resolve().parent
QUEUE_DIR = _HERE.parent / "conversations" / "scripts" / "queue"
sys.path.insert(0, str(QUEUE_DIR))
import mq  # noqa: E402
import voice_lifecycle as lifecycle  # noqa: E402
import voice_session  # noqa: E402

CHAT_CHANNEL = "100000000004857199"
STANDING_CONFIG = Path(
    os.environ.get("CODEX_VOICE_STANDING_CONFIG", str(_HERE / "standing_thread.json"))
)


def load_standing() -> dict | None:
    """Return the registered standing Codex Voice thread config, or None.

    Written once by register_standing_thread.py after Owner creates a real
    Discord thread. When present, voice intents route as a REPLY into that
    real thread (the live cx-chat listener owns and drains it), so voice work
    surfaces in Discord where Owner watches. When absent, inject falls back to
    the Discord-independent local lane so an intent is NEVER silently dropped.
    """
    if STANDING_CONFIG.exists():
        try:
            data = json.loads(STANDING_CONFIG.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if data.get("thread_id"):
            return data
    return None

# Fail closed: automatic execution is limited to plainly local/read-only work.
# Keyword blocking runs before the small allowlist so "research then send" is
# never accidentally promoted to unattended execution.
HIGH_IMPACT_TERMS = (
    "send", "email", "slack", "message", "reply", "forward", "post", "publish",
    "dm", "purchase", "buy", "pay", "spend", "invoice", "wire", "transfer",
    "contract", "legal", "agreement", "sign", "delete", "remove", "archive",
    "terminate", "revoke", "credential", "password", "secret", "token", "api key",
    "sensitive", "pii", "customer data", "access", "permission", "grant",
)
AUTO_SAFE_VERBS = ("research", "check", "verify", "status", "summarize", "analyse", "analyze", "review", "find", "investigate", "draft", "prepare", "outline")


def classify_intent(intent: str) -> tuple[str, str]:
    """Return a conservative policy class and human-readable reason.

    This is deliberately not an LLM judgment. Only a clear read-only/check or
    local-draft request reaches the automatic lane; everything else needs an
    explicit operator start and the existing approval gates.
    """
    normalized = " ".join(intent.lower().split())
    hit = next((term for term in HIGH_IMPACT_TERMS if term in normalized), None)
    if hit:
        return lifecycle.APPROVAL_REQUIRED_POLICY, f"contains high-impact term: {hit}"
    if normalized.startswith(AUTO_SAFE_VERBS):
        return lifecycle.AUTO_SAFE_POLICY, "allowlisted read-only check, research, or local preparation"
    return lifecycle.APPROVAL_REQUIRED_POLICY, "ambiguous or non-allowlisted intent; fail closed"

def scan_em_dashes(text: str) -> bool:
    """Return True if the text contains a U+2014 em dash.

    The orchestrator independently enforces its own
    em-dash hygiene. inject refuses to enqueue text containing an em dash so a
    disallowed character never enters the queue silently.
    """
    return "\u2014" in text


def inject(
    *,
    intent: str,
    thread_id: str | None = None,
    top_level: bool = False,
    reason: str | None = None,
    user: str = "owner-voice",
    db_path: str | None = None,
    idempotency_key: str | None = None,
    commitment_owner: str = "Harness",
    commitment_next_action: str | None = None,
) -> dict:
    if scan_em_dashes(intent):
        raise ValueError(
            "intent contains an em dash (U+2014); the injector must "
            "catch it. Rewrite without em dashes before injecting."
        )

    # A local vault session always exists as a durable mirror/receipt, even when
    # the intent is routed into Discord. It is the never-lose-work backstop.
    session = voice_session.ensure()

    # Routing precedence (highest first). The first three land the row on a real
    # Discord lane the live cx-chat listener owns and drains (so the work is
    # visible in Discord and reaches the hook-enforced Claude worker path); the
    # last is the Discord-independent local fallback.
    standing = load_standing()
    if top_level:
        chat_id, kind, routed = CHAT_CHANNEL, "top-level", "chat-top-level"
    elif thread_id:
        chat_id, kind, routed = str(thread_id), "reply", f"owned-thread:{thread_id}"
    elif standing:
        chat_id, kind, routed = str(standing["thread_id"]), "reply", "standing-codex-voice-thread"
    else:
        chat_id, kind, routed = session["lane_id"], "local", "local-vault-session(FALLBACK: standing thread not registered)"

    discord_routed = kind in ("top-level", "reply")

    # A voice client may retry the exact hand-off when its session stalls.  It
    # can pass a stable opaque key so the shared queue's UNIQUE message_id gives
    # it exactly-once capture.  Without a key each confirmed spoken intent is a
    # new request, preserving the previous behavior.
    message_id = (
        "voice-" + hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        if idempotency_key else f"voice-{uuid.uuid4()}"
    )

    policy_class, policy_reason = classify_intent(intent)
    conn = mq.connect(db_path)
    try:
        inserted = mq.enqueue(
            conn,
            message_id=message_id,
            chat_id=chat_id,
            body=intent,
            user=user,
            kind=kind,
        )
        # The local voice_jobs lifecycle + commitment tables drive drain_voice.py
        # and voice-status.md, which only ever operate on the local lane. When a
        # row is routed into Discord, the live listener owns its execution and the
        # thread transcript is its record, so we do NOT also create local tracking
        # rows (that would leave them perpetually "ready"/"pending" in the local
        # status, since drain_voice never claims another lane). We still classify
        # for the receipt below.
        if not discord_routed:
            # A local-lane row has NO Discord message, so no eye reaction can
            # ever confirm it. The durable enqueue IS the ack here. Without this
            # the row stays acked_at NULL forever and the queue monitor's
            # "oldest unacked / the eye is not firing" PAGE fires every run for
            # the row's entire life, generating repeated false
            # alerts. Real Discord rows are unaffected:
            # they are still only acked by react_eyes in intake.py.
            mq.mark_acked(conn, message_id)
            lifecycle.init(conn)
            lifecycle.ensure(conn, message_id, policy_class=policy_class, policy_reason=policy_reason)
            lifecycle.ensure_commitment(
                conn,
                message_id,
                owner=commitment_owner,
                next_action=commitment_next_action or intent,
            )
    finally:
        conn.close()

    out = {
        "message_id": message_id,
        "chat_id": chat_id,
        "kind": kind,
        "routed": routed,
        "discord_routed": discord_routed,
        "reason": reason,
        "enqueued": inserted,
        "source": "codex-voice",
        "session_id": session["session_id"],
        "transcript": session["transcript"],
        "idempotency_key_used": bool(idempotency_key),
        "execution_policy": {
            "class": policy_class,
            "reason": policy_reason,
            "unattended_allowed": (not discord_routed) and policy_class == lifecycle.AUTO_SAFE_POLICY,
        },
    }
    if discord_routed:
        # Delivered by the live cx-chat listener. Its drain loop is Discord-event
        # driven, so a nudge (notify.py) is what wakes it; without that the row
        # waits until an unrelated Discord message arrives.
        out["delivery"] = "cx-chat listener (Discord). Run notify.py to surface + wake the listener."
        out["needs_wake"] = True
    else:
        out["needs_wake"] = False
        out["commitment"] = {
            "owner": commitment_owner,
            "next_action": commitment_next_action or intent,
            "status": "pending",
        }
    return out


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="inject", description=__doc__)
    p.add_argument("--intent", required=True, help="The confirmed spoken intent (read back to Owner before injecting).")
    p.add_argument("--thread-id", default=None, help="Owned Discord thread id if this is a follow-up into a specific thread.")
    p.add_argument("--top-level", action="store_true", help="Force a genuine top-level #chat row (rare for voice).")
    p.add_argument("--reason", default=None, help="Audit tag: why this is delegated (e.g. outbound-send, vault-write).")
    p.add_argument("--user", default="owner-voice")
    p.add_argument("--db", default=None, help="Override queue DB path (testing only).")
    p.add_argument("--idempotency-key", default=None, help="Opaque stable key for retrying one confirmed hand-off exactly once.")
    p.add_argument("--commitment-owner", default="Harness", help="Owner of the durable follow-through item (default: Harness).")
    p.add_argument("--commitment-next-action", default=None, help="Explicit next action for a material voice decision. Defaults to the confirmed intent.")
    args = p.parse_args(argv)
    try:
        out = inject(
            intent=args.intent,
            thread_id=args.thread_id,
            top_level=args.top_level,
            reason=args.reason,
            user=args.user,
            db_path=args.db,
            idempotency_key=args.idempotency_key,
            commitment_owner=args.commitment_owner,
            commitment_next_action=args.commitment_next_action,
        )
    except ValueError as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
