#!/usr/bin/env python3
"""Discord interaction router (Token Outbox redesign).

Receives an INTERACTION_CREATE payload (Discord button press) and dispatches it
to the right backend by `custom_id` prefix:

    task:complete:<task-id>   -> task-action.py --action complete --task-id <task-id>
    task:snooze:1d:<task-id>  -> task-action.py --action snooze --offset 1d --task-id <task-id>
    task:snooze:2d:<task-id>  -> task-action.py --action snooze --offset 2d --task-id <task-id>
    task:snooze:1d|1w|1m:<task-id> (2d accepted for legacy cards)
    task:start:claude:<task-id>  -> authenticated Task Helper launch into #chat
    task:start:chatgpt:<task-id> -> authenticated Task Helper launch into #chatgpt

Outbound-send approval buttons are available, but the
router writes NO approval state and cannot cause a send by itself. An
`approve:<sha>` / `reject:<sha>` click from Owner is answered with a
NON-ephemeral interaction response containing the same token grammar as a typed
approval; Discord stamps that message with server-set interaction_metadata
identifying the clicker. The marker-watcher daemon reconciles that DURABLE
channel message (any instance, any restart), verifies clicker==Owner and
author==this bot, and executes through the unchanged gate. approvals/<sha>.json
is never written; there is still exactly one authorization enforcement point.

Auth: only interactions where `user.id == 000000000000000000` (Owner) are
honored. Everything else is silently rejected with an ephemeral message.

Answer first. plan_answer() works out the reply from the tap
alone. The gateway client imports it and sends that reply from memory as its
first action, then starts this module as a separate process for the slow part
(checks, task work, card edits). Run on its own, this module sends the reply
itself, still before any lookup.

Run modes:

    router.py --from-stdin               (default for gateway client; reads JSON from stdin)
    router.py --interaction-file <path>  (test mode)
    router.py --custom-id <id> --message-id <mid> --channel-id <cid>  (legacy/test)
"""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Defensive: task ids on incoming button presses must match the same shape that
# task-action.py enforces. If a short/malformed id slips through (LLM truncation
# bug), fail loudly here instead of
# blaming task-action.py for "task not found".
TASK_ID_RE = re.compile(r"^TH-[a-z0-9]{8}$")
ERRORS_CHANNEL_ID = "100000000007366903"

VAULT = Path("__HARNESS_HOME__")
HERE = Path(__file__).resolve().parent
LOG_DIR = HERE / "logs"
LOG_PATH = LOG_DIR / "router.log"
PENDING_DIR = HERE / "pending"
INFLIGHT_DIR = HERE / "inflight"
COMPLETED_DIR = HERE / "completed"
VOIDED_DIR = HERE / "voided"
FAILED_DIR = HERE / "failed"


HEARTBEAT_PATH = HERE / "state" / "marker-watcher-heartbeat.json"
HEARTBEAT_STALE_SEC = 20 * 60  # a long send can block the sweep loop ~17 min


def sender_heartbeat_stale_min() -> int | None:
    """Minutes since the send daemon's last sweep, or None when it is fresh."""
    try:
        age = time.time() - float(json.loads(HEARTBEAT_PATH.read_text())["at"])
    except Exception:  # noqa: BLE001
        return None  # unknown: never block a click on a missing file
    return int(age // 60) if age > HEARTBEAT_STALE_SEC else None


def pending_state(sha_prefix: str) -> str:
    """Where a staged send currently is: pending|inflight|completed|voided|failed|unknown.

    Used only for accurate click feedback; the daemon remains the sole executor
    and re-derives state itself under its atomic claim.
    """
    name = f"{sha_prefix[:12]}.json"
    if (PENDING_DIR / name).exists():
        return "pending"
    if (INFLIGHT_DIR / name).exists():
        return "inflight"
    if (COMPLETED_DIR / name).exists():
        return "completed"
    if (VOIDED_DIR / name).exists():
        return "voided"
    if (FAILED_DIR / name).exists():
        return "failed"
    # Batch approval: one button for many staged sends.
    batch_path = HERE / "batches" / name
    if batch_path.exists():
        try:
            members = json.loads(batch_path.read_text()).get("members", [])
        except Exception:
            return "unknown"
        states = [pending_state(str(m)) for m in members if str(m)[:12] != sha_prefix[:12]]
        if any(st == "pending" for st in states):
            return "pending"
        if states and all(st == "completed" for st in states):
            return "completed"
        if any(st == "inflight" for st in states):
            return "inflight"
    return "unknown"

APPROVER_USER_ID = "000000000000000000"
DISCORD_API = "https://discord.com/api/v10"

REQUEST_APPROVAL_RESPONDER = (
    VAULT / "x_System/Skills/utilities/api/discord-api/scripts/request_approval_responder.py"
)
TASK_ACTION = VAULT / "x_System/Skills/task-management/scripts/task-action.py"
TASK_SESSION_LAUNCHER = VAULT / "x_System/Assistant/scripts/task-session-launcher.py"

INTERACTION_RESPONSE_DEFERRED_UPDATE = 6  # ACKs without modifying message (for components)
INTERACTION_RESPONSE_UPDATE_MESSAGE = 7   # ACK and edit immediately
INTERACTION_RESPONSE_CHANNEL_MESSAGE_WITH_SOURCE = 4  # New (ephemeral) reply
INTERACTION_RESPONSE_DEFERRED_CHANNEL_MESSAGE = 5  # Slash command "thinking..." ack

# Interaction types (top-level `type` field on the payload).
INTERACTION_TYPE_APPLICATION_COMMAND = 2
INTERACTION_TYPE_MESSAGE_COMPONENT = 3

EPHEMERAL = 1 << 6  # flag

# Lazy import to avoid circulars at module-import time during testing.
try:
    from slash_commands import get_handler as _get_slash_handler, known_commands as _known_slash
except Exception:  # noqa: BLE001
    _get_slash_handler = None
    _known_slash = lambda: []  # noqa: E731


def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("discord-router")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=2_000_000, backupCount=5
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    )
    logger.addHandler(handler)
    return logger


def load_token() -> str:
    if os.environ.get("DISCORD_BOT_TOKEN"):
        return os.environ["DISCORD_BOT_TOKEN"].strip()
    env_path = Path.home() / ".claude/channels/discord/.env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    get_secret = VAULT / "x_System/Scripts/get-secret.sh"
    result = subprocess.run(
        [str(get_secret), "discord-bot-token"],
        capture_output=True,
        text=True,
        env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"},
        timeout=10,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Discord token unavailable")
    return result.stdout.strip()


def discord_post(path: str, body: dict[str, Any], token: str) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "HarnessInteractionRouter/1.0",
    }
    # Interaction callbacks are authorised by the interaction token in the URL
    # and need no bot token, so an Approve tap is answered before any Keychain
    # read to avoid losing the interaction while waiting for credentials.
    if token:
        headers["Authorization"] = f"Bot {token}"
    req = urllib.request.Request(
        f"{DISCORD_API}{path}",
        data=data,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def discord_patch(path: str, body: dict[str, Any], token: str) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{DISCORD_API}{path}",
        data=data,
        headers=({"Authorization": f"Bot {token}"} if token else {}) | {
            "Content-Type": "application/json",
            "User-Agent": "HarnessInteractionRouter/1.0",
        },
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def discord_delete(path: str) -> tuple[int, str]:
    """DELETE through the interaction webhook (no bot token needed)."""
    req = urllib.request.Request(
        f"{DISCORD_API}{path}", method="DELETE",
        headers={"User-Agent": "HarnessInteractionRouter/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def ack_interaction(interaction_id: str, token_str: str, token: str,
                    response_type: int = INTERACTION_RESPONSE_DEFERRED_UPDATE,
                    payload: dict[str, Any] | None = None) -> tuple[int, str]:
    body: dict[str, Any] = {"type": response_type}
    if payload is not None:
        body["data"] = payload
    return discord_post(
        f"/interactions/{interaction_id}/{token_str}/callback",
        body,
        token,
    )


def edit_followup_message(application_id: str, interaction_token: str,
                          content: str, token: str) -> tuple[int, str]:
    return discord_patch(
        f"/webhooks/{application_id}/{interaction_token}/messages/@original",
        {"content": content},
        token,
    )


def send_followup_ephemeral(application_id: str, interaction_token: str,
                            content: str, token: str) -> tuple[int, str]:
    return discord_post(
        f"/webhooks/{application_id}/{interaction_token}",
        {"content": content, "flags": EPHEMERAL},
        token,
    )


def edit_message(channel_id: str, message_id: str, content: str,
                 token: str, clear_components: bool = True) -> tuple[int, str]:
    body: dict[str, Any] = {"content": content}
    if clear_components:
        body["components"] = []
    return discord_patch(
        f"/channels/{channel_id}/messages/{message_id}",
        body,
        token,
    )


def extract_user_id(interaction: dict[str, Any]) -> str:
    member = interaction.get("member") or {}
    user = member.get("user") or interaction.get("user") or {}
    return str(user.get("id", ""))


def parse_custom_id(custom_id: str) -> tuple[str, list[str]]:
    parts = custom_id.split(":")
    if not parts:
        return "", []
    return parts[0], parts[1:]


def run_responder(action: str, sha_prefix: str, channel_id: str, message_id: str,
                  logger: logging.Logger) -> tuple[int, str]:
    """Invoke the approval responder script."""
    if not REQUEST_APPROVAL_RESPONDER.exists():
        return 2, "responder script not found"
    cmd = [
        sys.executable,
        str(REQUEST_APPROVAL_RESPONDER),
        action,
        "--sha", sha_prefix,
        "--channel-id", channel_id,
        "--message-id", message_id,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    logger.info("responder rc=%s stdout=%s stderr=%s", proc.returncode,
                proc.stdout.strip()[:300], proc.stderr.strip()[:300])
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def run_task_action(action: str, task_id: str, offset: str,
                    logger: logging.Logger) -> tuple[int, str]:
    """Invoke task-action.py for complete/snooze."""
    if not TASK_ACTION.exists():
        return 2, "task-action script not found"
    cmd = [
        sys.executable,
        str(TASK_ACTION),
        "--task-id", task_id,
        "--action", action,
    ]
    if action == "snooze" and offset:
        cmd.extend(["--offset", offset])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    logger.info(
        "task-action rc=%s cmd=%s stdout=%s stderr=%s",
        proc.returncode, " ".join(cmd),
        proc.stdout.strip()[:300], proc.stderr.strip()[:300],
    )
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def run_task_session_launcher(provider: str, task_id: str, message_id: str,
                              source_post: str,
                              logger: logging.Logger) -> tuple[int, str, dict[str, Any]]:
    """Create a trusted task seed in the selected Discord orchestrator lane."""
    if not TASK_SESSION_LAUNCHER.exists():
        return 2, "task-session launcher not found", {}
    cmd = [
        sys.executable, str(TASK_SESSION_LAUNCHER),
        "--provider", provider,
        "--task-id", task_id,
        "--source-message-id", message_id,
        "--source-post", source_post,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    combined = (proc.stdout + proc.stderr).strip()
    logger.info("task-session-launch provider=%s task=%s rc=%s output=%s",
                provider, task_id, proc.returncode, combined[:300])
    if proc.returncode != 0:
        return proc.returncode, combined, {}
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return 3, "launcher returned invalid JSON", {}
    return 0, combined, payload


SNOOZE_OFFSETS = {"1d", "1w", "1m", "2d"}  # 2d is legacy: old cards still carry it
START_PROVIDERS = {"claude", "chatgpt"}


def approval_record(prefix: str, sha_prefix: str) -> str:
    """The durable channel message an Approve or Reject tap becomes. "Received",
    not "sent": the daemon confirms the outcome. The
    `send sha:` / `reject sha:` grammar is what the daemon reads: keep it intact."""
    if prefix == "approve":
        return (f"Approved via button by <@{APPROVER_USER_ID}>. "
                f"Received; running send sha:{sha_prefix} now. "
                "You get a verified-live or failure note here.")
    return f"Rejected via button by <@{APPROVER_USER_ID}>. reject sha:{sha_prefix}"


def plan_answer(interaction: dict[str, Any]) -> tuple[int, dict[str, Any] | None, str]:
    """What to answer Discord, decided from the tap itself and nothing else.

    No file, network, Keychain or subprocess work may ever be added here: the
    gateway client sends this answer as its first action on a tap
    to meet the response deadline. Everything that needs a lookup happens
    afterwards in handle_interaction.

    Returns (response type, payload, kind); kind is "work" (carry on) or
    "refused" (the answer already told them why, nothing more to run).
    """
    def refuse(text: str) -> tuple[int, dict[str, Any], str]:
        return (INTERACTION_RESPONSE_CHANNEL_MESSAGE_WITH_SOURCE,
                {"content": text[:1900], "flags": EPHEMERAL}, "refused")

    if extract_user_id(interaction) != APPROVER_USER_ID:
        return refuse("Not authorized.")
    data = interaction.get("data") or {}
    if interaction.get("type") == INTERACTION_TYPE_APPLICATION_COMMAND:
        if _get_slash_handler is None:
            return refuse("Slash commands not available.")
        name = str(data.get("name") or "")
        if _get_slash_handler(name) is None:
            return refuse(f"Unknown command: /{name}")
        return INTERACTION_RESPONSE_DEFERRED_CHANNEL_MESSAGE, {}, "work"

    custom_id = str(data.get("custom_id") or "")
    prefix, args = parse_custom_id(custom_id)
    if prefix in ("approve", "reject"):
        sha_prefix = (args[0] if args else "").lower()
        if not re.fullmatch(r"[a-f0-9]{12,64}", sha_prefix):
            return refuse(f"Malformed approval custom_id: {custom_id!r}")
        # NON-ephemeral on purpose: this message IS the record the daemon
        # verifies, so the tap is answered and stored by Discord in one step and
        # no crash here can separate the two.
        return (INTERACTION_RESPONSE_CHANNEL_MESSAGE_WITH_SOURCE,
                {"content": approval_record(prefix, sha_prefix)}, "work")
    if prefix != "task":
        return refuse(f"unknown custom_id prefix: {prefix}")
    if len(args) < 2:
        return refuse("task: malformed custom_id")
    sub, task_id = args[0], args[-1]
    if sub not in ("complete", "snooze", "start"):
        return refuse(f"unknown task sub: {sub}")
    if sub != "complete" and len(args) < 3:
        return refuse(f"task:{sub}: missing {'offset' if sub == 'snooze' else 'provider'} or id")
    if sub == "snooze" and args[1] not in SNOOZE_OFFSETS:
        return refuse(f"task:snooze: unsupported offset {args[1]!r}")
    if sub == "start" and args[1] not in START_PROVIDERS:
        return refuse(f"task:start: unsupported provider {args[1]!r}")
    if not TASK_ID_RE.match(task_id):
        return refuse(f"task:{sub}: invalid task id {task_id!r} (expected TH-<8hex>). "
                      "Truncation bug? Check #errors.")
    return INTERACTION_RESPONSE_DEFERRED_UPDATE, None, "work"


def record_landed(channel_id: str, message_id: str, interaction_id: str,
                  logger: logging.Logger) -> bool:
    """Did Discord store this tap's record even though we never saw its reply?
    Looks for the message Discord stamped with this exact interaction id."""
    try:
        req = urllib.request.Request(
            f"{DISCORD_API}/channels/{channel_id}/messages?limit=100&after={message_id}",
            headers={"Authorization": f"Bot {load_token()}",
                     "User-Agent": "HarnessInteractionRouter/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            messages = json.loads(resp.read())
        return any(str((m.get("interaction_metadata") or {}).get("id")) == interaction_id
                   for m in messages)
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not look for the tap record: %s", exc)
        return False


def withdraw_record(application_id: str, interaction_token: str, reason: str,
                    logger: logging.Logger) -> None:
    """The tapped card is not live, so its record can never send anything (the
    daemon only acts on a pending card posted before the tap). Take the record
    back and tell them privately what to do instead."""
    logger.warning("reject: %s", reason)
    original = f"/webhooks/{application_id}/{interaction_token}/messages/@original"
    status, body = discord_delete(original)
    if status >= 400 and status != 404:
        status, body = discord_patch(original, {"content": reason[:1900]}, "")
        if status >= 400:
            logger.error("could not withdraw record status=%s body=%s", status, body[:200])
        return
    send_followup_ephemeral(application_id, interaction_token, reason[:1900], "")


def handle_slash_command(interaction: dict[str, Any], application_id: str,
                          interaction_id: str, interaction_token: str,
                          token: str, logger: logging.Logger) -> int:
    """Type=2 APPLICATION_COMMAND dispatcher. The deferred answer has already gone
    out (plan_answer); run the handler, then fill in the reply."""
    data = interaction.get("data") or {}
    name = str(data.get("name") or "")
    handler = _get_slash_handler(name)

    try:
        result = handler(interaction, logger)
    except Exception as exc:  # noqa: BLE001
        logger.exception("/%s handler raised: %s", name, exc)
        edit_followup_message(
            application_id, interaction_token,
            f"`/ {name}` failed: {exc}", token,
        )
        return 3

    body = {k: v for k, v in (result or {}).items() if v is not None}
    if "content" not in body and "embeds" not in body:
        body["content"] = "(empty response)"
    status, resp_body = discord_patch(
        f"/webhooks/{application_id}/{interaction_token}/messages/@original",
        body,
        token,
    )
    logger.info("/%s followup status=%s", name, status)
    return 0 if status < 400 else 4


def handle_interaction(interaction: dict[str, Any], logger: logging.Logger) -> int:
    """Route one interaction. Returns exit code (0 ok, non-zero error)."""
    interaction_id = str(interaction.get("id", ""))
    interaction_token = str(interaction.get("token", ""))
    application_id = str(interaction.get("application_id", ""))
    interaction_type = interaction.get("type")
    data = interaction.get("data") or {}
    custom_id = str(data.get("custom_id") or "")
    user_id = extract_user_id(interaction)
    message = interaction.get("message") or {}
    channel_id = str(interaction.get("channel_id") or message.get("channel_id") or "")
    message_id = str(message.get("id") or "")
    original_content = str(message.get("content") or "")

    logger.info(
        "interaction id=%s custom_id=%s user_id=%s channel_id=%s message_id=%s",
        interaction_id, custom_id, user_id, channel_id, message_id,
    )

    if not interaction_id or not interaction_token or not application_id:
        logger.error("missing interaction identifiers; cannot ACK")
        return 2

    # ANSWER FIRST. Discord drops a tap that waits more than 3 seconds, so the
    # answer is worked out from the tap alone (plan_answer) and goes out before
    # any file, Keychain or network work. In live use the gateway client has
    # already sent it from memory and passes the result in `_answered`; run on
    # its own, this module sends it here. No bot token: the interaction token in
    # the URL authorises the answer.
    started = time.monotonic()
    response_type, payload, kind = plan_answer(interaction)
    answered = interaction.get("_answered")
    if answered:
        status, body = int(answered.get("status") or 0), str(answered.get("body") or "")
        answer_ms = answered.get("ms")
    else:
        status, body = ack_interaction(interaction_id, interaction_token, "",
                                       response_type=response_type, payload=payload)
        answer_ms = tap_age_ms(interaction_id)
    # No reply at all (0) counts as refused.
    ok = 200 <= status < 400
    elapsed_ms = int((time.monotonic() - started) * 1000)
    label = custom_id or f"/{data.get('name')}"
    token = ""

    if kind == "refused":
        logger.warning("reject: %s", (payload or {}).get("content"))
        note_answer(interaction_id, "refusal", status, body, logger, answer_ms)
        bad_id = custom_id.split(":")[-1]
        if (user_id == APPROVER_USER_ID and custom_id.startswith("task:")
                and "invalid task id" in str((payload or {}).get("content"))):
            notify_errors_channel(token, custom_id, bad_id, logger)
        return 1

    note_answer(interaction_id, label, status, body, logger, answer_ms)
    if interaction_type == INTERACTION_TYPE_APPLICATION_COMMAND:
        return handle_slash_command(
            interaction, application_id, interaction_id,
            interaction_token, token, logger,
        )

    prefix, args = parse_custom_id(custom_id)

    # ONE-CLICK APPROVE/REJECT. The answer itself is the durable
    # record: a NON-ephemeral message with the same token grammar as a typed
    # approval, stamped by Discord with interaction_metadata naming the clicker.
    # The marker-watcher daemon finds it on its next sweep (after any restart),
    # verifies clicker == Owner and author == this bot, and executes through the
    # unchanged gate. This router writes NO approval state and cannot cause a
    # send by itself. A second tap writes a second record for a card the daemon
    # has already claimed, so it can never send twice.
    if prefix in ("approve", "reject"):
        sha_prefix = args[0].lower()
        if not ok and status != 404 and record_landed(channel_id, message_id, interaction_id, logger):
            status, ok = 204, True
        state = pending_state(sha_prefix)
        if state == "unknown":  # a record caught mid-move between folders
            time.sleep(0.5)
            state = pending_state(sha_prefix)
        # A button they can see either works or says plainly why not and what to
        # tap instead. Explain whether the approval is still valid.
        # Use one plain sentence each, no ids or internal words.
        not_live = {
            "pending": "",
            "completed": "This already went out. Nothing more to do.",
            "inflight": "This is sending now. You get a note in this thread when it lands.",
            "voided": ("This card is retired, so nothing was sent. Tap Approve on the newest "
                       "card for this message, or ask me here for a fresh one."),
            "failed": ("This card's send failed earlier, so nothing was sent. Tap Approve on "
                       "the newest card for this message, or ask me here for a fresh one."),
        }.get(state, "This card is no longer live, so nothing was sent. "
                     "Ask me here for a fresh card.")
        if not_live and not (ok and tap_already_took(state, prefix, interaction_id, sha_prefix)):
            if ok:
                withdraw_record(application_id, interaction_token, not_live, logger)
            return 1
        logger.info("%s click sha=%s durable-record status=%s elapsed_ms=%s",
                    prefix, sha_prefix, status, elapsed_ms)
        if not ok:
            logger.error("failed to create durable %s record sha=%s body=%s",
                         prefix, sha_prefix, body[:300])
            tell_tap_lost(prefix, sha_prefix, channel_id, status, body,
                          answer_ms if answer_ms is not None else elapsed_ms, logger)
            return 4
        stale = sender_heartbeat_stale_min() if prefix == "approve" else None
        if stale is not None:
            edit_followup_message(
                application_id, interaction_token,
                approval_record(prefix, sha_prefix)
                + f"\nWARNING: the sender has not checked in for {stale} minutes. "
                  "The unsent-approvals watchdog will alert you if this does not go out.", "")
        # Best-effort: strip the buttons from the clicked token message so the
        # UI reflects that the decision was received.
        if channel_id and message_id:
            try:
                edit_message(channel_id, message_id, original_content, load_token(),
                             clear_components=True)
            except Exception as exc:  # noqa: BLE001
                logger.warning("could not strip buttons after %s sha=%s: %s",
                               prefix, sha_prefix, exc)
        return 0

    # Task buttons. The tap was received, so its work runs even if Discord
    # refused the answer.
    sub, task_id = args[0], args[-1]
    if sub in ("complete", "snooze"):
        offset = args[1] if sub == "snooze" else ""
        rc, out = run_task_action_locked(sub, task_id, offset, logger)
        if rc != 0:
            send_followup_ephemeral(application_id, interaction_token,
                                    f"{sub} failed: {out[:200]}", token)
            return 1
        if sub == "complete":
            new_content = f"[DONE {datetime.now().strftime('%H:%M')}] {original_content}"
            note = f"Completed {task_id}"
        else:
            match = re.search(r"\buntil\s+(\d{4}-\d{2}-\d{2})\b", out)
            new_content = f"[SNOOZED until {match.group(1) if match else offset}] {original_content}"
            note = f"Snoozed {task_id} {offset}"
        update_source_after_answer(application_id, interaction_token,
                                   channel_id, message_id, new_content, logger)
        send_followup_ephemeral(application_id, interaction_token, note, token)
        return 0

    # task:start. The launcher keeps a ledger per card and provider, so a repeat
    # tap or a replay after a restart never opens a second session.
    provider = args[1]
    rc, out, launch = run_task_session_launcher(
        provider, task_id, message_id, original_content, logger)
    if rc != 0:
        send_followup_ephemeral(application_id, interaction_token,
                                f"Session start failed: {out[:200]}", token)
        return 3
    url = str(launch.get("thread_url", ""))
    new_content = f"[STARTED IN {'CLAUDE' if provider == 'claude' else 'CHATGPT'}] {original_content}\n{url}"
    status, body = edit_message(channel_id, message_id, new_content, load_token(),
                                clear_components=True)
    if status >= 400:
        logger.error("task:start source edit failed status=%s body=%s", status, body[:200])
    send_followup_ephemeral(application_id, interaction_token,
                            f"Started {task_id} in {provider.title()}: {url}", token)
    return 0


def tap_already_took(state: str, prefix: str, interaction_id: str, sha_prefix: str) -> bool:
    """The daemon sweeps every 2 seconds, so on a busy machine it can act on THIS
    tap before the check above runs. Then the card stopped being pending because
    the tap worked: keep the record and say nothing. Covers a batch button by
    looking at each send it holds."""
    folders = {"approve": {"inflight": INFLIGHT_DIR, "completed": COMPLETED_DIR,
                           "failed": FAILED_DIR},
               "reject": {"voided": VOIDED_DIR}}[prefix]
    if state not in folders:
        return False
    shas = [sha_prefix[:12]]
    try:
        tapped = ((int(interaction_id) >> 22) + DISCORD_EPOCH_MS) / 1000
        batch = HERE / "batches" / f"{sha_prefix[:12]}.json"
        if batch.exists():
            shas += [str(m)[:12] for m in json.loads(batch.read_text()).get("members", [])]
    except Exception:  # noqa: BLE001
        return False
    for sha in shas:
        for folder in folders.values():
            try:
                rec = json.loads((folder / f"{sha}.json").read_text())
            except Exception:  # noqa: BLE001
                continue
            nested = rec.get("pending") if isinstance(rec.get("pending"), dict) else {}
            when = (rec.get("claimed_at") or nested.get("claimed_at")
                    or rec.get("voided_at"))
            try:
                if when and datetime.fromisoformat(str(when)).timestamp() >= tapped:
                    return True
            except ValueError:
                continue
    return False


# Answer-time watch. Discord drops any tap we do not answer
# within 3 seconds of the tap. We aim for well under one second and warn in
# #errors once an answer passes SLOW_ANSWER_MS, long before a tap is lost.
# Measured from Discord's own tap time (encoded in the interaction id) to the
# moment our answer came back, so queueing and network time both count.
SLOW_ANSWER_MS = 1500
SLOW_ALERT_GAP_SEC = 30 * 60
SLOW_ALERT_STATE = HERE / "state" / "slow-tap-alert.json"
DISCORD_EPOCH_MS = 1420070400000
TASK_ACTION_LOCK = HERE / "state" / "task-action.lock"


def tap_age_ms(interaction_id: str) -> int | None:
    """Milliseconds since Discord created this interaction (the tap)."""
    try:
        created_ms = (int(interaction_id) >> 22) + DISCORD_EPOCH_MS
    except (TypeError, ValueError):
        return None
    return int(time.time() * 1000) - created_ms


def note_answer(interaction_id: str, label: str, status: int, body: str,
                logger: logging.Logger, answer_ms: int | None = None) -> None:
    """Log how long the tap waited for our answer; warn #errors when slow or
    refused. Best effort: never raises, never blocks the tap."""
    if answer_ms is None:
        answer_ms = tap_age_ms(interaction_id)
    logger.info("answer %s status=%s answer_ms=%s", label, status, answer_ms)
    try:
        refused = not 200 <= status < 400 and not label.startswith(("approve:", "reject:"))
        slow = answer_ms is not None and answer_ms > SLOW_ANSWER_MS
        if not (refused or slow):
            return
        now = time.time()
        if slow and not refused:
            try:
                last = float(json.loads(SLOW_ALERT_STATE.read_text()).get("at", 0))
            except Exception:  # noqa: BLE001
                last = 0.0
            if now - last < SLOW_ALERT_GAP_SEC:
                return
            SLOW_ALERT_STATE.parent.mkdir(parents=True, exist_ok=True)
            SLOW_ALERT_STATE.write_text(json.dumps({"at": now}))
        what = ("was refused by Discord" if refused
                else "was answered, but slowly")
        discord_post(
            f"/channels/{ERRORS_CHANNEL_ID}/messages",
            {"content": (f"Button tap ({label[:60]}) {what}: {answer_ms} ms after the tap "
                         f"(warn above {SLOW_ANSWER_MS} ms, Discord drops at 3000 ms). "
                         f"Status {status} {body[:150]}. Check machine load and the "
                         "gateway router log.")[:1900]},
            load_token(),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("answer-time alert failed: %s", exc)


def update_source_after_answer(application_id: str, interaction_token: str,
                               channel_id: str, message_id: str, new_content: str,
                               logger: logging.Logger) -> None:
    """After a deferred answer, edit the card through the interaction webhook
    (no bot token). Fall back to a bot edit if the interaction expired."""
    status, body = discord_patch(
        f"/webhooks/{application_id}/{interaction_token}/messages/@original",
        {"content": new_content[:1900], "components": []}, "")
    logger.info("edit(@original) status=%s body=%s", status, body[:200])
    if status >= 400 and channel_id and message_id:
        try:
            edit_message(channel_id, message_id, new_content[:1900], load_token(),
                         clear_components=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("card edit fallback failed: %s", exc)


def run_task_action_locked(action: str, task_id: str, offset: str,
                           logger: logging.Logger) -> tuple[int, str]:
    """Taps now run side by side, so task file writes take turns."""
    import fcntl
    TASK_ACTION_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(TASK_ACTION_LOCK, "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            return run_task_action(action, task_id, offset, logger)
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def tell_tap_lost(prefix: str, sha_prefix: str, channel_id: str, status: int,
                  body: str, elapsed_ms: int, logger: logging.Logger) -> None:
    """A tap Discord refused never reaches the send system. Say so at once, in
    the thread, in one plain sentence, and leave the card's buttons live so one
    more tap works. Detail goes to #errors only. Never carries the approval
    token grammar, so this message can never count as an approval itself.
    """
    try:
        token = load_token()
    except Exception as exc:  # noqa: BLE001
        logger.error("tap lost sha=%s and the notice could not be posted: %s", sha_prefix, exc)
        return
    verb = "Approve" if prefix == "approve" else "Reject"
    if channel_id:
        discord_post(
            f"/channels/{channel_id}/messages",
            {"content": (f"<@{APPROVER_USER_ID}> Your {verb} tap did not go through, so nothing "
                         f"was sent. Tap {verb} on the card again."),
             "allowed_mentions": {"users": [APPROVER_USER_ID]}},
            token,
        )
    discord_post(
        f"/channels/{ERRORS_CHANNEL_ID}/messages",
        {"content": (f"Lost {prefix} tap for card {sha_prefix}: Discord refused the reply "
                     f"(status {status}, {body[:200]}) after {elapsed_ms} ms. Owner was told "
                     "in the thread to tap again; the card still has its buttons.")[:1900]},
        token,
    )


def notify_errors_channel(token: str, custom_id: str, task_id: str,
                          logger: logging.Logger) -> None:
    """Post a loud message to #errors when a malformed task id slips through.

    Generated task buttons may contain task ids truncated from 8 to 7
    chars. Without this notification the failure can go unnoticed:
    Owner clicks the button, gets an ephemeral error, and the issue never gets
    investigated. This makes it visible.
    """
    content = (
        f":rotating_light: Malformed task id in button press. "
        f"custom_id=`{custom_id}` task_id=`{task_id}` "
        f"expected `TH-<8 lowercase hex>`. Snooze/complete will fail. "
        f"Likely upstream truncation bug in task-helper nudge poster."
    )
    try:
        discord_post(
            f"/channels/{ERRORS_CHANNEL_ID}/messages",
            {"content": content[:1900]},
            token or load_token(),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to post to #errors channel: %s", exc)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-stdin", action="store_true",
                        help="Read interaction JSON from stdin (gateway dispatch mode)")
    parser.add_argument("--interaction-file", default="",
                        help="Read interaction JSON from a file (test mode)")
    args = parser.parse_args()

    logger = setup_logging()

    if args.from_stdin:
        raw = sys.stdin.read()
        if not raw.strip():
            print("no stdin input", file=sys.stderr)
            return 2
        interaction = json.loads(raw)
    elif args.interaction_file:
        interaction = json.loads(Path(args.interaction_file).read_text())
    else:
        print("usage: router.py --from-stdin OR --interaction-file <path>", file=sys.stderr)
        return 2

    try:
        return handle_interaction(interaction, logger)
    except Exception as exc:  # noqa: BLE001
        logger.exception("router error: %s", exc)
        return 3


if __name__ == "__main__":
    sys.exit(main())
