#!/usr/bin/env python3
"""Validate content queue structure before approval or publication."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
DEFAULT_QUEUE = ROOT / "x_System" / "Skills" / "personal" / "daily-content-written" / "_queue.json"
VALID_STATUSES = {"pending_review", "approved", "publishing", "published", "partial", "failed", "skipped"}
REQUIRED_FOR_APPROVAL = {"slot_id", "idea_id", "idea_title", "scheduled_at", "linkedin_working_doc", "tweet_working_doc", "al_post_file"}


def validate(data: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict) or not isinstance(data.get("queue"), list):
        return ["root.queue must be an array"]
    seen: set[str] = set()
    for index, slot in enumerate(data["queue"]):
        label = f"queue[{index}]"
        if not isinstance(slot, dict):
            errors.append(f"{label} must be an object")
            continue
        slot_id = str(slot.get("slot_id", "")).strip()
        if not slot_id:
            errors.append(f"{label}.slot_id is required")
        elif slot_id in seen:
            errors.append(f"{label}.slot_id is duplicated: {slot_id}")
        seen.add(slot_id)
        status = slot.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"{label}.status is invalid: {status!r}")
        if status in {"approved", "publishing", "published", "partial"}:
            for key in sorted(REQUIRED_FOR_APPROVAL):
                if not isinstance(slot.get(key), str) or not slot[key].strip():
                    errors.append(f"{label}.{key} is required for status {status}")
        scheduled = slot.get("scheduled_at")
        if scheduled:
            try:
                datetime.fromisoformat(str(scheduled).replace("Z", "+00:00"))
            except ValueError:
                errors.append(f"{label}.scheduled_at is not ISO 8601: {scheduled}")
        learning = slot.get("learning_applied")
        if learning is not None and not isinstance(learning, list):
            errors.append(f"{label}.learning_applied must be an array")
        elif status in {"pending_review", "approved", "publishing", "published", "partial"} and not learning:
            errors.append(f"{label}.learning_applied must record guidance IDs or none-insufficient-evidence")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    args = parser.parse_args()
    errors = validate(json.loads(args.queue.read_text()))
    print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
