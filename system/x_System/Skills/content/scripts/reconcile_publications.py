#!/usr/bin/env python3
"""Read-only reconciliation between the content ledger and publication artifacts."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MASTER = ROOT / "x_System" / "Assistant" / "content" / "_master.md"
DEFAULT_ROOTS = [
    ROOT / "Efforts" / "Work" / "Create" / "linkedin",
    ROOT / "Efforts" / "Work" / "Create" / "tweet",
    ROOT / "Efforts" / "Work" / "Create" / "twitter-thread",
    ROOT / "Efforts" / "Personal" / "Brand" / "Social Media",
]
URL_RE = re.compile(r"https://(?:www\.)?(?:linkedin\.com/(?:feed/update|posts)/\S+|x\.com/[^\s|]+/status/\d+|twitter\.com/[^\s|]+/status/\d+|youtube\.com/watch\?v=[^\s|]+|youtu\.be/[^\s|]+)")


def clean_url(url: str) -> str:
    return url.rstrip(".,)'\"]")


def ledger_urls(master: Path) -> set[str]:
    return {clean_url(value) for value in URL_RE.findall(master.read_text(errors="ignore"))}


def artifact_urls(roots: list[Path]) -> list[dict]:
    found=[]
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*.md"):
            text=path.read_text(errors="ignore")
            is_live=bool(re.search(r"(?im)^(?:status:\s*(?:live|published)|published:\s*true)\b",text))
            if not is_live:
                continue
            for url in URL_RE.findall(text):
                try:
                    artifact=str(path.relative_to(ROOT))
                except ValueError:
                    artifact=str(path)
                found.append({"url":clean_url(url),"artifact":artifact})
    return found


def reconcile(master: Path, roots: list[Path]) -> dict:
    ledger=ledger_urls(master)
    artifacts=artifact_urls(roots)
    missing=[]
    seen=set()
    for item in artifacts:
        if item["url"] not in ledger and item["url"] not in seen:
            missing.append(item); seen.add(item["url"])
    return {"ledger_urls":len(ledger),"artifact_urls":len({x['url'] for x in artifacts}),
            "missing_count":len(missing),"missing":missing}


def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--master",type=Path,default=MASTER)
    parser.add_argument("--root",action="append",type=Path)
    args=parser.parse_args()
    result=reconcile(args.master,args.root or DEFAULT_ROOTS)
    print(json.dumps(result,indent=2))
    return 1 if result["missing_count"] else 0


if __name__=="__main__": raise SystemExit(main())
