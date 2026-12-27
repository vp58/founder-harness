#!/usr/bin/env python3
"""Write YourCompany page-performance summaries back to the master sheet."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from page_performance_lib import DEFAULT_SHEET_ID, PERF_FIELDS


GWS_CONFIG_DIR = os.path.expanduser("~/.config/gws-work")
# Use the reviewed Google route to protect sign-in files.
GWS_ACCT = str(Path(__file__).resolve().parents[6] / "Scripts/gws-acct")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-json", required=True)
    parser.add_argument("--sheet-id", default=DEFAULT_SHEET_ID)
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args()


def gws_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = GWS_CONFIG_DIR
    return env


def col_letter(index_zero_based: int) -> str:
    n = index_zero_based + 1
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def gws_read(sheet_id: str, rng: str) -> list[list[str]]:
    proc = subprocess.run(
        [GWS_ACCT, "work", "sheets", "spreadsheets", "values", "get", "--params",
         json.dumps({"spreadsheetId": sheet_id, "range": rng})],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws-acct sheets read failed: {proc.stderr.strip()}")
    body = proc.stdout
    start = body.find("{")
    if start < 0:
        raise SystemExit(f"gws-acct sheets read produced no JSON: {body[:300]}")
    return json.loads(body[start:]).get("values", [])


def gws_update(sheet_id: str, rng: str, values: list[list[str]]) -> None:
    params = json.dumps(
        {
            "spreadsheetId": sheet_id,
            "range": rng,
            "valueInputOption": "USER_ENTERED",
        }
    )
    body = json.dumps({"values": values})
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/gws", "sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
        capture_output=True,
        text=True,
        env=gws_env(),
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws values update failed: {proc.stderr.strip()}")


def ensure_headers(headers: list[str]) -> list[str]:
    merged = list(headers)
    for field in PERF_FIELDS:
        if field not in merged:
            merged.append(field)
    return merged


def merge_row(headers: list[str], values: list[str], update: dict[str, str]) -> list[str]:
    row = list(values) + [""] * (len(headers) - len(values))
    index = {header: idx for idx, header in enumerate(headers)}
    for key, value in update.items():
        if key in index:
            row[index[key]] = value
    return row


def main() -> int:
    args = parse_args()
    payload = json.loads(Path(args.input_json).read_text())
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in payload["results"]:
        grouped.setdefault(item["target"]["tab"], []).append(item)

    dry_run_summary: list[dict[str, Any]] = []
    for tab, tab_results in grouped.items():
        rows = gws_read(args.sheet_id, f"{tab}!1:2000")
        if not rows:
            raise SystemExit(f"Sheet tab is empty: {tab}")
        original_headers = rows[0]
        headers = ensure_headers(original_headers)
        if args.apply and headers != original_headers:
            gws_update(args.sheet_id, f"{tab}!A1:{col_letter(len(headers) - 1)}1", [headers])

        for item in tab_results:
            row_number = item["target"]["row_number"]
            values = rows[row_number - 1] if row_number - 1 < len(rows) else []
            merged = merge_row(headers, values, item["sheet_update"])
            row_range = f"{tab}!A{row_number}:{col_letter(len(headers) - 1)}{row_number}"
            dry_run_summary.append(
                {
                    "tab": tab,
                    "row_number": row_number,
                    "range": row_range,
                    "content_key": item["target"]["row"].get("content_key"),
                    "perf_verdict": item["sheet_update"].get("perf_verdict"),
                }
            )
            if args.apply:
                gws_update(args.sheet_id, row_range, [merged])

    print(json.dumps({"apply": args.apply, "updates": dry_run_summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
