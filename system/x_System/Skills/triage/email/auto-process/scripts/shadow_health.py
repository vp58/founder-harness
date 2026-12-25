#!/usr/bin/env python3
"""Self-healing health pass for the LOCAL-MODEL serving layer (shadow judge).

Scope is STRICTLY the local serving layer: the LM Studio server, the loaded
resident model (Qwen3.6-35B-A3B, previously gpt-oss-120b), the shadow worker's lock file. It NEVER touches production triage
logic or config, never edits the judge or floor, never archives mail. Problems
on the triage side (hook missing, ledger stalled while triage runs) are
ALERTED, never auto-edited.

Escalation: a failed heal, or the same heal firing 2 days running (flapping),
posts a diagnosis to #errors and stops retrying that heal for the day.

decide() is pure (state + history in, plan out) so it is unit-testable with
fakes: see tests/test_shadow_health.py.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TRIAGE_DIR = Path("__HARNESS_HOME__/x_System/Assistant/triage")
LEDGER = TRIAGE_DIR / "shadow-judge-ledger.jsonl"
PROD_LOG = TRIAGE_DIR / "phase2-intent.log"
KILL_SWITCH = TRIAGE_DIR / "shadow-judge.disabled"
LOCK_FILE = TRIAGE_DIR / "shadow-judge.lock"
HISTORY = TRIAGE_DIR / "shadow-health-history.json"
HEAL_LOG = TRIAGE_DIR / "shadow-daily-report.log"
JUDGE_FILE = Path(__file__).resolve().parent / "phase2-intent-judge.py"
MODEL_DIR = Path.home() / ".lmstudio/models/lmstudio-community/Qwen3.6-35B-A3B-GGUF"
MODEL_MIN_BYTES = 35e9  # Q8_0 weights are 36.9 GB
LMS = str(Path.home() / ".lmstudio/bin/lms")
# One resident model on the local machine (chosen by the owner; later switched to the
# fastest top-tier model on a public open-LLM leaderboard): Qwen3.6-35B-A3B at
# 8-bit serves both the shadow judge and the #local agent. Fallbacks kept on
# disk: MODEL="openai/gpt-oss-120b" (identifier local-gpt-oss-120b, dir
# gpt-oss-120b-GGUF, min 55e9) or MODEL="qwen/qwen3.8-27b" (context 32768).
MODEL = "qwen/qwen3.6-35b-a3b"
# Every load assigns this fixed identifier and first checks `lms ps --json`
# for it, loading only when no copy is resident. A load without an identifier
# while a copy is already resident creates a numbered duplicate (`qwen/qwen3.8-27b:2`), which is how an 18 GB second
# copy sat resident for over a week unnoticed.
MODEL_IDENTIFIER = "local-qwen3.6-35b-a3b"
LOAD_ARGS = ["-c", "131072", "--parallel", "1", "--identifier", MODEL_IDENTIFIER, "--yes"]
URL = "http://localhost:1234/v1/chat/completions"
ERRORS_CHANNEL = "YOUR_ERRORS_CHANNEL_ID"
SEND = "__HARNESS_HOME__/x_System/Scripts/notify.py"

HEALABLE = {"restart_server", "load_model", "clear_lock", "unload_duplicates"}


# ---------------- state gathering (effectful) ----------------

def probe_server(timeout=15) -> bool:
    """Check API availability without running inference or evicting KV cache.

    The old `Say OK` completion displaced the 18K-token judge prefix from the
    model's single cache slot. That made the next real shadow call cold and was
    a direct cause of 120-second timeouts. Model readiness is checked
    separately through `lms ps`, so a non-generating API probe is sufficient.
    """
    try:
        req = urllib.request.Request("http://localhost:1234/v1/models")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = json.load(r)
        return isinstance(payload.get("data"), list)
    except Exception:
        return False


def loaded_instances(timeout=60):
    """Identifiers of every loaded instance of MODEL, or None if `lms ps` failed.

    None means UNKNOWN, never "not loaded": a failed or timed-out listing must
    never trigger a load, or a healthy resident copy gets a duplicate beside it.
    """
    try:
        r = subprocess.run([LMS, "ps", "--json"], capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            return None
        rows = json.loads(r.stdout or "[]")
        return [row.get("identifier", "") for row in rows
                if row.get("modelKey") == MODEL
                or str(row.get("identifier", "")).startswith((MODEL, MODEL_IDENTIFIER))]
    except Exception:
        return None


def gather_state() -> dict:
    st = {}
    st["server_ok"] = probe_server()
    ids = loaded_instances()
    st["yourco_ok"] = ids is not None
    st["model_loaded"] = bool(ids) and MODEL_IDENTIFIER in ids
    st["duplicate_ids"] = [i for i in (ids or []) if i != MODEL_IDENTIFIER]
    st["kill_switch"] = KILL_SWITCH.exists()
    try:
        st["hook_intact"] = "SHADOW MODE (Phase 1" in JUDGE_FILE.read_text()
    except Exception:
        st["hook_intact"] = False
    # Ledger stalled: production judged something in the last 6h but the ledger
    # has no row in the hour after the last production judgment.
    st["ledger_stalled"] = False
    try:
        last_prod = None
        for line in PROD_LOG.open():
            pass
        if line:
            last_prod = datetime.fromisoformat(json.loads(line)["ts"])
        last_shadow = None
        if LEDGER.exists():
            for l2 in LEDGER.open():
                pass
            last_shadow = datetime.fromisoformat(json.loads(l2)["ts"])
        now = datetime.now(timezone.utc)
        if last_prod and (now - last_prod).total_seconds() < 6 * 3600:
            if not last_shadow or (last_prod - last_shadow).total_seconds() > 3600:
                st["ledger_stalled"] = True
    except Exception:
        pass
    # Stale lock: lock file exists and is not held by any live worker.
    st["stale_lock"] = False
    try:
        if LOCK_FILE.exists():
            import fcntl
            fh = open(LOCK_FILE, "w")
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fh, fcntl.LOCK_UN)
            except OSError:
                workers = subprocess.run(["pgrep", "-f", "shadow_judge.py --worker"],
                                          capture_output=True, text=True).stdout.strip()
                if not workers:
                    st["stale_lock"] = True
            finally:
                fh.close()
    except Exception:
        pass
    try:
        df = os.statvfs("/")
        st["disk_free_pct"] = round(df.f_bavail / df.f_blocks * 100)
    except Exception:
        st["disk_free_pct"] = 100
    try:
        out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout
        st["mem_free_pct"] = next((int(t.rstrip("%")) for t in out.split() if t.endswith("%")), 100)
    except Exception:
        st["mem_free_pct"] = 100
    try:
        ggufs = list(MODEL_DIR.glob("*.gguf"))
        st["model_files_ok"] = sum(f.stat().st_size for f in ggufs) > MODEL_MIN_BYTES and not list(MODEL_DIR.glob("downloading_*"))
    except Exception:
        st["model_files_ok"] = False
    return st


# ---------------- decision logic (PURE, unit-tested) ----------------

def decide(state: dict, recent_heal_days: dict) -> dict:
    """state -> {'heals': [...], 'alerts': [...], 'escalations': [...]}.

    recent_heal_days: {heal_name: count of distinct prior days it fired
    within the last 2 days}. A heal that already fired on a prior recent day
    escalates instead of silently healing again (flapping).
    """
    heals, alerts, escalations = [], [], []

    def plan(heal, why):
        if recent_heal_days.get(heal, 0) >= 1:
            escalations.append(f"flapping: {heal} needed again ({why}); stopping auto-retry")
        else:
            heals.append((heal, why))

    if state.get("duplicate_ids"):
        plan("unload_duplicates", "extra copies resident: " + ", ".join(state["duplicate_ids"]))

    if state.get("yourco_ok") is False:
        # Loaded state unknown: alert, never load (loading blind makes duplicates).
        alerts.append("lms ps failed or timed out; loaded-model state unknown, no load attempted")
    elif not state.get("server_ok"):
        if state.get("model_loaded"):
            plan("restart_server", "server not answering completions though model shows loaded")
        else:
            plan("load_model", "server has no model loaded / not answering")
    elif not state.get("model_loaded"):
        plan("load_model", f"{MODEL_IDENTIFIER} not in loaded-model list")

    if state.get("stale_lock"):
        plan("clear_lock", "shadow lock file held by no live worker")

    # Triage-side conditions: ALERT ONLY, never edit.
    if not state.get("hook_intact"):
        alerts.append("shadow hook missing from phase2-intent-judge.py; NOT auto-editing production code, needs manual review")
    if state.get("kill_switch"):
        alerts.append("shadow kill switch present (shadow intentionally disabled?)")
    if state.get("ledger_stalled") and state.get("hook_intact") and not state.get("kill_switch"):
        alerts.append("ledger stalled: production judged mail recently but no shadow rows followed; triage-side issue, needs manual review")

    if state.get("disk_free_pct", 100) < 5:
        alerts.append(f"disk critically low ({state['disk_free_pct']}% free)")
    if state.get("mem_free_pct", 100) < 10:
        alerts.append(f"memory critically low ({state['mem_free_pct']}% free)")
    if not state.get("model_files_ok"):
        alerts.append(f"{MODEL} files incomplete or missing; loads would fail")

    return {"heals": heals, "alerts": alerts, "escalations": escalations}


# ---------------- heal execution (effectful, serving layer ONLY) ----------------

def _ensure_one_copy() -> tuple[bool, str]:
    """Load MODEL under its fixed identifier only if no copy is resident."""
    ids = loaded_instances()
    if ids is None:
        return False, "lms ps failed; refusing to load blind"
    if MODEL_IDENTIFIER in ids:
        return True, "already loaded, no second copy"
    r = subprocess.run([LMS, "load", MODEL, *LOAD_ARGS], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        return False, f"lms load rc={r.returncode}"
    return True, f"{MODEL_IDENTIFIER} loaded (128K ctx, parallel=1, fixed identifier)"


def execute_heal(heal: str) -> tuple[bool, str]:
    try:
        if heal == "restart_server":
            subprocess.run([LMS, "server", "stop"], capture_output=True, timeout=60)
            time.sleep(2)
            r = subprocess.run([LMS, "server", "start"], capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                return False, f"server start rc={r.returncode}"
            time.sleep(3)
            ok, detail = _ensure_one_copy()
            return ok and probe_server(), f"server restarted; {detail}"
        if heal == "load_model":
            ok, detail = _ensure_one_copy()
            if not ok:
                return False, detail
            return probe_server(), detail
        if heal == "unload_duplicates":
            ids = loaded_instances()
            if ids is None:
                return False, "lms ps failed; duplicates not touched"
            extras = [i for i in ids if i != MODEL_IDENTIFIER]
            for ident in extras:
                subprocess.run([LMS, "unload", ident], capture_output=True, timeout=120)
            left = loaded_instances() or []
            ok = not [i for i in left if i != MODEL_IDENTIFIER]
            return ok, f"unloaded {', '.join(extras) or 'none'}"
        if heal == "clear_lock":
            LOCK_FILE.unlink(missing_ok=True)
            return True, "stale lock cleared"
        return False, f"unknown heal {heal}"
    except Exception as exc:
        return False, str(exc)[:150]


def _log(msg: str) -> None:
    try:
        with HEAL_LOG.open("a") as fh:
            fh.write(f"[{datetime.now().isoformat(timespec='seconds')}] shadow-health: {msg}\n")
    except Exception:
        pass


def _load_history() -> dict:
    try:
        return json.loads(HISTORY.read_text())
    except Exception:
        return {}


def _recent_heal_days(history: dict, today: str) -> dict:
    from datetime import date, timedelta
    counts = {}
    try:
        t = date.fromisoformat(today)
        for d, heals in history.items():
            try:
                dd = date.fromisoformat(d)
            except ValueError:
                continue
            if dd != t and (t - dd).days <= 2:
                for h in heals:
                    counts[h] = counts.get(h, 0) + 1
    except Exception:
        pass
    return counts


def _escalate(msgs: list[str]) -> None:
    text = "Shadow-judge self-heal escalation on the local machine:\n" + "\n".join(f"- {m}" for m in msgs) + \
           "\nAuto-retry stopped; needs a human or the listener to investigate."
    try:
        subprocess.run(["python3", SEND, "--channel-id", ERRORS_CHANNEL, "--message", text],
                       capture_output=True, timeout=120)
    except Exception:
        pass


def run_health_pass() -> str:
    """Run checks, heal what is safely healable, return the digest health line."""
    today = datetime.now().strftime("%Y-%m-%d")
    state = gather_state()
    history = _load_history()
    plan = decide(state, _recent_heal_days(history, today))

    healed, failed = [], []
    for heal, why in plan["heals"]:
        ok, detail = execute_heal(heal)
        _log(f"heal {heal} ({why}): {'ok' if ok else 'FAILED'} - {detail}")
        (healed if ok else failed).append(f"{heal} ({why})")
        # Only record FAILED heals in history for flapping detection. load_model
        # legitimately fires once a day (this pass runs daily and the model is
        # not kept resident 24/7), so a heal that SUCCEEDED yesterday is not a
        # sign of trouble today; recording every attempt made the flapping
        # check misread that normal daily reload cycle as a repeating failure
        # and escalate to a human every day. A heal that FAILS and is still
        # needed on a later day is a genuine repeat failure and still escalates.
        if not ok:
            history.setdefault(today, [])
            if heal not in history[today]:
                history[today].append(heal)
    try:
        HISTORY.write_text(json.dumps(history, indent=1))
    except Exception:
        pass

    esc = list(plan["escalations"]) + [f"heal FAILED: {f}" for f in failed]
    if esc:
        _escalate(esc + plan["alerts"])
        _log(f"escalated: {esc}")

    if not plan["heals"] and not plan["alerts"] and not esc:
        return "Health: healthy (server, model, hook, ledger, disk, memory, 120B files all OK)."
    parts = []
    if healed:
        parts.append("healed: " + "; ".join(healed))
    if failed:
        parts.append("FAILED-heal: " + "; ".join(failed) + ", escalated to #errors")
    if plan["escalations"]:
        parts.append("flapping, escalated to #errors")
    if plan["alerts"]:
        parts.append("alerts: " + "; ".join(plan["alerts"]))
    return "Health: " + " | ".join(parts)


if __name__ == "__main__":
    print(run_health_pass())
