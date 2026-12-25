#!/usr/bin/env python3
"""Read-only local Vault routine governor and contract checker.

Audits local Harness LaunchAgents, job notes, skills, state ledgers, and
recent local logs across eight dimensions:
  1. status-only output
  2. missing goals or measures
  3. experiments without a decision date (or missing any of the 8 required fields)
  4. lessons recorded but not applied
  5. repeated suggestions
  6. duplicate destinations and overlapping purposes
  7. sources that failed or went stale
  8. schedules that no longer match the speed of the work (and deterministic boundary)

Strictly read-only over all routines. Never edits, pauses, deletes, or
reschedules another routine. Never reads from or writes to YourProduct schedules.
Posts to Discord ONLY when --post is passed and 1 to 3 concrete proposals exist.
"""
from __future__ import annotations

import argparse
import json
import plistlib
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
VAULT = HERE.parents[5]
SCRIPTS_DIR = VAULT / "x_System/Scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import active_agent_contract as aac  # noqa: E402

SEND_SCRIPT = VAULT / "x_System/Scripts/notify.py"
DEFAULT_INST_LA = Path.home() / "Library/LaunchAgents"
DEFAULT_REPO_LA = VAULT / "x_System/Assistant/launchagents"
DEFAULT_JOBS_DIR = VAULT / "Efforts/Tasks/Jobs"
DEFAULT_SKILLS_DIR = VAULT / "x_System/Skills"
DEFAULT_LOGS_DIR = VAULT / "x_System/Assistant/logs"

def contract_routines(vault: Path) -> list[dict[str, Any]]:
    """Every installed skill that says it is goal driven and carries the contract."""
    found: list[dict[str, Any]] = []
    skills = vault / "x_System/Skills"
    for path in sorted(skills.rglob("SKILL.md")) if skills.exists() else []:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "routine_type: goal_driven" in text and re.search(r"^##\s+Active-agent contract", text, re.I | re.M):
            found.append({"job": path.parent.name, "family": 9, "kind": "model",
                          "skill": str(path.relative_to(vault)), "plist": None, "retired": False})
    return found

# Representative deterministic monitors that must stay simple and NOT carry experiments
DETERMINISTIC_MONITORS = [
    "com.harness.live-page-guard.plist",
    "com.harness.unsent-approvals-watchdog.plist",
    "com.harness.bofu-drift-sweep.plist",
    "com.harness.card-readiness-recheck.plist",
    "com.harness.feed-action-check.plist",
]

DISCORD_ID_RE = re.compile(r"\b1[45]\d{17}\b")
SOURCE_ERROR_RE = re.compile(
    r"(token expired|auth failed|401 unauthorized|403 forbidden|(?<!\bno\s)(?<!\bzero\s)keychain (?:prompt|denied|locked|error)|rate limit|timed out)",
    re.I,
)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except json.JSONDecodeError:
            rows.append({"_parse_error": line[:120]})
    return rows


def check_migrated_routines(
    vault: Path = VAULT,
    inst_la: Path = DEFAULT_INST_LA,
    repo_la: Path = DEFAULT_REPO_LA,
) -> list[dict[str, Any]]:
    """Verify the listed local routines against the Vault active-agent contract."""
    results: list[dict[str, Any]] = []
    for spec in contract_routines(vault):
        issues: list[str] = []
        skill_path = vault / spec["skill"]
        if not skill_path.exists():
            issues.append(f"missing skill {spec['skill']}")
        else:
            issues.extend(aac.validate_skill_text(skill_path.read_text(encoding="utf-8")))

        job_note = vault / "Efforts/Tasks/Jobs" / f"Job - {spec['job']}.md"
        if spec["family"] <= 8 and not job_note.exists():
            issues.append(f"missing job note Job - {spec['job']}.md")

        plist_name = spec["plist"]
        if plist_name:
            inst_p = inst_la / plist_name
            repo_p = repo_la / plist_name
            if not inst_p.exists():
                issues.append(f"missing installed plist {plist_name}")
            if not repo_p.exists():
                issues.append(f"missing repo plist {plist_name}")
            if inst_p.exists() and repo_p.exists():
                try:
                    di = plistlib.loads(inst_p.read_bytes())
                    dr = plistlib.loads(repo_p.read_bytes())
                    if di.get("ProgramArguments") != dr.get("ProgramArguments"):
                        issues.append("installed and repo ProgramArguments diverge")
                    if di.get("StartCalendarInterval") != dr.get("StartCalendarInterval"):
                        issues.append("installed and repo schedule diverge")
                    if spec["kind"] == "model":
                        prompt = di["ProgramArguments"][2] if len(di.get("ProgramArguments", [])) >= 3 else ""
                        if "proactive-skill-design/SKILL.md" not in prompt:
                            issues.append("plist entrypoint missing shared contract pointer")
                        if len(prompt) > 950:
                            issues.append(f"plist prompt too long ({len(prompt)} chars > 950)")
                        if "\u2014" in prompt:
                            issues.append("plist prompt contains em dash")
                except Exception as exc:  # noqa: BLE001
                    issues.append(f"plist parse error: {exc}")

        results.append({
            "job": spec["job"],
            "family": spec["family"],
            "kind": spec["kind"],
            "retired": spec["retired"],
            "passed": len(issues) == 0,
            "issues": issues,
        })
    return results


def check_deterministic_boundary(inst_la: Path = DEFAULT_INST_LA) -> list[dict[str, Any]]:
    """Confirm deterministic monitors were NOT pulled into the experiment contract."""
    findings: list[dict[str, Any]] = []
    for plist_name in DETERMINISTIC_MONITORS:
        p = inst_la / plist_name
        if not p.exists():
            continue
        try:
            d = plistlib.loads(p.read_bytes())
            args_str = " ".join(str(x) for x in d.get("ProgramArguments", []))
            pulled_in = any(tok in args_str.lower() for tok in ("active-agent contract", "bounded experiment", "experiments.jsonl"))
            findings.append({
                "plist": plist_name,
                "deterministic_preserved": not pulled_in,
                "issue": "deterministic monitor mentions experiment contract" if pulled_in else "",
            })
        except Exception as exc:  # noqa: BLE001
            findings.append({"plist": plist_name, "deterministic_preserved": False, "issue": str(exc)})
    return findings


def audit_vault(
    vault: Path = VAULT,
    inst_la: Path = DEFAULT_INST_LA,
    repo_la: Path = DEFAULT_REPO_LA,
    skills_dir: Path | None = None,
    logs_dir: Path | None = None,
) -> dict[str, Any]:
    """Run all eight read-only audit checks over local Vault routines."""
    skills_dir = skills_dir or (vault / "x_System/Skills")
    logs_dir = logs_dir or (vault / "x_System/Assistant/logs")

    migrated = check_migrated_routines(vault=vault, inst_la=inst_la, repo_la=repo_la)
    deterministic = check_deterministic_boundary(inst_la=inst_la)

    findings: dict[str, list[dict[str, Any]]] = {
        "status_only_output": [],
        "missing_goals_or_measures": [],
        "experiments_without_decision_date": [],
        "lessons_not_applied": [],
        "repeated_suggestions": [],
        "duplicate_destinations": [],
        "stale_or_failed_sources": [],
        "schedule_mismatch": [],
    }

    # 1 & 2. Check goals and measures for the listed routines
    for m in migrated:
        if not m["passed"]:
            findings["missing_goals_or_measures"].append({
                "job": m["job"],
                "issues": m["issues"],
            })

    # 3. Experiments without a decision date (scan every skill state/experiments.jsonl)
    if skills_dir.exists():
        for exp_file in sorted(skills_dir.rglob("state/experiments.jsonl")):
            for idx, row in enumerate(_read_jsonl(exp_file)):
                if "_parse_error" in row:
                    findings["experiments_without_decision_date"].append({
                        "file": str(exp_file.relative_to(vault)),
                        "line": idx + 1,
                        "errors": ["malformed JSON line"],
                    })
                    continue
                errs = aac.validate_experiment(row)
                if errs:
                    findings["experiments_without_decision_date"].append({
                        "file": str(exp_file.relative_to(vault)),
                        "line": idx + 1,
                        "errors": errs,
                    })

        # 4 & 5. Lessons recorded but not applied + repeated suggestions
        for state_name in ("state/active-agent-learning.jsonl", "state/moves.jsonl", "state/pulse-learning.jsonl"):
            for lf in sorted(skills_dir.rglob(state_name)):
                rows = [r for r in _read_jsonl(lf) if "_parse_error" not in r]
                if not rows:
                    continue
                # Check lessons needing playbook updates
                valid_rows = [r for r in rows if str(r.get("status", "")).lower() in aac.VALID_MOVE_OUTCOMES]
                if valid_rows:
                    lr = aac.evaluate_learning_loop(valid_rows)
                    for upd in lr["playbook_updates"]:
                        if not any(r.get("applied_to_playbook") for r in valid_rows if r.get("pattern") == upd["pattern"]):
                            findings["lessons_not_applied"].append({
                                "file": str(lf.relative_to(vault)),
                                "pattern": upd["pattern"],
                                "trigger": upd["trigger"],
                                "change": upd["change"],
                            })
                # Check consecutive repeated suggestions
                prev_key = None
                repeat_count = 0
                for r in rows[-20:]:
                    key = str(r.get("suggestion") or r.get("move_key") or r.get("action_key") or "").strip().lower()
                    if key and key == prev_key and str(r.get("status", "")).lower() in {"ignored", "still_running", "suggested"}:
                        repeat_count += 1
                        if repeat_count >= 2:
                            findings["repeated_suggestions"].append({
                                "file": str(lf.relative_to(vault)),
                                "suggestion": key,
                                "consecutive_runs": repeat_count + 1,
                            })
                    else:
                        prev_key = key or None
                        repeat_count = 0

    # 6 & 8. Scan installed com.harness.*.plist for duplicate destinations & cadence anomalies
    dest_map: dict[str, list[str]] = defaultdict(list)
    total_plists = 0
    if inst_la.exists():
        for plist_path in sorted(inst_la.glob("com.harness.*.plist")):
            total_plists += 1
            try:
                d = plistlib.loads(plist_path.read_bytes())
            except Exception:  # noqa: BLE001
                continue
            label = str(d.get("Label") or plist_path.stem)
            args = d.get("ProgramArguments") or []
            args_str = " ".join(str(x) for x in args)
            for cid in set(DISCORD_ID_RE.findall(args_str)):
                # Ignore shared #errors channel
                if cid != "100000000007366903":
                    dest_map[cid].append(label)
            # Flag deterministic monitors accidentally carrying experiment contract
            if plist_path.name in DETERMINISTIC_MONITORS:
                if any(tok in args_str.lower() for tok in ("active-agent contract", "bounded experiment")):
                    findings["schedule_mismatch"].append({
                        "job": label,
                        "reason": "deterministic monitor pulled into experiment contract",
                    })
            # Check for very high frequency model-driven jobs (interval < 1800s via run-cron.sh without EXEC)
            si = d.get("StartInterval")
            if (
                si
                and int(si) < 1800
                and len(args) >= 3
                and "run-cron.sh" in str(args[0])
                and not str(args[2]).startswith("EXEC ")
            ):
                findings["schedule_mismatch"].append({
                    "job": label,
                    "reason": f"model-driven routine runs every {si}s without EXEC wrapper",
                })

    intentional_pairs = {
        frozenset({"com.harness.executive-coach-daily", "com.harness.executive-coach-weekly"}),
        frozenset({"com.harness.aio-outreach-daily-cadence", "com.harness.aio-outreach-daily-send"}),
        frozenset({"com.harness.content-candidate-builder", "com.harness.content-performance-weekly"}),
    }
    for cid, labels in sorted(dest_map.items()):
        normalized = sorted(set(labels))
        if len(normalized) > 1 and frozenset(normalized) not in intentional_pairs:
            findings["duplicate_destinations"].append({
                "discord_destination": cid,
                "jobs": normalized,
            })

    # 1 & 7. Scan recent local logs for the listed jobs (status-only output & source errors)
    if logs_dir.exists():
        for spec in contract_routines(vault):
            log_file = logs_dir / f"{spec['job']}.log"
            if not log_file.exists():
                continue
            tail = log_file.read_text(encoding="utf-8", errors="ignore")[-4000:]
            for rx in aac.STATUS_ONLY_PATTERNS:
                if rx.search(tail):
                    findings["status_only_output"].append({
                        "job": spec["job"],
                        "matched": rx.pattern,
                    })
                    break
            err_hits = SOURCE_ERROR_RE.findall(tail)
            if len(err_hits) >= 3:
                findings["stale_or_failed_sources"].append({
                    "job": spec["job"],
                    "recent_error_signals": len(err_hits),
                    "sample": err_hits[-1],
                })

    # Build 1 to 3 highest-leverage concrete proposals (never more than 3)
    proposals = build_proposals(findings)

    return {
        "scope": "vault_local_only",
        "product_touched": False,
        "read_only": True,
        "installed_plists_scanned": total_plists,
        "migrated_total": len(migrated),
        "migrated_passed": sum(1 for m in migrated if m["passed"]),
        "migrated_results": migrated,
        "deterministic_checked": len(deterministic),
        "deterministic_all_preserved": all(d["deterministic_preserved"] for d in deterministic),
        "deterministic_results": deterministic,
        "findings": findings,
        "proposals": proposals,
    }


def build_proposals(findings: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Select at most 3 concrete, actionable proposals from audit findings."""
    out: list[str] = []
    for item in findings["missing_goals_or_measures"]:
        out.append(f"Repair missing active-agent contract fields on {item['job']}: {', '.join(item['issues'])}.")
    for item in findings["experiments_without_decision_date"]:
        out.append(f"Complete missing bounded experiment fields in {item['file']} line {item['line']}: {', '.join(item['errors'])}.")
    for item in findings["lessons_not_applied"]:
        out.append(f"Apply pending {item['trigger']} lesson in {item['file']} for pattern '{item['pattern']}': {item['change']}.")
    for item in findings["status_only_output"]:
        out.append(f"Replace status-only output in {item['job']} with a concrete move, bounded experiment, or quiet exit.")
    for item in findings["repeated_suggestions"]:
        out.append(f"Stop repeating '{item['suggestion']}' in {item['file']} ({item['consecutive_runs']} consecutive runs).")
    for item in findings["stale_or_failed_sources"]:
        out.append(f"Repair recurring source error ({item['sample']}) in {item['job']} ({item['recent_error_signals']} recent hits).")
    for item in findings["schedule_mismatch"]:
        out.append(f"Review schedule fit on {item['job']}: {item['reason']}.")
    for item in findings["duplicate_destinations"]:
        out.append(f"Review shared Discord destination across {', '.join(item['jobs'])} and merge if overlapping.")
    return out[:3]


def format_discord_post(proposals: list[str]) -> str:
    lines = ["Weekly Vault routine audit found concrete improvements (propose only, nothing changed):"]
    for idx, prop in enumerate(proposals[:3], start=1):
        lines.append(f"{idx}. {prop}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--strict-migrated", action="store_true", help="Exit 1 if any listed job or deterministic boundary check fails")
    ap.add_argument("--json", action="store_true", help="Print JSON report")
    ap.add_argument("--post", action="store_true", help="Post 1 to 3 proposals to Discord when present; quiet when 0")
    ap.add_argument("--channel-id", default="100000000001391395", help="Discord thread ID for --post")
    args = ap.parse_args(argv)

    report = audit_vault()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Vault Routine Governor (read-only): "
            f"{report['migrated_passed']}/{report['migrated_total']} migrated jobs PASS | "
            f"deterministic boundary preserved: {report['deterministic_all_preserved']} ({report['deterministic_checked']} checked) | "
            f"local plists scanned: {report['installed_plists_scanned']} | "
            f"proposals: {len(report['proposals'])}"
        )
        for m in report["migrated_results"]:
            status = "PASS" if m["passed"] else "FAIL"
            suffix = "" if m["passed"] else " -> " + "; ".join(m["issues"])
            print(f"  [{status}] family {m['family']} | {m['job']}{suffix}")
        if report["proposals"]:
            print("Proposed changes (propose only, nothing modified):")
            for idx, p in enumerate(report["proposals"], start=1):
                print(f"  {idx}. {p}")

    if args.post and report["proposals"]:
        msg = format_discord_post(report["proposals"])
        res = subprocess.run(
            [sys.executable, str(SEND_SCRIPT), "--channel-id", args.channel_id, "--message", msg],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            print(res.stderr, file=sys.stderr)
            return 1

    if args.strict_migrated:
        ok = (report["migrated_passed"] == report["migrated_total"]) and report["deterministic_all_preserved"]
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
