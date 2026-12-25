#!/usr/bin/env python3
"""
QA Gate Validator for Two-Pager Generation.

Enforces the mandatory QA review pipeline. The Drive upload script calls this
with --action validate and refuses to proceed if the gate fails.

Usage:
    python3 qa_gate.py --work-dir /tmp/two-pager-gen/slug-20260306-091530 --action init
    python3 qa_gate.py --work-dir /tmp/two-pager-gen/slug-20260306-091530 --action update --field status --value pass
    python3 qa_gate.py --work-dir /tmp/two-pager-gen/slug-20260306-091530 --action validate
    python3 qa_gate.py --work-dir /tmp/two-pager-gen/slug-20260306-091530 --action transition --state qa_reviewed

Exit codes:
    0 = gate passed / action succeeded
    1 = gate failed (with reason printed to stdout)
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

GATE_FILE = "qa-gate.json"

# Valid states and allowed transitions (forward only, except rerenders go back to generated)
STATES = [
    "generated", "assembled", "text_reviewed", "qa_reviewed", "uploaded", "complete"
]

# Each state can only transition to the next state in sequence (or back to generated for rerender)
ALLOWED_TRANSITIONS = {
    "generated": ["assembled"],
    "assembled": ["text_reviewed"],
    "text_reviewed": ["qa_reviewed"],
    "qa_reviewed": ["uploaded", "generated"],  # back to generated for rerender
    "uploaded": ["complete"],
    "complete": [],
}

REQUIRED_QA_CATEGORIES = [
    "structure_layout",
    "proof_integrity",
    "brand_assets",
    "copy_guardrails",
    "visual_details",
    "delivery_artifact",
    "working_note",
]

MAX_RERENDER_ATTEMPTS = 5
MIN_OCR_WORDS = 40
MIN_OCR_CONFIDENCE = 45.0


def blank_gate(page_count=2):
    """Create a blank qa-gate.json with all required fields."""
    pages = {}
    for i in range(1, page_count + 1):
        key = f"page-{i:02d}"
        pages[key] = {
            "visual_inspection": False,
            "text_review": "pending",
            "qa_pass": None,
        }

    inspection_evidence = {}
    ocr_checks = {}
    logo_checks = {}
    for page_key in pages:
        inspection_evidence[page_key] = {
            "image_path": "",
            "reviewed_at": "",
            "observations": "",
        }
        ocr_checks[page_key] = {
            "status": "pending",
            "words": 0,
            "avg_confidence": 0.0,
            "engine": "",
        }
        logo_checks[page_key] = {
            "status": "pending",
            "anchor": "top-right",
            "x": None,
            "y": None,
            "w": None,
            "h": None,
            "image_w": None,
            "image_h": None,
            "padding_top": None,
            "padding_right": None,
        }

    return {
        "current_state": "generated",
        "state_history": ["generated"],
        "status": "pending",
        "pages": pages,
        "inspection_evidence": inspection_evidence,
        "ocr_checks": ocr_checks,
        "logo_checks": logo_checks,
        "rerender_tracker": {},
        "qa_checklist": {cat: "pending" for cat in REQUIRED_QA_CATEGORIES},
        "agent_attestation": "",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def load_gate(work_dir):
    gate_path = Path(work_dir) / GATE_FILE
    if not gate_path.exists():
        print(f"GATE_FAIL: {GATE_FILE} does not exist in {work_dir}")
        return None
    with open(gate_path) as f:
        return json.load(f)


def save_gate(work_dir, gate):
    gate["timestamp"] = datetime.now(timezone.utc).isoformat()
    gate_path = Path(work_dir) / GATE_FILE
    with open(gate_path, "w") as f:
        json.dump(gate, f, indent=2)


def action_init(work_dir, page_count=2):
    gate_path = Path(work_dir) / GATE_FILE
    if gate_path.exists():
        print(
            f"GATE_FAIL: {GATE_FILE} already exists in {work_dir}. "
            "Fresh-run policy requires a new run directory for new two-pager projects."
        )
        return 1

    gate = blank_gate(page_count)
    save_gate(work_dir, gate)
    print(f"GATE_INIT: Created {GATE_FILE} with {page_count} pages in {work_dir}")
    return 0


def action_transition(work_dir, new_state):
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    current = gate["current_state"]
    allowed = ALLOWED_TRANSITIONS.get(current, [])

    if new_state not in allowed:
        print(f"GATE_FAIL: Cannot transition from '{current}' to '{new_state}'. Allowed: {allowed}")
        return 1

    gate["current_state"] = new_state
    gate["state_history"].append(new_state)
    save_gate(work_dir, gate)
    print(f"GATE_TRANSITION: {current} -> {new_state}")
    return 0


def action_update(work_dir, field, value):
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    # Support dotted field paths like "pages.page-01.visual_inspection"
    parts = field.split(".")
    obj = gate
    for part in parts[:-1]:
        if part not in obj:
            obj[part] = {}
        obj = obj[part]

    # Parse value types
    if value.lower() == "true":
        value = True
    elif value.lower() == "false":
        value = False
    elif value.lower() == "null":
        value = None

    obj[parts[-1]] = value
    save_gate(work_dir, gate)
    print(f"GATE_UPDATE: {field} = {value}")
    return 0


def action_add_attempt(work_dir, page_key, defects, changes, result):
    """Add a rerender attempt entry for a page."""
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    if page_key not in gate["rerender_tracker"]:
        gate["rerender_tracker"][page_key] = {"attempts": [], "final_status": "pending"}

    tracker = gate["rerender_tracker"][page_key]
    attempt_num = len(tracker["attempts"]) + 1

    if attempt_num > MAX_RERENDER_ATTEMPTS:
        print(f"GATE_FAIL: Already at {MAX_RERENDER_ATTEMPTS} attempts for {page_key}. Cannot add more.")
        return 1

    # Check that changes are different from previous attempt
    if tracker["attempts"]:
        prev_changes = tracker["attempts"][-1].get("changes_made", [])
        if changes == prev_changes:
            print(f"GATE_FAIL: changes_made must differ from previous attempt. Got identical: {changes}")
            return 1

    tracker["attempts"].append({
        "attempt": attempt_num,
        "defects_detected": defects,
        "changes_made": changes,
        "result": result,
    })

    if result == "pass":
        tracker["final_status"] = "pass"

    save_gate(work_dir, gate)
    print(f"GATE_ATTEMPT: {page_key} attempt {attempt_num} recorded (result: {result})")
    return 0


def validate(work_dir):
    """Validate the gate for upload readiness. This is the critical enforcement point."""
    gate = load_gate(work_dir)
    if gate is None:
        return 1

    errors = []

    # 1. Status must be pass
    if gate.get("status") != "pass":
        errors.append(f"status is '{gate.get('status')}', must be 'pass'")

    # 2. State machine must include qa_reviewed
    history = gate.get("state_history", [])
    if "qa_reviewed" not in history:
        errors.append("state_history missing 'qa_reviewed' -- QA review was skipped")

    if "text_reviewed" not in history:
        errors.append("state_history missing 'text_reviewed' -- text review was skipped")

    # 3. All pages must have visual_inspection = true
    for page_key, page_data in gate.get("pages", {}).items():
        if not page_data.get("visual_inspection"):
            errors.append(f"{page_key}: visual_inspection is false -- page was not viewed")
        if page_data.get("text_review") not in ("reviewed", "retried"):
            errors.append(f"{page_key}: text_review is '{page_data.get('text_review')}', must be 'reviewed' or 'retried'")

        # 3b. Per-page inspection evidence must exist and reference real files
        evidence = gate.get("inspection_evidence", {}).get(page_key, {})
        image_path = str(evidence.get("image_path", "")).strip()
        reviewed_at = str(evidence.get("reviewed_at", "")).strip()
        observations = str(evidence.get("observations", "")).strip()
        if not image_path:
            errors.append(f"{page_key}: inspection_evidence.image_path is empty")
        else:
            p = Path(image_path)
            if not p.exists():
                errors.append(f"{page_key}: inspection_evidence.image_path does not exist: {image_path}")
        if not reviewed_at:
            errors.append(f"{page_key}: inspection_evidence.reviewed_at is empty")
        if len(observations) < 60:
            errors.append(
                f"{page_key}: inspection_evidence.observations too short "
                f"(len={len(observations)}, need >= 60)"
            )

        # 3c. OCR legibility evidence must pass minimum thresholds
        ocr = gate.get("ocr_checks", {}).get(page_key, {})
        ocr_status = str(ocr.get("status", "pending")).strip().lower()
        if ocr_status != "pass":
            errors.append(f"{page_key}: ocr_checks.status is '{ocr_status}', must be 'pass'")
        try:
            words = int(ocr.get("words", 0))
        except (TypeError, ValueError):
            words = 0
        try:
            avg_conf = float(ocr.get("avg_confidence", 0.0))
        except (TypeError, ValueError):
            avg_conf = 0.0
        if words < MIN_OCR_WORDS:
            errors.append(
                f"{page_key}: OCR words={words} below minimum {MIN_OCR_WORDS}"
            )
        if avg_conf < MIN_OCR_CONFIDENCE:
            errors.append(
                f"{page_key}: OCR avg_confidence={avg_conf:.1f} below minimum {MIN_OCR_CONFIDENCE:.1f}"
            )

        # 3d. Logo bounding-box evidence must prove top-right placement and no clipping
        logo = gate.get("logo_checks", {}).get(page_key, {})
        logo_status = str(logo.get("status", "pending")).strip().lower()
        anchor = str(logo.get("anchor", "")).strip().lower()
        if logo_status != "pass":
            errors.append(f"{page_key}: logo_checks.status is '{logo_status}', must be 'pass'")
        if anchor != "top-right":
            errors.append(f"{page_key}: logo_checks.anchor is '{anchor}', must be 'top-right'")

        required_numeric = ("x", "y", "w", "h", "image_w", "image_h", "padding_top", "padding_right")
        numeric_values = {}
        for k in required_numeric:
            raw = logo.get(k)
            if raw is None:
                errors.append(f"{page_key}: logo_checks.{k} is missing")
                continue
            try:
                numeric_values[k] = float(raw)
            except (TypeError, ValueError):
                errors.append(f"{page_key}: logo_checks.{k} is not numeric: {raw}")

        if len(numeric_values) == len(required_numeric):
            x = numeric_values["x"]
            y = numeric_values["y"]
            w = numeric_values["w"]
            h = numeric_values["h"]
            image_w = numeric_values["image_w"]
            image_h = numeric_values["image_h"]
            if x < 0 or y < 0:
                errors.append(f"{page_key}: logo bbox has negative origin ({x}, {y})")
            if w <= 0 or h <= 0:
                errors.append(f"{page_key}: logo bbox has non-positive size ({w}, {h})")
            if x + w > image_w or y + h > image_h:
                errors.append(
                    f"{page_key}: logo bbox is clipped (bbox right/bottom exceed image bounds)"
                )

        if page_data.get("qa_pass") is not True:
            # Check if there's a rerender tracker with enough attempts
            tracker = gate.get("rerender_tracker", {}).get(page_key, {})
            attempts = tracker.get("attempts", [])
            if len(attempts) < MAX_RERENDER_ATTEMPTS:
                errors.append(
                    f"{page_key}: qa_pass is {page_data.get('qa_pass')} with only {len(attempts)} "
                    f"rerender attempts (need {MAX_RERENDER_ATTEMPTS} before escalation)"
                )
            else:
                # 5 attempts made and still failing -- this is allowed as "blocked"
                pass

    # 4. All QA checklist categories must be pass (or documented fail with 5 attempts)
    checklist = gate.get("qa_checklist", {})
    for cat in REQUIRED_QA_CATEGORIES:
        val = checklist.get(cat, "pending")
        if val == "pending":
            errors.append(f"qa_checklist.{cat} is still 'pending' -- not evaluated")

    # 5. Agent attestation must be non-empty, specific, and unique per theme
    attestation = gate.get("agent_attestation", "")
    if not attestation or len(attestation) < 100:
        errors.append(
            "agent_attestation is empty or too short (must contain specific, unique visual "
            "observations from viewing each page image, minimum 100 characters). "
            "Generic observations that could apply to any theme are not acceptable."
        )
    if "viewed page-01" not in attestation.lower() or "viewed page-02" not in attestation.lower():
        errors.append(
            "agent_attestation must explicitly include both 'Viewed page-01' and "
            "'Viewed page-02' observations."
        )

    # 5b. Check for rubber-stamp patterns in attestation
    rubber_stamp_phrases = [
        "four complete capability cards with B&W cutouts, no clipping",
        "two proof cards with metrics, differentiators, CTA footer with three compliance badges fully visible",
        "headline fully visible, logo composited correctly, four complete capability cards",
        "page 1 has the compliance headline plus four B&W cutout capability cards",
    ]
    for phrase in rubber_stamp_phrases:
        if phrase.lower() in attestation.lower():
            errors.append(
                f"agent_attestation contains known rubber-stamp phrase: '{phrase[:50]}...'. "
                "Attestation must contain unique observations specific to THIS theme's pages."
            )
            break

    # 5c. Cross-theme duplicate check: if other qa-gate.json files exist in sibling dirs,
    # reject identical attestations
    work_path = Path(work_dir)
    parent = work_path.parent
    if parent.exists():
        for sibling in parent.iterdir():
            if sibling == work_path or not sibling.is_dir():
                continue
            sibling_gate = sibling / GATE_FILE
            if sibling_gate.exists():
                try:
                    with open(sibling_gate) as sf:
                        sibling_data = json.load(sf)
                    sibling_att = sibling_data.get("agent_attestation", "")
                    if sibling_att and sibling_att == attestation:
                        errors.append(
                            f"agent_attestation is identical to {sibling.name}/qa-gate.json. "
                            "Each theme must have unique attestation text. "
                            "Copy-pasted attestations indicate rubber-stamped QA."
                        )
                        break
                except (json.JSONDecodeError, OSError):
                    pass

    # 6. Rerender tracker consistency
    for page_key, page_data in gate.get("pages", {}).items():
        if page_data.get("qa_pass") is False:
            tracker = gate.get("rerender_tracker", {}).get(page_key, {})
            attempts = tracker.get("attempts", [])
            for i, attempt in enumerate(attempts):
                if not attempt.get("defects_detected"):
                    errors.append(f"{page_key} attempt {i+1}: defects_detected is empty")
                if not attempt.get("changes_made"):
                    errors.append(f"{page_key} attempt {i+1}: changes_made is empty")

    if errors:
        print("GATE_FAIL_BLOCKED")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("GATE_PASS")
    return 0


def main():
    parser = argparse.ArgumentParser(description="QA Gate Validator for Two-Pager Generation")
    parser.add_argument("--work-dir", required=True, help="Working directory containing qa-gate.json")
    parser.add_argument("--action", required=True,
                        choices=["init", "update", "validate", "transition", "add-attempt"],
                        help="Action to perform")
    parser.add_argument("--field", help="Field to update (dotted path, e.g. pages.page-01.qa_pass)")
    parser.add_argument("--value", help="Value to set")
    parser.add_argument("--state", help="New state for transition action")
    parser.add_argument("--page", help="Page key for add-attempt (e.g. page-01)")
    parser.add_argument("--defects", help="JSON array of defects detected")
    parser.add_argument("--changes", help="JSON array of changes made")
    parser.add_argument("--result", help="Attempt result (pass/partial_fix/fail)")
    parser.add_argument("--page-count", type=int, default=2, help="Number of pages (for init)")

    args = parser.parse_args()

    if args.action == "init":
        sys.exit(action_init(args.work_dir, args.page_count))
    elif args.action == "update":
        if not args.field or args.value is None:
            print("GATE_FAIL: --field and --value required for update action")
            sys.exit(1)
        sys.exit(action_update(args.work_dir, args.field, args.value))
    elif args.action == "validate":
        sys.exit(validate(args.work_dir))
    elif args.action == "transition":
        if not args.state:
            print("GATE_FAIL: --state required for transition action")
            sys.exit(1)
        sys.exit(action_transition(args.work_dir, args.state))
    elif args.action == "add-attempt":
        if not all([args.page, args.defects, args.changes, args.result]):
            print("GATE_FAIL: --page, --defects, --changes, --result required for add-attempt")
            sys.exit(1)
        defects = json.loads(args.defects)
        changes = json.loads(args.changes)
        sys.exit(action_add_attempt(args.work_dir, args.page, defects, changes, args.result))


if __name__ == "__main__":
    main()
