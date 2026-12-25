#!/usr/bin/env python3
"""Shared helpers for the AIO Outreach System.

Central home for: config loading, the shadow-mode P0 guard, the local tracker
state (source of truth while Attio push is staged), and small utilities. NO
outbound send lives here. The shadow guard exists so any code path that tries
to send to a third party while shadow_mode is on fails LOUD instead of leaking.
"""
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

# scripts/lib.py -> aio-outreach -> marketing -> Skills -> x_System -> vault
SKILL_DIR = Path(__file__).resolve().parents[1]
XSYSTEM_DIR = Path(__file__).resolve().parents[4]
VAULT = Path(__file__).resolve().parents[5]
CONFIG_PATH = SKILL_DIR / "config.json"


def load_config() -> dict:
    with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def state_path(cfg: dict) -> Path:
    return VAULT / cfg["state_file"]


def load_state(cfg: dict) -> dict:
    p = state_path(cfg)
    if not p.exists():
        return {"targets": {}, "events": [], "drafts": [], "created": now_iso()}
    with open(p, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_state(cfg: dict, state: dict) -> None:
    p = state_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    state["updated"] = now_iso()
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def strip_gws_noise(text: str) -> str:
    """Drop gws keyring/banner chatter that precedes real output.

    gws prints lines like "Using keyring backend: keyring" on stdout or stderr
    before its JSON body. That banner is NOT an error and must never be treated
    as one. Only a non-zero exit or malformed JSON is a real failure.
    """
    if not text:
        return ""
    keep = []
    for line in text.splitlines():
        low = line.strip().lower()
        if not low:
            continue
        if "keyring" in low and low.startswith(("using ", "warning", "info", "keyring")):
            continue
        keep.append(line)
    return "\n".join(keep).strip()


def parse_gws_json(stdout: str) -> dict:
    """Parse a gws JSON payload, tolerating a leading banner line.

    Returns {} for genuinely empty output. Raises ValueError only when the
    remaining text is present but not valid JSON.
    """
    body = strip_gws_noise(stdout)
    if not body:
        return {}
    start = min((i for i in (body.find("{"), body.find("[")) if i != -1), default=-1)
    if start == -1:
        raise ValueError(f"gws returned no JSON payload: {body[:300]}")
    return json.loads(body[start:])


class ShadowModeError(RuntimeError):
    """Raised when an outbound send is attempted while shadow_mode is on."""


def assert_send_allowed(cfg: dict, what: str) -> None:
    """P0 gate. Call this immediately before ANY third-party outbound send.

    While shadow_mode is true this raises, so a send can never leak. Flipping
    the flag off is necessary but NOT sufficient: every live send still needs
    Owner's explicit per-send approval via the normal send-gate path.
    """
    if cfg.get("shadow_mode", True):
        raise ShadowModeError(
            f"SHADOW MODE: refusing to send {what!r}. shadow_mode=true in "
            f"config.json. No third-party outbound may fire. Draft/stage only."
        )


def get_secret(name: str) -> str:
    get_secret_sh = XSYSTEM_DIR / "Scripts" / "get-secret.sh"
    res = subprocess.run(
        ["bash", str(get_secret_sh), name],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise SystemExit(f"could not read secret {name!r}: {res.stderr.strip()}")
    return res.stdout.strip()


def log_event(cfg: dict, state: dict, kind: str, detail: str) -> None:
    state.setdefault("events", []).append(
        {"ts": now_iso(), "kind": kind, "detail": detail}
    )
