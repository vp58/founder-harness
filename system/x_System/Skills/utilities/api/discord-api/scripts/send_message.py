#!/usr/bin/env python3
"""Send a message to a Discord channel via the configured bot."""

import argparse
import json
import os
import re
import subprocess
import sys

# Defensive validator for task-helper button custom_ids.
# Format: task:complete, task:snooze:1d|1w|1m, or task:start:claude|chatgpt.
# 2d is still accepted so cards using the previous snooze options
# (1d/2d) keep working when a user clicks an old card.
# task-action.py rejects anything not matching ^TH-[a-z0-9]{8}$, so if a button
# ships with a 7-char id because a generated identifier was truncated
# during generation, clicking it can cause a silent snooze
# failure. Catching it here, before the Discord HTTP POST, makes the failure
# loud at the source instead of after-the-fact.
TASK_ID_RE = re.compile(r"^TH-[a-z0-9]{8}$")
TASK_CUSTOM_ID_RE = re.compile(
    r"^task:(complete|snooze:(1d|1w|1m|2d)|start:(claude|chatgpt)):(TH-[a-z0-9]+)$"
)


def validate_components(components):
    """Walk the components tree and validate any task-helper custom_ids.

    Raises ValueError on any short/malformed TH- id. No-op for non-task buttons.
    """
    if not components:
        return
    for row in components:
        for comp in row.get("components", []) or []:
            cid = comp.get("custom_id") or ""
            if not cid.startswith("task:"):
                continue
            m = TASK_CUSTOM_ID_RE.match(cid)
            if not m:
                raise ValueError(
                    f"malformed task custom_id: {cid!r} (expected complete, snooze 1d/1w/1m, or start claude/chatgpt with TH-<8hex>)"
                )
            task_id = m.group(4)
            if not TASK_ID_RE.match(task_id):
                raise ValueError(
                    f"short or invalid task id in custom_id: {task_id!r} (expected TH- followed by exactly 8 lowercase hex chars). Full custom_id: {cid!r}"
                )

# Resolve vault root from script location or fallback to known path
_script_dir = os.path.dirname(os.path.abspath(__file__))
VAULT = _script_dir
for _ in range(6):
    VAULT = os.path.dirname(VAULT)

# Token resolution: env var > ~/.claude/channels/discord/.env > Keychain via get-secret.sh
_CLAUDE_ENV = os.path.expanduser("~/.claude/channels/discord/.env")
ENV_TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")
ZP_MENTION = "<@000000000000000000>"

CHANNEL_ALIASES = {
    "review": "100000000003287721",
    "daily-brief": "100000000003674300",
    "call-prep": "100000000006173581",
    "errors": "100000000007366903",
    "google-drive": "100000000007313683",
    "content": "100000000001057723",
    "tasks": "100000000002893299",
    "task-helper": "100000000005052795",
}


def auth_config(token: str) -> str:
    """The sign-in header for curl's standard input, so the token never shows in a process list."""
    return f'header = "Authorization: Bot {token}"\n'


def load_token():
    # Prefer env var (works in remote/cloud agents where credential files are gitignored)
    if ENV_TOKEN:
        return ENV_TOKEN
    # Try ~/.claude/channels/discord/.env (plugin's canonical location)
    if os.path.exists(_CLAUDE_ENV):
        with open(_CLAUDE_ENV) as f:
            for line in f:
                if line.startswith("DISCORD_BOT_TOKEN="):
                    return line.split("=", 1)[1].strip()
    # Resolve the credential through the configured secret helper.
    get_secret = os.path.join(VAULT, "x_System/Scripts/get-secret.sh")
    if os.path.exists(get_secret):
        try:
            return subprocess.run(
                [get_secret, "discord-bot-token"],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
        except subprocess.CalledProcessError:
            pass
    raise RuntimeError("No Discord bot token found. Set DISCORD_BOT_TOKEN env var or configure via /discord:configure")


def load_job_token():
    """Receipt sends and recovery notices use only the protected System reader."""
    result = subprocess.run([os.path.join(VAULT, 'x_System/Scripts/get-secret.sh'),
        'discord-bot-token'], capture_output=True, text=True, timeout=35)
    if result.returncode or not result.stdout.strip():
        raise RuntimeError('job_delivery_credential_unavailable')
    return result.stdout.strip()


DISCORD_MAX_CONTENT = 2000
# Leave room for a reopened code fence when a chunk boundary lands inside one.
_CHUNK_BUDGET = DISCORD_MAX_CONTENT - 12


def _hard_split(text, limit):
    """Last-resort split of an oversized single line, on whitespace when possible."""
    out = []
    while len(text) > limit:
        cut = text.rfind(" ", 0, limit)
        if cut <= limit // 2:
            cut = limit
        out.append(text[:cut])
        text = text[cut:].lstrip(" ") if cut != limit else text[cut:]
    if text:
        out.append(text)
    return out


def split_message(content, limit=_CHUNK_BUDGET):
    """Split content into ordered Discord-safe chunks.

    Splits on line boundaries first, falling back to whitespace inside an
    oversized line. Open ``` code fences are closed at the end of a chunk and
    reopened (with the same language tag) at the start of the next one so a
    block never renders broken. Ordering is preserved; joining the chunks back
    (minus injected fences) reproduces the original text.
    """
    if content is None:
        content = ""
    if len(content) <= DISCORD_MAX_CONTENT:
        return [content]

    chunks = []
    cur = []
    cur_len = 0
    fence = None  # the opening fence line currently in effect, e.g. "```python"

    def flush():
        nonlocal cur, cur_len
        if not cur:
            return
        body = "\n".join(cur)
        if fence is not None:
            body += "\n```"
        chunks.append(body)
        cur = []
        cur_len = 0
        if fence is not None:
            cur.append(fence)
            cur_len = len(fence) + 1

    for raw_line in content.split("\n"):
        pieces = [raw_line] if len(raw_line) <= limit else _hard_split(raw_line, limit)
        for line in pieces:
            if cur and cur_len + len(line) + 1 > limit:
                flush()
            cur.append(line)
            cur_len += len(line) + 1
            stripped = line.strip()
            if stripped.startswith("```"):
                fence = None if fence is not None else line
    if cur:
        body = "\n".join(cur)
        if fence is not None:
            body += "\n```"
        chunks.append(body)
    return [c for c in chunks if c.strip()]


_GMAIL_MD_LINK = re.compile(r"\]\((https://mail\.google\.com/[^)\s<>]+)\)")
_GMAIL_BARE = re.compile(r"(?<![<(])(https://mail\.google\.com/[^\s)<>]+)")


def quiet_gmail_links(content):
    """Wrap Gmail URLs so Discord shows no preview box for them.

    A Gmail link unfurls into a generic "Gmail is email that's intuitive..."
    box that carries nothing about the thread. Suppress generic previews
    to reduce clutter. Wrapping the URL in <> keeps the link and
    drops the box. Other links keep their previews.
    """
    if not content or "mail.google.com" not in content:
        return content
    content = _GMAIL_MD_LINK.sub(lambda m: f"](<{m.group(1)}>)", content)
    return _GMAIL_BARE.sub(lambda m: f"<{m.group(1)}>", content)


def _send_one(channel_id, content, token, max_retries=3, files=None, components=None):
    # Reject tailnet, localhost and private-network links because recipients
    # may be reading Discord from a device without access to the network.
    # Fail CLOSED in normal channels. #errors gets a defanged copy so an
    # alert is never silenced. Rule id: no-private-links-in-discord.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import private_link_guard  # noqa: E402
    _pok, _pwhy, content = private_link_guard.check(channel_id, content)
    if not _pok:
        raise ValueError(_pwhy)
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    files = files or []
    body = {"content": quiet_gmail_links(content)}
    if components:
        body["components"] = components
    payload = json.dumps(body)
    import time
    for attempt in range(max_retries):
        if files:
            cmd = [
                "curl", "-s", "--retry", "0" if max_retries == 1 else "3", "--retry-delay", "5",
                "--retry-connrefused", "--connect-timeout", "10",
                "-X", "POST",
                "--config", "-",
                # --form-string (not -F) so payload_json is sent literally. With -F,
                # curl interprets a leading @/< as a file include and treats ;type=
                # etc. as field params, corrupting JSON that contains those chars and
                # triggering Discord 50035 PAYLOAD_JSON_INVALID. File parts below keep
                # -F because they intentionally use @ for upload.
                "--form-string", f"payload_json={payload}",
            ]
            for idx, file_path in enumerate(files):
                cmd.extend(["-F", f"files[{idx}]=@{file_path}"])
            cmd.append(url)
        else:
            cmd = [
                "curl", "-s", "--retry", "0" if max_retries == 1 else "3", "--retry-delay", "5",
                "--retry-connrefused", "--connect-timeout", "10",
                "-X", "POST",
                "--config", "-",
                "-H", "Content-Type: application/json",
                "-d", payload,
                url,
            ]
        result = subprocess.run(
            cmd,
            input=auth_config(token),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            if attempt < max_retries - 1:
                print(f"Attempt {attempt + 1} failed (curl exit {result.returncode}), retrying in {10 * (attempt + 1)}s...")
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError(f"curl failed after {max_retries} attempts: {result.stderr}")
        try:
            resp = json.loads(result.stdout)
            if "id" in resp:
                return resp
            # Discord error response
            if attempt < max_retries - 1:
                print(f"Attempt {attempt + 1} got error: {result.stdout[:200]}, retrying in {10 * (attempt + 1)}s...")
                time.sleep(10 * (attempt + 1))
                continue
            return resp
        except json.JSONDecodeError:
            if attempt < max_retries - 1:
                print(f"Attempt {attempt + 1} got non-JSON response, retrying in {10 * (attempt + 1)}s...")
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError(f"Non-JSON response after {max_retries} attempts: {result.stdout[:200]}")


def send_message(channel_id, content, token, max_retries=3, files=None, components=None, job_output=None):
    """Send content to Discord, splitting automatically past the 2000-char limit.

    Callers never need to chunk themselves. Chunks are sent in order; files and
    components ride on the final chunk so buttons/attachments land at the end.
    Returns the Discord response for the last chunk (the one carrying files and
    components), matching the previous single-message contract.
    """
    if files:
        # Check attachment paths before sending files to Discord.
        # Apply the sensitive-path filter to every attachment and
        # refuse obviously sensitive paths.
        _DENY = (".env", "id_rsa", "id_ed25519", ".pem", ".p12", ".key", "keychain",
                 "credentials", "secrets", ".netrc", "/.aws/", "/.ssh/", "token")
        _bad = [f for f in files if any(d in str(f).lower() for d in _DENY)]
        if _bad:
            raise ValueError(f"Refusing to attach sensitive file path(s): {_bad}")
    # Apply the Gmail link wrapping before the parts are hashed into a job
    # delivery receipt. _send_one wraps again (a no-op on wrapped links); doing it
    # only there can cause a delivery receipt mismatch for Gmail links
    # when the sent text differs from the hashed text.
    content = quiet_gmail_links(content or "")
    parts = split_message(content)
    if len(parts) <= 1 and not job_output:
        return _send_one(channel_id, content, token, max_retries=max_retries,
                         files=files, components=components)
    ledger = None
    if job_output:
        # Persist intent before the first HTTP POST. Capture each acknowledged part
        # immediately; an uncertain result never authorizes an automatic resend.
        sys.path.insert(0, os.path.join(VAULT, 'x_System/Assistant/scripts'))
        import job_outcome
        ledger = job_outcome.Ledger()
        attempt_id = os.environ.get('JOB_ATTEMPT_ID', '')
        attempt = ledger.get(attempt_id)
        artifact_hash = ''
        declared = (attempt.get('contract') or {}).get('outputs') or []
        if job_output not in declared:
            # Fail with the real reason before any artifact check. A job that is not
            # registered for this output (for example a status ping calling
            # --job-output brief) must not be reported as a failed brief artifact.
            raise ValueError(f'delivery_outside_contract: this job declares outputs {declared}, '
                             f'not {job_output!r}; register it in job-contracts.json')
        if job_output == 'brief':
            fact = job_outcome.brief_facts(VAULT, attempt['occurrence_date'], attempt['run_id'], attempt['mode'])
            if fact['status'] != 'passed':
                raise ValueError('Brief must pass its artifact contract before delivery')
            artifact_hash = fact['sha256']
        ledger.prepare_delivery(attempt_id, job_output, channel_id, parts, artifact_hash,
            job_outcome.components_digest(components) if components else '')
        max_retries = 1
    last = None
    total = len(parts)
    for idx, part in enumerate(parts):
        is_last = idx == total - 1
        last = _send_one(
            channel_id,
            part,
            token,
            max_retries=max_retries,
            files=files if is_last else None,
            components=components if is_last else None,
        )
        if not isinstance(last, dict) or "id" not in last:
            raise RuntimeError(
                f"send failed on chunk {idx + 1}/{total}: {json.dumps(last)[:300]}"
            )
        if ledger:
            ledger.delivery_part(attempt_id, job_output, idx, last)
    return last


TEXT_BODY_EXT = (".txt", ".md")
TEXT_BODY_MAX = 12000  # about 6 messages; a longer text file is a real document, keep it attached


def text_file_as_body(message, files):
    """A lone text file with no message is the message: return (body, remaining files).

    A caller intending to send message text may accidentally supply
    `--file post.txt`. argparse can interpret this as short for --files, producing
    an empty message with a text attachment. Normalize it before validating the message.
    """
    if (message or "").strip() or len(files) != 1 or not files[0].lower().endswith(TEXT_BODY_EXT):
        return message, files
    try:
        with open(files[0], encoding="utf-8") as fh:
            body = fh.read().strip()
    except (OSError, UnicodeDecodeError):
        return message, files
    return (body, []) if body and len(body) <= TEXT_BODY_MAX else (message, files)


def _unescape_literal_newlines(text):
    """Turn literal backslash-n into real line breaks outside code.

    A shell command can pass literal newline escapes inside a double-quoted zsh
    string, leaving visible escape sequences in the delivered message.
    Prose posts never mean a literal backslash-n; code spans and fences keep it.
    """
    if not text or "\\n" not in text:
        return text
    out = []
    for i, fence_part in enumerate(re.split(r"(```.*?```)", text, flags=re.S)):
        if i % 2:
            out.append(fence_part)
            continue
        pieces = re.split(r"(`[^`\n]*`)", fence_part)
        for j, piece in enumerate(pieces):
            if j % 2 == 0:
                piece = re.sub(r"(?<!\\)\\n", "\n", piece)
            out.append(piece)
    return "".join(out)


def main():
    # Hard block: when SUPPRESS_AGENT_NOTIFICATIONS=1 is set (by pipeline wrappers),
    # agents cannot send messages even if they try. Only the wrapper unsets this.
    if os.environ.get("SUPPRESS_AGENT_NOTIFICATIONS") == "1":
        print("BLOCKED: send_message.py called with SUPPRESS_AGENT_NOTIFICATIONS=1. Agents must not post notifications.")
        return 0

    parser = argparse.ArgumentParser(description="Send a Discord message")
    parser.add_argument(
        "--channel-id",
        required=True,
        help="Discord channel ID or alias (review, daily-brief, google-drive)",
    )
    parser.add_argument("--message", default="", help="Message content")
    parser.add_argument(
        "--files",
        default="",
        help="Comma-separated local file paths to attach to the message",
    )
    parser.add_argument(
        "--message-file",
        default="",
        help="Path to a text file whose contents are the message (use this for long replies)",
    )
    parser.add_argument(
        "--mention-owner",
        action="store_true",
        help="Prepend the configured user mention to the message",
    )
    parser.add_argument(
        "--components-json",
        default="",
        help="JSON string for Discord message components (action rows with buttons)",
    )
    parser.add_argument(
        "--components-file",
        default="",
        help="Path to a JSON file containing message components",
    )
    parser.add_argument('--job-output', choices=['brief', 'status'],
                        help='Record a run-bound receipt; requires JOB_ATTEMPT_ID from run-cron')
    parser.add_argument('--no-retry', action='store_true',
                        help='Use protected credentials and attempt each POST once; do not repeat uncertain sends')
    args = parser.parse_args()

    channel_id = CHANNEL_ALIASES.get(args.channel_id, args.channel_id)
    message = _unescape_literal_newlines(args.message)
    if args.message_file:
        if message.strip():
            parser.error("use --message or --message-file, not both")
        with open(args.message_file, encoding="utf-8") as fh:
            message = fh.read().strip()
        if not message:
            parser.error("--message-file is empty")
    # Runs before every gate below, so the gates read the words that will be posted.
    files = [f.strip() for f in args.files.split(",") if f.strip()]
    message, files = text_file_as_body(message, files)
    if args.mention_owner:
        message = f"{ZP_MENTION} {message}"

    # cx-chat protocol guardrail: #chat top-level (channel 100000000004857199) must
    # never receive a direct send. The listener is required to call dispatch.py which
    # creates a thread; workers then send into the new thread id, not the parent #chat
    # channel. If you hit this, you skipped dispatch.py. To bypass intentionally (e.g.,
    # for system migration messages), set ALLOW_CX_CHAT_DIRECT_SEND=1.
    if channel_id == "100000000004857199" and not os.environ.get("ALLOW_CX_CHAT_DIRECT_SEND"):
        print(
            "BLOCKED: direct send to #chat (100000000004857199) violates the cx-chat protocol. "
            "Run dispatch.py top-level first to create a thread, then send into the thread id. "
            "Override with ALLOW_CX_CHAT_DIRECT_SEND=1 if this is intentional.",
            file=sys.stderr,
        )
        return 3

    # Deploy-blocker gate: refuse a "deploy/credential blocked" report
    # for a site that x_System/Scripts/deploy-access-check.py can still deploy on this
    # host. Check all authorized deployment methods before reporting that none
    # are available. Fails open on its own errors so Discord never goes silent.
    try:
        _scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "..", "Scripts")
        sys.path.insert(0, os.path.normpath(_scripts))
        import deploy_blocker_gate  # noqa: E402
        _ok, _why = deploy_blocker_gate.check(message)
        if _why:
            print(_why, file=sys.stderr)
        if not _ok:
            return 3
    except Exception as exc:  # noqa: BLE001
        print(f"deploy-blocker gate skipped ({type(exc).__name__}: {exc})", file=sys.stderr)

    # Slack-search absence gate: refuse unsupported "could not search Slack" /
    # "keyword search unreadable (no scope)" claims. Check the available search
    # path. A tool error is never an absence claim. Fails open on its own errors.
    try:
        import slack_search_absence_gate  # noqa: E402
        _sok, _swhy = slack_search_absence_gate.check(message)
        if _swhy:
            print(_swhy, file=sys.stderr)
        if not _sok:
            return 3
    except Exception as exc:  # noqa: BLE001
        print(f"slack-search gate skipped ({type(exc).__name__}: {exc})", file=sys.stderr)

    # Push gate: keep recurring notifications concise and make the requested
    # action easy to identify without reading a long message.
    # A gated recurring job (push_gate.GATED_JOBS) may post to Owner only through
    # x_System/Scripts/push_gate.py post, which lints the shape and the pile-up and
    # sets PUSH_GATE_TOKEN to the sha256 of the exact message. #errors stays open.
    _job = os.environ.get("JOB_NAME", "")
    if _job and str(channel_id) != "100000000007366903":
        try:
            sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
            import push_gate  # noqa: E402
            if _job in push_gate.GATED_JOBS:
                import hashlib as _hl
                if os.environ.get("PUSH_GATE_TOKEN") != _hl.sha256(message.strip().encode()).hexdigest():
                    print(f"BLOCKED: {_job} posts to Owner only through push_gate.py post "
                          "(one action, one version, one link)", file=sys.stderr)
                    return 3
        except Exception as exc:  # noqa: BLE001
            print(f"BLOCKED: push gate unavailable ({type(exc).__name__}: {exc})", file=sys.stderr)
            return 3

    # One asker per task: a task with a live pulse belongs to that pulse. Enforce this check
    # for task reminders. If the check fails open, the daily pulse check can still detect duplicates.
    if _job == "task-helper" and str(channel_id) != "100000000007366903":
        import re as _re
        import subprocess as _sp
        for _task in sorted(set(_re.findall(r"\bTH-[0-9a-f]{6,}\b", message))):
            try:
                _own = _sp.run([sys.executable, "__HARNESS_HOME__/x_System/Skills/automations/project-pulse/scripts/pulse.py",
                                "owned", "--task", _task], capture_output=True, text=True, timeout=30)
            except Exception as exc:  # noqa: BLE001
                print(f"pulse owner check skipped ({type(exc).__name__}: {exc})", file=sys.stderr)
                continue
            if _own.returncode == 0 and "owned by pulse" in _own.stdout:
                print(f"BLOCKED: {_task} is {_own.stdout.strip()}. Its pulse asks them itself. Drop this task from the post and "
                      "pick another one.", file=sys.stderr)
                return 3

    # Draft-without-card gate: keep the Gmail draft synchronized with the
    # approval card so the reviewer can approve the exact message presented.
    # A post holding a draft body (To/Subject, or a
    # greeting plus sign-off block) needs a live Approve card in this channel with
    # the same text. The card itself posts by direct API (post_card_atomically).
    # This gate fails CLOSED, including when the gate itself cannot load.
    try:
        import draft_post_gate  # noqa: E402
        _dok, _dwhy = draft_post_gate.check(channel_id, message)
        if not _dok:
            print(_dwhy, file=sys.stderr)
            return 3
    except Exception as exc:  # noqa: BLE001
        # Fails CLOSED: a broken gate
        # must never let a draft through. Only #errors stays open, so the alert
        # about the broken gate itself can still post.
        if str(channel_id) != "100000000007366903":
            print(f"BLOCKED: draft-post gate unavailable ({type(exc).__name__}: {exc}); "
                  "post refused until the gate loads", file=sys.stderr)
            return 3
        print(f"draft-post gate unavailable ({type(exc).__name__}: {exc}); #errors post allowed",
              file=sys.stderr)

    # Approval-ask gate (rule approval-asks-stand-alone): each request must
    # explain the proposed action, the rationale and the consequences of
    # the decision. A post carrying "Type NN to approve"
    # must let them decide cold: items by name, now and after, why, against, if no. Two model
    # judges, either FAIL blocks; fails CLOSED except in #errors.
    if str(channel_id) != "100000000007366903":
        try:
            sys.path.insert(0, "__HARNESS_HOME__/x_System/Assistant/scripts")
            import approval_clarity  # noqa: E402
            if approval_clarity.carries_code(message):
                _aok, _awhy = approval_clarity.check_message(message)
                if not _aok:
                    print(_awhy, file=sys.stderr)
                    return 3
        except Exception as exc:  # noqa: BLE001
            print(f"BLOCKED: approval-ask gate unavailable ({type(exc).__name__}: {exc})", file=sys.stderr)
            return 3

    # Voice-first gate: use the voice guide when checking social copy intended
    # for manual posting. Such copy can skip post.py, so a copy block
    # headed LinkedIn / X / Facebook / Instagram / Threads needs a voice-backed anti-slop PASS for
    # its exact bytes. Fails CLOSED except in #errors.
    if str(channel_id) != "100000000007366903":
        try:
            import importlib.util as _ilu
            _vlp = "__HARNESS_HOME__/x_System/Skills/marketing/voice-lab/scripts/voice_lab.py"
            _spec = _ilu.spec_from_file_location("voice_lab", _vlp)
            _vl = _ilu.module_from_spec(_spec)
            _spec.loader.exec_module(_vl)
            _vok, _vwhy = _vl.paste_gate(message)
            if not _vok:
                print(_vwhy, file=sys.stderr)
                return 3
        except Exception as exc:  # noqa: BLE001
            print(f"BLOCKED: voice-first gate unavailable ({type(exc).__name__}: {exc})", file=sys.stderr)
            return 3

    # Private-link gate (rule no-private-links-in-discord): refuse up front with a
    # clear reason instead of a mid-send exception. _send_one enforces it again.
    try:
        import private_link_guard  # noqa: E402
        _pok, _pwhy, message = private_link_guard.check(channel_id, message)
    except Exception as exc:  # noqa: BLE001
        _pok, _pwhy = False, f"BLOCKED: private-link gate unavailable ({type(exc).__name__}: {exc})"
    if not _pok:
        print(_pwhy, file=sys.stderr)
        return 3

    # Buried-blocker gate (rule reply-to-owner): refuses a "Gap:" label and an
    # opening that hides a serious problem.
    # Model-judged, conversation threads only. Runs last because it is the slowest. Fails open on
    # its own errors: it orders a reply, it does not protect a send.
    if not args.job_output and not os.environ.get("JOB_NAME"):
        try:
            import buried_blocker_gate  # noqa: E402
            _bok, _bwhy = buried_blocker_gate.check(channel_id, message)
            if _bwhy:
                print(_bwhy, file=sys.stderr)
            if not _bok:
                return 3
        except Exception as exc:  # noqa: BLE001
            print(f"buried-blocker gate skipped ({type(exc).__name__}: {exc})", file=sys.stderr)

    token = load_job_token() if args.job_output or args.no_retry else load_token()

    # Video delivery gate: refuse a rendered video attachment with no
    # QA stamp for that exact file. A passing stamp posts freely; a failing stamp
    # requires the message to name its failing gates. See video_delivery_gate.py.
    try:
        sys.path.insert(0, os.path.normpath(_scripts))
        import video_delivery_gate  # noqa: E402
        _vok, _vwhy = video_delivery_gate.check(files, message)
        if _vwhy:
            print(_vwhy, file=sys.stderr)
        if not _vok:
            return 3
    except Exception as exc:  # noqa: BLE001
        print(f"video-delivery gate skipped ({type(exc).__name__}: {exc})", file=sys.stderr)
    components = None
    if args.components_json:
        components = json.loads(args.components_json)
    elif args.components_file:
        with open(args.components_file) as fh:
            components = json.load(fh)
    try:
        validate_components(components)
    except ValueError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2
    # One poster at a time per thread: the
    # reply and the card move below it happen as one step, so another poster's card
    # or reply cannot land in between. The lock never blocks a post for long and
    # never raises (thread_lock.py).
    try:
        import contextlib
        import thread_lock  # noqa: E402
        _post_lock = thread_lock.channel_lock(channel_id)
    except Exception:  # noqa: BLE001
        import contextlib
        _post_lock = contextlib.nullcontext()
    with _post_lock:
        result = send_message(channel_id, message, token, max_retries=1 if args.no_retry else 3,
                              files=files, components=components, job_output=args.job_output)

        # Only report success when Discord returned a real message id. Without this guard
        # an error response (e.g. 50035 on a failed attachment) could print
        # "Sent ... (id: unknown)" and exit 0, masking a failed send.
        msg_id = result.get("id")
        if not msg_id:
            print(
                f"SEND FAILED to channel {channel_id}: {json.dumps(result)[:300]}",
                file=sys.stderr,
            )
            return 1
        print(f"Sent to channel {channel_id}: {result.get('content', '')} (id: {msg_id})")

        # Card after reply (card_hold.py, switch OFF by default): a card that was
        # held for this reply posts right below it, under the same lock. With the
        # switch off nothing is ever held, so this finds nothing and does nothing.
        try:
            import card_hold  # noqa: E402
        except Exception:  # noqa: BLE001  module not importable here: nothing was held either
            card_hold = None
        if card_hold is not None:
            try:
                for _h in card_hold.release(str(channel_id), reason="reply posted"):
                    print(f"held card {_h.get('sha')}: {_h.get('status')} {_h.get('why', '')}".rstrip())
            except Exception as exc:  # noqa: BLE001  never undo a posted reply
                print(f"card_hold release skipped: {exc}", file=sys.stderr)

        # Approve button always at the bottom (rule drafts-always-staged-with-approve-button):
        # a reply posted after a fresh card re-posts that card below it. Best effort, bounded.
        if not components and not args.job_output and os.environ.get("CARD_TO_BOTTOM_DISABLE") != "1":
            try:
                ctb = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "card_to_bottom.py"),
                                      "--channel-id", str(channel_id), "--after-message-id", str(msg_id)],
                                     capture_output=True, text=True, timeout=60)
                if (ctb.stdout or "").strip():
                    print(ctb.stdout.strip())
            except Exception as exc:  # noqa: BLE001
                print(f"card_to_bottom skipped: {exc}", file=sys.stderr)

    # Video Lab finalize: phase 2 of the two-phase registration that
    # prevents a circular dependency. Phase 1 (add_video_lab_entry.py, no --message-id)
    # runs BEFORE the post and satisfies video_delivery_gate.py above. Now that the
    # post succeeded and we have the real message id, fill it into the pending entry
    # automatically so no separate manual step is needed. Best effort: a failure here
    # never undoes the successful send.
    for _f in files:
        # _f is the file actually posted, which may be a compressed
        # Discord copy, not the master registered in phase 1, so its own <_f>.videolab.json rarely
        # exists. Resolve through stamp_discord_copy.py's mapping first (its sibling *.gate.json
        # carries discord_md5 -> master_md5), same lookup add_video_lab_entry.py --finalize now does
        # internally; fall back to the direct marker path for a file that IS the master.
        _marker_path = _f + ".videolab.json"
        if not os.path.exists(_marker_path):
            try:
                import hashlib as _hashlib
                from pathlib import Path as _Path
                _h = _hashlib.md5(open(_f, "rb").read()).hexdigest()
                for _gf in _Path(_f).resolve().parent.glob("*.gate.json"):
                    try:
                        _s = json.load(open(_gf))
                    except Exception:  # noqa: BLE001
                        continue
                    if (_s.get("copy_md5") or _s.get("discord_md5")) == _h and _s.get("master"):
                        _cand = _s["master"] + ".videolab.json"
                        if os.path.exists(_cand):
                            _marker_path = _cand
                            break
            except Exception:  # noqa: BLE001
                pass
        if not os.path.exists(_marker_path):
            continue
        try:
            _marker = json.load(open(_marker_path))
        except Exception:  # noqa: BLE001
            continue
        if not _marker.get("pendingPost"):
            continue
        try:
            _entry_script = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..", "..", "..", "..", "marketing", "create", "video", "_contracts", "scripts",
                "add_video_lab_entry.py",
            )
            # --local-master stays _f (the posted file): add_video_lab_entry.py --finalize resolves
            # it through the same stamp_discord_copy mapping on its own side.
            _r = subprocess.run(
                [sys.executable, os.path.normpath(_entry_script), "--finalize",
                 "--local-master", _f, "--thread-id", str(channel_id), "--message-id", str(msg_id)],
                capture_output=True, text=True, timeout=120,
            )
            print(_r.stdout.strip())
            if _r.returncode != 0:
                print(f"Video Lab finalize failed for {_f} (non-fatal, send already succeeded): {_r.stderr.strip()}",
                      file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            print(f"Video Lab finalize skipped for {_f} (non-fatal): {type(exc).__name__}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
