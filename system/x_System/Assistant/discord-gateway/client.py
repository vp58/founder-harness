#!/usr/bin/env python3
"""Persistent Discord gateway WebSocket client.

Receives every button tap and slash command, answers it, and hands the slow part
to the interaction router (router.py).

Discord interactions have a short response deadline.
What this file guarantees, and why:

  * The answer leaves first. A tap is answered from memory on an already open
    connection (fast_answer.py) before any check, file, Keychain or process work.
  * Two gateway connections (LANES) are always open. Discord delivers each tap to
    both and the copy is dropped by its id, so a reconnect on one lane is never a
    deaf moment. A single connection can miss interactions
    during reconnects.
  * Unexpected stops trigger a restart. If a stop
    signal causes the process to exit with code 0, launchd (KeepAlive
    SuccessfulExit=false) treats the job as finished and leaves the gateway
    offline. A stop signal therefore exits non-zero. `launchctl bootout`
    still stops the service for good. Only a fatal close code exits 0.
  * A frozen event loop restarts itself (supervise), and unsent_watchdog.py reads
    HEARTBEAT_PATH every 2 minutes and restarts this service if it is not live.
  * Every tap is journalled, so a restart finishes a cut-off task tap and tells
    the operator about a tap that was never answered.

Run via launchd (see com.harness.discord-gateway-client.plist) or directly:

    python3 client.py
"""
from __future__ import annotations

import asyncio
import json
import logging
import logging.handlers
import os
import random
import queue
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import websockets

import router
from fast_answer import STATE_DIR, Answerer, PressJournal

HERE = Path(__file__).resolve().parent
VAULT = Path("__HARNESS_HOME__")
LOG_DIR = HERE / "logs"
LOG_PATH = LOG_DIR / "client.log"
STATE_PATH = STATE_DIR / "sessions.json"
# Outside the vault: these change every few seconds. unsent_watchdog.py reads the heartbeat.
HEARTBEAT_PATH = STATE_DIR / "heartbeat.json"
FATAL_PATH = STATE_DIR / "fatal.json"  # present = stopped on purpose, do not restart
GATEWAY_URL = "wss://gateway.discord.gg"
GATEWAY_QUERY = "/?v=10&encoding=json"
LANES = ("a", "b")

# Intents bitmask:
#   GUILDS                  = 1 << 0  = 1
#   GUILD_MESSAGES          = 1 << 9  = 512
#   DIRECT_MESSAGES         = 1 << 12 = 4096
#   MESSAGE_CONTENT         = 1 << 15 = 32768
# Button interactions arrive on the gateway regardless of intents (they ride on
# INTERACTION_CREATE which is always dispatched if the bot is in the guild).
# We still subscribe to the minimal set to keep the connection healthy.
INTENTS = 1 | 512 | 4096 | 32768

OP_DISPATCH = 0
OP_HEARTBEAT = 1
OP_IDENTIFY = 2
OP_RESUME = 6
OP_RECONNECT = 7
OP_INVALID_SESSION = 9
OP_HELLO = 10
OP_HEARTBEAT_ACK = 11

# Discord close codes that can NEVER be fixed by reconnecting. Retrying on
# these can trigger a token reset. For example, a 4004 (bad token)
# retried indefinitely creates a connection storm.
# Treat them as fatal: stop, alert loudly, let a human fix the cause.
FATAL_CLOSE_CODES = {
    4004,  # Authentication failed (bad or revoked token)
    4010,  # Invalid shard
    4011,  # Sharding required
    4012,  # Invalid API version
    4013,  # Invalid intents
    4014,  # Disallowed intents (not enabled in the developer portal)
}
ERRORS_CHANNEL_ID = "100000000007366903"
SEND_MESSAGE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/send_message.py"

# Belt and braces: even a defect nobody predicted must not exceed this many
# gateway connections per hour. Discord's own guidance is 1000 identifies per
# day; 30/hour leaves a wide margin while still allowing normal churn.
MAX_CONNECTS_PER_HOUR = 30
CONNECT_WINDOW_SEC = 3600.0
# Persistent IDENTIFY budget. Discord invalidates the bot token after 1000
# IDENTIFYs in 24h. The in-process connect ceiling above resets every time
# launchd relaunches the client, so a crash loop could still storm past 1000
# and trigger a token reset. The ledger below lives on disk in
# state/, is shared across restarts, and gates only true IDENTIFYs (resumes
# are free per Discord's docs).
IDENTIFY_LEDGER_PATH = HERE / "state" / "identify_ledger.json"
MAX_IDENTIFY_PER_HOUR = 40  # two lanes, and a stalled login is retried
MAX_IDENTIFY_PER_DAY = 400
BACKOFF_MIN = 5.0
BACKOFF_MAX = 300.0
ALIVE_LOG_INTERVAL_SEC = 300.0
NETWORK_RETRY_MAX = 10.0       # no link to Discord at all: keep trying often
IDENTIFY_SPACING_SEC = 5.5     # Discord allows one IDENTIFY per 5 seconds
HEARTBEAT_EVERY_SEC = 5.0
# A gateway login can stall even after the connection opens.
# Set a deadline for confirmation
# and try again, waiting longer each time so the login budget is never burned.
LOGIN_TIMEOUT_SEC = 12.0
LOGIN_TIMEOUT_MAX = 90.0
LOOP_FROZEN_SEC = 30.0
EXIT_STOPPED = 75              # non-zero on purpose: launchd restarts us
RESUMABLE_CLOSE = 4000         # closing with 1000 or 1001 makes Discord drop the session
ROUTER_TIMEOUT_SEC = 180
REFUSED_WAIT_SEC = 3600        # a refused login is a mistake only a person can fix
REFUSED_TELL_SEC = 24 * 3600   # the same mistake is told once a day
REPLAY_MAX_AGE_SEC = 3600


class FatalGatewayError(RuntimeError):
    """A gateway failure that reconnecting can never fix."""

    def __init__(self, code: int, reason: str) -> None:
        super().__init__(f"fatal gateway close {code}: {reason}")
        self.code = code
        self.reason = reason


def alert_errors_channel(text: str, logger: logging.Logger) -> None:
    """Post a loud alert to #errors. Best effort, never raises."""
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(SEND_MESSAGE),
                "--channel-id",
                ERRORS_CHANNEL_ID,
                "--message",
                text,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            logger.error("alert to #errors failed rc=%s: %s", result.returncode, result.stderr[:400])
        else:
            logger.info("alerted #errors")
    except Exception as exc:  # noqa: BLE001
        logger.error("alert to #errors raised: %s", exc)


def close_code_of(exc: BaseException) -> int | None:
    """Extract the websocket close code from an exception, if there is one."""
    for attr in ("code", "rcvd", "sent"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
        code = getattr(val, "code", None)
        if isinstance(code, int):
            return code
    return None


def setup_logging() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("discord-gateway")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=2_000_000, backupCount=5
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    )
    stderr = logging.StreamHandler()
    stderr.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    # Log lines are written by their own thread, so a slow disk never holds up a tap.
    lines: queue.Queue = queue.Queue()
    logger.addHandler(logging.handlers.QueueHandler(lines))
    listener = logging.handlers.QueueListener(lines, handler, stderr)
    listener.start()
    logger.listener = listener  # type: ignore[attr-defined]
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
        raise SystemExit(result.stderr.strip() or "No Discord bot token found.")
    token = result.stdout.strip()
    if not token:
        raise SystemExit("Discord bot token is empty.")
    return token


def _load_identify_ledger() -> list[float]:
    try:
        raw = json.loads(IDENTIFY_LEDGER_PATH.read_text())
        return [float(t) for t in raw if isinstance(t, (int, float))]
    except Exception:
        return []


def _save_identify_ledger(stamps: list[float]) -> None:
    IDENTIFY_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    IDENTIFY_LEDGER_PATH.write_text(json.dumps(stamps))


def _identify_wait() -> tuple[float, int, int]:
    """Record one IDENTIFY if it is within budget (wait 0), else say how long to wait."""
    now = time.time()
    stamps = [t for t in _load_identify_ledger() if now - t < 86400.0]
    hour = [t for t in stamps if now - t < 3600.0]
    if len(stamps) >= MAX_IDENTIFY_PER_DAY:
        return 86400.0 - (now - min(stamps)) + 5.0, len(stamps), len(hour)
    if len(hour) >= MAX_IDENTIFY_PER_HOUR:
        return 3600.0 - (now - min(hour)) + 5.0, len(stamps), len(hour)
    stamps.append(now)
    _save_identify_ledger(stamps)
    return 0.0, len(stamps), len(hour)


async def identify_budget_gate(logger: logging.Logger) -> None:
    """Block (never exit) until an IDENTIFY is within budget, then record it.

    Uses wall-clock time and a ledger file so the budget survives process
    restarts. Exiting here would just make launchd relaunch us and reset any
    in-memory counter, so on an exhausted budget we sleep instead.
    """
    while True:
        wait, day, hour = await asyncio.to_thread(_identify_wait)
        if not wait:
            return
        logger.error(
            "IDENTIFY budget exhausted (%s/24h, %s/1h). Sleeping %.0fs to "
            "protect the bot token from Discord's 1000-identify reset.",
            day, hour, wait,
        )
        await asyncio.to_thread(
            alert_errors_channel,
            "Discord gateway IDENTIFY budget exhausted "
            f"({day} identifies in 24h, {hour} in the last hour). "
            f"Sleeping {wait:.0f}s instead of reconnecting, to keep Discord from "
            "force-resetting the bot token. Something is crash-looping; check "
            "logs/client.log.",
            logger,
        )
        await asyncio.sleep(min(wait, 3600.0))


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.replace(tmp, STATE_PATH)


def load_state() -> dict[str, Any]:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text())
        except Exception:
            return {}
    return {}


_INFLIGHT_TAPS: set[asyncio.Task] = set()


async def dispatch_interaction(interaction: dict[str, Any], logger: logging.Logger) -> int | None:
    """Hand the answered tap to router.py for the slow part, as a subprocess.

    A separate process so a crash on one bad payload never touches the gateway
    connections. Returns the router's exit code, or None if it never finished.
    """
    payload = json.dumps(interaction)
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            str(HERE / "router.py"),
            "--from-stdin",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(input=payload.encode("utf-8")),
            timeout=ROUTER_TIMEOUT_SEC,
        )
        if proc.returncode != 0:
            logger.warning(
                "router exit=%s stdout=%s stderr=%s",
                proc.returncode,
                stdout.decode("utf-8", errors="replace")[:500],
                stderr.decode("utf-8", errors="replace")[:500],
            )
        else:
            out = stdout.decode("utf-8", errors="replace").strip()
            if out:
                logger.info("router ok: %s", out[:500])
        return proc.returncode
    except asyncio.TimeoutError:
        logger.error("router timed out after %ss", ROUTER_TIMEOUT_SEC)
        if proc is not None and proc.returncode is None:
            proc.kill()
    except Exception as exc:  # noqa: BLE001
        logger.exception("router invocation failed: %s", exc)
    return None


class TapDesk:
    """One tap, in order: answer, remember, then the slow work."""

    def __init__(self, logger: logging.Logger, answerer: Answerer, journal: PressJournal) -> None:
        self.logger = logger
        self.answerer = answerer
        self.journal = journal
        self.seen: set[str] = set(journal.presses)
        self.previous = {k: dict(v) for k, v in journal.presses.items()}  # from before this start
        self.pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="tap")

    def on_interaction(self, data: dict[str, Any], lane: str) -> asyncio.Task | None:
        press = str(data.get("id") or "")
        if press in self.seen:
            self.logger.info("tap %s also arrived on lane %s (already handled)", press, lane)
            return None
        self.seen.add(press)
        received = time.time()
        # THE ANSWER LEAVES HERE. Nothing may be added above this line that
        # reads a file, starts a process or uses the network.
        kind_of_answer, payload, _kind = router.plan_answer(data)
        reply = asyncio.get_running_loop().run_in_executor(
            self.pool, self.answerer.answer, press, str(data.get("token") or ""),
            kind_of_answer, payload)
        # Each tap runs in its own task so taps never queue behind each other
        # and miss their response deadlines during bursts of approval requests.
        task = asyncio.create_task(self._finish(data, press, received, reply, lane))
        _INFLIGHT_TAPS.add(task)
        task.add_done_callback(_INFLIGHT_TAPS.discard)
        return task

    async def _finish(self, data: dict[str, Any], press: str, received: float,
                      reply: "asyncio.Future", lane: str) -> None:
        message = data.get("message") or {}
        custom_id = str((data.get("data") or {}).get("custom_id") or (data.get("data") or {}).get("name") or "")
        self.journal.note(
            press, received=received, type=data.get("type"), custom_id=custom_id,
            user=router.extract_user_id(data), app=str(data.get("application_id") or ""),
            channel=str(data.get("channel_id") or message.get("channel_id") or ""),
            message=str(message.get("id") or ""), card=str(message.get("content") or ""))
        status, body = await reply
        ms = router.tap_age_ms(press)
        self.journal.note(press, answered=status, ms=ms)
        self.logger.info(
            "INTERACTION_CREATE lane=%s type=%s custom_id=%s user_id=%s answered status=%s "
            "after_tap_ms=%s here_ms=%d", lane, data.get("type"), custom_id,
            router.extract_user_id(data), status, ms, (time.time() - received) * 1000)
        rc = await dispatch_interaction(
            {**data, "_answered": {"status": status, "body": body, "ms": ms}}, self.logger)
        if rc is not None:
            self.journal.note(press, done=rc)

    async def finish_cut_off(self) -> None:
        """After a restart: finish or report taps the last process did not."""
        now = time.time()
        for press, rec in self.previous.items():
            if "done" in rec or now - float(rec.get("received") or 0) > REPLAY_MAX_AGE_SEC:
                continue
            if rec.get("user") != router.APPROVER_USER_ID:
                continue
            custom_id = str(rec.get("custom_id") or "")
            answered = 200 <= int(rec.get("answered") or 0) < 400
            data = {"id": press, "token": "expired", "application_id": rec.get("app") or "0",
                    "type": rec.get("type"), "channel_id": rec.get("channel"),
                    "data": {"custom_id": custom_id},
                    "member": {"user": {"id": rec.get("user")}},
                    "message": {"id": rec.get("message"), "content": rec.get("card")},
                    "_answered": {"status": 204 if answered else 410,
                                  "body": "cut off by a restart", "ms": 0}}
            if custom_id.startswith("task:"):
                # Complete, snooze and start are all safe to repeat.
                self.logger.warning("finishing cut-off tap %s %s", press, custom_id)
                rc = await dispatch_interaction(data, self.logger)
            elif custom_id.startswith(("approve:", "reject:")) and not answered:
                # Discord may or may not hold the record. The router looks, and
                # asks for one more tap only if it does not. Never replayed as an
                # approval.
                self.logger.warning("reporting unanswered tap %s %s", press, custom_id)
                rc = await dispatch_interaction(data, self.logger)
            else:
                rc = 0  # the record is at Discord; the send daemon has it
            if rc is not None:
                self.journal.note(press, done=rc)


async def heartbeat_loop(ws: Any, interval_ms: int, state: dict[str, Any], logger: logging.Logger) -> None:
    """Send heartbeat at the interval Discord requested."""
    # First heartbeat: jittered.
    await asyncio.sleep((interval_ms / 1000.0) * random.random())
    while True:
        # If Discord never acked the previous heartbeat the TCP connection is a
        # zombie: the process stays alive, the read loop blocks forever, and the
        # gateway is silently dead. Detect this through missing acknowledgements.
        # Force a close so the outer loop reconnects.
        if state.get("hb_pending"):
            logger.warning("heartbeat not acked within one interval, closing zombie connection")
            try:
                await ws.close(code=1011, reason="heartbeat ack timeout")
            except Exception:  # noqa: BLE001
                pass
            return
        try:
            state["hb_pending"] = True
            await ws.send(json.dumps({"op": OP_HEARTBEAT, "d": state.get("last_seq")}))
            logger.debug("heartbeat sent seq=%s", state.get("last_seq"))
        except Exception as exc:  # noqa: BLE001
            logger.warning("heartbeat send failed: %s", exc)
            return
        await asyncio.sleep(interval_ms / 1000.0)


class Gateway:
    """Shared by both lanes: taps, session state, liveness."""

    def __init__(self, token: str, logger: logging.Logger, desk: TapDesk) -> None:
        self.token = token
        self.logger = logger
        self.desk = desk
        saved = load_state()
        self.lanes: dict[str, dict[str, Any]] = {
            lane: dict(saved.get(lane) or {}) if isinstance(saved.get(lane), dict) else {}
            for lane in LANES}
        self.live: dict[str, bool] = {lane: False for lane in LANES}
        self.loop_tick = time.monotonic()
        self.identify_lock = asyncio.Lock()
        self.last_identify = 0.0

    def snapshot(self) -> dict[str, Any]:
        keep = ("session_id", "resume_gateway_url", "last_seq")
        return {lane: {k: st[k] for k in keep if k in st} for lane, st in self.lanes.items()}

    async def tick(self) -> None:
        while True:
            self.loop_tick = time.monotonic()
            await asyncio.sleep(1.0)

    def supervise(self) -> None:
        """Runs in its own thread: proves liveness, saves state, ends a frozen process."""
        last_alive_log = 0.0
        while True:
            frozen = time.monotonic() - self.loop_tick
            if frozen > LOOP_FROZEN_SEC:
                self.logger.error("event loop frozen for %.0fs, exiting for a restart", frozen)
                time.sleep(0.5)
                os._exit(EXIT_STOPPED)
            up = [lane for lane, ok in self.live.items() if ok]
            try:
                tmp = HEARTBEAT_PATH.with_suffix(".tmp")
                tmp.write_text(json.dumps({"at": time.time(), "pid": os.getpid(), "live": up}))
                os.replace(tmp, HEARTBEAT_PATH)
                save_state(self.snapshot())
            except OSError as exc:
                self.logger.warning("heartbeat write failed: %s", exc)
            if time.monotonic() - last_alive_log >= ALIVE_LOG_INTERVAL_SEC:
                last_alive_log = time.monotonic()
                self.logger.info("alive: gateway connected, lanes=%s", ",".join(up) or "none")
            time.sleep(HEARTBEAT_EVERY_SEC)


async def login_deadline(gw: "Gateway", lane: str, ws: Any, resuming: bool) -> None:
    """Close a connection whose login Discord never confirms, so the lane retries."""
    state = gw.lanes[lane]
    stalls = int(state.get("stalls") or 0)
    limit = min(LOGIN_TIMEOUT_SEC * 2 ** stalls, LOGIN_TIMEOUT_MAX)
    await asyncio.sleep(limit)
    if gw.live[lane]:
        return
    gw.logger.warning("lane %s login not confirmed in %.0fs, trying again", lane, limit)
    state["stalls"] = stalls + 1
    if resuming:
        for key in ("session_id", "resume_gateway_url", "last_seq"):
            state.pop(key, None)
    await ws.close(code=RESUMABLE_CLOSE)


async def gateway_session(gw: Gateway, lane: str) -> bool:
    """One connection on one lane. Returns True to reconnect at once, False to
    pause first (Discord refused the session)."""
    logger, state = gw.logger, gw.lanes[lane]
    state["hb_pending"] = False
    resuming = bool(state.get("session_id") and state.get("resume_gateway_url"))
    url = (state["resume_gateway_url"] if resuming else GATEWAY_URL).rstrip("/") + GATEWAY_QUERY
    async with websockets.connect(
        url,
        max_size=4_000_000,
        open_timeout=10,
        ping_interval=20,
        ping_timeout=20,
        close_timeout=2,
    ) as ws:
        hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
        if hello.get("op") != OP_HELLO:
            logger.error("lane %s expected HELLO, got %s", lane, hello)
            return False
        heartbeat_interval = hello["d"]["heartbeat_interval"]
        if resuming:
            payload = {
                "op": OP_RESUME,
                "d": {
                    "token": gw.token,
                    "session_id": state["session_id"],
                    "seq": state.get("last_seq"),
                },
            }
            logger.info("lane %s attempting resume seq=%s", lane, state.get("last_seq"))
            await ws.send(json.dumps(payload))
        else:
            payload = {
                "op": OP_IDENTIFY,
                "d": {
                    "token": gw.token,
                    "intents": INTENTS,
                    "properties": {
                        "os": "darwin",
                        "browser": "HarnessGatewayClient",
                        "device": "HarnessGatewayClient",
                    },
                },
            }
            async with gw.identify_lock:
                spacing = IDENTIFY_SPACING_SEC - (time.monotonic() - gw.last_identify)
                if gw.last_identify and spacing > 0:
                    await asyncio.sleep(spacing)
                await identify_budget_gate(logger)
                logger.info("lane %s identifying with gateway intents=%s", lane, INTENTS)
                await ws.send(json.dumps(payload))
                gw.last_identify = time.monotonic()

        hb_task = asyncio.create_task(heartbeat_loop(ws, heartbeat_interval, state, logger))
        login_task = asyncio.create_task(login_deadline(gw, lane, ws, resuming))
        try:
            async for raw in ws:
                msg = json.loads(raw)
                op = msg.get("op")
                if op == OP_DISPATCH:
                    event = msg.get("t")
                    data = msg.get("d") or {}
                    if event == "INTERACTION_CREATE":
                        try:
                            gw.desk.on_interaction(data, lane)
                        except Exception as exc:  # noqa: BLE001 - one bad tap never drops the lane
                            logger.exception("tap handling failed: %s", exc)
                    elif event == "READY":
                        state["session_id"] = data.get("session_id")
                        state["resume_gateway_url"] = data.get("resume_gateway_url")
                        gw.live[lane] = True
                        state["stalls"] = 0
                        logger.info(
                            "READY user=%s lane=%s session_id=%s",
                            (data.get("user") or {}).get("username", "?"), lane, state["session_id"],
                        )
                    elif event == "RESUMED":
                        gw.live[lane] = True
                        state["stalls"] = 0
                        logger.info("RESUMED ok lane=%s", lane)
                if msg.get("s") is not None:
                    state["last_seq"] = msg["s"]
                if op == OP_HEARTBEAT:
                    # Discord requesting an immediate heartbeat.
                    await ws.send(json.dumps({"op": OP_HEARTBEAT, "d": state.get("last_seq")}))
                elif op == OP_HEARTBEAT_ACK:
                    state["hb_pending"] = False
                elif op == OP_RECONNECT:
                    logger.info("lane %s: gateway requested reconnect", lane)
                    return True
                elif op == OP_INVALID_SESSION:
                    resumable = bool(msg.get("d"))
                    logger.warning("lane %s: invalid session, resumable=%s", lane, resumable)
                    if not resumable:
                        for key in ("session_id", "resume_gateway_url", "last_seq"):
                            state.pop(key, None)
                    return False
            return True
        finally:
            gw.live[lane] = False
            login_task.cancel()
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass
            await ws.close(code=RESUMABLE_CLOSE)


async def run_lane(gw: Gateway, lane: str) -> None:
    """Keep one lane connected for good. Raises FatalGatewayError only."""
    logger = gw.logger
    backoff = BACKOFF_MIN
    net_wait = 1.0
    connects: list[float] = []
    while True:
        # Hard rate ceiling. Even a defect nobody predicted cannot exceed this.
        now = time.monotonic()
        connects = [t for t in connects if now - t < CONNECT_WINDOW_SEC]
        if len(connects) >= MAX_CONNECTS_PER_HOUR:
            wait = CONNECT_WINDOW_SEC - (now - connects[0]) + 1.0
            logger.error("lane %s reconnect rate ceiling hit (%s connects in the last hour), "
                         "pausing %.0fs", lane, len(connects), wait)
            await asyncio.to_thread(
                alert_errors_channel,
                f"Discord gateway lane {lane} hit its reconnect rate ceiling "
                f"({len(connects)} connects in an hour). Pausing it {wait:.0f}s. "
                "Something is wrong, check logs/client.log.",
                logger,
            )
            await asyncio.sleep(wait)
            continue
        connects.append(now)
        try:
            at_once = await gateway_session(gw, lane)
            backoff, net_wait = BACKOFF_MIN, 1.0
            logger.info("lane %s session ended, reconnecting", lane)
            await asyncio.sleep(0 if at_once else 1 + random.random() * 4)
        except Exception as exc:  # noqa: BLE001
            code = close_code_of(exc)
            if code in FATAL_CLOSE_CODES:
                raise FatalGatewayError(code, str(exc)) from exc
            if code is None and isinstance(exc, (OSError, asyncio.TimeoutError)):
                # Never reached Discord, so it costs nothing to try again soon.
                connects.pop()
                logger.warning("lane %s cannot reach Discord (%s: %s), retrying in %.0fs",
                               lane, type(exc).__name__, exc, net_wait)
                await asyncio.sleep(net_wait)
                net_wait = min(net_wait * 2, NETWORK_RETRY_MAX)
                continue
            logger.warning("lane %s session error (transient): %s", lane, exc)
            if code is not None and gw.lanes[lane].get("session_id") and len(connects) < 5:
                continue  # a dropped connection: resume straight away
            sleep_for = min(backoff, BACKOFF_MAX) * (0.5 + random.random())  # jitter
            logger.info("lane %s reconnecting in %.1fs", lane, sleep_for)
            await asyncio.sleep(sleep_for)
            backoff = min(backoff * 2, BACKOFF_MAX)


def last_refusal() -> dict[str, Any]:
    """The refused login this process starts after, if there was one."""
    try:
        rec = json.loads(FATAL_PATH.read_text())
        return rec if isinstance(rec, dict) else {}
    except (OSError, ValueError):
        return {}


async def refused(fatal: FatalGatewayError, before: dict[str, Any], logger: logging.Logger) -> None:
    """Note a refused login, tell the owner once a day, and wait before the engine starts this again."""
    now, told = time.time(), float(before.get("told") or 0)
    again = before.get("code") == fatal.code and now - told < REFUSED_TELL_SEC
    FATAL_PATH.write_text(json.dumps({"at": now, "code": fatal.code, "reason": fatal.reason[:300],
                                      "told": told if again else now}))
    if not again:
        await asyncio.to_thread(
            alert_errors_channel,
            f"Discord refused the button listener's login (code {fatal.code}: {fatal.reason}). Buttons do not work until this is "
            "fixed. Usually the bot token is wrong or was reset, or Message Content Intent is off: open "
            "https://discord.com/developers/applications, choose the bot, then Bot. It tries again every hour. "
            "To try at once, turn the discord-gateway-client job off and on.",
            logger,
        )
    await asyncio.sleep(REFUSED_WAIT_SEC)


async def run_forever() -> int:
    logger = setup_logging()
    token = load_token()
    before = last_refusal()
    FATAL_PATH.unlink(missing_ok=True)
    answerer = Answerer(logger)
    answerer.start()
    desk = TapDesk(logger, answerer, PressJournal())
    gw = Gateway(token, logger, desk)
    threading.Thread(target=gw.supervise, name="supervise", daemon=True).start()
    jobs = [asyncio.create_task(gw.tick()), asyncio.create_task(desk.finish_cut_off())]
    try:
        await asyncio.gather(*(run_lane(gw, lane) for lane in LANES))
    except FatalGatewayError as fatal:
        logger.error("FATAL: %s. Not reconnecting.", fatal)
        await refused(fatal, before, logger)
    for job in jobs:
        job.cancel()
    logger.listener.stop()  # type: ignore[attr-defined]
    return 0


def stop_signal(sig: int, _frame: Any) -> None:
    """A stop signal must never look like a finished job: see the module notes.
    os._exit drops the sockets without a goodbye, so the sessions stay resumable
    and Discord replays what arrived in between."""
    try:
        sys.stderr.write(f"stopped by signal {sig}, launchd will restart this\n")
    finally:
        os._exit(EXIT_STOPPED)


def main() -> int:
    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    signal.signal(signal.SIGHUP, stop_signal)
    return asyncio.run(run_forever())


if __name__ == "__main__":
    sys.exit(main())
