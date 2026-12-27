#!/usr/bin/env python3
"""Audit the daily SEO agent's repair and learning loop.

This local control-plane check never changes a website, queue, or external system.
It reads collector artifacts and the action ledger, maintains source failure
streaks, and writes a machine-readable list of repairs and learning debt.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
STATE_ROOT = VAULT / "x_System/Assistant/seo/daily-agent"
RUNS_ROOT = STATE_ROOT / "runs"
LEDGER = STATE_ROOT / "ledger.jsonl"
HEALTH = STATE_ROOT / "source-health.json"
EXPECTED_SITES = ("yourco", "site-b", "site-c")
EXPECTED_SOURCES = ("gsc", "ga4", "ahrefs", "aio", "tech")
AI_SOURCES = ("google_ai", "ai_contacts", "ai_answers", "ai_sources")
SITE_SOURCES = {"ps": ("leads", "search_contacts", *AI_SOURCES), "site-b": ("google_ai",), "site-c": ("google_ai",)}  # sources only one site has
LEADS_START = dt.date(2026, 12, 23)
CONTACTS_START = dt.date(2026, 12, 24)
AI_START = dt.date(2026, 12, 25)
SPLIT_START = dt.date(2026, 12, 26)
PRIME_START = dt.date(2026, 12, 28)
SCHEMA = "seo-control-loop/v1"
SCHEMA_START = dt.date(2026, 12, 21)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        lines = path.read_text().splitlines()
    except FileNotFoundError:
        return rows
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            rows.append({"_invalid_line": number, "_error": str(exc)})
            continue
        rows.append(row)
    return rows


def stable_action_id(row: dict[str, Any]) -> str:
    raw = "|".join(str(row.get(k, "")) for k in ("date", "site", "url", "action"))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def recovery_for(source: str) -> str:
    return {
        "gsc": "retry the site read, then run URL Inspection and the last good Search Console snapshot",
        "ga4": "retry the report, then compare Search Console with the last good Analytics snapshot",
        "ahrefs": "retry once with the local cache, then use Search Console without inventing an Ahrefs value",
        "aio": "use the last good AI answer snapshot with its age stated and repair the snapshot producer",
        "leads": "rerun leads.py; until it returns, report no signup or lead count at all",
        "search_contacts": "rerun search_contacts.py; until it returns, report no contact or demo count at all",
        "google_ai": "rerun ai_visibility.google_ai; until it returns, say the AI answer clicks could not be read",
        "ai_contacts": "rerun search_contacts.trace with source AI; until it returns, report no AI contact count",
        "ai_answers": "rerun ai_visibility.answers; if the tracker stopped, use the last weekly snapshot with its age stated",
        "ai_sources": "check the Claude and Codex routes; earlier answers still stand, with their dates",
        "tech": "repeat the exact page checks at human pace and hold technical conclusions until they return",
    }.get(source, "retry once, use a verified official fallback, and hold unsupported conclusions")


def audit(
    today: dt.date,
    runs_root: Path = RUNS_ROOT,
    ledger_path: Path = LEDGER,
    health_path: Path = HEALTH,
    write: bool = True,
) -> dict[str, Any]:
    run_dir = runs_root / today.isoformat()
    previous = read_json(health_path, {"sources": {}})
    health_sources = previous.get("sources", {})
    repairs: list[dict[str, Any]] = []
    coverage: dict[str, Any] = {}

    for site in EXPECTED_SITES:
        path = run_dir / f"{site}.json"
        data = read_json(path, None)
        if data is None:
            repairs.append({
                "kind": "missing_run_artifact",
                "site": site,
                "repair": f"rerun collect.py --sites {site} and verify {path.name}",
            })
            coverage[site] = {"artifact": "missing", "sources": {}}
            continue

        site_sources: dict[str, Any] = {}
        observed = data.get("_sources", {})
        extra = tuple(x for x in SITE_SOURCES.get(site, ())
                      if today >= (AI_START if x in AI_SOURCES else CONTACTS_START if x == "search_contacts" else LEADS_START))
        for source in EXPECTED_SOURCES + extra:
            current = observed.get(source, {"ok": False, "error": "source was not attempted"})
            key = f"{site}:{source}"
            old = health_sources.get(key, {})
            ok = bool(current.get("ok"))
            streak = 0 if ok else int(old.get("failure_streak", 0)) + 1
            entry = {
                "ok": ok,
                "failure_streak": streak,
                "last_checked": today.isoformat(),
                "last_error": None if ok else current.get("error", "unknown failure"),
            }
            health_sources[key] = entry
            site_sources[source] = entry
            if not ok:
                repairs.append({
                    "kind": "source_failure",
                    "site": site,
                    "source": source,
                    "failure_streak": streak,
                    "error": entry["last_error"],
                    "repair": recovery_for(source),
                    "hold_after_two": streak >= 2,
                })
        coverage[site] = {"artifact": "present", "sources": site_sources}

    # Report signup counts only when each lead's source is available.
    report = run_dir / "report.md"
    if today >= LEADS_START and report.exists() and "leads.md" not in report.read_text():
        repairs.append({
            "kind": "leads_without_source",
            "site": "yourco",
            "repair": "copy the lead block from leads.md into report.md and link leads.md",
        })

    # Include demo requests alongside trials.
    if today >= CONTACTS_START and report.exists() and "search-contacts.md" not in report.read_text():
        repairs.append({
            "kind": "demo_requests_missing",
            "site": "yourco",
            "repair": "lead report.md and the post with the block from search-contacts.md and link it",
        })

    # Track buyers from AI answers separately to capture those missing from search counts.
    if today >= AI_START and report.exists() and "ai-visibility.md" not in report.read_text():
        repairs.append({
            "kind": "ai_visibility_missing",
            "site": "ps",
            "repair": "copy the block from ai-visibility.md into report.md and the post, add the next action, and link it",
        })

    # Include the weekly PrimeIndexer summary on Mondays.
    if today >= PRIME_START and today.weekday() == 0:
        if not (run_dir / "primeindexer.md").exists():
            repairs.append({"kind": "primeindexer_missing", "site": "all",
                            "repair": "run primeindexer_weekly.py; if it fails twice, say so in the post and in #errors"})
        elif (run_dir / "discord-post.md").exists() and "PrimeIndexer this week" not in (run_dir / "discord-post.md").read_text():
            repairs.append({"kind": "primeindexer_not_in_post", "site": "all",
                            "repair": "end the post with the block from primeindexer.md, word for word"})

    # Never add YourCompany and YourProduct counts together.
    ps = read_json(run_dir / "ps.json", {})
    if today >= SPLIT_START and (ps.get("search_contacts") or ps.get("ai_contacts")):
        import sys
        sys.path.append(str(HERE))
        import search_contacts
        for name in ("report.md", "discord-post.md"):
            if (run_dir / name).exists():
                for problem in search_contacts.mixed((run_dir / name).read_text(), ps.get("search_contacts"), ps.get("ai_contacts")):
                    repairs.append({"kind": "products_mixed", "site": "ps", "file": name, "problem": problem,
                                    "repair": "copy the people block from search-contacts.md word for word, both blocks"})

    rows = read_jsonl(ledger_path)
    measurements = {
        f"{row.get('measurement_for')}:{row.get('window_days')}"
        for row in rows
        if row.get("measurement_for") and row.get("window_days") and row.get("result")
    }
    measurement_debt: list[dict[str, Any]] = []
    contract_gaps: list[dict[str, Any]] = []
    required = (
        "action_id", "producer", "hypothesis", "goal", "baseline",
        "comparison_group", "measure_on", "delivery_proof",
    )

    for row in rows:
        if row.get("_invalid_line"):
            contract_gaps.append({"line": row["_invalid_line"], "missing": ["valid_json"]})
            continue
        if row.get("measurement_for"):
            continue
        try:
            row_date = dt.date.fromisoformat(str(row.get("date")))
        except ValueError:
            continue
        action_id = row.get("action_id") or stable_action_id(row)
        for due_raw in row.get("measure_on") or []:
            try:
                due = dt.date.fromisoformat(str(due_raw))
            except ValueError:
                continue
            window_days = (due - row_date).days
            measurement_key = f"{action_id}:{window_days}"
            if due <= today and measurement_key not in measurements:
                measurement_debt.append({
                    "action_id": action_id,
                    "site": row.get("site"),
                    "url": row.get("url"),
                    "due": due.isoformat(),
                    "window_days": window_days,
                })

        if row_date >= SCHEMA_START:
            missing = [field for field in required if not row.get(field)]
            if row.get("schema") != SCHEMA:
                missing.insert(0, "schema")
            if not row.get("qualified_metric") and not (
                row.get("proxy_metric") and row.get("proxy_reason")
            ):
                missing.append("qualified_metric_or_explained_proxy")
            if missing:
                contract_gaps.append({"action_id": action_id, "missing": missing})

    status = "healthy"
    if repairs or measurement_debt or contract_gaps:
        status = "repair_needed"
    result = {
        "schema": SCHEMA,
        "date": today.isoformat(),
        "status": status,
        "coverage": coverage,
        "repairs": repairs,
        "measurement_debt": measurement_debt,
        "contract_gaps": contract_gaps,
    }

    if write:
        run_dir.mkdir(parents=True, exist_ok=True)
        health_path.write_text(json.dumps({"schema": SCHEMA, "sources": health_sources}, indent=2) + "\n")
        (run_dir / "control-loop.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=dt.date.today().isoformat())
    parser.add_argument("--runs-root", type=Path, default=RUNS_ROOT)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--health", type=Path, default=HEALTH)
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()
    result = audit(
        dt.date.fromisoformat(args.date),
        args.runs_root,
        args.ledger,
        args.health,
        not args.no_write,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
