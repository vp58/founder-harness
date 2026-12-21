"""Hash-verified, read-only step checkpoints for long-running agent pipelines.

Implements Level 6 artifact freezing with zero third-party dependencies:
- A step can transition to ``frozen`` only after its verifier succeeds and all
  declared output artifacts exist and are non-empty.
- Frozen artifacts are SHA-256 hashed and locked read-only (0o444) so downstream
  steps cannot silently mutate passing upstream work.
- On retry, ``should_skip`` checks the step's input hash, artifact presence, and
  recomputed SHA-256 digests before skipping.
- Input changes or tampered artifacts thaw only the affected step (and optional
  downstream cascade), leaving untouched upstream steps frozen.
- Hard retry caps record dead ends and raise ``RetryCapExceeded`` with a concise
  escalation report instead of looping indefinitely.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

DEFAULT_MAX_ATTEMPTS = 3


class StepFreezeError(RuntimeError):
    """Raised when verification or artifact validation fails before freezing a step."""


class RetryCapExceeded(RuntimeError):
    """Raised when a step reaches its hard retry ceiling."""

    def __init__(self, message: str, report: dict[str, Any]) -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True)
class StepRecord:
    step: str
    status: str
    input_sha256: str | None = None
    artifact_sha256: dict[str, str] = field(default_factory=dict)
    readonly_locked: bool = False
    attempt_count: int = 0
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    dead_ends: tuple[str, ...] = ()
    last_error: str = ""
    note: str = ""


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def normalize_step_id(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 64 or not re.fullmatch(r"[a-z0-9][a-z0-9._:-]*", cleaned):
        raise ValueError(f"invalid step id: {value!r}")
    return cleaned


def hash_path(target: str | Path) -> str:
    """Return a deterministic SHA-256 hex digest for a non-empty file or directory."""
    p = Path(target)
    if not p.exists():
        raise FileNotFoundError(f"artifact missing: {p}")
    digest = hashlib.sha256()
    if p.is_file():
        if p.stat().st_size == 0:
            raise ValueError(f"artifact is empty: {p}")
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    if p.is_dir():
        files = sorted(f for f in p.rglob("*") if f.is_file())
        if not files:
            raise ValueError(f"artifact directory is empty: {p}")
        for f in files:
            digest.update(f.relative_to(p).as_posix().encode("utf-8") + b"\0")
            with f.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    digest.update(chunk)
            digest.update(b"\0")
        return digest.hexdigest()
    raise ValueError(f"unsupported artifact path: {p}")


def hash_inputs(inputs: Any) -> str | None:
    """Return a canonical SHA-256 hex digest for step inputs, or None if omitted."""
    if inputs is None:
        return None
    if isinstance(inputs, bytes):
        payload = inputs
    elif isinstance(inputs, str):
        payload = inputs.encode("utf-8")
    else:
        payload = json.dumps(inputs, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def lock_readonly(target: str | Path) -> None:
    """Lock artifact file(s) read-only (0o444)."""
    p = Path(target)
    if not p.exists():
        return
    if p.is_file():
        os.chmod(p, 0o444)
    elif p.is_dir():
        for f in p.rglob("*"):
            if f.is_file():
                os.chmod(f, 0o444)


def unlock_writable(target: str | Path) -> None:
    """Restore owner write permission (0o600+) on thawed artifact file(s)."""
    p = Path(target)
    if not p.exists():
        return
    if p.is_file():
        os.chmod(p, stat.S_IMODE(p.stat().st_mode) | 0o600)
    elif p.is_dir():
        for f in p.rglob("*"):
            if f.is_file():
                os.chmod(f, stat.S_IMODE(f.stat().st_mode) | 0o600)


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".checkpoint.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, sort_keys=True, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


class CheckpointRun:
    """Per-run checkpoint ledger supporting verified artifact freezing and selective retries."""

    def __init__(
        self,
        run_id: str,
        state_dir: Path | str,
        *,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        lock_readonly_on_freeze: bool = True,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}", run_id):
            raise ValueError(f"invalid run_id: {run_id!r}")
        self.run_id = run_id
        self.state_dir = Path(state_dir)
        self.path = self.state_dir / f"{run_id}.json"
        self.max_attempts = int(max_attempts)
        self.lock_readonly_on_freeze = bool(lock_readonly_on_freeze)

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"run_id": self.run_id, "created_at": _utc_now(), "steps": {}}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data: dict[str, Any]) -> None:
        data["updated_at"] = _utc_now()
        _atomic_write_json(self.path, data)

    def get_step(self, step: str) -> StepRecord | None:
        sid = normalize_step_id(step)
        entry = (self._load().get("steps") or {}).get(sid)
        if not entry:
            return None
        return StepRecord(
            step=sid,
            status=str(entry.get("status", "unknown")),
            input_sha256=entry.get("input_sha256"),
            artifact_sha256=dict(entry.get("artifact_sha256") or {}),
            readonly_locked=bool(entry.get("readonly_locked")),
            attempt_count=int(entry.get("attempt_count") or 0),
            max_attempts=int(entry.get("max_attempts") or self.max_attempts),
            dead_ends=tuple(entry.get("dead_ends") or ()),
            last_error=str(entry.get("last_error") or ""),
            note=str(entry.get("note") or ""),
        )

    def should_skip(self, step: str, *, inputs: Any = None) -> tuple[bool, str]:
        """Return (True, reason) only if the step is frozen and all hashes still verify."""
        sid = normalize_step_id(step)
        rec = self.get_step(sid)
        if rec is None:
            return False, "not_recorded"
        if rec.status != "frozen":
            return False, f"status_{rec.status}"
        cur_in = hash_inputs(inputs)
        if cur_in is not None and rec.input_sha256 != cur_in:
            return False, "input_changed"
        for raw_path, expected in rec.artifact_sha256.items():
            p = Path(raw_path)
            if not p.exists():
                return False, f"artifact_missing:{p.name}"
            try:
                actual = hash_path(p)
            except (OSError, ValueError):
                return False, f"artifact_unreadable:{p.name}"
            if actual != expected:
                return False, f"artifact_tampered:{p.name}"
        return True, "frozen_valid"

    def record_failure(self, step: str, error: str, *, max_attempts: int | None = None) -> dict[str, Any]:
        sid = normalize_step_id(step)
        cap = int(max_attempts or self.max_attempts)
        data = self._load()
        entry = data.setdefault("steps", {}).get(sid, {})
        attempts = int(entry.get("attempt_count") or 0) + 1
        dead_ends = list(entry.get("dead_ends") or [])
        cleaned = str(error).strip()[:300]
        if cleaned and cleaned not in dead_ends:
            dead_ends.append(cleaned)
        dead_ends = dead_ends[-10:]
        status = "exhausted" if attempts >= cap else "failed"
        entry.update(
            status=status,
            attempt_count=attempts,
            max_attempts=cap,
            last_error=cleaned,
            dead_ends=dead_ends,
            updated_at=_utc_now(),
        )
        data["steps"][sid] = entry
        self._save(data)
        return entry

    def escalation_report(self, step: str) -> dict[str, Any]:
        sid = normalize_step_id(step)
        rec = self.get_step(sid)
        attempts = rec.attempt_count if rec else 0
        cap = rec.max_attempts if rec else self.max_attempts
        return {
            "run_id": self.run_id,
            "step": sid,
            "status": rec.status if rec else "unknown",
            "attempts": attempts,
            "max_attempts": cap,
            "last_error": rec.last_error if rec else "",
            "dead_ends": list(rec.dead_ends) if rec else [],
            "decision_needed": f"Step {sid} reached retry cap ({attempts}/{cap}). Review dead_ends before rerunning.",
        }

    def thaw(self, step: str, *, cascade_steps: Iterable[str] | None = None) -> list[str]:
        """Unlock frozen artifacts and mark the step (and optional downstream steps) thawed."""
        sid = normalize_step_id(step)
        targets = [sid]
        if cascade_steps is not None:
            order = [normalize_step_id(s) for s in cascade_steps]
            if sid in order:
                targets = order[order.index(sid):]
        data = self._load()
        steps = data.get("steps") or {}
        thawed: list[str] = []
        stamp = _utc_now()
        for t in targets:
            entry = steps.get(t)
            if not entry:
                continue
            for p in list((entry.get("artifact_sha256") or {}).keys()):
                unlock_writable(p)
            entry["status"] = "thawed"
            entry["readonly_locked"] = False
            entry["thawed_at"] = stamp
            entry["updated_at"] = stamp
            steps[t] = entry
            thawed.append(t)
        if thawed:
            self._save(data)
        return thawed

    def freeze(
        self,
        step: str,
        *,
        artifacts: Iterable[str | Path] | None = None,
        verifier: Callable[[], bool] | str | None = None,
        inputs: Any = None,
        note: str = "",
        max_attempts: int | None = None,
        lock_readonly_override: bool | None = None,
    ) -> StepRecord:
        """Verify step outputs, hash artifacts, lock them read-only, and persist frozen state."""
        sid = normalize_step_id(step)
        cap = int(max_attempts or self.max_attempts)

        if callable(verifier):
            ok = False
            err = "verifier returned False"
            try:
                ok = bool(verifier())
            except Exception as exc:
                err = f"verifier raised {type(exc).__name__}: {exc}"
            if not ok:
                entry = self.record_failure(sid, err, max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(err, self.escalation_report(sid))
                raise StepFreezeError(err)
        elif isinstance(verifier, str) and verifier.strip():
            res = subprocess.run(verifier.strip(), shell=True, capture_output=True, text=True)
            if res.returncode != 0:
                err = (res.stderr or res.stdout or f"verifier exited {res.returncode}").strip()[:300]
                entry = self.record_failure(sid, err, max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(err, self.escalation_report(sid))
                raise StepFreezeError(err)

        art_hashes: dict[str, str] = {}
        for raw in (artifacts or []):
            resolved = str(Path(raw).resolve())
            try:
                art_hashes[resolved] = hash_path(resolved)
            except (FileNotFoundError, ValueError, OSError) as exc:
                entry = self.record_failure(sid, str(exc), max_attempts=cap)
                if entry["status"] == "exhausted":
                    raise RetryCapExceeded(str(exc), self.escalation_report(sid)) from exc
                raise StepFreezeError(str(exc)) from exc

        do_lock = self.lock_readonly_on_freeze if lock_readonly_override is None else bool(lock_readonly_override)
        if do_lock:
            for p in art_hashes:
                lock_readonly(p)

        data = self._load()
        stamp = _utc_now()
        entry = data.setdefault("steps", {}).get(sid, {})
        entry.update(
            status="frozen",
            input_sha256=hash_inputs(inputs),
            artifact_sha256=art_hashes,
            readonly_locked=bool(do_lock and art_hashes),
            frozen_at=stamp,
            updated_at=stamp,
            note=note[:300],
        )
        data["steps"][sid] = entry
        self._save(data)
        return self.get_step(sid)  # type: ignore[return-value]

    def run_step(
        self,
        step: str,
        fn: Callable[[], Any],
        *,
        artifacts: Iterable[str | Path] | None = None,
        verifier: Callable[[], bool] | str | None = None,
        inputs: Any = None,
        note: str = "",
        max_attempts: int | None = None,
        cascade_steps: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        """Run a step only if not validly frozen; freeze verified artifacts on pass."""
        sid = normalize_step_id(step)
        cap = int(max_attempts or self.max_attempts)
        skip, reason = self.should_skip(sid, inputs=inputs)
        if skip:
            return {"step": sid, "skipped": True, "reason": reason}

        rec = self.get_step(sid)
        if rec and (rec.status == "exhausted" or rec.attempt_count >= cap):
            report = self.escalation_report(sid)
            raise RetryCapExceeded(report["decision_needed"], report)

        if reason.startswith(("input_changed", "artifact_tampered", "artifact_missing", "artifact_unreadable")):
            self.thaw(sid, cascade_steps=cascade_steps)

        try:
            result = fn()
        except Exception as exc:
            entry = self.record_failure(sid, f"{type(exc).__name__}: {exc}", max_attempts=cap)
            if entry["status"] == "exhausted":
                raise RetryCapExceeded(str(exc), self.escalation_report(sid)) from exc
            raise

        frozen = self.freeze(
            sid,
            artifacts=artifacts,
            verifier=verifier,
            inputs=inputs,
            note=note,
            max_attempts=cap,
        )
        return {"step": sid, "skipped": False, "status": frozen.status, "result": result}


def run_checkpoint_demo() -> int:
    """Offline walkthrough demonstrating Level 6 freeze-on-retry with zero credentials."""
    with tempfile.TemporaryDirectory(prefix="fh-checkpoint-demo-") as td:
        root = Path(td)
        cp = CheckpointRun("demo-pipeline", root / "state")
        runs = {"research": 0, "draft": 0, "qa": 0}
        qa_pass = {"ok": False}

        def pipeline() -> None:
            r_file = root / "research.json"
            cp.run_step(
                "research",
                lambda: (runs.__setitem__("research", runs["research"] + 1), r_file.write_text('{"sources":3}')),
                artifacts=[r_file],
                inputs={"topic": "agent-autonomy"},
            )
            d_file = root / "draft.md"
            cp.run_step(
                "draft",
                lambda: (runs.__setitem__("draft", runs["draft"] + 1), d_file.write_text("# Clean draft\n")),
                artifacts=[d_file],
                inputs={"topic": "agent-autonomy"},
            )
            q_file = root / "qa.json"
            cp.run_step(
                "qa",
                lambda: (runs.__setitem__("qa", runs["qa"] + 1), q_file.write_text('{"passed":true}')),
                artifacts=[q_file],
                verifier=lambda: qa_pass["ok"],
                inputs={"topic": "agent-autonomy"},
            )

        try:
            pipeline()
        except StepFreezeError:
            pass
        qa_pass["ok"] = True
        pipeline()
        print(
            f"Checkpoint freeze demo PASS: research={runs['research']} run, "
            f"draft={runs['draft']} run, qa={runs['qa']} runs (passed upstream steps skipped)."
        )
    return 0
