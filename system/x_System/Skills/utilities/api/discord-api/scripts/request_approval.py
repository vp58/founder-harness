#!/usr/bin/env python3
"""Request a Discord approval for an outbound draft (One-Click Outbox).

Stage-only, VALIDATE-FIRST. Before anything is posted to Owner, this script runs
EVERY send-time check via the executing gate script's --validate-only mode,
using the marker-watcher's own command builders so the validated argv equals the
executed argv. Bare auto-linkable Slack tokens are auto-wrapped, the token sha is
computed exactly the way the gate canonicalizes it, and the approval JSON is
synced to the final text hash. If ANY check fails, nothing is staged and nothing
is posted: an approval prompt is never shown for a send that could fail after
the click (P0).

On validation pass it durably STAGES the send (pending/<sha>.json, fsynced),
posts the draft review packet, then posts a standalone token message
(content: only `send sha:<prefix>`, per the P0 UX rule) carrying a one-click
Approve/Reject button row. The button custom_id encodes the sha prefix so any
daemon instance can resolve the pending file after a restart. The typed token
remains an equivalent fallback.

Approval triggers (either): Owner clicking Approve (the router converts the
Discord-verified click into a durable channel message), or Owner typing
`send sha:<prefix>`. The marker-watcher daemon is the single executor either
way: it verifies approver identity server-side, claims the pending file with an
atomic rename, and runs the outbound gate script.

--send-operation is mandatory (no bare prompts). --no-wait is accepted for
backward compatibility; behavior is always stage-and-exit.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.machinery
import importlib.util
import json
import threading
import os
import re
import subprocess
import sys
import urllib.error
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
SCRIPT_DIR = Path(__file__).resolve().parent
SEND_MESSAGE = SCRIPT_DIR / "send_message.py"
PENDING_DIR = VAULT / "x_System/Assistant/discord-gateway/pending"
MARKER_WATCHER = VAULT / "x_System/Assistant/discord-gateway/marker-watcher.py"
SLACK_SCRIPTS = VAULT / "x_System/Skills/utilities/api/slack-api/scripts"
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner
DEFAULT_APPROVER = _owner.get("approver_id") or ""      # your id in the chat app (owner.yaml)
APPROVAL_PREFIX_LEN = 12  # pinned; the daemon and the P0 UX rule assume 12.
PRODUCT_CHARS = ("\u2014", "\u2013")  # em dash, en dash (escaped): banned in all outbound text


ERRORS_CHANNEL = "100000000007366903"

# STAGING NEVER HANGS (P0).
# Every pre-stage check runs under a hard time limit, and
# the whole run has one time budget. For an email card, a check that runs out of time becomes
# a warning on the card and is re-run by the send gate after the tap (rule
# drafts-never-blocked-by-send-gates), so the card still posts. For a Slack or Teams card it
# fails fast with "timed out", which the retrier treats as "could not check", never a veto.
# Each step is written to a trace file, so a running or killed staging run always shows
# which step it was in (stage_when_ready.py --status reads it).
STAGE_BUDGET_SEC = float(os.environ.get("STAGE_BUDGET_SEC", "600"))
STAGE_POST_RESERVE = 30.0  # kept back for posting the card itself
STAGE_TRACE_DIR = VAULT / "x_System/Assistant/logs/stage-trace"
_STAGE: dict = {"t0": None}


def _stage_left() -> float:
    """Seconds left of this staging run's time budget."""
    if _STAGE["t0"] is None:
        return STAGE_BUDGET_SEC
    return STAGE_BUDGET_SEC - (time.monotonic() - _STAGE["t0"])


def _stage_trace(step: str, **kw) -> None:
    path = os.environ.get("STAGE_TRACE_FILE")
    if not path:
        return
    try:
        with open(path, "a") as fh:
            fh.write(json.dumps({"t": round(time.time(), 1), "step": step, "pid": os.getpid(), **kw}) + "\n")
    except Exception:  # noqa: BLE001  tracing never breaks staging
        pass


def run_bounded(label: str, fn, cap: float):
    """Run one pre-stage check under a hard limit: its own cap, or what is left of the
    staging budget, whichever is shorter. Returns ("ok", value), ("timeout", why) or
    ("skipped", why). An exception inside the check is re-raised here, so each caller's
    own error handling still applies. A timed-out check keeps running in a daemon thread
    that the process does not wait for."""
    import threading
    _stage_trace(label)
    left = _stage_left() - STAGE_POST_RESERVE
    if left <= 5:
        return "skipped", (f"not run before staging, the {STAGE_BUDGET_SEC:.0f}s staging time budget "
                           "was used up (timed out)")
    limit = min(cap, left)
    box: dict = {}

    def target():
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001  handed back to the caller below
            box["error"] = exc

    t = threading.Thread(target=target, daemon=True, name=f"stage-{label}")
    t.start()
    t.join(limit)
    if t.is_alive():
        return "timeout", f"did not finish within {limit:.0f}s (timed out)"
    if "error" in box:
        raise box["error"]
    return "ok", box.get("value")


def run_group(cmd: list, timeout: float) -> subprocess.CompletedProcess:
    """subprocess.run that kills the whole process group on timeout, so a timed-out gate
    leaves no model judge or Gmail reader running behind it."""
    import signal
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            try:
                proc.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def _load_module(name: str, path: Path):
    """Load a python file (even a dashed filename) as a module."""
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_CANONICAL_SIG_BLOCK = "--\nthe owner\nCofounder & CEO\nYourProduct | YourCompany | site-b\n"
_TRAILING_SIGNOFF_RE = re.compile(r"\n(Thanks|Cheers),[ \t]*\nOwner[ \t]*\s*$", re.IGNORECASE)


def _auto_append_signature(body_path: Path, account: str) -> bool:
    """Append the canonical work signature block (comms/email SKILL.md "Email
    Signature") when the body ends with a typed sign-off and has no "--" block.
    Only for the accounts the QA gate holds to that block (company.example and the
    personal gmail.com mailbox). Returns True when the file was changed."""
    acct = (account or "").strip().lower()
    if not (acct in ("work", "personal") or acct.endswith("@company.example") or acct.endswith("@gmail.com")):
        return False
    try:
        body = body_path.read_text()
    except OSError:
        return False
    if re.search(r"(?m)^\s*--\s*$", body) or not _TRAILING_SIGNOFF_RE.search(body):
        return False
    body_path.write_text(body.rstrip() + "\n\n" + _CANONICAL_SIG_BLOCK)
    print("NOTE: appended the canonical signature block (missing_full_signature auto-fix).", file=sys.stderr)
    return True


def load_text(value: str, file_path: str) -> str:
    if file_path:
        return Path(file_path).read_text()
    return value


def split_message(text: str, limit: int = 1850) -> list[str]:
    """Fence-safe split for multi-chunk draft cards.

    The old splitter cut at the nearest newline, so a chunk ended inside the
    ```text draft box: the rest of the draft rendered as loose text and the
    stray closing fence wrapped the footer in a code box. Now an open fence is
    closed at the end of a chunk and reopened at the start of the next one.
    """
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    fence: str | None = None

    def flush() -> None:
        nonlocal cur, cur_len
        if not cur:
            return
        body = "\n".join(cur)
        if fence is not None:
            body += "\n```"
        chunks.append(body.rstrip())
        cur, cur_len = [], 0
        if fence is not None:
            cur, cur_len = [fence], len(fence) + 1

    budget = limit - 8  # room for an injected closing fence
    for raw in text.split("\n"):
        pieces = [raw]
        if len(raw) > budget:
            pieces = [raw[i:i + budget] for i in range(0, len(raw), budget)]
        for line in pieces:
            if cur and cur_len + len(line) + 1 > budget:
                flush()
            cur.append(line)
            cur_len += len(line) + 1
            if line.strip().startswith("```"):
                fence = None if fence is not None else line.strip()
    if cur:
        body = "\n".join(cur)
        if fence is not None:
            body += "\n```"
        chunks.append(body.rstrip())
    return [c for c in chunks if c.strip() and c.strip() != "```text\n```"]


# Discord message flag: no link preview boxes. Without it every Gmail link on a
# card can generate a generic Gmail link preview.

SUPPRESS_EMBEDS = 4

_COVERAGE_RE = re.compile(
    r"all sources: searched (\d+):.*?(?:; UNCHECKED (\d+):.*?)?(?=; (?:prior-context )?judge \w+|$)",
    re.S)


def compact_check_line(line: str, cap: int = 260) -> str:
    """One readable line per check on the card.

    The sweep's coverage tail (every source name plus raw adapter errors, once a
    Linear JSON error body) made the header over 1,800 characters, which is what
    pushed the draft box across two messages. The card shows counts only; the
    full coverage stays in the sweep log.
    """
    line = re.sub(r"\s+", " ", str(line or "")).strip()
    line = _COVERAGE_RE.sub(
        lambda m: f"sources: {m.group(1)} searched" + (f", {m.group(2)} unchecked" if m.group(2) else ""),
        line)
    line = re.sub(r"(topic terms|terms) [^;]*;", "", line).replace("  ", " ")
    if len(line) > cap:
        cut = line.rfind(" ", 0, cap)
        line = line[: cut if cut > cap // 2 else cap].rstrip(" ,;") + " ..."
    return line


def send_discord_message(channel_id: str, message: str) -> str:
    """Post one message via send_message.py and return its message id."""
    cmd = [sys.executable, str(SEND_MESSAGE), "--channel-id", channel_id, "--message", message]
    # The card's own chunks must never move an older card between them (card_to_bottom.py).
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=45,
                            env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
    if result.returncode != 0:
        raise SystemExit(f"Discord send failed: {result.stderr.strip() or result.stdout.strip()}")
    match = re.search(r"\(id:\s*(\d+|unknown)\)", result.stdout)
    if not match or match.group(1) == "unknown":
        raise SystemExit(f"Could not parse Discord message id from send output: {result.stdout.strip()}")
    return match.group(1)


def load_discord_token() -> str:
    """Bot token via env, plugin .env, or Keychain (never printed)."""
    if os.environ.get("DISCORD_BOT_TOKEN"):
        return os.environ["DISCORD_BOT_TOKEN"].strip()
    env_path = Path.home() / ".claude/channels/discord/.env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            if line.startswith("DISCORD_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    get_secret = VAULT / "x_System/Scripts/get-secret.sh"
    res = subprocess.run(
        [str(get_secret), "discord-bot-token"], capture_output=True, text=True,
        env={**os.environ, "THE_SYSTEM_SECRET_DISABLE_FILE_FALLBACK": "1"}, timeout=25,
    )
    if res.returncode != 0:
        raise SystemExit(res.stderr.strip() or "Discord token unavailable")
    return res.stdout.strip()


def load_discord_token_retry(attempts: int = 3) -> str:
    """Load the bot token ONCE, before any card message posts (otherwise,
    the draft chunks may post before the token read for the
    Approve button timed out after 10 s, leaving a draft with no button). A read that
    still fails raises a transient "unavailable" error, so the retrier tries again
    later and nothing reaches the thread."""
    last = ""
    for i in range(attempts):
        try:
            tok = load_discord_token()
            if tok:
                return tok
            last = "empty token"
        except subprocess.TimeoutExpired:
            last = "token read timed out"
        except SystemExit as exc:
            last = str(exc.code)[:200]
        time.sleep(3 * (i + 1))
    raise SystemExit(f"Discord token temporarily unavailable ({last}); no card message posted")


def _discord_call(method: str, path: str, token: str, body: dict | None = None,
                  attempts: int = 3) -> dict:
    """One Discord REST call with bounded retries on 429, 5xx and network errors."""
    last = ""
    for i in range(attempts):
        req = urllib.request.Request(
            f"https://discord.com/api/v10{path}", method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                     "User-Agent": "HarnessRequestApproval/3.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            last = f"HTTP {exc.code} {detail}"
            if exc.code != 429 and exc.code < 500:
                break
            retry_after = 2.0
            try:
                retry_after = float(json.loads(detail).get("retry_after", 2.0))
            except Exception:  # noqa: BLE001
                pass
            time.sleep(min(retry_after, 10.0) + i)
        except Exception as exc:  # noqa: BLE001  network, timeout
            last = f"{type(exc).__name__}: {exc} (timed out or unavailable)"
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Discord {method} {path.split('/')[-1]} failed: {last}")


def button_body(sha_prefix: str) -> dict:
    """Token message. A card that owes a send check gets a DISABLED Approve
    button (card_buttons.py, rule ready-before-shown): a button is
    never offered for a send we already know the gate will refuse."""
    sys.path.insert(0, str(SCRIPT_DIR))
    import card_buttons  # noqa: E402
    ready, why = card_buttons.is_ready_by_sha(sha_prefix)
    return card_buttons.button_payload(sha_prefix, ready, why)


def post_card_atomically(channel_id: str, chunks: list[str], sha_prefix: str,
                         token: str | None = None) -> tuple[list[str], str]:
    """Post the draft chunks and the Approve button as one unit: button or nothing.

    P0: never show a card without an
    approve button. The token is read before the first post. If any chunk or the
    button message fails after retries, every chunk already posted is deleted, so
    Owner never sees a draft without its button. Raises SystemExit with a transient
    message so stage_when_ready.py retries quietly.
    """
    token = token or load_discord_token_retry()
    posted: list[str] = []
    try:
        for chunk in chunks:
            posted.append(str(_discord_call("POST", f"/channels/{channel_id}/messages",
                                            token, {"content": chunk,
                                                    "flags": SUPPRESS_EMBEDS})["id"]))
        token_id = str(_discord_call("POST", f"/channels/{channel_id}/messages",
                                     token, button_body(sha_prefix))["id"])
        if not token_id:
            raise RuntimeError("button message returned no id")
        return posted, token_id
    except BaseException as exc:  # noqa: BLE001  includes SystemExit, KeyboardInterrupt
        removed = 0
        for mid in posted:
            try:
                _discord_call("DELETE", f"/channels/{channel_id}/messages/{mid}", token)
                removed += 1
            except Exception:  # noqa: BLE001
                pass
        kind = ("refused by Discord" if re.search(r"HTTP 4(?!29)\d\d", str(exc))
                else "temporarily unavailable")
        raise SystemExit(f"Card post {kind}, rolled back {removed} of "
                         f"{len(posted)} draft messages so no buttonless draft remains: {exc}")


def send_discord_message_with_buttons(channel_id: str, message: str, sha_prefix: str) -> str:
    """Post the token message WITH an Approve/Reject button row, return message id.

    The button custom_ids encode the pending sha prefix (approve:<sha> /
    reject:<sha>) so ANY daemon instance, including one started after a restart,
    can resolve pending/<sha>.json from the click. The router turns a verified
    Owner click into a durable channel message that the marker-watcher reconciles
    exactly like a typed token, so the click survives daemon restarts. The typed
    `send sha:<prefix>` token remains an equivalent fallback.
    """
    token = load_discord_token()
    # Rule no-private-links-in-discord: the button post bypasses send_message.py.
    sys.path.insert(0, str(SCRIPT_DIR))
    import private_link_guard  # noqa: E402
    _pok, _pwhy, message = private_link_guard.check(channel_id, message)
    if not _pok:
        raise SystemExit(_pwhy)
    body = json.dumps({
        "content": message,
        "components": [{
            "type": 1,
            "components": [
                {"type": 2, "style": 3, "label": "Approve",
                 "custom_id": f"approve:{sha_prefix}"},
                {"type": 2, "style": 4, "label": "Reject",
                 "custom_id": f"reject:{sha_prefix}"},
            ],
        }],
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=body,
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "HarnessRequestApproval/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise SystemExit(f"Discord button-message send failed: HTTP {exc.code} {detail}")
    msg_id = str(data.get("id", ""))
    if not msg_id:
        raise SystemExit(f"Discord button-message send returned no id: {data}")
    return msg_id


def atomic_write_json_fsync(path: Path, payload: dict) -> None:
    """Durably write JSON: tmp write + flush + fsync + atomic replace.

    fsync guarantees the staged send survives a crash the instant this returns,
    so the pending record is durable before any prompt is posted.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w") as fh:
        fh.write(json.dumps(payload, indent=2))
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)


def clear_pending_send(sha_prefix: str) -> None:
    path = PENDING_DIR / f"{sha_prefix}.json"
    try:
        if path.exists():
            path.unlink()
    except Exception:
        pass


def tapped_since(sha_prefix: str, started: float) -> bool:
    """True when the live card for this draft was tapped while this staging run was working:
    claimed or sent since it started, or a tap note already sits under the card in its thread."""
    gw = PENDING_DIR.parent
    for d in ("inflight", "completed"):
        try:
            if (gw / d / f"{sha_prefix}.json").stat().st_mtime >= started:
                return True
        except FileNotFoundError:
            pass
    try:
        rec = json.loads((PENDING_DIR / f"{sha_prefix}.json").read_text())
        ids = [int(i) for i in rec.get("discord_prompt_message_ids") or [] if str(i).isdigit()]
        ch = str(rec.get("discord_prompt_channel_id") or "")
        if ids and ch:
            msgs = _discord_call("GET", f"/channels/{ch}/messages?after={max(ids)}&limit=100",
                                 load_discord_token())
            return any(f"sha:{sha_prefix}" in str(m.get("content")) and "via button" in str(m.get("content"))
                       for m in msgs if isinstance(m, dict))
    except (Exception, SystemExit):  # noqa: BLE001  no old card, or Discord unreadable: post as before
        pass
    return False


def stage_gate_files_durably(args, sha_prefix: str) -> None:
    """Copy the gate (and Slack approval) JSON into PENDING_DIR under sha-prefixed
    names and repoint args at those absolute paths.

    The staging worker must never pass
    RELATIVE gate/approval filenames (e.g. "gate.json"). Preflight can pass because
    it ran in the worker's CWD, but the marker-watcher daemon executes the staged
    send later from a DIFFERENT CWD, where "gate.json" does not exist, so
    require_gate_pass.py raised "Gate file not found: gate.json" and the already
    button-approved send died (rc=4, consistency_gate_failed).

    Copying the content into PENDING_DIR under <sha_prefix>.gate.json /
    <sha_prefix>.approval.json (matching the working named-file pattern, e.g.
    product_internal.gate.json) makes the staged context self-contained: it is immune
    to CWD differences and to temp-file cleanup between stage time and click time.
    A relative source path that does not exist is left untouched so preflight_validate
    fails closed loudly instead of silently staging an unresolvable send.
    """
    for attr, suffix in (("gate_json", "gate.json"), ("approval_json", "approval.json")):
        src_str = (getattr(args, attr, "") or "").strip()
        if not src_str:
            continue
        src = Path(src_str)
        if not src.exists():
            continue
        dest = PENDING_DIR / f"{sha_prefix}.{suffix}"
        try:
            if src.resolve() != dest.resolve():
                dest.write_bytes(src.read_bytes())
        except Exception:
            # If the copy fails, leave the original path; preflight validates it.
            continue
        setattr(args, attr, str(dest))


# Omit private-network links from approval cards when they
# are inaccessible outside the local network. The Desk
# lives only on a private network, so its link is dead on their phone. Rule id:
# no-private-links-in-discord. Re-add a link only if it opens from anywhere AND
# stays authenticated; never expose the Desk publicly.


READINESS_CAP_SEC = float(os.environ.get("READINESS_CAP_SEC", "420"))


def stage_readiness(stc_mod, full_sha: str, subject: str, body: str,
                    cap: float | None = None) -> dict:
    """Run every check this draft still owes before its card is shown.
    Adds the YourProduct do-not-contact screen when the draft is about YourProduct, then runs
    send_time_checks.preclear on the recorded bytes under a hard time cap. A
    timeout or crash leaves every check owed (the send gate fails closed)."""
    if stc_mod.product_scope(subject, body):
        stc_mod.append(full_sha, "dnc")
    rec = json.loads(stc_mod.record_path(full_sha).read_text())
    owed = list(rec.get("checks") or [])
    if not owed:
        return {"ran": True, "owed_before": [], "cleared": [], "still_owed": [], "failures": []}
    limit = min(READINESS_CAP_SEC if cap is None else cap, max(_stage_left() - STAGE_POST_RESERVE, 5.0))
    st, res = run_bounded("readiness", lambda: stc_mod.preclear(full_sha, dnc_budget_sec=int(limit)), limit)
    if st != "ok":
        return {"ran": False, "owed_before": owed, "cleared": [], "still_owed": owed,
                "failures": [f"checks did not finish before the card was shown ({res})"]}
    return {"ran": True, **res}


def not_ready_banner(failures: list[str]) -> list[str]:
    """Top-of-card banner for a draft that has NOT passed every send check."""
    # Use one plain sentence without check names. Raw detail stays
    # in the staging JSON and #errors.
    try:
        _gw = Path(__file__).resolve().parents[5] / "Assistant" / "discord-gateway" / "scripts"
        if str(_gw) not in sys.path:
            sys.path.insert(0, str(_gw))
        import plain_reason  # noqa: PLC0415
        why = plain_reason.short_reason(str(failures[0])) if failures else "a final check did not pass"
    except Exception:  # noqa: BLE001
        why = "a final check did not pass"
    return [f"**NOT READY: I can't send this yet because {why}. Approve is off on this card.**", ""]


def unpassed_reasons(validation: dict | None, warn_lines: list[str]) -> list[str]:
    """Why an email draft may not be shown as a card yet, beyond the owed checks.
    If the send gate's preflight times out and produces a
    warning at the top of the card, the footer must never say every check has
    passed. A failed preflight or any warning left over means not ready."""
    out = []
    if not (isinstance(validation, dict) and validation.get("ok") is True):
        out.append(str((validation or {}).get("warning") or "send gate preflight did not pass"))
    return out + [w for w in warn_lines if w]


def not_ready_refusal(readiness: dict, owed: list[str]) -> str:
    """Staging refusal for a draft that failed a check (no card is posted).
    The first line is plain English for whoever reads it. A check that could not
    finish says "timed out", so on_stage_failure starts the quiet retrier and the
    card posts by itself once every check passes."""
    failures = [str(f) for f in (readiness.get("failures") or [])]
    if not readiness.get("ran", True) or any("did not finish" in f or "could not run" in f
                                              or "timed out" in f or "timeout" in f
                                              or "could not read" in f for f in failures):
        return ("Not ready, no card posted: the checks timed out before the card was shown. "
                "A retrier runs them again quietly and posts the card once they pass. Detail: "
                + "; ".join(failures)[:900])
    why = not_ready_banner(failures or [f"owes the {', '.join(owed)} check"])[0]
    why = why.replace("**NOT READY: I can't send this yet because ", "").split(". Approve is off")[0]
    return (f"Not ready, no card posted: this draft is held because {why}. "
            "Fix the draft (or drop it) and restage; Owner never sees a card that has not passed. Detail: "
            + "; ".join(failures or [f"owes {', '.join(owed)}"])[:1200])


def build_packet(action: str, target: str, draft_text: str, prefix: str,
                 employment_lines: list[str] | None = None,
                 relationship_lines: list[str] | None = None,
                 hold_lines: list[str] | None = None, all_passed: bool = True,
                 story_lines: list[str] | None = None) -> list[str]:
    """Return the draft review chunks. The button row rides on the token message.

    story_lines (card_story.py, rule card-comes-with-its-story: cards must show
    prior conversation context) post first, as their own
    message, so they read what happened before they read the draft."""
    story = split_message("\n".join(story_lines)) if story_lines else []
    header_lines = list(hold_lines or []) + [
        f"**Approval requested: {action}**",
        f"**Target:** {target}",
    ]
    if employment_lines:
        header_lines.append("**Employment check:**")
        header_lines.extend(f"- {compact_check_line(line)}" for line in employment_lines)
    if relationship_lines:
        header_lines.append("**Existing relationship check:**")
        header_lines.extend(f"- {compact_check_line(line)}" for line in relationship_lines)
    header_lines += [
        "",
        "**Draft:**",
    ]
    footer = [
        "",
        # A card never says "all passed" under a hold or warning.
        ("Every other check passed, but Approve will not send this until the note at the top is cleared."
         if all_passed and any(ln.strip() for ln in hold_lines or []) else
         "All pre-send checks already passed. One click on Approve sends it." if all_passed else
         "Approve is switched off until every check above passes. A fixed draft comes as a new card."),
        # The typed `send sha:` fallback still works (the token sits on the button
        # message). Omit links that require private-network access.
    ]
    body = "\n".join(header_lines) + "\n```text\n" + draft_text + "\n```" + "\n".join(footer)
    return story + split_message(body)


def preflight_validate(pending_payload: dict, timeout: float = 300) -> dict:
    """Run EVERY send-time check NOW, before anything is posted to Owner.

    Loads the marker-watcher module and uses its OWN command builders, so the
    argv validated here is byte-identical to the argv the daemon will execute
    after the click, plus --validate-only. The gate script runs every check
    (content gate, approval hash, tokens, channel/thread validity, recency,
    dedupe, threading) and exits without sending. Any failure raises SystemExit
    with the gate's structured output, and the caller posts NOTHING.

    This is the core one-click guarantee (P0): by the time an
    Approve button is visible, the only remaining operation is the raw API send.
    """
    mw = _load_module("marker_watcher_for_validation", MARKER_WATCHER)
    op = pending_payload.get("operation", "")
    if op == "slack_post":
        cmd = mw.build_post_with_gate_cmd(pending_payload, {})
    elif op == "slack_update":
        cmd = mw.build_update_with_gate_cmd(pending_payload, {})
    elif op == "gmail_send":
        cmd = mw.build_send_with_gate_cmd(pending_payload, {})
    elif op == "teams_post":
        cmd = mw.build_teams_post_cmd(pending_payload, {})
    elif op == "whatsapp_send":
        cmd = mw.build_whatsapp_send_cmd(pending_payload, {})
    else:
        raise SystemExit(f"Unknown send operation for validation: {op}")
    cmd.append("--validate-only")
    try:
        proc = run_group(cmd, timeout)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"Send-time preflight timed out after {timeout:.0f}s") from None
    if proc.returncode != 0:
        print(json.dumps({
            "status": "validation_failed",
            "note": (
                "PRE-FLIGHT FAILED. Nothing was staged and nothing was posted to "
                "Discord. Fix the draft/context and re-run. An approval button is "
                "never shown for a send that could fail after the click."
            ),
            "exit_code": proc.returncode,
            "stdout": proc.stdout.strip()[:4000],
            "stderr": proc.stderr.strip()[:2000],
        }, indent=2))
        # Carry the gate's own words: the staging-failure
        # report needs them to tell a transient outage from a refusal.
        tail = (proc.stderr.strip() or proc.stdout.strip())[-600:]
        # Lead with the line that names the block. If the
        # #errors report takes only the first line of a 600-character tail,
        # refusals showed a fragment such as "task link: open X.md" and hid the
        # real reason). Info lines like "task link: ..." are not the reason.
        why_lines = [ln.strip() for ln in (proc.stderr + "\n" + proc.stdout).splitlines()
                     if re.search(r"blocked|refused|BLOCK|FAIL|[Ee]rror|must |requires? ", ln)
                     and not ln.strip().startswith(("task link:", "task gate:"))]
        lead = why_lines[-1][:400] if why_lines else ""
        raise SystemExit(f"Send-time preflight failed (exit {proc.returncode}): "
                         + (f"{lead} | " if lead else "") + tail)
    try:
        start = proc.stdout.find("{")
        summary = json.loads(proc.stdout[start:]) if start >= 0 else {}
    except Exception:
        summary = {}
    return {"ok": True, "gate_output": summary}


def scan_banned_dashes(*texts: str) -> None:
    for t in texts:
        for ch in PRODUCT_CHARS:
            if ch in (t or ""):
                raise SystemExit(
                    "Draft contains a banned em/en dash character "
                    f"(U+{ord(ch):04X}). Rewrite with commas, colons, or periods "
                    "before requesting approval."
                )


def scan_exposed_keys(texts: list, attachments: list) -> None:
    """Refuse the card when the text or a file carries a live key or a written password.

    Never allow exposed keys in outbound sends. Fails closed
    when a file cannot be read. Names the file and kind, never the value.
    """
    scanner = _load_module("secret_scan_stage", Path(__file__).resolve().parents[5] / "Scripts/secret_scan.py")
    hits = {f["kind"] + " in the message" for t in texts if t
            for f in scanner.scan_text("message", t) if f["severity"] == "key"}
    problems: list = []
    paths = [p for p in attachments if p and p.strip()]
    if paths:
        found, problems = scanner.scan_items(scanner.read_paths(paths), allow_media=True)
        hits |= {f"{f['kind']} in {f['file']}" for f in found
                 if f["severity"] in ("key", "word") and f["kind"] != "gitleaks: generic-api-key"}
    if hits or problems:
        raise SystemExit("Not ready, no card posted: exposed-key check: " + "; ".join(sorted(hits) + problems))


def build_pending_payload(args, full_sha: str, sha_prefix: str, slack_text: str,
                          email_body: str, teams_text: str = "") -> dict:
    """Assemble the send context. Anchor fields are filled after posting."""
    payload = {
        "sha_prefix": sha_prefix,
        "full_sha": full_sha,
        "operation": args.send_operation,
        "approver_user_id": args.approver_user_id,
        # Anchor fields (filled in the post-and-rewrite phase).
        "discord_prompt_channel_id": args.channel_id,
        "discord_prompt_message_id": "",
        "discord_draft_message_id": "",
        "discord_token_message_id": "",
        "discord_prompt_message_ids": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "gate_json": args.gate_json,
        "approval_json": args.approval_json,
        "allow_override": bool(args.allow_override),
        # Tasks Routing Gates Spec Fix 1: the staged draft's task link.
        "task": args.task,
        "task_exempt": args.task_exempt,
        "task_next_action": args.task_next_action,
        "task_waiting_on": args.task_waiting_on,
        "task_bot_tag": args.task_bot_tag,
        # A job note in Efforts/Tasks/Jobs/
        # satisfies the send gate only for that same job's own sends, so the
        # staging job's name travels with the draft to the approved replay.
        "task_job": (os.environ.get("HARNESS_JOB") or os.environ.get("JOB_NAME") or "").strip(),
    }
    # Multi-part ordering (P0): a record split across N
    # messages must land in order. Staging all N concurrently can make the approval
    # cards themselves appear out of sequence, and each fired independently on
    # click, so parts landed 2,3,5,1,4. When these flags are present the daemon
    # refuses to execute part N until part N-1 has a completed/ record, so order
    # is structural rather than dependent on click timing.
    if args.sequence_id:
        payload["sequence"] = {
            "id": args.sequence_id,
            "index": args.sequence_index,
            "total": args.sequence_total,
            "prev_sha_prefix": args.sequence_prev_sha,
        }
    if args.send_operation in ("slack_post", "slack_update"):
        # P0: the daemon builds the gate call from this token
        # account. An empty value makes post_with_gate.py / update_with_gate.py
        # exit rc=2 at argparse and the send dies silently. Default to the
        # standard user token so the daemon can never build an argless call.
        token_account = args.slack_token_keychain_account or "slack-user-token"
        payload["slack"] = {
            "channel": args.slack_channel,
            "text": slack_text,
            "thread_ts": args.slack_thread_ts,
            "token_keychain_account": token_account,
            "message_ts": args.slack_message_ts,
            "allow_multi_root": bool(args.slack_allow_multi_root),
        }
        if args.send_operation == "slack_post" and args.slack_file:
            payload["slack"]["files"] = slack_files(args)
    elif args.send_operation == "gmail_send":
        payload["email"] = {
            "account": args.email_account,
            "to": args.email_to,
            "cc": args.email_cc,
            "bcc": args.email_bcc,
            "subject": args.email_subject,
            "body": email_body,
            "topic": args.email_topic,
            "new_intent": args.email_new_intent,
            "thread_id": args.email_thread_id,
            "message_id": args.email_message_id,
            "new_thread_reason": args.email_new_thread_reason,
            "source_account": args.email_source_account,
            # Off iCloud: the daemon (a LaunchAgent) cannot read iCloud Drive.
            "attachments": [_local_copy(Path(a).resolve()) if Path(a).resolve().is_file() else a
                            for a in (args.email_attachment or [])],
            "allow_duplicate_send": bool(args.email_allow_duplicate_send),
        }
    elif args.send_operation == "teams_post":
        # Credential reference is a Keychain ACCOUNT NAME only, never a value.
        # An empty account is refused at validate_send_operation (and again by
        # the gate with rc=2) so the daemon can never build a credential-less
        # call.
        payload["teams"] = {
            "team_id": args.teams_team_id,
            "channel_id": args.teams_channel_id,
            "text": teams_text,
            "subject": args.teams_subject,
            "reply_to": args.teams_reply_to,
            "images": list(teams_images(args)),
            "html": bool(args.teams_html),
            "refresh_keychain_account": args.teams_refresh_keychain_account,
            "tenant_id": args.teams_tenant_id,
            "client_id": args.teams_client_id,
            "scopes": args.teams_scopes,
        }
    elif args.send_operation == "whatsapp_send":
        payload["whatsapp"] = {
            "chat_jid": getattr(args, "whatsapp_chat_jid", ""),
            "chat_name": getattr(args, "whatsapp_chat_name", ""),
            "text": getattr(args, "whatsapp_text_resolved", ""),
            "allow_group": bool(args.whatsapp_allow_group),
            "reply_to": args.whatsapp_reply_to,
        }
    return payload


SLACK_MAX_FILE_BYTES = 1024 * 1024 * 1024  # Slack per-file upload limit (1 GB)


# Copy approved attachments off iCloud Drive at staging time when applicable.
# When the approval daemon runs as a LaunchAgent,
# reading a file under ~/Library/Mobile Documents can block until the
# send was killed, while the same read from a worker session succeeded. A
# content-addressed local copy keeps the same name, size and sha256, so the
# approved payload hash is unchanged and the daemon never touches iCloud.
APPROVAL_FILES_DIR = Path(os.environ.get(
    "HARNESS_APPROVAL_FILES_DIR",
    str(Path.home() / ".local" / "share" / "harness" / "approval-files")))


def _local_copy(src: Path) -> str:
    import shutil
    h = hashlib.sha256()
    with open(src, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    dest_dir = APPROVAL_FILES_DIR / h.hexdigest()[:24]
    dest = dest_dir / src.name
    if not (dest.is_file() and dest.stat().st_size == src.stat().st_size):
        dest_dir.mkdir(parents=True, exist_ok=True)
        tmp = dest_dir / (src.name + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
        os.chmod(dest, 0o600)
    return str(dest)


def slack_files(args) -> list[str]:
    """Absolute local (never iCloud) paths from --slack-file, in order."""
    out = []
    for p in (args.slack_file or []):
        if not (p and p.strip()):
            continue
        src = Path(p).resolve()
        out.append(_local_copy(src) if src.is_file() else str(src))
    return out


def slack_file_manifest(paths: list[str]) -> list[dict]:
    """[{name,size,sha256}] over the exact bytes. Must match post_with_gate.py."""
    out = []
    for p in paths:
        h = hashlib.sha256()
        size = 0
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
                size += len(chunk)
        out.append({"name": Path(p).name, "size": size, "sha256": h.hexdigest()})
    return out


def slack_payload_sha(text: str, manifest: list[dict]) -> str:
    """Same canonicalization as post_with_gate.payload_sha256."""
    if not manifest:
        return sha256_text(text)
    lines = [f"{m['name']}\t{m['size']}\t{m['sha256']}" for m in manifest]
    return sha256_text(text + "\n\n[files]\n" + "\n".join(lines))


def teams_images(args) -> list[str]:
    """Absolute local image paths from --teams-images (comma list) + --teams-image."""
    raw = [p for p in (args.teams_images or "").split(",")] + list(args.teams_image or [])
    out = []
    for p in raw:
        if not (p and p.strip()):
            continue
        src = Path(p.strip()).resolve()
        # Off iCloud: the daemon (a LaunchAgent) cannot read iCloud Drive.
        out.append(_local_copy(src) if src.is_file() else str(src))
    return out


WA_SCRIPTS = Path(__file__).resolve().parents[2] / "whatsapp-api" / "scripts"
WA_JID_RE = re.compile(r"^[0-9]{5,20}(:[0-9]+)?@(s\.whatsapp\.net|lid)$|^[0-9-]{10,40}@g\.us$")


def resolve_whatsapp_chat(target: str) -> tuple[str, str]:
    """Name, number or JID -> (exact JID, display name). Ambiguous or unknown refuses.

    A WhatsApp card must name exactly one existing chat: look-alike contacts and
    groups are listed in the refusal so the caller picks by JID. Never a stranger.
    """
    target = (target or "").strip()
    if not target:
        raise SystemExit("send-operation whatsapp_send requires --whatsapp-chat (name, number or JID).")
    proc = subprocess.run([sys.executable, str(WA_SCRIPTS / "wa.py"), "resolve", target],
                          capture_output=True, text=True, timeout=90)
    if proc.returncode != 0:
        raise SystemExit(f"whatsapp_send: could not resolve the chat: {(proc.stderr or proc.stdout)[-400:]}")
    res = json.loads(proc.stdout)
    if res.get("status") != "unique" or not (res.get("chat") or {}).get("jid"):
        alts = "; ".join(f"{x.get('name')} ({x.get('jid')}, {x.get('kind')})"
                         for x in (res.get("lookalikes") or [])[:8])
        raise SystemExit(f"whatsapp_send: '{target}' is {res.get('status')}. Pass the exact JID. "
                         f"Candidates: {alts or 'none'}")
    jid = res["chat"]["jid"]
    if not WA_JID_RE.match(jid):
        raise SystemExit(f"whatsapp_send: resolved chat {jid} is not a person or group chat.")
    return jid, str(res["chat"].get("name") or "")


def validate_send_operation(args, slack_text: str, email_body: str,
                            teams_text: str = "") -> None:
    """Fail fast on missing required send context, same rules as the daemon needs."""
    if args.send_operation == "whatsapp_send":
        if not getattr(args, "whatsapp_chat_jid", "") or not getattr(args, "whatsapp_text_resolved", "").strip():
            raise SystemExit("send-operation whatsapp_send requires --whatsapp-chat and message text.")
        return
    if args.send_operation == "teams_post":
        if not args.teams_team_id or not args.teams_channel_id or not teams_text:
            raise SystemExit(
                "send-operation teams_post requires --teams-team-id, --teams-channel-id "
                "and --teams-message(-file) (defaults to the draft text)."
            )
        if not (args.teams_refresh_keychain_account or "").strip():
            raise SystemExit(
                "send-operation teams_post requires --teams-refresh-keychain-account "
                "(Keychain ACCOUNT NAME of the Graph refresh token, defaults to "
                "ms-graph-refresh-token-yourcompany). An empty value makes the daemon's "
                "gate call refuse with rc=2; refusing here so nothing is staged."
            )
        for img in teams_images(args):
            if not Path(img).is_file() or Path(img).stat().st_size == 0:
                raise SystemExit(f"send-operation teams_post: image missing or empty: {img}")
        return
    if args.send_operation in ("slack_post", "slack_update"):
        token_account = args.slack_token_keychain_account or "slack-user-token"
        if not args.slack_channel or not slack_text:
            raise SystemExit(
                "send-operation slack_* requires --slack-channel and --slack-text(-file)."
            )
        if not token_account:
            raise SystemExit(
                "send-operation slack_* requires --slack-token-keychain-account "
                "(defaults to slack-user-token). The daemon needs it to build the "
                "gate call; an empty value causes a silent rc=2 argparse failure."
            )
        if args.slack_file and args.send_operation != "slack_post":
            raise SystemExit("--slack-file is only supported with --send-operation slack_post.")
        names = set()
        for f in slack_files(args):
            fp = Path(f)
            if not fp.is_file() or fp.stat().st_size == 0:
                raise SystemExit(f"--slack-file missing or empty: {f}")
            if fp.stat().st_size > SLACK_MAX_FILE_BYTES:
                raise SystemExit(f"--slack-file exceeds Slack 1 GB limit: {f}")
            if fp.name in names:
                raise SystemExit(f"--slack-file names must be unique: {fp.name}")
            names.add(fp.name)
        if args.send_operation == "slack_update" and not args.slack_message_ts:
            raise SystemExit("send-operation slack_update requires --slack-message-ts.")
        if args.send_operation in ("slack_post", "slack_update") and not args.approval_json:
            # To prevent IsADirectoryError, this check must
            # cover both slack_post and slack_update because update_with_gate.py's --approval-json
            # is required=True for slack_update too. That gap let an empty
            # approval_json (default "") flow all the way through
            # build_pending_payload, preflight_validate and update_with_gate.py's
            # load_json, where Path("") silently normalized to the current
            # directory and read_text() raised IsADirectoryError instead of a
            # clear message here. Both operations write to a live Slack message
            # and both need a matching approval record, so both are required.
            raise SystemExit(
                f"send-operation {args.send_operation} requires --approval-json "
                "(path to approval JSON)."
            )
        if not args.gate_json:
            raise SystemExit(
                "send-operation slack_* requires --gate-json (path to outbound consistency gate JSON)."
            )
    elif args.send_operation == "gmail_send":
        if not (Path(__file__).resolve().parents[2] / "gmail-api/scripts/send_with_gate.py").is_file():
            raise SystemExit("This system cannot send email. Save it with create_html_draft.py, show the owner the text and the Gmail link, and they send it from Gmail.")
        if not args.email_account or not args.email_to or not args.email_subject or not email_body:
            raise SystemExit(
                "send-operation gmail_send requires --email-account, --email-to, "
                "--email-subject, and --email-body(-file)."
            )
        if not args.email_new_intent:
            raise SystemExit("send-operation gmail_send requires --email-new-intent.")


# Preflight errors that mean the draft itself needs a fix (never a card).
DRAFT_FIX_MARKERS = (
    "Outbound blocked by email QA gate",
    "--task is required",
    "Missing --temporal-fact",
    "recent email(s) to",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel-id", required=True, help="Discord channel or thread id to post in.")
    parser.add_argument("--draft-text", default="")
    parser.add_argument("--draft-file", default="")
    parser.add_argument("--draft-sha", default="", help="Full approved draft sha. Defaults to sha256(draft text).")
    parser.add_argument("--action", default="outbound send")
    parser.add_argument("--target", default="not specified")
    parser.add_argument("--approver-user-id", default=DEFAULT_APPROVER)
    parser.add_argument("--approval-prefix-len", type=int, default=APPROVAL_PREFIX_LEN)
    # Accepted for backward compatibility; the redesign never polls. These are
    # ignored: this script always stages, posts, and exits.
    parser.add_argument("--timeout-sec", type=int, default=0)
    parser.add_argument("--poll-interval-sec", type=int, default=0)
    parser.add_argument("--watch-mode", choices=["buttons", "typed", "both"], default="typed")
    parser.add_argument("--no-wait", action="store_true",
                        help="Accepted for compatibility; behavior is always stage-and-exit.")
    # Send context for the marker-watcher daemon (mandatory in the redesign).
    parser.add_argument("--send-operation",
                        choices=["slack_post", "slack_update", "gmail_send", "teams_post",
                                 "whatsapp_send"],
                        required=True, help="Which outbound operation the daemon will execute.")
    # WhatsApp context (whatsapp_send). Executed only by the daemon via
    # whatsapp-api/scripts/wa_send_gated.py; verified by verify_whatsapp_message.py.
    parser.add_argument("--whatsapp-chat", default="",
                        help="Exact JID, or a name/number that wa.py resolve maps to ONE chat.")
    parser.add_argument("--whatsapp-text-file", default="",
                        help="Exact message bytes (defaults to the draft text).")
    parser.add_argument("--whatsapp-allow-group", action="store_true",
                        help="Required to message a group chat; shown on the card.")
    parser.add_argument("--whatsapp-reply-to", default="", help="Message id to quote.")
    # Microsoft Teams channel post context (teams_post). Executed by
    # teams-api/scripts/send_channel_message.py; verified by verify_teams_message.py.
    parser.add_argument("--teams-team-id", default="")
    parser.add_argument("--teams-channel-id", default="")
    parser.add_argument("--teams-message", default="",
                        help="Exact Teams message text. Defaults to the draft text.")
    parser.add_argument("--teams-message-file", default="",
                        help="File holding the exact Teams message bytes.")
    parser.add_argument("--teams-subject", default="")
    parser.add_argument("--teams-reply-to", default="", help="Parent message id for a reply.")
    parser.add_argument("--teams-images", default="",
                        help="Comma-separated local image paths, posted inline.")
    parser.add_argument("--teams-image", action="append", default=[],
                        help="Repeatable single image path (alternative to --teams-images).")
    parser.add_argument("--teams-html", action="store_true",
                        help="Send the message body as HTML instead of plain text.")
    parser.add_argument("--teams-refresh-keychain-account",
                        default="ms-graph-refresh-token-yourcompany",
                        help="Keychain ACCOUNT NAME of the Graph refresh token (name only, "
                             "never a value). Empty is refused.")
    parser.add_argument("--teams-tenant-id", default="00000000-0000-4000-8000-218408146937",
                        help="Entra tenant id (public id). Default: company.example tenant.")
    parser.add_argument("--teams-client-id", default="14d82eec-204b-4c2f-b7e8-296a70dab67e",
                        help="Graph public client id (public id). Default: Microsoft Graph CLI client.")
    parser.add_argument("--teams-scopes",
                        default=("offline_access User.Read Team.ReadBasic.All "
                                 "Channel.ReadBasic.All ChannelMessage.Read.All "
                                 "ChannelMessage.Send Chat.ReadWrite ChatMessage.Send "
                                 "User.ReadBasic.All"),
                        help="Space-separated delegated scopes for the refresh grant.")
    # Slack send context
    parser.add_argument("--allow-dash-channel-wording", action="store_true",
                        help="Skip the YourProduct positioning veto. Only for wording Owner directed or a message about the rule.")
    parser.add_argument("--allow-provenance-mention", action="store_true",
                        help="Skip the internal-source judge. Only when Owner directed that the "
                             "draft mention internal workflow or source details.")
    parser.add_argument("--slack-channel", default="")
    parser.add_argument("--slack-context-thread", action="append", default=[],
                        help="related Slack thread CHANNEL:TS the prior-context check also reads (repeatable)")
    parser.add_argument("--slack-text", default="")
    parser.add_argument("--slack-text-file", default="")
    parser.add_argument("--slack-thread-ts", default="")
    parser.add_argument("--slack-token-keychain-account", default="")
    parser.add_argument("--slack-message-ts", default="", help="For slack_update operations")
    parser.add_argument("--slack-allow-multi-root", action="store_true")
    parser.add_argument("--slack-file", action="append", default=[],
                        help="slack_post only: local file (e.g. the raw video) to "
                             "upload into the same thread after the text. Repeatable. "
                             "The approval hash covers every file's exact bytes.")
    # Email send context
    parser.add_argument("--email-account", default="", choices=["", "work", "personal"])
    parser.add_argument("--email-to", default="")
    parser.add_argument("--email-cc", default="")
    parser.add_argument("--email-bcc", default="")
    parser.add_argument("--email-subject", default="")
    parser.add_argument("--email-body", default="")
    parser.add_argument("--email-body-file", default="")
    parser.add_argument("--email-topic", default="")
    # Same enum as check_intent_conflict.py, so a free-text intent fails at once
    # instead of minutes later inside the send-time preflight.
    parser.add_argument("--email-new-intent", default="",
                        choices=["", "decline_no_fit", "defer_later", "info_only", "interest_continue",
                                 "internal_only", "schedule_accept", "schedule_decline"])
    parser.add_argument("--email-thread-id", default="")
    parser.add_argument("--email-message-id", default="")
    parser.add_argument("--email-new-thread-reason", default="",
                        help=("Documented exception to the in-thread hard rule: why the owner "
                              "wants a new thread to a recipient we already have an exchange with. "
                              "Shown in the approval packet and passed to send_with_gate.py."))
    parser.add_argument("--email-source-account", default="", choices=["", "work", "personal"])
    parser.add_argument("--email-attachment", action="append", default=[])
    parser.add_argument("--email-allow-duplicate-send", action="store_true",
                        help="Deliberate re-send to a recent recipient; passed through to the gate.")
    # Shared gate paths
    parser.add_argument("--gate-json", default="", help="Path to outbound-consistency gate JSON")
    parser.add_argument("--approval-json", default="", help="Path to approval JSON (Slack only)")
    parser.add_argument("--allow-override", action="store_true")
    parser.add_argument("--task", default="",
                        help="Task link (task_id or Efforts/Tasks/Active/<note>.md) for slack_post / gmail_send.")
    parser.add_argument("--task-exempt", default="", choices=["", "daily-brief", "task-helper"])
    parser.add_argument("--task-next-action", default="")
    parser.add_argument("--task-waiting-on", default="")
    parser.add_argument("--task-bot-tag", default="")
    parser.add_argument("--sequence-id", default="",
                        help="Multi-part send: shared id for all parts of one record.")
    parser.add_argument("--sequence-index", type=int, default=0,
                        help="Multi-part send: 1-based position of this part.")
    parser.add_argument("--sequence-total", type=int, default=0,
                        help="Multi-part send: total number of parts.")
    parser.add_argument("--sequence-prev-sha", default="",
                        help="Multi-part send: sha prefix of the previous part. "
                             "The daemon refuses to send this part until that "
                             "part has completed.")
    # BATCH STAGING: stage and preflight this send but post NOTHING.
    # The pending keeps an empty prompt anchor, so the daemon fail-closes on it
    # until request_batch_approval.py posts ONE manifest packet with ONE Approve
    # button for the whole batch and fills the anchor plus batch_full_sha.
    parser.add_argument("--batch-stage-only", action="store_true",
                        help="Stage and validate only; no Discord packet. Use request_batch_approval.py next.")
    # One live card per send: a new card
    # retires older live cards in this thread for the same send (card_lifecycle.py).
    parser.add_argument("--keep-other-cards", action="store_true",
                        help="Do not retire older live cards for the same send in this thread. "
                             "Only for two deliberately separate messages to one destination.")
    parser.add_argument("--facts-changed", default="",
                        help="Job cards only: what changed since Owner last saw a card for this "
                             "destination (new inbound, thread reply, their ask). Without it a job "
                             "never re-shows a card they already saw (seen_card_guard.py).")
    args = parser.parse_args()

    # Reply anchor (P0): anchor the draft to the latest reply
    # in the thread. A card's reply target is
    # the newest real message in the Gmail thread, looked up fresh here, never a
    # stored id from a task or an older card. A stale id is re-anchored and said.
    if args.send_operation == "gmail_send" and args.email_thread_id:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gmail-api" / "scripts"))
            from thread_drafts import anchor_check as _anchor_check
            _anc, _why = _anchor_check(args.email_source_account or args.email_account or "work",
                                       args.email_thread_id, args.email_message_id)
            if _anc and (_why or not args.email_message_id):
                print(f"NOTE: reply re-anchored to the newest message: "
                      f"{_why or 'no reply target was given'}", file=sys.stderr)
                args.email_message_id = _anc["gmail_id"]
        except Exception as _exc:
            print(f"WARNING: reply anchor not checked ({_exc})", file=sys.stderr)

    # SEEN ONCE, THEN PARKED.
    # A recurring job never re-shows a card they
    # already saw and did not approve, and never restages over a live card. The Gmail
    # draft is left untouched. Workers answering them are not affected.
    try:
        import seen_card_guard as _scg  # noqa: E402
        _rec = {"email": {"to": args.email_to}} if args.send_operation == "gmail_send" else (
            {"slack": {"channel": args.slack_channel, "thread_ts": args.slack_thread_ts or args.slack_message_ts}}
            if args.send_operation.startswith("slack") else
            {"teams": {"channel": args.teams_channel_id, "reply_to": args.teams_reply_to}})
        _v = _scg.check(_rec, facts_changed=args.facts_changed)
        if not _v["ok"]:
            _scg.park(_rec, _v)
            print(json.dumps({"ok": False, "parked": True, "why": _v["why"], "prior": _v["prior"]}))
            return 3
    except SystemExit:
        raise
    except Exception as _exc:  # a guard bug never blocks a card silently; it is logged
        print(f"seen_card_guard skipped: {type(_exc).__name__}: {_exc}", file=sys.stderr)
    _STAGE["t0"] = time.monotonic()
    _story_wall_start = time.time()

    if args.approval_prefix_len != APPROVAL_PREFIX_LEN:
        raise SystemExit(f"--approval-prefix-len is pinned to {APPROVAL_PREFIX_LEN} in the redesign.")

    # AUTO-CORRECT (Gmail): a typed sign-off with no full signature block is a
    # mechanical gap the QA gate blocks as missing_full_signature. Fix the body
    # file in place BEFORE anything is hashed, shown or mirrored, instead of
    # bouncing the draft back to the owner.
    
    if args.send_operation == "gmail_send" and args.email_body_file:
        _auto_append_signature(Path(args.email_body_file), args.email_account)

    draft_text = load_text(args.draft_text, args.draft_file)
    if not draft_text.strip():
        raise SystemExit("Draft text is required.")

    slack_text = args.slack_text
    if args.slack_text_file:
        slack_text = Path(args.slack_text_file).read_text()
    email_body = args.email_body
    if args.email_body_file:
        email_body = Path(args.email_body_file).read_text()

    teams_text = ""
    if args.send_operation == "teams_post":
        if args.teams_message_file:
            teams_text = Path(args.teams_message_file).read_text()
        else:
            teams_text = args.teams_message or draft_text

    wa_text = ""
    if args.send_operation == "whatsapp_send":
        wa_text = (Path(args.whatsapp_text_file).read_text() if args.whatsapp_text_file
                   else draft_text)
        args.whatsapp_chat_jid, args.whatsapp_chat_name = resolve_whatsapp_chat(args.whatsapp_chat)
        if args.whatsapp_chat_jid.endswith("@g.us") and not args.whatsapp_allow_group:
            raise SystemExit("send-operation whatsapp_send: that chat is a group. Pass "
                             "--whatsapp-allow-group only if Owner asked to message the group.")
    args.whatsapp_text_resolved = wa_text

    validate_send_operation(args, slack_text, email_body, teams_text)

    # AUTO-CORRECT (Slack): wrap bare emails/URLs into mrkdwn BEFORE anything is
    # hashed or shown. This is the fix for the bare_auto_linkable_tokens class of
    # post-approval failures (5 incidents, latest sha 2e428bc5afb6).
    auto_wrapped = False
    if args.send_operation in ("slack_post", "slack_update") and slack_text:
        wrapper = _load_module("wrap_auto_linkable_for_stage",
                               SLACK_SCRIPTS / "wrap_auto_linkable.py")
        original_slack_text = slack_text
        wrapped = wrapper.wrap_auto_linkable_tokens(slack_text)
        if wrapped != slack_text:
            auto_wrapped = True
            slack_text = wrapped
            if draft_text == original_slack_text:
                draft_text = wrapped

    # No em/en dashes in anything outbound (P0 house rule).
    scan_banned_dashes(draft_text, slack_text, email_body, args.email_subject,
                       teams_text, args.teams_subject, wa_text)

    # No exposed key leaves in a message or an attachment, on any channel.
    scan_exposed_keys([draft_text, slack_text, email_body, teams_text, wa_text],
                      list(args.email_attachment or []) + list(args.slack_file or []))

    # Live stats (P0 rule live-stats-in-drafts): post metrics in drafts
    # must be live. Any post stat figure of a tracked X post in the outbound text is re-read
    # live before the card shows. Stale or unreadable numbers mean no card.
    _stats_texts = [t for t in (slack_text, email_body, teams_text, wa_text) if t]
    if _stats_texts:
        import importlib.util as _ilu
        _ls = Path(__file__).resolve().parents[2] / "x-api/scripts/live_stats.py"
        _spec = _ilu.spec_from_file_location("live_stats", _ls)
        _lsm = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_lsm)
        try:
            _lsm.guard(_stats_texts, label=f"card:{args.send_operation}")
        except SystemExit as _e:
            raise SystemExit("Not ready, no card posted: " + str(_e))

    # CANONICAL SHA: compute the token sha EXACTLY the way the executing gate
    # canonicalizes it, so the token can never mismatch the gate hash. This is
    # the fix for the approved-draft-hash-mismatch class (2 gmail incidents).
    file_manifest: list[dict] = []
    if args.send_operation == "slack_post" and args.slack_file:
        file_manifest = slack_file_manifest(slack_files(args))
    if args.send_operation in ("slack_post", "slack_update"):
        # With files, the token sha covers text AND every file's bytes, so one
        # Approve equals exactly this text plus exactly these files.
        canonical_sha = slack_payload_sha(slack_text, file_manifest)
    elif args.send_operation == "gmail_send":
        canonical_sha = sha256_text(
            f"{args.email_to}\n{args.email_subject}\n{email_body}\n{args.email_thread_id}"
        )
    elif args.send_operation == "teams_post":
        # send_channel_message.py hashes the raw --message and requires
        # --approval-sha to be a prefix of it, so the token sha is sha256 over
        # the exact Teams message bytes.
        canonical_sha = sha256_text(teams_text)
    elif args.send_operation == "whatsapp_send":
        # wa_send_gated.py hashes the exact --message bytes, prefix-matched.
        canonical_sha = sha256_text(wa_text)
    else:
        canonical_sha = sha256_text(draft_text)

    sha_recomputed = False
    provided_sha = (args.draft_sha or "").strip().lower()
    if provided_sha and provided_sha != canonical_sha:
        sha_recomputed = True
    full_sha = canonical_sha
    if not re.fullmatch(r"[a-f0-9]{64}", full_sha):
        raise SystemExit("Draft sha must be a 64-character lowercase hex sha256.")

    sha_prefix = full_sha[:APPROVAL_PREFIX_LEN]
    if not os.environ.get("STAGE_TRACE_FILE"):
        try:
            STAGE_TRACE_DIR.mkdir(parents=True, exist_ok=True)
            os.environ["STAGE_TRACE_FILE"] = str(STAGE_TRACE_DIR / f"{sha_prefix}.jsonl")
        except Exception:  # noqa: BLE001
            pass
    _stage_trace("start", sha=sha_prefix, channel=str(args.channel_id), operation=args.send_operation,
                 budget_sec=STAGE_BUDGET_SEC)

    # THE STORY (P0): every single card opens with
    # what happened before in the conversation and why this message. Built here from the real
    # thread, in the background while the checks run, so no worker can forget it. It never
    # blocks a card: with no checked summary the card shows the latest messages themselves.
    # Batch members have no card of their own. Rule card-comes-with-its-story.
    _story_box: dict = {}
    _story_thread = None
    if args.send_operation and not args.batch_stage_only:
        def _story_run():
            try:
                cs_mod = _load_module("card_story", Path(__file__).resolve().parents[4]
                                      / "comms/outbound-consistency/scripts/card_story.py")
                op = args.send_operation
                _story_box["res"] = cs_mod.for_card(
                    op, body={"gmail_send": email_body, "teams_post": teams_text,
                              "whatsapp_send": wa_text}.get(op, slack_text) or draft_text,
                    target=args.target, topic=args.email_topic or args.email_new_thread_reason,
                    task=args.task, account=args.email_source_account or args.email_account or "work",
                    to=args.email_to, cc=args.email_cc, thread_id=args.email_thread_id,
                    channel={"teams_post": args.teams_channel_id,
                             "whatsapp_send": getattr(args, "whatsapp_chat_jid", "")}.get(op, args.slack_channel),
                    thread_ts=args.teams_reply_to if op == "teams_post" else args.slack_thread_ts,
                    team_id=args.teams_team_id, partial=_story_box.setdefault("partial", {}))
            except (Exception, SystemExit) as exc:  # noqa: BLE001  the card then says the story is missing
                _story_box["res"] = {"status": "crashed", "issues": [str(exc)[:300]]}
        _story_thread = threading.Thread(target=_story_run, name="card_story", daemon=True)
        _story_thread.start()

    # YOURPRODUCT POSITIONING VETO: runs before anything is staged.
    if (args.send_operation in ("slack_post", "slack_update", "teams_post", "whatsapp_send")
            and not args.allow_dash_channel_wording
            and (Path(__file__).resolve().parents[4]
                 / "comms/outbound-consistency/scripts/email_qa_gate.py").is_file()):
        # These wording checks are the owner's own file. Without it there is no wording list to
        # apply. The approval, the text hash and every other check below still run.
        qa_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/email_qa_gate.py"
        qa_spec = importlib.util.spec_from_file_location("email_qa_gate_positioning", qa_path)
        qa_mod = importlib.util.module_from_spec(qa_spec)
        qa_spec.loader.exec_module(qa_mod)
        out_text = {"teams_post": teams_text, "whatsapp_send": wa_text}.get(args.send_operation, slack_text)
        positioning = qa_mod.check_product_channel_positioning(out_text)
        if positioning:
            raise SystemExit(positioning[0]["msg"])
        launch_claim = qa_mod.check_product_launch_claim(out_text)
        if launch_claim:
            raise SystemExit(launch_claim[0]["msg"])
        no_card = qa_mod.check_product_no_credit_card_claim(out_text)
        if no_card:
            raise SystemExit(no_card[0]["msg"])
        yourco_count = qa_mod.check_yourco_customer_count(out_text)
        if yourco_count:
            raise SystemExit(yourco_count[0]["msg"])
        yourco_rebuild = qa_mod.check_yourco_rebuild_claim(out_text)
        if yourco_rebuild:
            raise SystemExit(yourco_rebuild[0]["msg"])
        approval_lead = qa_mod.check_product_approval_headline(out_text)
        if approval_lead:
            raise SystemExit(approval_lead[0]["msg"])
        creator_utm = qa_mod.check_creator_utm_links(out_text)
        if creator_utm:
            raise SystemExit(creator_utm[0]["msg"])

    # FRESH EMPLOYMENT CHECK (P0): verify the contact's current employer
    # before using a work address for a reconnect draft.
    # Every external email recipient needs a ledger verification (web search plus
    # Apollo, dated, source link) within 30 days, or recent inbound mail from that
    # exact address. Fails closed before anything is staged.
    # SEND HOLDS: a held recipient on a
    # held topic or thread is staged with a HOLD banner at the top of the card
    # (never dropped), until the hold is released with evidence.
    hold_lines: list[str] = []
    # AI REVIEWERS NOT RE-RUN AFTER THE CARD.
    # Snapshot the Gmail thread and every recipient's newest mail BEFORE any AI
    # reviewer runs, so anything that lands while they run also counts as a change.
    # The send step re-runs the reviewers whenever its own fresh snapshot differs.
    # Rule ai-reviewers-not-rerun-after-card.
    ai_snapshot: dict = {"ok": False, "error": "not taken"}
    if args.send_operation == "gmail_send":
        try:
            _rf_spec = importlib.util.spec_from_file_location(
                "reviewer_fingerprint",
                Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/reviewer_fingerprint.py")
            _rf_mod = importlib.util.module_from_spec(_rf_spec)
            _rf_spec.loader.exec_module(_rf_mod)
            _st, _snap = run_bounded("reviewer_snapshot", lambda: _rf_mod.capture_bounded(
                args.email_account or "work", args.email_thread_id or "", args.email_to, args.email_cc or ""), 100)
            ai_snapshot = _snap if _st == "ok" and isinstance(_snap, dict) else {"ok": False, "error": str(_snap)[:300]}
        except Exception as exc:  # noqa: BLE001  no snapshot: the send re-runs every reviewer
            ai_snapshot = {"ok": False, "error": str(exc)[:300]}
    if args.send_operation == "gmail_send":
        sh_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/send_holds.py"
        try:
            sh_spec = importlib.util.spec_from_file_location("send_holds", sh_path)
            sh_mod = importlib.util.module_from_spec(sh_spec)
            sh_spec.loader.exec_module(sh_mod)
            _st, sh_res = run_bounded("send_holds", lambda: sh_mod.check(
                args.email_to, args.email_cc, args.email_subject or "",
                email_body or draft_text, args.email_thread_id or ""), 60)
            if _st != "ok":
                raise RuntimeError(sh_res)
            # Never post a bare draft message
            # without an approval card. A hold never drops the card: it stages WITH a HOLD
            # banner at the top, and Owner's tap stays their decision.
            if not sh_res["ok"]:
                hold_lines = sh_mod.banner_lines(sh_res)
        except Exception as exc:  # noqa: BLE001  the send gate re-runs the hold check, fail closed
            hold_lines = [f"**Send-hold check could not run ({exc}); the send re-checks holds and refuses if it still cannot.**", ""]

    # DRAFTS ARE NEVER BLOCKED BY SEND GATES (P0: creating a
    # Gmail draft is not sending, so send gates must never block drafting
    # or card creation). For an email card, a check that fails, cannot read a
    # source or crashes is shown on the card as a warning and recorded in
    # send_time_checks.py; the send gate re-runs it after the tap and refuses the
    # send unless it passes. The card always posts and the Gmail copy is always
    # written. Slack and Teams cards keep their staging behaviour.
    # Rule drafts-never-blocked-by-send-gates.
    owed_checks: list[str] = []
    warn_lines: list[str] = []

    def _owe(check: str, why: str) -> None:
        owed_checks.append(check)
        warn_lines.append(f"**Not cleared yet ({check.replace('_', ' ')}), re-checked at send:** {str(why)[:600]}")

    employment_lines: list[str] = []
    if args.send_operation == "gmail_send":
        ec_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/employment_check.py"
        try:
            ec_spec = importlib.util.spec_from_file_location("employment_check", ec_path)
            ec_mod = importlib.util.module_from_spec(ec_spec)
            ec_spec.loader.exec_module(ec_mod)
            _st, ec_res = run_bounded("employment", lambda: ec_mod.check(
                args.email_account or "work", args.email_to, args.email_cc), 120)
            if _st != "ok":
                _owe("employment", f"check {ec_res}")
            else:
                if not ec_res["ok"]:
                    _owe("employment", ec_mod.failure_message(ec_res))
                employment_lines = [f"{r['email']}: {r['detail']}" for r in ec_res.get("results", [])]
        except Exception as exc:  # noqa: BLE001
            _owe("employment", f"check could not run ({exc})")

    # EXISTING RELATIONSHIP CHECK (P0): check before proposing cold outreach
    # to a contact at a company that may already have a relationship
    # with YourCompany). Every external company needs a dated ledger row showing
    # Slack, Drive, both Gmail accounts, Attio and HubSpot were searched, what
    # relationship exists and who owns it. A warm relationship only allows its
    # approved recipients. Fails closed before anything is staged.
    relationship_lines: list[str] = []
    if args.send_operation == "gmail_send":
        rc_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/relationship_check.py"
        try:
            rc_spec = importlib.util.spec_from_file_location("relationship_check", rc_path)
            rc_mod = importlib.util.module_from_spec(rc_spec)
            rc_spec.loader.exec_module(rc_mod)
            _st, rc_res = run_bounded("relationship", lambda: rc_mod.check(args.email_to, args.email_cc), 120)
            if _st != "ok":
                _owe("relationship", f"check {rc_res}")
            else:
                if not rc_res["ok"]:
                    _owe("relationship", rc_mod.failure_message(rc_res))
                relationship_lines = [f"{r['email']}: {r['detail']}" for r in rc_res.get("results", [])]
        except Exception as exc:  # noqa: BLE001
            _owe("relationship", f"check could not run ({exc})")

    # PRIOR-CONTEXT CHECK (P0): an automated
    # worker must avoid repeating a product update already shared with recipients inside existing
    # update threads that already said it. Reads each external recipient's real
    # email history (both Gmail accounts, by address, sent and received) plus
    # Slack mentions, and a two-sample model judge vetoes any draft that repeats
    # what the person already has. Fails closed. Rule prior-context-sweep-before-any-draft.
    _pc_box: dict = {}
    _pc_thread = None
    if args.send_operation == "gmail_send":
        pc_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/prior_context_check.py"
        try:
            pc_spec = importlib.util.spec_from_file_location("prior_context_check", pc_path)
            pc_mod = importlib.util.module_from_spec(pc_spec)
            pc_spec.loader.exec_module(pc_mod)
            _pc_box["mod"] = pc_mod
            _stage_trace("prior_context")
            # Its own hard deadline, cut to what is left of the staging budget after
            # keeping time back for the provenance judge and the send gate preflight.
            _pc_left = _stage_left() - STAGE_POST_RESERVE - 120
            if _pc_left <= 20:
                _pc_box["res"] = {"status": "unavailable", "lines": [], "errors": [
                    f"not run before staging, the {STAGE_BUDGET_SEC:.0f}s staging time budget was used up (timed out)"]}
            else:
                # REVIEWERS IN PARALLEL: run the
                # prior-context sweep alongside the provenance
                # judge and the send-gate preflight (answered-asks, promises-later), so
                # staging ran out of time and good drafts were held. It now runs in the
                # background while they run; its result is read before anything is
                # recorded or posted. Same checks, same bytes, same fail-closed handling.
                # Gmail tokens are taken here on the main thread first, so the background
                # sweep reuses them instead of reading the Keychain again.
                try:
                    pc_mod._gmail_fast().prefetch(("personal", "work"))
                except Exception:  # noqa: BLE001  the sweep falls back to the reviewed command
                    pass
                _pc_box["deadline"] = min(pc_mod.CHECK_DEADLINE_SEC, _pc_left)

                def _pc_run():
                    try:
                        _pc_box["res"] = pc_mod.check(args.email_to, args.email_cc, email_body or draft_text,
                                                      thread_id=args.email_thread_id, topic=args.email_topic,
                                                      subject=args.email_subject, deadline_sec=_pc_box["deadline"])
                    except Exception as exc:  # noqa: BLE001
                        _pc_box["res"] = {"status": "unavailable", "errors": [f"check could not run ({exc})"], "lines": []}
                _pc_thread = threading.Thread(target=_pc_run, name="prior_context", daemon=True)
                _pc_thread.start()
        except Exception as exc:  # noqa: BLE001
            _pc_box["res"] = {"status": "unavailable", "errors": [f"check could not run ({exc})"], "lines": []}

    def _finish_prior_context() -> None:
        """Join the background prior-context sweep and apply its result exactly as before."""
        nonlocal_relationship = relationship_lines
        if _pc_thread is not None:
            _pc_thread.join(timeout=_pc_box.get("deadline", 0) + 60)
        pc_res = _pc_box.get("res") or {"status": "unavailable", "lines": [], "errors": [
            "prior-context sweep did not finish in time (timed out)"]}
        pc_mod_l = _pc_box.get("mod")
        if pc_res["status"] == "fail" and hold_lines:
            # A HELD draft (held-draft rule): the judge's veto
            # usually restates the hold itself ("wait for sign-off"). Owner wants the
            # held card shown anyway with its banner, so the veto becomes a second
            # warning on the card instead of dropping it. An unavailable check
            # still fails closed below.
            hold_lines.extend([f"**Context judge warning:** {pc_mod_l.failure_message(pc_res)[:700]}", ""])  # status fail implies the module loaded
            # Still owed at send (code review rule): once the hold
            # is released, the prior-context judge must clear before it sends.
            owed_checks.append("prior_context")
        elif pc_res["status"] != "pass":
            try:
                _why = pc_mod_l.failure_message(pc_res)
            except Exception:  # noqa: BLE001
                _why = "; ".join(pc_res.get("errors") or ["unavailable"])
            _owe("prior_context", _why)
        nonlocal_relationship.extend(pc_res.get("lines") or [])

    # PRIOR-CONTEXT CHECK, CHAT CARDS (P0):
    # a workflow restaged a Slack DM to a recipient asking for details the owner
    # had already sent, after noting so in an earlier thread. Slack and Teams posts get
    # the same sweep keyed by the recipient or channel: Gmail by name, Slack fan-out,
    # and Owner's own assistant threads, task files and suppressions over several
    # rounds. Fails closed. Rule full-context-sweep-before-proposing.
    if args.send_operation in ("slack_post", "teams_post", "whatsapp_send"):
        pc_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/prior_context_check.py"
        pc_spec = importlib.util.spec_from_file_location("prior_context_check_chat", pc_path)
        pc_mod = importlib.util.module_from_spec(pc_spec)
        pc_spec.loader.exec_module(pc_mod)
        chat_text = {"teams_post": teams_text, "whatsapp_send": wa_text}.get(args.send_operation, slack_text)
        _stage_trace("prior_context")
        pc_res = pc_mod.check_chat(args.target or "", chat_text or draft_text,
                                    args.slack_channel if args.send_operation == "slack_post" else "",
                                    args.slack_context_thread,
                                    deadline_sec=max(30.0, min(pc_mod.CHECK_DEADLINE_SEC,
                                                               _stage_left() - STAGE_POST_RESERVE - 120)))
        if pc_res["status"] != "pass":
            raise SystemExit(pc_mod.failure_message(pc_res))
        relationship_lines += pc_res["lines"]

    # INTERNAL SOURCE VETO: prevent outbound drafts from leaking internal
    # workflow details, private notes, or internal tools to external
    # recipients. Outbound drafts should omit internal source details
    # and private tooling references unless sharing them actually
    # helps the recipient. Model judge, two samples, fail closed, before staging.
    if (args.send_operation in ("slack_post", "slack_update", "teams_post", "gmail_send",
                                "whatsapp_send")
            and not args.allow_provenance_mention):
        pj_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/provenance_leak_judge.py"
        pj_spec = importlib.util.spec_from_file_location("provenance_leak_judge", pj_path)
        pj_mod = importlib.util.module_from_spec(pj_spec)
        pj_spec.loader.exec_module(pj_mod)
        pj_channel = {"teams_post": "teams", "gmail_send": "email",
                      "whatsapp_send": "whatsapp"}.get(args.send_operation, "slack")
        pj_text = {"teams_post": teams_text, "gmail_send": email_body,
                   "whatsapp_send": wa_text}.get(args.send_operation, slack_text)
        try:
            _st, pj_res = run_bounded("provenance", lambda: pj_mod.judge(pj_text or draft_text, pj_channel), 240)
            if _st != "ok":
                pj_res = {"status": "unavailable", "errors": [f"judge {pj_res}"]}
        except Exception as exc:  # noqa: BLE001
            pj_res = {"status": "unavailable", "errors": [f"judge crashed: {exc}"]}
        if pj_res.get("status") != "pass" and args.send_operation == "gmail_send":
            _owe("provenance", " | ".join(pj_res.get("leaks") or pj_res.get("errors") or [pj_res.get("status", "fail")]))
        elif pj_res.get("status") != "pass":
            if pj_res.get("status") == "unavailable":
                raise SystemExit("Provenance judge unavailable (fail closed): " + "; ".join(pj_res.get("errors") or [])
                                 + ". Retry; pass --allow-provenance-mention only if Owner directed the wording.")
            raise SystemExit("Draft exposes internal source details the recipient does not need: "
                             + " | ".join(pj_res.get("leaks") or ["see judge"]) + ". "
                             + (pj_res.get("rewrite_hint") or "")
                             + " (outbound-consistency SKILL).")

    if args.send_operation == "gmail_send":
        _stc_path = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts/send_time_checks.py"
        try:
            _stc_spec = importlib.util.spec_from_file_location("send_time_checks", _stc_path)
            stc_mod = importlib.util.module_from_spec(_stc_spec)
            _stc_spec.loader.exec_module(stc_mod)
        except Exception as exc:  # noqa: BLE001  no record then, and the marker below blocks the send
            stc_mod = None
            warn_lines.append(f"**Send-time checks could not load ({exc}); Approve will refuse until the card is restaged.**")
        # The YourProduct do-not-contact screen keeps its old place: it runs when the
        # Gmail copy is written (mirror_card_draft.py), and any finding is posted
        # to this thread as a warning. Card sends never ran it, so it is not added
        # after the tap here (no new post-tap block Owner did not ask for).

    # APPROVAL JSON SYNC (Slack): if the caller's approval file hashed the
    # pre-wrap text, update it to the final canonical hash so the executing
    # gate's approval_text_hash check cannot fail after the click. Any other
    # mismatch is NOT auto-fixed; validation below will fail closed.
    approval_synced = False
    if (args.send_operation in ("slack_post", "slack_update")
            and args.approval_json and Path(args.approval_json).exists()):
        try:
            approval_data = json.loads(Path(args.approval_json).read_text())
        except Exception:
            approval_data = None
        if isinstance(approval_data, dict):
            text_sha = sha256_text(slack_text)
            current = str(approval_data.get("text_sha256", "")).lower()
            want_files = file_manifest or None
            if (current != text_sha or approval_data.get("files") != want_files
                    or (file_manifest and approval_data.get("payload_sha256") != canonical_sha)):
                new_data = {**approval_data, "text_sha256": text_sha,
                            "text_sha256_synced_at": datetime.now(timezone.utc).isoformat()}
                new_data.pop("files", None)
                new_data.pop("payload_sha256", None)
                if file_manifest:
                    new_data["files"] = file_manifest
                    new_data["payload_sha256"] = canonical_sha
                Path(args.approval_json).write_text(json.dumps(new_data, indent=2))
                approval_synced = True

    # DURABLE GATE/APPROVAL STAGING (P0): copy the
    # already-synchronized gate + approval JSON into PENDING_DIR and repoint
    # args at those absolute paths. Synchronizing first keeps the caller's
    # source-of-truth file and the durable copy byte-consistent.
    # Audit finding #2: a restage of a draft whose card is already live
    # must never delete that card's context when the new preflight fails.
    had_live_card = (PENDING_DIR / f"{sha_prefix}.json").exists()
    if args.send_operation in ("slack_post", "slack_update"):
        stage_gate_files_durably(args, sha_prefix)

    # PHASE 0 (P0, one-click guarantee): run EVERY send-time check NOW with the
    # exact argv the daemon will execute. If anything fails, we exit here and
    # Owner never sees a button for a send that could fail after the click.
    pending_payload = build_pending_payload(args, full_sha, sha_prefix, slack_text,
                                            email_body, teams_text)
    try:
        _stage_trace("preflight")
        # Always runs (it is the send gate itself), with at least 90s even when the
        # budget is used up; never more than 300s.
        validation = preflight_validate(
            pending_payload, timeout=max(90.0, min(300.0, _stage_left() - STAGE_POST_RESERVE)))
    except (SystemExit, Exception) as _pf_exc:  # incl. a preflight TimeoutExpired
        if args.send_operation != "gmail_send":
            if had_live_card:
                raise
            for suffix in ("json", "gate.json", "approval.json"):
                try:
                    (PENDING_DIR / f"{sha_prefix}.{suffix}").unlink(missing_ok=True)
                except Exception:
                    pass
            raise
        # Fixable draft errors (QA findings, missing --task, unverified relative
        # dates, duplicate-send guard) are the worker's to fix BEFORE any card
        # posts (never post a review card in Discord until all
        # checks pass).
        # Refuse
        # here; the stage-failure handler still saves the Gmail draft.
        if not had_live_card and any(m in str(_pf_exc) for m in DRAFT_FIX_MARKERS):
            for suffix in ("json", "gate.json", "approval.json"):
                try:
                    (PENDING_DIR / f"{sha_prefix}.{suffix}").unlink(missing_ok=True)
                except Exception:
                    pass
            raise SystemExit(f"Draft needs a fix before staging (no card posted): {str(_pf_exc)[:1500]}")
        # Any other preflight failure (a timeout, an unreadable source) means the
        # draft is not ready. The other checks still finish below, so their passes
        # are kept for the retry, then unpassed_reasons() refuses the card. The
        # Gmail draft is still written. Rule ready-before-shown.
        validation = {"ok": False, "warning": str(_pf_exc)[:2000]}
    except BaseException:
        if had_live_card:
            # The existing card stays live and untouched; only this restage fails.
            raise
        # A rejected preflight must leave no send context or auxiliary gate
        # artifacts that could be mistaken for a staged approval later.
        for suffix in ("json", "gate.json", "approval.json"):
            artifact = PENDING_DIR / f"{sha_prefix}.{suffix}"
            try:
                artifact.unlink(missing_ok=True)
            except Exception:
                pass
        raise

    if args.send_operation == "gmail_send":
        # The background prior-context sweep finishes here, before anything is
        # recorded or posted (fail closed: not finished means not cleared).
        _stage_trace("prior_context_join")
        _finish_prior_context()
        # Record what the send gate must re-run after the tap (fail closed there).
        # The pending context says a record was written, so a lost record blocks
        # the send instead of passing it.
        pending_payload["send_time_checks_recorded"] = True
        pending_payload["send_time_checks"] = list(dict.fromkeys(owed_checks))
        try:
            if stc_mod is None:
                raise RuntimeError("send_time_checks did not load")
            stc_mod.write(full_sha, owed_checks, {
                "account": args.email_account or "work", "to": args.email_to, "cc": args.email_cc,
                "subject": args.email_subject, "body": email_body or draft_text,
                "thread_id": args.email_thread_id, "topic": args.email_topic})
        except Exception as exc:  # noqa: BLE001  the send then refuses (record missing)
            warn_lines.append(f"**Send-time check record could not be written ({exc}); Approve will refuse until the card is restaged.**")
        # READY BEFORE SHOWN (P0): run every send-time
        # check before showing an approval card rather than failing after
        # the approver clicks Approve. Before this, a check owed
        # at staging, and the YourProduct do-not-contact screen (run later by the Gmail
        # mirror), first ran after the tap, so a clean-looking card was refused.
        # Now every owed check, the do-not-contact screen included, runs HERE on
        # the exact recorded bytes before the card posts (send_time_checks.preclear,
        # the same code the send gate runs). A pass moves to `cleared` with its
        # time; the send gate still re-runs anything older than the preclear window
        # and every fresh-state check (holds, duplicates, recency) as before.
        # Anything still failing puts a NOT READY banner at the TOP of the card
        # with the exact reason, so a tap is never a surprise. Nothing is skipped
        # and no gate is weakened: owed checks stay owed and fail closed at send.
        # Rule ready-before-shown.
        else:
            try:
                readiness = stage_readiness(stc_mod, full_sha, args.email_subject or "",
                                            email_body or draft_text)
            except Exception as exc:  # noqa: BLE001  stays owed; the send gate refuses
                readiness = {"ran": False, "still_owed": list(owed_checks),
                             "failures": [f"readiness pass could not run ({exc})"], "cleared": []}
            cleared = set(readiness.get("cleared") or [])
            if cleared:
                owed_checks = [c for c in owed_checks if c not in cleared]
                warn_lines = [w for w in warn_lines
                              if not any(w.startswith(f"**Not cleared yet ({c.replace('_', ' ')})") for c in cleared)]
            for c in readiness.get("still_owed") or []:
                if c not in owed_checks:
                    owed_checks.append(c)
            pending_payload["send_time_checks"] = list(dict.fromkeys(owed_checks))
            pending_payload["readiness"] = readiness
            if readiness.get("failures") or pending_payload["send_time_checks"]:
                hold_lines = not_ready_banner(readiness.get("failures")
                                              or [f"owes the {', '.join(pending_payload['send_time_checks'])} check"]) + list(hold_lines)
            # Approve is offered only on a ready card (card_buttons.py reads this).
            pending_payload["ready"] = not (readiness.get("failures") or pending_payload["send_time_checks"])
            # NO NOT-READY CARDS (P0): do not display an unapproved draft card
            # when pre-send checks have not passed; showing an unready
            # card should not even be an option.
            # A draft that has not passed every check never reaches their thread.
            # A timeout goes to the quiet retrier (the card posts once it passes);
            # a real failure goes back to the calling worker to fix and restage.
            # The Gmail draft is still written (on_stage_failure) and the detail
            # goes to #errors only. Nothing is loosened: the draft simply is not
            # shown until it is ready. Rule ready-before-shown.
            if pending_payload["ready"] is False:
                raise SystemExit(not_ready_refusal(readiness, pending_payload["send_time_checks"]))
            # Every AI reviewer passed on these exact bytes before the card is shown:
            # repeats-old-news and claim check (nothing owed), answered-asks and
            # promises-later (the send-gate preflight passed clean). Record that with
            # the pre-review snapshot. Anything short of that records nothing, and
            # the send step re-runs every reviewer (code 31, fail closed).
            pending_payload["ai_reviewed_recorded"] = False
            if (pending_payload["ready"] and isinstance(validation, dict) and validation.get("ok") is True
                    and not args.allow_provenance_mention and ai_snapshot.get("ok")):
                try:
                    pending_payload["ai_reviewed_recorded"] = bool(stc_mod.record_ai_review(full_sha, ai_snapshot))
                except Exception:  # noqa: BLE001  nothing recorded: reviewers re-run at send
                    pending_payload["ai_reviewed_recorded"] = False

        # Same rule for the send gate's own preflight and any leftover warning: no
        # card until they pass. A live card for this draft stays untouched.
        _unpassed = unpassed_reasons(validation, warn_lines)
        if _unpassed:
            raise SystemExit(not_ready_refusal({"ran": True, "failures": _unpassed}, []))

    # Finished before the old card is touched, so no wait sits between the tap check and the post.
    story_lines: list[str] = []
    if _story_thread is not None:
        _stage_trace("card_story")
        _story_thread.join(timeout=max(20.0, min(200.0, _stage_left() - STAGE_POST_RESERVE)))
        # One more read when the conversation could not be read (busy Keychain, Slack limit): a reply
        # card must include the message it answers.
        if not _story_thread.is_alive() and (_story_box.get("res") or {}).get("status") in (None, "unreadable", "crashed"):
            _stage_trace("card_story_retry")
            _story_thread = threading.Thread(target=_story_run, name="card_story_retry", daemon=True)
            _story_thread.start()
            _story_thread.join(timeout=max(20.0, min(150.0, _stage_left() - STAGE_POST_RESERVE)))
        _story = _story_box.get("res") or {"status": "timed out"}
        story_lines = _story.get("lines") or (_story_box.get("partial") or {}).get("lines") or [
            "**What happened before:** I could not summarise the earlier conversation in time, "
            "so read it before you approve."]
        pending_payload["story"] = {"status": _story.get("status"), "issues": _story.get("issues") or [],
                                    "lines": story_lines}
        _stage_trace("card_story_done", status=_story.get("status"), seconds=_story.get("seconds"))

    # TAPPED WHILE RESTAGING (race condition): the owner once approved a live card
    # while the same draft was being restaged. It sent, then the restaged copy posted with a live
    # button, one tap from a second identical email. If they already tapped, the first card stands.
    if had_live_card and tapped_since(sha_prefix, _story_wall_start):
        print(json.dumps({"status": "already_approved", "sha_prefix": sha_prefix, "full_sha": full_sha,
                          "note": "Owner tapped Approve or Reject on the live card while this ran. "
                                  "No new card was posted. Read the thread for the send result."}, indent=2))
        return 0

    # The same draft staged again: remember where its old card sits, so the old
    # copy can be removed once the new one is live (never two cards for one draft).
    prev_card_ids: list[str] = []
    # When restaging the same draft in a DIFFERENT thread, retire the old
    # copy's buttons in its original thread so only one card remains live.
    prev_other_channel = ""
    prev_other_ids: list[str] = []
    try:
        _prev = json.loads((PENDING_DIR / f"{sha_prefix}.json").read_text())
        if not _prev.get("claimed_at") and not _prev.get("batch_full_sha"):
            _ids = [str(i) for i in _prev.get("discord_prompt_message_ids") or []]
            _ch = str(_prev.get("discord_prompt_channel_id") or "")
            if _ch == str(args.channel_id):
                prev_card_ids = _ids
            elif _ch.isdigit():
                prev_other_channel, prev_other_ids = _ch, _ids
    except Exception:  # noqa: BLE001  no earlier card for this sha
        prev_card_ids = []

    # Clear any stale staged send for this exact sha (idempotent re-stage).
    clear_pending_send(sha_prefix)

    # PHASE 1: durably stage the send BEFORE posting anything. Anchor ids are
    # empty for now; the daemon fail-closes on an empty anchor (it will not
    # execute until the anchor is filled), so this partial state is safe.
    pending_path = PENDING_DIR / f"{sha_prefix}.json"
    atomic_write_json_fsync(pending_path, pending_payload)

    if args.batch_stage_only:
        print(json.dumps({
            "status": "batch-staged", "full_sha": full_sha, "sha_prefix": sha_prefix,
            "validated": bool(validation.get("ok")), "validation": validation,
            "note": "Staged with no anchor; inert until request_batch_approval.py posts the batch packet.",
        }, indent=2))
        return 0

    # PHASE 2: post the human-readable draft review packet.
    packet_target = args.target
    if args.send_operation == "gmail_send" and args.email_new_thread_reason.strip():
        # The in-thread exception must be visible to the approver, never silent.
        packet_target = f"{args.target} (NEW THREAD by exception: {args.email_new_thread_reason.strip()})"
    packet_text = draft_text
    if file_manifest:
        # The approver must see exactly which files ride on this one tap.
        packet_text += "\n\nAttached files (uploaded into the same thread):\n" + "\n".join(
            f"- {m['name']} ({m['size'] / 1048576:.1f} MB, sha256 {m['sha256'][:12]})"
            for m in file_manifest)
    if warn_lines:
        hold_lines = list(hold_lines) + warn_lines + [""]
    chunks = build_packet(args.action, packet_target, packet_text, sha_prefix, employment_lines,
                          relationship_lines, hold_lines, all_passed=(not owed_checks) and pending_payload.get("ready", True) is not False,
                          story_lines=story_lines)
    # PHASE 2+3 as ONE unit (P0): the draft chunks and the
    # standalone token message with its Approve/Reject buttons post together, or
    # every posted chunk is deleted. A draft never sits in the thread without its
    # button. The token is read before anything posts.
    # The card's messages post under the per-thread posting lock, so a reply from
    # another poster cannot land between them (thread_lock.py).
    try:
        sys.path.insert(0, str(SCRIPT_DIR))
        import thread_lock  # noqa: E402
        _post_lock = thread_lock.channel_lock(args.channel_id)
    except Exception:  # noqa: BLE001  a lock problem never blocks a card
        import contextlib
        _post_lock = contextlib.nullcontext()
    # Card after reply (card_hold.py; disabled by default behind a feature
    # flag). When the switch is on, a thread worker's card is checked and
    # staged exactly as above, but its Discord post waits for the worker's reply:
    # send_message.py posts it right below. Off, or any trouble here, means the
    # card posts now through the unchanged block below.
    _held = None
    try:
        import card_hold  # noqa: E402
        if (not args.batch_stage_only
                and card_hold.should_hold(no_wait=args.no_wait, channel_id=args.channel_id)):
            _held = card_hold.hold(channel_id=args.channel_id, sha_prefix=sha_prefix,
                                   chunks=chunks, pending_path=str(pending_path),
                                   prev_card_ids=prev_card_ids,
                                   keep_other_cards=bool(args.keep_other_cards))
    except Exception:  # noqa: BLE001  a hold problem never blocks a card
        _held = None
    if _held:
        _stage_trace("card_held")
        _mirror = (card_hold.start_mirror(sha_prefix, args.channel_id)
                   if args.send_operation == "gmail_send" else "")
        print(json.dumps({
            "status": "staged",
            "held_for_reply": True,
            "stage_seconds": round(time.monotonic() - _STAGE["t0"], 1),
            "gmail_mirror": _mirror,
            "via": "token-outbox",
            "channel_id": args.channel_id,
            "message_id": "",
            "token_message_id": "",
            "prompt_message_ids": [],
            "full_sha": full_sha,
            "sha_prefix": sha_prefix,
            "validated": bool(validation.get("ok")),
            "validation": validation,
            "buttons": True,
            "superseded": [],
            "warnings": warn_lines,
            "send_time_checks": list(dict.fromkeys(owed_checks)),
            "note": ("Staged and held. The card with its Approve/Reject buttons posts right below "
                     "your reply in this thread. If no reply posts within "
                     f"{int(_held.get('max_hold_sec', 300))} seconds, or this worker ends, it posts "
                     "by itself. Post your reply now; do not restage."),
        }, indent=2))
        return 0

    superseded: list = []
    _stage_trace("post_card")
    with _post_lock:
        draft_ids, token_id = post_card_atomically(args.channel_id, chunks, sha_prefix)

        # PHASE 4: rewrite the pending with the prompt anchor filled in. The anchor
        # (discord_prompt_message_id) is the LAST draft chunk, so the daemon fetches
        # messages after the draft and finds both the bot token message (skipped)
        # and Owner's later reply. The draft chunk is also the annotation target.
        pending_payload["discord_prompt_message_id"] = draft_ids[-1]
        pending_payload["discord_draft_message_id"] = draft_ids[-1]
        pending_payload["discord_token_message_id"] = token_id
        pending_payload["discord_prompt_message_ids"] = draft_ids + [token_id]
        atomic_write_json_fsync(pending_path, pending_payload)

        # PHASE 4b (P0, deduplication):
        # exactly one live card per send. Now that this card is live, retire every
        # older live card in this thread for the same send, and the old copy of
        # this same draft. Best effort: a cleanup error never fails the stage.
        if not args.keep_other_cards:
            try:
                import card_lifecycle  # noqa: E402
                superseded = card_lifecycle.after_stage(pending_payload, prev_card_ids)
            except Exception as exc:  # noqa: BLE001
                superseded = [{"status": "skipped", "why": f"{type(exc).__name__}: {exc}"}]
            if prev_other_ids:
                try:
                    import card_lifecycle  # noqa: E402
                    _res = card_lifecycle.clean_messages(
                        prev_other_channel, {"discord_prompt_message_ids": prev_other_ids},
                        "delete", "", card_lifecycle._token())
                    superseded.append({"sha": sha_prefix, "channel_id": prev_other_channel,
                                       "status": "old copy in another thread removed", **_res})
                except Exception as exc:  # noqa: BLE001
                    superseded.append({"status": "other-thread cleanup skipped",
                                       "why": f"{type(exc).__name__}: {exc}"})

    # PHASE 5 (Gmail mirror):
    # every staged email card is also saved as an unsent Gmail draft in
    # its thread. Detached so a slow gate never delays the card; it retries on
    # transient gate failures and posts the Gmail link or exact error here.
    gmail_mirror = ""
    if args.send_operation == "gmail_send":
        mirror = VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/mirror_card_draft.py"
        log_dir = VAULT / "x_System/Assistant/logs/gmail-mirror"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / f"{sha_prefix}.log", "a") as log_fh:
                subprocess.Popen([sys.executable, str(mirror), "--sha-prefix", sha_prefix,
                                  "--channel-id", args.channel_id],
                                 stdout=log_fh, stderr=subprocess.STDOUT, start_new_session=True)
            gmail_mirror = "started"
        except Exception as exc:  # never block the card on the mirror
            gmail_mirror = f"failed to start: {exc}"

    _stage_trace("staged", seconds=round(time.monotonic() - _STAGE["t0"], 1),
                 owed=list(dict.fromkeys(owed_checks)))
    print(json.dumps({
        "status": "staged",
        "stage_seconds": round(time.monotonic() - _STAGE["t0"], 1),
        "gmail_mirror": gmail_mirror,
        "via": "token-outbox",
        "channel_id": args.channel_id,
        "message_id": draft_ids[-1],
        "draft_message_id": draft_ids[-1],
        "token_message_id": token_id,
        "prompt_message_ids": draft_ids + [token_id],
        "full_sha": full_sha,
        "sha_prefix": sha_prefix,
        "validated": bool(validation.get("ok")),
        "auto_wrapped": auto_wrapped,
        "sha_recomputed_to_canonical": sha_recomputed,
        "approval_json_synced": approval_synced,
        "validation": validation,
        "buttons": True,
        "superseded": superseded,
        "story_status": (pending_payload.get("story") or {}).get("status"),
        "warnings": warn_lines,
        "send_time_checks": list(dict.fromkeys(owed_checks)),
        "note": (("Staged with Approve/Reject buttons. All pre-send checks passed; "
                  "one click (or the typed `send sha:<prefix>` fallback) executes the send.")
                 if not (warn_lines or owed_checks) else
                 ("Staged with Approve/Reject buttons and WARNINGS shown on the card. Some checks "
                  "have not passed; the send re-runs them after the tap and refuses unless they pass. "
                  "Do not tell Owner all checks passed.")),
    }, indent=2))
    return 0


def _argv_val(argv: list[str], name: str) -> str:
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return ""


def is_usage_mistake(first_line: str) -> bool:
    """True only for a missing or unknown command flag, never for a check that judged the draft."""
    return bool(re.fullmatch(r"request_approval exited 2|send-operation \w+ requires --[a-z-]+( \([^)]*\))?\.?",
                             first_line.strip()))


def on_stage_failure(argv: list[str], err: str) -> dict:
    """A draft that could not become a card is never left silent (P0):
    never post a draft message without a live approval card
    and an updated draft in Gmail.

    1. Email: write the Gmail draft anyway, in its thread (mirror_email).
    2. Transient failure ("could not check"): start stage_when_ready.py with the
       same argv, so the card posts itself once the check works.
    3. Post the exact error (never the draft body) to the thread and #errors.
    Skipped inside stage_when_ready.py (it reports its own attempts) and for
    --batch-stage-only. Never sends anything and never relaxes a gate.
    """
    out = {"gmail": "", "retrier": "", "posted": False}
    if os.environ.get("REQUEST_APPROVAL_UNDER_RETRIER") == "1" or "--batch-stage-only" in argv:
        return out
    channel = _argv_val(argv, "--channel-id")
    op = _argv_val(argv, "--send-operation")
    if not channel or not op:
        return out
    first = next((ln.strip() for ln in (err or "").splitlines() if ln.strip()), "unknown error")[:400]
    import importlib.util as _ilu
    swr_path = Path(__file__).resolve().parent / "stage_when_ready.py"
    transient_marks: tuple = ()
    try:
        _spec = _ilu.spec_from_file_location("stage_when_ready", swr_path)
        _swr = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_swr)
        transient_marks = tuple(_swr.TRANSIENT)
    except Exception:
        transient_marks = ("unavailable", "timed out", "unreadable:", "ratelimited")
    transient = any(m in (err or "") for m in transient_marks)

    if op == "gmail_send":
        body = _argv_val(argv, "--email-body")
        bf = _argv_val(argv, "--email-body-file") or _argv_val(argv, "--draft-file")
        if not body and bf:
            try:
                body = Path(bf).read_text()
            except Exception:
                body = ""
        email = {"account": _argv_val(argv, "--email-account") or "work",
                 "to": _argv_val(argv, "--email-to"), "cc": _argv_val(argv, "--email-cc"),
                 "bcc": _argv_val(argv, "--email-bcc"), "subject": _argv_val(argv, "--email-subject"),
                 "body": body, "thread_id": _argv_val(argv, "--email-thread-id"),
                 "message_id": _argv_val(argv, "--email-message-id"),
                 "source_account": _argv_val(argv, "--email-source-account"),
                 "new_thread_reason": _argv_val(argv, "--email-new-thread-reason"),
                 "attachments": [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--email-attachment"]}
        if email["to"] and email["subject"] and body.strip():
            try:
                mpath = VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/mirror_card_draft.py"
                _mspec = _ilu.spec_from_file_location("mirror_card_draft", mpath)
                _mm = _ilu.module_from_spec(_mspec)
                _mspec.loader.exec_module(_mm)
                key = "unstaged-" + sha256_text(body)[:12]
                state, detail, _ = _mm.mirror_email(email, key, timeout=300)
                out["gmail"] = f"saved: {detail}" if state == "done" else f"not saved ({state}): {detail[:300]}"
            except Exception as exc:  # noqa: BLE001
                out["gmail"] = f"not saved: {type(exc).__name__}: {exc}"
        else:
            out["gmail"] = "not saved: missing recipient, subject or body"

    if transient:
        lock = VAULT / "x_System/Assistant/logs/cx-chat-headless" / f"{channel}-stage.lock"
        log = VAULT / "x_System/Assistant/logs/cx-chat-headless" / f"{channel}-stage-when-ready.out"
        try:
            with open(log, "a") as fh:
                subprocess.Popen([sys.executable, str(swr_path), "--lock", str(lock), "--", *argv],
                                 stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
                                 cwd=str(VAULT))
            out["retrier"] = "running"
        except Exception as exc:  # noqa: BLE001
            out["retrier"] = f"failed to start: {exc}"

    gm = out["gmail"]
    gm_line = ""
    if gm.startswith("saved: "):
        gm_line = f"\nGmail draft: [open it]({gm[len('saved: '):]})"
    elif gm:
        gm_line = f"\nGmail draft {gm}"
    next_line = ("\nA retrier is running. The card posts here by itself once the check works."
                 if out["retrier"] == "running" else
                 "\nThis is a refusal, not an outage. The draft needs a fix, then a restage.")
    # Policy: never post in Discord until all checks pass, to avoid
    # duplicate or unready cards. A staging
    # failure never posts in their thread. It goes to #errors only; the retrier
    # tries again quietly, and only its final give-up (one consolidated message)
    # or the passing card ever reaches the thread.
    del next_line
    text = (f"Card staging failed in <#{channel}> ({op}): {first}{gm_line}"
            + (" Retrier running quietly." if out["retrier"] == "running"
               else " Refused; the calling worker must fix the draft and restage."))
    # A command typed without a required flag is the calling worker's typo, not a refused draft: it
    # already has the exact error on stderr and reruns at once.
    # Every real refusal and outage still posts.
    if out["retrier"] == "" and is_usage_mistake(first):
        out["posted_to"] = "caller-only (missing flag)"
        return out
    try:
        r = subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", ERRORS_CHANNEL,
                            "--message", text], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
        out["posted"] = r.returncode == 0
        out["posted_to"] = "errors-only"
    except Exception:  # noqa: BLE001
        pass
    return out


def _run() -> int:
    try:
        return main()
    except SystemExit as exc:
        code = exc.code
        if code in (0, None):
            raise
        err = code if isinstance(code, str) else f"request_approval exited {code}"
        try:
            print(json.dumps({"stage_failure_report": on_stage_failure(sys.argv[1:], err)}), file=sys.stderr)
        except Exception as hexc:  # noqa: BLE001
            print(f"stage-failure report failed: {hexc}", file=sys.stderr)
        raise
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
        try:
            print(json.dumps({"stage_failure_report": on_stage_failure(sys.argv[1:], err)}), file=sys.stderr)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    raise SystemExit(_run())
