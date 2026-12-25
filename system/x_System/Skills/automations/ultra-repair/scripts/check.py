"""Read-only proof gate. Capture validates fresh evidence; replay checks the same bytes."""
import hashlib
import importlib.util
import json
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace


def _proof_root():
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/Application Support/Harness/ultra-proof"


HERE = Path(__file__).resolve()
MOVES = HERE.parents[1] / "state/moves.jsonl"
CHECKS = HERE.parents[4] / "Scripts/ultra_trial_checks.py"
ROOT = _proof_root()
PROOFS = {"flow": ("video_decoded", "visually_checked"), "colab": ("gpu_calculation", "session_closed")}


def proof(lane, artifact, captured=None):
    path = Path(artifact)
    if (not path.is_absolute() or path.parent != ROOT or path.resolve(strict=True) != path
            or not path.is_file() or not path.stat().st_size):
        raise ValueError("Expected original private evidence")
    now = time.time()
    if captured is None:
        captured = now
    if type(captured) not in (int, float) or not 0 < captured <= now:
        raise ValueError("Invalid capture time")
    # Isolate the historical clock: never weaken freshness for new calls.
    spec = importlib.util.spec_from_file_location("trial", CHECKS)
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    if lane == "flow":
        trial.check_flow(path)
    elif lane == "colab" and path.suffix == ".json" and path.stat().st_size <= 65536:
        data = json.loads(path.read_text())
        if not isinstance(data, dict) or data.get("finished_at", 0) < captured - 300:
            raise ValueError("Missing or stale run")
        trial.time = SimpleNamespace(time=lambda: captured)
        trial.check_colab(**data)
    else:
        raise ValueError("Wrong proof type")
    return dict(captured_at=captured, sha256=digest.hexdigest())


def valid(row):
    lane = row["lane"]
    flags = ("account_match", "included_only", "end_to_end", "reusable") + PROOFS[lane]
    if not all(row.get(k) is True for k in flags):
        return False
    try:
        if row["captured_at"] is None:
            return False
        return proof(lane, row["artifact"], row["captured_at"])["sha256"] == row["sha256"]
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError,
            RuntimeError, ImportError, subprocess.SubprocessError):
        return False


def outstanding(rows):
    latest = {}
    for row in rows:
        lane = row.get("lane")
        if lane in PROOFS and row.get("status") in ("verified", "corrected", "failed", "revoked"):
            latest[lane] = row
    return sorted(k for k in PROOFS if latest.get(k, {}).get("status") != "verified"
                  or not valid(latest[k]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["capture"]:
        if len(sys.argv) != 4:
            sys.exit("capture flow|colab ABSOLUTE_PATH")
        print(json.dumps(proof(*sys.argv[2:])))
    else:
        pending = outstanding(json.loads(line) for line in MOVES.read_text().splitlines() if line.strip())
        print("Outstanding:", ", ".join(pending) or "none")
        if sys.argv[1:] == ["check"] and not pending:
            sys.exit(10)
