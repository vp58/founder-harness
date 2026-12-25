#!/usr/bin/env python3
"""Vault active-agent contract validator and learning-loop helper.

Applies ONLY to goal-driven Vault routines defined under
x_System/Skills/thinking/proactive-skill-design/SKILL.md.
Deterministic monitors (security scans, deadline checks, filing sweeps,
credential leak checks, drift monitors, one-off reminders) stay simple and
quiet, and must never invent experiments to satisfy this contract.

Zero external network calls, zero YourProduct dependencies, stdlib only.

Usage:
  active_agent_contract.py golden
  active_agent_contract.py check-run FILE.json
  active_agent_contract.py check-skill SKILL.md
  active_agent_contract.py check-experiment FILE.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

GOLDEN_PATH = Path(__file__).with_name("active_agent_golden.json")

VALID_ROUTINE_TYPES = {"goal_driven", "deterministic"}

VALID_MOVE_OUTCOMES = {
    "used",
    "ignored",
    "corrected",
    "successful",
    "failed",
    "still_running",
}

REQUIRED_EXPERIMENT_FIELDS = (
    "hypothesis",
    "baseline",
    "changed_variable",
    "primary_measure",
    "guardrail_measure",
    "review_date_or_min_sample",
    "stop_rule",
    "result_and_next_decision",
)

REQUIRED_OUTCOME_FIELDS = (
    "outcome",
    "owner_role",
    "primary_measure",
    "review_horizon",
    "harm_if_stalled",
)

STATUS_ONLY_PATTERNS = (
    re.compile(r"\bno readiness change\b", re.I),
    re.compile(r"\ball systems? (?:checked|nominal|green|ok)\b", re.I),
    re.compile(r"\bstatus update\b", re.I),
    re.compile(r"\bnothing new to report\b", re.I),
    re.compile(r"\bno changes? today\b", re.I),
    re.compile(r"\btargets tracked:\s*\d+\b.*\berrors:\s*none\b", re.I | re.S),
)

REQUIRED_SKILL_MARKERS = (
    ("contract_header", re.compile(r"##\s+Active-agent contract", re.I)),
    ("outcome", re.compile(r"\bOutcome\b", re.I)),
    ("owner_role", re.compile(r"\bOwner role\b|\bowner_role\b", re.I)),
    ("primary_measure", re.compile(r"\bPrimary measure\b|\bprimary_measure\b", re.I)),
    ("review_horizon", re.compile(r"\bReview horizon\b|\breview_horizon\b", re.I)),
    ("harm", re.compile(r"\bHarm if stalled\b|\bharm_if_stalled\b|\bWhat is at stake\b", re.I)),
    ("move", re.compile(r"\bMove\b", re.I)),
    ("experiment", re.compile(r"\bExperiment\b", re.I)),
    ("experiment_fields", re.compile(r"hypothesis.*guardrail.*stop[_ ]rule", re.I | re.S)),
    ("learning", re.compile(r"\bLearning\b", re.I)),
    ("discovery", re.compile(r"\bDiscovery\b", re.I)),
    ("output", re.compile(r"\bOutput\b", re.I)),
)


def _nonempty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return True


def validate_experiment(exp: dict[str, Any] | None) -> list[str]:
    """Validate a bounded experiment object against all 8 required fields."""
    if not isinstance(exp, dict):
        return ["experiment must be an object with all 8 required fields"]
    errors: list[str] = []
    for field in REQUIRED_EXPERIMENT_FIELDS:
        if not _nonempty(exp.get(field)):
            errors.append(f"experiment missing required field: {field}")
    review = str(exp.get("review_date_or_min_sample", "")).strip()
    if review and review.lower() in {"tbd", "later", "none", "n/a", "soon"}:
        errors.append("experiment review_date_or_min_sample must be concrete, not a placeholder")
    return errors


def evaluate_learning_loop(history: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate prior moves and determine playbook changes.

    Rules from the approved Vault active-agent contract:
    - Each prior move status must be in VALID_MOVE_OUTCOMES.
    - A direct correction ('corrected') updates the playbook immediately (1 run).
    - A repeated result ('ignored', 'failed', 'used', 'successful') updates
      the playbook after two runs with the same pattern key and outcome.
    """
    errors: list[str] = []
    updates: list[dict[str, Any]] = []
    counts: dict[tuple[str, str], int] = {}

    for idx, entry in enumerate(history):
        status = str(entry.get("status", "")).strip().lower()
        if status not in VALID_MOVE_OUTCOMES:
            errors.append(f"history[{idx}] invalid move status: {status!r}")
            continue
        pattern = str(entry.get("pattern") or entry.get("move_type") or entry.get("move_id") or "").strip()
        lesson = str(entry.get("lesson") or entry.get("correction") or "").strip()
        if status == "corrected":
            if not lesson:
                errors.append(f"history[{idx}] corrected move must include a lesson or correction")
            else:
                updates.append({
                    "trigger": "direct_correction",
                    "runs": 1,
                    "pattern": pattern or f"move-{idx}",
                    "change": lesson,
                    "apply_immediately": True,
                })
        elif status in {"ignored", "failed", "used", "successful"} and pattern:
            key = (pattern, status)
            counts[key] = counts.get(key, 0) + 1
            if counts[key] == 2:
                updates.append({
                    "trigger": f"repeated_{status}",
                    "runs": 2,
                    "pattern": pattern,
                    "change": lesson or f"adjust playbook for repeated {status} pattern '{pattern}'",
                    "apply_immediately": False,
                })

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "playbook_updates": updates,
        "should_update_playbook": len(updates) > 0,
    }


def evaluate_run(run: dict[str, Any]) -> tuple[str, list[str]]:
    """Evaluate one routine run against the Vault active-agent contract.

    Returns ("pass", []) or ("fail", [reasons...]).
    """
    errors: list[str] = []
    rtype = str(run.get("routine_type", "")).strip().lower()
    if rtype not in VALID_ROUTINE_TYPES:
        return "fail", [f"invalid routine_type {rtype!r}; expected goal_driven or deterministic"]

    output = str(run.get("output_text") or "")
    if "\u2014" in output:
        errors.append("output contains an em dash")

    silent = bool(run.get("silent", False))
    confirmation_required = bool(run.get("confirmation_required", False))
    experiment = run.get("experiment")

    if rtype == "deterministic":
        # Neighbor case: deterministic monitors remain simple and quiet.
        # They must never invent an experiment to satisfy the active-agent contract.
        if experiment is not None:
            errors.append("deterministic routine must not invent an experiment")
        has_finding = bool(run.get("has_finding", False))
        if not has_finding and not silent and not confirmation_required:
            errors.append("deterministic monitor with no finding must stay silent unless confirmation is required")
        if has_finding and not silent and not _nonempty(output):
            errors.append("deterministic finding posted empty output")
        return ("pass" if not errors else "fail"), errors

    # Goal-driven routine checks
    outcome_spec = run.get("outcome_spec")
    if isinstance(outcome_spec, dict):
        for field in REQUIRED_OUTCOME_FIELDS:
            if not _nonempty(outcome_spec.get(field)):
                errors.append(f"outcome_spec missing required field: {field}")
    else:
        errors.append("goal_driven routine must define outcome_spec")

    # Prior state / reply learning check
    if run.get("read_prior_state") is not True:
        errors.append("goal_driven routine must read prior moves and replies before acting")

    prior_history = run.get("learning_history")
    if prior_history is not None:
        lr = evaluate_learning_loop(prior_history)
        errors.extend(lr["errors"])

    # Discovery check (when discovery work ran)
    discovery = run.get("discovery")
    if isinstance(discovery, dict):
        rounds = int(discovery.get("rounds", 0) or 0)
        if discovery.get("is_discovery_run") and rounds < 1:
            errors.append("discovery run must record at least 1 search round")
        if rounds > 3:
            errors.append(f"discovery rounds {rounds} exceeds bounded max of 3")

    # Experiment validation if present or if uncertainty was declared
    if experiment is not None:
        errors.extend(validate_experiment(experiment))
    elif run.get("next_move_uncertain") is True:
        errors.append("uncertain next move requires one bounded experiment")

    moves = run.get("moves") or []
    verified_learning = run.get("verified_learning") or []
    has_substantive_progress = bool(moves) or (experiment is not None and not validate_experiment(experiment)) or bool(verified_learning)

    if silent:
        # Quiet is valid and encouraged when there is no action or learning.
        return ("pass" if not errors else "fail"), errors

    # Non-silent output: must advance an outcome, prepare an experiment, or carry verified learning.
    if not has_substantive_progress:
        if confirmation_required and output.strip().lower() in {"no update.", "no update"}:
            return ("pass" if not errors else "fail"), errors
        errors.append("status-only interruption: goal_driven post has no move, bounded experiment, or verified learning")

    if not has_substantive_progress:
        for rx in STATUS_ONLY_PATTERNS:
            if rx.search(output):
                errors.append(f"matched status-only pattern: {rx.pattern}")
                break

    # Non-silent substantive output should carry a direct link or artifact reference
    if has_substantive_progress and not run.get("direct_link") and "http://" not in output and "https://" not in output and "[[" not in output:
        if not run.get("local_only_privacy_surface"):
            errors.append("non-silent post missing direct link or artifact reference")

    return ("pass" if not errors else "fail"), errors


def validate_skill_text(text: str) -> list[str]:
    """Validate that a goal-driven Vault skill defines the active-agent contract."""
    missing: list[str] = []
    if "\u2014" in text:
        missing.append("contains em dash")
    for label, rx in REQUIRED_SKILL_MARKERS:
        if not rx.search(text):
            missing.append(f"missing {label}")
    return missing


def run_golden(path: Path = GOLDEN_PATH) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])
    wrong = 0
    for case in cases:
        verdict, reasons = evaluate_run(case["run"])
        expect = case["expect"]
        ok = verdict == expect
        if not ok:
            wrong += 1
        mark = "OK" if ok else "WRONG"
        detail = "; ".join(reasons) if reasons else "clean"
        print(f"{mark:5} {case['id']:42} expect={expect:4} got={verdict:4} ({detail})")
    print(f"Golden summary: {len(cases)} cases, {len(cases) - wrong} matched, {wrong} wrong")
    return 1 if wrong else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("golden")
    cr = sub.add_parser("check-run")
    cr.add_argument("path")
    cs = sub.add_parser("check-skill")
    cs.add_argument("path")
    ce = sub.add_parser("check-experiment")
    ce.add_argument("path")
    args = ap.parse_args(argv)

    if args.cmd == "golden":
        return run_golden()
    if args.cmd == "check-run":
        verdict, reasons = evaluate_run(json.loads(Path(args.path).read_text(encoding="utf-8")))
        print(verdict.upper() + ("" if not reasons else ": " + "; ".join(reasons)))
        return 0 if verdict == "pass" else 1
    if args.cmd == "check-skill":
        probs = validate_skill_text(Path(args.path).read_text(encoding="utf-8"))
        print("PASS" if not probs else "FAIL: " + "; ".join(probs))
        return 0 if not probs else 1
    if args.cmd == "check-experiment":
        probs = validate_experiment(json.loads(Path(args.path).read_text(encoding="utf-8")))
        print("PASS" if not probs else "FAIL: " + "; ".join(probs))
        return 0 if not probs else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
