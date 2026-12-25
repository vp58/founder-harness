#!/usr/bin/env python3
"""List the apps YourProduct has its own built-in connector for, read live from the product code.

Why: an earlier pulse suggested pitching a partner company's CEO first even though YourProduct
already had a built-in integration with them. Cold-pitching executives skips the
existing relationship. A company YourProduct already integrates
with is a partner, so the first contact is its partnerships team.

Source of truth: the YourProduct monorepo (yourcompany/yourproduct, read-only here). The script runs
`git fetch` on the local clone (read-only for the remote) and reads `origin/main`, so the
list is never a hand-kept note. Every non-test `branded-*.ts` file in
apps/backend/src/domain contributes its `displayName` values. `request-access-catalog.ts`
is excluded: those are tiles with no connector behind them.

Usage:
  product_integrations.py                 # JSON list of built-in connector names
  product_integrations.py --check CompanyA  # exit 0 and print the match if YourProduct integrates
Fails closed: if the repo cannot be read, exit 2 with the error (never an empty list).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path.home() / "Websites" / "yourproduct"
DOMAIN_DIR = "apps/backend/src/domain"
# Always-on surfaces and one-click apps that are not in the branded catalog files.
NATIVE = ["Slack", "Microsoft Teams", "Email", "SMS", "Google Workspace (one-click)",
          "Microsoft 365 (one-click)", "GitHub"]


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                          capture_output=True, text=True, timeout=90).stdout


def norm(name: str) -> str:
    name = re.sub(r"\(.*?\)", "", name)
    return re.sub(r"[^a-z0-9]", "", name.lower())


def load() -> dict:
    if not (REPO / ".git").exists():
        raise RuntimeError(f"YourProduct clone missing at {REPO}; clone yourcompany/yourproduct there (read-only use)")
    try:
        git("fetch", "-q", "origin", "main")
    except Exception as exc:  # noqa: BLE001
        print(f"warning: fetch failed, using last fetched origin/main: {exc}", file=sys.stderr)
    files = [f for f in git("ls-tree", "--name-only", f"origin/main:{DOMAIN_DIR}").split()
             if f.startswith("branded-") and f.endswith(".ts") and not f.endswith(".test.ts")]
    names: set[str] = set()
    for f in files:
        src = git("show", f"origin/main:{DOMAIN_DIR}/{f}")
        names.update(m.strip() for m in re.findall(r'displayName:\s*"([^"]+)"', src))
    names.discard("YourProduct")
    clean = sorted({re.sub(r"\s*\(.*?\)\s*", "", n).strip() for n in names})
    commit = git("log", "-1", "--format=%h %cI", "origin/main").strip()
    if not clean:
        raise RuntimeError("no connector names parsed; the catalog format changed")
    return {"source": f"yourcompany/yourproduct origin/main {commit}", "built_in": clean, "native": NATIVE}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", help="company or app name to test")
    a = ap.parse_args()
    try:
        data = load()
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": str(exc)}))
        return 2
    if a.check:
        q = norm(a.check)
        pool = data["built_in"] + data["native"]
        hits = [n for n in pool if q and (q == norm(n) or (len(q) >= 4 and len(norm(n)) >= 4
                                                          and (q in norm(n) or norm(n) in q)))]
        print(json.dumps({"query": a.check, "integrated": bool(hits), "matches": hits, "source": data["source"]}))
        return 0 if hits else 1
    print(json.dumps(data, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
