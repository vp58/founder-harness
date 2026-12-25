#!/usr/bin/env python3
"""Detached, auditable wrapper for one safe Codex Voice worker invocation."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--message-id", required=True)
    p.add_argument("--prompt", required=True)
    p.add_argument("--completion", required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--vault-root", required=True)
    args = p.parse_args(argv)

    completion = Path(args.completion)
    log = Path(args.log)
    completion.parent.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    claude = shutil.which("claude")
    started = time.time()
    if not claude:
        result = {"message_id": args.message_id, "started_at": started, "finished_at": time.time(), "returncode": 127, "diagnostic": "claude CLI not found on PATH"}
        completion.write_text(json.dumps(result, indent=2) + "\n")
        return 127

    try:
        with log.open("w") as output:
            proc = subprocess.run(
                ['python3', '__HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py', 'claude', 'worker_runner', "-p", Path(args.prompt).read_text()],
                cwd=args.vault_root,
                stdout=output,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=1800,
                check=False,
            )
        returncode = proc.returncode
    except subprocess.TimeoutExpired:
        returncode = 124
    result = {
        "message_id": args.message_id,
        "started_at": started,
        "finished_at": time.time(),
        "returncode": returncode,
        "diagnostic": "worker completed" if returncode == 0 else f"worker exited {returncode}",
        "log": str(log),
    }
    completion.write_text(json.dumps(result, indent=2) + "\n")
    return returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
