#!/usr/bin/env python3
"""Run YourCompany page-performance analysis for one or more URLs/slugs."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from page_performance_lib import (
    DEFAULT_SHEET_ID,
    build_run_report,
    build_sheet_update,
    resolve_targets,
)


ROOT = Path(__file__).resolve().parents[7]
GOOGLE_HELPER = ROOT / "x_System/Skills/utilities/api/google-search-performance/scripts/fetch_page_metrics.py"
AHREFS_HELPER = ROOT / "x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/fetch_ahrefs_keywords.py"
REPORT_ROOT = ROOT / "x_System/Assistant/reports/yourcompany-page-performance"
GWS_CONFIG_DIR = os.path.expanduser("~/.config/gws-work")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", help="URL, slug, content key, or WP object ID")
    parser.add_argument("--sheet-id", default=DEFAULT_SHEET_ID)
    parser.add_argument("--apply", action="store_true", help="Write summary fields back to the master sheet")
    return parser.parse_args()


def gws_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = GWS_CONFIG_DIR
    return env


def read_tab(sheet_id: str, tab: str) -> list[list[str]]:
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws", "sheets", "+read", "--spreadsheet", sheet_id, "--range", f"{tab}!1:2000"],
        capture_output=True,
        text=True,
        env=gws_env(),
        timeout=90,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws read failed for {tab}: {proc.stderr.strip()}")
    start = proc.stdout.find("{")
    if start < 0:
        raise SystemExit(f"gws read produced no JSON for {tab}: {proc.stdout[:300]}")
    return json.loads(proc.stdout[start:]).get("values", [])


def fetch_google_metrics(url: str) -> dict:
    proc = subprocess.run(
        ["python3", str(GOOGLE_HELPER), "--url", url],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        timeout=120,
    )
    if proc.returncode != 0:
        raise SystemExit(f"Google metrics fetch failed for {url}: {proc.stderr.strip() or proc.stdout.strip()}")
    return json.loads(proc.stdout)


def fetch_ahrefs_metrics(url: str) -> dict:
    proc = subprocess.run(
        ["python3", str(AHREFS_HELPER), "--url", url],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        timeout=120,
    )
    if proc.returncode != 0:
        return {
            "source": "unavailable",
            "trend": "unknown",
            "note": proc.stderr.strip() or proc.stdout.strip() or "Ahrefs fetch failed.",
        }
    payload = json.loads(proc.stdout)
    summary = payload.get("summary", {})
    summary["source"] = payload.get("source", "ahrefs_api_v3")
    summary["date"] = payload.get("date", "")
    return summary


def canonical_url(row: dict[str, str]) -> str:
    return row.get("published_url") or row.get("canonical_url") or row.get("target_slug") or ""


def upsert_sheet(run_json: Path, apply: bool) -> dict:
    cmd = [
        "python3",
        str(ROOT / "x_System/Skills/marketing/websites/yourcompany/page-performance/scripts/upsert_page_performance.py"),
        "--input-json",
        str(run_json),
    ]
    if apply:
        cmd.append("--apply")
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), timeout=120)
    if proc.returncode != 0:
        raise SystemExit(f"Sheet writeback failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return json.loads(proc.stdout)


def main() -> int:
    args = parse_args()
    rows_by_tab = {
        "Blog Posts": read_tab(args.sheet_id, "Blog Posts"),
        "Demand Pages": read_tab(args.sheet_id, "Demand Pages"),
    }
    matches = resolve_targets(rows_by_tab, args.targets)
    if not matches:
        raise SystemExit(f"No master-sheet row matched: {', '.join(args.targets)}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    report_dir = REPORT_ROOT / datetime.now().strftime("%Y-%m-%d")
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"run-{stamp}.md"
    run_json_path = report_dir / f"run-{stamp}.json"

    results = []
    for match in matches:
        url = canonical_url(match.row)
        google_result = fetch_google_metrics(url)
        ahrefs_summary = fetch_ahrefs_metrics(url)
        sheet_update = build_sheet_update(match, google_result, str(report_path.relative_to(ROOT)), ahrefs_summary)
        results.append(
            {
                "target": {
                    "tab": match.tab,
                    "row_number": match.row_number,
                    "row": match.row,
                },
                "google_result": google_result,
                "ahrefs_summary": ahrefs_summary,
                "sheet_update": sheet_update,
            }
        )

    payload = {"generated_at": datetime.now().isoformat(timespec="seconds"), "results": results}
    run_json_path.write_text(json.dumps(payload, indent=2))
    report_path.write_text(build_run_report(results))
    writeback = upsert_sheet(run_json_path, args.apply)

    print(
        json.dumps(
            {
                "report_path": str(report_path),
                "run_json_path": str(run_json_path),
                "writeback": writeback,
                "results": [
                    {
                        "url": item["google_result"]["url"],
                        "tab": item["target"]["tab"],
                        "row_number": item["target"]["row_number"],
                        "verdict": item["sheet_update"]["perf_verdict"],
                        "summary": item["sheet_update"]["perf_summary"],
                        "index_status": item["sheet_update"]["perf_index_status"],
                        "ga_sessions_30d": item["sheet_update"]["ga_sessions"],
                        "gsc_clicks_30d": item["sheet_update"]["gsc_clicks"],
                        "gsc_impressions_30d": item["sheet_update"]["gsc_impressions"],
                        "gsc_position_30d": item["sheet_update"]["gsc_position"],
                    }
                    for item in results
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
