#!/usr/bin/env python3
"""SHADOW JUDGE. Zero-authority local-model comparison.

When enabled by the owner, send the SAME prompt on each LIVE phase-2 judge call to the configured local
LM Studio endpoint (with
constrained json_schema output) and log BOTH
verdicts side by side to a JSONL ledger. The local verdict has ZERO effect on
production; this module is called fire-and-forget AFTER the production verdict
is already determined.

Design guarantees:
- fire_shadow() NEVER raises and NEVER blocks: it spawns a fully detached
  subprocess and returns immediately. Any failure inside is swallowed.
- The worker subprocess has a hard timeout on the local HTTP call; if the local
  endpoint is down/slow it logs an error row and exits. Production triage is
  untouched either way.
- Kill switch: create the file shadow-judge.disabled next to the ledger to
  disable shadowing entirely (fire_shadow becomes a no-op).
- Every 10th shadowed email also spools its prompt (shadow-120b-spool/) as a
  replay sample for model evaluations. The separate batch pass
  (shadow_batch_120b.py) is disabled. The configured local model
  judges each shadowed email live.

Ledger: x_System/Assistant/triage/shadow-judge-ledger.jsonl
Spool:  x_System/Assistant/triage/shadow-120b-spool/*.json
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

TRIAGE_DIR = Path("__HARNESS_HOME__/x_System/Assistant/triage")
LEDGER = TRIAGE_DIR / "shadow-judge-ledger.jsonl"
SPOOL_DIR = TRIAGE_DIR / "shadow-120b-spool"
KILL_SWITCH = TRIAGE_DIR / "shadow-judge.disabled"

LOCAL_URL = os.environ.get("SHADOW_LOCAL_URL", "http://localhost:1234/v1/chat/completions")
# If using LM Studio, match the configured model to the fixed
# identifier set by `lms load ... --identifier local-qwen3.6-35b-a3b` (shadow_health.py).
# Fallback: set SHADOW_LOCAL_MODEL=local-gpt-oss-120b and load that model instead.
LOCAL_MODEL = os.environ.get("SHADOW_LOCAL_MODEL", "local-qwen3.6-35b-a3b")
# A cold 20K-token production prompt takes about 25s to prefill on the 120B
# (115-180s on the old 27B). The model is shared with the #local agent, so a
# shadow call may queue behind a long local reply: 600s covers that wait.
# Production is fire-and-forget and remains unaffected.
LOCAL_TIMEOUT_SEC = int(os.environ.get("SHADOW_LOCAL_TIMEOUT", "600"))
# Qwen3.6-35B-A3B thinks for 2,000+ tokens (about 65 s) per verdict unless
# To disable thinking for this model in LM Studio, use "none".
# Use "low" for gpt-oss.
LOCAL_REASONING_EFFORT = os.environ.get("SHADOW_LOCAL_REASONING_EFFORT", "none")
LOCAL_MAX_TOKENS = int(os.environ.get("SHADOW_LOCAL_MAX_TOKENS", "2500"))
SPOOL_EVERY_N = 10

# Constrained output schema: proved 20/20 valid + correct in Phase 0 battery.
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "disposition": {"type": "string", "enum": ["archive", "keep"]},
        "matched_intent": {"type": "string"},
        "bucket": {"type": "string"},
        "side_effects": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "reason": {"type": "string"},
    },
    "required": ["disposition", "confidence", "bucket", "reason"],
    "additionalProperties": True,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _append_ledger(row: dict) -> None:
    try:
        TRIAGE_DIR.mkdir(parents=True, exist_ok=True)
        with LEDGER.open("a") as fh:
            fh.write(json.dumps({"ts": _now(), **row}) + "\n")
    except Exception:
        pass


def fire_shadow(prompt: str, meta: dict) -> None:
    """Fire-and-forget shadow evaluation. NEVER raises, NEVER blocks.

    meta: {message_id, from_email, subject, prod_disposition, prod_confidence,
           prod_agent, prod_source}
    """
    try:
        if KILL_SWITCH.exists():
            return
        payload = {"prompt": prompt, "meta": meta}
        fd, path = tempfile.mkstemp(prefix="shadow-judge-", suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(payload, fh)
        # Fully detached: new session, no inherited pipes; triage never waits.
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--worker", path],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        pass


def _worker(payload_path: str) -> int:
    try:
        with open(payload_path) as fh:
            payload = json.load(fh)
    except Exception:
        return 1
    finally:
        try:
            os.unlink(payload_path)
        except Exception:
            pass

    prompt = payload.get("prompt") or ""
    meta = payload.get("meta") or {}
    mid = str(meta.get("message_id", ""))
    row = {
        "mid_hash": hashlib.sha256(mid.encode()).hexdigest()[:10],
        "from_domain": str(meta.get("from_email", "")).split("@")[-1][:60],
        "subject": str(meta.get("subject", ""))[:80],
        "prod": {
            "disposition": meta.get("prod_disposition", ""),
            "confidence": meta.get("prod_confidence", ""),
            "agent": meta.get("prod_agent", ""),
            "source": meta.get("prod_source", ""),
        },
        "local": {"model": LOCAL_MODEL},
    }

    import fcntl
    import urllib.request

    # SERIALIZE local calls: triage judges emails
    # sequentially but shadow workers are fire-and-forget, so bursts of
    # concurrent workers piled up and overflowed the model's context pool
    # (LM Studio splits context across parallel slots; observed as HTTP 400
    # "Context size has been exceeded" on the first live cycle). The model now
    # loads with parallel=1 and workers take a file lock so exactly one local
    # call runs at a time; the lock wait is bounded so a wedged worker cannot
    # queue forever (fail-open: give up, log, exit).
    lock_fh = None
    try:
        TRIAGE_DIR.mkdir(parents=True, exist_ok=True)
        lock_fh = open(TRIAGE_DIR / "shadow-judge.lock", "w")
        lock_deadline = time.time() + 600  # bounded queue wait
        while True:
            try:
                fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > lock_deadline:
                    row["local"]["error"] = "lock wait exceeded 600s (queue backed up)"
                    row["agree"] = row["agree_effective"] = row["dangerous_disagreement"] = None
                    _append_ledger(row)
                    return 0
                time.sleep(2)
    except Exception:
        pass  # lock machinery failure never blocks the attempt

    body = json.dumps({
        "model": LOCAL_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        # Verdict is under 150 tokens plus a short reasoning channel; the cap
        # prevents any regression into runaway generation.
        "max_tokens": LOCAL_MAX_TOKENS,
        "reasoning_effort": LOCAL_REASONING_EFFORT,
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "verdict", "strict": True, "schema": VERDICT_SCHEMA}},
    }).encode()
    req = urllib.request.Request(LOCAL_URL, data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=LOCAL_TIMEOUT_SEC) as resp:
            r = json.load(resp)
        dt = round(time.time() - t0, 1)
        txt = r["choices"][0]["message"]["content"] or ""
        v = json.loads(txt)
        disp = str(v.get("disposition", "")).strip().lower()
        if disp != "archive":
            disp = "keep"  # same fail-closed coercion as production
        conf = str(v.get("confidence", "")).strip().lower()
        row["local"].update({
            "disposition": disp,
            "confidence": conf,
            "matched_intent": str(v.get("matched_intent", ""))[:60],
            "latency_s": dt,
        })
        prod_disp = str(row["prod"]["disposition"]).lower()
        prod_conf = str(row["prod"]["confidence"]).lower()
        row["agree"] = (disp == prod_disp)
        # The decision that matters: would the RELEASE decision differ?
        # Production releases only on archive+high.
        row["agree_effective"] = (
            (disp == "archive" and conf == "high")
            == (prod_disp == "archive" and prod_conf == "high")
        )
        # The dangerous direction: production keeps, local would release.
        row["dangerous_disagreement"] = (
            prod_disp == "keep" and disp == "archive" and conf == "high"
        )
    except Exception as exc:  # endpoint down/slow/bad JSON: log a miss, move on
        row["local"]["error"] = str(exc)[:150]
        row["local"]["latency_s"] = round(time.time() - t0, 1)
        row["agree"] = None
        row["agree_effective"] = None
        row["dangerous_disagreement"] = None

    _append_ledger(row)

    # Spool every Nth email for the 120B batch pass (prompt + prod verdict).
    try:
        n = sum(1 for _ in LEDGER.open())
        if n % SPOOL_EVERY_N == 0:
            SPOOL_DIR.mkdir(parents=True, exist_ok=True)
            spool_path = SPOOL_DIR / f"{int(time.time())}-{row['mid_hash']}.json"
            spool_path.write_text(json.dumps({"prompt": prompt, "meta": meta}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        raise SystemExit(_worker(sys.argv[2]))
    print("shadow_judge.py: import fire_shadow() or run with --worker <payload.json>", file=sys.stderr)
    raise SystemExit(2)
