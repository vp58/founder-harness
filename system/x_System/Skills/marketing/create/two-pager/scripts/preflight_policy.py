#!/usr/bin/env python3
"""Preflight policy checks for two-pager publish runs."""

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


def parse_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Two-pager preflight policy checks")
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--publish-intent", default="true")
    parser.add_argument("--quality", default="high")
    parser.add_argument("--source-script", default="")
    parser.add_argument("--theme", default="")
    args = parser.parse_args()

    work_dir = Path(args.work_dir).resolve()
    if not work_dir.exists() or not work_dir.is_dir():
        print(f"PREFLIGHT_FAIL: work_dir does not exist: {work_dir}")
        return 1

    publish_intent = parse_bool(args.publish_intent)
    quality = str(args.quality).strip().lower()

    errors = []
    skill_root = Path(__file__).resolve().parents[1]

    if publish_intent and quality != "high":
        errors.append(
            f"publish-intent run requires quality=high, got quality='{quality}'"
        )

    if publish_intent and shutil.which("tesseract") is None:
        errors.append(
            "publish-intent run requires tesseract for OCR QA checks, but 'tesseract' was not found in PATH"
        )

    source_script = str(args.source_script).strip()
    if source_script:
        source_path = Path(source_script).resolve()
        if str(source_path).startswith("/tmp/"):
            errors.append(f"source script in /tmp is disallowed for publish runs: {source_path}")
        if not (is_within(source_path, skill_root) or is_within(source_path, work_dir)):
            errors.append(
                "source script must live under the two-pager skill folder or current work_dir, "
                f"got: {source_path}"
            )

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "work_dir": str(work_dir),
        "publish_intent": publish_intent,
        "quality": quality,
        "source_script": source_script,
        "theme": args.theme,
        "skill_root": str(skill_root),
        "status": "pass" if not errors else "fail",
        "errors": errors,
    }

    out = work_dir / "preflight-policy.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    if errors:
        print("PREFLIGHT_FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("PREFLIGHT_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
