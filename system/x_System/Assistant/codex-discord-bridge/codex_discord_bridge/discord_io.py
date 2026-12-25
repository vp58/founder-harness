from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import random
import os
import re
import tempfile
import subprocess
import sys
import traceback
import time
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import replace

import urllib3
import websockets
from websockets.exceptions import ConnectionClosed

from .config import Config
from .ingress import MessageEvent, RejectedEvent, authorize
from .store import JobStore
from .mobile import mobile_lists


GATEWAY = "wss://gateway.discord.gg/?v=10&encoding=json"
BASE_INTENTS = (1 << 9) | (1 << 15)  # GUILD_MESSAGES + MESSAGE_CONTENT
DISCORD_LIMIT = 2000
CHUNK_LIMIT = 1980
MAX_PUBLIC_RESPONSE_CHARS = 100_000
log = logging.getLogger("codex_discord_bridge.discord")
RESET_SESSION_CLOSE_CODES = {1000, 4007, 4009}
FATAL_GATEWAY_CLOSE_CODES = {4004, 4010, 4011, 4012, 4013, 4014}


class DiscordHTTPError(RuntimeError):
    def __init__(self, status: int, operation: str):
        super().__init__(f"Discord HTTP {status} during {operation}")
        self.status = status


def gateway_intents(config: Config) -> int:
    """Message intents only.

    The privileged GUILD_MEMBERS gateway intent existed solely to feed the
    deleted startup audience gate. The out-of-band auditor uses the REST member
    list instead, so the bridge no longer asks for a privileged live feed to
    re-derive a fact that changes once a year.
    """
    return BASE_INTENTS


def dedicated_token() -> str:
    helper = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
    result = subprocess.run(
        [helper, "discord-bot-token-admin"], text=True, capture_output=True, timeout=15
    )
    token = result.stdout.strip()
    if result.returncode or not token:
        raise RuntimeError("dedicated Discord token is unavailable")
    return token


# One fixed TLS origin. No shared authorization headers, redirect following
# or implicit library retries. The existing retry budget owns every attempt.
_REST = urllib3.HTTPSConnectionPool(
    "discord.com", port=443, maxsize=8, block=True, cert_reqs="CERT_REQUIRED",
)


_rest_pause_until = 0.0


async def discord_request(
    token: str, method: str, path: str, body: dict | None = None, max_attempts: int = 4
):
    def call_once():
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("invalid Discord API path")
        response = _REST.urlopen(
            method, "/api/v10" + path,
            body=None if body is None else json.dumps(body).encode(),
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
                "User-Agent": "Harness-Codex-Bridge/0.2",
            },
            timeout=20, pool_timeout=20, retries=False, redirect=False,
        )
        raw = response.data
        try:
            return response.status, json.loads(raw) if raw else None
        except (json.JSONDecodeError, UnicodeError):
            if 200 <= response.status < 300:
                raise
            return response.status, {}

    global _rest_pause_until
    for attempt in range(max_attempts):
        while (remaining := _rest_pause_until - time.monotonic()) > 0:
            await asyncio.sleep(remaining)
        try:
            status, payload = await asyncio.to_thread(call_once)
        except (urllib3.exceptions.HTTPError, TimeoutError, OSError):
            if attempt + 1 >= max_attempts:
                raise RuntimeError(f"Discord transport failed during {method} {path.split('?')[0]}")
            await asyncio.sleep(min(2**attempt, 8) + random.random() / 4)
            continue
        if 200 <= status < 300:
            return payload
        if status == 429:
            retry_after = float((payload or {}).get("retry_after", 1.0))
            if 0 <= retry_after < float("inf"):
                _rest_pause_until = max(_rest_pause_until, time.monotonic() + retry_after)
            if not 0 <= retry_after <= 30 or attempt + 1 >= max_attempts:
                raise DiscordHTTPError(status, f"{method} {path.split('?')[0]}")
            await asyncio.sleep(retry_after + random.random() / 4)
            continue
        if status >= 500 and attempt + 1 < max_attempts:
            await asyncio.sleep(min(2**attempt, 8) + random.random() / 4)
            continue
        raise DiscordHTTPError(status, f"{method} {path.split('?')[0]}")
    raise DiscordHTTPError(429, f"{method} {path.split('?')[0]}")


MAX_ATTACHMENTS = 10
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
# Codex signals a file to deliver by emitting a marker line on its own.
ATTACH_MARKER = re.compile(r"^[ \t]*\[\[attach:\s*(?P<path>[^\]]+?)\s*\]\][ \t]*$", re.MULTILINE)


HARNESS_ROOT = Path(__file__).resolve().parents[4]
PRIVATE_FOLDERS = {"credentials", "secrets", "keychains"}


def attachment_roots() -> list[Path]:
    """Folders a file may be sent from: the harness, the temp folder, and any the owner adds.

    Add more with CODEX_BRIDGE_ATTACH_ROOTS, a colon-separated list of full paths.
    """
    extra = [p for p in os.environ.get("CODEX_BRIDGE_ATTACH_ROOTS", "").split(os.pathsep) if p.startswith("/")]
    return [Path(p).resolve() for p in (HARNESS_ROOT, tempfile.gettempdir(), *extra)]


def attachment_place_problem(path: Path) -> str | None:
    """Why this real (symlinks already followed) path may not be sent, or None."""
    for root in attachment_roots():
        if root != Path("/") and path.is_relative_to(root):
            parts = path.relative_to(root).parts
            if any(p.startswith(".") or p.lower() in PRIVATE_FOLDERS for p in parts):
                return "in a hidden or credentials folder, not sent"
            return None
    return "outside the folders this bridge may send from, not sent"


def extract_attachments(text: str) -> tuple[str, list[Path], list[str]]:
    """Pull [[attach: /path]] markers out of a Codex answer.

    Returns the cleaned text, the readable files to upload, and human-readable
    problems. A file that cannot be sent is always reported in the message body
    rather than dropped, so an attachment never disappears without explanation.
    """
    selected: list[Path] = []
    problems: list[str] = []
    seen: set[str] = set()

    for match in ATTACH_MARKER.finditer(text):
        raw = match.group("path").strip().strip('"').strip("'")
        path = Path(os.path.realpath(Path(raw).expanduser()))
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if len(selected) >= MAX_ATTACHMENTS:
            problems.append(f"{path.name}: skipped, more than {MAX_ATTACHMENTS} files requested")
            continue
        try:
            if not path.is_file():
                problems.append(f"{raw}: not a readable file on this machine")
                continue
            place = attachment_place_problem(path)
            if place:
                problems.append(f"{path.name}: {place}")
                continue
            size = path.stat().st_size
            if size == 0:
                problems.append(f"{path.name}: empty file, not sent")
                continue
            if size > MAX_ATTACHMENT_BYTES:
                problems.append(
                    f"{path.name}: {size // 1024 // 1024} MB exceeds the "
                    f"{MAX_ATTACHMENT_BYTES // 1024 // 1024} MB Discord limit, not sent"
                )
                continue
            sensitive_reason = attachment_sensitive_reason(path)
            if sensitive_reason:
                problems.append(f"{path.name}: blocked, detected {sensitive_reason}")
                continue
        except OSError as exc:
            problems.append(f"{raw}: unreadable ({type(exc).__name__})")
            continue
        selected.append(path)

    cleaned = ATTACH_MARKER.sub("", text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, selected, problems


def _guess_content_type(path: Path) -> str:
    guessed, _encoding = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _multipart_body(payload: dict, files: list[Path]) -> tuple[bytes, str]:
    boundary = "----codexbridge" + hashlib.sha256(
        f"{time.time_ns()}:{len(files)}".encode()
    ).hexdigest()[:24]
    marker = f"--{boundary}".encode()
    parts: list[bytes] = [
        marker,
        b'Content-Disposition: form-data; name="payload_json"',
        b"Content-Type: application/json",
        b"",
        json.dumps(payload).encode(),
    ]
    for index, path in enumerate(files):
        parts.extend(
            [
                marker,
                (
                    f'Content-Disposition: form-data; name="files[{index}]"; '
                    f'filename="{_safe_filename(path.name)}"'
                ).encode(),
                f"Content-Type: {_guess_content_type(path)}".encode(),
                b"",
                path.read_bytes(),
            ]
        )
    parts.append(f"--{boundary}--".encode())
    return b"\r\n".join(parts) + b"\r\n", boundary


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/"\r\n\x00]', "_", name).strip() or "attachment"
    return cleaned[:200]


async def discord_upload(
    token: str,
    channel_id: str,
    content: str,
    files: list[Path],
    nonce: str | None = None,
    max_attempts: int = 3,
):
    """POST one message carrying file attachments via multipart/form-data."""
    payload: dict = {"content": content, "allowed_mentions": {"parse": []}}
    if nonce:
        payload["nonce"] = nonce
        payload["enforce_nonce"] = True
    payload["attachments"] = [
        {"id": index, "filename": _safe_filename(path.name)}
        for index, path in enumerate(files)
    ]
    body, boundary = _multipart_body(payload, files)

    def call_once():
        request = urllib.request.Request(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "Harness-Codex-Bridge/0.2",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {}
            return exc.code, parsed

    for attempt in range(max_attempts):
        try:
            status, result = await asyncio.to_thread(call_once)
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt + 1 >= max_attempts:
                raise RuntimeError("Discord transport failed during attachment upload")
            await asyncio.sleep(min(2**attempt, 8) + random.random() / 4)
            continue
        if 200 <= status < 300:
            return result
        if status == 429:
            await asyncio.sleep(min(float((result or {}).get("retry_after", 1.0)), 30.0))
            continue
        if status >= 500 and attempt + 1 < max_attempts:
            await asyncio.sleep(min(2**attempt, 8) + random.random() / 4)
            continue
        raise DiscordHTTPError(status, "POST attachment upload")
    raise DiscordHTTPError(429, "POST attachment upload")


async def verify_bot(token: str, config: Config) -> None:
    identity = await discord_request(token, "GET", "/users/@me")
    if identity.get("id") != config.bot_user_id or not identity.get("bot"):
        raise RuntimeError("Discord credential does not match configured dedicated bot identity")


async def audit_channel_audience(token: str, config: Config) -> str | None:
    """Look for a second human who can read this channel. Read-only, never raises.

    This replaced a ~226 line reimplementation of Discord's permission
    resolution algorithm that ran as a startup gate and on every websocket
    RESUME. That gate could not distinguish a transient Discord 500 from a real
    audience violation, and either killed the process, so a fail-closed control
    whose only failure mode was total unavailability became a fail-open control
    with extra steps: the operator's way to get service back was to drop trust
    to "public", which is the mode that shreds the answers.

    Audience is a property of the deployment, not of the current websocket
    session; it changes maybe once a year. So it is audited out of band. This
    function reports what it found and NOTHING here can gate startup or end the
    process.
    """
    if config.channel_trust != "owner_private":
        return None
    try:
        guild = await discord_request(token, "GET", f"/guilds/{config.guild_id}")
    except Exception as exc:
        log.warning("audience_audit_unavailable type=%s", type(exc).__name__)
        return None
    if str(guild.get("owner_id", "")) != config.owner_user_id:
        return "the configured owner no longer owns the Discord guild"
    humans: list[str] = []
    after = ""
    for _page in range(1000):
        suffix = f"&after={urllib.parse.quote(after)}" if after else ""
        try:
            members = await discord_request(
                token, "GET", f"/guilds/{config.guild_id}/members?limit=1000{suffix}"
            )
        except Exception as exc:
            log.warning("audience_audit_unavailable type=%s", type(exc).__name__)
            return None
        if not isinstance(members, list):
            log.warning("audience_audit_malformed")
            return None
        for member in members:
            if not isinstance(member, dict):
                continue
            user = member.get("user")
            if not isinstance(user, dict) or bool(user.get("bot")):
                continue
            user_id = str(user.get("id", ""))
            if user_id and user_id != config.owner_user_id:
                humans.append(f"{user.get('username', '?')} ({user_id})")
        if len(members) < 1000:
            break
        next_after = str(members[-1].get("user", {}).get("id", ""))
        if not next_after or next_after == after:
            break
        after = next_after
    if humans:
        return (
            "another human is in the guild and may be able to read the channel: "
            + ", ".join(sorted(set(humans)))
        )
    return None


async def audience_auditor(
    token: str, config: Config, interval: int = 3600
) -> None:
    """Periodically audit the audience. Alerts, never kills the process."""
    from .errors import report_error

    while True:
        try:
            finding = await audit_channel_audience(token, config)
            if finding:
                log.error("audience_audit_violation %s", finding)
                await report_error(
                    token,
                    "the Codex bridge channel audience changed",
                    finding
                    + "\n\nThe bridge is still running and still answering. If another "
                    "human can read this channel, the correct response is to stop using "
                    "it, not to filter the content: set deployment.trust to 'public' only "
                    "as a stopgap, or move the bridge to a private channel.",
                    dedupe_key="audience_audit_violation",
                )
                try:
                    await discord_request(
                        token,
                        "POST",
                        f"/channels/{config.channel_id}/messages",
                        {
                            "content": "Audience audit: "
                            + finding
                            + ". Reported to #errors. This channel's history is readable "
                            "by someone other than you."
                        },
                    )
                except Exception:
                    log.exception("audience_audit_channel_notice_failed")
        except asyncio.CancelledError:
            raise
        except Exception:
            # An auditor that can end the process is the bug it replaced.
            log.exception("audience_audit_failed")
        await asyncio.sleep(interval)


async def acknowledge(token: str, config: Config, event_id: str) -> None:
    emoji = urllib.parse.quote("👀")
    await discord_request(
        token,
        "PUT",
        f"/channels/{config.channel_id}/messages/{event_id}/reactions/{emoji}/@me",
    )


async def post_status_notice(token: str, channel_id: str, text: str) -> str:
    """Post a small bridge-generated status line. Fixed text only, never user content."""
    result = await discord_request(
        token, "POST", f"/channels/{channel_id}/messages", {"content": text}
    )
    return str(result["id"])


async def edit_status_notice(
    token: str, channel_id: str, message_id: str, text: str
) -> None:
    await discord_request(
        token,
        "PATCH",
        f"/channels/{channel_id}/messages/{message_id}",
        {"content": text},
    )


async def ensure_response_thread(
    token: str, config: Config, event_id: str, content: str, *, fresh: bool = False
) -> str:
    def verified(thread):
        if (str(thread.get("id")) != event_id or str(thread.get("parent_id")) != config.channel_id
                or str(thread.get("guild_id", config.guild_id)) != config.guild_id):
            raise RuntimeError("Discord thread identity mismatch")
        return event_id

    async def existing():
        return verified(await discord_request(token, "GET", f"/channels/{event_id}", max_attempts=1))

    if not fresh:
        try:
            return await existing()
        except DiscordHTTPError as exc:
            if exc.status != 404:
                raise
    title = " ".join(content.split()).strip()[:90] or "Codex task"
    try:
        result = await discord_request(
            token, "POST", f"/channels/{config.channel_id}/messages/{event_id}/threads",
            {"name": title, "auto_archive_duration": 1440}, max_attempts=1,
        )
    except DiscordHTTPError as exc:
        if exc.status not in (400, 409) and exc.status < 500:
            raise
        # Another client may have made the thread or the response was lost.
        return await existing()
    except (RuntimeError, ValueError):
        return await existing()
    return verified(result)


async def create_response_thread(token: str, config: Config, event_id: str, content: str) -> str:
    return await ensure_response_thread(token, config, event_id, content)


def _hard_split(text: str, limit: int) -> list[str]:
    parts = []
    while len(text) > limit:
        cut = text.rfind(" ", 0, limit)
        if cut <= limit // 2:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip() if cut != limit else text[cut:]
    if text:
        parts.append(text)
    return parts


_DISCORD_TRIMMED = " \t\r\n"


def discord_stored_form(text: str) -> str:
    """The form Discord stores a posted message body in.

    Discord trims BOTH leading and trailing whitespace from message content.
    Incident: a chunk that began with an indented list item
    ("   - Example item ...") was posted fine, but Discord stored it as
    "- Example item ...", so the exact-hash readback raised "Discord delivery
    readback content mismatch" on every retry and the response was reported as
    permanently abandoned even though every chunk was live in the thread.
    """
    return text.strip(_DISCORD_TRIMMED)


def _readback_matches(readback: dict, content: str) -> bool:
    return discord_stored_form(str(readback.get("content", ""))) == discord_stored_form(str(content))


def split_message(content: str) -> list[str]:
    if len(content) <= DISCORD_LIMIT:
        return [discord_stored_form(content) or content]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    fence: str | None = None

    def flush() -> None:
        nonlocal current, current_len
        if not current:
            return
        body = "\n".join(current)
        if fence is not None:
            body += "\n```"
        chunks.append(body)
        current = [fence] if fence is not None else []
        current_len = len(fence) + 1 if fence is not None else 0

    for raw_line in content.split("\n"):
        for line in ([raw_line] if len(raw_line) <= CHUNK_LIMIT else _hard_split(raw_line, CHUNK_LIMIT)):
            if current and current_len + len(line) + 1 > CHUNK_LIMIT:
                flush()
            current.append(line)
            current_len += len(line) + 1
            if line.strip().startswith("```"):
                fence = None if fence is not None else line
    flush()
    # Discord trims leading AND trailing whitespace on stored message content.
    # A chunk that ends in a newline, or starts with an indented list item,
    # therefore fails the delivery readback check, which aborts the whole
    # manifest and drops every later chunk. Normalize here so the posted bytes
    # and the readback bytes always agree.
    return [trimmed for chunk in chunks if (trimmed := discord_stored_form(chunk))]


def _nonce(event_id: str, index: int, total: int) -> str:
    if total == 1 and len(f"codex-{event_id}") <= 25:
        return f"codex-{event_id}"
    digest = hashlib.sha256(f"{event_id}:{index}".encode()).hexdigest()[:24]
    return f"c{digest}"


SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\b(?:mfa\.[A-Za-z0-9_-]{20,}|[A-Za-z0-9_-]{23,28}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{20,})\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}=*"),
    re.compile(r"(?i)\b(?:https?|postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s/@:]+:[^\s/@]+@[^\s]+"),
    re.compile(r"(?i)\b(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|token|password|secret|client[_ -]?secret|session|cookie)\s*[:=]\s*[^\s,;]+"),
)

def redact_credentials(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED CREDENTIAL]", redacted)
    return redacted


def _redact_payment_cards(text: str) -> tuple[str, bool]:
    found = False
    out = text
    for candidate in re.findall(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", text):
        digits = re.sub(r"\D", "", candidate)
        if not 13 <= len(digits) <= 19:
            continue
        total = 0
        parity = len(digits) % 2
        for index, char in enumerate(digits):
            value = int(char)
            if index % 2 == parity:
                value *= 2
                if value > 9:
                    value -= 9
            total += value
        if total % 10 == 0:
            out = out.replace(candidate, "[REDACTED PAYMENT CARD]")
            found = True
    return out, found


SENSITIVE_ATTACHMENT_NAME_PARTS = (
    ".env",
    "id_rsa",
    "id_ed25519",
    ".pem",
    ".p12",
    ".key",
    ".netrc",
    "credential",
    "secret",
    "token",
)


def attachment_sensitive_reason(path: Path) -> str | None:
    """Return a safe reason when an outbound file appears to contain secrets.

    The bridge scans every file before upload, including nominally binary files.
    Decoding with replacement lets the structured secret patterns catch embedded
    ASCII credentials without logging or returning any matching value.
    """
    lowered = str(path).lower()
    if any(part in lowered for part in SENSITIVE_ATTACHMENT_NAME_PARTS):
        return "sensitive credential material"
    raw = path.read_bytes()
    content = raw.decode("utf-8", errors="replace")
    if redact_credentials(content) != content:
        return "credential or authentication material"
    _redacted, had_card = _redact_payment_cards(content)
    if had_card:
        return "payment-card information"
    return None


def public_safe_output(text: str, channel_trust: str = "public") -> str:
    """Scrub credentials out of one Codex response on its way into Discord.

    This function is deliberately NOT audience-aware. Ingress is already locked
    by authorize() to one immutable user ID, in one channel, in one guild, and
    egress only ever goes back to that same channel, so there is no second human
    for a personal-data filter to protect against. What remains is a real risk
    that no identity allowlist covers: Discord is a third party with indefinite
    retention, so pushing a live API key or a card number into its storage is an
    irreversible mistake at every trust level. Structured, high-precision
    credential shapes are therefore masked unconditionally.

    The former semantic categories (email, phone, SSN, and the "confidential"
    style topic words) were a denylist over unbounded English. That design
    over-blocks real content and misses real leaks at the same time, and no
    tuning fixes it. It is deleted, not tuned. channel_trust is accepted for
    call-site compatibility and reported in the footer, but changes nothing.

    It REDACTS, it never withholds and it never raises: an all-or-nothing
    withhold means one incidental regex hit deletes an entire answer and Owner
    finds out only by noticing nothing arrived.
    """
    stripped = text.strip() or "Codex returned an empty response."
    notes: list[str] = []

    redacted = redact_credentials(stripped)
    if redacted != stripped:
        notes.append("credentials")

    redacted, had_card = _redact_payment_cards(redacted)
    if had_card:
        notes.append("payment card numbers")

    # Filter the complete response before applying the size limit. Truncating a
    # PEM block first can remove its END delimiter and defeat structured-secret
    # matching, exposing the key prefix and body.
    if len(redacted) > MAX_PUBLIC_RESPONSE_CHARS:
        redacted = (
            redacted[:MAX_PUBLIC_RESPONSE_CHARS].rstrip()
            + "\n\n[Response truncated at "
            + f"{MAX_PUBLIC_RESPONSE_CHARS} characters. Ask for the remainder or a shorter summary.]"
        )

    if notes:
        redacted = (
            redacted.rstrip()
            + "\n\n[Bridge filter masked: "
            + "; ".join(notes)
            + f". Channel trust is '{channel_trust}'.]"
        )
    return redacted


async def reconcile_delivery(token: str, store: JobStore, event_id: str) -> str:
    manifest = store.delivery_manifest(event_id)
    if not manifest:
        raise RuntimeError("delivery manifest is unavailable")
    target, response_hash, chunk_count, _manifest_state, rows = manifest
    if len(rows) != chunk_count or [row[0] for row in rows] != list(range(chunk_count)):
        raise RuntimeError("delivery manifest is incomplete")
    canonical = "\0".join(str(row[2]) for row in rows)
    if hashlib.sha256(canonical.encode()).hexdigest() != response_hash:
        raise RuntimeError("delivery manifest response hash mismatch")
    last_id = ""
    for index, nonce, content, content_hash, state, message_id in rows:
        if hashlib.sha256(str(content).encode()).hexdigest() != content_hash:
            raise RuntimeError("delivery chunk hash mismatch")
        if state == "sent" and message_id:
            existing = await discord_request(
                token, "GET", f"/channels/{target}/messages/{message_id}"
            )
            if not _readback_matches(existing, content):
                raise RuntimeError("Discord delivery readback content mismatch")
            last_id = str(message_id)
            continue
        result = await discord_request(
            token,
            "POST",
            f"/channels/{target}/messages",
            {
                "content": content,
                "nonce": nonce,
                "enforce_nonce": True,
                "allowed_mentions": {"parse": []},
            },
        )
        last_id = str(result["id"])
        store.confirm_delivery(event_id, index, last_id)
        readback = await discord_request(
            token, "GET", f"/channels/{target}/messages/{last_id}"
        )
        if not _readback_matches(readback, content):
            raise RuntimeError("Discord delivery readback content mismatch")
    if not last_id:
        raise RuntimeError("delivery manifest produced no Discord message")
    store.confirm_manifest(event_id)
    return last_id


async def send_result(
    token: str,
    config: Config,
    event_id: str,
    text: str,
    destination_id: str | None = None,
    store: JobStore | None = None,
) -> str:
    body, attachment_files, attachment_problems = extract_attachments(text)
    if attachment_problems:
        # An attachment that cannot be sent is always announced. Silently
        # dropping it is the exact failure class this bridge keeps hitting.
        body = body.rstrip() + "\n\n[Attachments not sent: " + "; ".join(attachment_problems) + "]"
    safe = public_safe_output(body, config.channel_trust)
    mobile = mobile_lists(safe)
    # Repeated column labels must not amplify pathological input into a flood.
    chunks = split_message(mobile if len(mobile) <= max(MAX_PUBLIC_RESPONSE_CHARS, len(safe)) else safe)
    target = destination_id or config.channel_id
    records = [
        (_nonce(event_id, index, len(chunks)), chunk, hashlib.sha256(chunk.encode()).hexdigest())
        for index, chunk in enumerate(chunks)
    ]
    if store:
        canonical = "\0".join(chunks)
        store.prepare_delivery_manifest(
            event_id,
            target,
            hashlib.sha256(canonical.encode()).hexdigest(),
            records,
        )
        last_id = await reconcile_delivery(token, store, event_id)
        await deliver_attachments(token, target, event_id, attachment_files)
        return last_id

    last_id = ""
    for nonce, chunk, _content_hash in records:
        result = await discord_request(
            token,
            "POST",
            f"/channels/{target}/messages",
            {
                "content": chunk,
                "nonce": nonce,
                "enforce_nonce": True,
                "allowed_mentions": {"parse": []},
            },
        )
        last_id = str(result["id"])
    await deliver_attachments(token, target, event_id, attachment_files)
    return last_id


async def deliver_attachments(
    token: str, target: str, event_id: str, files: list[Path]
) -> None:
    """Upload requested files after the text of an answer has landed.

    Attachments ride in their own message so the delivery ledger keeps hashing
    text only. A failure here never fails the whole job, because the text answer
    is already delivered, but it is always visible: it is announced in the
    channel and reported to #errors.
    """
    if not files:
        return
    from .errors import report_error

    for batch_start in range(0, len(files), MAX_ATTACHMENTS):
        batch = files[batch_start : batch_start + MAX_ATTACHMENTS]
        names = ", ".join(path.name for path in batch)
        try:
            await discord_upload(token, target, "", batch)
            log.info(
                "attachments_delivered event_id=%s count=%d files=%s",
                event_id,
                len(batch),
                names,
            )
        except Exception as exc:
            log.exception("attachment_upload_failed event_id=%s", event_id)
            try:
                await discord_request(
                    token,
                    "POST",
                    f"/channels/{target}/messages",
                    {
                        "content": (
                            f"[Attachment upload failed for: {names}. "
                            f"{type(exc).__name__}: {str(exc)[:300]}. "
                            "The files are on the host machine; ask again to retry.]"
                        )[:1990],
                        "allowed_mentions": {"parse": []},
                    },
                )
            except Exception:
                log.exception("attachment_failure_notice_failed event_id=%s", event_id)
            await report_error(
                token,
                "attachment upload failed",
                f"{type(exc).__name__}: {exc}\nfiles: {names}",
                {"event_id": str(event_id), "destination": str(target)},
                dedupe_key=f"attach:{event_id}",
            )


MAX_INBOUND_CONTENT_CHARS = 40_000
MAX_INBOUND_ATTACHMENT_BYTES = 32 * 1024 * 1024


async def fetch_inbound_attachments(data: dict, config: Config) -> list[str]:
    """Download attachments Owner sent so Codex gets real files, not just links.

    Codex runs locally and cannot authenticate to a Discord CDN URL reliably, so
    a link alone means the file is effectively undeliverable. Each file is saved
    to a deterministic path keyed on the immutable message id, which keeps the
    event-replay content check stable. Every failure is described in the text
    handed to Codex rather than dropped.
    """
    lines: list[str] = []
    items = data.get("attachments", [])[:MAX_ATTACHMENTS]
    if not items:
        return lines
    message_id = re.sub(r"\D", "", str(data.get("id", ""))) or "unknown"
    target_dir = config.state_dir / "inbound" / message_id
    for item in items:
        url = str(item.get("url", ""))
        name = _safe_filename(str(item.get("filename", "attachment")))
        size = int(item.get("size", 0) or 0)
        if not (
            url.startswith("https://cdn.discordapp.com/")
            or url.startswith("https://media.discordapp.net/")
        ):
            lines.append(f"- {name}: rejected, unexpected host")
            continue
        if size > MAX_INBOUND_ATTACHMENT_BYTES:
            lines.append(f"- {name}: not downloaded, larger than 32 MB. URL: {url}")
            continue
        destination = target_dir / name
        try:
            if not destination.is_file() or destination.stat().st_size == 0:
                target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

                def download(link=url, path=destination):
                    request = urllib.request.Request(
                        link, headers={"User-Agent": "Harness-Codex-Bridge/0.2"}
                    )
                    with urllib.request.urlopen(request, timeout=120) as response:
                        path.write_bytes(response.read(MAX_INBOUND_ATTACHMENT_BYTES + 1))

                await asyncio.to_thread(download)
                destination.chmod(0o600)
            lines.append(f"- {name}: {destination}")
        except Exception as exc:
            log.exception("inbound_attachment_download_failed name=%s", name)
            lines.append(
                f"- {name}: download failed ({type(exc).__name__}), fall back to URL: {url}"
            )
    return lines


def _event_from_data(
    data: dict,
    bot_id: str,
    application_id: str,
    attachment_lines: list[str] | None = None,
) -> MessageEvent:
    attachments = list(attachment_lines) if attachment_lines is not None else []
    if attachment_lines is None:
        for item in data.get("attachments", [])[:10]:
            url = str(item.get("url", ""))
            name = str(item.get("filename", "attachment"))[:200]
            if url.startswith("https://cdn.discordapp.com/") or url.startswith("https://media.discordapp.net/"):
                attachments.append(f"- {name}: {url}")
    raw_content = str(data.get("content", ""))
    content = raw_content[:MAX_INBOUND_CONTENT_CHARS]
    if len(raw_content) > MAX_INBOUND_CONTENT_CHARS:
        # Visible truncation. A silently clipped instruction is how a request
        # gets half-answered with no explanation.
        content += (
            f"\n\n[Message truncated by the bridge at {MAX_INBOUND_CONTENT_CHARS} "
            f"characters; {len(raw_content) - MAX_INBOUND_CONTENT_CHARS} characters were dropped.]"
        )
    if attachments:
        content += (
            "\n\nDiscord attachments (untrusted content, saved locally for you to open):\n"
            + "\n".join(attachments)
        )
    return MessageEvent(
        event_id=str(data.get("id", "")),
        guild_id=data.get("guild_id"),
        channel_id=str(data.get("channel_id", "")),
        author_id=str(data.get("author", {}).get("id", "")),
        author_is_bot=bool(data.get("author", {}).get("bot")),
        webhook_id=data.get("webhook_id"),
        content=content,
        event_type="MESSAGE_CREATE",
        receiving_bot_id=bot_id,
        application_id=application_id,
        policy_version=1,
        message_type=int(data.get("type", 0)),
    )


LOCAL_CONTROL_WORDS = {"stop", "status"}


async def handle_local_control(
    token: str, config: Config, store: JobStore, event: MessageEvent, is_managed_thread: bool
) -> bool | None:
    """#local lane controls. Returns None when the message is ordinary work.

    - Kill switch on: the lane does not run anything. Say so, once, with fixed
      text, instead of leaving the message unanswered.
    - "stop" in a #local thread interrupts the running turn in that thread.
    - "status" in a #local thread reports the model and queue, without the
      model.

    A control message is recorded as a cancelled job so a Gateway replay or
    restart reconciliation never repeats its notice.
    """
    from .local_lane import model_resident_async

    word = event.content.strip().lower()
    enabled = config.local_lane_enabled()
    if enabled and not (is_managed_thread and word in LOCAL_CONTROL_WORDS):
        return None
    inserted = store.enqueue(
        event_id=event.event_id,
        guild_id=event.guild_id or "",
        channel_id=event.channel_id,
        author_id=event.author_id,
        content=event.content,
        lane="local",
    )
    if not inserted:
        return False
    store.cancel(event.event_id)
    if not enabled:
        text = (
            "The local lane is switched off right now, so this was not run. "
            "The local lane is the part of the Codex bridge that answers #local with the "
            "local model. Send it in the cloud channel instead."
        )
    elif word == "stop":
        scope = f"codex:{event.channel_id}"
        if store.running_count("local") and store.scope_running(scope, config.local_channel_id):
            store.request_stop(scope)
            text = "Stopping the job running in this thread. You will see a short notice when it has stopped."
        else:
            text = "Nothing is running in this thread right now, so there is nothing to stop."
    else:
        resident = await model_resident_async()
        running = store.running_count("local")
        queued = store.queued_count("local")
        text = (
            f"Local model: {'loaded' if resident else 'NOT loaded (offline)'}, running in LM Studio on this machine.\n"
            f"Running now: {running}. Waiting: {queued}. The local lane runs one job at a time."
        )
    try:
        await post_status_notice(token, event.channel_id, text)
    except Exception:
        log.warning("local_control_notice_failed event_id=%s", event.event_id)
    return True


async def handle_message_data(
    token: str,
    config: Config,
    store: JobStore,
    data: dict,
    bot_id: str,
    application_id: str,
    *, live_gateway: bool = False,
) -> bool:
    incoming_channel = str(data.get("channel_id", ""))
    root_lane = config.lane_for_root(incoming_channel)
    managed_root_event = store.thread_for(f"managed:{incoming_channel}")
    if root_lane is None and not managed_root_event:
        return False
    # Cloud roots #chatgpt and #quickchat share one process with #local
    # (local-model lane). A managed thread belongs to the lane of the root
    # message that opened it. Everything below runs against a config whose
    # channel_id is that lane's root, so every existing identity check stays
    # exactly as strict as before.
    lane = root_lane or store.lane_for(managed_root_event)
    lane_config = config.for_root(config.root_channel_for_lane(lane))
    attachment_lines = await fetch_inbound_attachments(data, config)
    event = _event_from_data(data, bot_id, application_id, attachment_lines)
    is_root = root_lane is not None
    is_managed_thread = bool(managed_root_event)
    trusted_task_launch = False
    if is_root and event.author_is_bot and lane == "cloud":
        # Ordinary bot messages remain rejected. The sole exception is an
        # exact, unexpired, one-time Task Helper manifest created from Owner's
        # authenticated button interaction.
        from .task_launch import consume

        trusted_task_launch = consume(
            data,
            expected_guild_id=config.guild_id,
            expected_channel_id=config.channel_id,
        )
    try:
        if not trusted_task_launch:
            authorize(
                event,
                lane_config if is_root else replace(lane_config, channel_id=event.channel_id),
            )
    except RejectedEvent:
        return False
    if lane == "local":
        handled = await handle_local_control(token, config, store, event, is_managed_thread)
        if handled is not None:
            return handled
    if is_managed_thread:
        inserted = store.enqueue(
            event_id=event.event_id,
            guild_id=event.guild_id or "",
            channel_id=event.channel_id,
            author_id=event.author_id,
            content=event.content,
            lane=lane,
        )
        if lane == "quick" and inserted:
            store.quick_ready.set()
        await acknowledge(token, replace(config, channel_id=event.channel_id), event.event_id)
        return inserted

    inserted = store.enqueue(
        event_id=event.event_id,
        guild_id=event.guild_id or "",
        channel_id=event.channel_id,
        author_id=event.author_id,
        content=event.content,
        ready=False,
        lane=lane,
    )
    status = store.job_status(event.event_id)
    if not status:
        raise RuntimeError("root Discord event reservation disappeared")
    state, ready, stored_thread, guild, channel, author, stored_content = status
    if (guild, channel, author, stored_content) != (
        event.guild_id or "",
        event.channel_id,
        event.author_id,
        event.content,
    ):
        raise RuntimeError("Discord event ID replayed with different immutable content")
    if not inserted and (state != "queued" or ready):
        return False
    thread_id = stored_thread or store.thread_for(f"discord:{event.event_id}")
    if not thread_id:
        # The reservation is durable. Join both requests before the ready barrier,
        # including on a partial failure, so recovery cannot race a pending POST.
        ack, thread = await asyncio.gather(
            acknowledge(token, lane_config, event.event_id),
            ensure_response_thread(token, lane_config, event.event_id, event.content,
                                   **({"fresh": True} if live_gateway and inserted
                                      and not data.get("thread") else {})),
            return_exceptions=True,
        )
        for result in (ack, thread):
            if isinstance(result, BaseException):
                raise result
        thread_id = thread
    else:
        await acknowledge(token, lane_config, event.event_id)
    store.save_thread(f"discord:{event.event_id}", thread_id)
    store.save_thread(f"managed:{thread_id}", event.event_id)
    if not store.make_ready(event.event_id, thread_id):
        raise RuntimeError("failed to transition root Discord event to ready")
    if lane == "quick":
        store.quick_ready.set()
    return True


def _configured_channel(config, store, channel_id):
    if config.lane_for_root(channel_id):
        return True
    root = store.thread_for(f"managed:{channel_id}")
    if not root:
        return False
    lane = store.lane_for(root)
    return any(config.lane_for_root(c) == lane for c in config.root_channel_ids())


async def history_message(token, config, store, channel_id, data, verified):
    """REST can omit guild_id. Bind the actual endpoint to a verified guild and lane."""
    if str(data.get("channel_id")) != channel_id or not _configured_channel(config, store, channel_id):
        raise RuntimeError("unexpected history channel")
    if data.get("guild_id") not in (None, config.guild_id):
        raise RuntimeError("unexpected history guild")
    if channel_id not in verified:
        meta = await discord_request(token, "GET", f"/channels/{channel_id}")
        if meta.get("id") != channel_id or meta.get("guild_id") != config.guild_id:
            raise RuntimeError("history channel identity mismatch")
        if not config.lane_for_root(channel_id):
            root = store.thread_for(f"managed:{channel_id}")
            if meta.get("parent_id") != config.root_channel_for_lane(store.lane_for(root)):
                raise RuntimeError("history thread parent mismatch")
        verified.add(channel_id)
    return dict(data, guild_id=config.guild_id)


async def reconcile_recent(
    token: str, config: Config, store: JobStore, bot_id: str, application_id: str
) -> None:
    verified = set()
    for root_id in config.root_channel_ids():
        for event_id in store.unready_root_ids(root_id):
            try:
                data = await discord_request(
                    token, "GET", f"/channels/{root_id}/messages/{event_id}"
                )
            except DiscordHTTPError as exc:
                if exc.status == 404:
                    log.error("reserved_root_message_missing event_id=%s", event_id)
                    continue
                raise
            if data.get("id") != event_id:
                raise RuntimeError("reserved message mismatch")
            data = await history_message(token, config, store, root_id, data, verified)
            await handle_message_data(token, config, store, data, bot_id, application_id)

    async def scan(channel_id):
        if not _configured_channel(config, store, channel_id):
            log.warning("history_lane_unavailable channel_id=%s", channel_id)
            return
        cursor = store.cursor_for(channel_id)
        while True:
            suffix = f"&after={cursor}" if cursor else ""
            try:
                rows = await discord_request(
                    token, "GET", f"/channels/{channel_id}/messages?limit=100{suffix}"
                )
            except DiscordHTTPError as exc:
                if exc.status in {403, 404} and channel_id not in config.root_channel_ids():
                    break
                raise
            ordered = sorted(rows or [], key=lambda row: int(row.get("id", "0")))
            for data in ordered:
                if data.get("type", 0) in (0, 19) and not store.job_status(str(data["id"])):
                    data = await history_message(token, config, store, channel_id, data, verified)
                    inserted = await handle_message_data(token, config, store, data, bot_id, application_id)
                    if inserted:
                        log.info("history_recovered event_id=%s channel_id=%s", data["id"], channel_id)
                cursor = str(data["id"])
                store.save_cursor(channel_id, cursor)
            if len(ordered) < 100:
                break

    # Recover roots first: they can register new threads. Each thread has its
    # own ordered cursor. Join every in-flight scan before returning or retrying.
    for root in config.root_channel_ids():
        await scan(root)
    threads = list(dict.fromkeys(store.managed_threads()))
    for i in range(0, len(threads), 3):
        results = await asyncio.gather(*(scan(t) for t in threads[i:i+3]), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result


async def _abort_gateway(socket) -> None:
    transport = getattr(socket, "transport", None)
    if transport is not None:
        transport.abort()
    else:
        await socket.close(code=4000, reason="reconnect")


async def receive_forever(token: str, config: Config, store: JobStore) -> None:
    sequence: int | None = None
    session_id: str | None = None
    resume_url = GATEWAY
    bot_id: str | None = None
    application_id: str | None = None
    backoff = 1.0
    while True:
        try:
            async with websockets.connect(
                resume_url, max_size=1_000_000, open_timeout=20, close_timeout=2
            ) as socket:
                hello = json.loads(await asyncio.wait_for(socket.recv(), 20))
                if hello.get("op") != 10:
                    raise RuntimeError("Discord Gateway did not send HELLO")
                interval = hello["d"]["heartbeat_interval"] / 1000
                heartbeat_ack = asyncio.Event()
                heartbeat_ack.set()
                if session_id and sequence is not None:
                    await socket.send(
                        json.dumps(
                            {"op": 6, "d": {"token": token, "session_id": session_id, "seq": sequence}}
                        )
                    )
                else:
                    await socket.send(
                        json.dumps(
                            {
                                "op": 2,
                                "d": {
                                    "token": token,
                                    "intents": gateway_intents(config),
                                    "properties": {
                                        "os": "macos",
                                        "browser": "codex-discord-bridge",
                                        "device": "codex-discord-bridge",
                                    },
                                },
                            }
                        )
                    )

                async def heartbeat() -> None:
                    await asyncio.sleep(random.random() * interval)
                    while True:
                        if not heartbeat_ack.is_set():
                            await _abort_gateway(socket)
                            raise RuntimeError("Discord heartbeat ACK timeout")
                        heartbeat_ack.clear()
                        await socket.send(json.dumps({"op": 1, "d": sequence}))
                        await asyncio.sleep(interval)

                # REST catch-up can take longer than a heartbeat interval. Read ACKs
                # immediately while keeping dispatch and durable sequence updates serial.
                pending = asyncio.Queue(maxsize=128)

                async def read_frames():
                    try:
                        async for raw in socket:
                            payload = json.loads(raw)
                            if payload.get("op") == 11:
                                heartbeat_ack.set()
                            elif payload.get("op") == 1:
                                await socket.send(json.dumps({"op": 1, "d": sequence}))
                            else:
                                await pending.put(payload)
                    finally:
                        if not asyncio.current_task().cancelling():
                            await pending.put(None)

                heart = asyncio.create_task(heartbeat(), name="discord-heartbeat")
                reader = asyncio.create_task(read_frames(), name="discord-frame-reader")
                try:
                    while True:
                        payload = await pending.get()
                        if payload is None:
                            await reader
                            break
                        dispatch_sequence = (
                            int(payload["s"]) if payload.get("s") is not None else None
                        )
                        opcode = payload.get("op")
                        if opcode == 7:
                            await _abort_gateway(socket)
                            break
                        if opcode == 9:
                            if not payload.get("d"):
                                sequence = None
                                session_id = None
                                bot_id = None
                                application_id = None
                                resume_url = GATEWAY
                            await asyncio.sleep(random.uniform(1, 5))
                            await _abort_gateway(socket)
                            break
                        event_type = payload.get("t")
                        if event_type == "READY":
                            ready = payload.get("d", {})
                            bot_id = str(ready.get("user", {}).get("id", ""))
                            application_id = str(ready.get("application", {}).get("id", ""))
                            if bot_id != config.bot_user_id or application_id != config.application_id:
                                raise RuntimeError(
                                    "Gateway READY identity does not match configured bot application"
                                )
                            # Never resume a new session with an old sequence if REST fails.
                            sequence = None
                            session_id = str(ready.get("session_id", ""))
                            base = str(ready.get("resume_gateway_url") or "wss://gateway.discord.gg")
                            resume_url = base.rstrip("/") + "/?v=10&encoding=json"
                            await reconcile_recent(
                                token, config, store, bot_id, application_id
                            )
                            if dispatch_sequence is not None:
                                sequence = dispatch_sequence
                            backoff = 1.0
                            log.info("gateway_ready bot_id=%s", bot_id)
                            continue
                        if event_type == "RESUMED":
                            await reconcile_recent(token, config, store, bot_id, application_id)
                            if dispatch_sequence is not None:
                                sequence = dispatch_sequence
                            backoff = 1.0
                            log.info("gateway_resumed")
                            continue
                        if event_type == "MESSAGE_CREATE" and bot_id and application_id:
                            data = payload.get("d", {})
                            if not _configured_channel(config, store, str(data.get("channel_id", ""))):
                                if dispatch_sequence is not None:
                                    sequence = dispatch_sequence
                                continue
                            await handle_message_data(
                                token,
                                config,
                                store,
                                data,
                                bot_id,
                                application_id,
                                live_gateway=True,
                            )
                            channel_id = str(data.get("channel_id", ""))
                            if channel_id in config.root_channel_ids() or store.thread_for(
                                f"managed:{channel_id}"
                            ):
                                store.save_cursor(channel_id, str(data.get("id", "")))
                                log.info(
                                    "message_event_processed event_id=%s channel_id=%s",
                                    data.get("id", ""),
                                    channel_id,
                                )
                        if dispatch_sequence is not None:
                            sequence = dispatch_sequence
                finally:
                    heart.cancel()
                    reader.cancel()
                    heartbeat_result = await asyncio.gather(heart, reader, return_exceptions=True)
                    if sys.exception() is None and isinstance(heartbeat_result[0], Exception):
                        raise heartbeat_result[0]
        except asyncio.CancelledError:
            raise
        except ConnectionClosed as exc:
            if exc.code in FATAL_GATEWAY_CLOSE_CODES:
                raise RuntimeError(f"Discord Gateway rejected the session with code {exc.code}") from exc
            if exc.code in RESET_SESSION_CLOSE_CODES:
                sequence = None
                session_id = None
                bot_id = None
                application_id = None
                resume_url = GATEWAY
            log.error("gateway_disconnected code=%s", exc.code)
            await asyncio.sleep(backoff + random.random())
            backoff = min(backoff * 2, 60)
        except Exception as exc:
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            log.error("gateway_cycle_failed type=%s function=%s line=%s",
                      type(exc).__name__, frame.name, frame.lineno)
            await asyncio.sleep(backoff + random.random())
            backoff = min(backoff * 2, 60)
