#!/usr/bin/env python3
"""Open a public web page in a hidden browser, read only: prints its text and saves a picture to look at.
Usage: look.py URL [--phone]"""
import hashlib
import sys
import tempfile
from pathlib import Path

VENV = Path.home() / ".local/share/harness/venv/bin/python"


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else ""
    if not url.startswith(("https://", "http://")):
        print("give one web address")
        return 2
    from playwright.sync_api import sync_playwright
    out = Path(tempfile.gettempdir()) / ("look-" + hashlib.sha1(url.encode()).hexdigest()[:10] + ".png")
    size = {"width": 390, "height": 844} if "--phone" in sys.argv else {"width": 1280, "height": 900}
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport=size)
        # Reading only: nothing is ever submitted from here.
        page.route("**/*", lambda r: r.continue_() if r.request.method in ("GET", "HEAD") else r.abort())
        resp = page.goto(url, timeout=25000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=4000)
        except Exception:
            pass  # a page that never goes quiet is still readable
        page.screenshot(path=str(out))
        print(f"status {resp.status if resp else '?'} | ended at {page.url} | title: {page.title()} | picture: {out}")
        print(page.inner_text("body")[:9000])
        b.close()
    return 0


if __name__ == "__main__":
    if Path(sys.executable).resolve() != VENV.resolve() and VENV.exists() and "playwright" not in sys.modules:
        try:
            import playwright  # noqa: F401
        except ImportError:
            import os
            os.execv(str(VENV), [str(VENV), *sys.argv])
    sys.exit(main())
