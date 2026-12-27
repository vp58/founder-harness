#!/usr/bin/env python3
"""
Re-runnable audit orchestrator for YourCompany demand pages.

Pulls the 360 demand pages via WP REST API, then sequences the existing audit scripts.

The GSC and Ahrefs data pulls happen via MCP tools from a Claude session (the MCP
servers are only callable from inside Claude, not from a standalone script). When
this orchestrator detects that gsc_raw.csv or ahrefs_raw.csv are missing or stale,
it prints the exact MCP calls a Claude session needs to make and pauses.

Usage:
    python3 audit_demand_pages.py              # run today
    python3 audit_demand_pages.py 2026-07-01   # run for a specific date label

Output goes to:
    Efforts/YourCompany/Marketing/Demand/audit-YYYY-MM-DD/

That directory will contain:
    pages.json              source of truth: 360 demand pages from WP
    raw/gsc_raw.csv         GSC pulls (concatenated, populated by Claude session)
    raw/ahrefs_raw.csv      Ahrefs pulls (concatenated, populated by Claude session)
    gsc_pages.csv/.json     filtered to demand pages only
    ahrefs_pages.csv/.json  filtered to demand pages only
    top_100.csv             ranked composite score
    top_30.csv              top 30 with intersection rule
    top_30_audit.json       per-page structural patterns + aggregated medians
    report.md               human-readable summary
"""
import sys
import json
import subprocess
import datetime
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent

# Determine audit date
date_arg = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
AUDIT = VAULT / "Efforts" / "YourCompany" / "Marketing" / "Demand" / f"audit-{date_arg}"
AUDIT.mkdir(parents=True, exist_ok=True)
(AUDIT / "raw").mkdir(exist_ok=True)
(AUDIT / "scripts").mkdir(exist_ok=True)

print(f"=== YourCompany Demand Page Audit, {date_arg} ===")
print(f"Audit directory: {AUDIT}\n")

# Stage 1: inventory pages.json via WP REST API
def stage_inventory():
    if (AUDIT / "pages.json").exists():
        print("[stage 1] pages.json exists, skipping inventory")
        return
    print("[stage 1] inventorying 360 demand pages via WP REST API...")
    cmd = ["python3", str(SCRIPTS_DIR / "build_pages.py"), str(AUDIT / "pages.json")]
    subprocess.run(cmd, check=True)
    print(f"           wrote {AUDIT / 'pages.json'}\n")

# Stage 2: check raw data exists; if not, print the MCP calls needed
def stage_check_raw_data():
    gsc = AUDIT / "raw" / "gsc_raw.csv"
    ah = AUDIT / "raw" / "ahrefs_raw.csv"
    if gsc.exists() and ah.exists():
        print("[stage 2] raw GSC and Ahrefs CSVs present, proceeding")
        return True
    print("[stage 2] raw data missing. From a Claude session, paginate the following MCP tools")
    print("           and concatenate results into the listed files:\n")
    if not gsc.exists():
        print(f"  Need: {gsc}")
        print("  Tool: mcp__00000000-0000-4000-8000-532933618378__gsc-pages")
        print("  Args: project_id=<project_id>, date_from=<90d ago>, date_to=<today>, limit=25, output=csv")
        print("  Pagination: where={'and':[{'field':'clicks','is':['gt',0]},{'field':'clicks','is':['lt',N]}]} where N is the lowest clicks seen so far")
        print("  Stop when: lowest clicks reaches 1, or you have ~150 rows\n")
    if not ah.exists():
        print(f"  Need: {ah}")
        print("  Tool: mcp__00000000-0000-4000-8000-532933618378__site-explorer-top-pages")
        print("  Args: target=company.example, mode=subdomains, protocol=https, date=<today>, country=us, limit=25, output=csv")
        print("        select=url,sum_traffic,top_keyword,top_keyword_volume,top_keyword_best_position,keywords,ur,referring_domains")
        print("  Pagination: where={'and':[{'field':'sum_traffic','is':['lte',N]}]} where N is the lowest traffic seen so far")
        print("  Stop when: lowest sum_traffic reaches 0, or you have ~150 rows\n")
    print("After populating the raw files, re-run this script.")
    return False

import os

def _run(cmd):
    env = {**os.environ, "AUDIT_DIR": str(AUDIT)}
    subprocess.run(cmd, check=True, env=env)

# Stage 3: rank
def stage_rank():
    print("[stage 3] joining + ranking via rank.py...")
    _run(["python3", str(SCRIPTS_DIR / "rank.py")])
    print(f"           wrote {AUDIT / 'top_100.csv'}, {AUDIT / 'top_30.csv'}\n")

# Stage 4: audit top 30 structural patterns
def stage_audit_top_30():
    print("[stage 4] auditing top 30 structural patterns via audit_top_30.py...")
    _run(["python3", str(SCRIPTS_DIR / "audit_top_30.py")])
    print(f"           wrote {AUDIT / 'top_30_audit.json'}\n")

# Stage 5: build report
def stage_report():
    print("[stage 5] generating report.md via build_report.py...")
    _run(["python3", str(SCRIPTS_DIR / "build_report.py")])
    print(f"           wrote {AUDIT / 'report.md'}\n")

# Stage 6: refresh PLAYBOOK.md from this audit
def stage_refresh_playbook():
    print("[stage 6] PLAYBOOK.md refresh is a manual step today.")
    print("           Open report.md and top_30_audit.json from this audit, then update")
    print(f"           {SKILL_DIR / 'PLAYBOOK.md'}")
    print("           with the latest medians, top 30 list, and observations.\n")

def main():
    stage_inventory()
    if not stage_check_raw_data():
        return
    stage_rank()
    stage_audit_top_30()
    stage_report()
    stage_refresh_playbook()
    print("=== Audit complete ===")

if __name__ == "__main__":
    main()
