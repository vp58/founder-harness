#!/usr/bin/env python3
"""Validate and summarize the canonical content analytics access registry."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_REGISTRY = ROOT / "x_System" / "Assistant" / "content" / "_analytics_access.json"
VALID = {"available", "blocked", "degraded"}


def validate(data: dict) -> list[str]:
    errors: list[str] = []
    rows = data.get("systems") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return ["systems must be a non-empty array"]
    seen: set[tuple[str, str, str]] = set()
    for index, row in enumerate(rows):
        label = f"systems[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{label} must be an object")
            continue
        for key in ("system", "capability", "status", "scope"):
            if not str(row.get(key, "")).strip():
                errors.append(f"{label}.{key} is required")
        if row.get("status") not in VALID:
            errors.append(f"{label}.status is invalid: {row.get('status')!r}")
        if row.get("status") == "blocked" and not str(row.get("required_access", "")).strip():
            errors.append(f"{label}.required_access is required when blocked")
        if row.get("status") == "available" and not str(row.get("adapter", "")).strip():
            errors.append(f"{label}.adapter is required when available")
        identity = (str(row.get("system")), str(row.get("capability")), str(row.get("scope")))
        if identity in seen:
            errors.append(f"{label} duplicates {identity}")
        seen.add(identity)
    return errors


def report(data: dict) -> dict:
    errors = validate(data)
    rows = data.get("systems", []) if isinstance(data, dict) else []
    counts = Counter(row.get("status", "invalid") for row in rows if isinstance(row, dict))
    blocked = [
        {"system": row["system"], "capability": row["capability"], "scope": row["scope"], "required_access": row["required_access"]}
        for row in rows if isinstance(row, dict) and row.get("status") == "blocked"
    ]
    return {"valid": not errors, "counts": dict(sorted(counts.items())), "blocked": blocked, "errors": errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args()
    result = report(json.loads(args.registry.read_text()))
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
