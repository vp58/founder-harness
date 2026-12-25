#!/usr/bin/env python3
"""Validate outbound consistency gate output before send.

A failed check always blocks. --allow-override is still accepted, so older callers
do not break, but it does nothing: fix the draft and run the check again.
"""

import argparse
import json
import sys
from pathlib import Path


def load_gate(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"Gate file not found: {path}")
    return json.loads(p.read_text())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate-json", required=True)
    parser.add_argument("--allow-override", action="store_true", help="ignored: a failed check always blocks")
    args = parser.parse_args()

    gate = load_gate(args.gate_json)
    status = str(gate.get("contradiction", "")).upper()

    if status == "PASS":
        print("GATE_PASS")
        return


    print("GATE_FAIL_BLOCKED")
    sys.exit(2)


if __name__ == "__main__":
    main()
