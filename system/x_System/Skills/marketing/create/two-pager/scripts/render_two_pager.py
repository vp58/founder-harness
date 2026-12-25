#!/usr/bin/env python3
"""Canonical two-pager runner wrapper.

This wrapper enforces publish preflight policy before running any render command.
"""

import argparse
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd):
    proc = subprocess.run(cmd, text=True)
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Canonical two-pager runner")
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--publish-intent", default="true")
    parser.add_argument("--quality", default="high")
    parser.add_argument("--source-script", default="")
    parser.add_argument("--theme", default="")
    parser.add_argument(
        "--generator-cmd",
        nargs=argparse.REMAINDER,
        help="Generator command to run after '--generator-cmd'",
    )
    args = parser.parse_args()

    work_dir = Path(args.work_dir).resolve()
    if not work_dir.exists():
        print(f"RUNNER_FAIL: work_dir missing: {work_dir}")
        return 1

    scripts_dir = Path(__file__).resolve().parent
    preflight = scripts_dir / "preflight_policy.py"

    preflight_cmd = [
        sys.executable,
        str(preflight),
        "--work-dir",
        str(work_dir),
        "--publish-intent",
        str(args.publish_intent),
        "--quality",
        str(args.quality),
        "--source-script",
        str(args.source_script),
        "--theme",
        str(args.theme),
    ]
    rc = run_cmd(preflight_cmd)
    if rc != 0:
        return rc

    if not args.generator_cmd:
        print("RUNNER_PASS: preflight policy passed (no generator command provided)")
        return 0

    generator = args.generator_cmd
    if generator and generator[0] == "--":
        generator = generator[1:]
    if not generator:
        print("RUNNER_FAIL: --generator-cmd provided but empty")
        return 1

    print("RUNNER_INFO: executing generator command")
    rc = run_cmd(generator)
    if rc != 0:
        print(f"RUNNER_FAIL: generator exited with code {rc}")
        return rc

    print("RUNNER_PASS: generator completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
