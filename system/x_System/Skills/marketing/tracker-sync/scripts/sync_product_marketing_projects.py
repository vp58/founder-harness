#!/usr/bin/env python3
"""YourProduct Marketing Projects tracker sync (vault -> Sheet, one-way, drift-flagging).

Reconciles vault task files (project: YourProduct Marketing Projects*) with the shared
Google Sheet "YourProduct Marketing Projects" (Tracker tab).

Safety model (P0):
- NEVER deletes or reorders Sheet rows.
- Only writes: column F (Next Action), D (Status, vault-completion only),
  J (Epic), K (Vault Sync, script-owned), and appends NEW rows for new tasks.
- Three-way merge per cell using a local state file: a cell is only updated if
  its current Sheet value equals the value this script last saw/wrote there.
  If the team edited the cell, the script flags drift in column K and the log,
  and does NOT overwrite.
- Row identity is verified before any write: the row's Project cell must match
  the state's recorded project name, else the run aborts (guards against
  inserted/reordered rows).
- Quiet: no Discord/Slack. Output goes to the log file only.
- Idempotent: empty diff writes nothing.
"""

import json
import os
import re
import sys
import time
import subprocess
from datetime import datetime
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
ACTIVE = VAULT / "Efforts/Tasks/Active"
TASKS_ROOT = VAULT / "Efforts/Tasks"
SS = "GOOGLE_FILE_ID"
TAB = "Tracker"
PROJECT_PREFIX = "YourProduct Marketing Projects"
GWS_ENV = {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": "__HOME__/.config/gws-work"}
STATE_FILE = Path.home() / "Library/Application Support/harness/product-marketing-tracker-sync-state.json"
LOG_FILE = Path.home() / "Library/Logs/harness/product-marketing-tracker-sync.log"
THREAD_LINK = "https://link.example/removed"
PACE_SEC = 1.0  # sleep between write calls

COL = {"project": 0, "entity": 1, "category": 2, "status": 3, "owner": 4,
       "next_action": 5, "due": 6, "source": 7, "notes": 8, "epic": 9, "sync": 10}


def log(msg):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")
    print(line)


def gws(args, body=None):
    cmd = ["__HARNESS_HOME__/x_System/Scripts/gws"] + args
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    cmd += ["--format", "json"]
    env = dict(os.environ)
    env.update(GWS_ENV)
    out = subprocess.run(cmd, capture_output=True, text=True, env=env)
    raw = out.stdout
    i = raw.find("{")
    data = json.loads(raw[i:]) if i >= 0 else {}
    if out.returncode != 0 or "error" in data:
        raise RuntimeError(f"gws failed: {args[:4]} rc={out.returncode} {json.dumps(data)[:300]}")
    return data


def read_sheet():
    d = gws(["sheets", "spreadsheets", "values", "get",
             "--params", json.dumps({"spreadsheetId": SS, "range": f"{TAB}!A1:K500"})])
    return d.get("values", [])


DRY_RUN = "--dry-run" in sys.argv


def write_cell(row, col_letter, value):
    if DRY_RUN:
        log(f"DRY-RUN: would write {TAB}!{col_letter}{row} = {value!r}")
        return
    rng = f"{TAB}!{col_letter}{row}:{col_letter}{row}"
    gws(["sheets", "spreadsheets", "values", "update",
         "--params", json.dumps({"spreadsheetId": SS, "range": rng, "valueInputOption": "RAW"})],
        body={"range": rng, "majorDimension": "ROWS", "values": [[value]]})
    time.sleep(PACE_SEC)


def write_row(row, values9to11):
    if DRY_RUN:
        log(f"DRY-RUN: would append row {row}: {values9to11[0]!r}")
        return
    rng = f"{TAB}!A{row}:K{row}"
    gws(["sheets", "spreadsheets", "values", "update",
         "--params", json.dumps({"spreadsheetId": SS, "range": rng, "valueInputOption": "RAW"})],
        body={"range": rng, "majorDimension": "ROWS", "values": [values9to11]})
    time.sleep(PACE_SEC)


def parse_frontmatter(path):
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    import yaml  # hard requirement: fail the run loudly rather than misread frontmatter
    try:
        fm = yaml.safe_load(m.group(1)) or {}
        return fm if isinstance(fm, dict) else {}
    except yaml.YAMLError:
        return {}


# YourProduct-only scope: the board holds YourProduct and YourProduct-adjacent
# projects only. No pure company-level marketing work, and none of the owner's
# personal projects unless YourProduct-specific. Non-YourProduct rows live on the
# Route non-product marketing to the configured separate tab.
NON_PRODUCT_ENTITIES = {"yourcompany", "yourco", "site-b", "personal"}


def is_product_scoped(fm, path):
    """True if the task belongs on the YourProduct-only board."""
    if "Efforts/Personal" in str(path):
        return False
    entity = str(fm.get("entity") or "YourProduct").strip().lower()
    if entity in NON_PRODUCT_ENTITIES:
        # allow explicit YourProduct-adjacent tagging to override (tags or entity)
        tags = str(fm.get("tags") or "").lower()
        return "product-adjacent" in tags or "product-adjacent" in entity
    return True


def find_marketing_tasks():
    """Task files under Efforts/Tasks whose project starts with the prefix, YourProduct-scoped only."""
    tasks = {}
    for p in TASKS_ROOT.rglob("*.md"):
        if not p.is_file():
            continue
        fm = parse_frontmatter(p)
        proj = str(fm.get("project") or "")
        if proj.startswith(PROJECT_PREFIX):
            if not is_product_scoped(fm, p):
                log(f"skip non-YourProduct task (board is YourProduct-only): {p.name}")
                continue
            tasks[p.name] = {"path": p, "fm": fm,
                             "in_active": ACTIVE in p.parents,
                             "epic": proj.split("/", 1)[1].strip() if "/" in proj else ""}
    return tasks


def cell(rows, r, c):
    row = rows[r - 1] if r - 1 < len(rows) else []
    return row[c] if c < len(row) else ""


def main():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {"rows": {}}
    rows = read_sheet()
    n_rows = len(rows)
    tasks = find_marketing_tasks()
    updates = drift = appended = 0
    log(f"run start: sheet rows={n_rows - 1}, tracked tasks in state={len(state['rows'])}, vault marketing tasks={len(tasks)}")

    # 1) reconcile tracked rows
    for fname, rec in sorted(state["rows"].items()):
        r = rec["row"]
        sheet_project = cell(rows, r, COL["project"])
        if sheet_project != rec["project"]:
            log(f"ABORT-ROW: row {r} project mismatch (expected '{rec['project']}', found '{sheet_project}'). Rows may have moved; not writing this row.")
            drift += 1
            continue
        task = tasks.get(fname)
        flags = []

        if task is None or not task["in_active"]:
            # vault task left Active/ (done/archived) or file gone
            desired_status = "Done (vault)" if task is not None else None
            cur_status = cell(rows, r, COL["status"])
            if desired_status and cur_status not in ("Done (vault)",):
                if cur_status == rec.get("last_status", cur_status):
                    write_cell(r, "D", desired_status)
                    rec["last_status"] = desired_status
                    updates += 1
                    log(f"row {r}: status -> Done (vault) ({fname} left Active/)")
                else:
                    flags.append(f"vault task completed but Status was team-edited to '{cur_status}'")
            elif task is None:
                flags.append("vault task file not found (moved or deleted); please reconcile")
        else:
            fm = task["fm"]
            # Next Action (col F), 3-way guarded
            desired_na = " ".join(str(fm.get("next_action") or "").split())
            cur_na = cell(rows, r, COL["next_action"])
            last_na = rec.get("last_next_action", "")
            if desired_na and desired_na != cur_na:
                if cur_na == last_na:
                    write_cell(r, "F", desired_na)
                    rec["last_next_action"] = desired_na
                    updates += 1
                    log(f"row {r}: next action updated from vault")
                else:
                    flags.append("Next Action differs from vault (team edit kept)")
                    drift += 1
            elif desired_na == cur_na:
                rec["last_next_action"] = cur_na
            # Epic (col J), 3-way guarded
            desired_epic = task["epic"]
            cur_epic = cell(rows, r, COL["epic"])
            last_epic = rec.get("last_epic", cur_epic)
            if desired_epic and desired_epic != cur_epic:
                if cur_epic == last_epic:
                    write_cell(r, "J", desired_epic)
                    rec["last_epic"] = desired_epic
                    updates += 1
                    log(f"row {r}: epic -> {desired_epic}")
                else:
                    flags.append("Epic differs from vault (team edit kept)")
                    drift += 1
            else:
                rec["last_epic"] = cur_epic
            rec["last_status"] = cell(rows, r, COL["status"])

        if flags:
            flag_text = f"DRIFT {now}: " + "; ".join(flags)
            if cell(rows, r, COL["sync"]) != flag_text:
                write_cell(r, "K", flag_text)
            log(f"row {r} drift: {'; '.join(flags)}")

    # 2) new-task detection: vault task with the project prefix not yet in state
    next_row = n_rows + 1
    for fname, task in sorted(tasks.items()):
        if fname in state["rows"] or not task["in_active"]:
            continue
        fm = task["fm"]
        title = Path(fname).stem
        na = " ".join(str(fm.get("next_action") or "").split())
        epic = task["epic"] or "Misc"
        vault_rel = str(task["path"].relative_to(VAULT))
        new_vals = [title, "YourProduct", epic, "In progress", str(fm.get("owner") or "Owner"),
                    na or "-", str(fm.get("due") or "-") or "-",
                    f"Vault task {vault_rel}; auto-added by tracker-sync; #chat thread {THREAD_LINK}",
                    " ".join(str(fm.get("context") or "").split())[:300],
                    epic, f"auto-added {now}"]
        write_row(next_row, new_vals)
        state["rows"][fname] = {"row": next_row, "project": title,
                                "last_next_action": na or "-", "last_epic": epic,
                                "last_status": "In progress"}
        log(f"NEW row {next_row}: {title} (epic {epic})")
        appended += 1
        next_row += 1

    if not DRY_RUN:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, indent=1))
    log(f"run done: rows checked={len(state['rows'])}, updates={updates}, new rows={appended}, drift flags={drift}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"ERROR: {e}")
        sys.exit(1)
