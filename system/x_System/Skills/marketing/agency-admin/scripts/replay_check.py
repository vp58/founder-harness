#!/usr/bin/env python3
"""Score the agency detector against an answer key built from records it never reads.

Reads the verdict ledger (~/.cache/harness/agency-admin/counterparties.json, written by
detect_counterparties.py) and state/replay_truth.json (build_answer_key.py: the books, vault
notes, task files, the register and the GTM ledger). For each answer-key agency:
  caught      its own entry (address, domain or name) is marked agency or unsure
  mentioned   no entry of its own, but named inside a flagged entry; NOT counted as caught
  MISSED      its own entry is marked "not", or only a "not" entry names it
  not judged  its own entry exists and the judge could not read it
  unseen      no source the detector reads holds it in the window
Only "caught" counts as caught. Exit 1 when anything is MISSED or not judged.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

STATE = Path(__file__).resolve().parent.parent / "state"
LEDGER = Path.home() / ".cache/harness/agency-admin/counterparties.json"


def word(tok: str) -> re.Pattern:
    """Whole words only: "form" must not match "forming"."""
    return re.compile(r"(?<![a-z0-9])" + re.escape(tok.lower()) + r"(?![a-z0-9])")


def squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def main() -> int:
    cps = json.loads(LEDGER.read_text())["counterparties"]
    truth = json.loads((STATE / "replay_truth.json").read_text())["entries"]
    ident = {k: " ".join([k.replace("-", " "), k] + e.get("names", [])).lower() for k, e in cps.items()}
    parts = {k: {squash(n) for n in e.get("names", [])} | {squash(p) for p in re.split(r"[@.:]", k)} | {squash(k.split("@")[-1])}
             for k, e in cps.items()}
    text = {k: " ".join(e.get("evidence", [])).lower() for k, e in cps.items()}
    rows = []
    for t in truth:
        pats = [word(x) for x in t["tokens"]]
        sq = {squash(x) for x in t["tokens"]} | {squash(re.sub(r"\.[a-z]{2,8}$", "", x)) for x in t["tokens"]}
        sq = {x for x in sq if len(x) >= 5}
        own = [k for k in cps if sq & parts[k] or any(p.search(ident[k]) for p in pats)]
        named = [k for k in cps if k not in own and any(p.search(text[k]) for p in pats)]
        good = [k for k in own if cps[k]["verdict"] in ("agency", "unsure") and not cps[k].get("failed")]
        if good:
            status = "caught"
        elif any(cps[k].get("failed") for k in own):
            status = "not judged"
        elif own:
            status = "MISSED"
        elif any(cps[k]["verdict"] in ("agency", "unsure") for k in named):
            status = "mentioned"
        else:
            status = "MISSED" if named else "unseen"
        show = (good or own or named)[:3]
        rows.append({"name": t["name"], "status": status, "key_from": t["from"], "last": t.get("last", ""),
                     "matches": [{"key": k, "verdict": cps[k]["verdict"], "in_register": cps[k].get("in_register", ""),
                                  "what": cps[k].get("what", "")} for k in show]})
    order = ("caught", "mentioned", "MISSED", "not judged", "unseen")
    summary = {s: sum(r["status"] == s for r in rows) for s in order}
    print(json.dumps({"summary": summary, "answer_key_size": len(truth),
                      "sure": sum(any(m["verdict"] == "agency" for m in r["matches"]) for r in rows if r["status"] == "caught"),
                      "rows": sorted(rows, key=lambda r: -order.index(r["status"]))}, indent=1, ensure_ascii=False))
    return 1 if summary["MISSED"] or summary["not judged"] else 0


if __name__ == "__main__":
    sys.exit(main())
