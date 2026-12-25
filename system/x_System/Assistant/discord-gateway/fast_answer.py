#!/usr/bin/env python3
"""Answers a Discord button tap before anything else happens, and remembers it.

Discord reports a timeout when a tap is not answered
within 3 seconds. Starting a new Python process and opening
a new TLS connection for each tap can consume much of that deadline on
a busy machine. The gateway client answers from memory, on a connection
that is already open:

  Answerer      keeps a few TLS connections to Discord warm and sends the answer
                on one of them. If no reply lands within HEDGE_SEC the same
                answer is sent again on another connection. Discord accepts one
                answer per tap and refuses the rest with code 40060, which here
                means "already answered", so a repeat can never act twice.
  PressJournal  one line per event for every tap (received, answered, done) on
                local disk, written by its own thread so a slow disk never delays
                an answer. The interaction token is a credential and is never
                written. After a restart the journal says which taps were already
                handled and which were cut off.

Neither class decides anything about approvals. The send daemon
(marker-watcher.py) stays the only place that authorises and executes a send.
"""
from __future__ import annotations

import http.client
import json
import logging
import os
import queue
import ssl
import threading
import time
from pathlib import Path
from typing import Any, Callable

DISCORD_HOST = "discord.com"
API = "/api/v10"
WARM_CONNECTIONS = 3
KEEP_WARM_SEC = 20.0    # ping an idle connection this often
MAX_IDLE_SEC = 50.0     # never trust a connection idle for longer than this
HEDGE_SEC = 0.6         # no reply yet: send the same answer on a second connection
ATTEMPT_TIMEOUT = 4.0
MAX_ATTEMPTS = 4
ALREADY_ANSWERED = 40060
HEADERS = {"Content-Type": "application/json",
           "User-Agent": "HarnessInteractionRouter/2.0"}

STATE_DIR = Path(os.path.expanduser("~/.local/state/discord-gateway"))
JOURNAL_PATH = STATE_DIR / "presses.jsonl"
JOURNAL_KEEP_LINES = 3000


def _code_of(text: str) -> int | None:
    try:
        return int(json.loads(text).get("code"))
    except Exception:  # noqa: BLE001
        return None


class Answerer:
    def __init__(self, logger: logging.Logger,
                 connect: Callable[[], http.client.HTTPConnection] | None = None,
                 warm: int = WARM_CONNECTIONS) -> None:
        self.logger = logger
        self.warm = warm
        self._ssl = ssl.create_default_context()
        self._connect = connect or self._new_tls
        self._idle: list[tuple[http.client.HTTPConnection, float]] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def _new_tls(self) -> http.client.HTTPConnection:
        conn = http.client.HTTPSConnection(DISCORD_HOST, timeout=ATTEMPT_TIMEOUT,
                                           context=self._ssl)
        conn.connect()
        return conn

    # ---- connection pool ----
    def _take(self) -> http.client.HTTPConnection | None:
        now = time.monotonic()
        stale = []
        got = None
        with self._lock:
            while self._idle and got is None:
                conn, used = self._idle.pop()   # most recently used first
                if now - used <= MAX_IDLE_SEC:
                    got = conn
                else:
                    stale.append(conn)
        for conn in stale:
            conn.close()
        return got

    def _give(self, conn: http.client.HTTPConnection) -> None:
        with self._lock:
            if len(self._idle) < self.warm and not self._stop.is_set():
                self._idle.append((conn, time.monotonic()))
                return
        conn.close()

    def keep_warm_once(self) -> int:
        """Ping idle connections and open missing ones. Returns how many are ready.
        One connection is out of the pool at a time, so a tap always finds others."""
        for _ in range(self.warm):
            with self._lock:
                have = len(self._idle)
                oldest = None
                if self._idle:
                    if time.monotonic() - self._idle[0][1] >= KEEP_WARM_SEC:
                        oldest = self._idle.pop(0)[0]
                    elif have >= self.warm:
                        break
            conn = oldest
            try:
                conn = conn or self._connect()
                conn.request("GET", f"{API}/gateway", headers=HEADERS)
                conn.getresponse().read()
                self._give(conn)
            except Exception as exc:  # noqa: BLE001
                self.logger.debug("keep-warm failed: %s", exc)
                if conn is not None:
                    conn.close()
        with self._lock:
            return len(self._idle)

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.is_set():
                self.keep_warm_once()
                self._stop.wait(5.0)
        threading.Thread(target=loop, name="keep-warm", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    # ---- answering ----
    def _attempt(self, path: str, body: bytes, fresh: bool, out: queue.Queue) -> None:
        conn = None
        try:
            conn = (None if fresh else self._take()) or self._connect()
            conn.request("POST", path, body=body, headers=HEADERS)
            resp = conn.getresponse()
            text = resp.read().decode("utf-8", errors="replace")
            self._give(conn)
            out.put((resp.status, text))
        except Exception as exc:  # noqa: BLE001
            if conn is not None:
                conn.close()
            out.put((0, f"{type(exc).__name__}: {exc}"))

    def answer(self, interaction_id: str, interaction_token: str,
               response_type: int, payload: dict[str, Any] | None) -> tuple[int, str]:
        """Send one answer. Returns (http status, body); status 0 = no reply at all."""
        body: dict[str, Any] = {"type": response_type}
        if payload is not None:
            body["data"] = payload
        raw = json.dumps(body).encode("utf-8")
        path = f"{API}/interactions/{interaction_id}/{interaction_token}/callback"
        out: queue.Queue = queue.Queue()
        started = running = 0
        last: tuple[int, str] = (0, "no reply")
        give_up = time.monotonic() + ATTEMPT_TIMEOUT + 1.0
        while time.monotonic() < give_up:
            if started < MAX_ATTEMPTS:
                threading.Thread(target=self._attempt, args=(path, raw, started > 0, out),
                                 name="answer", daemon=True).start()
                started += 1
                running += 1
            elif running == 0:
                break
            try:
                status, text = out.get(timeout=HEDGE_SEC)
            except queue.Empty:
                continue
            running -= 1
            if 200 <= status < 300:
                return status, text
            if _code_of(text) == ALREADY_ANSWERED:
                return 204, "already answered"
            last = (status, text)
            if 400 <= status < 500 and status != 429:
                # Discord's verdict is final, unless an earlier copy is still out.
                if running == 0:
                    return last
                started = MAX_ATTEMPTS
        return last


class PressJournal:
    """Append-only record of taps. Never holds the interaction token."""

    def __init__(self, path: Path = JOURNAL_PATH) -> None:
        self.path = path
        self._q: queue.Queue = queue.Queue()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.presses = self._load()
        self._compact()
        threading.Thread(target=self._writer, name="press-journal", daemon=True).start()

    def _load(self) -> dict[str, dict[str, Any]]:
        presses: dict[str, dict[str, Any]] = {}
        try:
            lines = self.path.read_text(errors="replace").splitlines()[-JOURNAL_KEEP_LINES:]
        except FileNotFoundError:
            return presses
        for line in lines:
            try:
                rec = json.loads(line)
                presses.setdefault(str(rec["id"]), {}).update(rec)
            except Exception:  # noqa: BLE001 - a line cut off by a crash
                continue
        return presses

    def _compact(self) -> None:
        """Rewrite as one line per tap, owner-only, newest JOURNAL_KEEP_LINES // 3."""
        keep = list(self.presses.items())[-(JOURNAL_KEEP_LINES // 3):]
        self.presses = dict(keep)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.writelines(json.dumps(rec) + "\n" for _, rec in keep)
        os.replace(tmp, self.path)

    def _writer(self) -> None:
        while True:
            rec, done = self._q.get()
            try:
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    os.write(fd, (json.dumps(rec) + "\n").encode("utf-8"))
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError:
                pass
            finally:
                if done is not None:
                    done.set()

    def note(self, press_id: str, wait: float = 0.0, **fields: Any) -> None:
        rec = {"id": press_id, **fields}
        self.presses.setdefault(press_id, {}).update(rec)
        done = threading.Event() if wait else None
        self._q.put((rec, done))
        if done is not None:
            done.wait(wait)
