#!/usr/bin/env python3
"""Batch-evaluate spooled shadow prompts on gpt-oss-120b (JIT, quiet-time).

Every 10th shadowed email gets its prompt spooled by shadow_judge.py. This
script, run manually or at a quiet time, loads the 120B once, replays the
spool, appends ledger rows with model=openai/gpt-oss-120b, then unloads.

Memory discipline: refuses to run if free memory is below 30 percent. Loads
JIT, unloads when done, never leaves the large model resident.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

TRIAGE_DIR = Path("__HARNESS_HOME__/x_System/Assistant/triage")
LEDGER = TRIAGE_DIR / "shadow-judge-ledger.jsonl"
SPOOL_DIR = TRIAGE_DIR / "shadow-120b-spool"
MODEL = "openai/gpt-oss-120b"
URL = "http://localhost:1234/v1/chat/completions"
LMS = os.path.expanduser("~/.lmstudio/bin/lms")

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from shadow_judge import VERDICT_SCHEMA, _append_ledger  # noqa: E402


def free_mem_pct() -> int:
    out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout
    for tok in out.split():
        if tok.endswith("%"):
            try:
                return int(tok.rstrip("%"))
            except ValueError:
                pass
    return 0


def main() -> int:
    # RETIRED: gpt-oss-120b is now the one resident model and the
    # shadow judge runs it live on every email. This pass loaded a second,
    # unnamed copy and then unloaded the shared model, so it is
    # disabled. The spool stays as a replay sample for evaluations.
    print("Batch processing is disabled. Use the configured live shadow judge for comparisons.")
    return 0
    spool = sorted(SPOOL_DIR.glob("*.json")) if SPOOL_DIR.exists() else []
    if not spool:
        print("120B spool empty; nothing to do.")
        return 0
    pct = free_mem_pct()
    if pct < 30:
        print(f"Free memory {pct}% < 30%; refusing to load the 120B now.")
        return 1
    print(f"Loading {MODEL} for {len(spool)} spooled prompts...")
    subprocess.run([LMS, "load", MODEL, "-c", "32768", "--yes"], check=True,
                   capture_output=True, timeout=600)
    try:
        for p in spool:
            try:
                payload = json.loads(p.read_text())
            except Exception:
                p.unlink(missing_ok=True)
                continue
            meta = payload.get("meta", {})
            body = json.dumps({
                "model": MODEL,
                "messages": [{"role": "user", "content": payload.get("prompt", "")}],
                "temperature": 0, "max_tokens": 2500,
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": "verdict", "strict": True, "schema": VERDICT_SCHEMA}},
            }).encode()
            req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
            t0 = time.time()
            row = {
                "mid_hash": p.stem.split("-")[-1],
                "from_domain": str(meta.get("from_email", "")).split("@")[-1][:60],
                "subject": str(meta.get("subject", ""))[:80],
                "prod": {"disposition": meta.get("prod_disposition", ""),
                         "confidence": meta.get("prod_confidence", ""),
                         "agent": meta.get("prod_agent", ""), "source": "llm"},
                "local": {"model": MODEL},
                "batch": True,
            }
            try:
                with urllib.request.urlopen(req, timeout=300) as resp:
                    r = json.load(resp)
                v = json.loads(r["choices"][0]["message"]["content"] or "{}")
                disp = str(v.get("disposition", "")).strip().lower()
                if disp != "archive":
                    disp = "keep"
                conf = str(v.get("confidence", "")).strip().lower()
                pd, pc = str(row["prod"]["disposition"]).lower(), str(row["prod"]["confidence"]).lower()
                row["local"].update({"disposition": disp, "confidence": conf,
                                     "latency_s": round(time.time() - t0, 1)})
                row["agree"] = disp == pd
                row["agree_effective"] = ((disp == "archive" and conf == "high")
                                          == (pd == "archive" and pc == "high"))
                row["dangerous_disagreement"] = (pd == "keep" and disp == "archive" and conf == "high")
                print(f"  {p.name}: prod={pd} local={disp} agree={row['agree']}")
            except Exception as exc:
                row["local"]["error"] = str(exc)[:150]
                row["agree"] = row["agree_effective"] = row["dangerous_disagreement"] = None
                print(f"  {p.name}: ERROR {exc}")
            _append_ledger(row)
            p.unlink(missing_ok=True)
    finally:
        subprocess.run([LMS, "unload", MODEL], capture_output=True, timeout=120)
        print(f"Unloaded {MODEL}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
