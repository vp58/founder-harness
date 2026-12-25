#!/usr/bin/env python3
"""Host-local, hash-verified step checkpoints and artifact freezing for long-running jobs."""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parent
VAULT = SCRIPTS.parents[2]
REGISTRY = SCRIPTS / "checkpoint-jobs.json"
STATE = Path.home() / ".local/state/harness/checkpoints"
MAX_AGE = dt.timedelta(days=3)
DONE_STATUSES = ("done", "frozen")
DEFAULT_MAX_ATTEMPTS = 3


class StepFreezeError(RuntimeError):
    """Raised when a step fails verification or artifact checks before freeze."""


class RetryCapExceeded(RuntimeError):
    """Raised when a step hits its hard retry ceiling."""

    def __init__(self, message: str, report: dict[str, Any]):
        super().__init__(message)
        self.report = report


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def occurrence(value=None, job=None) -> str:
    value = value or os.environ.get("JOB_OCCURRENCE_DATE") or dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date().isoformat()
    window = (registry().get(job) or {}).get("occurrence") if job else None
    if window == "week-friday":
        # Weekly jobs anchored to a Friday: a Saturday or Sunday retry shares the Friday run's checkpoint.
        try:
            day = dt.date.fromisoformat(value)
        except ValueError:
            return value
        return (day - dt.timedelta(days=(day.weekday() - 4) % 7)).isoformat()
    return value


def safe_job(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", value):
        raise ValueError("invalid job")
    return value


def safe_occurrence(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,79}", value):
        raise ValueError("invalid occurrence")
    return value


def step_id(value: str) -> str:
    value = value.strip().lower()
    if not value or len(value) > 40 or not re.fullmatch(r"[a-z0-9][a-z0-9._:-]*", value):
        raise ValueError("invalid step id")
    return value


def registry() -> dict[str, Any]:
    try:
        data = json.loads(REGISTRY.read_text())
    except FileNotFoundError:
        return {}
    return data if isinstance(data, dict) else {}


def config(job: str, prompt_file=None):
    cfg = registry().get(job)
    if cfg is not None:
        source = VAULT / cfg["step_source"]
        return cfg, hashlib.sha256(source.read_bytes()).hexdigest()
    if os.environ.get("JOB_CHECKPOINTS") == "1":
        if prompt_file:
            return {}, hashlib.sha256(Path(prompt_file).read_bytes()).hexdigest()
        return {}, hashlib.sha256(b"").hexdigest()
    return None, None


def paths(job: str, occ: str, state_dir: Path | None = None):
    base = state_dir or STATE
    folder = base / safe_job(job)
    return folder, folder / (safe_occurrence(occ) + ".json"), folder / ".lock"


class Lock:
    def __init__(self, job: str, occ: str, state_dir: Path | None = None):
        self.folder, self.path, self.lock_path = paths(job, occ, state_dir=state_dir)
        self.fd = None

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *args):
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        os.close(self.fd)


def parse_time(value) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def read(path: Path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else None
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def atomic_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".checkpoint.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(value, handle, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def is_shared(target: str | Path) -> bool:
    """Files other agents write to at any moment: daily logs, MEMORY.md, task notes and
    append-only .jsonl ledgers. A step may name one as its output, but it is never locked
    and a later change to it is not tampering. Locking a shared
    daily log prevents other agents from recording their entries."""
    p = Path(target)
    if p.suffix == ".jsonl":
        return True
    try:
        rel = p.resolve().relative_to(VAULT).as_posix()
    except ValueError:
        return False
    return rel == "x_System/Assistant/MEMORY.md" or rel.startswith(("x_System/Assistant/daily/", "Efforts/Tasks/"))


def release_artifacts(record: dict[str, Any] | None) -> None:
    """Give write access back on everything a retired checkpoint had locked."""
    for entry in ((record or {}).get("steps") or {}).values():
        if isinstance(entry, dict) and entry.get("readonly_locked"):
            for p in entry.get("artifact_paths") or []:
                try:
                    unlock_writable(p)
                except OSError as exc:
                    print(f"could not unlock {p}: {exc}", file=sys.stderr)


def archive(path: Path, suffix: str) -> None:
    if path.exists():
        # The lock protects outputs between steps of one run. Once the record is retired the
        # files are ordinary notes again, and people and other jobs must be able to edit them.
        release_artifacts(read(path))
        target = Path(str(path) + suffix)
        if target.exists():
            target = Path(str(target) + "." + now().strftime("%Y%m%d%H%M%S%f"))
        os.replace(path, target)


def prune(state_dir: Path | None = None) -> None:
    base = state_dir or STATE
    if not base.exists():
        return
    cutoff = now() - MAX_AGE
    for path in base.glob("*/*.json"):
        record = read(path)
        stamp = parse_time((record or {}).get("updated_at"))
        if stamp < cutoff:
            archive(path, ".stale")


def hash_path(target: str | Path) -> str:
    """Compute a deterministic SHA-256 digest for a non-empty file or directory."""
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"artifact missing: {p}")
    h = hashlib.sha256()
    if p.is_file():
        size = p.stat().st_size
        if size == 0:
            raise ValueError(f"artifact is empty: {p}")
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    if p.is_dir():
        files = sorted(f for f in p.rglob("*") if f.is_file())
        if not files:
            raise ValueError(f"artifact directory is empty: {p}")
        for f in files:
            rel = f.relative_to(p).as_posix().encode("utf-8")
            h.update(rel + b"\0")
            with f.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    h.update(chunk)
            h.update(b"\0")
        return h.hexdigest()
    raise ValueError(f"unsupported artifact type: {p}")


def hash_inputs(inputs: Any) -> str | None:
    """Canonical SHA-256 digest of structured inputs, raw text, or None."""
    if inputs is None:
        return None
    if isinstance(inputs, bytes):
        raw = inputs
    elif isinstance(inputs, str):
        raw = inputs.encode("utf-8")
    else:
        raw = json.dumps(inputs, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def resolve_input_hash(input_hash=None, input_text=None, input_file=None) -> str | None:
    if input_hash:
        return str(input_hash).strip().lower()
    if input_file:
        return hash_path(input_file)
    if input_text is not None:
        return hash_inputs(input_text)
    return None


def lock_readonly(target: str | Path) -> None:
    """Set artifact files read-only (0o444) so downstream steps cannot mutate frozen outputs."""
    p = Path(target)
    if not p.exists() or is_shared(p):
        return
    if p.is_file():
        os.chmod(p, 0o444)
    elif p.is_dir():
        for f in p.rglob("*"):
            if f.is_file():
                os.chmod(f, 0o444)


def unlock_writable(target: str | Path) -> None:
    """Restore owner write permission (0o644) on thawed artifact files."""
    p = Path(target)
    if not p.exists():
        return
    if p.is_file():
        mode = p.stat().st_mode
        os.chmod(p, stat.S_IMODE(mode) | 0o600)
    elif p.is_dir():
        for f in p.rglob("*"):
            if f.is_file():
                mode = f.stat().st_mode
                os.chmod(f, stat.S_IMODE(mode) | 0o600)


def valid_record(job: str, occ: str, fingerprint: str | None, archive_stale: bool = False,
                 state_dir: Path | None = None, per_step_invalidation: bool | None = None):
    _, path, _ = paths(job, occ, state_dir=state_dir)
    record = read(path)
    if not record:
        return None
    cfg = registry().get(job) or {}
    if per_step_invalidation is None:
        per_step_invalidation = bool(cfg.get("per_step_invalidation"))
    window = cfg.get("resume_window_hours")
    max_age = dt.timedelta(hours=float(window)) if window else MAX_AGE
    stale = parse_time(record.get("updated_at")) < now() - min(max_age, MAX_AGE)
    changed = (not per_step_invalidation) and (fingerprint is not None) and (record.get("fingerprint") != fingerprint)
    if stale or changed:
        if archive_stale:
            with Lock(job, occ, state_dir=state_dir):
                current = read(path)
                cur_stale = bool(current) and parse_time(current.get("updated_at")) < now() - min(max_age, MAX_AGE)
                cur_changed = bool(current) and (not per_step_invalidation) and (fingerprint is not None) and (current.get("fingerprint") != fingerprint)
                if cur_stale or cur_changed:
                    archive(path, ".stale")
        return None
    return record


def verify_step_skip(record: dict[str, Any] | None, step: str, input_sha256: str | None = None) -> tuple[bool, str]:
    """Check whether a recorded step is genuinely frozen and safe to skip."""
    if not record:
        return False, "no_record"
    entry = (record.get("steps") or {}).get(step)
    if not entry:
        return False, "not_recorded"
    status = entry.get("status")
    if status not in DONE_STATUSES:
        return False, f"status_{status or 'unknown'}"
    stored_input = entry.get("input_sha256")
    if input_sha256 is not None and stored_input is not None and stored_input != input_sha256:
        return False, "input_changed"
    if input_sha256 is not None and stored_input is None and status == "frozen":
        return False, "input_changed"
    art_hashes = entry.get("artifact_sha256") or {}
    if status == "frozen" and art_hashes:
        for raw_path, expected in art_hashes.items():
            p = Path(raw_path)
            if is_shared(p) and p.exists():
                continue
            if not p.exists():
                return False, f"artifact_missing:{raw_path}"
            try:
                actual = hash_path(p)
            except (OSError, ValueError):
                return False, f"artifact_unreadable:{raw_path}"
            if actual != expected:
                return False, f"artifact_tampered:{raw_path}"
    return True, "frozen_valid" if status == "frozen" else "done_valid"


def _record_failure_locked(record: dict[str, Any], step: str, error: str, max_attempts: int, stamp: str) -> dict[str, Any]:
    entry = record.setdefault("steps", {}).get(step, {})
    attempts = int(entry.get("attempt_count") or 0) + 1
    dead_ends = list(entry.get("dead_ends") or [])
    err_clean = str(error).strip()[:300]
    if err_clean and err_clean not in dead_ends:
        dead_ends.append(err_clean)
    dead_ends = dead_ends[-10:]
    status = "exhausted" if attempts >= max_attempts else "failed"
    entry.update(
        status=status,
        attempt_count=attempts,
        max_attempts=max_attempts,
        last_error=err_clean,
        dead_ends=dead_ends,
        attempt_id=os.environ.get("JOB_ATTEMPT_ID"),
        updated_at=stamp,
    )
    entry.setdefault("started_at", stamp)
    record["steps"][step] = entry
    record["updated_at"] = stamp
    return entry


def build_escalation_report(job: str, occ: str, step: str, entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "job": job,
        "occurrence": occ,
        "step": step,
        "status": entry.get("status", "exhausted"),
        "attempts": int(entry.get("attempt_count") or 0),
        "max_attempts": int(entry.get("max_attempts") or DEFAULT_MAX_ATTEMPTS),
        "last_error": entry.get("last_error", ""),
        "dead_ends": list(entry.get("dead_ends") or []),
        "decision_needed": f"Step {step} hit retry cap ({entry.get('attempt_count', 0)}/{entry.get('max_attempts', DEFAULT_MAX_ATTEMPTS)}). Inspect dead_ends, fix root cause, or thaw/reset step.",
    }


def _load_or_init(locked: Lock, job: str, occ: str, fingerprint: str, stamp: str, per_step_invalidation: bool) -> dict[str, Any]:
    record = read(locked.path)
    if record and (not per_step_invalidation) and record.get("fingerprint") != fingerprint:
        archive(locked.path, ".stale")
        record = None
    if not record:
        record = {"job": job, "occurrence": occ, "fingerprint": fingerprint, "created_at": stamp, "steps": {}}
    return record


def update(job: str, step: str, status: str, args) -> int:
    status = "started" if status == "start" else status
    cfg, fingerprint = config(job, getattr(args, "prompt_file", None))
    if fingerprint is None:
        return 2
    per_step = bool((cfg or {}).get("per_step_invalidation"))
    occ = occurrence(args.occurrence, job)
    stamp = now().isoformat()
    with Lock(job, occ) as locked:
        prune()
        record = _load_or_init(locked, job, occ, fingerprint, stamp, per_step)
        entry = record.setdefault("steps", {}).get(step, {})
        entry.update(status=status, attempt_id=os.environ.get("JOB_ATTEMPT_ID"), updated_at=stamp)
        if status == "started":
            entry["started_at"] = stamp
        else:
            entry.setdefault("started_at", stamp)
            entry["done_at"] = stamp
        if getattr(args, "note", None):
            entry["note"] = args.note[:300]
        if getattr(args, "artifact", None):
            entry["artifact"] = args.artifact
        record["steps"][step] = entry
        record["updated_at"] = stamp
        atomic_write(locked.path, record)
    return 0


def freeze_step_cli(job: str, step: str, args) -> int:
    cfg, fingerprint = config(job, getattr(args, "prompt_file", None))
    if fingerprint is None:
        return 2
    per_step = bool((cfg or {}).get("per_step_invalidation"))
    occ = occurrence(args.occurrence, job)
    max_attempts = int(getattr(args, "max_attempts", None) or (cfg or {}).get("max_attempts") or DEFAULT_MAX_ATTEMPTS)
    in_hash = resolve_input_hash(
        getattr(args, "input_hash", None),
        getattr(args, "input", None),
        getattr(args, "input_file", None),
    )
    verify_cmd = getattr(args, "verify", None)
    verifier_exit = 0
    if verify_cmd:
        res = subprocess.run(verify_cmd, shell=True, capture_output=True, text=True)
        verifier_exit = res.returncode
        if verifier_exit != 0:
            err = (res.stderr or res.stdout or f"verifier exited {verifier_exit}").strip()[:300]
            stamp = now().isoformat()
            with Lock(job, occ) as locked:
                prune()
                record = _load_or_init(locked, job, occ, fingerprint, stamp, per_step)
                entry = _record_failure_locked(record, step, f"verifier failed ({verifier_exit}): {err}", max_attempts, stamp)
                atomic_write(locked.path, record)
            print(f"freeze refused for {step}: verifier exited {verifier_exit}: {err}", file=sys.stderr)
            if entry["status"] == "exhausted":
                print(json.dumps(build_escalation_report(job, occ, step, entry)), file=sys.stderr)
            return verifier_exit

    raw_artifacts = list(getattr(args, "artifact", None) or [])
    art_hashes: dict[str, str] = {}
    art_paths: list[str] = []
    for raw in raw_artifacts:
        p = str(Path(raw).resolve())
        try:
            art_hashes[p] = hash_path(p)
            art_paths.append(p)
        except (FileNotFoundError, ValueError, OSError) as exc:
            stamp = now().isoformat()
            with Lock(job, occ) as locked:
                prune()
                record = _load_or_init(locked, job, occ, fingerprint, stamp, per_step)
                _record_failure_locked(record, step, str(exc), max_attempts, stamp)
                atomic_write(locked.path, record)
            print(f"freeze refused for {step}: {exc}", file=sys.stderr)
            return 1

    do_lock = not bool(getattr(args, "no_lock_readonly", False))
    if do_lock:
        for p in art_paths:
            lock_readonly(p)

    stamp = now().isoformat()
    with Lock(job, occ) as locked:
        prune()
        record = _load_or_init(locked, job, occ, fingerprint, stamp, per_step)
        entry = record.setdefault("steps", {}).get(step, {})
        entry.update(
            status="frozen",
            attempt_id=os.environ.get("JOB_ATTEMPT_ID"),
            updated_at=stamp,
            frozen_at=stamp,
            done_at=stamp,
            verifier_cmd=verify_cmd,
            verifier_exit=verifier_exit,
            readonly_locked=bool(do_lock and art_paths),
        )
        entry.setdefault("started_at", stamp)
        if in_hash is not None:
            entry["input_sha256"] = in_hash
        if art_paths:
            entry["artifact_paths"] = art_paths
            entry["artifact_sha256"] = art_hashes
            entry["artifact"] = art_paths[0]
        if getattr(args, "note", None):
            entry["note"] = args.note[:300]
        record["steps"][step] = entry
        record["updated_at"] = stamp
        atomic_write(locked.path, record)
    return 0


def thaw_steps(job: str, step: str, occ: str, cascade: bool = False, state_dir: Path | None = None,
               cascade_steps: Iterable[str] | None = None) -> list[str]:
    targets = [step]
    if cascade:
        if cascade_steps is not None:
            order = [step_id(s) for s in cascade_steps]
        else:
            order = source_steps(job)
        if step in order:
            idx = order.index(step)
            targets = order[idx:]
    thawed: list[str] = []
    stamp = now().isoformat()
    with Lock(job, occ, state_dir=state_dir) as locked:
        record = read(locked.path)
        if not record:
            return []
        steps = record.get("steps") or {}
        for sid in targets:
            entry = steps.get(sid)
            if not entry:
                continue
            for p in list(entry.get("artifact_paths") or []) + ([entry["artifact"]] if entry.get("artifact") else []):
                unlock_writable(p)
            entry["status"] = "thawed"
            entry["readonly_locked"] = False
            entry["thawed_at"] = stamp
            entry["updated_at"] = stamp
            steps[sid] = entry
            thawed.append(sid)
        if thawed:
            record["updated_at"] = stamp
            atomic_write(locked.path, record)
    return thawed


def sort_key(value: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"([0-9]+)", value)]


def declared_steps(job: str):
    """Explicit [id, name] pairs from the registry, in workflow order."""
    out = []
    for item in (registry().get(job) or {}).get("steps") or []:
        sid, _, name = str(item).partition(":")
        out.append((step_id(sid), name.strip()))
    return out


def source_steps(job: str) -> list[str]:
    """Step ids in workflow order: the registry's steps list, else '## Step N:' headings of the step source."""
    cfg = registry().get(job) or {}
    if cfg.get("steps"):
        return [sid for sid, _ in declared_steps(job)]
    try:
        text = (VAULT / cfg["step_source"]).read_text(errors="replace")
    except (KeyError, OSError):
        return []
    out = []
    for m in re.finditer(r"^#{2,4} Step ([0-9]+[0-9a-z.]*)\b", text, re.M | re.I):
        sid = step_id(m.group(1).rstrip("."))
        if sid not in out:
            out.append(sid)
    return out


def prompt_text(job: str, occ: str, fingerprint: str) -> str:
    script = str(Path(__file__).resolve())
    lines = [
        "", "CHECKPOINT PROTOCOL", "For every numbered workflow step, run:",
        f'python3 "{script}" start "{job}" "<STEP>" --occurrence "{occ}"',
        "Run start before each numbered step. Immediately after that step fully finishes, freeze verified outputs (preferred) or mark done:",
        f'python3 "{script}" freeze "{job}" "<STEP>" --occurrence "{occ}" --artifact "<path>" --verify "<check cmd>" --note "<short result>"',
        f'python3 "{script}" done "{job}" "<STEP>" --occurrence "{occ}" --note "<short result>" --artifact "<path if any>"',
        "The --note, --artifact, and --verify options are optional. Frozen artifacts are SHA-256 hashed and locked read-only. Never put secrets in checkpoint notes or artifact paths.",
        "Use the step's own id as <STEP> (for example 1, 4.5, 5b, or draft_body).",
    ]
    cfg = registry().get(job) or {}
    declared = declared_steps(job)
    if declared:
        lines.append("Step ids for this job, in order: " + "; ".join(f"{sid} = {name}" if name else sid for sid, name in declared) + ".")
    lines += [
        "A step is done or frozen only when its work fully succeeded. If the run stops, errors or is cut short inside a step, leave that step started and never mark it done or frozen. Never mark done a step that failed or was skipped.",
    ]
    record = valid_record(job, occ, fingerprint, archive_stale=True)
    rerun = [step_id(str(x)) for x in cfg.get("rerun") or []]
    effects = {step_id(str(k)): v for k, v in (cfg.get("effects") or {}).items()}
    if record:
        steps = record.get("steps", {})
        done = []
        tampered = []
        for s, e in steps.items():
            if e.get("status") in DONE_STATUSES and s not in rerun:
                ok, reason = verify_step_skip(record, s)
                if ok:
                    done.append(s)
                else:
                    tampered.append((s, reason))
        done = sorted(done, key=sort_key)
        started = sorted((s for s, e in steps.items() if e.get("status") == "started"), key=sort_key)
        failed = sorted((s for s, e in steps.items() if e.get("status") in ("failed", "exhausted")), key=sort_key)
        if done or started or failed or tampered:
            lines += ["", "RESUME", "Completed steps:"]
            for step in done:
                entry = steps[step]
                extra = ""
                if entry.get("status") == "frozen":
                    extra += " [frozen, verified, read-only]" if entry.get("readonly_locked") else " [frozen, verified]"
                if entry.get("note"):
                    extra += " | note: " + entry["note"]
                if entry.get("artifact"):
                    extra += " | artifact: " + entry["artifact"]
                lines.append(f"- {step}{extra}")
            lines.append("Do NOT redo these; read their artifacts or outputs if a later step needs them.")
            if rerun:
                lines.append("Always rerun these steps even after a partial run, because they sync or re-read live state: " + ", ".join(rerun) + ".")
            for s, reason in tampered:
                lines.append(f"- Step {s} was thawed/invalidated ({reason}): re-run it cleanly.")
            for step in started:
                lines.append(f"- Step {step} may have partly run: before redoing, check its end asset (file, Discord thread, Slack, Gmail Sent label) and only redo what is missing; never send or post twice.")
            for step in failed:
                entry = steps[step]
                ends = "; ".join(entry.get("dead_ends") or [])
                lines.append(f"- Step {step} previously failed ({entry.get('attempt_count', 1)}/{entry.get('max_attempts', DEFAULT_MAX_ATTEMPTS)} attempts): dead ends tried: {ends or entry.get('last_error', 'unknown')}.")
            order = source_steps(job)
            pending = [x for x in order if x not in done and x not in rerun]
            first = [x for x in (started + failed + [s for s, _ in tampered]) if x not in rerun]
            next_step = ("Step " + first[0]) if first else (("Step " + pending[0]) if pending else "the first workflow step not listed as done")
            if rerun:
                next_step += " (after rerunning " + ", ".join("Step " + x for x in rerun) + ")"
            lines.append(f"First not-done step to start at: {next_step}.")
            lines.append("Notes describe what an earlier attempt did. Do not repeat its outcome (such as stopping); continue the workflow from that step through to the end.")
            lines.append("Final delivery steps are never skipped unless marked done or frozen.")
            guards = [(s, effects[s]) for s in sorted(effects, key=sort_key) if s not in done]
            if guards:
                lines.append("Outside-effect steps not marked done. An earlier attempt may have done them without saving a checkpoint, so before running each one, check its end asset and skip what already exists:")
                lines += [f"- Step {s}: {check}" for s, check in guards]
    return "\n".join(lines) + "\n"


class CheckpointRun:
    """Reusable Python API for hash-verified, read-only step checkpoints in long pipelines."""

    def __init__(
        self,
        job: str,
        occurrence: str | None = None,
        state_dir: Path | str | None = None,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        lock_readonly: bool = True,
        per_step_invalidation: bool = True,
        fingerprint: str = "python-api",
    ):
        self.job = safe_job(job)
        self.occ = safe_occurrence(occurrence or dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date().isoformat())
        self.state_dir = Path(state_dir) if state_dir is not None else STATE
        self.max_attempts = int(max_attempts)
        self.lock_readonly = bool(lock_readonly)
        self.per_step_invalidation = bool(per_step_invalidation)
        self.fingerprint = fingerprint

    @property
    def path(self) -> Path:
        _, p, _ = paths(self.job, self.occ, state_dir=self.state_dir)
        return p

    def load(self) -> dict[str, Any] | None:
        return valid_record(
            self.job,
            self.occ,
            self.fingerprint,
            archive_stale=False,
            state_dir=self.state_dir,
            per_step_invalidation=self.per_step_invalidation,
        )

    def should_skip(self, step: str, inputs: Any = None) -> tuple[bool, str]:
        sid = step_id(step)
        rec = self.load()
        return verify_step_skip(rec, sid, hash_inputs(inputs))

    def thaw(self, step: str, cascade_steps: Iterable[str] | None = None) -> list[str]:
        sid = step_id(step)
        return thaw_steps(
            self.job,
            sid,
            self.occ,
            cascade=cascade_steps is not None,
            state_dir=self.state_dir,
            cascade_steps=cascade_steps,
        )

    def record_failure(self, step: str, error: str, max_attempts: int | None = None) -> dict[str, Any]:
        sid = step_id(step)
        cap = int(max_attempts or self.max_attempts)
        stamp = now().isoformat()
        with Lock(self.job, self.occ, state_dir=self.state_dir) as locked:
            record = _load_or_init(locked, self.job, self.occ, self.fingerprint, stamp, self.per_step_invalidation)
            entry = _record_failure_locked(record, sid, error, cap, stamp)
            atomic_write(locked.path, record)
            return entry

    def escalation_report(self, step: str) -> dict[str, Any]:
        sid = step_id(step)
        rec = self.load() or {}
        entry = (rec.get("steps") or {}).get(sid) or {}
        return build_escalation_report(self.job, self.occ, sid, entry)

    def freeze(
        self,
        step: str,
        artifacts: Iterable[str | Path] | None = None,
        verifier: Callable[[], bool] | str | None = None,
        inputs: Any = None,
        note: str | None = None,
        lock_readonly_override: bool | None = None,
        max_attempts: int | None = None,
    ) -> dict[str, Any]:
        sid = step_id(step)
        cap = int(max_attempts or self.max_attempts)
        verify_label = None
        if callable(verifier):
            verify_label = getattr(verifier, "__name__", "callable_verifier")
            ok = False
            err_msg = "verifier returned False"
            try:
                ok = bool(verifier())
            except Exception as exc:
                err_msg = f"verifier raised {type(exc).__name__}: {exc}"
            if not ok:
                entry = self.record_failure(sid, err_msg, max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(err_msg, build_escalation_report(self.job, self.occ, sid, entry))
                raise StepFreezeError(err_msg)
        elif isinstance(verifier, str) and verifier.strip():
            verify_label = verifier.strip()
            res = subprocess.run(verify_label, shell=True, capture_output=True, text=True)
            if res.returncode != 0:
                err_msg = (res.stderr or res.stdout or f"verifier exited {res.returncode}").strip()[:300]
                entry = self.record_failure(sid, f"verifier failed ({res.returncode}): {err_msg}", max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(err_msg, build_escalation_report(self.job, self.occ, sid, entry))
                raise StepFreezeError(err_msg)

        art_hashes: dict[str, str] = {}
        art_paths: list[str] = []
        for raw in (artifacts or []):
            p = str(Path(raw).resolve())
            try:
                art_hashes[p] = hash_path(p)
                art_paths.append(p)
            except (FileNotFoundError, ValueError, OSError) as exc:
                entry = self.record_failure(sid, str(exc), max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(str(exc), build_escalation_report(self.job, self.occ, sid, entry))
                raise StepFreezeError(str(exc)) from exc

        do_lock = self.lock_readonly if lock_readonly_override is None else bool(lock_readonly_override)
        if do_lock:
            for p in art_paths:
                lock_readonly(p)

        in_hash = hash_inputs(inputs)
        stamp = now().isoformat()
        with Lock(self.job, self.occ, state_dir=self.state_dir) as locked:
            record = _load_or_init(locked, self.job, self.occ, self.fingerprint, stamp, self.per_step_invalidation)
            entry = record.setdefault("steps", {}).get(sid, {})
            entry.update(
                status="frozen",
                attempt_id=os.environ.get("JOB_ATTEMPT_ID"),
                updated_at=stamp,
                frozen_at=stamp,
                done_at=stamp,
                verifier_cmd=verify_label,
                verifier_exit=0,
                readonly_locked=bool(do_lock and art_paths),
            )
            entry.setdefault("started_at", stamp)
            if in_hash is not None:
                entry["input_sha256"] = in_hash
            if art_paths:
                entry["artifact_paths"] = art_paths
                entry["artifact_sha256"] = art_hashes
                entry["artifact"] = art_paths[0]
            if note:
                entry["note"] = note[:300]
            record["steps"][sid] = entry
            record["updated_at"] = stamp
            atomic_write(locked.path, record)
            return entry

    def run_step(
        self,
        step: str,
        fn: Callable[[], Any],
        artifacts: Iterable[str | Path] | None = None,
        verifier: Callable[[], bool] | str | None = None,
        inputs: Any = None,
        note: str | None = None,
        max_attempts: int | None = None,
        cascade_steps: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        sid = step_id(step)
        cap = int(max_attempts or self.max_attempts)
        skip, reason = self.should_skip(sid, inputs=inputs)
        if skip:
            return {"step": sid, "skipped": True, "reason": reason}

        rec = self.load() or {}
        existing = (rec.get("steps") or {}).get(sid) or {}
        if existing.get("status") == "exhausted" or int(existing.get("attempt_count") or 0) >= cap:
            report = build_escalation_report(self.job, self.occ, sid, existing)
            raise RetryCapExceeded(report["decision_needed"], report)

        if reason in ("input_changed", "artifact_tampered", "artifact_missing", "artifact_unreadable"):
            self.thaw(sid, cascade_steps=cascade_steps)

        stamp = now().isoformat()
        with Lock(self.job, self.occ, state_dir=self.state_dir) as locked:
            record = _load_or_init(locked, self.job, self.occ, self.fingerprint, stamp, self.per_step_invalidation)
            entry = record.setdefault("steps", {}).get(sid, {})
            entry.update(status="started", updated_at=stamp)
            entry.setdefault("started_at", stamp)
            record["steps"][sid] = entry
            record["updated_at"] = stamp
            atomic_write(locked.path, record)

        try:
            result = fn()
        except Exception as exc:
            entry = self.record_failure(sid, f"{type(exc).__name__}: {exc}", max_attempts=cap)
            if entry["status"] == "exhausted":
                raise RetryCapExceeded(str(exc), build_escalation_report(self.job, self.occ, sid, entry)) from exc
            raise

        entry = self.freeze(
            sid,
            artifacts=artifacts,
            verifier=verifier,
            inputs=inputs,
            note=note,
            max_attempts=cap,
        )
        return {"step": sid, "skipped": False, "status": entry["status"], "result": result, "entry": entry}

    def clear(self) -> None:
        with Lock(self.job, self.occ, state_dir=self.state_dir) as locked:
            archive(locked.path, ".cleared")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    enabled = sub.add_parser("enabled"); enabled.add_argument("job"); enabled.add_argument("--prompt-file")
    for name in ("start", "done"):
        p = sub.add_parser(name); p.add_argument("job"); p.add_argument("step"); p.add_argument("--occurrence"); p.add_argument("--prompt-file")
        if name == "done": p.add_argument("--note"); p.add_argument("--artifact")
    frz = sub.add_parser("freeze")
    frz.add_argument("job"); frz.add_argument("step"); frz.add_argument("--occurrence"); frz.add_argument("--prompt-file")
    frz.add_argument("--verify"); frz.add_argument("--artifact", action="append", default=[])
    frz.add_argument("--input"); frz.add_argument("--input-file"); frz.add_argument("--input-hash")
    frz.add_argument("--note"); frz.add_argument("--max-attempts", type=int)
    frz.add_argument("--no-lock-readonly", action="store_true")

    skip_p = sub.add_parser("should-skip")
    skip_p.add_argument("job"); skip_p.add_argument("step"); skip_p.add_argument("--occurrence"); skip_p.add_argument("--prompt-file")
    skip_p.add_argument("--input"); skip_p.add_argument("--input-file"); skip_p.add_argument("--input-hash")
    skip_p.add_argument("--auto-thaw", action="store_true"); skip_p.add_argument("--cascade", action="store_true")
    skip_p.add_argument("--json", action="store_true")

    thaw_p = sub.add_parser("thaw")
    thaw_p.add_argument("job"); thaw_p.add_argument("step"); thaw_p.add_argument("--occurrence"); thaw_p.add_argument("--prompt-file")
    thaw_p.add_argument("--cascade", action="store_true")

    fail_p = sub.add_parser("record-failure")
    fail_p.add_argument("job"); fail_p.add_argument("step"); fail_p.add_argument("--error", required=True)
    fail_p.add_argument("--max-attempts", type=int); fail_p.add_argument("--occurrence"); fail_p.add_argument("--prompt-file")

    prompt = sub.add_parser("prompt"); prompt.add_argument("job"); prompt.add_argument("--occurrence"); prompt.add_argument("--prompt-file")
    status = sub.add_parser("status"); status.add_argument("job"); status.add_argument("--occurrence"); status.add_argument("--json", action="store_true"); status.add_argument("--prompt-file")
    clear = sub.add_parser("clear"); clear.add_argument("job"); clear.add_argument("--occurrence"); clear.add_argument("--prompt-file")
    summary = sub.add_parser("summary"); summary.add_argument("job"); summary.add_argument("--occurrence"); summary.add_argument("--prompt-file")

    runstep = sub.add_parser("run-step")
    runstep.add_argument("job"); runstep.add_argument("step"); runstep.add_argument("--occurrence"); runstep.add_argument("--prompt-file")
    runstep.add_argument("--verify"); runstep.add_argument("--artifact", action="append", default=[])
    runstep.add_argument("--input"); runstep.add_argument("--input-file"); runstep.add_argument("--input-hash")
    runstep.add_argument("--note"); runstep.add_argument("--max-attempts", type=int)
    runstep.add_argument("--freeze", action="store_true"); runstep.add_argument("--no-lock-readonly", action="store_true")
    runstep.add_argument("--cascade", action="store_true")

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    extra_cmd: list[str] = []
    if raw_argv and raw_argv[0] == "run-step" and "--" in raw_argv:
        sep = raw_argv.index("--")
        extra_cmd = raw_argv[sep + 1:]
        raw_argv = raw_argv[:sep]
    args = parser.parse_args(raw_argv)
    if args.command == "run-step":
        args.command_args = extra_cmd
    safe_job(args.job)
    cfg, fingerprint = config(args.job, getattr(args, "prompt_file", None))
    if args.command == "enabled":
        return 0 if cfg is not None else 1
    if cfg is None:
        return 2
    occ = occurrence(getattr(args, "occurrence", None), args.job); safe_occurrence(occ)
    per_step = bool((cfg or {}).get("per_step_invalidation"))

    if args.command in ("start", "done"):
        return update(args.job, step_id(args.step), args.command, args)
    if args.command == "freeze":
        return freeze_step_cli(args.job, step_id(args.step), args)
    if args.command == "thaw":
        thawed = thaw_steps(args.job, step_id(args.step), occ, cascade=args.cascade)
        print(json.dumps({"thawed": thawed}))
        return 0
    if args.command == "record-failure":
        sid = step_id(args.step)
        max_att = int(args.max_attempts or (cfg or {}).get("max_attempts") or DEFAULT_MAX_ATTEMPTS)
        stamp = now().isoformat()
        with Lock(args.job, occ) as locked:
            prune()
            record = _load_or_init(locked, args.job, occ, fingerprint, stamp, per_step)
            entry = _record_failure_locked(record, sid, args.error, max_att, stamp)
            atomic_write(locked.path, record)
        if entry["status"] == "exhausted":
            print(json.dumps(build_escalation_report(args.job, occ, sid, entry)))
            return 2
        print(json.dumps({"step": sid, "status": entry["status"], "attempts": entry["attempt_count"]}))
        return 0
    if args.command == "prompt":
        sys.stdout.write(prompt_text(args.job, occ, fingerprint)); return 0

    record = valid_record(args.job, occ, fingerprint, archive_stale=args.command in ("status", "summary", "run-step", "should-skip"))
    if args.command == "should-skip":
        sid = step_id(args.step)
        in_hash = resolve_input_hash(args.input_hash, args.input, args.input_file)
        ok, reason = verify_step_skip(record, sid, in_hash)
        if (not ok) and args.auto_thaw and reason.startswith(("input_changed", "artifact_tampered", "artifact_missing")):
            thaw_steps(args.job, sid, occ, cascade=args.cascade)
        if args.json:
            print(json.dumps({"step": sid, "skip": ok, "reason": reason}))
        else:
            print(f"{'skip' if ok else 'run'}: {reason}")
        return 0 if ok else 1
    if args.command == "status":
        if args.json: print(json.dumps(record or {}, sort_keys=True))
        elif record:
            for step, entry in sorted(record.get("steps", {}).items(), key=lambda x: sort_key(x[0])): print(f"{step}: {entry.get('status')}")
        else: print("no checkpoint")
        return 0
    if args.command == "summary":
        done = sorted((s for s, e in (record or {}).get("steps", {}).items() if e.get("status") in DONE_STATUSES), key=sort_key)
        frozen = [s for s in done if (record or {}).get("steps", {}).get(s, {}).get("status") == "frozen"]
        if done:
            extra = f" ({len(frozen)} frozen)" if frozen else ""
            print(f"{len(done)} steps saved ({', '.join(done)}){extra}; the next run resumes after them")
        else:
            print("no steps saved")
        return 0
    if args.command == "clear":
        with Lock(args.job, occ) as locked: archive(locked.path, ".cleared")
        return 0
    if args.command == "run-step":
        step = step_id(args.step)
        freeze_mode = bool(args.freeze or args.verify or args.artifact or args.input or args.input_file or args.input_hash or args.max_attempts)
        in_hash = resolve_input_hash(args.input_hash, args.input, args.input_file)
        skip, reason = verify_step_skip(record, step, in_hash)
        if skip:
            return 0
        if freeze_mode:
            max_att = int(args.max_attempts or (cfg or {}).get("max_attempts") or DEFAULT_MAX_ATTEMPTS)
            existing = ((record or {}).get("steps") or {}).get(step) or {}
            if existing.get("status") == "exhausted" or int(existing.get("attempt_count") or 0) >= max_att:
                print(json.dumps(build_escalation_report(args.job, occ, step, existing)), file=sys.stderr)
                return 2
            if reason.startswith(("input_changed", "artifact_tampered", "artifact_missing")):
                thaw_steps(args.job, step, occ, cascade=args.cascade)
        command = args.command_args
        if command and command[0] == "--": command = command[1:]
        if not command: return 64
        update(args.job, step, "started", args)
        result = subprocess.run(command)
        if result.returncode == 0:
            if freeze_mode:
                return freeze_step_cli(args.job, step, args)
            update(args.job, step, "done", args)
            return 0
        if freeze_mode:
            max_att = int(args.max_attempts or (cfg or {}).get("max_attempts") or DEFAULT_MAX_ATTEMPTS)
            stamp = now().isoformat()
            with Lock(args.job, occ) as locked:
                rec = _load_or_init(locked, args.job, occ, fingerprint, stamp, per_step)
                entry = _record_failure_locked(rec, step, f"command exited {result.returncode}", max_att, stamp)
                atomic_write(locked.path, rec)
            if entry["status"] == "exhausted":
                print(json.dumps(build_escalation_report(args.job, occ, step, entry)), file=sys.stderr)
                return 2
        return result.returncode
    return 64


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"job_checkpoint: {exc}", file=sys.stderr)
        raise SystemExit(2)
