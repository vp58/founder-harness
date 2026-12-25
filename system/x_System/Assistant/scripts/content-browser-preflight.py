#!/usr/bin/env python3
"""content-browser-preflight.py -- fail loudly if content crons lost the browser.

Content crons (blog / demand / bofu refresh) need the Playwright MCP for
screenshot UAT. When codex is rate-limited the claude fallback backend takes
over. If it launches with a strict empty MCP configuration, the
browser MCP becomes unavailable and UAT degrades to HTTP/HTML. Publishing still
succeeds via that fallback, so the failure was invisible: no crash, just weaker
verification. This preflight makes it VISIBLE.

It checks two real things:
  1. The MCP config the claude content backend will use (AGENT_MCP_CONFIG, or the
     canonical content-mcp.json) actually declares a `playwright` server.
  2. Playwright's Chromium is actually installed on this host.

Exit codes:
  0  browser MCP present in config AND Chromium installed  (OK)
  3  a check failed  (loud, but benign: run-cron.sh treats 3 as benign-warn and
     the content run still proceeds via the HTTP fallback, so this never blocks
     publishing; it just surfaces the degradation instead of hiding it)

Usage:
  python3 content-browser-preflight.py [--config /path/to/mcp.json] [--quiet]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

VAULT = Path(os.environ.get("VAULT", "__HARNESS_HOME__"))
DEFAULT_CONFIG = VAULT / "x_System/Assistant/scripts/content-mcp.json"
PLAYWRIGHT_CACHE = Path.home() / "Library/Caches/ms-playwright"


def config_has_playwright(cfg_path: Path) -> tuple[bool, str]:
    if not cfg_path.exists():
        return False, f"MCP config not found: {cfg_path}"
    try:
        data = json.loads(cfg_path.read_text())
    except Exception as e:
        return False, f"MCP config unparseable ({cfg_path}): {e}"
    servers = data.get("mcpServers", {})
    if "playwright" in servers:
        return True, f"playwright MCP declared in {cfg_path.name}"
    return False, (f"playwright MCP MISSING from {cfg_path.name} "
                   f"(servers: {sorted(servers)})")


def chromium_installed() -> tuple[bool, str]:
    if not PLAYWRIGHT_CACHE.exists():
        return False, f"Playwright browser cache not found: {PLAYWRIGHT_CACHE}"
    hits = sorted(p.name for p in PLAYWRIGHT_CACHE.glob("chromium*"))
    if hits:
        return True, f"Chromium installed: {', '.join(hits)}"
    return False, f"no chromium build under {PLAYWRIGHT_CACHE}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.environ.get("AGENT_MCP_CONFIG"))
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    cfg = Path(args.config) if args.config else DEFAULT_CONFIG

    ok_cfg, msg_cfg = config_has_playwright(cfg)
    ok_chrome, msg_chrome = chromium_installed()
    ok = ok_cfg and ok_chrome

    if ok and not args.quiet:
        print(f"content-browser-preflight OK: {msg_cfg}; {msg_chrome}")
    if not ok:
        # Loud on stderr so run-cron.sh captures it and it lands in the log.
        print("content-browser-preflight FAIL (screenshot UAT will degrade to "
              "HTTP/HTML fallback):", file=sys.stderr)
        if not ok_cfg:
            print(f"  - {msg_cfg}", file=sys.stderr)
        if not ok_chrome:
            print(f"  - {msg_chrome}", file=sys.stderr)
    return 0 if ok else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
