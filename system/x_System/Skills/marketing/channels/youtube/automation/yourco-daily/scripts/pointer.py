#!/usr/bin/env python3
"""Read the production pointer. The orchestrator and any operator use this to learn
which module is currently production for each swappable stage.

Usage:
  python3 pointer.py                 # print the whole production.json
  python3 pointer.py video_generation   # print just that stage's production module + version
"""
import json
import sys
from pathlib import Path

CFG = Path(__file__).resolve().parent / "production.json"


def main() -> int:
    cfg = json.loads(CFG.read_text())
    if len(sys.argv) > 1:
        stage = sys.argv[1]
        st = cfg.get("stages", {}).get(stage)
        if not st:
            print(f"unknown stage {stage!r}. Valid: {', '.join(cfg.get('stages', {}))}")
            return 1
        print(json.dumps(st, indent=2))
        return 0
    print(json.dumps(cfg, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
