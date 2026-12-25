#!/usr/bin/env python3
"""Read-only SQL against the YourCompany warehouse through Metabase (SELECT only)."""
import json, re, subprocess, sys, urllib.request
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
URL = "https://your-service.metabaseapp.com/api/dataset"


def query(sql, timeout=60):
    if not re.match(r"\s*(select|with)\b", sql, re.I):
        raise ValueError("warehouse.query accepts SELECT/WITH only")
    if ";" in sql or re.search(r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|call|copy)\b", sql, re.I):
        raise ValueError("warehouse.query accepts one read-only statement")
    key = subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), "metabase-api-key"],
                         capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout.strip()
    if not key:
        raise RuntimeError("metabase-api-key could not be read")
    # Metabase caps rows at 2,000 unless told otherwise; it reports errors inside a 200/202.
    body = json.dumps({"database": 3, "type": "native", "native": {"query": sql},
                       "constraints": {"max-results": 100000, "max-results-bare-rows": 100000}}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json", "x-api-key": key})
    d = json.load(urllib.request.urlopen(req, timeout=timeout))
    if d.get("error"):
        raise RuntimeError("warehouse: " + str(d["error"])[:400])
    cols = [c["name"].lower() for c in d["data"]["cols"]]
    return [dict(zip(cols, r)) for r in d["data"]["rows"]]


if __name__ == "__main__":
    for row in query(sys.stdin.read()):
        print(json.dumps(row, default=str))
