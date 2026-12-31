#!/usr/bin/env python3
"""Discord approval marker watcher daemon (One-Click Outbox).

ONE RECONCILER, ONE EXECUTOR, ONE CLAIM.

This is the single executor for gated outbound sends (Slack post/update, Gmail
send). A staged send becomes an executed send only when a DURABLE, Discord-
verifiable approval record from Owner exists in the prompt thread. Two
equivalent record shapes are honored, both reconciled by this daemon:

  1. Typed token: Owner replies `send sha:<12-hex-prefix>` (author check).
  2. Button click: Owner clicks the Approve button; the router answers the
     Discord-verified interaction with a NON-EPHEMERAL channel message whose
     server-set interaction_metadata identifies the clicker. That message is
     durable history, so the click survives daemon restarts exactly like a
     typed token. The reliability concern with buttons (a raw INTERACTION_CREATE
     is delivered once and never redelivered) is solved by converting the click
     into a durable channel message at click time; this daemon never trusts the
     raw event, only the durable record it left behind.

Workers stage a send by writing only `pending/<sha>.json` (via
request_approval.py, which now runs EVERY send-time check with --validate-only
BEFORE the prompt is posted, so by the time a button exists the only remaining
operation is the raw API send). Nothing writes `approvals/<sha>.json`.

Steady-state flow per poll (reconcile_once):

  1. drain_legacy_approvals(): TRANSITIONAL. Drains any pre-existing
     approvals/<sha>.json markers left in flight at cutover. Steady state this
     dir stays empty because nobody writes it. A legacy marker fires ONLY when a
     genuine Owner-authored `send sha:` token also exists in the prompt thread
     (same author check as process_pending, via find_approver_tokens); a bare
     marker is never trusted for identity and FAILS CLOSED. An approved marker
     with NO pending is reported LOUDLY to #errors, never silently dropped.

  2. process_pending(): PRIMARY. For each pending/<sha>.json, read the prompt
     channel and look for a Owner-authored message after the prompt:
       - `send sha:<prefix>` matching full_sha  -> CLAIM + EXECUTE
       - `reject sha:<prefix>` / `cancel sha:<prefix>` matching full_sha -> VOID
       - neither, and pending older than TYPED_TOKEN_MAX_PENDING_AGE_DAYS
         -> EXPIRE (void + one #errors note)

CLAIM is an atomic os.rename(pending/<sha>.json -> inflight/<sha>.json). The
rename winner is the only executor; a FileNotFoundError means another sweep
already claimed it, so we no-op. This gives exactly-once execution on one
filesystem.

Approver-identity authority lives HERE, in this daemon, on EVERY execution
path. The outbound gate scripts (post_with_gate / update_with_gate /
send_with_gate) do NOT re-verify the approver id: their only send authority is
the sha256 canonical-draft hash match (they confirm the bytes to be sent equal
the approved bytes, nothing more). Every execution
path must therefore authenticate the approver independently of the
draft hash. Both execution paths verify the approver id before
they ever call a gate: process_pending requires a Owner-authored `send sha:`
token in the prompt thread, and drain_legacy_approvals (the transitional
approvals/ drain) requires the SAME Owner-authored token before honoring any
legacy marker. Neither path trusts a bare on-disk marker for identity, because
a visible draft identifier and a local file are insufficient evidence of
the approver's identity.

No silent outcomes. An approved message can encounter an unbounded
API call. If the daemon stops the call at the send
timeout, it must report the uncertain outcome and reconcile delivery.
Every executed send now ends in exactly one of three reported states:

  SENT       only with destination confirmation: the gate returned the Slack
             ts / Gmail id / Teams id, OR a destination readback (Slack history,
             Gmail Sent search) found the message. -> completed/, [SENT], and
             the async verifier reports "Verified live" to the thread.
  NOT SENT   the gate failed before sending (pre-send exit code), or a
             destination readback proved the message is absent. -> failed/,
             "NOT sent: <reason>" posted to the originating thread AND #errors.
  UNVERIFIED delivery unknown (timeout, network error, crash) and the
             destination could not be read. Stays in inflight/, reported once to
             the thread and #errors, re-checked every VERIFY_RETRY_SEC, and after
             MAX_UNVERIFIED_SEC moved to failed/ as "NOT confirmed sent".

Stuck in-flight recovery (reconcile_inflight) runs at startup AND on every
sweep, for entries older than the send timeout plus a grace period. Nothing is
ever re-queued to pending/ and nothing is ever re-sent: a fresh approval (a new
staged prompt and a new click) is always required after a failure. The gate
scripts' own dedupe window is a second layer against a double send.

Logging goes to x_System/Assistant/logs/discord-marker-watcher.log (gitignored,
the LaunchAgent pattern). The handler reopens the file if it is replaced or
deleted underneath the process. Keep runtime logs outside any
git-tracked folder because a checkout can replace the files
and leave a daemon writing to orphaned inodes without producing
visible log entries.

Gates preserved: this daemon does NOT bypass any P0 check. It passes through
every flag the caller staged (gate-json, approval-json,
discord-approval-message-id, discord-approver-user-id, approved-draft-sha). The
outbound gate scripts remain the sole point of send enforcement.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import hashlib
import html
import importlib.util
import json
import logging
import logging.handlers
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo(_owner_settings.time_zone())
except Exception:  # noqa: BLE001
    _ET = timezone.utc

VAULT = Path("__HARNESS_HOME__")
HERE = Path(__file__).resolve().parent
APPROVALS_DIR = HERE / "approvals"          # transitional inbox (drained, never written in steady state)
PENDING_DIR = HERE / "pending"              # staged sends awaiting a typed token
BATCHES_DIR = PENDING_DIR.parent / "batches"
MIRRORS_DIR = HERE / "mirrors"              # Gmail mirror draft ids, kept outside pending/ (Codex audit #1)
# Paced one-tap batch release distributes approved sends over a
# configured interval after a single approval. A batch record
# with release.mode == "paced" is released by batch_release.py: same approval,
# same claim, same gate, plus pacing, a live count, alerts, a watchdog and a
# final summary. If the module cannot load, such a batch never fires (fail closed).
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
try:
    import batch_release
except Exception:  # noqa: BLE001
    batch_release = None


def _paced_batch(batch_sha: Any) -> bool:
    """True when this batch is released by batch_release.py, or would be but the
    module failed to load (then the caller leaves it alone: nothing fires)."""
    key = str(batch_sha or "")[:12]
    if not key:
        return False
    if batch_release is not None:
        return batch_release.is_paced(key)
    try:
        return (json.loads((BATCHES_DIR / f"{key}.json").read_text()).get("release") or {}).get("mode") == "paced"
    except Exception:  # noqa: BLE001
        return False
_BATCH_UNREADABLE_SEEN: set[str] = set()
# Batch release rules for multiple messages covered by one approval.
#  - not_before: a batch record may carry an ISO time. A batch Approve tapped
#    before that time never fires, not even later; only a tap made at or after
#    it counts. The early tap gets one plain note in the thread.
#  - order: members send in the order the batch record lists them.
#  - fairness: at most BATCH_SENDS_PER_SWEEP members per sweep, and single
#    cards are always checked first, so other approvals never wait behind a batch.
#  - circuit breaker: BATCH_PAUSE_AFTER_FAILS failures in a row pause the rest
#    of the batch with one note, instead of one failure ping per member.
#  - one rolling progress message per batch instead of a receipt per member.
BATCH_SENDS_PER_SWEEP = 3
BATCH_PAUSE_AFTER_FAILS = 3
_BATCH_HELD_NOTED: set[str] = set()


def _snowflake_epoch(message_id: Any) -> float | None:
    """When Discord created a message, from its id. None if the id is not a snowflake."""
    try:
        return ((int(str(message_id)) >> 22) + 1420070400000) / 1000.0
    except Exception:  # noqa: BLE001
        return None


def batch_not_before(brec: dict[str, Any]) -> float | None:
    """Epoch before which this batch's Approve never fires. None means no hold.
    A value that cannot be read holds the batch for good (fail closed)."""
    raw = brec.get("not_before")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw)).timestamp()
    except Exception:  # noqa: BLE001
        return float("inf")


def _batch_state_path(batch_sha: str) -> Path:
    return BATCHES_DIR / f"{batch_sha[:12]}.progress.json"


def _batch_state(batch_sha: str) -> dict[str, Any]:
    try:
        return load_json(_batch_state_path(batch_sha))
    except Exception:  # noqa: BLE001
        return {}


def batch_paused(batch_sha: str) -> bool:
    return bool(_batch_state(batch_sha).get("paused"))


def _when_et(epoch: float) -> str:
    try:
        return datetime.fromtimestamp(epoch, _ET).strftime("%a %b %-d, %-I:%M %p ET")
    except Exception:  # noqa: BLE001
        return "the release time"


def note_held_batch_tap(pending: dict[str, Any], batch_sha: str, msg: dict[str, Any],
                        hold_until: float, discord_token: str, logger: logging.Logger) -> None:
    """One plain note per early tap on a held batch. Never silent, never repeated."""
    key = f"{batch_sha[:12]}:{msg.get('id')}"
    if key in _BATCH_HELD_NOTED:
        return
    _BATCH_HELD_NOTED.add(key)
    marker = BATCHES_DIR / f"{batch_sha[:12]}.held-taps.json"
    try:
        seen = load_json(marker).get("taps", []) if marker.exists() else []
    except Exception:  # noqa: BLE001
        seen = []
    if str(msg.get("id")) in seen:
        return
    logger.warning("batch %s tapped before its release time; ignored msg=%s", batch_sha[:12], msg.get("id"))
    try:
        post_thread_report(
            pending,
            f"That batch is held until {_when_et(hold_until)}. Nothing was sent, and this tap "
            "will not send later. Tap Approve again once the release conditions are met.",
            discord_token, logger)
        atomic_write_json(marker, {"taps": seen + [str(msg.get("id"))]})
    except Exception as exc:  # noqa: BLE001
        logger.error("held-batch note failed batch=%s: %s", batch_sha[:12], exc)


_BATCH_PERSON_BLOCK = re.compile(
    r"recent email\(s\) to|sent to .{1,80} in the last \d+ days|send hold|"
    r"employment verification|relationship check|do.not.contact|opted? out", re.I)


def note_batch_result(sha_prefix: str, pending: dict[str, Any], ok: bool, reason: str,
                      discord_token: str, logger: logging.Logger) -> None:
    """Rolling progress for a batch: one message, edited as members finish. Counts
    failures in a row and pauses the batch at BATCH_PAUSE_AFTER_FAILS."""
    batch_sha = str(pending.get("batch_full_sha", "")).lower()
    if not batch_sha:
        return
    try:
        brec = load_json(BATCHES_DIR / f"{batch_sha[:12]}.json")
        total = len(brec.get("members") or [])
        st = _batch_state(batch_sha)
        done = dict(st.get("done") or {})
        done[sha_prefix] = "sent" if ok else "failed"
        st["done"] = done
        sent = sum(1 for v in done.values() if v == "sent")
        failed = sum(1 for v in done.values() if v == "failed")
        # A refusal about one person (we emailed them this week, a send hold, a stale
        # job check) says nothing about the other members, so it neither resets nor
        # grows the streak. Only failures that could hit everyone pause the batch.
        if ok:
            st["fails_in_a_row"] = 0
        elif not _BATCH_PERSON_BLOCK.search(reason or ""):
            st["fails_in_a_row"] = int(st.get("fails_in_a_row") or 0) + 1
        else:
            st["fails_in_a_row"] = int(st.get("fails_in_a_row") or 0)
        just_paused = False
        if (not ok and st["fails_in_a_row"] >= BATCH_PAUSE_AFTER_FAILS and not st.get("paused")
                and sent + failed < total):
            st["paused"] = True
            st["paused_reason"] = reason[:300]
            just_paused = True
        finished = sent + failed >= total
        line = (f"Batch finished: {sent} of {total} reported sent"
                + (f", {failed} not sent (each one is listed above)." if failed else ".")
                if finished else
                f"Batch sending: {sent} of {total} reported sent"
                + (f", {failed} not sent" if failed else "") + ".")
        ch = str(pending.get("discord_prompt_channel_id", ""))
        mid = str(st.get("progress_message_id") or "")
        if mid:
            edit_discord_message(ch, mid, line, discord_token, logger)
        elif ch:
            st["progress_message_id"] = _post_message_id(ch, line, discord_token, logger)
        atomic_write_json(_batch_state_path(batch_sha), st)
        if just_paused:
            left = total - sent - failed
            note = (f"<@{APPROVER_USER_ID}> The batch stopped itself after {st['fails_in_a_row']} "
                    f"failures in a row. {sent} sent, {failed} not sent, {left} still waiting and safe. "
                    f"Last error: {reason[:300]}")
            post_thread_report(pending, note, discord_token, logger)
            post_errors_note(discord_token, f":rotating_light: batch `{batch_sha[:12]}` paused. {note} "
                             f"To resume after the fix: set paused to false in "
                             f"discord-gateway/batches/{batch_sha[:12]}.progress.json.", logger)
    except Exception as exc:  # noqa: BLE001
        logger.error("batch progress note failed sha=%s: %s", sha_prefix, exc)
INFLIGHT_DIR = HERE / "inflight"            # claimed sends currently executing (atomic-rename claim)
COMPLETED_DIR = HERE / "completed"
FAILED_DIR = HERE / "failed"
VOIDED_DIR = HERE / "voided"                # rejected / expired sends
PROCESSED_MARKERS_DIR = HERE / "processed-markers"
# Gitignored log folder shared by every LaunchAgent. Never a git-tracked path:
# a git checkout/rebase replaces tracked files and orphans the open handle.
LOG_DIR = VAULT / "x_System/Assistant/logs"
LOG_PATH = LOG_DIR / "discord-marker-watcher.log"

POST_WITH_GATE = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/post_with_gate.py"
UPDATE_WITH_GATE = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/update_with_gate.py"
SEND_WITH_GATE = VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/send_with_gate.py"
VERIFY_SLACK = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/verify_slack_message.py"
TEAMS_SEND = VAULT / "x_System/Skills/utilities/api/teams-api/scripts/send_channel_message.py"
VERIFY_TEAMS = VAULT / "x_System/Skills/utilities/api/teams-api/scripts/verify_teams_message.py"
# WhatsApp (wacli): wa_send_gated.py is the only sender.
WA_SEND = VAULT / "x_System/Skills/utilities/api/whatsapp-api/scripts/wa_send_gated.py"
VERIFY_WA = VAULT / "x_System/Skills/utilities/api/whatsapp-api/scripts/verify_whatsapp_message.py"

ERRORS_CHANNEL_ID = "100000000007366903"
APPROVER_USER_ID = "000000000000000000"  # Owner; hardcoded server-side identity check

# How long after an orphan approval marker (no pending, transitional only) to
# wait before reporting it loudly and archiving it.
ORPHAN_GRACE_SEC = 30

DEFAULT_POLL_INTERVAL_SEC = 2

# Backstop deadline for one gate-script run. The wrappers now bound every
# network call themselves (Slack connect 10s / read 60s, gws 60 to 90s, Graph
# 30s), so their own clear errors normally fire first; this only catches a
# wrapper that wedges some other way. A timeout is never silent.
DEFAULT_SEND_TIMEOUT_SEC = 300
# An inflight entry older than send timeout + this grace is stuck: no live
# executor can still own it (the loop is single-threaded and a gate child is
# killed at the timeout).
STUCK_GRACE_SEC = 60
# Pause before reading the destination after an unconfirmed send, so a request
# that reached the provider just before the failure has landed.
VERIFY_SETTLE_SEC = 5
# How often to re-read the destination for an entry whose delivery is unknown.
VERIFY_RETRY_SEC = 300
# After this long with delivery still unknown, stop holding it in inflight/:
# record it as failed ("NOT confirmed sent") and tell Owner to check by hand.
MAX_UNVERIFIED_SEC = 6 * 3600

# Approval requires a visible outcome. A stalled send can leave an
# approved message undelivered. Notify the approver and retry only
# when non-delivery is confirmed and the failure is transient.
# A send that PROVABLY did not go out (pre-send exit, or the destination was
# read and the message is absent) for a TRANSIENT reason is retried with the
# same approved bytes, inside the same claim, so one tap still equals at most
# one delivery. Policy blocks (gate, approval or hash mismatch) never retry.
AUTO_RETRY_BACKOFF_SEC = (20, 90)
# A send still running after this long gets a "still sending" note with the
# step it is on, so a tap always produces a visible result within 2 minutes.
SLOW_SEND_NOTICE_SEC = 90
TRANSIENT_FAILURE_MARKERS = (
    "timed out", "timeout", "ratelimited", "rate limited", "network failure",
    "network error", "handshake", "connection reset", "temporarily",
    "could not read prior history", "service unavailable", "internal_error",
    "fatal_error", "attachment_read_timeout", "slack_network_error",
    "did not finish within", "http 5", "502", "503", "504",
)
NON_RETRYABLE_MARKERS = (
    "approval_payload_hash_mismatch", "approval_files_mismatch", "hash mismatch",
    "does not match the approved", "consistency_gate_failed", "task_link_required",
    "bare_auto_linkable_tokens", "links_recipients_cannot_open", "text_too_long",
    "recent_duplicate_exists", "duplicate_blocked", "root_post_blocked",
    "sequence_blocked", "unknown operation", "attachment_missing", "attachment_empty",
)
_retry_sleep = time.sleep  # patched in tests
# The unsent-approvals watchdog (scripts/unsent_watchdog.py, its own
# LaunchAgent) re-flags any approved-but-unsent record every 6 hours.

# Never auto-fire a pending entry older than this. Guards against a stale
# staged send matching an old token after a daemon restart.
TYPED_TOKEN_MAX_PENDING_AGE_DAYS = 14

# Token grammar. Approve: `send sha:<prefix>`. Reject: `reject sha:<prefix>` or
# `cancel sha:<prefix>`. The prefix is 12 to 64 lowercase hex chars and must be
# a prefix of the staged full_sha.
TYPED_TOKEN_RE = re.compile(r"\bsend\b[^\n]*\bsha\s*:\s*([a-f0-9]{12,64})\b", re.I)
REJECT_TOKEN_RE = re.compile(r"\b(?:reject|cancel)\b[^\n]*\bsha\s*:\s*([a-f0-9]{12,64})\b", re.I)
SHA_STEM_RE = re.compile(r"[a-f0-9]{12,64}")
REJECT_TOKEN_EXACT_RE = re.compile(
    r"\A\s*`?\s*(?:reject|cancel)\s+sha\s*:\s*([a-f0-9]{12,64})\s*`?\s*\Z", re.I)
# A TYPED approval must be the whole message: optional backticks around
# `send sha:<prefix>` and nothing else. Require a full-message match.
# A copied approval card may contain instructions alongside other text.
# An embedded fallback line `send sha:<prefix>` must never count as
# an independent approval. Quoting,
# forwarding or discussing a card must never approve it.
TYPED_TOKEN_EXACT_RE = re.compile(
    r"\A\s*`?\s*send\s+sha\s*:\s*([a-f0-9]{12,64})\s*`?\s*\Z", re.I)


class ReopeningRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """RotatingFileHandler that notices when its file is replaced or deleted.

    Before every record it compares the open stream's (device, inode) with the
    path on disk and reopens on a mismatch, the WatchedFileHandler behaviour.
    Without this a process that outlives a file replacement writes into an
    orphaned inode indefinitely.
    """

    _ident: tuple[int, int] | None = None

    def _open(self):  # type: ignore[override]
        Path(self.baseFilename).parent.mkdir(parents=True, exist_ok=True)
        stream = super()._open()
        try:
            st = os.fstat(stream.fileno())
            self._ident = (st.st_dev, st.st_ino)
        except OSError:
            self._ident = None
        return stream

    def _reopen_if_replaced(self) -> None:
        if self.stream is None:
            return
        try:
            st = os.stat(self.baseFilename)
            current = (st.st_dev, st.st_ino)
        except FileNotFoundError:
            current = None
        if current != self._ident:
            try:
                self.stream.close()
            except Exception:  # noqa: BLE001
                pass
            self.stream = self._open()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._reopen_if_replaced()
        except Exception:  # noqa: BLE001
            self.handleError(record)
            return
        super().emit(record)


def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("marker-watcher")
    target = str(LOG_PATH)
    for h in list(logger.handlers):
        if getattr(h, "baseFilename", None) == target:
            return logger
    # Path changed (tests, or a module reload): drop stale handlers.
    for h in list(logger.handlers):
        logger.removeHandler(h)
        try:
            h.close()
        except Exception:  # noqa: BLE001
            pass
    logger.setLevel(logging.INFO)
    logger.propagate = False
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    handler = ReopeningRotatingFileHandler(LOG_PATH, maxBytes=2_000_000, backupCount=5)
    handler.setFormatter(fmt)
    logger.addHandler(handler)
    # Errors also go to stderr (launchd StandardErrorPath) so a broken log file
    # can never hide a failure. INFO is not mirrored: the old full stdout mirror
    # was an unrotated duplicate of the whole log.
    stderr = logging.StreamHandler(sys.stderr)
    stderr.setLevel(logging.ERROR)
    stderr.setFormatter(fmt)
    logger.addHandler(stderr)
    return logger


def ensure_dirs() -> None:
    for d in (APPROVALS_DIR, PENDING_DIR, INFLIGHT_DIR, COMPLETED_DIR, FAILED_DIR,
              VOIDED_DIR, PROCESSED_MARKERS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def ensure_runtime_dirs(logger: logging.Logger) -> bool:
    """Repair and validate executor state directories during every sweep.

    These directories are runtime state, so startup-only creation is not
    sufficient. If one disappears while the daemon is running, an approved
    send must fail visibly instead of being mistaken for an already-claimed
    item.
    """
    try:
        ensure_dirs()
        required = (PENDING_DIR, INFLIGHT_DIR, COMPLETED_DIR, FAILED_DIR,
                    VOIDED_DIR, PROCESSED_MARKERS_DIR)
        missing = [str(path) for path in required if not path.is_dir()]
        if missing:
            raise RuntimeError(f"state paths are not directories: {missing}")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("executor state directory repair failed: %s", exc)
        return False


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2))
    tmp.replace(path)


def load_discord_token() -> str:
    if os.environ.get("DISCORD_BOT_TOKEN"):
        return os.environ["DISCORD_BOT_TOKEN"].strip()
    env_path = Path.home() / ".config/your-discord-integration/.env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    get_secret = VAULT / "x_System/Scripts/get-secret.sh"
    res = subprocess.run(
        [str(get_secret), "discord-bot-token"],
        capture_output=True, text=True,
        env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"},
        timeout=10,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "Discord token unavailable")
    return res.stdout.strip()


def edit_discord_message(channel_id: str, message_id: str, content: str,
                         token: str, logger: logging.Logger,
                         clear_components: bool = False) -> None:
    """Patch the prompt message content. Best-effort, never raises.

    clear_components=True also removes the Approve/Reject row, so a dead card
    never looks live or invites a duplicate action.
    """
    if not channel_id or not message_id:
        return
    payload: dict[str, Any] = {"content": content}
    if clear_components:
        payload["components"] = []
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
        data=body,
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "HarnessMarkerWatcher/1.0",
        },
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            logger.info("discord patch status=%s", resp.status)
    except urllib.error.HTTPError as exc:
        logger.warning("discord patch HTTP %s: %s", exc.code,
                       exc.read().decode("utf-8", errors="replace")[:200])
    except Exception as exc:  # noqa: BLE001
        logger.warning("discord patch error: %s", exc)


def post_discord_message(channel_id: str, content: str, token: str,
                         logger: logging.Logger) -> bool:
    """Post a NEW message to a Discord channel/thread. Best-effort, never raises.

    A new message (not an edit) so Owner's device gets a push notification.
    Returns True on success.
    """
    if not channel_id:
        logger.error("post_discord_message: no channel id; content=%r", content[:200])
        return False
    body = json.dumps({"content": content[:1900]}).encode("utf-8")
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=body,
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "HarnessMarkerWatcher/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            logger.info("posted discord message channel=%s status=%s", channel_id, resp.status)
            return 200 <= resp.status < 300
    except Exception as exc:  # noqa: BLE001
        logger.error("failed to post discord message channel=%s: %s", channel_id, exc)
        return False


def post_discord_card(channel_id: str, content: str, sha_prefix: str, token: str,
                      logger: logging.Logger) -> str:
    """Post a NEW message carrying Approve/Reject buttons for sha_prefix.

    Returns the new message id, or '' on failure. Used to re-arm a send that
    provably did not go out, so Owner's next tap retries it without a worker.
    """
    if not channel_id:
        return ""
    body = json.dumps({
        "content": content[:1900],
        "components": [{"type": 1, "components": [
            {"type": 2, "style": 3, "label": "Approve", "custom_id": f"approve:{sha_prefix}"},
            {"type": 2, "style": 4, "label": "Reject", "custom_id": f"reject:{sha_prefix}"},
        ]}],
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=body,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "HarnessMarkerWatcher/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8") or "{}")
            logger.info("posted re-armed card channel=%s sha=%s status=%s", channel_id,
                        sha_prefix, resp.status)
            return str(data.get("id", ""))
    except Exception as exc:  # noqa: BLE001
        logger.error("failed to post re-armed card channel=%s sha=%s: %s", channel_id,
                     sha_prefix, exc)
        return ""


def plain_sentence(pending: dict[str, Any], reason: str, delivery: str = "not_sent") -> str:
    """One plain sentence for the approver's thread. Raw reason goes to #errors only."""
    try:
        here = str(Path(__file__).resolve().parent / "scripts")
        if here not in sys.path:
            sys.path.insert(0, here)
        import plain_reason  # noqa: PLC0415
        return plain_reason.sentence(reason, str(pending.get("operation", "")), delivery)
    except Exception:  # noqa: BLE001
        return "I could not send this message because a final check did not pass. The detail is in #errors."


def rearm_pending(sha_prefix: str, pending: dict[str, Any], reason: str,
                  token: str, logger: logging.Logger) -> bool:
    """Put a provably-unsent send back in pending/ behind a FRESH Approve card.

    The new card becomes the approval anchor, so only a click AFTER it counts:
    the old click can never re-fire it. Same approved bytes, same gate. Returns
    True when the fresh card is posted and pending/ is rewritten.
    """
    ch = str(pending.get("discord_prompt_channel_id", ""))
    content = (f"<@{APPROVER_USER_ID}> {plain_sentence(pending, reason)} "
               "Tap Approve to try the exact same message again.")
    new_id = post_discord_card(ch, content, sha_prefix, token, logger)
    if not new_id:
        return False
    rearmed = {**pending,
               "discord_prompt_message_id": new_id,
               "discord_token_message_id": new_id,
               "discord_prompt_message_ids": list(pending.get("discord_prompt_message_ids") or []) + [new_id],
               "rearmed_at": now_iso(),
               "rearm_count": int(pending.get("rearm_count") or 0) + 1,
               "rearm_reason": reason[:500]}
    rearmed.pop("claimed_at", None)
    try:
        atomic_write_json(PENDING_DIR / f"{sha_prefix}.json", rearmed)
    except Exception as exc:  # noqa: BLE001
        logger.error("re-arm write failed sha=%s: %s", sha_prefix, exc)
        return False
    logger.warning("re-armed sha=%s behind fresh card msg=%s", sha_prefix, new_id)
    return True


def post_errors_note(token: str, content: str, logger: logging.Logger) -> None:
    """Post a loud note to #errors. Best-effort, never raises."""
    post_discord_message(ERRORS_CHANNEL_ID, content, token, logger)


def post_thread_report(pending: dict[str, Any], content: str, token: str,
                       logger: logging.Logger) -> bool:
    """Report an outcome to the originating Discord thread (the prompt channel)."""
    return post_discord_message(str(pending.get("discord_prompt_channel_id", "")),
                                content, token, logger)


def fetch_message_content(channel_id: str, message_id: str, token: str,
                          logger: logging.Logger) -> str:
    """Return current content of a Discord message (to preserve prefix/body)."""
    if not channel_id or not message_id:
        return ""
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "HarnessMarkerWatcher/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            return str(data.get("content", ""))
    except Exception as exc:  # noqa: BLE001
        logger.warning("discord fetch error: %s", exc)
        return ""


_CHANNEL_FETCH_CACHE: dict[tuple[str, str, int], tuple[float, list[dict[str, Any]]]] = {}
_CHANNEL_FETCH_BACKOFF: dict[str, float] = {}
_CHANNEL_FETCH_TTL_SEC = 8.0


def fetch_channel_messages(channel_id: str, token: str, after: str,
                           limit: int = 50) -> list[dict[str, Any]]:
    """Fetch messages in a channel/thread after a message id (oldest first)."""
    params: dict[str, str] = {"limit": str(limit)}
    if after:
        params["after"] = after
    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages?{query}",
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "HarnessMarkerWatcher/1.0",
        },
    )
    cache_key = (str(channel_id), str(after), int(limit))
    now = time.time()
    cached = _CHANNEL_FETCH_CACHE.get(cache_key)
    if cached and now - cached[0] < _CHANNEL_FETCH_TTL_SEC:
        return cached[1]

    # Honor an in-flight rate limit rather than hammering the same route. With
    # several pending records in one thread, issuing one fetch per
    # record per poll cycle can cause sustained HTTP 429 responses and
    # stall approval processing. Back off, then serve from cache.
    until = _CHANNEL_FETCH_BACKOFF.get(str(channel_id), 0.0)
    if now < until:
        if cached:
            return cached[1]
        raise RuntimeError(
            f"Discord fetch backing off for {until - now:.1f}s (rate limited)")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            retry_after = 5.0
            try:
                retry_after = float(exc.headers.get("Retry-After") or 5.0)
            except (TypeError, ValueError):
                retry_after = 5.0
            retry_after = max(1.0, min(retry_after, 60.0))
            _CHANNEL_FETCH_BACKOFF[str(channel_id)] = time.time() + retry_after
            if cached:
                return cached[1]
        raise
    if not isinstance(data, list):
        raise RuntimeError(f"Discord fetch failed: {data}")
    _CHANNEL_FETCH_CACHE[cache_key] = (time.time(), data)
    _CHANNEL_FETCH_BACKOFF.pop(str(channel_id), None)
    return data


def fetch_all_messages_after(channel_id: str, token: str, after: str,
                             max_pages: int = 10) -> list[dict[str, Any]]:
    """Every message after the anchor, oldest first, across pages.
    Reading only the first page can miss an approval far below its card
    and leave a send pending indefinitely."""
    seen: dict[str, dict[str, Any]] = {}
    cursor = after
    for _ in range(max_pages):
        page = fetch_channel_messages(channel_id, token, cursor)
        for m in page:
            seen[str(m.get("id", ""))] = m
        if len(page) < 50:
            break
        ids = [int(m["id"]) for m in page if str(m.get("id", "")).isdigit()]
        if not ids:
            break
        cursor = str(max(ids))
    return sorted(seen.values(), key=lambda m: int(m["id"]) if str(m.get("id", "")).isdigit() else 0)


def build_post_with_gate_cmd(pending: dict[str, Any], marker: dict[str, Any]) -> list[str]:
    slack = pending.get("slack") or {}
    channel = slack.get("channel", "")
    text = slack.get("text", "")
    thread_ts = slack.get("thread_ts", "")
    token_account = slack.get("token_keychain_account", "")
    allow_multi_root = bool(slack.get("allow_multi_root", False))
    gate_json = pending.get("gate_json", "")
    approval_json = pending.get("approval_json", "")
    approver_ref = ""
    ch_id = marker.get("channel_id") or pending.get("discord_prompt_channel_id", "")
    msg_id = marker.get("message_id") or pending.get("discord_prompt_message_id", "")
    if ch_id and msg_id:
        approver_ref = f"{ch_id}:{msg_id}"

    cmd = [
        sys.executable, str(POST_WITH_GATE),
        "--channel", channel,
        "--text", text,
        "--gate-json", gate_json,
        "--approval-json", approval_json,
    ]
    if token_account:
        cmd.extend(["--token-keychain-account", token_account])
    if thread_ts:
        cmd.extend(["--thread-ts", thread_ts])
    if approver_ref:
        cmd.extend(["--discord-approval-message-id", approver_ref])
        cmd.extend(["--discord-approver-user-id", pending.get("approver_user_id", "")])
    if allow_multi_root:
        cmd.append("--allow-multi-root")
    # Approved file attachments: post_with_gate.py re-hashes each file against
    # the approval JSON and uploads exactly those bytes, or blocks.
    for path in slack.get("files") or []:
        cmd.extend(["--file", str(path)])
    if pending.get("allow_override"):
        cmd.append("--allow-override")
    _append_task_args(cmd, pending, slack)
    return cmd


def _append_task_args(cmd: list[str], pending: dict[str, Any], section: dict[str, Any]) -> None:
    """Tasks Routing Gates Spec Fix 1: pass the staged draft's `task:` field."""
    task = pending.get("task") or section.get("task") or ""
    exempt = pending.get("task_exempt") or section.get("task_exempt") or ""
    if task:
        cmd.extend(["--task", str(task)])
    elif exempt:
        cmd.extend(["--task-exempt", str(exempt)])
    for key, flag in (("task_next_action", "--task-next-action"),
                      ("task_waiting_on", "--task-waiting-on"),
                      ("task_bot_tag", "--task-bot-tag")):
        val = pending.get(key) or section.get(key) or ""
        if val:
            cmd.extend([flag, str(val)])


def build_update_with_gate_cmd(pending: dict[str, Any], marker: dict[str, Any]) -> list[str]:
    slack = pending.get("slack") or {}
    channel = slack.get("channel", "")
    text = slack.get("text", "")
    thread_ts = slack.get("thread_ts", "")
    message_ts = slack.get("message_ts", "")
    token_account = slack.get("token_keychain_account", "")
    gate_json = pending.get("gate_json", "")
    approval_json = pending.get("approval_json", "")
    ch_id = marker.get("channel_id") or pending.get("discord_prompt_channel_id", "")
    msg_id = marker.get("message_id") or pending.get("discord_prompt_message_id", "")
    approver_ref = f"{ch_id}:{msg_id}" if (ch_id and msg_id) else ""

    cmd = [
        sys.executable, str(UPDATE_WITH_GATE),
        "--channel", channel,
        "--message-ts", message_ts,
        "--text", text,
        "--gate-json", gate_json,
        "--approval-json", approval_json,
    ]
    if token_account:
        cmd.extend(["--token-keychain-account", token_account])
    if thread_ts:
        cmd.extend(["--thread-ts", thread_ts])
    if approver_ref:
        cmd.extend(["--discord-approval-message-id", approver_ref])
        cmd.extend(["--discord-approver-user-id", pending.get("approver_user_id", "")])
    if pending.get("allow_override"):
        cmd.append("--allow-override")
    return cmd


def build_send_with_gate_cmd(pending: dict[str, Any], marker: dict[str, Any]) -> list[str]:
    email = pending.get("email") or {}
    ch_id = marker.get("channel_id") or pending.get("discord_prompt_channel_id", "")
    msg_id = marker.get("message_id") or pending.get("discord_prompt_message_id", "")
    approver_ref = f"{ch_id}:{msg_id}" if (ch_id and msg_id) else ""
    cmd = [
        sys.executable, str(SEND_WITH_GATE),
        "--account", email.get("account", ""),
        "--to", email.get("to", ""),
        "--subject", email.get("subject", ""),
        "--body", email.get("body", ""),
        "--new-intent", email.get("new_intent", ""),
        "--approved-draft-sha", pending.get("full_sha", ""),
    ]
    for key, flag in (
        ("cc", "--cc"),
        ("bcc", "--bcc"),
        ("topic", "--topic"),
        ("thread_id", "--thread-id"),
        ("message_id", "--message-id"),
        ("source_account", "--source-account"),
        # In-thread hard rule exception. Without this passthrough a
        # staged new-thread send to a known contact could never pass preflight.
        ("new_thread_reason", "--new-thread-reason"),
    ):
        val = email.get(key, "")
        if val:
            cmd.extend([flag, val])
    for att in email.get("attachments", []) or []:
        cmd.extend(["--attachment", att])
    if email.get("allow_duplicate_send"):
        cmd.append("--allow-duplicate-send")
    if approver_ref:
        cmd.extend(["--discord-approval-message-id", approver_ref])
        cmd.extend(["--discord-approver-user-id", pending.get("approver_user_id", "")])
    if pending.get("allow_override"):
        cmd.append("--allow-override")
    _append_task_args(cmd, pending, email)
    return cmd


def build_teams_post_cmd(pending: dict[str, Any], marker: dict[str, Any]) -> list[str]:
    """argv for send_channel_message.py (Teams). Mirrors build_post_with_gate_cmd.

    The Teams gate hashes the raw --message and refuses unless --approval-sha is
    a prefix of it, so passing the staged full_sha means the send can only ever
    carry the exact bytes Owner approved. Credential references are Keychain
    ACCOUNT NAMES only (never a value). An empty refresh account is passed
    through verbatim so the gate refuses with rc=2 instead of silently using a
    default when an explicit credential reference is required.
    """
    teams = pending.get("teams") or {}
    cmd = [
        sys.executable, str(TEAMS_SEND),
        "--team-id", teams.get("team_id", ""),
        "--channel-id", teams.get("channel_id", ""),
        "--message", teams.get("text", ""),
        "--approval-sha", pending.get("full_sha", ""),
        "--refresh-keychain-account", teams.get("refresh_keychain_account", ""),
    ]
    for key, flag in (
        ("subject", "--subject"),
        ("reply_to", "--reply-to"),
        ("tenant_id", "--tenant-id"),
        ("client_id", "--client-id"),
        ("scopes", "--scopes"),
    ):
        val = teams.get(key, "")
        if val:
            cmd.extend([flag, str(val)])
    images = [str(i) for i in (teams.get("images") or []) if str(i).strip()]
    if images:
        cmd.extend(["--images", ",".join(images)])
    elif teams.get("html"):
        cmd.append("--html")
    return cmd


def parse_teams_post_result(stdout: str) -> dict[str, Any]:
    """Extract {id, webUrl} from send_channel_message.py JSON stdout, best effort."""
    start = stdout.find("{")
    if start < 0:
        return {}
    blob = stdout[start:]
    for candidate in (blob, blob[: blob.rfind("}") + 1] if blob.rfind("}") > 0 else ""):
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            return {"id": str(data.get("id") or ""), "webUrl": str(data.get("webUrl") or "")}
    return {}


def build_whatsapp_send_cmd(pending: dict[str, Any], marker: dict[str, Any]) -> list[str]:
    """argv for wa_send_gated.py (WhatsApp). Mirrors build_teams_post_cmd.

    The gate hashes the exact --message bytes and refuses unless --approval-sha
    is a prefix, so the send can only carry the bytes Owner approved. --chat is
    the exact JID resolved at staging (never a name). Groups need the staged
    allow_group flag. Pacing, duplicate and link checks run inside the gate.
    """
    wa = pending.get("whatsapp") or {}
    cmd = [
        sys.executable, str(WA_SEND),
        "--chat", wa.get("chat_jid", ""),
        "--message", wa.get("text", ""),
        "--approval-sha", pending.get("full_sha", ""),
    ]
    if pending.get("created_at"):
        # Stale-card and already-in-chat checks run against the
        # chat as it is at tap time, relative to when the draft was staged.
        cmd.extend(["--staged-at", str(pending["created_at"])])
    if wa.get("allow_group"):
        cmd.append("--allow-group")
    if wa.get("reply_to"):
        cmd.extend(["--reply-to", str(wa["reply_to"])])
    return cmd


def parse_whatsapp_send_result(stdout: str) -> dict[str, Any]:
    """Extract {id, chat} from wa_send_gated.py JSON stdout, best effort."""
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(data, dict) and data.get("ok"):
                return {"id": str(data.get("id") or ""), "chat": str(data.get("chat") or "")}
    return {}


def parse_slack_thread_ts(stdout: str) -> str:
    """Extract canonical root thread_ts from post_with_gate.py JSON stdout.

    When a Slack reply is posted using another reply's ts as thread_ts, Slack
    re-parents it to the thread root and returns that canonical root in
    send_result.message.thread_ts. Preferring that value prevents post-send
    read-back from querying the non-root reply ts and falsely reporting NOT live.
    """
    data = parse_json_blob(stdout)
    sr = data.get("send_result") or {}
    msg = sr.get("message") or {}
    thread_ts = str(msg.get("thread_ts") or sr.get("thread_ts") or "")
    return thread_ts


def parse_slack_ts(stdout: str) -> str:
    """Extract slack ts from post_with_gate.py JSON stdout, best effort.

    post_with_gate.py prints `GATE_PASS\\n` as the first line from the inner
    require_gate_pass.py call, then the JSON result block. We scan for the
    first `{` and try to decode from there forward, falling back to a
    line-by-line attempt if needed.
    """
    candidates = []
    start = stdout.find("{")
    if start >= 0:
        candidates.append(stdout[start:])
    candidates.append(stdout)
    for blob in candidates:
        try:
            data = json.loads(blob)
        except Exception:
            # Try to find a balanced JSON object by trimming trailing content.
            try:
                last_brace = blob.rfind("}")
                if last_brace > 0:
                    data = json.loads(blob[: last_brace + 1])
                else:
                    continue
            except Exception:
                continue
        if not isinstance(data, dict):
            continue
        sr = data.get("send_result") or {}
        if sr.get("ts"):
            return str(sr["ts"])
        # duplicate_blocked: the identical approved text is already live, so its
        # ts IS the destination confirmation. root_post_blocked also carries an
        # "existing" ts, but that is a DIFFERENT message and this send never
        # went out, so it must never be read as a sent ts.
        if data.get("duplicate_blocked"):
            ex = data.get("existing") or {}
            if ex.get("ts"):
                return str(ex["ts"])
        return ""
    return ""


def parse_json_blob(stdout: str) -> dict[str, Any]:
    """Best-effort: the first JSON object in a gate script's stdout, or {}."""
    start = stdout.find("{")
    if start < 0:
        return {}
    blob = stdout[start:]
    for candidate in (blob, blob[: blob.rfind("}") + 1] if blob.rfind("}") > 0 else ""):
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict):
            return data
    return {}


def parse_update_ts(stdout: str) -> str:
    """Extract slack ts from update_with_gate.py JSON stdout, best effort."""
    start = stdout.find("{")
    blob = stdout[start:] if start >= 0 else stdout
    try:
        data = json.loads(blob)
    except Exception:
        last = blob.rfind("}")
        if last <= 0:
            return ""
        try:
            data = json.loads(blob[: last + 1])
        except Exception:
            return ""
    ur = data.get("update_result") or {}
    return str(ur.get("ts", ""))


def parse_gmail_send_result(stdout: str) -> dict[str, Any]:
    """Extract send_result from send_with_gate.py's mixed stdout."""
    start = stdout.find("{")
    if start < 0:
        return {}
    blob = stdout[start:]
    try:
        return dict((json.loads(blob).get("send_result") or {}))
    except Exception:
        last = blob.rfind("}")
        if last <= 0:
            return {}
        try:
            return dict((json.loads(blob[: last + 1]).get("send_result") or {}))
        except Exception:
            return {}


def verify_gmail_sent(pending: dict[str, Any], result: dict[str, Any],
                      logger: logging.Logger) -> tuple[bool, str]:
    """Read the returned Gmail message back and require the SENT label."""
    send_result = parse_gmail_send_result(str(result.get("stdout", "")))
    message_id = str(send_result.get("id", ""))
    if not message_id:
        return False, "send response did not contain a Gmail message id"
    account = str((pending.get("email") or {}).get("account", ""))
    config = {
        "work": str(Path.home() / ".config/your-work-gws-profile"),
        "personal": str(Path.home() / ".config/your-personal-gws-profile"),
    }.get(account, "")
    if not config:
        return False, f"unknown Gmail account {account!r}"
    env = {**os.environ, "GOOGLE_WORKSPACE_CLI_CONFIG_DIR": config}
    cmd = [
        "__HARNESS_HOME__/x_System/Scripts/gws", "gmail", "users", "messages", "get",
        "--params", json.dumps({"userId": "me", "id": message_id,
                                 "format": "minimal"}),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=30, env=env)
    except Exception as exc:  # noqa: BLE001
        return False, f"Gmail Sent readback failed: {exc}"
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or
                       f"gws exited {proc.returncode}").strip()[:300]
    try:
        raw = proc.stdout
        if raw.startswith("Using keyring"):
            raw = "\n".join(raw.splitlines()[1:])
        message = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        return False, f"could not parse Gmail readback: {exc}"
    labels = set(message.get("labelIds") or [])
    if "SENT" not in labels:
        return False, f"message {message_id} read back without SENT label"
    return True, message_id


def now_hhmm_utc() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M UTC")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _last_phase(stderr: str) -> str:
    """Last `[phase] HH:MM:SS name` marker a gate script printed, or ''."""
    last = ""
    for line in str(stderr or "").splitlines():
        if line.startswith("[phase] "):
            last = line[len("[phase] "):].strip()
    return last


def _default_gate_run(cmd: list[str], env: dict[str, str], timeout_sec: int):
    """Run the gate in its OWN process group and kill the whole group on timeout.

    If a timeout stops only the gate script, a
    gws or curl grandchild could still deliver after a destination readback
    reports an absent message, making a retry unsafe.
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=env, start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout_sec)
    except subprocess.TimeoutExpired as exc:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:  # noqa: BLE001
            proc.kill()
        try:
            out, err = proc.communicate(timeout=15)
        except Exception:  # noqa: BLE001
            out, err = exc.stdout, exc.stderr
        raise subprocess.TimeoutExpired(cmd, timeout_sec, output=out, stderr=err) from None
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


_gate_run = _default_gate_run  # tests route this through a mocked subprocess.run


def _run_gate_child(cmd: list[str], env: dict[str, str], timeout_sec: int,
                    sha_prefix: str, pending: dict[str, Any], logger: logging.Logger,
                    discord_token: str) -> dict[str, Any]:
    """Run a gate script with a deadline, keeping its partial output.

    After SLOW_SEND_NOTICE_SEC a "still sending" note goes to the thread (from a
    timer thread) so a tap is never followed by silence. On timeout the child is
    killed and its partial stdout/stderr are kept to identify the last
    completed phase and diagnose stalls.
    """
    import threading

    def _notice() -> None:
        try:
            post_thread_report(
                pending,
                f"<@{APPROVER_USER_ID}> Still sending ({destination_label(pending)}). It is "
                f"taking longer than {SLOW_SEND_NOTICE_SEC}s. Nothing is confirmed yet. I "
                "will post here when it lands, or retry and tell you if it fails.",
                discord_token, logger)
        except Exception as exc:  # noqa: BLE001
            logger.error("slow-send notice failed sha=%s: %s", sha_prefix, exc)

    timer = None
    # Batch members report through the batch's live counter and failure pings, so a per-email
    # "still sending" note would duplicate the batch progress report.
    if SLOW_SEND_NOTICE_SEC < timeout_sec and not pending.get("batch_full_sha"):
        timer = threading.Timer(SLOW_SEND_NOTICE_SEC, _notice)
        timer.daemon = True
        timer.start()
    try:
        proc = _gate_run(cmd, env, timeout_sec)
        return {"rc": proc.returncode, "stdout": proc.stdout or "", "stderr": proc.stderr or ""}
    except subprocess.TimeoutExpired as exc:
        def _txt(v: Any) -> str:
            if isinstance(v, bytes):
                return v.decode("utf-8", "replace")
            return str(v or "")
        return {"timeout": True, "rc": None, "stdout": _txt(exc.stdout), "stderr": _txt(exc.stderr)}
    finally:
        if timer is not None:
            timer.cancel()


def is_transient_failure(result: dict[str, Any]) -> bool:
    """True when a failed send is worth retrying with the same approved bytes."""
    if result.get("sequence_blocked") or result.get("presend_block"):
        return False
    blob = " ".join(str(result.get(k, "")) for k in ("error", "stdout", "stderr")).lower()
    if any(m in blob for m in NON_RETRYABLE_MARKERS):
        return False
    if result.get("timeout"):
        return True
    if result.get("rc") == 9:  # EXIT_NETWORK in post_with_gate
        return True
    return any(m in blob for m in TRANSIENT_FAILURE_MARKERS)


def execute_send(sha_prefix: str, marker: dict[str, Any], pending: dict[str, Any],
                 logger: logging.Logger, discord_token: str,
                 timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC) -> dict[str, Any]:
    """Invoke the appropriate outbound gate script. Returns result record.

    A timeout returns {"ok": False, "timeout": True, ...}. subprocess.run kills
    the gate child at the deadline, so nothing can post after this returns; the
    caller then reads the destination to decide SENT / NOT SENT / UNVERIFIED.
    It is never left silently in inflight/.
    """
    # P0 ordering guard: a record split into N parts must
    # land in order. Staging all N at once can make approval cards appear out of
    # sequence and allow independent approvals to deliver parts out of order.
    # When a pending record carries a "sequence" block we refuse
    # to execute part N until part N-1 has a completed/ record. Ordering is then
    # structural and cannot depend on which button gets clicked first.
    seq = pending.get("sequence") or {}
    prev_sha = str(seq.get("prev_sha_prefix") or "")
    if prev_sha and not (COMPLETED_DIR / f"{prev_sha}.json").exists():
        logger.warning(
            "sequence guard blocked sha=%s (part %s/%s of %s): previous part %s not completed",
            sha_prefix, seq.get("index"), seq.get("total"), seq.get("id"), prev_sha,
        )
        return {
            "ok": False,
            "sequence_blocked": True,
            "error": (
                f"Out of order. This is part {seq.get('index')} of "
                f"{seq.get('total')}; part {int(seq.get('index') or 0) - 1} "
                f"(sha {prev_sha}) has not sent yet. Approve the previous part "
                f"first, then approve this one again."
            ),
        }

    op = pending.get("operation", "")
    if op == "slack_post":
        cmd = build_post_with_gate_cmd(pending, marker)
    elif op == "slack_update":
        cmd = build_update_with_gate_cmd(pending, marker)
    elif op == "gmail_send":
        cmd = build_send_with_gate_cmd(pending, marker)
    elif op == "teams_post":
        cmd = build_teams_post_cmd(pending, marker)
    elif op == "whatsapp_send":
        return {"ok": False, "rc": 2, "error": "WhatsApp is read-only. No approved sender is installed."}
    else:
        return {"ok": False, "error": f"unknown operation: {op}"}

    logger.info("executing sha=%s op=%s%.0s", sha_prefix, op,
                " ".join(c if c else '""' for c in cmd)[:600])
    safe_env = {**os.environ}
    safe_env["THE_SYSTEM_DISCORD_APPROVED"] = "1"
    # Preserve the staging job's identity, so a job
    # note satisfies the send gate only for that job's own approved send.
    safe_env.pop("JOB_NAME", None)
    safe_env.pop("HARNESS_JOB", None)
    if pending.get("task_job"):
        safe_env["HARNESS_JOB"] = str(pending["task_job"])
    if op == "teams_post":
        # Graph token-endpoint retries (30s each) could otherwise approach the
        # backstop deadline; the POST itself is never retried by graph_auth.
        safe_env.setdefault("MS_GRAPH_RETRIES", "2")
    started = time.time()
    proc = _run_gate_child(cmd, safe_env, timeout_sec, sha_prefix, pending, logger, discord_token)
    if proc.get("timeout"):
        last = _last_phase(proc.get("stderr", ""))
        logger.error("send timed out after %ss for sha=%s last_phase=%s stderr_tail=%r",
                     timeout_sec, sha_prefix, last, proc.get("stderr", "")[-600:])
        return {"ok": False, "timeout": True,
                "stdout": proc.get("stdout", ""), "stderr": proc.get("stderr", ""),
                "last_phase": last,
                "error": (f"the send did not finish within {timeout_sec}s and was stopped"
                          + (f" (stalled at step: {last})" if last else ""))}
    proc = subprocess.CompletedProcess(cmd, proc["rc"], proc["stdout"], proc["stderr"])
    elapsed = time.time() - started
    logger.info("sha=%s rc=%s elapsed=%.1fs%.0s%.0s", sha_prefix, proc.returncode,
                elapsed, proc.stdout.strip()[:600], proc.stderr.strip()[:600])
    if proc.returncode != 0:
        return {
            "ok": False,
            "rc": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "elapsed_sec": round(elapsed, 1),
        }
    slack_ts = ""
    slack_thread_ts = ""
    if op == "slack_post":
        if parse_json_blob(proc.stdout).get("root_post_blocked"):
            # rc=0 but NOTHING was sent: a different recent root post exists in
            # the single-root window. Never report this as sent.
            return {
                "ok": False,
                "rc": 0,
                "presend_block": True,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
                "error": ("blocked at send time: another root post went to this channel "
                          "in the last 5 minutes (single-root guard). Nothing was sent."),
            }
        slack_ts = parse_slack_ts(proc.stdout)
        slack_thread_ts = parse_slack_thread_ts(proc.stdout)
    elif op == "slack_update":
        slack_ts = parse_update_ts(proc.stdout) or (pending.get("slack") or {}).get("message_ts", "")
    outcome = {
        "ok": True,
        "rc": 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "slack_ts": slack_ts,
    }
    if slack_thread_ts:
        outcome["slack_thread_ts"] = slack_thread_ts
    if op == "gmail_send":
        verified, detail = verify_gmail_sent(pending, outcome, logger)
        outcome["gmail_sent_verified"] = verified
        outcome["gmail_verification_detail"] = detail
        # The card's Gmail copy (mirror_card_draft.py) is deleted once the card
        # sends, so no stale draft is left that could go out a second time.
        mirror_id = pending.get("gmail_mirror_draft_id", "")
        if not mirror_id:
            # Codex audit #1: the mirror runs detached and may finish after the claim
            # moved pending/ to inflight/, so it also writes a sidecar.
            try:
                mirror_id = str(load_json(MIRRORS_DIR / f"{sha_prefix}.json").get("draft_id", ""))
            except Exception:  # noqa: BLE001
                mirror_id = ""
        if mirror_id:
            try:
                dr = subprocess.run(
                    [sys.executable, str(SEND_WITH_GATE.parent / "delete_draft.py"),
                     "--account", (pending.get("email") or {}).get("account", "work"), "--id", mirror_id],
                    capture_output=True, text=True, timeout=120)
                outcome["gmail_mirror_deleted"] = dr.returncode == 0
                logger.info("sha=%s mirror draft %s delete rc=%s", sha_prefix, mirror_id, dr.returncode)
                if dr.returncode != 0:
                    raise RuntimeError((dr.stderr or dr.stdout or "")[-300:])
            except Exception as exc:
                # Always report a leftover copy because it could be sent twice by hand.
                # Do not ask the owner to clean up. delete_draft.py already
                # retried, mirror_reconcile.py deletes sent leftovers every 5 minutes, and
                # it tells them in the thread only if a copy is still there after 30 minutes.
                logger.error("sha=%s mirror draft delete failed: %s", sha_prefix, exc)
                outcome["gmail_mirror_deleted"] = False
                note = (f"The email went out, but its Gmail draft copy (draft {mirror_id}) "
                        f"could not be deleted yet: {str(exc)[-200:]}. The 5-minute draft "
                        "sweep retries it. Nothing for Owner.")
                try:
                    post_errors_note(discord_token, f"sha={sha_prefix} " + note, logger)
                except Exception:  # noqa: BLE001
                    pass
    elif op == "teams_post":
        teams_result = parse_teams_post_result(proc.stdout)
        outcome["teams_message_id"] = teams_result.get("id", "")
        outcome["teams_web_url"] = teams_result.get("webUrl", "")
    elif op == "whatsapp_send":
        outcome["whatsapp_message_id"] = parse_whatsapp_send_result(proc.stdout).get("id", "")
    return outcome


def spawn_whatsapp_verifier(pending: dict[str, Any], result: dict[str, Any],
                            logger: logging.Logger) -> None:
    """Post-send WhatsApp check: read the chat back (local store) and report to
    the originating Discord thread, success OR error. Sends nothing to WhatsApp."""
    if pending.get("operation", "") != "whatsapp_send":
        return
    wa = pending.get("whatsapp") or {}
    discord_channel = pending.get("discord_prompt_channel_id", "")
    if not discord_channel:
        logger.warning("no discord_prompt_channel_id in pending; cannot report-back verify")
        return
    label = f"WhatsApp message to {wa.get('chat_name') or wa.get('chat_jid', '')}"
    cmd = [sys.executable, str(VERIFY_WA), "--discord-channel-id", discord_channel,
           "--label", label, "--chat", wa.get("chat_jid", "")]
    if not result.get("ok"):
        reason = (result.get("error") or result.get("stderr")
                  or result.get("stdout") or "unknown error")
        cmd += ["--send-failed", "--fail-reason", str(reason)[:1500], "--wait-sec", "0"]
    else:
        cmd += ["--wait-sec", "5"]
        if result.get("whatsapp_message_id"):
            cmd += ["--expect-id", result["whatsapp_message_id"]]
        if wa.get("text"):
            cmd += ["--expect-text", wa["text"]]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, env={**os.environ})
        logger.info("spawned whatsapp verifier ok=%s discord=%s", result.get("ok"), discord_channel)
    except Exception as exc:  # noqa: BLE001
        logger.error("failed to spawn whatsapp verifier: %s", exc)


def spawn_teams_verifier(pending: dict[str, Any], result: dict[str, Any],
                         logger: logging.Logger) -> None:
    """Fire the post-send Teams verifier as a detached background process.

    Same mandate as spawn_slack_verifier: every approved Teams send must be
    confirmed live by READING Teams back (read_channel.py) and reported to the
    originating Discord thread, success OR error. Reads Teams, reports to
    Discord only. Sends no new outbound Teams message. The refresh token is
    referenced by Keychain account name only.
    """
    if pending.get("operation", "") != "teams_post":
        return
    teams = pending.get("teams") or {}
    discord_channel = pending.get("discord_prompt_channel_id", "")
    if not discord_channel:
        logger.warning("no discord_prompt_channel_id in pending; cannot report-back verify")
        return
    team_id = teams.get("team_id", "")
    channel_id = teams.get("channel_id", "")
    label = f"Teams channel {channel_id}" if channel_id else "Teams send"

    cmd = [sys.executable, str(VERIFY_TEAMS),
           "--discord-channel-id", discord_channel,
           "--label", label]
    if team_id and channel_id:
        cmd += ["--team-id", team_id, "--channel-id", channel_id]

    if not result.get("ok"):
        reason = (result.get("error") or result.get("stderr")
                  or result.get("stdout") or "unknown error")
        cmd += ["--send-failed", "--fail-reason", str(reason)[:1500], "--wait-sec", "0"]
    else:
        cmd += ["--wait-sec", "30"]
        account = teams.get("refresh_keychain_account", "")
        if account:
            cmd += ["--refresh-keychain-account", account]
        for key, flag in (("tenant_id", "--tenant-id"), ("client_id", "--client-id"),
                          ("scopes", "--scopes"), ("reply_to", "--reply-to")):
            if teams.get(key):
                cmd += [flag, str(teams[key])]
        msg_id = result.get("teams_message_id", "")
        if msg_id:
            cmd += ["--expect-id", msg_id]
        text = teams.get("text", "")
        if text:
            cmd += ["--expect-text", text]

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={**os.environ},
        )
        logger.info("spawned teams verifier ok=%s channel=%s discord=%s",
                    result.get("ok"), channel_id, discord_channel)
    except Exception as exc:  # noqa: BLE001
        logger.error("failed to spawn teams verifier: %s", exc)


def spawn_slack_verifier(pending: dict[str, Any], result: dict[str, Any],
                         logger: logging.Logger) -> None:
    """Fire the post-send Slack verifier as a detached background process.

    Every approved Slack send must be confirmed live in
    Slack and reported back to the originating Discord thread, success OR error.
    The verifier itself sleeps ~60s before reading Slack, so we spawn it
    detached rather than block the daemon's poll loop.

    Reads Slack, reports to Discord only. Sends no new outbound Slack message.
    """
    op = pending.get("operation", "")
    if op not in ("slack_post", "slack_update"):
        return
    slack = pending.get("slack") or {}
    discord_channel = pending.get("discord_prompt_channel_id", "")
    if not discord_channel:
        logger.warning("no discord_prompt_channel_id in pending; cannot report-back verify")
        return
    channel = slack.get("channel", "")
    thread_ts = result.get("slack_thread_ts") or slack.get("thread_ts", "")
    token_account = slack.get("token_keychain_account", "") or "slack-user-token"
    label = f"Slack {channel}" if channel else "Slack send"

    cmd = [sys.executable, str(VERIFY_SLACK),
           "--discord-channel-id", discord_channel,
           "--label", label]

    if not result.get("ok"):
        # Send failed (or never ran). Guarantee a Discord error report, no wait.
        reason = (result.get("error") or result.get("stderr")
                  or result.get("stdout") or "unknown error")
        cmd += ["--send-failed", "--fail-reason", str(reason)[:1500], "--wait-sec", "0"]
        if channel:
            cmd += ["--channel", channel]
    else:
        # Send claimed success: read back after 60s and confirm live.
        cmd += ["--channel", channel,
                "--token-keychain-account", token_account,
                "--wait-sec", "60"]
        if thread_ts:
            cmd += ["--thread-ts", thread_ts]
        slack_ts = result.get("slack_ts", "")
        if slack_ts:
            cmd += ["--expect-ts", slack_ts]
        text = slack.get("text", "")
        if text:
            cmd += ["--expect-text", text]

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env={**os.environ},
        )
        logger.info("spawned slack verifier ok=%s channel=%s discord=%s",
                    result.get("ok"), channel, discord_channel)
    except Exception as exc:  # noqa: BLE001
        logger.error("failed to spawn slack verifier: %s", exc)


def _edit_target(pending: dict[str, Any], marker: dict[str, Any]) -> tuple[str, str]:
    """Return (channel_id, message_id) of the prompt message to annotate.

    Prefer the draft packet message (discord_draft_message_id) so the [SENT] /
    [SEND FAILED] annotation lands on the human-readable draft, not the bare
    `send sha:` token message. Falls back to discord_prompt_message_id (the
    anchor) and finally the marker, so pre-redesign pending files still work.
    """
    ch_id = (pending.get("discord_prompt_channel_id", "")
             or marker.get("channel_id", ""))
    msg_id = (pending.get("discord_draft_message_id", "")
              or pending.get("discord_prompt_message_id", "")
              or marker.get("message_id", ""))
    return ch_id, msg_id


class _BatchMemberReport(Exception):
    """Control flow only: a batch member reports through note_batch_result."""


def finalize(sha_prefix: str, pending: dict[str, Any], marker: dict[str, Any],
             result: dict[str, Any], inflight_path: Path | None,
             logger: logging.Logger, discord_token: str,
             thread_note: str = "") -> None:
    """Record the outcome of an executed send and report it. Never re-runs the gate.

    ok=True (callers pass this ONLY with destination confirmation): write
    completed/, append [SENT], spawn the async verifier which reports
    "Verified live" to the thread.
    ok=False: write failed/, append [NOT SENT], post "NOT sent: <reason>" to the
    originating thread (or thread_note if given) AND to #errors.
    """
    ch_id, msg_id = _edit_target(pending, marker)
    stamp = now_hhmm_utc()
    current = fetch_message_content(ch_id, msg_id, discord_token, logger)
    base = current.strip() or f"[STAGED {stamp}] (content unavailable)"

    if result.get("ok"):
        slack_ts = result.get("slack_ts", "")
        recovered = result.get("recovered", False)
        tail = ", slack ts " + slack_ts if slack_ts else ""
        if result.get("teams_message_id"):
            tail += ", Teams id " + str(result.get("teams_message_id"))
        tail += " (confirmed by destination readback)" if recovered else ""
        if pending.get("operation") == "gmail_send":
            if result.get("gmail_sent_verified"):
                suffix = f"\n[SENT VERIFIED {stamp}, Gmail id {result.get('gmail_verification_detail', '')}]"
                # Editing only the Gmail approval card can leave the thread without
                # a visible follow-up to an earlier progress notification.
                # Send a separate confirmation for consistency. Slack and
                # Teams get a new "Verified live" message from their verifiers;
                # Gmail now gets the same as a NEW thread message.
                try:
                    if pending.get("batch_full_sha"):
                        raise _BatchMemberReport()  # one rolling batch message instead
                    em = pending.get("email") or {}
                    acct = "owner%40personal.example" if em.get("account") == "personal" else "owner%40company.example"
                    gid = str(result.get("gmail_verification_detail", "")).strip()
                    link = (f"https://mail.google.com/mail/?authuser={acct}#all/{gid}"
                            if re.fullmatch(r"[0-9a-f]{8,24}", gid) else "")
                    when = (datetime.now(_ET).strftime("%-I:%M %p ET")
                            if "_ET" in globals() else stamp)
                    subj = str(em.get("subject", ""))[:120]
                    msg = (f"Sent and verified in Sent mail ({destination_label(pending)}), "
                           f"{when}: \"{subj}\"" + (f" [open it](<{link}>)" if link else ""))
                    post_thread_report(pending, msg, discord_token, logger)
                except _BatchMemberReport:
                    pass
                except Exception as exc:  # noqa: BLE001
                    logger.error("gmail success report failed sha=%s: %s", sha_prefix, exc)
            else:
                suffix = (f"\n[SEND UNVERIFIED {stamp}: "
                          f"{str(result.get('gmail_verification_detail', 'readback failed'))[:200]}]")
                post_errors_note(
                    discord_token,
                    f":rotating_light: Gmail send sha=`{sha_prefix}` returned success "
                    f"but Sent-mail readback did not verify. Do not resend automatically. "
                    f"Detail: {str(result.get('gmail_verification_detail', 'unknown'))[:900]}",
                    logger,
                )
        else:
            suffix = f"\n[SENT {stamp}{tail}]"
        paced = _paced_batch(pending.get("batch_full_sha"))
        if paced:
            pass  # reported below, once the completed record exists
        elif pending.get("batch_full_sha"):
            # A batch card is one message for many sends: a stamp per member would
            # overflow it. The rolling batch message carries the count instead.
            note_batch_result(sha_prefix, pending, True, "", discord_token, logger)
        else:
            edit_discord_message(ch_id, msg_id, base + suffix, discord_token, logger)
        atomic_write_json(COMPLETED_DIR / f"{sha_prefix}.json", {
            "sha_prefix": sha_prefix,
            "operation": pending.get("operation", ""),
            "completed_at": now_iso(),
            "marker": marker,
            "pending": pending,
            "result": result,
        })
        logger.info("completed sha=%s", sha_prefix)
        if paced and batch_release is not None:
            try:
                batch_release.on_result(sys.modules[__name__], sha_prefix, pending, True, "",
                                        discord_token, logger)
            except Exception as exc:  # noqa: BLE001
                logger.error("paced batch success report failed sha=%s: %s", sha_prefix, exc)
        files = (pending.get("slack") or {}).get("files") or []
        if (pending.get("operation") == "slack_post" and files
                and '"files_shared"' not in str(result.get("stdout", ""))):
            # Text is live but the attachment upload did not confirm. Never a
            # quiet "sent": the file is the point of these messages.
            names = ", ".join(Path(str(f)).name for f in files)
            msg = (f"<@{APPROVER_USER_ID}> The text went out ({destination_label(pending)}), "
                   f"but I could not confirm the attachment ({names}) was shared. "
                   "Check the thread; a worker must post the file separately.")
            post_thread_report(pending, msg, discord_token, logger)
            post_errors_note(discord_token, f":rotating_light: sha=`{sha_prefix}` {msg}", logger)
            logger.error("sha=%s sent WITHOUT confirmed attachment", sha_prefix)
    else:
        # NOT SENT. Never marked sent. Reported as a NEW message to the
        # originating thread (push notification) AND to #errors, plus the
        # prompt annotation. The async verifier is not spawned for failures:
        # this report is the report-back, so the thread never gets two.
        reason = failure_reason(result)
        delivery = result.get("delivery", "not_sent")
        label = "NOT CONFIRMED SENT" if delivery == "unknown" else "NOT SENT"
        suffix = f"\n[{label} {stamp}: {reason[:200]}]"
        paced = _paced_batch(pending.get("batch_full_sha"))
        if paced:
            pass  # reported below, once the failed record exists
        elif pending.get("batch_full_sha"):
            note_batch_result(sha_prefix, pending, False, reason, discord_token, logger)
        else:
            edit_discord_message(ch_id, msg_id, base + suffix, discord_token, logger)
        atomic_write_json(FAILED_DIR / f"{sha_prefix}.json", {
            "sha_prefix": sha_prefix,
            "operation": pending.get("operation", ""),
            "failed_at": now_iso(),
            "delivery": delivery,
            "reason": reason,
            "marker": marker,
            "pending": pending,
            "result": result,
        })
        logger.error("failed sha=%s delivery=%s reason=%s", sha_prefix, delivery, reason[:300])
        if paced:
            # A paced release reports its own failures: one ping per email that is
            # lost for good, one retry pass at the end, never a second card to tap.
            try:
                if batch_release is None:
                    raise RuntimeError("batch_release module not loaded")
                batch_release.on_result(sys.modules[__name__], sha_prefix, pending, False, reason,
                                        discord_token, logger)
            except Exception as exc:  # noqa: BLE001
                logger.error("paced batch failure report failed sha=%s: %s", sha_prefix, exc)
                post_errors_note(discord_token, f":rotating_light: paced batch member `{sha_prefix}` "
                                 f"{label}: {reason[:600]} (and its batch report failed: {exc})", logger)
            if inflight_path is not None:
                try:
                    inflight_path.unlink()
                except Exception:
                    pass
            return
        dest = destination_label(pending)
        ping = f"<@{APPROVER_USER_ID}> "
        rearmed = False
        if (delivery == "not_sent" and not thread_note and is_transient_failure(result)
                and int(pending.get("rearm_count") or 0) < 3
                and (pending.get("operation") not in ("gmail_send", "teams_post", "whatsapp_send")
                     or is_presend_failure(pending, result))):
            # Same approved bytes behind a fresh button: one tap retries it.
            rearmed = rearm_pending(sha_prefix, pending, reason, discord_token, logger)
            thread_ok = rearmed
        if not rearmed:
            if thread_note:
                thread_msg = ping + thread_note
            elif delivery == "unknown":
                thread_msg = ping + plain_sentence(pending, reason, "unknown")
            else:
                thread_msg = ping + plain_sentence(pending, reason)
            thread_ok = post_thread_report(pending, thread_msg, discord_token, logger)
        post_errors_note(
            discord_token,
            f":rotating_light: Approved send sha=`{sha_prefix}` {label} ({dest}). "
            f"Reason: {reason[:700]}\nThread report "
            f"{'posted' if thread_ok else 'FAILED to post'} to <#{pending.get('discord_prompt_channel_id', '')}>. "
            + ("Re-armed with a fresh Approve button in the thread." if rearmed
               else "Not re-armed; the watchdog re-flags it every 6 hours until resolved."),
            logger,
        )

    if inflight_path is not None:
        try:
            inflight_path.unlink()
        except Exception:
            pass

    # Post-send verification + Discord report-back (Slack and Teams) for SENT
    # outcomes: the verifier reads the destination back and posts "Verified
    # live" or "NOT live" to the thread. Each spawner no-ops for other ops.
    if result.get("ok"):
        spawn_slack_verifier(pending, result, logger)
        spawn_teams_verifier(pending, result, logger)
        spawn_whatsapp_verifier(pending, result, logger)


def _first_blocking_finding(stderr: str) -> str:
    """'<id>: <msg>' of the first severity=block finding in a QA gate refusal."""
    i = stderr.find("[")
    if i < 0:
        return ""
    try:
        findings = json.loads(stderr[i:stderr.rfind("]") + 1])
    except Exception:  # noqa: BLE001
        return ""
    for f in findings if isinstance(findings, list) else []:
        if isinstance(f, dict) and f.get("severity") == "block" and f.get("msg"):
            return f"{f.get('id', 'check')}: {f['msg']}"
    return ""


def failure_reason(result: dict[str, Any]) -> str:
    """One human-readable reason line for a failed or unconfirmed send."""
    # A QA gate refusal prints a JSON list of findings; its last line is "]",
    # which provides no useful explanation to the approver.
    # Name the first blocking finding instead.
    blocked = _first_blocking_finding(str(result.get("stderr", "")))
    err = str(result.get("error") or "").strip()
    if blocked and (not err or not re.search(r"[A-Za-z]{3}", err)):
        return blocked[:600]
    if err:
        return err[:600]
    blob = parse_json_blob(str(result.get("stdout", "")))
    if blob.get("detail"):
        reason = str(blob.get("reason", "")).strip()
        return (f"{blob['detail']}" + (f" [{reason}]" if reason else "")).strip()[:600]
    stderr = str(result.get("stderr", "")).strip()
    if stderr:
        return stderr.splitlines()[-1][:600]
    stdout = str(result.get("stdout", "")).strip()
    if stdout:
        return stdout[:600]
    rc = result.get("rc")
    return f"the send script exited {rc} with no detail" if rc is not None else "unknown error"


def destination_label(pending: dict[str, Any]) -> str:
    op = pending.get("operation", "")
    if op in ("slack_post", "slack_update"):
        ch = (pending.get("slack") or {}).get("channel", "")
        return f"Slack {ch}".strip()
    if op == "gmail_send":
        to = (pending.get("email") or {}).get("to", "")
        return f"Gmail to {to}".strip()
    if op == "teams_post":
        return "Teams channel"
    if op == "whatsapp_send":
        wa = pending.get("whatsapp") or {}
        return f"WhatsApp to {wa.get('chat_name') or wa.get('chat_jid', '')}".strip()
    return op or "destination"


# Exit codes post_with_gate.py only ever raises BEFORE chat.postMessage
# (link-risk 2, length 3, consistency gate 4, approval 5, config 7). Mirrors
# post_with_gate.PRESEND_EXIT_CODES; 8 (Slack API) and 9 (network) are NOT here
# because they can happen after the post. Argparse errors also exit 2.
SLACK_POST_PRESEND_RCS = frozenset({2, 3, 4, 5, 7, 10})
TEAMS_REFUSED_RC = 2


def is_presend_failure(pending: dict[str, Any], result: dict[str, Any]) -> bool:
    """True only when the failure provably happened before anything was sent.

    Anything ambiguous (timeout, network error, crash, Slack API error that can
    follow a successful post) returns False so the destination is read first.
    """
    if result.get("timeout") or result.get("stuck_recovery"):
        return False
    if result.get("presend_block"):
        return True
    rc = result.get("rc")
    if rc is None:
        # No gate ran (unknown operation, unreadable pending, state dirs).
        return True
    op = pending.get("operation", "")
    out = f"{result.get('stdout', '')}\n{result.get('stderr', '')}"
    if op == "slack_post":
        if rc in SLACK_POST_PRESEND_RCS:
            return True
        # A rate limit on the
        # pre-send duplicate check can return rc=8 before any delivery attempt.
        # The gate prints phase markers; if it never reached chat_postMessage,
        # nothing was posted, so the claim can retry it safely.
        phases = re.findall(r"\[phase\] \S+ (\S+)", out)
        return bool(phases) and "chat_postMessage" not in phases and not any(
            p.startswith("posted") or p == "share_files" for p in phases)
    if op == "slack_update":
        return False  # cheap and exact to read back the message itself
    if op == "gmail_send":
        if rc == 0:
            return False  # e.g. duplicate_blocked: let Sent mail decide
        if "DELIVERY UNKNOWN" in out or "Traceback" in out:
            return False
        # The gate's own "Nothing sent" / "Outbound blocked" is proof,
        # even when the reason mentions a timeout (e.g. the prior-history read).
        if "nothing sent" in out.lower() or "outbound blocked" in out.lower():
            return True
        return "timed out" not in out.lower()
    if op == "teams_post":
        return rc == TEAMS_REFUSED_RC
    if op == "whatsapp_send":
        return rc == 2  # wa_send_gated.py refuses with 2 before anything is sent
    return False


# ---------------------------------------------------------------------------
# Destination verification (read-only). Returns (verdict, info):
#   True  -> the message is at the destination (info may carry slack_ts / id)
#   False -> the destination was read successfully and the message is absent
#   None  -> could not tell (read failed, unsupported operation)
# Never sends anything.
# ---------------------------------------------------------------------------

_PWG_MODULE: Any = None


def _load_slack_gate_module():
    """Import the Slack gate module for its bounded HTTP + integrity normalizer."""
    global _PWG_MODULE
    if _PWG_MODULE is None:
        spec = importlib.util.spec_from_file_location("slack_gate_for_verify", str(POST_WITH_GATE))
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        _PWG_MODULE = mod
    return _PWG_MODULE


def slack_text_matches(pwg: Any, intended: str, stored: str) -> bool:
    """Compare approved text to Slack-stored text across Slack's store transforms.

    The gate pre-encodes &, < and > and Slack auto-links URLs and folds emoji,
    so compare every plausible form after the gate's own cosmetic normalizer.
    Deliberately lenient toward "present": a false "present" only withholds a
    NOT SENT report; a false "absent" could prompt a duplicate.
    """
    encoded = re.sub(r"&(?!amp;|lt;|gt;)", "&amp;", intended)
    try:
        encoded = pwg.neutralize_bare_angles(encoded)
    except Exception:  # noqa: BLE001
        pass
    intended_forms = {intended, encoded, html.unescape(encoded)}
    stored_forms = {stored, html.unescape(stored)}

    def norm(t: str) -> str:
        try:
            t = pwg.normalize_for_integrity(t)
        except Exception:  # noqa: BLE001
            pass
        return " ".join(html.unescape(t).split())

    return any(norm(a) == norm(b) for a in intended_forms for b in stored_forms)


def verify_slack_destination(pending: dict[str, Any], since_epoch: float,
                             logger: logging.Logger) -> tuple[bool | None, dict[str, Any]]:
    slack = pending.get("slack") or {}
    channel = str(slack.get("channel", ""))
    text = str(slack.get("text", ""))
    thread_ts = str(slack.get("thread_ts", ""))
    message_ts = str(slack.get("message_ts", ""))
    account = str(slack.get("token_keychain_account", "") or "slack-user-token")
    op = pending.get("operation", "")
    if not channel:
        return None, {"detail": "no Slack channel in the staged send"}
    try:
        pwg = _load_slack_gate_module()
        token = pwg.load_token_from_keychain(account)
    except BaseException as exc:  # noqa: BLE001  (BlockedSend / SystemExit)
        return None, {"detail": f"could not load the Slack token '{account}': {exc}"}

    try:
        # Resolve canonical root thread_ts when a reply ts was stored as thread_ts.
        if thread_ts:
            probe = pwg.slack_http(token, "conversations.replies", {
                "channel": channel, "ts": thread_ts, "limit": 1})
            if probe.get("ok"):
                probe_msgs = probe.get("messages") or []
                if probe_msgs:
                    root_ts = str(probe_msgs[0].get("thread_ts") or "")
                    if root_ts:
                        thread_ts = root_ts

        if op == "slack_update":
            if thread_ts:
                data = pwg.slack_http(token, "conversations.replies", {
                    "channel": channel, "ts": thread_ts, "latest": message_ts,
                    "oldest": message_ts, "inclusive": "true", "limit": 50})
            else:
                data = pwg.slack_http(token, "conversations.history", {
                    "channel": channel, "latest": message_ts, "oldest": message_ts,
                    "inclusive": True, "limit": 1})
            if not data.get("ok"):
                return None, {"detail": f"Slack read failed: {data.get('error')}"}
            msg = next((m for m in data.get("messages") or []
                        if str(m.get("ts", "")) == message_ts), None)
            if msg is None:
                return False, {"detail": "the message to update was not found"}
            if slack_text_matches(pwg, text, str(msg.get("text", ""))):
                return True, {"slack_ts": message_ts}
            return False, {"detail": "the live message does not carry the approved text"}

        # slack_post: scan everything posted since the send could first have run.
        oldest = f"{max(0.0, since_epoch - 120):.6f}"
        cursor = ""
        scanned = 0
        for _page in range(10):
            params: dict[str, Any] = {"channel": channel, "oldest": oldest, "limit": 200}
            if cursor:
                params["cursor"] = cursor
            if thread_ts:
                params["ts"] = thread_ts
                data = pwg.slack_http(token, "conversations.replies", params)
            else:
                data = pwg.slack_http(token, "conversations.history", params)
            if not data.get("ok"):
                return None, {"detail": f"Slack read failed: {data.get('error')}"}
            for m in data.get("messages") or []:
                scanned += 1
                if thread_ts and str(m.get("ts", "")) == thread_ts:
                    continue  # the parent is never our reply
                if slack_text_matches(pwg, text, str(m.get("text", ""))):
                    return True, {"slack_ts": str(m.get("ts", "")), "scanned": scanned}
            cursor = str((data.get("response_metadata") or {}).get("next_cursor", "") or "")
            if not cursor:
                return False, {"scanned": scanned, "oldest": oldest,
                               "detail": f"no matching message in {channel} since the approval"}
        return None, {"detail": "too many messages to scan to be sure", "scanned": scanned}
    except BaseException as exc:  # noqa: BLE001  (SlackNetworkError / BlockedSend)
        return None, {"detail": f"Slack read failed: {exc}"}


def verify_gmail_destination(pending: dict[str, Any], since_epoch: float,
                             logger: logging.Logger) -> tuple[bool | None, dict[str, Any]]:
    email = pending.get("email") or {}
    account = str(email.get("account", ""))
    config = {
        "work": str(Path.home() / ".config/your-work-gws-profile"),
        "personal": str(Path.home() / ".config/your-personal-gws-profile"),
    }.get(account, "")
    to = str(email.get("to", "")).split(",")[0].strip()
    subject = re.sub(r'["\\]', " ", str(email.get("subject", ""))).strip()
    if not (config and to):
        return None, {"detail": f"cannot search Sent mail (account={account!r}, to={to!r})"}
    query = f"in:sent to:{to} after:{int(since_epoch) - 120}"
    if subject:
        query += f' subject:"{subject}"'
    cmd = ["__HARNESS_HOME__/x_System/Scripts/gws", "gmail", "users", "messages", "list",
           "--params", json.dumps({"userId": "me", "q": query, "maxResults": 10})]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60,
                              env={**os.environ, "GOOGLE_WORKSPACE_CLI_CONFIG_DIR": config})
    except Exception as exc:  # noqa: BLE001
        return None, {"detail": f"Sent mail search failed: {exc}"}
    if proc.returncode != 0:
        return None, {"detail": (proc.stderr or proc.stdout or "gws failed").strip()[:300]}
    raw = proc.stdout
    if raw.startswith("Using keyring"):
        raw = "\n".join(raw.splitlines()[1:])
    try:
        data = json.loads(raw) if raw.strip() else {}
    except Exception as exc:  # noqa: BLE001
        return None, {"detail": f"could not parse Sent mail search: {exc}"}
    msgs = data.get("messages") or []
    if msgs:
        return True, {"gmail_id": str(msgs[0].get("id", "")), "query": query}
    return False, {"query": query, "detail": "no matching message in Sent mail"}


def verify_destination(pending: dict[str, Any], since_epoch: float,
                       logger: logging.Logger) -> tuple[bool | None, dict[str, Any]]:
    """Read the destination and decide whether the approved message is there."""
    op = pending.get("operation", "")
    try:
        if op in ("slack_post", "slack_update"):
            verdict, info = verify_slack_destination(pending, since_epoch, logger)
        elif op == "gmail_send":
            verdict, info = verify_gmail_destination(pending, since_epoch, logger)
        else:
            verdict, info = None, {"detail": f"no destination readback for {op or 'this operation'}"}
    except Exception as exc:  # noqa: BLE001
        verdict, info = None, {"detail": f"destination check crashed: {exc}"}
    logger.info("destination check sha=%s op=%s verdict=%s info=%s",
                pending.get("sha_prefix", ""), op, verdict, json.dumps(info)[:300])
    return verdict, info


def _parse_iso_epoch(value: Any) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except Exception:  # noqa: BLE001
        return None


def send_window_start(pending: dict[str, Any], fallback: float) -> float:
    """Earliest moment the send could have gone out: staging time, else claim."""
    for key in ("created_at", "claimed_at"):
        ts = _parse_iso_epoch(pending.get(key))
        if ts:
            return ts
    return fallback


def resolve_unconfirmed(sha_prefix: str, pending: dict[str, Any], marker: dict[str, Any],
                        result: dict[str, Any], inflight_path: Path,
                        logger: logging.Logger, discord_token: str,
                        now: float | None = None, thread_note: str = "",
                        settle_sec: float | None = None) -> str:
    """Decide the outcome of a send that did not return destination confirmation.

    Returns "sent", "not_sent" or "unverified". Never re-sends and never
    re-queues to pending/.
    """
    now = time.time() if now is None else now
    reason = failure_reason(result)
    if is_presend_failure(pending, result):
        finalize(sha_prefix, pending, marker,
                 {**result, "ok": False, "delivery": "not_sent", "error": reason},
                 inflight_path, logger, discord_token, thread_note=thread_note)
        return "not_sent"

    settle = VERIFY_SETTLE_SEC if settle_sec is None else settle_sec
    if settle > 0:
        time.sleep(settle)
    since = send_window_start(pending, now)
    verdict, info = verify_destination(pending, since, logger)
    if verdict is True:
        finalize(sha_prefix, pending, marker, {
            "ok": True, "recovered": True,
            "slack_ts": str(info.get("slack_ts", "")),
            "confirmed_by": "destination readback",
            "original_error": reason,
            "verify_info": info,
            # Gmail: a Sent-mail hit is the SENT confirmation.
            "gmail_sent_verified": bool(info.get("gmail_id")),
            "gmail_verification_detail": str(info.get("gmail_id", "")),
        }, inflight_path, logger, discord_token)
        return "sent"
    if verdict is False:
        detail = str(info.get("detail", "")).strip()
        full = f"{reason}. Checked {destination_label(pending)}: {detail or 'message absent'}."
        finalize(sha_prefix, pending, marker,
                 {**result, "ok": False, "delivery": "not_sent", "error": full,
                  "verify_info": info},
                 inflight_path, logger, discord_token, thread_note=thread_note)
        return "not_sent"
    mark_unverified(sha_prefix, pending, inflight_path, reason, info, logger,
                    discord_token, now=now)
    return "unverified"


def mark_unverified(sha_prefix: str, pending: dict[str, Any], inflight_path: Path,
                    reason: str, info: dict[str, Any], logger: logging.Logger,
                    discord_token: str, now: float | None = None) -> None:
    """Delivery unknown and the destination unreadable: hold, report ONCE, retry.

    The entry stays in inflight/ (never pending/, so it can never fire again).
    The first time, the thread and #errors are told; later sweeps re-read the
    destination every VERIFY_RETRY_SEC until MAX_UNVERIFIED_SEC.
    """
    now = time.time() if now is None else now
    updated = {**pending,
               "unconfirmed_reason": pending.get("unconfirmed_reason") or reason,
               "last_verify_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
               "last_verify_detail": str(info.get("detail", ""))[:300]}
    first_report = not pending.get("unverified_reported_at")
    logger.error("unverified sha=%s reason=%s detail=%s", sha_prefix, reason,
                 info.get("detail", ""))
    if first_report:
        dest = destination_label(pending)
        # Stamp "reported" only after the post really lands.
        if post_thread_report(
            pending,
            f"<@{APPROVER_USER_ID}> NOT confirmed sent yet ({dest}): {reason}\n"
            f"I could not read {dest} to check ({info.get('detail', 'unknown')}). "
            "I will keep checking and report back here. Nothing will be resent "
            "automatically; do not re-approve until I report.",
            discord_token, logger,
        ):
            updated["unverified_reported_at"] = updated["last_verify_at"]
    try:
        atomic_write_json(inflight_path, updated)
    except Exception as exc:  # noqa: BLE001
        logger.error("could not update inflight sha=%s: %s", sha_prefix, exc)
    if first_report:
        post_errors_note(
            discord_token,
            f":rotating_light: Approved send sha=`{sha_prefix}` delivery UNKNOWN ({dest}). "
            f"Reason: {reason[:500]}. Destination check: {str(info.get('detail', ''))[:300]}. "
            "Held in inflight, re-checking; never auto-resent.",
            logger,
        )


def card_content_sha(pending: dict[str, Any]) -> str | None:
    """The hash of what this card would actually send, worked out again from its
    content with the same rules request_approval.py used when it was staged.
    None for a kind of card this cannot be worked out for here (its own send
    gate has to bind it). Verify the hash calculation against representative staged cards
    for every supported delivery channel."""
    def _sha(text: Any) -> str:
        return hashlib.sha256(str(text).encode("utf-8")).hexdigest()

    op = pending.get("operation")
    if op == "slack_post":
        slack = pending.get("slack") or {}
        if slack.get("files"):
            return None  # the Slack gate re-hashes each file against the approval record
        return _sha(slack.get("text", ""))
    if op == "gmail_send":
        email = pending.get("email") or {}
        return _sha(f"{email.get('to', '')}\n{email.get('subject', '')}\n"
                    f"{email.get('body', '')}\n{email.get('thread_id', '')}")
    if op == "teams_post":
        return _sha((pending.get("teams") or {}).get("text", ""))
    if op == "whatsapp_send":
        return _sha((pending.get("whatsapp") or {}).get("text", ""))
    return None


def already_completed(sha_prefix: str, pending: dict[str, Any]) -> bool:
    """True when this exact staged card already has a completed send.

    Restoring an older copy of the working directory can bring back previously
    processed pending/<sha>.json files and stale batch progress. Check completed
    send records before executing a restored card to avoid sending a
    second copy. A deliberate restage of the same text is staged AFTER the earlier
    send completed, so its created_at is newer and it still goes out.
    """
    try:
        done = load_json(COMPLETED_DIR / f"{sha_prefix}.json")
        old = done.get("pending") if isinstance(done.get("pending"), dict) else {}
        if str(old.get("full_sha", "")).lower() != str(pending.get("full_sha", "")).lower():
            return False
        completed = datetime.fromisoformat(str(done["completed_at"]))
    except FileNotFoundError:
        return False
    except Exception:  # noqa: BLE001 - a completed record we cannot read: never send twice
        return True
    try:
        return datetime.fromisoformat(str(pending["created_at"])) <= completed
    except Exception:  # noqa: BLE001 - no staging time to prove a restage: never send twice
        return True


def claim_and_execute(sha_prefix: str, pending_path: Path, marker: dict[str, Any],
                      logger: logging.Logger, discord_token: str,
                      timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC,
                      legacy_marker_path: Path | None = None,
                      expect_full_sha: str | None = None) -> bool:
    """Atomically claim a pending send and execute it exactly once.

    expect_full_sha: the exact draft hash the approver signed (phone approvals).
    It is compared against the CLAIMED copy, after the rename, so a card swapped
    between the approval check and the claim is never sent.

    The claim is os.rename(pending/<sha>.json -> inflight/<sha>.json). The
    rename winner is the sole executor; a FileNotFoundError means another sweep
    already claimed it (returns False, no-op). Every outcome is reported: a
    send without destination confirmation (timeout, error, missing ts) goes
    through resolve_unconfirmed, which reads the destination and records SENT,
    NOT SENT or UNVERIFIED. Returns True if this call performed the claim.
    """
    if not ensure_runtime_dirs(logger):
        try:
            pending = load_json(pending_path)
        except Exception:
            pending = {}
        finalize(sha_prefix, pending, marker,
                 {"ok": False, "error": "executor state directories unavailable"},
                 None, logger, discord_token)
        try:
            pending_path.unlink()
        except Exception:
            pass
        post_errors_note(discord_token,
                         f":rotating_light: Approved send sha=`{sha_prefix}` could not be claimed: "
                         "executor state directories unavailable. Nothing sent.", logger)
        return True

    inflight_path = INFLIGHT_DIR / f"{sha_prefix}.json"
    try:
        os.rename(pending_path, inflight_path)
    except FileNotFoundError as exc:
        # ENOENT is ambiguous: the source may have been claimed, or the
        # destination parent may have disappeared. Only the former is a no-op.
        if not pending_path.exists():
            return False
        logger.error("claim destination disappeared sha=%s: %s", sha_prefix, exc)
        try:
            INFLIGHT_DIR.mkdir(parents=True, exist_ok=True)
            os.rename(pending_path, inflight_path)
        except Exception as retry_exc:  # noqa: BLE001
            logger.error("claim repair failed sha=%s: %s", sha_prefix, retry_exc)
            try:
                pending = load_json(pending_path)
            except Exception:
                pending = {}
            finalize(sha_prefix, pending, marker,
                     {"ok": False, "error": f"claim repair failed: {retry_exc}"},
                     None, logger, discord_token)
            try:
                pending_path.unlink()
            except Exception:
                pass
            post_errors_note(discord_token,
                             f":rotating_light: Approved send sha=`{sha_prefix}` could not be claimed. "
                             f"Nothing sent. Detail: {str(retry_exc)[:500]}", logger)
            return True
    except OSError as exc:
        logger.warning("claim rename failed sha=%s: %s", sha_prefix, exc)
        return False

    if legacy_marker_path is not None:
        archive_marker(legacy_marker_path, logger)

    try:
        pending = load_json(inflight_path)
    except Exception as exc:  # noqa: BLE001
        logger.error("bad inflight pending sha=%s: %s", sha_prefix, exc)
        finalize(sha_prefix, {}, marker,
                 {"ok": False, "error": f"unreadable pending: {exc}"},
                 inflight_path, logger, discord_token)
        return True

    if isinstance(pending, dict) and already_completed(sha_prefix, pending):
        # Not a failure: it went out. Set the stale copy aside and send nothing.
        os.replace(inflight_path, VOIDED_DIR / f"{sha_prefix}.already-sent.{int(time.time())}.json")
        logger.warning("sha=%s already completed; stale pending copy set aside, nothing sent", sha_prefix)
        return True

    content_sha: str | None = None
    if expect_full_sha is not None and isinstance(pending, dict):
        try:
            content_sha = card_content_sha(pending)
        except Exception as exc:  # noqa: BLE001 - cannot prove the content: fail closed
            content_sha = f"unreadable ({exc})"
    if expect_full_sha is not None and (
            not isinstance(pending, dict)
            or str(pending.get("full_sha", "")).lower() != str(expect_full_sha).lower()
            # The stored hash field is not enough: the text, recipients and subject
            # that would actually go out must hash to what the approver signed.
            or (content_sha is not None and content_sha != str(expect_full_sha).lower())):
        logger.error("claimed card does not match the approved hash sha=%s", sha_prefix)
        finalize(sha_prefix, pending if isinstance(pending, dict) else {}, marker,
                 {"ok": False, "error": "the staged card changed between the approval and the send; "
                                        "nothing sent"},
                 inflight_path, logger, discord_token)
        return True

    # If the Gmail draft was edited, its newer content takes precedence. The older card must
    # not go out. Enforce this rule on every approval path, including direct sends through
    # the Feed app. Repair spacing-only differences during reconciliation.
    differs = (pending.get("gmail_mirror_differs") or {}).get("diffs") or []
    if pending.get("operation") == "gmail_send" and differs and differs != ["spacing"]:
        logger.error("claimed card differs from its edited Gmail copy sha=%s: %s", sha_prefix, differs)
        finalize(sha_prefix, pending, marker,
                 {"ok": False, "error": "you changed this email in Gmail after the card was made "
                                        f"({', '.join(differs)}), so the card's older text was not sent. "
                                        "Your Gmail draft is still there, ready to send"},
                 inflight_path, logger, discord_token)
        return True

    # Stamp the claim time so stuck detection measures from the claim, not from
    # staging (rename preserves the staging mtime).
    claimed_now = time.time()
    try:
        pending = {**pending, "claimed_at": now_iso()}
        atomic_write_json(inflight_path, pending)
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not stamp claimed_at sha=%s: %s", sha_prefix, exc)

    result = execute_send(sha_prefix, marker, pending, logger, discord_token,
                          timeout_sec=timeout_sec)
    attempts = [result]
    for attempt, backoff in enumerate(AUTO_RETRY_BACKOFF_SEC, start=1):
        if result.get("ok") or result.get("sequence_blocked"):
            break
        if not is_transient_failure(result):
            break
        if (pending.get("operation") in ("gmail_send", "teams_post", "whatsapp_send")
                and not is_presend_failure(pending, result)):
            # Gmail readback is a fuzzy search and Teams has
            # none, so an ambiguous result is never retried automatically.
            break
        # Only retry what provably did not go out. A pre-send failure is proof;
        # otherwise the destination must be read and the message absent.
        if not is_presend_failure(pending, result):
            if VERIFY_SETTLE_SEC > 0:
                _retry_sleep(VERIFY_SETTLE_SEC)
            verdict, _info = verify_destination(pending, send_window_start(pending, claimed_now), logger)
            if verdict is not False:
                break  # sent (True) or unreadable (None): resolve_unconfirmed decides
            # One empty read can be replication lag. Require a second,
            # separated absent read before re-sending an ambiguous result.
            _retry_sleep(max(VERIFY_SETTLE_SEC, 1))
            verdict, _info = verify_destination(pending, send_window_start(pending, claimed_now), logger)
            if verdict is not False:
                break
        reason = failure_reason(result)
        logger.warning("auto-retry %s/%s sha=%s after transient failure: %s",
                       attempt, len(AUTO_RETRY_BACKOFF_SEC), sha_prefix, reason[:300])
        if attempt == 1:
            post_thread_report(
                pending,
                f"Send hit a temporary problem ({reason[:300]}). Nothing went out. "
                f"Retrying automatically with the same approved message, up to "
                f"{len(AUTO_RETRY_BACKOFF_SEC)} more times.",
                discord_token, logger)
        _retry_sleep(backoff)
        result = execute_send(sha_prefix, marker, pending, logger, discord_token,
                              timeout_sec=timeout_sec)
        attempts.append(result)
    if len(attempts) > 1:
        result = {**result, "auto_retries": len(attempts) - 1,
                  "attempt_errors": [failure_reason(a)[:200] for a in attempts[:-1]]}

    if result.get("sequence_blocked"):
        # Not a failure. The part is still valid, it is just early. Put it back
        # in pending/ so the same approval can be clicked again once the
        # previous part has landed, and tell the approver why nothing sent.
        try:
            os.rename(inflight_path, PENDING_DIR / f"{sha_prefix}.json")
        except Exception as exc:  # noqa: BLE001
            logger.error("could not restore sequence-blocked pending sha=%s: %s", sha_prefix, exc)
        ch_id, msg_id = _edit_target(pending, marker)
        current = fetch_message_content(ch_id, msg_id, discord_token, logger)
        base = current.strip() or f"[STAGED {now_hhmm_utc()}]"
        edit_discord_message(
            ch_id, msg_id,
            base + f"\n[NOT SENT {now_hhmm_utc()}, OUT OF ORDER: {result.get('error', '')}]",
            discord_token, logger,
        )
        return True

    if result.get("ok") and has_destination_confirmation(pending, result):
        finalize(sha_prefix, pending, marker, result, inflight_path, logger, discord_token)
        return True

    if result.get("timeout"):
        logger.error("timeout sha=%s; reading the destination before reporting", sha_prefix)
    resolve_unconfirmed(sha_prefix, pending, marker, result, inflight_path,
                        logger, discord_token, now=claimed_now)
    return True


def has_destination_confirmation(pending: dict[str, Any], result: dict[str, Any]) -> bool:
    """True when the gate's own output proves the destination accepted the send."""
    op = pending.get("operation", "")
    if op in ("slack_post", "slack_update"):
        return bool(result.get("slack_ts"))
    if op == "gmail_send":
        # A Gmail message id came back; the SENT-label readback result is
        # reported separately ([SENT VERIFIED] / [SEND UNVERIFIED] + #errors).
        return bool(parse_gmail_send_result(str(result.get("stdout", ""))).get("id"))
    if op == "teams_post":
        return bool(result.get("teams_message_id"))
    if op == "whatsapp_send":
        return bool(result.get("whatsapp_message_id"))
    return False


def archive_marker(marker_path: Path, logger: logging.Logger) -> None:
    try:
        marker_path.rename(PROCESSED_MARKERS_DIR / marker_path.name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to archive marker %s: %s", marker_path, exc)
        try:
            marker_path.unlink()
        except Exception:
            pass


def void_pending(sha_prefix: str, pending_path: Path, pending: dict[str, Any],
                 reason_label: str, logger: logging.Logger, discord_token: str) -> None:
    """Move a pending send to voided/ and annotate the Discord prompt.

    Used for typed reject/cancel and for expiry. No gate call is made.
    """
    ch_id, msg_id = _edit_target(pending, {})
    stamp = now_hhmm_utc()
    current = fetch_message_content(ch_id, msg_id, discord_token, logger)
    base = current.strip()
    suffix = f"\n[{reason_label} {stamp}]"
    if base:
        edit_discord_message(ch_id, msg_id, base + suffix, discord_token, logger)
    # A dead card never looks live: an expired or cancelled card loses its
    # Approve/Reject row. The button message keeps its text; only the row goes.
    # A batch card shares one button row across its members, so it is left alone.
    button_id = str(pending.get("discord_token_message_id") or "")
    if ch_id and button_id and button_id != str(msg_id) and not pending.get("batch_full_sha"):
        edit_discord_message(ch_id, button_id, f"send sha:{sha_prefix} [{reason_label} {stamp}]",
                             discord_token, logger, clear_components=True)
    dest = VOIDED_DIR / f"{sha_prefix}.json"
    try:
        pending_path.rename(dest)
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed to void pending sha=%s: %s", sha_prefix, exc)
        try:
            pending_path.unlink()
        except Exception:
            pass
    logger.info("voided sha=%s reason=%s", sha_prefix, reason_label)
    # Retire unstarted batch records once all of their
    # owned pending members have been voided so stale records never fire on a later tap.
    batch_full = str(pending.get("batch_full_sha") or "").lower()
    if batch_full and batch_release is not None:
        batch12 = batch_full[:12]
        still_owned = False
        for pf in PENDING_DIR.glob("*.json"):
            try:
                pobj = json.loads(pf.read_text())
            except Exception:  # noqa: BLE001
                continue
            if str(pobj.get("batch_full_sha") or "").lower() == batch_full:
                still_owned = True
                break
        if not still_owned:
            batch_release.retire_batch(batch12, f"voided:{reason_label}")


_BOT_USER_ID_CACHE: dict[str, str] = {}


def get_bot_user_id(discord_token: str, logger: logging.Logger) -> str:
    """Return (and cache) this bot's own Discord user id via /users/@me.

    Needed to verify button-click approval records: those are authored by THIS
    bot (as interaction responses) and carry Discord-server-set
    interaction_metadata identifying the clicking user. If the lookup fails we
    return "" and every button-record check FAILS CLOSED (typed tokens still work).
    """
    cached = _BOT_USER_ID_CACHE.get("id", "")
    if cached:
        return cached
    req = urllib.request.Request(
        "https://discord.com/api/v10/users/@me",
        headers={
            "Authorization": f"Bot {discord_token}",
            "User-Agent": "HarnessMarkerWatcher/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        bot_id = str(data.get("id", ""))
        if bot_id:
            _BOT_USER_ID_CACHE["id"] = bot_id
        return bot_id
    except Exception as exc:  # noqa: BLE001
        logger.warning("bot user id fetch failed: %s", exc)
        return ""


def _interaction_user_id(msg: dict[str, Any]) -> str:
    """User id Discord attached server-side to an interaction-response message.

    Set ONLY by Discord for real component/command interactions; a plain
    bot-posted message has neither field, so this cannot be forged by writing
    local files or by posting ordinary messages with the bot token.
    """
    meta = msg.get("interaction_metadata") or msg.get("interaction") or {}
    user = meta.get("user") or {}
    return str(user.get("id", ""))


def find_approver_tokens(pending: dict[str, Any], discord_token: str,
                         logger: logging.Logger) -> tuple[dict[str, Any] | None,
                                                          dict[str, Any] | None]:
    """Sole approver-identity check. Return (approve_msg, reject_msg) from the thread.

    Re-fetches the prompt channel after the anchor message and scans for either:

      1. A message AUTHORED by Owner's Discord id (APPROVER_USER_ID, carried on
         the staged pending as approver_user_id) containing `send sha:<prefix>`
         (approve) or `reject/cancel sha:<prefix>` (reject), OR
      2. A BUTTON-CLICK RECORD: a message authored by THIS bot as a Discord
         interaction response whose server-set interaction_metadata user id is
         Owner, with the same token grammar in its content. The router posts
         this record when Owner clicks Approve/Reject; because it is a durable
         channel message, the click survives daemon restarts and is reconciled
         here exactly like a typed token.

    Identity rules, both paths: the staged approver must be Owner, and the
    approving identity (author, or Discord-verified clicker) must be Owner. A
    plain bot message without interaction metadata is never honored, so the
    packet's own `send sha:` token message cannot self-approve. Matching prefix
    must be a prefix of the staged full_sha.

    Both execution paths (process_pending and drain_legacy_approvals) call this
    ONE helper so they cannot drift apart: there is no execution path that skips
    the identity check. Returns (None, None) if the pending is malformed, the
    Discord fetch fails, or no matching approval exists. A (None, None) result
    means FAIL CLOSED at every caller: nothing executes.

    The matched message dicts carry "_via": "typed-token" or "button-click".
    """
    channel_id = str(pending.get("discord_prompt_channel_id", ""))
    after_id = str(pending.get("discord_prompt_message_id", ""))
    approver = str(pending.get("approver_user_id", ""))
    full_sha = str(pending.get("full_sha", "")).lower()

    if not (channel_id and after_id and approver and full_sha):
        return None, None

    # Defense in depth: the staged approver must be Owner. A pending that named
    # any other approver id is never honored, regardless of thread content.
    if approver != APPROVER_USER_ID:
        logger.error("pending approver_user_id=%s is not the sole approver %s; refusing",
                     approver, APPROVER_USER_ID)
        return None, None

    try:
        messages = fetch_all_messages_after(channel_id, discord_token, after_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("approver-token fetch failed sha_prefix=%s: %s",
                       str(pending.get("sha_prefix", "")), exc)
        return None, None

    # BATCH APPROVAL: one Approve for a manifest of many staged
    # sends. A pending may also match the batch sha, but ONLY when the durable
    # batch record (written by request_batch_approval.py before the packet was
    # posted) exists, carries the same batch sha, and lists this exact full_sha
    # as a member. Identity rules above and below are unchanged.
    match_shas = [full_sha]
    batch_sha = str(pending.get("batch_full_sha", "")).lower()
    batch_hold_until: float | None = None
    if batch_sha:
        try:
            brec = load_json(BATCHES_DIR / f"{batch_sha[:12]}.json")
            if (str(brec.get("batch_full_sha", "")).lower() == batch_sha
                    and full_sha in [str(x).lower() for x in brec.get("members", [])]):
                match_shas.append(batch_sha)
                batch_hold_until = batch_not_before(brec)
            else:
                logger.error("batch record mismatch for sha=%s batch=%s; batch token ignored",
                             full_sha[:12], batch_sha[:12])
        except Exception as exc:  # noqa: BLE001
            # Repeated polling can flood the logs when a batch record is missing.
            # Log and alert once per batch, then stay quiet until the record appears.
            if batch_sha[:12] not in _BATCH_UNREADABLE_SEEN:
                _BATCH_UNREADABLE_SEEN.add(batch_sha[:12])
                logger.error("batch record unreadable for batch=%s: %s; batch token ignored "
                             "(logged once)", batch_sha[:12], exc)
                try:
                    post_errors_note(discord_token, f"Approval daemon: batch record {batch_sha[:12]} is missing, "
                                     f"so the batch Approve for send {full_sha[:12]} cannot fire. "
                                     "Its single-card Approve still works.", logger)
                except Exception:  # noqa: BLE001
                    pass

    bot_user_id = ""  # lazy-fetched only if a candidate button record appears

    approve_msg: dict[str, Any] | None = None
    reject_msg: dict[str, Any] | None = None
    for msg in messages:  # oldest first
        author_id = str((msg.get("author") or {}).get("id", ""))
        via = ""
        if author_id == approver:
            via = "typed-token"
        else:
            clicker = _interaction_user_id(msg)
            if clicker:
                if not bot_user_id:
                    bot_user_id = get_bot_user_id(discord_token, logger)
                if (bot_user_id and author_id == bot_user_id
                        and clicker == approver):
                    via = "button-click"
                elif clicker == approver:
                    # Diagnosable, never silent: a Owner click record whose
                    # author is not our bot user (foreign bot, or an
                    # author-id/application-id mismatch). FAIL CLOSED but log
                    # loudly so a legitimate click that stalls here is traceable.
                    logger.error(
                        "interaction record clicker=approver but author=%s != bot=%s; "
                        "FAIL CLOSED msg=%s content=%r",
                        author_id, bot_user_id, msg.get("id"),
                        str(msg.get("content", ""))[:80])
                elif clicker and clicker != approver:
                    logger.warning(
                        "ignoring interaction record from non-approver clicker=%s msg=%s",
                        clicker, msg.get("id"))
        if not via:
            continue
        content = str(msg.get("content", ""))
        if approve_msg is None:
            if via == "typed-token":
                m = TYPED_TOKEN_EXACT_RE.match(content)
                if m is None and TYPED_TOKEN_RE.search(content):
                    logger.warning(
                        "IGNORED embedded send token in a longer Owner message "
                        "msg=%s (quoted card or discussion is never approval)",
                        msg.get("id"))
            else:
                m = TYPED_TOKEN_RE.search(content)
            if m and any(s.startswith(m.group(1).lower()) for s in match_shas):
                held_tap = False
                if batch_hold_until is not None and not full_sha.startswith(m.group(1).lower()):
                    # Held batch: only a tap made at or after the release time counts.
                    tapped = _snowflake_epoch(msg.get("id"))
                    if tapped is None or tapped < batch_hold_until:
                        held_tap = True
                        note_held_batch_tap(pending, batch_sha, msg, batch_hold_until,
                                            discord_token, logger)
                if not held_tap:
                    approve_msg = {**msg, "_via": via}
        if reject_msg is None:
            # A typed reject must be the whole message too,
            # so a pasted card with feedback never voids it.
            r = (REJECT_TOKEN_EXACT_RE.match(content) if via == "typed-token"
                 else REJECT_TOKEN_RE.search(content))
            if r and any(s.startswith(r.group(1).lower()) for s in match_shas):
                reject_msg = {**msg, "_via": via}
    return approve_msg, reject_msg


# ---- Feed app approvals ---------------------------------
# A phone Send (after its 30 second Undo) or Cancel arrives as a record from the
# feed bridge. The bridge holds no signing key: each record carries a statement
# signed ON THE PHONE by a Face ID passkey. phone_passkey.py decides, and it
# trusts a phone key only when Discord itself confirms Owner approved it. No
# local file or secret can substitute for that confirmation. A record fires only if the
# signature is genuine, the key is anchored, the statement is inside its time
# window, its nonce is unused, phone sending is not switched off, and the
# staged card's full hash equals the hash the phone signed.
# Records live outside the git-synced vault (0700), so a pushed file is never a record.
APP_STATE_DIR = Path(os.path.expanduser("~/.local/state/feed-bridge"))
APP_APPROVALS_DIR = APP_STATE_DIR / "app-approvals"
APP_CANCELS_DIR = APP_STATE_DIR / "app-cancels"
_PHONE_PASSKEY_MOD: dict[str, Any] = {}
_PHONE_WAIT_UNTIL: dict[str, float] = {}
# Keep an in-memory record of accepted nonces alongside the persistent records.
# This preserves replay protection during the process lifetime even if a used
# approval is restored with an older copy of the state directory.
_PHONE_SPENT: dict[str, float] = {}
PHONE_SPENT_KEEP_SEC = 15 * 60


def _phone_nonce_of(rec: Any) -> str:
    st = rec.get("statement") if isinstance(rec, dict) else None
    nonce = st.get("nonce") if isinstance(st, dict) else None
    return nonce if isinstance(nonce, str) else ""


def _phone_already_sent(sha_prefix: str, info: dict[str, Any], rec: Any) -> bool:
    """True when this exact draft already has a completed send recorded after the
    phone signed. A second copy of the same approval never sends it twice."""
    st = rec.get("statement") if isinstance(rec, dict) else None
    iat = st.get("iat") if isinstance(st, dict) else None
    if not isinstance(iat, (int, float)) or isinstance(iat, bool):
        return False
    want = str(info.get("full_sha", "")).lower()
    for done in COMPLETED_DIR.glob(f"{sha_prefix}*.json"):
        try:
            if done.stat().st_mtime < iat - 5:
                continue
            data = load_json(done)
        except Exception:  # noqa: BLE001
            continue
        pend = data.get("pending") if isinstance(data, dict) and isinstance(data.get("pending"), dict) else data
        if isinstance(pend, dict) and str(pend.get("full_sha", "")).lower() == want:
            return True
    return False


def _phone_passkey():
    mod = _PHONE_PASSKEY_MOD.get("mod")
    if mod is None:
        spec = importlib.util.spec_from_file_location(
            "phone_passkey", Path(__file__).with_name("phone_passkey.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        _PHONE_PASSKEY_MOD["mod"] = mod
    return mod


def _fetch_one_message(channel_id: str, message_id: str, token: str) -> dict[str, Any] | None:
    """One Discord message, straight from the API. None only on a real 404.
    Any other trouble raises Transient, which is never approval and never refusal."""
    pk = _phone_passkey()
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
        headers={"Authorization": f"Bot {token}", "User-Agent": "HarnessMarkerWatcher/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise pk.Transient(f"Discord HTTP {exc.code}") from exc
    except Exception as exc:  # noqa: BLE001
        raise pk.Transient(str(exc)[:80]) from exc
    return data if isinstance(data, dict) else None


def _post_message_id(channel_id: str, content: str, token: str, logger: logging.Logger) -> str:
    body = json.dumps({"content": content[:1900], "allowed_mentions": {"parse": []}}).encode("utf-8")
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages", data=body,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "HarnessMarkerWatcher/1.0"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return str(json.loads(resp.read().decode("utf-8") or "{}").get("id", ""))
    except Exception as exc:  # noqa: BLE001
        logger.error("phone pairing post failed channel=%s: %s", channel_id, exc)
        return ""


def process_phone_pairing(logger: logging.Logger, discord_token: str) -> None:
    """Post the pairing notice for a new phone key and look for Owner's pairing line."""
    try:
        pk = _phone_passkey()
        if not pk.REGISTRY_FILE.exists():
            return
        notes = pk.enrollment_sweep(
            fetch_message=lambda ch, mid: _fetch_one_message(ch, mid, discord_token),
            fetch_after=lambda ch, after: fetch_channel_messages(ch, discord_token, after),
            post_message=lambda ch, text: _post_message_id(ch, text, discord_token, logger))
        for note in notes:
            logger.info("phone pairing: %s", note)
    except Exception as exc:  # noqa: BLE001
        logger.warning("phone pairing sweep error: %s", exc)


def _phone_record_verdict(rec: Any, kind: str, sha_prefix: str, discord_token: str,
                          logger: logging.Logger) -> tuple[str, str, dict[str, Any]]:
    try:
        pk = _phone_passkey()
        return pk.verify_record(
            rec, kind, sha_prefix,
            fetch_message=lambda ch, mid: _fetch_one_message(ch, mid, discord_token))
    except Exception as exc:  # noqa: BLE001 - a broken verifier never approves
        return "refuse", f"phone approval verifier failed: {str(exc)[:120]}", {}


APP_OUTBOX_DIR = APP_STATE_DIR / "phone-notes"
PHONE_NOTE_MAX_AGE_SEC = 24 * 3600


def _phone_note(kind: str, sha_prefix: str, text: str, pending: dict[str, Any] | None,
                discord_token: str, logger: logging.Logger) -> None:
    """Tell Owner what happened to a phone tap. Never silent: if neither the
    thread nor #errors takes the note now, it is kept and retried every sweep."""
    channel = str((pending or {}).get("discord_prompt_channel_id", "") or "")
    thread_ok = bool(channel) and post_discord_message(
        channel, f"<@{APPROVER_USER_ID}> {text}", discord_token, logger)
    errors_ok = post_discord_message(
        ERRORS_CHANNEL_ID, f":no_entry: Feed app {kind} sha=`{sha_prefix}`: {text}", discord_token, logger)
    if thread_ok or errors_ok:
        return
    try:
        APP_OUTBOX_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_write_json(APP_OUTBOX_DIR / f"{time.time_ns()}.json",
                          {"kind": kind, "sha_prefix": sha_prefix, "text": text, "channel_id": channel,
                           "created_unix": time.time()})
    except Exception as exc:  # noqa: BLE001
        logger.error("phone note could not be queued sha=%s: %s", sha_prefix, exc)


def retry_phone_notes(logger: logging.Logger, discord_token: str) -> int:
    """Deliver phone notes that could not be posted earlier (Discord was down)."""
    sent = 0
    if not APP_OUTBOX_DIR.is_dir():
        return 0
    for path in sorted(APP_OUTBOX_DIR.glob("*.json"))[:5]:
        try:
            note = load_json(path)
            age = time.time() - float(note.get("created_unix", 0))
            text = f"(delayed {int(age // 60)} min) {note.get('text', '')}"
            channel = str(note.get("channel_id", "") or "")
            ok = bool(channel) and post_discord_message(
                channel, f"<@{APPROVER_USER_ID}> {text}", discord_token, logger)
            ok = post_discord_message(
                ERRORS_CHANNEL_ID, f":no_entry: Feed app {note.get('kind')} "
                f"sha=`{note.get('sha_prefix')}`: {text}", discord_token, logger) or ok
            if ok or age > PHONE_NOTE_MAX_AGE_SEC:
                path.unlink()
                sent += 1 if ok else 0
        except Exception as exc:  # noqa: BLE001
            logger.warning("phone note retry failed %s: %s", path.name, exc)
    return sent


def _phone_done_dir(folder: Path) -> Path:
    """Where a handled record is moved. Made before anything is verified, so a
    record can always be claimed once its verdict is known."""
    done_dir = folder / "processed"
    if done_dir.exists() and not done_dir.is_dir():
        os.rename(done_dir, folder / f"processed.not-a-folder.{time.time_ns()}")
    done_dir.mkdir(exist_ok=True)
    return done_dir


def _handle_app_record(rec_path: Path, kind: str, done_dir: Path, logger: logging.Logger,
                       discord_token: str, timeout_sec: int) -> bool:
    """One phone record. True when it was acted on or refused (not waiting)."""
    sha_prefix = rec_path.stem
    try:
        rec: Any = load_json(rec_path)
    except FileNotFoundError:
        return False
    except Exception:  # noqa: BLE001
        rec = None
    now_ts = time.time()
    for old in [n for n, until in _PHONE_SPENT.items() if until < now_ts]:
        _PHONE_SPENT.pop(old, None)
    nonce = _phone_nonce_of(rec)
    if not re.fullmatch(r"[a-f0-9]{12}", sha_prefix):
        status, err, info = "refuse", "bad id", {}
    elif nonce and nonce in _PHONE_SPENT:
        status, err, info = "refuse", "already used or undone", {}
    else:
        status, err, info = _phone_record_verdict(rec, kind, sha_prefix, discord_token, logger)
        if status == "ok" and nonce:
            _PHONE_SPENT[nonce] = now_ts + PHONE_SPENT_KEEP_SEC
    if status == "wait":
        # Undo window still open, or Discord unreachable: ask again later.
        # Back off 10 seconds so a Discord outage never becomes a request storm.
        _PHONE_WAIT_UNTIL[str(rec_path)] = time.time() + (10 if "Discord" in err else 0)
        return False
    _PHONE_WAIT_UNTIL.pop(str(rec_path), None)
    pending_path = PENDING_DIR / f"{sha_prefix}.json"
    pending: dict[str, Any] = {}
    try:
        loaded = load_json(pending_path)
        pending = loaded if isinstance(loaded, dict) else {}
        if not pending:
            err = err or "card is no longer staged"
    except Exception:  # noqa: BLE001
        err = err or "card is no longer staged"
    claimed = done_dir / f"{sha_prefix}.{time.time_ns()}.json"
    try:
        os.rename(rec_path, claimed)  # one claim per record, never processed twice
    except FileNotFoundError:
        if status == "ok":
            # Verified (its one-use number is spent) and then the record vanished.
            _phone_note(kind, sha_prefix, f"Phone {kind} was approved but its record disappeared before "
                        "it could be acted on. Nothing was done. Tap again in the app.",
                        pending, discord_token, logger)
            return True
        return False
    # A handled record keeps its statement for the audit trail, never its
    # signature: a copy lifted from this folder later is useless.
    if isinstance(rec, dict) and "assertion" in rec:
        try:
            atomic_write_json(claimed, {**{k: v for k, v in rec.items() if k != "assertion"},
                                        "signature_removed": True})
        except Exception as exc:  # noqa: BLE001
            logger.warning("could not strip the signature from %s: %s", claimed.name, exc)
    if not err and (status != "ok" or
                    str(pending.get("full_sha", "")).lower() != str(info.get("full_sha", "")).lower()):
        err = "draft changed since the phone approved it"
    if not err and kind == "send" and _phone_already_sent(sha_prefix, info, rec):
        err = "this exact draft was already sent"
    if err:
        logger.warning("feed-app %s sha=%s refused: %s", kind, sha_prefix, err)
        _phone_note(kind, sha_prefix, f"Phone {kind} refused: {err}. Nothing sent."
                    + (" The Approve card still works." if pending else ""),
                    pending, discord_token, logger)
        return True
    device = f"phone:{info.get('label') or 'phone'}:{str(info.get('fingerprint', ''))[:12]}"
    if kind == "send":
        marker = {"channel_id": str(pending.get("discord_prompt_channel_id", "")),
                  "message_id": str(pending.get("discord_prompt_message_id", "")),
                  "via": "feed-app", "device_id": device, "ts": now_iso()}
        logger.info("feed-app approval sha=%s device=%s", sha_prefix, device)
        if not claim_and_execute(sha_prefix, pending_path, marker, logger, discord_token,
                                 timeout_sec=timeout_sec, expect_full_sha=str(info.get("full_sha", ""))):
            # Someone else claimed the card first (for example a Discord Approve tap).
            _phone_note(kind, sha_prefix, "Phone send was approved, but the card was already taken by "
                        "another approval. Check the card's own result in its thread.",
                        pending, discord_token, logger)
        return True
    # Cancel: void the card, then delete its Gmail copy. The card must still be
    # the exact one the phone signed.
    try:
        fresh = load_json(pending_path)
    except Exception:  # noqa: BLE001
        fresh = {}
    if not isinstance(fresh, dict) or \
            str(fresh.get("full_sha", "")).lower() != str(info.get("full_sha", "")).lower():
        _phone_note(kind, sha_prefix, "Phone cancel refused: the card changed or was already handled. "
                    "Nothing was cancelled.", pending, discord_token, logger)
        return True
    logger.info("feed-app cancel sha=%s device=%s", sha_prefix, device)
    void_pending(sha_prefix, pending_path, fresh, "CANCELLED IN FEED APP", logger, discord_token)
    mirror_id = str(fresh.get("gmail_mirror_draft_id", "") or "")
    if not mirror_id:
        try:
            mirror_id = str(load_json(MIRRORS_DIR / f"{sha_prefix}.json").get("draft_id", ""))
        except Exception:  # noqa: BLE001
            mirror_id = ""
    note = "Cancelled from the Feed app. Card voided, nothing sent."
    if mirror_id:
        try:
            dr = subprocess.run(
                [sys.executable, str(SEND_WITH_GATE.parent / "delete_draft.py"),
                 "--account", (fresh.get("email") or {}).get("account", "work"),
                 "--id", mirror_id], capture_output=True, text=True, timeout=120)
            note += (" Gmail draft deleted." if dr.returncode == 0 else
                     f" Gmail draft {mirror_id} could not be deleted: "
                     f"{(dr.stderr or dr.stdout or '')[-200:]}")
        except Exception as exc:  # noqa: BLE001
            note += f" Gmail draft {mirror_id} could not be deleted: {str(exc)[:200]}"
    post_thread_report(fresh, note, discord_token, logger)
    return True


def process_app_records(logger: logging.Logger, discord_token: str,
                        timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC) -> int:
    """Phone Send and Cancel records from the feed bridge. Each record stands
    alone: one bad file, folder or error never blocks or silently drops another."""
    acted = 0
    process_phone_pairing(logger, discord_token)
    try:
        _phone_passkey().prune_nonces()
    except Exception:  # noqa: BLE001
        pass
    try:
        retry_phone_notes(logger, discord_token)
    except Exception as exc:  # noqa: BLE001
        logger.warning("phone note retry error: %s", exc)
    for folder, kind in ((APP_APPROVALS_DIR, "send"), (APP_CANCELS_DIR, "cancel")):
        if not folder.is_dir():
            continue
        try:
            done_dir = _phone_done_dir(folder)
        except Exception as exc:  # noqa: BLE001
            logger.error("phone record folder unusable %s: %s", folder, exc)
            continue
        for rec_path in sorted(folder.glob("*.json")):
            if time.time() < _PHONE_WAIT_UNTIL.get(str(rec_path), 0):
                continue
            try:
                if _handle_app_record(rec_path, kind, done_dir, logger, discord_token, timeout_sec):
                    acted += 1
            except Exception as exc:  # noqa: BLE001 - never a silent drop, never a blocked sweep
                logger.error("feed-app %s record %s failed: %s", kind, rec_path.name, exc)
                try:
                    os.rename(rec_path, done_dir / f"{rec_path.stem}.{time.time_ns()}.error.json")
                except OSError:
                    pass
                _phone_note(kind, rec_path.stem, f"Phone {kind} could not be processed "
                            f"({type(exc).__name__}). Nothing was sent. Tap again in the app, or use "
                            "the Approve card.", None, discord_token, logger)
                acted += 1
    return acted


def process_pending(logger: logging.Logger, discord_token: str,
                    timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC, now: float | None = None) -> int:
    """PRIMARY path. Scan pending/ and act on Owner's typed token, reject, or expiry.

    For each staged send, fetch the prompt channel once after the anchor
    message and look for a Owner-authored `send sha:` (execute), `reject/cancel
    sha:` (void), or nothing (expiry check). Returns count of pendings acted on.
    """
    if now is None:
        now = time.time()
    acted = 0
    batch_sent_this_sweep = 0
    if batch_release is not None:
        try:
            batch_release.tick(sys.modules[__name__], logger, discord_token, timeout_sec)
        except Exception as exc:  # noqa: BLE001
            logger.exception("batch_release.tick error: %s", exc)
    for pending_path in ordered_pending_paths():
        sha_prefix = pending_path.stem
        if not SHA_STEM_RE.fullmatch(sha_prefix):
            continue  # voided / tmp / non-sha files
        try:
            pending = load_json(pending_path)
        except Exception:
            continue
        member_of = str(pending.get("batch_full_sha", "")).lower()
        if member_of and _paced_batch(member_of):
            continue  # released by batch_release.py (tick above), never by this loop
        if member_of and pending.get("discord_prompt_message_id"):
            # Fairness and circuit breaker for batch members.
            if batch_sent_this_sweep >= BATCH_SENDS_PER_SWEEP or batch_paused(member_of):
                continue
        channel_id = str(pending.get("discord_prompt_channel_id", ""))
        after_id = str(pending.get("discord_prompt_message_id", ""))
        approver = str(pending.get("approver_user_id", ""))
        full_sha = str(pending.get("full_sha", "")).lower()

        try:
            age_days = (now - pending_path.stat().st_mtime) / 86400.0
        except Exception:
            age_days = 0.0

        # EXPIRY FIRST (fail-safe, matches the live daemon's age guard). An
        # over-age staged send never fires, regardless of any old typed token in
        # history. This prevents a stale draft from executing at cutover: the
        # sole reason a send fires is a FRESH, in-window, Owner-authored token.
        if age_days > TYPED_TOKEN_MAX_PENDING_AGE_DAYS:
            void_pending(sha_prefix, pending_path, pending, "EXPIRED", logger, discord_token)
            post_errors_note(discord_token,
                             f":hourglass: Expired staged send sha={sha_prefix} "
                             f"(age {age_days:.0f}d > {TYPED_TOKEN_MAX_PENDING_AGE_DAYS}d, "
                             f"no in-window approval). Voided; nothing sent.",
                             logger)
            acted += 1
            continue

        if not (channel_id and after_id and approver and full_sha):
            # Malformed but still in-window; cannot match a token yet. Leave it
            # to age out (it will be voided by the expiry branch above later).
            continue

        # Sole authority: a Owner-authored typed token in the prompt thread.
        approve_msg, reject_msg = find_approver_tokens(pending, discord_token, logger)

        if approve_msg is not None:
            # Approval wins over a reject if both are present.
            marker = {
                "channel_id": channel_id,
                "message_id": str(approve_msg.get("id", "")),
                "via": approve_msg.get("_via", "typed-token"),
                "ts": now_iso(),
            }
            logger.info("%s approval sha=%s from msg=%s",
                        approve_msg.get("_via", "typed-token"),
                        sha_prefix, approve_msg.get("id"))
            if claim_and_execute(sha_prefix, pending_path, marker, logger,
                                 discord_token, timeout_sec=timeout_sec):
                acted += 1
                if member_of:
                    batch_sent_this_sweep += 1
            continue

        if reject_msg is not None:
            void_pending(sha_prefix, pending_path, pending, "REJECTED", logger, discord_token)
            acted += 1
            continue

        # In-window with no approval/reject token yet: leave staged, wait for
        # the next sweep. No premature fire, no dead-letter.

    return acted


def ordered_pending_paths() -> list[Path]:
    """Single cards first (name order, as before), then batch members in the order
    their batch record lists them. Any read problem falls back to name order."""
    paths = sorted(PENDING_DIR.glob("*.json"))
    orders: dict[str, dict[str, int]] = {}

    def key(path: Path) -> tuple[int, str, int, str]:
        try:
            d = load_json(path)
            batch = str(d.get("batch_full_sha", "")).lower()
            if not batch:
                return (0, "", 0, path.name)
            if batch not in orders:
                try:
                    members = [str(x).lower() for x in
                               load_json(BATCHES_DIR / f"{batch[:12]}.json").get("members", [])]
                except Exception:  # noqa: BLE001
                    members = []
                orders[batch] = {m: i for i, m in enumerate(members)}
            return (1, batch, orders[batch].get(str(d.get("full_sha", "")).lower(), 10 ** 6), path.name)
        except Exception:  # noqa: BLE001
            return (0, "", 0, path.name)

    try:
        return sorted(paths, key=key)
    except Exception:  # noqa: BLE001
        return paths


def drain_legacy_approvals(logger: logging.Logger, discord_token: str,
                           timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC, now: float | None = None) -> int:
    """TRANSITIONAL. Drain any pre-existing approvals/<sha>.json markers.

    Steady state this directory is never written (router.py.redesign no longer
    writes markers, request_approval.py.redesign no longer emits buttons), so
    this drain is a no-op. During the cutover window it may honor a legacy marker
    ONLY when a genuine Owner-authored `send sha:` token also exists in the
    prompt thread (verified via the same find_approver_tokens helper that
    process_pending uses). A bare marker is never sufficient authority. Treat the sha
    prefix as a public identifier and the marker as untrusted input. A
    verified approval from the designated approver is required for every
    send. Without a Owner-authored token this path FAILS CLOSED: it does not
    execute, leaves the pending in place for process_pending to fire on a real
    token, archives the deprecated marker, and reports it LOUDLY to #errors.

    An approved marker with NO matching pending is likewise reported LOUDLY to
    #errors (the old code silently treated it as legacy). Returns count processed.
    """
    processed = 0
    if now is None:
        now = time.time()
    for marker_path in sorted(APPROVALS_DIR.glob("*.json")):
        sha_prefix = marker_path.stem
        try:
            marker = load_json(marker_path)
        except Exception as exc:  # noqa: BLE001
            logger.error("bad legacy marker %s: %s; archiving", marker_path, exc)
            archive_marker(marker_path, logger)
            continue
        status = str(marker.get("status", "")).lower()
        pending_path = PENDING_DIR / f"{sha_prefix}.json"

        if status == "rejected":
            if pending_path.exists():
                try:
                    pending = load_json(pending_path)
                except Exception:
                    pending = {}
                void_pending(sha_prefix, pending_path, pending, "REJECTED", logger, discord_token)
            archive_marker(marker_path, logger)
            processed += 1
            continue

        if status != "approved":
            logger.warning("legacy marker %s unknown status=%s; archiving", marker_path, status)
            archive_marker(marker_path, logger)
            processed += 1
            continue

        # approved, with a matching staged pending.
        if pending_path.exists():
            # SECURITY: a bare approvals/<sha>.json marker is NOT
            # sufficient authority to fire. A hash prefix identifies a draft but
            # does not authenticate the approver. Treat a locally supplied marker
            # as a request to verify approval. Never let the marker alone
            # trigger a send. Require the SAME Owner-authored
            # typed token that process_pending requires, via the shared helper,
            # before this legacy path ever executes.
            try:
                pending = load_json(pending_path)
            except Exception:
                pending = {}
            approve_msg, reject_msg = find_approver_tokens(pending, discord_token, logger)

            if approve_msg is not None:
                # Mirror process_pending's marker: the approver ref points at the
                # Owner-authored token message in the prompt channel, not the
                # deprecated button-click marker.
                marker_ref = {
                    "channel_id": str(pending.get("discord_prompt_channel_id", ""))
                    or marker.get("channel_id", ""),
                    "message_id": str(approve_msg.get("id", "")) or marker.get("message_id", ""),
                    "via": "legacy-marker+typed-token",
                    "ts": now_iso(),
                }
                logger.info("legacy marker sha=%s honored: genuine Owner token msg=%s",
                            sha_prefix, approve_msg.get("id"))
                claim_and_execute(sha_prefix, pending_path, marker_ref, logger,
                                  discord_token, timeout_sec=timeout_sec,
                                  legacy_marker_path=marker_path)
                processed += 1
                continue

            if reject_msg is not None:
                # Owner explicitly rejected in-thread: void the staged send.
                void_pending(sha_prefix, pending_path, pending, "REJECTED", logger, discord_token)
                archive_marker(marker_path, logger)
                processed += 1
                continue

            # FAIL CLOSED: no genuine Owner-authored token. Do NOT execute. Leave
            # the pending in place (process_pending will still fire it if Owner
            # later types a real token), archive the deprecated marker so it does
            # not re-trigger every sweep, and report the unauthorized marker.
            logger.error("legacy approved marker sha=%s has NO Owner-authored token; "
                         "FAIL CLOSED, not sending", sha_prefix)
            post_errors_note(discord_token,
                             f":rotating_light: Legacy approval marker sha=`{sha_prefix}` had a "
                             f"matching staged send but NO Owner-authored `send sha:` token in the "
                             f"prompt thread. Nothing sent (fail closed). approvals/ is deprecated; "
                             f"the typed token is the sole trigger. If this send is wanted, Owner "
                             f"must type the token; investigate who wrote approvals/{sha_prefix}.json.",
                             logger)
            archive_marker(marker_path, logger)
            processed += 1
            continue

        # approved but no pending: it may already be claimed (inflight) or a
        # true orphan. If inflight exists, the claim path owns it; just archive.
        if (INFLIGHT_DIR / f"{sha_prefix}.json").exists():
            archive_marker(marker_path, logger)
            processed += 1
            continue

        try:
            marker_age = now - marker_path.stat().st_mtime
        except Exception:
            marker_age = 0.0
        if marker_age < ORPHAN_GRACE_SEC:
            logger.info("legacy approved sha=%s no pending yet (age=%.1fs); waiting",
                        sha_prefix, marker_age)
            continue
        # LOUD: an approval with no staged send should never happen in the
        # token-only design. Report it and archive without sending.
        logger.error("orphan legacy approval sha=%s after %.0fs grace; reporting, not sending",
                     sha_prefix, marker_age)
        post_errors_note(discord_token,
                         f":rotating_light: Unstaged approval marker sha=`{sha_prefix}` has NO "
                         f"pending send (approvals/ is deprecated). Nothing executed. This should "
                         f"not occur under the token-only design; investigate the source that "
                         f"wrote approvals/{sha_prefix}.json.",
                         logger)
        archive_marker(marker_path, logger)
        processed += 1
    return processed


def inflight_age_sec(pending: dict[str, Any], inflight_path: Path, now: float) -> float:
    """Seconds since the claim (claimed_at), else since the file's mtime."""
    claimed = _parse_iso_epoch(pending.get("claimed_at"))
    if claimed is None:
        try:
            claimed = inflight_path.stat().st_mtime
        except Exception:  # noqa: BLE001
            claimed = now
    return max(0.0, now - claimed)


def recover_inflight_entry(inflight_path: Path, logger: logging.Logger,
                           discord_token: str, now: float | None = None,
                           thread_note: str = "", settle_sec: float = 0.0) -> str:
    """Resolve one stuck inflight entry by reading its destination.

    Returns "sent", "not_sent", "unverified" or "error". Never re-sends and
    never re-queues to pending/.
    """
    now = time.time() if now is None else now
    sha_prefix = inflight_path.stem
    try:
        pending = load_json(inflight_path)
    except Exception as exc:  # noqa: BLE001
        logger.error("bad inflight file %s: %s", inflight_path, exc)
        return "error"
    age = inflight_age_sec(pending, inflight_path, now)
    reason = str(pending.get("unconfirmed_reason") or "").strip() or (
        "the send never reported back (it timed out or the daemon stopped mid-send)")
    first_seen = _parse_iso_epoch(pending.get("unverified_reported_at"))
    held_for = now - first_seen if first_seen else age
    if held_for > MAX_UNVERIFIED_SEC:
        # One last read before giving up.
        verdict, info = verify_destination(pending, send_window_start(pending, now), logger)
        if verdict is True:
            finalize(sha_prefix, pending, {"via": "stuck-recovery"}, {
                "ok": True, "recovered": True, "slack_ts": str(info.get("slack_ts", "")),
                "confirmed_by": "destination readback", "original_error": reason,
                "gmail_sent_verified": bool(info.get("gmail_id")),
                "gmail_verification_detail": str(info.get("gmail_id", "")),
            }, inflight_path, logger, discord_token)
            return "sent"
        delivery = "not_sent" if verdict is False else "unknown"
        finalize(sha_prefix, pending, {"via": "stuck-recovery"}, {
            "ok": False, "delivery": delivery, "verify_info": info,
            "error": (f"{reason}. Checked {destination_label(pending)} after "
                      f"{int(held_for // 3600)}h: {info.get('detail', 'destination unreadable')}"
                      if verdict is False else
                      f"{reason}. Still could not confirm delivery after "
                      f"{int(held_for // 3600)}h: {info.get('detail', 'destination unreadable')}"),
        }, inflight_path, logger, discord_token, thread_note=thread_note)
        return delivery
    result = {"ok": False, "stuck_recovery": True, "error": reason}
    return resolve_unconfirmed(sha_prefix, pending, {"via": "stuck-recovery"}, result,
                               inflight_path, logger, discord_token, now=now,
                               thread_note=thread_note, settle_sec=settle_sec)


def reconcile_inflight(logger: logging.Logger, discord_token: str,
                       now: float | None = None,
                       timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC) -> int:
    """Stuck-send recovery over inflight/. Runs at startup and on every sweep.

    An entry older than the send timeout plus STUCK_GRACE_SEC has no live
    executor (the loop is single-threaded and the gate child is killed at the
    deadline). Its destination is read: present -> completed/ + "Verified live";
    absent -> failed/ + "NOT sent" to the thread and #errors; unreadable ->
    held, reported once, re-read every VERIFY_RETRY_SEC. Nothing is re-queued
    and nothing is re-sent: a fresh approval is always required.
    """
    now = time.time() if now is None else now
    handled = 0
    for inflight_path in sorted(INFLIGHT_DIR.glob("*.json")):
        sha_prefix = inflight_path.stem
        if not SHA_STEM_RE.fullmatch(sha_prefix):
            continue
        try:
            pending = load_json(inflight_path)
        except Exception as exc:  # noqa: BLE001
            logger.error("bad inflight file %s: %s", inflight_path, exc)
            continue
        if inflight_age_sec(pending, inflight_path, now) < timeout_sec + STUCK_GRACE_SEC:
            continue
        last = _parse_iso_epoch(pending.get("last_verify_at"))
        if last is not None and now - last < VERIFY_RETRY_SEC:
            continue
        logger.warning("stuck inflight sha=%s; verifying destination", sha_prefix)
        outcome = recover_inflight_entry(inflight_path, logger, discord_token, now=now)
        logger.info("stuck inflight sha=%s outcome=%s", sha_prefix, outcome)
        handled += 1
    return handled


HEARTBEAT_PATH = HERE / "state" / "marker-watcher-heartbeat.json"


def write_heartbeat(logger: logging.Logger) -> None:
    """Proof of life for the router and the watchdog: a pid in
    launchctl is not proof the loop is still sweeping."""
    try:
        HEARTBEAT_PATH.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(HEARTBEAT_PATH, {"pid": os.getpid(), "at": time.time(),
                                           "at_iso": now_iso()})
    except Exception as exc:  # noqa: BLE001
        logger.warning("heartbeat write failed: %s", exc)


def reconcile_once(logger: logging.Logger, discord_token: str,
                   timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC) -> int:
    """One full sweep: stuck inflight recovery, legacy drain, then process pending."""
    total = 0
    write_heartbeat(logger)
    if not ensure_runtime_dirs(logger):
        post_errors_note(discord_token,
                         ":rotating_light: Discord approval executor state directory check failed. "
                         "No approved sends were executed in this sweep.", logger)
        return 0
    try:
        reconcile_inflight(logger, discord_token, timeout_sec=timeout_sec)
    except Exception as exc:  # noqa: BLE001
        logger.exception("reconcile_inflight error: %s", exc)
    try:
        total += drain_legacy_approvals(logger, discord_token, timeout_sec=timeout_sec)
    except Exception as exc:  # noqa: BLE001
        logger.exception("drain_legacy_approvals error: %s", exc)
    try:
        total += process_app_records(logger, discord_token, timeout_sec=timeout_sec)
    except Exception as exc:  # noqa: BLE001
        logger.exception("process_app_records error: %s", exc)
    try:
        total += process_pending(logger, discord_token, timeout_sec=timeout_sec)
    except Exception as exc:  # noqa: BLE001
        logger.exception("process_pending error: %s", exc)
    return total


def run_forever(poll_interval_sec: int, logger: logging.Logger,
                discord_token: str, timeout_sec: int = DEFAULT_SEND_TIMEOUT_SEC) -> int:
    logger.info("marker-watcher (token-outbox) started pid=%s; polling pending %s every %ss; "
                "send timeout %ss; log %s", os.getpid(), PENDING_DIR, poll_interval_sec,
                timeout_sec, LOG_PATH)
    # Stuck-send recovery also runs inside every sweep (reconcile_once).
    while True:
        try:
            reconcile_once(logger, discord_token, timeout_sec=timeout_sec)
        except Exception as exc:  # noqa: BLE001
            logger.exception("reconcile error: %s", exc)
        time.sleep(max(1, poll_interval_sec))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true",
                        help="Run a single reconcile (stuck inflight + one sweep) and exit.")
    parser.add_argument("--poll-interval-sec", type=int, default=DEFAULT_POLL_INTERVAL_SEC)
    parser.add_argument("--send-timeout-sec", type=int, default=DEFAULT_SEND_TIMEOUT_SEC,
                        help="Backstop deadline for one outbound gate script run.")
    parser.add_argument("--check-inflight", metavar="SHA",
                        help="READ-ONLY: print the destination verdict for inflight/<SHA>.json "
                             "and exit. Changes nothing and posts nothing.")
    parser.add_argument("--recover-inflight", metavar="SHA",
                        help="Resolve inflight/<SHA>.json now (ignores the age gate): read the "
                             "destination, move it to completed/ or failed/, and report. "
                             "Never re-sends.")
    parser.add_argument("--thread-note", default="",
                        help="With --recover-inflight: exact text to post to the thread if "
                             "the send is recorded as NOT sent.")
    args = parser.parse_args()

    logger = setup_logging()
    ensure_dirs()

    if args.check_inflight:
        path = INFLIGHT_DIR / f"{args.check_inflight}.json"
        pending = load_json(path)
        verdict, info = verify_destination(pending, send_window_start(pending, time.time()), logger)
        print(json.dumps({"sha": args.check_inflight, "verdict": verdict, "info": info}, indent=2))
        return 0

    try:
        token = load_discord_token()
    except Exception as exc:  # noqa: BLE001
        logger.exception("token load failed: %s", exc)
        return 2

    if args.recover_inflight:
        path = INFLIGHT_DIR / f"{args.recover_inflight}.json"
        if not path.exists():
            print(json.dumps({"sha": args.recover_inflight, "outcome": "no such inflight entry"}))
            return 1
        outcome = recover_inflight_entry(path, logger, token, thread_note=args.thread_note)
        print(json.dumps({"sha": args.recover_inflight, "outcome": outcome}))
        return 0

    if args.once:
        processed = reconcile_once(logger, token, timeout_sec=args.send_timeout_sec)
        logger.info("reconcile complete; processed=%s", processed)
        return 0

    return run_forever(args.poll_interval_sec, logger, token, timeout_sec=args.send_timeout_sec)


if __name__ == "__main__":
    sys.exit(main())
