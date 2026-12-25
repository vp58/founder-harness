#!/usr/bin/env python3
"""Post Slack message with outbound + approval gate enforcement."""

import argparse
import hashlib
import http.client
import json
import os
import re
import ssl
import time
import subprocess
import sys
from typing import Optional
from pathlib import Path
from urllib import parse as urlparse


# --- Structured, recoverable block signaling -------------------------------
# Every blocking condition raises BlockedSend, which a single top-level handler
# in main() catches to emit exactly ONE structured JSON object on stdout (so a
# caller can json.loads() it), a legible stderr line, and a distinct non-zero
# exit code per block class. This replaces the old bare `raise SystemExit("...")`
# dead stops: a blocked send is now machine-readable (reason code, offenders,
# the exact override flag) instead of an opaque wall of stderr that a worker
# subagent cannot tell apart from Slack being down.
#
# P0 safety semantics are UNCHANGED: the approval-hash / channel / thread and the
# post-integrity conditions below STILL block unsafe sends. Only the SHAPE of the
# block changed (recoverable + self-describing), never whether the unsafe cases
# block.
EXIT_LINK_RISK = 2
EXIT_LENGTH = 3
EXIT_GATE = 4
EXIT_APPROVAL = 5
EXIT_INTEGRITY = 6
EXIT_CONFIG = 7
EXIT_SLACK_API = 8
EXIT_NETWORK = 9
EXIT_TASK_LINK = 10  # Tasks Routing Gates Spec Fix 1: no open task link

# Exit codes that are only ever raised BEFORE chat.postMessage runs, so a send
# that exits with one of these provably did not reach Slack. The Discord
# approval daemon uses this to tell "definitely not sent" from "delivery
# unknown" (EXIT_SLACK_API, EXIT_NETWORK, a crash, or a timeout).
PRESEND_EXIT_CODES = frozenset({EXIT_LINK_RISK, EXIT_LENGTH, EXIT_GATE,
                                EXIT_APPROVAL, EXIT_CONFIG, EXIT_TASK_LINK})

# Bound every Slack HTTP call. An
# unbounded urlopen can hang until the approval daemon kills the send at 180s and
# an approved DM was silently dropped). The TCP connect plus TLS
# handshake gets SLACK_CONNECT_TIMEOUT_SECONDS; every later socket read or write
# gets SLACK_READ_TIMEOUT_SECONDS. A timeout fails closed with a clear error and
# is never retried here, because a write whose response was lost may already
# have posted.
SLACK_CONNECT_TIMEOUT_SEC = float(os.environ.get("SLACK_CONNECT_TIMEOUT_SECONDS", "10"))
SLACK_READ_TIMEOUT_SEC = float(os.environ.get("SLACK_READ_TIMEOUT_SECONDS", "60"))
# Methods that change Slack state. A network failure on one of these leaves
# delivery UNKNOWN; on any other method nothing was sent.
SLACK_WRITE_METHODS = frozenset({"chat.postMessage", "chat.update", "chat.delete",
                                 "files.completeUploadExternal"})


class BlockedSend(Exception):
    """A send was blocked. Carries a structured payload + a distinct exit code."""

    def __init__(self, payload: dict, exit_code: int, stderr_line: str):
        super().__init__(stderr_line)
        self.payload = payload
        self.exit_code = exit_code
        self.stderr_line = stderr_line


def phase(name: str) -> None:
    """Progress marker on stderr. The
    approval daemon keeps the partial stderr of a send it had to kill, so the
    last phase printed names the exact step that stalled."""
    try:
        sys.stderr.write(f"[phase] {time.strftime('%H:%M:%S')} {name}\n")
        sys.stderr.flush()
    except Exception:  # noqa: BLE001
        pass


# Pre-send local steps that used to be unbounded. Each now fails closed, BEFORE
# anything is posted, with a distinct pre-send exit code.
GATE_CHECK_TIMEOUT_SEC = float(os.environ.get("SLACK_GATE_CHECK_TIMEOUT_SECONDS", "60"))
ATTACHMENT_READ_TIMEOUT_SEC = float(os.environ.get("SLACK_ATTACHMENT_READ_TIMEOUT_SECONDS", "90"))


def emit_block(
    reason: str,
    exit_code: int,
    *,
    detail: str = "",
    offenders: Optional[list] = None,
    override: Optional[str] = None,
    **extra,
) -> None:
    """Build a uniform block payload and raise BlockedSend (never returns).

    payload shape, consistent across every block type (link-risk, length,
    approval, gate, integrity, config, slack-api):

        {"blocked": true, "reason": <code>, "detail": <human str>,
         "offenders": [...], "override": <exact flag/remediation or null>}

    plus any block-specific extra keys (e.g. method, response, ts).
    """
    payload = {
        "blocked": True,
        "reason": reason,
        "detail": detail,
        "offenders": offenders or [],
        "override": override,
    }
    for key, value in extra.items():
        payload[key] = value
    line = f"Slack send blocked [{reason}]"
    if detail:
        line += f": {detail}"
    if offenders:
        line += " Offenders: " + "; ".join(str(o) for o in offenders)
    if override:
        line += f" Override: {override}"
    raise BlockedSend(payload, exit_code, line)


# Slack auto-links bare URLs, bare emails, and bare domains, which mutates the
# stored text and trips ensure_post_integrity's strict equality check. The most
# common offenders are bare http://, https://, mailto:, plain "person@example.com"
# emails, and any "word.tld" sequence outside an already-wrapped <...> mrkdwn
# link. Catch these BEFORE sending so the script never has to delete a live
# message after the fact (which produces a flash-disappear-resend pattern that
# is visible to the recipient).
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


# Fenced code blocks (``` ... ```) and inline-code spans (`...`) are rendered by
# Slack as literal code and are NOT auto-linked, so a bare URL inside them never
# mutates the stored text and must not trip the preflight. Strip these (along
# with already-wrapped <...> mrkdwn) before scanning. Fenced blocks are stripped
# first so a backtick inside a fence is not mistaken for an inline-code span.
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


def _strip_already_wrapped(text: str) -> str:
    """Remove text Slack will not auto-link so we only scan auto-linkable plain text.

    Strips, in order: fenced code blocks, inline-code spans, and already-wrapped
    <...> mrkdwn links. URLs inside any of these are not auto-linked by Slack, so
    they carry no post-integrity risk and must not be flagged.
    """
    scan = _FENCED_CODE_RE.sub(" ", text)
    scan = _INLINE_CODE_RE.sub(" ", scan)
    return re.sub(r"<[^<>]+>", "", scan)


def neutralize_bare_angles(text: str) -> str:
    """Pre-encode literal < and > so sent text matches what Slack stores.

    Slack escapes raw <, >, & to &lt;/&gt;/&amp; on insert. & is handled by the
    caller. Raw angle brackets that are NOT part of a real mrkdwn entity (e.g.
    "title <=6 words", "concept brief -> render") mutate the stored text and trip
    ensure_post_integrity's strict equality check WITHOUT producing a bare-token
    offender (offenders: []). URL/domain/email wrapping alone can
    miss literal angles. Stash fenced code, inline
    code, and real <...> mrkdwn links first; encode only the literal angles left.
    """
    placeholders = []

    def _stash(m):
        placeholders.append(m.group(0))
        return "\x00%d\x00" % (len(placeholders) - 1)

    scan = _FENCED_CODE_RE.sub(_stash, text)
    scan = _INLINE_CODE_RE.sub(_stash, scan)
    scan = re.sub(r"<[^<>\n]+>", _stash, scan)
    scan = scan.replace("<", "&lt;").replace(">", "&gt;")
    # Restore in REVERSE stash order. A later-stashed placeholder (e.g. a <url|label>
    # mrkdwn link) can CONTAIN an earlier placeholder token (e.g. an inline-code span
    # that sat inside the label, stashed first). Forward restore would re-expose the
    # inner token AFTER its own restore pass had already run, leaving a literal
    # \x00N\x00 in the output that Slack strips, tripping ensure_post_integrity with
    # no bare-token offender.
    for i in range(len(placeholders) - 1, -1, -1):
        scan = scan.replace("\x00%d\x00" % i, placeholders[i])
    return scan


# Slack rewrites bare URLs, bare domains, and bare emails into its OWN angle-
# bracket link syntax when it STORES a message: "example.com" becomes
# "<http://example.com|example.com>", "https://x.com/y" becomes "<https://x.com/y>",
# and "person@example.com" becomes "<mailto:person@example.com|person@example.com>". That transformation is
# deterministic and lossless: the display half (or, when there is no display half,
# the inner URL with any mailto:/tel: scheme stripped) reconstructs the exact bare
# token we sent. ensure_post_integrity collapses these entities back to that
# bare/display form on BOTH the intended and the Slack-stored text so an
# auto-link-ONLY difference is recognised as verified-live instead of firing the
# destructive update-then-delete rollback (the false positive that killed the
# BOFU / blog-refresh auto-approved posts: integrity_mismatch_after_correction
# with offenders: []). Any OTHER difference (a changed word, an injected sentence,
# truncation, an HTML-escaped angle bracket) survives this normalization and still
# fails the integrity check, so an APPROVED send is still guaranteed to have
# posted its exact approved content. This is intentionally NARROW: it only touches
# <http(s)://...>, <mailto:...>, and <tel:...> link entities and is applied
# identically to both sides, so it can never tolerate an arbitrary text difference.
_SLACK_LINK_ENTITY_RE = re.compile(
    r"<(?P<url>(?:https?://|mailto:|tel:)[^<>|]+)(?:\|(?P<disp>[^<>]*))?>"
)


def _collapse_slack_link(m) -> str:
    disp = m.group("disp")
    if disp is not None:
        # Slack sets the display half to the ORIGINAL bare text for auto-linked
        # domains/emails, so it reconstructs exactly what we sent.
        return disp
    url = m.group("url")
    # No display half: Slack auto-linked a bare full URL (keep the scheme, it was
    # in the original) or a bare mailto:/tel: token (strip the scheme Slack added).
    if url.startswith("mailto:"):
        return url[len("mailto:"):]
    if url.startswith("tel:"):
        return url[len("tel:"):]
    return url


def normalize_slack_autolinks(text: str) -> str:
    """Collapse Slack's URL/email/tel auto-link entities back to their bare or
    display form so an auto-link-ONLY store transform compares equal.

    User/channel mentions (<@U...>, <#C...|name>, <!here>) are deliberately left
    untouched because Slack does not create those from prose we send. Applied to
    both intended and stored text before comparison; never masks a real change.
    """
    return _SLACK_LINK_ENTITY_RE.sub(_collapse_slack_link, text)


# Slack folds unicode emoji to its :shortcode: form on store (e.g. the waving-hand
# emoji is kept as ":wave:"). Like URL auto-linking, this is a deterministic
# COSMETIC normalization Slack applies to what we sent, never content corruption.
# An emoji-only diff (a message opening "Hey team <emoji>") used to fail the
# integrity check in the same way as bare URLs, flagging a valid live
# publish notification (
# integrity_mismatch_after_correction with offenders []). We canonicalize BOTH
# unicode emoji AND :shortcode: tokens to one sentinel on both sides before the
# integrity comparison so an emoji-only diff compares equal. This is applied
# identically to both sides and only ever collapses emoji/shortcode regions, so it
# can never turn a genuine match into a mismatch; prose corruption (a changed word,
# an injected sentence, truncation) does not live in these tokens and still fails.
_SLACK_SHORTCODE_RE = re.compile(r":[a-z0-9][a-z0-9_+'\-]*:")
_UNICODE_EMOJI_RE = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"  # regional indicator symbols (flags)
    "\U0001F300-\U0001F5FF"  # misc symbols and pictographs
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F680-\U0001F6FF"  # transport and map symbols
    "\U0001F700-\U0001F77F"  # alchemical
    "\U0001F780-\U0001F7FF"  # geometric shapes extended
    "\U0001F800-\U0001F8FF"  # supplemental arrows-c
    "\U0001F900-\U0001F9FF"  # supplemental symbols and pictographs
    "\U0001FA00-\U0001FAFF"  # symbols and pictographs extended-a
    "\U00002600-\U000026FF"  # miscellaneous symbols
    "\U00002700-\U000027BF"  # dingbats
    "\U00002B00-\U00002BFF"  # misc symbols and arrows
    "\U0000FE0F"             # variation selector-16 (emoji presentation)
    "\U0000200D"             # zero width joiner (emoji sequences)
    "\U0001F3FB-\U0001F3FF"  # skin tone modifiers
    "]+"
)
_EMOJI_SENTINEL = "\ue000"  # private-use sentinel; never appears in Slack prose


def _fold_emoji(text: str) -> str:
    text = _SLACK_SHORTCODE_RE.sub(_EMOJI_SENTINEL, text)
    text = _UNICODE_EMOJI_RE.sub(_EMOJI_SENTINEL, text)
    # A run of unicode emoji folds to a single sentinel (the regex is greedy with
    # "+"), while an equivalent run of adjacent :shortcodes: folds to one sentinel
    # each. Collapse any consecutive sentinels so "rocket+tada" (2 unicode chars,
    # 1 sentinel) equals ":rocket::tada:" (2 shortcodes, 2 sentinels).
    return re.sub(_EMOJI_SENTINEL + "+", _EMOJI_SENTINEL, text)


def normalize_for_integrity(text: str) -> str:
    """Canonicalize the deterministic COSMETIC transforms Slack applies on store
    (URL/email/tel auto-linking AND unicode-emoji-to-:shortcode: folding) so a
    cosmetic-only diff compares equal at the integrity check. Applied identically
    to both the intended and the stored text; never masks a real prose change."""
    return _fold_emoji(normalize_slack_autolinks(text))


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


def load_token(path: str) -> str:
    # Same empty-path guard as load_json below: Path("") normalizes to the
    # current directory, which exists, so skipping this check lets an empty
    # path fall through to a directory read instead of a clean error.
    if not (path or "").strip():
        emit_block("config_token_missing", EXIT_CONFIG, detail="Slack token file path is empty")
    p = Path(path)
    if not p.exists():
        emit_block("config_token_missing", EXIT_CONFIG, detail=f"Slack token file not found: {path}")
    if p.is_dir():
        emit_block("config_token_missing", EXIT_CONFIG, detail=f"Slack token path is a directory, not a file: {path}")
    data = json.loads(p.read_text())
    token = data.get("token", "")
    if not token:
        emit_block(
            "config_token_missing", EXIT_CONFIG,
            detail=f"Missing token in slack token file: {path}",
        )
    return token


def load_token_from_keychain(account: str) -> str:
    """Resolve a Slack token by Keychain account name via get-secret.sh.

    Preferred path. Plaintext --token-file is deprecated.
    """
    get_secret = Path(__file__).resolve().parents[4].parent / "Scripts" / "get-secret.sh"
    if not get_secret.exists():
        emit_block(
            "config_get_secret_missing", EXIT_CONFIG,
            detail=f"get-secret.sh not found at {get_secret}",
        )
    try:
        res = subprocess.run(
            [str(get_secret), account],
            capture_output=True, text=True,
            env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"},
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        emit_block(
            "config_keychain_load_failed", EXIT_CONFIG,
            detail=f"Timed out after 60s loading Slack token '{account}' from Keychain. Nothing sent.",
        )
    if res.returncode != 0:
        emit_block(
            "config_keychain_load_failed", EXIT_CONFIG,
            detail=(
                f"Failed to load Slack token '{account}' from Keychain: "
                f"{res.stderr.strip() or 'unknown error'}"
            ),
        )
    token = res.stdout.strip()
    if not token:
        emit_block(
            "config_keychain_token_empty", EXIT_CONFIG,
            detail=f"Empty Slack token for Keychain account '{account}'",
        )
    return token


def enforce_gate(require_script: str, gate_json: str, allow_override: bool) -> None:
    cmd = [sys.executable, require_script, "--gate-json", gate_json]
    if allow_override:
        cmd.append("--allow-override")
    try:
        subprocess.check_call(cmd, timeout=GATE_CHECK_TIMEOUT_SEC)
    except subprocess.TimeoutExpired:
        emit_block(
            "consistency_gate_timeout", EXIT_GATE,
            detail=f"consistency gate check did not finish within {GATE_CHECK_TIMEOUT_SEC:.0f}s. Nothing sent.",
        )
    except subprocess.CalledProcessError as exc:
        emit_block(
            "consistency_gate_failed", EXIT_GATE,
            detail=f"Outbound blocked by consistency gate (exit {exc.returncode}).",
            override="--allow-override",
        )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path: str) -> dict:
    # Guard against IsADirectoryError in this function and
    # update_with_gate.py's load_json when an empty path string is passed
    # straight to Path(), and Path("") normalizes to Path(".") (the current
    # directory), which exists, so the exists() check below silently passed
    # and read_text() blew up on a directory instead of failing closed with
    # a clear message. Guard the empty/blank case explicitly first.
    if not (path or "").strip():
        emit_block("config_json_not_found", EXIT_CONFIG, detail="Required JSON path is empty")
    p = Path(path)
    if not p.exists():
        emit_block("config_json_not_found", EXIT_CONFIG, detail=f"JSON file not found: {path}")
    if p.is_dir():
        emit_block("config_json_not_found", EXIT_CONFIG, detail=f"JSON path is a directory, not a file: {path}")
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as exc:
        emit_block("config_json_invalid", EXIT_CONFIG, detail=f"Invalid JSON in {path}: {exc}")


# conversations.replies, chat.getPermalink and external upload endpoints reject
# JSON bodies with invalid_arguments and require form-encoded payloads.
_FORM_ENCODED_METHODS = {"conversations.replies", "chat.getPermalink",
                         "files.getUploadURLExternal",
                         "files.completeUploadExternal"}


class SlackNetworkError(Exception):
    """A Slack HTTP call failed at the network layer (timeout, reset, TLS).

    delivery_unknown is True for write methods: the request may have reached
    Slack before the connection failed, so the caller must verify the
    destination instead of assuming either outcome.
    """

    def __init__(self, method: str, exc: BaseException):
        self.method = method
        self.delivery_unknown = method in SLACK_WRITE_METHODS
        detail = (
            f"Slack API {method} network failure ({type(exc).__name__}: {exc}); "
            f"connect timeout {SLACK_CONNECT_TIMEOUT_SEC:.0f}s, "
            f"read timeout {SLACK_READ_TIMEOUT_SEC:.0f}s."
        )
        if self.delivery_unknown:
            detail += (" DELIVERY UNKNOWN: the request may have reached Slack. "
                       "Do not resend; verify the destination first.")
        else:
            detail += " Nothing was sent."
        super().__init__(detail)


def bounded_https_post(url: str, body: bytes, headers: dict,
                       connect_timeout: float = None,
                       read_timeout: float = None) -> tuple:
    """POST with separate connect and read deadlines. Returns (status, bytes).

    urllib has one timeout for everything and the old code passed none, so a
    black-holed TLS handshake or a stalled response blocked forever. Here the
    TCP connect and TLS handshake are bounded by connect_timeout, then the
    socket is re-armed with read_timeout for the request and response.
    Raises OSError / http.client.HTTPException subclasses on failure.
    """
    connect_timeout = SLACK_CONNECT_TIMEOUT_SEC if connect_timeout is None else connect_timeout
    read_timeout = SLACK_READ_TIMEOUT_SEC if read_timeout is None else read_timeout
    parts = urlparse.urlsplit(url)
    conn = http.client.HTTPSConnection(
        parts.hostname, parts.port or 443, timeout=connect_timeout,
        context=ssl.create_default_context(),
    )
    try:
        conn.connect()
        conn.sock.settimeout(read_timeout)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


# Slack rate limits are transient. A "ratelimited" reply (HTTP 429) means
# Slack rejected the request before processing it, so retrying is safe for
# reads AND writes: nothing was delivered. An approved
# DM can fail if the pre-send duplicate check's conversations.history
# call hit one 429, and the whole approval was lost. Bounded backoff total
# is about 35 seconds, well inside the daemon's send window.
SLACK_RATELIMIT_BACKOFF_SEC = (3.0, 7.0, 10.0, 15.0)
_sleep = time.sleep  # patched in tests


def _is_ratelimited(status: int, data) -> bool:
    if status == 429:
        return True
    return isinstance(data, dict) and data.get("error") == "ratelimited"


def slack_http(token: str, method: str, payload: dict) -> dict:
    """One bounded Slack Web API call. Returns the parsed JSON (ok or not).

    Retries only a Slack rate-limit rejection, with bounded backoff, because
    a rate-limited request was never processed. Raises SlackNetworkError on
    any network-layer failure or unparseable body. Callers decide how to
    surface a non-ok response.
    """
    data = None
    for attempt in range(len(SLACK_RATELIMIT_BACKOFF_SEC) + 1):
        status, data = _slack_http_once(token, method, payload)
        if not _is_ratelimited(status, data):
            return data
        if attempt < len(SLACK_RATELIMIT_BACKOFF_SEC):
            delay = SLACK_RATELIMIT_BACKOFF_SEC[attempt]
            print(f"[slack-gate] {method} rate limited; retry {attempt + 1} in {delay:.0f}s",
                  file=sys.stderr)
            _sleep(delay)
    if not isinstance(data, dict):
        data = {"ok": False, "error": "ratelimited"}
    return data


def _slack_http_once(token: str, method: str, payload: dict) -> tuple:
    if method in _FORM_ENCODED_METHODS:
        body = urlparse.urlencode({k: ("" if v is None else v) for k, v in payload.items()}).encode()
        content_type = "application/x-www-form-urlencoded"
    else:
        body = json.dumps(payload).encode()
        content_type = "application/json; charset=utf-8"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": content_type,
        "User-Agent": "HarnessSlackGate/1.0",
    }
    try:
        status, raw = bounded_https_post(f"https://slack.com/api/{method}", body, headers)
    except (OSError, http.client.HTTPException) as exc:  # TimeoutError, ssl.SSLError are OSError
        raise SlackNetworkError(method, exc) from exc
    if status == 429:
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        return status, parsed if isinstance(parsed, dict) else {"ok": False, "error": "ratelimited"}
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise SlackNetworkError(method, ValueError(
            f"non-JSON response HTTP {status}: {raw[:200]!r}")) from exc
    if not isinstance(data, dict):
        raise SlackNetworkError(method, ValueError(f"unexpected response HTTP {status}"))
    return status, data


def slack_api(token: str, method: str, payload: dict) -> dict:
    try:
        data = slack_http(token, method, payload)
    except SlackNetworkError as exc:
        emit_block(
            "slack_network_error", EXIT_NETWORK,
            detail=str(exc), method=method, delivery_unknown=exc.delivery_unknown,
        )
    if not data.get("ok"):
        emit_block(
            "slack_api_error", EXIT_SLACK_API,
            detail=f"Slack API {method} failed: {data.get('error', data)}",
            method=method, response=data,
        )
    return data


# --- Approved file attachments (for inline playback, a Slack video post
# uploads the raw file so it plays inline) ----------------------------------
# The approval binds the EXACT bytes of every file: request_approval.py writes
# files=[{name,size,sha256}] and payload_sha256 into the approval JSON, and the
# Discord token sha IS payload_sha256. At send time each file is read ONCE into
# memory, hashed, compared, and those same bytes are uploaded, so nothing can
# change between the check and the upload. Any mismatch blocks with no override.
SLACK_MAX_FILE_BYTES = 1024 * 1024 * 1024  # Slack per-file upload limit (1 GB)


def file_manifest_entry(name: str, data: bytes) -> dict:
    return {"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def payload_sha256(text: str, manifest: list) -> str:
    """Canonical approved payload hash: text alone when no files, else text plus
    every file's name, size and sha256 in order. Must match request_approval.py."""
    if not manifest:
        return sha256_text(text)
    lines = [f"{m['name']}\t{m['size']}\t{m['sha256']}" for m in manifest]
    return sha256_text(text + "\n\n[files]\n" + "\n".join(lines))


def _read_bytes_bounded(path: Path, raw: str) -> bytes:
    """Read a file with a deadline. An iCloud Drive file that macOS evicted to
    the cloud blocks read() until it downloads, with no timeout of its own."""
    import threading
    box: dict = {}

    def _worker():
        try:
            box["data"] = path.read_bytes()
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(ATTACHMENT_READ_TIMEOUT_SEC)
    if t.is_alive():
        emit_block("attachment_read_timeout", EXIT_CONFIG,
                   detail=(f"reading {raw} did not finish within {ATTACHMENT_READ_TIMEOUT_SEC:.0f}s "
                           "(an iCloud file still downloading?). Nothing sent."))
    if "error" in box:
        emit_block("attachment_unreadable", EXIT_CONFIG, detail=f"could not read {raw}: {box['error']}")
    return box["data"]


def load_attachment_files(paths: list) -> list:
    """Read each file once. Returns [(name, bytes, manifest_entry)]."""
    out = []
    for raw in paths or []:
        path = Path(raw)
        if not path.is_file():
            emit_block("attachment_missing", EXIT_CONFIG, detail=f"file not found: {raw}")
        data = _read_bytes_bounded(path, raw)
        if not data:
            emit_block("attachment_empty", EXIT_CONFIG, detail=f"file is empty: {raw}")
        if len(data) > SLACK_MAX_FILE_BYTES:
            emit_block("attachment_too_large", EXIT_LENGTH,
                       detail=f"file exceeds Slack 1 GB limit: {raw}", size=len(data))
        out.append((path.name, data, file_manifest_entry(path.name, data)))
    return out


def enforce_file_approval(approval_json: str, text: str, files: list) -> None:
    data = load_json(approval_json)
    approved = data.get("files") or []
    sent = [m for (_, _, m) in files]
    if approved != sent:
        emit_block(
            "approval_files_mismatch", EXIT_APPROVAL,
            detail=("attached files do not match the approved files (names, sizes "
                    "and sha256 must be identical and in the same order). Re-approve."),
            approved=approved, send=sent,
        )
    if sent:
        approved_payload = str(data.get("payload_sha256", "")).lower()
        if approved_payload != payload_sha256(text, sent):
            emit_block(
                "approval_payload_hash_mismatch", EXIT_APPROVAL,
                detail="text plus files do not match the approved payload hash.",
            )


def upload_put(url: str, data: bytes, filename: str) -> None:
    try:
        status, raw = bounded_https_post(
            url, data,
            {"Content-Type": "application/octet-stream", "User-Agent": "HarnessSlackGate/1.0"},
            read_timeout=float(os.environ.get("SLACK_UPLOAD_READ_TIMEOUT_SECONDS", "240")),
        )
    except (OSError, http.client.HTTPException) as exc:
        emit_block("slack_upload_network_error", EXIT_NETWORK,
                   detail=f"upload of {filename} failed ({type(exc).__name__}: {exc}). "
                          "The text message is live; the file was not shared.",
                   delivery_unknown=False)
    if status != 200:
        emit_block("slack_upload_http_error", EXIT_SLACK_API,
                   detail=f"upload of {filename} returned HTTP {status}: {raw[:200]!r}. "
                          "The text message is live; the file was not shared.")


def share_files(token: str, channel: str, thread_ts: str, files: list) -> dict:
    """Upload approved bytes and share them in one message in the thread."""
    ids = []
    for name, data, _ in files:
        slot = slack_api(token, "files.getUploadURLExternal",
                         {"filename": name, "length": str(len(data))})
        upload_put(slot["upload_url"], data, name)
        ids.append({"id": slot["file_id"], "title": name})
    payload = {"files": json.dumps(ids), "channel_id": channel}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    done = slack_api(token, "files.completeUploadExternal", payload)
    return {"file_ids": [i["id"] for i in ids],
            "files": [{"id": f.get("id"), "name": f.get("name")} for f in done.get("files", [])]}


def enforce_approval(
    approval_json: str,
    channel: str,
    text: str,
    thread_ts: str,
) -> None:
    # P0 safety gate. These conditions MUST keep blocking unsafe sends; this
    # block only makes the SHAPE recoverable/self-describing. None of these carry
    # a bypass flag (override stays null) because there is intentionally no way to
    # override an approval mismatch: the fix is to re-approve, not to force-send.
    data = load_json(approval_json)

    if data.get("approved") is not True:
        emit_block(
            "approval_not_true", EXIT_APPROVAL,
            detail="approval file missing approved=true.",
        )

    operation = str(data.get("operation", "")).lower()
    if operation != "post":
        emit_block(
            "approval_operation_not_post", EXIT_APPROVAL,
            detail=(
                "approval operation must be 'post'. "
                "Use update_with_gate.py for corrections/edits."
            ),
        )

    approved_channel = str(data.get("channel", ""))
    if approved_channel != channel:
        emit_block(
            "approval_channel_mismatch", EXIT_APPROVAL,
            detail=f"channel mismatch (approved={approved_channel}, send={channel}).",
        )

    approved_thread_ts = str(data.get("thread_ts", ""))
    send_thread_ts = str(thread_ts or "")
    if approved_thread_ts != send_thread_ts:
        emit_block(
            "approval_thread_mismatch", EXIT_APPROVAL,
            detail=(
                "thread_ts mismatch "
                f"(approved={approved_thread_ts or '<root>'}, send={send_thread_ts or '<root>'})."
            ),
        )

    approved_hash = str(data.get("text_sha256", "")).lower()
    send_hash = sha256_text(text).lower()
    if approved_hash != send_hash:
        emit_block(
            "approval_text_hash_mismatch", EXIT_APPROVAL,
            detail="outgoing text does not match approved draft hash.",
        )


def has_recent_duplicate(
    token: str,
    channel: str,
    text_hash: str,
    thread_ts: str = "",
    dedupe_window_sec: int = 600,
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


def get_token_user_id(token: str) -> str:
    data = slack_api(token, "auth.test", {})
    return str(data.get("user_id", ""))


def has_recent_root_post(
    token: str,
    channel: str,
    user_id: str,
    single_root_window_sec: int = 300,
) -> Optional[dict]:
    oldest = str(time.time() - max(0, single_root_window_sec))
    data = slack_api(
        token,
        "conversations.history",
        {"channel": channel, "limit": 50, "oldest": oldest, "inclusive": True},
    )
    for msg in data.get("messages", []):
        if str(msg.get("user", "")) != user_id:
            continue
        if msg.get("thread_ts"):
            # Root posts have ts == thread_ts. Replies have different ts.
            if str(msg.get("ts", "")) != str(msg.get("thread_ts", "")):
                continue
        return {
            "ts": str(msg.get("ts", "")),
            "text": str(msg.get("text", "")),
        }
    return None


def slack_post_message(token: str, channel: str, text: str, thread_ts: str = "",
                       no_unfurl: bool = False) -> dict:
    payload = {"channel": channel, "text": text}
    if thread_ts:
        payload["thread_ts"] = thread_ts
    if no_unfurl:
        # Suppress link/media preview cards so URLs in the message do not "unroll"
        # into large embeds. chat.postMessage takes these as form fields.
        payload["unfurl_links"] = "false"
        payload["unfurl_media"] = "false"
    return slack_api(token, "chat.postMessage", payload)


# Do not use chat.delete for rollback.
# A successfully-posted Slack message is NEVER deleted by this script. A genuine
# post-integrity mismatch is instead left live and escalated to a human (see
# ensure_post_integrity below). There is deliberately no slack_delete_message
# helper here anymore so no future edit can quietly reintroduce a delete-on-send.
_ERRORS_DISCORD_CHANNEL = "100000000007366903"
_DISCORD_SEND = (
    Path(__file__).resolve().parents[2] / "discord-api" / "scripts" / "send_message.py"
)


def _get_permalink(token: str, channel: str, ts: str) -> str:
    """Best-effort chat.getPermalink. Returns '' on any failure; never raises."""
    try:
        resp = slack_api(token, "chat.getPermalink", {"channel": channel, "message_ts": ts})
        return str(resp.get("permalink", "")) if isinstance(resp, dict) else ""
    except Exception:
        return ""


def _alert_integrity_mismatch(channel: str, ts: str, permalink: str,
                              intended: str, stored: str) -> bool:
    """Loudly escalate a genuine post-integrity mismatch to Discord #errors.

    The live Slack message is already delivered and is LEFT IN PLACE, so this
    alert is best-effort: a failed dispatch must never raise or change the send
    outcome. Returns True if the alert was dispatched, False otherwise.
    """
    def _clip(s: str, n: int = 700) -> str:
        s = s or ""
        return s if len(s) <= n else s[:n] + " [...truncated]"

    msg = (
        ":rotating_light: Slack post-integrity mismatch. The message was LEFT LIVE "
        "(never deleted); manual review/fix needed.\n"
        f"Channel: {channel}\nts: {ts}\n"
        f"Permalink: {permalink or '(unavailable)'}\n"
        f"Intended text:\n{_clip(intended)}\n---\n"
        f"Stored text (what Slack kept):\n{_clip(stored)}"
    )
    try:
        subprocess.run(
            [sys.executable, str(_DISCORD_SEND),
             "--channel-id", _ERRORS_DISCORD_CHANNEL, "--message", msg],
            capture_output=True, text=True, timeout=30, check=False,
        )
        return True
    except Exception:
        return False


def _reread_posted_text(token: str, channel: str, ts: str, thread_ts: str) -> str:
    """Re-read the just-posted message's stored text. May be empty if Slack's
    read path has not yet replicated the write (eventual consistency)."""
    if thread_ts:
        history = slack_api(
            token,
            "conversations.replies",
            {"channel": channel, "ts": thread_ts, "latest": ts, "oldest": ts, "inclusive": "true", "limit": 1},
        )
        # conversations.replies returns the parent message first regardless of
        # latest/oldest filters, so locate the matching reply by ts.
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
    return str(msg.get("text", ""))


def ensure_post_integrity(token: str, channel: str, ts: str, text: str,
                          thread_ts: str = "", post_response: dict = None) -> dict:
    # Slack may transform/truncate text in edge cases (e.g. auto-linking bare
    # URLs). If the stored text differs, attempt an in-place correction so a
    # second message is not required.
    #
    # PRIMARY check: compare against the text Slack
    # returned in the chat.postMessage response itself. That value IS what Slack
    # stored at insert (including any auto-link transformation) and needs no
    # second read, so it is immune to the read-after-write race that silently
    # dropped a notable share of thread replies. A thread reply re-read via
    # conversations.replies immediately after posting frequently returned an
    # empty message set (replication lag); the old code then saw got=="",
    # declared a mismatch, and could delete a perfectly good live reply.
    if post_response is not None:
        resp_text = str((post_response.get("message") or {}).get("text", ""))
        if resp_text and resp_text == text:
            return {"status": "exact_from_response"}
        # Auto-link-only tolerance: Slack stored the message with bare
        # URLs/domains/emails rewritten into its own <...> link syntax. If that is
        # the ONLY difference, the live message is correct; do NOT update-or-delete.
        if resp_text and normalize_for_integrity(resp_text) == normalize_for_integrity(text):
            return {"status": "exact_from_response_cosmetic_normalized"}

    # FALLBACK: the response carried no matching text (older Slack shape, or a
    # genuine transform). Re-read with bounded backoff to absorb replication lag
    # before concluding anything. Only a NON-EMPTY read that differs from `text`
    # is evidence of a real mutation worth correcting; a persistently empty read
    # is lag, not corruption, and must NOT trigger a destructive delete.
    got = ""
    for delay in (0.0, 0.6, 1.2, 2.4):
        if delay:
            time.sleep(delay)
        got = _reread_posted_text(token, channel, ts, thread_ts)
        if got == text:
            return {"status": "exact"}
        if got:  # non-empty and != text -> real transform, stop retrying
            break

    if got == text:
        return {"status": "exact"}

    if not got:
        # Never re-read a non-empty message after all retries. The write
        # succeeded (we have a ts) and we have no evidence of mutation, so
        # deleting it would recreate the very drop we are fixing. Report the
        # send as live-but-unverified instead of blocking/deleting.
        return {
            "status": "unverified_no_reread",
            "detail": (
                "posted (ts present) but the read-after-write never returned the "
                "message within backoff; treating as live-unverified rather than "
                "deleting a good message"
            ),
            "ts": ts,
        }

    # got is non-empty and != text. Before treating this as a real mutation worth
    # a destructive correction, check whether the ONLY difference is Slack's
    # deterministic URL/email auto-linking. If so, the live message reads exactly
    # as intended and must NOT be updated or deleted.
    if normalize_for_integrity(got) == normalize_for_integrity(text):
        return {"status": "exact_cosmetic_normalized"}

    # Genuine mismatch that survives cosmetic normalization. We NEVER delete a
    # live Slack post: deleting a delivered message is destructive and was the
    # root of the flash-delete incidents. Make exactly ONE safe, idempotent
    # corrective chat.update (set the live text to what we intended). If it
    # converges, exactly or after cosmetic normalization, the live message now
    # reads as intended and the send is clean.
    update = slack_api(token, "chat.update", {"channel": channel, "ts": ts, "text": text})
    updated = str((update.get("message") or {}).get("text", ""))
    if updated == text or normalize_for_integrity(updated) == normalize_for_integrity(text):
        return {"status": "corrected", "ts": ts}

    # The one corrective update did not converge. Do NOT delete, do NOT loop
    # another update, and do NOT silently swallow it. Leave the message live and
    # LOUDLY alert a human via Discord #errors so it can be fixed by hand. The
    # send is reported delivered (it IS live) with a non-fatal warning status, so
    # main() exits 0 and never blocks on a message that actually posted.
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


def _run() -> None:
    parser = argparse.ArgumentParser()
    token_group = parser.add_mutually_exclusive_group(required=True)
    token_group.add_argument(
        "--token-keychain-account",
        help="Keychain account name (service=harness-secret) holding the Slack bot/user token. Preferred.",
    )
    token_group.add_argument(
        "--token-file",
        help="DEPRECATED. JSON file with {\"token\": \"xoxb-...\"}. Use --token-keychain-account instead.",
    )
    parser.add_argument("--channel", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--gate-json", required=True)
    parser.add_argument("--approval-json", required=True)
    parser.add_argument("--discord-approval-message-id", default="")
    parser.add_argument("--discord-approver-user-id", default="")
    parser.add_argument("--thread-ts", default="")
    parser.add_argument("--dedupe-window-sec", type=int, default=600)
    parser.add_argument("--single-root-window-sec", type=int, default=300)
    parser.add_argument("--allow-multi-root", action="store_true")
    parser.add_argument("--file", action="append", default=[],
                        help="Local file to upload and share in the same thread "
                             "right after the text (repeatable). The approval JSON "
                             "must list each file's name, size and sha256.")
    parser.add_argument("--no-unfurl", action="store_true",
                        help="Suppress link/media unfurling (preview cards) on the "
                             "posted message. Used by status posts (e.g. the dash "
                             "daily digest) where Owner does not want URLs to unroll.")
    parser.add_argument("--allow-override", action="store_true")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help=(
            "Run EVERY pre-send check (length, link-risk, consistency gate, "
            "approval hash/channel/thread match, keychain token load, auth.test, "
            "thread-parent existence, single-root window, dedupe window) and exit "
            "WITHOUT posting. Exit 0 means the only remaining operation at send "
            "time is the raw chat.postMessage call. Used by request_approval.py "
            "to guarantee one-click approvals cannot fail after the click."
        ),
    )
    parser.add_argument(
        "--ack-link-risk",
        action="store_true",
        help=(
            "Acknowledge and bypass the link-risk preflight for verified-safe bare "
            "URLs that genuinely must stay bare (e.g. a literal copy-paste command "
            "outside code formatting). The post-send integrity check still runs, so a "
            "real Slack text mutation is still caught after the fact."
        ),
    )
    task_link = _load_task_link()
    task_link.add_gate_args(parser)
    args = parser.parse_args()

    # Task routing: fail closed without an open
    # task link, before any other check or network call (validate-only too).
    task_note = None
    if not args.task_exempt:
        # Link to an existing task or create one.
        _plan = task_link.ensure_send_task(
            args.task, channel="slack", recipient=args.channel,
            subject=args.text, thread_id=args.thread_ts or "", create=False)
        task_note = _plan["path"]

    # Conservative guardrail below Slack practical text limits.
    if len(args.text) > 3500:
        emit_block(
            "text_too_long", EXIT_LENGTH,
            detail=(
                "text exceeds 3500 characters. "
                "Split into a root summary + threaded follow-up."
            ),
            length=len(args.text), limit=3500,
        )

    # Pre-flight: catch bare URLs / bare domains that would be auto-linked by
    # Slack on insert and trip the post-send integrity check. Catching this
    # before chat.postMessage avoids the failed-then-deleted churn that
    # previously caused duplicate posts when callers retried after seeing
    # "blocked" without realising the first send had already gone live.
    risks = find_unwrapped_link_risks(args.text)
    if risks and not args.ack_link_risk:
        # Uniform block shape (same as every other gate). Legacy keys
        # `link_risk_blocked` / `override_flag` are kept for backward
        # compatibility with existing callers that parse them.
        emit_block(
            "bare_auto_linkable_tokens", EXIT_LINK_RISK,
            detail=(
                "bare auto-linkable token(s) would mutate stored text and trip "
                "the post-send integrity check"
            ),
            offenders=risks,
            override="--ack-link-risk",
            link_risk_blocked=True,
            override_flag="--ack-link-risk",
            remediation=[
                "Wrap each token in mrkdwn (<https://example.com/>, "
                "<http://domain|label>, <mailto:person@example.com|person@example.com>), OR",
                "Put the token inside a fenced ``` block or `inline-code` span "
                "(Slack does not auto-link inside code), OR",
                "If the bare token is verified safe and must stay bare, re-run "
                "with --ack-link-risk.",
            ],
        )
    acked_link_risks = risks if (risks and args.ack_link_risk) else []

    phase("consistency_gate")
    require_script = Path(__file__).resolve().parents[4] / "comms" / "outbound-consistency" / "scripts" / "require_gate_pass.py"
    enforce_gate(str(require_script), args.gate_json, args.allow_override)
    enforce_approval(
        approval_json=args.approval_json,
        channel=args.channel,
        text=args.text,
        thread_ts=args.thread_ts,
    )
    phase("read_attachments")
    attachments = load_attachment_files(args.file)
    enforce_file_approval(args.approval_json, args.text, attachments)

    phase("keychain_token")
    if args.token_keychain_account:
        token = load_token_from_keychain(args.token_keychain_account)
    else:
        sys.stderr.write(
            "WARNING: --token-file is deprecated; migrate to --token-keychain-account "
            "(service=harness-secret). See Atlas/Reference/Secrets Management.md.\n"
        )
        token = load_token(args.token_file)

    phase("link_access_check")
    from slack_link_access import find_inaccessible_links
    inaccessible = find_inaccessible_links(args.text, args.channel, token)
    if inaccessible:
        emit_block(
            "links_recipients_cannot_open", EXIT_LINK_RISK,
            detail="draft links to something its recipients cannot open",
            offenders=inaccessible,
            remediation=["Remove the link, or use a source every recipient can open."],
        )

    if args.validate_only:
        # auth.test proves the token is alive and resolves the posting user.
        user_id = get_token_user_id(token)
        # If posting into a thread, prove the parent message actually exists in
        # this channel (also proves the channel id is valid and readable).
        if args.thread_ts:
            slack_api(token, "conversations.replies",
                      {"channel": args.channel, "ts": args.thread_ts, "limit": 1})
        else:
            # Prove the channel is valid/readable even without a thread.
            slack_api(token, "conversations.history",
                      {"channel": args.channel, "limit": 1})

    if not args.thread_ts and not args.allow_multi_root:
        user_id = get_token_user_id(token)
        recent_root = has_recent_root_post(
            token=token,
            channel=args.channel,
            user_id=user_id,
            single_root_window_sec=args.single_root_window_sec,
        )
        if recent_root:
            if args.validate_only:
                emit_block(
                    "recent_root_post_exists", EXIT_LINK_RISK,
                    detail=(
                        "a recent root post by this token exists in the "
                        "single-root window; the send would be silently "
                        "root-blocked at execute time"
                    ),
                    offenders=[recent_root],
                    override="--allow-multi-root (or post as a thread reply)",
                )
            print(
                json.dumps(
                    {
                        "root_post_blocked": True,
                        "reason": "recent_root_post_exists",
                        "existing": recent_root,
                        "hint": "Use update_with_gate.py for corrections or pass --allow-multi-root for explicit second root post.",
                    },
                    indent=2,
                )
            )
            return

    # Slack encodes bare &, <, > as &amp;/&lt;/&gt; in stored text, which trips
    # the integrity check. Pre-encode so sent text matches what Slack stores.
    # & first, then bare angle brackets (real <...> mrkdwn links are preserved).
    args.text = re.sub(r"&(?!amp;|lt;|gt;)", "&amp;", args.text)
    args.text = neutralize_bare_angles(args.text)

    # Check live stats immediately before sending (P0 rule live-stats-in-drafts).
    phase("live_stats")
    try:
        import importlib.util as _ilu
        _ls = Path(__file__).resolve().parents[2] / "x-api/scripts/live_stats.py"
        _spec = _ilu.spec_from_file_location("live_stats", _ls)
        _lsm = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_lsm)
        _lsm.guard([args.text], label="slack_post")
    except SystemExit as _e:
        emit_block("live_stats_stale", EXIT_GATE, detail=str(_e))

    text_hash = sha256_text(args.text)
    phase("dedupe_check")
    duplicate = has_recent_duplicate(
        token=token,
        channel=args.channel,
        text_hash=text_hash,
        thread_ts=args.thread_ts,
        dedupe_window_sec=args.dedupe_window_sec,
    )
    if duplicate:
        if args.validate_only:
            emit_block(
                "recent_duplicate_exists", EXIT_LINK_RISK,
                detail=(
                    "an identical message already exists in the dedupe window; "
                    "the send would be silently duplicate-blocked at execute time"
                ),
                offenders=[duplicate],
            )
        print(
            json.dumps(
                {
                    "duplicate_blocked": True,
                    "reason": "recent_duplicate_exists",
                    "existing": duplicate,
                },
                indent=2,
            )
        )
        return

    if args.validate_only:
        print(json.dumps({
            "validate_only": True,
            "ok": True,
            "checks": [
                "length", "link_risk", "consistency_gate", "approval_match",
                "keychain_token", "auth_test", "channel_readable",
                "thread_parent" if args.thread_ts else "no_thread",
                "single_root_window", "dedupe_window",
            ] + (["attachments_hash_match"] if attachments else []),
            "attachments": [m for (_, _, m) in attachments],
            "text_sha256_encoded": sha256_text(args.text),
            "note": "all pre-send checks passed; only the raw chat.postMessage remains at execute time",
        }, indent=2))
        return

    phase("chat_postMessage")
    result = slack_post_message(token, args.channel, args.text, args.thread_ts,
                                no_unfurl=args.no_unfurl)
    phase("posted ts=" + str(result.get("ts", "")))
    ts = str(result.get("ts", ""))
    # Slack re-parents replies sent with a non-root thread_ts onto the canonical
    # root thread_ts returned in result["message"]["thread_ts"].
    actual_thread_ts = str((result.get("message") or {}).get("thread_ts") or args.thread_ts or "")
    integrity = ensure_post_integrity(token, args.channel, ts, args.text, actual_thread_ts,
                                      post_response=result)
    out = {"send_result": result, "integrity": integrity}
    if attachments:
        # Files go in the same thread as the text: the given thread, or the
        # new message's own thread for a root post.
        phase("share_files")
        out["files_shared"] = share_files(token, args.channel, actual_thread_ts or ts, attachments)
    if acked_link_risks:
        out["acknowledged_link_risks"] = acked_link_risks
    out["task_log"] = _log_send_to_task(task_link, task_note, args, token, ts)
    print(json.dumps(out, indent=2))


def _load_task_link():
    """Load the shared task-management task_link helper (spec Fix 1)."""
    import importlib.util
    path = Path(__file__).resolve().parents[4] / "task-management" / "scripts" / "task_link.py"
    spec = importlib.util.spec_from_file_location("task_link", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _log_send_to_task(task_link, task_note, args, token, ts) -> dict:
    """Append the spec log line after a successful post. Never raises: the
    message is already live, so a logging failure is reported, not fatal."""
    if task_note is None and args.task_exempt:
        return {"logged": False, "reason": f"exempt: {args.task_exempt}"}
    link = ""
    try:
        resp = slack_api(token, "chat.getPermalink", {"channel": args.channel, "message_ts": ts})
        link = str(resp.get("permalink", ""))
    except Exception:  # noqa: BLE001
        link = ""
    try:
        if task_note is None:
            task_note = task_link.ensure_send_task(
                args.task, channel="slack", recipient=args.channel, subject=args.text,
                thread_id=args.thread_ts or "", source_link=link)["path"]
        entry = task_link.log_send(
            task_note, "Slack", args.channel, args.text, link,
            args.task_bot_tag or "post_with_gate",
            next_action=args.task_next_action, waiting_on=args.task_waiting_on)
        return {"logged": True, "note": str(task_note), "entry": entry}
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"WARNING: posted, but task log append failed: {exc}\n")
        return {"logged": False, "error": str(exc)}


def main() -> None:
    """Run the send, catching any BlockedSend to emit one structured block.

    Every recoverable gate raises BlockedSend; this single handler is the only
    place that prints a block payload to stdout, so a caller always gets exactly
    one parseable JSON object and a distinct exit code, never a concatenation of
    several or an opaque stderr wall.
    """
    try:
        _run()
    except BlockedSend as blocked:
        print(json.dumps(blocked.payload, indent=2))
        sys.stderr.write(blocked.stderr_line + "\n")
        raise SystemExit(blocked.exit_code)


if __name__ == "__main__":
    main()
