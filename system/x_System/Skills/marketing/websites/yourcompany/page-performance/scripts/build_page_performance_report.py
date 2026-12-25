#!/usr/bin/env python3
"""Build a markdown report from page-performance JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from page_performance_lib import build_run_report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-json", required=True)
    parser.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = json.loads(Path(args.input_json).read_text())
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_run_report(payload["results"]))
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
