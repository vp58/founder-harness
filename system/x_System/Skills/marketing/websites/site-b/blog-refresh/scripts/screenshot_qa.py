#!/usr/bin/env python3
"""Capture a full-page screenshot of a site-b.example post for QA review.

Uses Playwright (headless Chromium). Signs in with the site's
application password, which goes to the site's own address and nowhere else.
A certificate that does not check out stops the run.

Usage:
  python3 screenshot_qa.py --post-id 12345 \\
    --out /tmp/site-b_qa_12345.png \\
    [--width 1440] [--device desktop|tablet|mobile] [--public]

  --public: skip auth and hit the public URL only (works only on published posts)
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from site_b_auth import get_secret

SITE = "https://site-b.example"  # the only address that ever receives the sign-in


def fetch_post_meta(post_id: int, user: str, password: str) -> dict:
    creds = base64.b64encode(f"{user}:{password}".encode()).decode()
    url = f"https://site-b.example/wp-json/wp/v2/posts/{post_id}?context=edit"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Basic {creds}", "User-Agent": "site-b-qa/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read())
    except Exception:
        proc = subprocess.run(
            [
                "curl", "--http1.1", "-sS",
                "--connect-timeout", "10",
                "--max-time", "120",
                "--config", "-",
                url,
            ],
            input=f'header = "Authorization: Basic {creds}"\n',
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)


def screenshot(url: str, out_path: Path, *, width: int, height: int,
               user: str | None = None, password: str | None = None,
               full_page: bool = True, device_scale_factor: int = 2,
               focus_selector: str | None = None) -> dict:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=True, timeout=15000)
        except PlaywrightTimeoutError:
            # System Chrome can hang during headless startup when another local
            # Chrome session owns a stale singleton. The bundled Playwright
            # Chromium is isolated and provides the same screenshot contract.
            browser = p.chromium.launch(headless=True, timeout=30000)
        ctx_kwargs = {
            "viewport": {"width": width, "height": height},
            "device_scale_factor": device_scale_factor,
        }
        if user and password:
            if not url.startswith(SITE + "/"):
                raise ValueError("the sign-in is only ever given to " + SITE)
            ctx_kwargs["http_credentials"] = {"username": user, "password": password, "origin": SITE}
        context = browser.new_context(**ctx_kwargs)
        page = context.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=45000)
        except Exception:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)
        page.evaluate("""async () => {
          const step = Math.max(400, Math.floor(window.innerHeight * 0.75));
          for (let y = 0; y < document.body.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(resolve => setTimeout(resolve, 120));
          }
          window.scrollTo(0, 0);
          await new Promise(resolve => setTimeout(resolve, 500));
        }""")
        if focus_selector:
            locator = page.locator(focus_selector).first
            locator.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
        final_url = page.url
        page.screenshot(path=str(out_path), full_page=full_page)
        # quick page metrics
        metrics = page.evaluate("""() => ({
          title: document.title,
          h1Count: document.querySelectorAll('h1').length,
          imgCount: document.querySelectorAll('img').length,
          imgSrcs: Array.from(document.querySelectorAll('img')).map(i => i.src).slice(0, 30),
          duplicateHero: (() => {
            const srcs = Array.from(document.querySelectorAll('img')).map(i => i.src);
            const counts = {};
            srcs.forEach(s => { counts[s] = (counts[s]||0)+1; });
            return Object.entries(counts).filter(([s,c]) => c > 1 && /-hero/.test(s)).map(([s,c]) => `${c}x ${s}`);
          })(),
        })""")
        browser.close()
    return {"final_url": final_url, **metrics}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-id", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--device", choices=["desktop", "tablet", "mobile"], default=None)
    ap.add_argument(
        "--device-scale-factor",
        type=int,
        choices=(1, 2),
        default=2,
        help="Use 1 for stable very-long-page QA captures; default 2 preserves prior high-DPI output",
    )
    ap.add_argument("--viewport-only", action="store_true",
                    help="Capture only the viewport instead of a long full-page canvas")
    ap.add_argument("--selector",
                    help="Scroll the first matching element into view before capture")
    ap.add_argument("--public", action="store_true",
                    help="Skip auth, use public post URL (only works on published posts)")
    args = ap.parse_args()

    if args.device:
        args.width, args.height = {
            "desktop": (1440, 900),
            "tablet": (768, 1024),
            "mobile": (375, 812),
        }[args.device]

    user = get_secret("site-b-wp-username")
    password = get_secret("site-b-wp-app-password")

    if args.public:
        meta = fetch_post_meta(args.post_id, user, password)
        url = meta.get("link") or f"https://site-b.example/?p={args.post_id}"
        auth_user = auth_pw = None
    else:
        url = f"https://site-b.example/?p={args.post_id}&preview=true"
        auth_user, auth_pw = user, password

    print(f"capturing: {url}")
    print(f"viewport: {args.width}x{args.height}")
    result = screenshot(url, args.out, width=args.width, height=args.height,
                        user=auth_user, password=auth_pw,
                        full_page=not args.viewport_only,
                        device_scale_factor=args.device_scale_factor,
                        focus_selector=args.selector)
    sz = args.out.stat().st_size
    result["out_path"] = str(args.out)
    result["filesize"] = sz
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
