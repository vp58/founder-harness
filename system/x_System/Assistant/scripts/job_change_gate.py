#!/usr/bin/env python3
"""job_change_gate.py: cheap no-model pre-run gate for expensive scheduled jobs.

Skip unnecessary model calls when task-helper inputs are unchanged to reduce
token usage. The LaunchAgent still fires every
hour, but run-cron.sh now asks this script first, and the model runs only when the
tasks changed since the last successful model run, or when the floor interval has
passed (default 2 hours). Everything else is a skip that costs no model tokens.

Usage (run-cron.sh calls it through job-gate.d/<job>):
  job_change_gate.py --job task-helper check     exit 0 = run, 10 = skip, other = error (caller fails open)
  job_change_gate.py --job task-helper record    after a verified successful model run
  job_change_gate.py --job task-helper status    print state and the current fingerprint
  job_change_gate.py --job task-helper simulate --hours 72   replay git history, report skip rate

"Changed" means a change a task's state actually depends on, not bookkeeping:
  - a task file added, removed or moved between Active and Someday
  - a state field changed: status, next action, owner, waiting on, due, priority,
    snooze, check-in, blocker, ball with, suspected done, choices
  - the Eastern date rolled over (snoozes wake and due dates arrive)
  - the job's own skill file changed
Ranking churn (priority_rank, ranked_at), verification stamps (verified_at,
last_touched), generated card fields and research-refresh body text are ignored:
other bots rewrite those nearly every hour, so counting them would never skip.
Body-only edits are still picked up by the floor run, at most 2 hours later.

The fingerprint is recorded AFTER the model run, so the job's own edits never
trigger the next run. A failed run records nothing, so the next hour retries.
State lives outside the vault so vault sync never touches it.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = Path(__file__).resolve().parents[3]
STATE_DIR = Path(os.environ.get("JOB_GATE_STATE_DIR", Path.home() / ".local/state/harness/gates"))
ET = ZoneInfo(_owner_settings.time_zone())
EXIT_RUN, EXIT_SKIP = 0, 10

PROFILES = {
    "task-helper": {
        "task_dirs": ["Efforts/Tasks/Active", "Efforts/Tasks/Someday"],
        "extra_files": ["x_System/Skills/automations/task-helper/SKILL.md"],
        "state_keys": [
            "task_id", "title", "tags", "task_status", "next_action", "waiting_on", "owner",
            "due", "priority", "snooze_until", "check_in", "blocker", "ball_with",
            "suspected_done", "suspected_done_dismissed", "reply_required", "choices",
            "delegated_to", "project",
        ],
        # 2-hour floor with 5 minutes of slack: LaunchAgent fires at :00 and a
        # previous run's start can land a few seconds after the hour.
        "floor_minutes": 115,
    },
}

KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):")


def state_fields(text: str, keys: set[str]) -> str:
    """Return the allowlisted frontmatter lines (with their continuation lines)."""
    if not text.startswith("---"):
        return ""
    lines = text.split("\n")
    out, keep = [], False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = KEY_RE.match(line)
        if m:
            keep = m.group(1) in keys
        if keep:
            out.append(line.rstrip())
    return "\n".join(out)


def fingerprint(files: dict[str, str], extras: dict[str, str], keys: set[str], today: str) -> str:
    h = hashlib.sha256()
    h.update(f"date={today}\n".encode())
    for path in sorted(files):
        h.update(f"F {path}\n{state_fields(files[path], keys)}\n".encode())
    for path in sorted(extras):
        h.update(f"X {path}\n{hashlib.sha256(extras[path].encode()).hexdigest()}\n".encode())
    return h.hexdigest()


def read_live(profile: dict) -> tuple[dict[str, str], dict[str, str]]:
    files = {}
    for d in profile["task_dirs"]:
        for p in sorted((VAULT / d).glob("*.md")):
            try:
                files[str(p.relative_to(VAULT))] = p.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:  # unreadable task file: fail the check, caller runs the model
                raise SystemExit(f"gate: cannot read {p}: {exc}") from exc
    extras = {}
    for e in profile["extra_files"]:
        p = VAULT / e
        extras[e] = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    return files, extras


def live_fp(profile: dict, now: datetime) -> str:
    files, extras = read_live(profile)
    return fingerprint(files, extras, set(profile["state_keys"]), now.astimezone(ET).date().isoformat())


def state_path(job: str) -> Path:
    return STATE_DIR / f"{job}.json"


def load_state(job: str) -> dict:
    try:
        return json.loads(state_path(job).read_text())
    except FileNotFoundError:
        return {}


def save_state(job: str, st: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = state_path(job).with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, sort_keys=True))
    tmp.replace(state_path(job))


def cmd_check(job: str, profile: dict) -> int:
    now = datetime.now(ET)
    st = load_state(job)
    fp = live_fp(profile, now)
    last = st.get("last_model_run_at")
    age_min = None
    if last:
        age_min = (now - datetime.fromisoformat(last)).total_seconds() / 60
    if os.environ.get("JOB_GATE_BYPASS") == "1":
        decision, reason = "run", "bypass requested"
    elif not st.get("fingerprint"):
        decision, reason = "run", "no recorded model run yet"
    elif fp != st["fingerprint"]:
        decision, reason = "run", "tasks changed since the last model run"
    elif age_min is None or age_min >= profile["floor_minutes"]:
        decision, reason = "run", f"floor reached ({age_min:.0f} min since the last model run)" if age_min is not None else "floor reached"
    else:
        decision, reason = "skip", f"no task changes, last model run {age_min:.0f} min ago"
    st["last_check_at"] = now.isoformat(timespec="seconds")
    st["last_decision"] = decision
    st["last_reason"] = reason
    counts = st.setdefault("counts", {})
    counts[decision] = counts.get(decision, 0) + 1
    if decision == "run":
        st["pending_run_at"] = now.isoformat(timespec="seconds")
    save_state(job, st)
    print(f"gate {decision}: {reason}")
    return EXIT_RUN if decision == "run" else EXIT_SKIP


def cmd_record(job: str, profile: dict) -> int:
    now = datetime.now(ET)
    st = load_state(job)
    st["fingerprint"] = live_fp(profile, now)
    st["last_model_run_at"] = st.pop("pending_run_at", None) or now.isoformat(timespec="seconds")
    st["last_record_at"] = now.isoformat(timespec="seconds")
    save_state(job, st)
    print(f"gate recorded fingerprint after model run started {st['last_model_run_at']}")
    return 0


def cmd_status(job: str, profile: dict) -> int:
    st = load_state(job)
    st["current_fingerprint"] = live_fp(profile, datetime.now(ET))
    st["changed_since_record"] = st.get("fingerprint") != st["current_fingerprint"]
    print(json.dumps(st, indent=2, sort_keys=True))
    return 0


# ---------- history replay ----------

def git(*args: str, inp: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(VAULT), *args], input=inp, capture_output=True, check=True).stdout


def tree_at(when: datetime, profile: dict) -> tuple[dict[str, str], dict[str, str]]:
    rev = git("rev-list", "-1", "--first-parent", f"--before={when.isoformat()}", "HEAD").decode().strip()
    paths = profile["task_dirs"] + profile["extra_files"]
    listing = git("ls-tree", "-r", rev, "--", *paths).decode().splitlines()
    entries = []
    for row in listing:
        meta, path = row.split("\t", 1)
        if path.endswith(".md"):
            entries.append((path, meta.split()[2]))
    blob_in = "".join(f"{sha}\n" for _, sha in entries).encode()
    raw = git("cat-file", "--batch", inp=blob_in)
    files, extras, pos = {}, {}, 0
    for path, _ in entries:
        nl = raw.index(b"\n", pos)
        size = int(raw[pos:nl].split()[2])
        body = raw[nl + 1: nl + 1 + size].decode("utf-8", errors="replace")
        pos = nl + 1 + size + 1
        if path in profile["extra_files"]:
            extras[path] = body
        elif path.rsplit("/", 1)[0] in profile["task_dirs"]:
            files[path] = body
    return files, extras


def cmd_simulate(job: str, profile: dict, hours: int, run_minutes: int) -> int:
    keys = set(profile["state_keys"])
    end = datetime.now(ET).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    start = end - timedelta(hours=hours - 1)
    recorded, last_run, runs, skips, why = None, None, 0, 0, {}
    t = start
    while t <= end:
        files, extras = tree_at(t, profile)
        fp = fingerprint(files, extras, keys, t.date().isoformat())
        age = None if last_run is None else (t - last_run).total_seconds() / 60
        if recorded is None:
            reason = "first"
        elif fp != recorded:
            reason = "changed"
        elif age >= profile["floor_minutes"]:
            reason = "floor"
        else:
            reason = "skip"
        why[reason] = why.get(reason, 0) + 1
        if reason == "skip":
            skips += 1
        else:
            runs += 1
            last_run = t
            after = t + timedelta(minutes=run_minutes)
            f2, e2 = tree_at(after, profile) if after < datetime.now(ET) else (files, extras)
            recorded = fingerprint(f2, e2, keys, after.date().isoformat())
        t += timedelta(hours=1)
    total = runs + skips
    print(json.dumps({"hours": total, "model_runs": runs, "skips": skips,
                      "skip_rate": round(skips / total, 3) if total else 0, "by_reason": why}, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("action", choices=["check", "record", "status", "simulate"])
    ap.add_argument("--hours", type=int, default=72)
    ap.add_argument("--run-minutes", type=int, default=20)
    a = ap.parse_args()
    profile = PROFILES.get(a.job)
    if not profile:
        print(f"gate: no profile for job {a.job}", file=sys.stderr)
        return 2
    if a.action == "check":
        return cmd_check(a.job, profile)
    if a.action == "record":
        return cmd_record(a.job, profile)
    if a.action == "status":
        return cmd_status(a.job, profile)
    return cmd_simulate(a.job, profile, a.hours, a.run_minutes)


if __name__ == "__main__":
    sys.exit(main())
