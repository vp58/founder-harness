#!/usr/bin/env python3
"""Self-healing and self-learning control loop for the Content Admin Agent.

Reads the live snapshot, persistent source/stream health, experiments ledger,
and moves log. Maintains failure streaks (reset ONLY on verified delivery,
never bare exit 0), audits experiment contracts and confound gates, filters
every candidate move through sourced premise checks and anti-repeat rules,
ranks the #1 human move, and formats a push_gate-compliant draft.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())
HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
VAULT = SKILL_ROOT.parents[3]
STATE_DIR = SKILL_ROOT / "state"
SCHEMA = "content-control-loop/v1"
DASHBOARD_URL = "https://pages.example/your-page/"

VALID_GOALS = {"views", "qualified_leads", "followers"}
REQUIRED_EXPERIMENT_FIELDS = (
    "experiment_id",
    "stream",
    "property",
    "goal",
    "hypothesis",
    "baseline",
    "changed_variable",
    "primary_metric",
    "guardrail",
    "comparison_group",
    "min_sample_size",
    "review_date",
    "stop_rule",
    "delivery_proof",
)

# Hard-rule violation phrases that always fail premise verification.
FORBIDDEN_MOVE_PATTERNS = (
    ("dash launch video", "Protected launch assets require explicit approval"),
    ("utm_source", "Social posts and profile bios cannot carry UTM parameters"),
    ("utm_medium", "Social posts and profile bios cannot carry UTM parameters"),
    ("launch a paid ad", "Paid ad campaigns cannot be proposed unprompted"),
    ("new paid ad campaign", "Paid ad campaigns cannot be proposed unprompted"),
    ("auto-publish without", "Nothing publishes under Owner's name without explicit approval"),
)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for idx, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            rows.append({"_invalid_line": idx, "_error": str(exc)})
    return rows


def action_fingerprint(action_key: str, destination: str, summary: str) -> str:
    raw = f"{action_key.strip()}|{destination.strip()}|{summary.strip()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def audit_experiments(rows: list[dict[str, Any]], today: dt.date) -> dict[str, Any]:
    measurements_by_exp: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("measurement_for"):
            measurements_by_exp.setdefault(str(row["measurement_for"]), []).append(row)

    contract_gaps: list[dict[str, Any]] = []
    measurement_debt: list[dict[str, Any]] = []
    confound_blocks: list[dict[str, Any]] = []
    lesson_candidates: list[dict[str, Any]] = []
    active_count = 0
    proposed_count = 0

    for row in rows:
        if row.get("_invalid_line"):
            contract_gaps.append({"line": row["_invalid_line"], "missing": ["valid_json"]})
            continue
        if row.get("measurement_for"):
            # Validate measurement confound gates before allowing win/loss lessons
            result = str(row.get("result") or "")
            if result in ("win", "loss"):
                reasons = []
                if row.get("window_complete") is not True:
                    reasons.append("window_incomplete")
                if row.get("confound_check") != "clear":
                    reasons.append("confound_not_clear")
                sample = row.get("sample_size")
                min_s = row.get("min_sample_size") or 1
                if not isinstance(sample, (int, float)) or sample < min_s:
                    reasons.append("below_min_sample_size")
                if row.get("guardrail_passed") is not True:
                    reasons.append("guardrail_failed_or_unchecked")
                if reasons:
                    confound_blocks.append({
                        "experiment_id": row.get("measurement_for"),
                        "claimed_result": result,
                        "forced_result": "inconclusive",
                        "reasons": reasons,
                    })
                elif row.get("lesson_candidate"):
                    lesson_candidates.append({
                        "experiment_id": row.get("measurement_for"),
                        "result": result,
                        "lesson": row["lesson_candidate"],
                    })
            continue

        status = str(row.get("status") or "unknown")
        if status == "active":
            active_count += 1
        elif status == "proposed":
            proposed_count += 1

        missing = [f for f in REQUIRED_EXPERIMENT_FIELDS if not row.get(f)]
        if row.get("schema") != SCHEMA:
            missing.insert(0, "schema")
        if row.get("goal") not in VALID_GOALS:
            missing.append("valid_goal(views|qualified_leads|followers)")
        if missing:
            contract_gaps.append({
                "experiment_id": row.get("experiment_id", "unknown"),
                "missing": missing,
            })

        # Overdue measurement applies to active experiments whose review_date <= today
        if status == "active" and row.get("review_date"):
            try:
                due = dt.date.fromisoformat(str(row["review_date"]))
            except ValueError:
                contract_gaps.append({"experiment_id": row.get("experiment_id"), "missing": ["iso_review_date"]})
                continue
            exp_id = str(row.get("experiment_id"))
            if due <= today and exp_id not in measurements_by_exp:
                measurement_debt.append({
                    "experiment_id": exp_id,
                    "stream": row.get("stream"),
                    "property": row.get("property"),
                    "goal": row.get("goal"),
                    "review_date": due.isoformat(),
                })

    return {
        "active_count": active_count,
        "proposed_count": proposed_count,
        "contract_gaps": contract_gaps,
        "measurement_debt": measurement_debt,
        "confound_blocks": confound_blocks,
        "lesson_candidates": lesson_candidates,
    }


WEEKDAY_MAP = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}


def _should_hold_sparse_schedule_streak(
    schedule: str,
    today_str: str,
    old: dict[str, Any],
    err: str,
    run_ts: str | None,
) -> bool:
    """Hold failure_streak on idle days for weekly/monthly schedules without hiding ok=False."""
    prev_streak = int(old.get("failure_streak", 0))
    if prev_streak < 1 or not schedule:
        return False
    sched = str(schedule).strip()
    m_week = re.match(r"^(Sun|Mon|Tue|Wed|Thu|Fri|Sat)\s+\d{2}:\d{2}\s+ET$", sched)
    m_month = re.match(r"^day\s+(\d{1,2})\s+\d{2}:\d{2}\s+ET$", sched)
    if not m_week and not m_month:
        return False

    # A new run timestamp or changed error means a real execution occurred.
    prev_run_ts = old.get("last_run_ts")
    if run_ts and run_ts != prev_run_ts:
        return False
    if old.get("last_error") and err != old.get("last_error"):
        return False

    try:
        today = dt.date.fromisoformat(today_str)
    except ValueError:
        return False

    prev_checked_raw = str(old.get("last_checked") or "")
    try:
        prev_checked = dt.date.fromisoformat(prev_checked_raw)
    except ValueError:
        prev_checked = None

    if m_week:
        target_wd = WEEKDAY_MAP[m_week.group(1)]
        if prev_checked and prev_checked < today:
            span = (today - prev_checked).days
            for delta in range(1, min(span, 7) + 1):
                if (prev_checked + dt.timedelta(days=delta)).weekday() == target_wd:
                    return False
            return True
        return today.weekday() != target_wd

    assert m_month is not None
    target_day = int(m_month.group(1))
    if prev_checked and prev_checked < today:
        span = (today - prev_checked).days
        for delta in range(1, min(span, 31) + 1):
            if (prev_checked + dt.timedelta(days=delta)).day == target_day:
                return False
        return True
    return today.day != target_day


def update_health(
    snapshot: dict[str, Any],
    prior_health: dict[str, Any],
    today_str: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sources_health = dict(prior_health.get("sources") or {})
    streams_health = dict(prior_health.get("streams") or {})
    repairs: list[dict[str, Any]] = []

    for src_name, status in (snapshot.get("sources") or {}).items():
        ok = bool((status or {}).get("ok"))
        old = sources_health.get(src_name) or {}
        streak = 0 if ok else int(old.get("failure_streak", 0)) + 1
        entry = {
            "ok": ok,
            "failure_streak": streak,
            "last_checked": today_str,
            "last_error": None if ok else (status or {}).get("error", "unknown"),
        }
        sources_health[src_name] = entry
        if not ok and entry["last_error"] != "skipped_by_flag":
            repairs.append({
                "kind": "source_failure",
                "target": src_name,
                "failure_streak": streak,
                "hold_after_two": streak >= 2,
                "error": entry["last_error"],
                "repair": f"Retry {src_name} once; if streak >= 2 hold steering decisions on it and alert #errors.",
            })

    active_sids: set[str] = set()
    for s in snapshot.get("streams") or []:
        sid = s["stream_id"]
        active_sids.add(sid)
        old = streams_health.get(sid) or {}
        run_ts = (s.get("last_run") or {}).get("ts")
        schedule = str(s.get("schedule") or old.get("schedule") or "")
        # Delivery proof resets failure streak, NEVER bare exit code 0 alone.
        delivery_ok = bool(s.get("delivery_verified")) and s.get("discovery_status") == "verified"
        if delivery_ok:
            streak = 0
            err = None
            held_idle = False
        else:
            if s.get("discovery_status") == "unverified_retained":
                err = s.get("retention_reason") or "host unreachable, retained"
            elif s.get("discovery_status") == "missing_unretired":
                err = "stream vanished without explicit retirement"
            elif s.get("last_exit_code") not in (0, None):
                err = f"exit code {s.get('last_exit_code')}"
            elif not s.get("loaded"):
                err = "plist installed but not loaded in launchctl"
            else:
                err = "delivery not verified"
            held_idle = _should_hold_sparse_schedule_streak(schedule, today_str, old, err, run_ts)
            streak = int(old.get("failure_streak", 0)) if held_idle else int(old.get("failure_streak", 0)) + 1
        entry = {
            "ok": delivery_ok,
            "failure_streak": streak,
            "last_checked": today_str,
            "last_error": err,
            "property": s.get("property"),
            "host": s.get("host"),
        }
        if schedule:
            entry["schedule"] = schedule
        if run_ts:
            entry["last_run_ts"] = run_ts
        elif old.get("last_run_ts") and not delivery_ok:
            entry["last_run_ts"] = old.get("last_run_ts")
        if held_idle:
            entry["streak_held_idle_day"] = True
        streams_health[sid] = entry
        if not delivery_ok:
            repairs.append({
                "kind": "stream_failure",
                "target": sid,
                "property": s.get("property"),
                "host": s.get("host"),
                "failure_streak": streak,
                "hold_after_two": streak >= 2,
                "error": err,
                "repair": f"Verify logs and end-asset delivery for {s.get('label')} on {str(s.get('host', '')).upper()}.",
            })

    # Prune retired or removed streams no longer in snapshot["streams"].
    # Unreachable host streams are retained inside snapshot["streams"] by collect_streams.py, so they stay tracked.
    for sid in list(streams_health.keys()):
        if sid not in active_sids:
            streams_health.pop(sid, None)

    new_health = {
        "schema": SCHEMA,
        "updated": today_str,
        "sources": sources_health,
        "streams": streams_health,
    }
    return new_health, repairs


def premise_verdict(candidate: dict[str, Any]) -> tuple[str, str]:
    """Match x_System/Scripts/premise_gate.py + hard P0 guardrails."""
    text = f"{candidate.get('suggestion', '')} {candidate.get('action_line', '')}".lower()
    for pat, why in FORBIDDEN_MOVE_PATTERNS:
        if pat in text:
            return "block", f"hard rule violation: {why}"
    prems = candidate.get("premises") or []
    if not prems:
        return "block", "no premises checked record"
    for p in prems:
        if not str(p.get("source", "")).strip():
            return "block", f"premise '{p.get('claim')}' names no source"
        if p.get("holds") is not True:
            return "block", f"premise failed or unverified: {p.get('claim')}"
    return "pass", "; ".join(f"{p['claim']} ({p['source']})" for p in prems)


def build_candidate_moves(
    snapshot: dict[str, Any],
    repairs: list[dict[str, Any]],
    exp_audit: dict[str, Any],
    moves_history: list[dict[str, Any]],
    today_str: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Synthesize concrete, sourced, ranked candidate moves and filter via premises + anti-repeat."""
    # Never repeat an ignored/dropped move with the same action_key unless facts explicitly changed
    suppressed_keys = {
        str(m.get("action_key"))
        for m in moves_history
        if m.get("status") in ("ignored", "dropped", "declined") and not m.get("facts_changed")
    }
    raw_candidates: list[dict[str, Any]] = []

    # Candidate A: Failing SEO and blog publishers that may affect qualified leads
    failing_streams = [r for r in repairs if r["kind"] == "stream_failure" and "exit code" in str(r.get("error", ""))]
    if failing_streams:
        names = ", ".join(r["target"].split(":")[-1].removeprefix("com.harness.") for r in failing_streams[:4])
        raw_candidates.append({
            "action_key": f"repair-failing-content-streams-{today_str[:7]}",
            "priority_score": 95,
            "goal": "qualified_leads",
            "property": "yourcompany",
            "destination": "Discord Content Admin Agent thread",
            "suggestion": f"Repair {len(failing_streams)} failing content publishers ({names}) before adding new queue volume.",
            "action_line": f"Approve repair pass on {len(failing_streams)} failing content jobs ({names}) today.",
            "why_line": "Broken publishers and missing measurement receipts can hinder lead growth.",
            "copy_block": f"Run repair pass on {names}: inspect error logs, clear stuck handoffs, verify one live HTTP 200 output per job, and leave all live pages online.",
            "link": DASHBOARD_URL,
            "premises": [
                {
                    "claim": f"{len(failing_streams)} content LaunchAgents currently show nonzero exit codes in live launchctl",
                    "source": f"state/runs/{today_str}/snapshot.json (publisher host service reports)",
                    "holds": True,
                },
                {
                    "claim": "Repairing broken publishers protects qualified leads without touching any live page status or spending money",
                    "source": "marketing/content-admin/SKILL.md Layer 1 & Layer 2 (repair before create)",
                    "holds": True,
                },
            ],
        })

    # Candidate B: Personal brand publish-to-tracker drift starving self-learning
    pc = (snapshot.get("subsystems") or {}).get("personal_content") or {}
    if pc.get("tracker_publish_drift"):
        raw_candidates.append({
            "action_key": "fix-personal-publish-tracker-sync",
            "priority_score": 88,
            "goal": "views",
            "property": "owner-personal",
            "destination": "Discord Content Admin Agent thread",
            "suggestion": "Sync live X and LinkedIn publishes into the content tracker so writing-system winners can be ranked.",
            "action_line": "Activate automated post-publish receipt sync from daily-content-driver into the content tracker.",
            "why_line": f"Zero new posts reached the tracker since {pc.get('last_published_date_in_master')}, leaving performance guidance stuck.",
            "copy_block": "Approve publication tracking: log every live personal X and LinkedIn URL via record_publication.py so 7-day and 14-day view cohorts rank writing approaches.",
            "link": DASHBOARD_URL,
            "premises": [
                {
                    "claim": f"Content performance summary reports guidance={pc.get('performance_guidance')} with last_published_date={pc.get('last_published_date_in_master')}",
                    "source": "x_System/Assistant/content/_state.json and _performance_summary.md",
                    "holds": True,
                },
                {
                    "claim": "Tracking live public post URLs requires zero external publishing and follows voice-first and no-UTM rules",
                    "source": "x_System/Skills/content/track-performance/SKILL.md",
                    "holds": True,
                },
            ],
        })

    # Candidate C: Overdue experiment measurement debt
    if exp_audit.get("measurement_debt"):
        first_debt = exp_audit["measurement_debt"][0]
        raw_candidates.append({
            "action_key": f"measure-exp-{first_debt['experiment_id']}",
            "priority_score": 90,
            "goal": first_debt.get("goal") or "views",
            "property": first_debt.get("property") or "portfolio",
            "destination": "Discord Content Admin Agent thread",
            "suggestion": f"Complete overdue measurement for experiment {first_debt['experiment_id']} (due {first_debt['review_date']}).",
            "action_line": f"Review overdue experiment {first_debt['experiment_id']} result before starting another test.",
            "why_line": "Unmeasured experiments leave the learning loop blind.",
            "copy_block": f"Measure {first_debt['experiment_id']} against its comparison group and log win, loss, or inconclusive.",
            "link": DASHBOARD_URL,
            "premises": [
                {
                    "claim": f"Experiment {first_debt['experiment_id']} passed review_date {first_debt['review_date']} with no measurement row",
                    "source": "marketing/content-admin/state/experiments.jsonl",
                    "holds": True,
                },
            ],
        })

    # Candidate D: Built content job awaiting scheduling
    snoozed_blocks: list[dict[str, Any]] = []
    unloaded = [u for u in (snapshot.get("unloaded_built_plists") or []) if "education-video" in u.get("label", "")]
    if unloaded:
        u = unloaded[0]
        snooze_until = str(u.get("snoozed_until") or "")
        if snooze_until and snooze_until >= today_str:
            snoozed_blocks.append({
                "action_key": "decide-education-video-weekly-launch",
                "reason": f"snoozed by Owner until {snooze_until}",
            })
        else:
            raw_candidates.append({
                "action_key": "decide-education-video-weekly-launch",
                "priority_score": 72,
                "goal": "followers",
                "property": "owner-personal",
                "destination": "Discord Content Admin Agent thread",
                "suggestion": f"Load or retire {u['label']} ({u['schedule']}), which is built in the vault but not scheduled.",
                "action_line": "Load or retire the unscheduled content job today.",
                "why_line": "The job is built but cannot deliver content until it is loaded.",
                "copy_block": "Reply Load to activate the scheduled draft job, or Retire to archive its plist.",
                "link": DASHBOARD_URL,
                "premises": [
                    {
                        "claim": f"{u['label']} exists in vault launchagents and is absent from live launchctl",
                        "source": f"state/runs/{today_str}/snapshot.json (unloaded_built_plists)",
                        "holds": True,
                    },
                ],
            })

    accepted: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = list(snoozed_blocks)

    expires_at = (dt.date.fromisoformat(today_str) + dt.timedelta(days=2)).isoformat()
    for c in raw_candidates:
        if c["action_key"] in suppressed_keys:
            blocked.append({"action_key": c["action_key"], "reason": "anti-repeat: previously ignored or declined with no changed facts"})
            continue
        verdict, why = premise_verdict(c)
        c["premise_verdict"] = verdict
        c["premise_reason"] = why
        c["action_fingerprint"] = action_fingerprint(c["action_key"], c["destination"], c["suggestion"])
        c["expires_at"] = expires_at
        if verdict == "pass":
            accepted.append(c)
        else:
            blocked.append({"action_key": c["action_key"], "reason": why})

    accepted.sort(key=lambda x: -int(x.get("priority_score", 0)))
    return accepted, blocked


def format_push_message(winner: dict[str, Any] | None) -> str:
    """Format a single ranked move that satisfies x_System/Scripts/push_gate.py caps."""
    if not winner:
        return ""
    lines = [
        f"**{winner['action_line']}** {winner['why_line']}",
        "--------",
        winner["copy_block"],
        "--------",
        f"Command dashboard: {winner['link']}",
    ]
    return "\n".join(lines).replace("\u2014", "-")


def run_control_loop(
    today: dt.date | None = None,
    state_dir: Path = STATE_DIR,
    write: bool = True,
) -> dict[str, Any]:
    today = today or dt.datetime.now(ET).date()
    today_str = today.isoformat()
    run_dir = state_dir / "runs" / today_str
    snapshot_path = run_dir / "snapshot.json"
    snapshot = read_json(snapshot_path)

    if snapshot is None:
        return {
            "schema": SCHEMA,
            "date": today_str,
            "status": "repair_needed",
            "repairs": [{"kind": "missing_snapshot", "target": str(snapshot_path), "repair": "Run collect_streams.py first."}],
            "post_required": False,
        }

    prior_health = read_json(state_dir / "source-health.json", {"sources": {}, "streams": {}})
    experiments_rows = read_jsonl(state_dir / "experiments.jsonl")
    moves_rows = read_jsonl(state_dir / "moves.jsonl")

    new_health, repairs = update_health(snapshot, prior_health, today_str)
    exp_audit = audit_experiments(experiments_rows, today)
    accepted_moves, blocked_moves = build_candidate_moves(snapshot, repairs, exp_audit, moves_rows, today_str)

    winner = accepted_moves[0] if accepted_moves else None
    push_text = format_push_message(winner)
    post_required = winner is not None

    status = "healthy"
    if repairs or exp_audit["contract_gaps"] or exp_audit["measurement_debt"] or exp_audit["confound_blocks"]:
        status = "repair_needed"

    # Build premise_gate.py compatible JSON payload
    premises_payload = {
        "date": today_str,
        "suggestions": [
            {
                "suggestion": m["suggestion"],
                "action_key": m["action_key"],
                "action_fingerprint": m["action_fingerprint"],
                "premises": m["premises"],
            }
            for m in accepted_moves
        ],
    }

    result = {
        "schema": SCHEMA,
        "date": today_str,
        "status": status,
        "post_required": post_required,
        "repairs": repairs,
        "experiments": exp_audit,
        "ranked_moves": accepted_moves,
        "blocked_moves": blocked_moves,
        "selected_move": winner,
        "push_draft": push_text,
        "analytics_unavailable_count": ((snapshot.get("subsystems") or {}).get("personal_content") or {}).get("blocked_analytics_count", 0),
    }

    if write:
        run_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "source-health.json").write_text(json.dumps(new_health, indent=2) + "\n")
        (run_dir / "control-loop.json").write_text(json.dumps(result, indent=2) + "\n")
        (run_dir / "premises.json").write_text(json.dumps(premises_payload, indent=2) + "\n")
        (run_dir / "push-draft.txt").write_text(push_text + ("\n" if push_text else ""))

    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the Content Admin self-healing and learning control loop.")
    ap.add_argument("--date", default=dt.datetime.now(ET).date().isoformat())
    ap.add_argument("--state-dir", type=Path, default=STATE_DIR)
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()
    res = run_control_loop(
        today=dt.date.fromisoformat(args.date),
        state_dir=args.state_dir,
        write=not args.no_write,
    )
    print(json.dumps({
        "date": res["date"],
        "status": res["status"],
        "post_required": res["post_required"],
        "repairs": len(res.get("repairs") or []),
        "ranked_moves": len(res.get("ranked_moves") or []),
        "selected_action_key": (res.get("selected_move") or {}).get("action_key"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
