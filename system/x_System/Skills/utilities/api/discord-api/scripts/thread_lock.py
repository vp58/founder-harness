#!/usr/bin/env python3
"""One poster at a time per Discord thread.

A worker's reply, an Approve card
(two or three messages) and a card move are each several Discord posts. With
nothing serializing them, a reply can land between a card's own messages, or two
posters can interleave their reply and card.

`channel_lock(channel_id)` is an advisory file lock, one file per thread. It is
held around "post the reply, then move the card below it" (send_message.py) and
around "post the card, then retire the cards it replaces" (request_approval.py).

It never blocks a post for long and never raises: after `timeout` seconds, or on
any error, the caller proceeds unlocked. A child process started while the lock
is held sees THREAD_POST_LOCK_HELD and does not wait on its own parent.
"""
from __future__ import annotations

import contextlib
import fcntl
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
ENV = "THREAD_POST_LOCK_HELD"


def _lock_dir() -> Path:
    return Path(os.environ.get(
        "THREAD_POST_LOCK_DIR",
        str(VAULT / "x_System/Assistant/logs/cx-chat-headless/locks")))


@contextlib.contextmanager
def channel_lock(channel_id, timeout: float = 30.0):
    """Yield "locked", "inherited" or "unlocked". Never raises on lock trouble."""
    cid = re.sub(r"[^0-9A-Za-z_-]", "", str(channel_id))[:64]
    held = [h for h in os.environ.get(ENV, "").split(",") if h]
    if not cid:
        yield "unlocked"
        return
    if cid in held:
        yield "inherited"
        return
    fh = None
    state = "unlocked"
    try:
        d = _lock_dir()
        d.mkdir(parents=True, exist_ok=True)
        fh = open(d / f"{cid}.lock", "a+")
        deadline = time.monotonic() + max(0.0, float(timeout))
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                state = "locked"
                break
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.2)
    except Exception:  # noqa: BLE001  a lock problem must never stop a post
        state = "unlocked"
    prev = os.environ.get(ENV)
    if state == "locked":
        os.environ[ENV] = ",".join(held + [cid])
    try:
        yield state
    finally:
        if state == "locked":
            if prev is None:
                os.environ.pop(ENV, None)
            else:
                os.environ[ENV] = prev
        if fh is not None:
            try:
                fcntl.flock(fh, fcntl.LOCK_UN)
                fh.close()
            except Exception:  # noqa: BLE001
                pass
