#!/usr/bin/env python3
"""Capture first-screen stills of the outside reference pool (references/catalog.json).

One headless tab, one page at a time, at human pace (one page every 4 seconds or
slower). GET only: no sign-in, no clicks, no forms. Stills go to
x_System/Attachments/taste-references/ (never git). A reference that fails to
load, or renders a bot wall or blank page, is marked status=failed and left out.

  capture_references.py [--only id,id] [--redo]
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT = os.path.abspath(os.path.join(HERE, "../../../.."))
OUT = os.path.join(VAULT, "x_System/Attachments/taste-references")
CAT = os.path.join(HERE, "references/catalog.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    from PIL import Image
    cat = json.load(open(CAT))
    only = set(filter(None, a.only.split(",")))
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch(headless=True)
        ctx = br.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1,
                             user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
        page = ctx.new_page()  # one tab for the whole run
        for r in cat["references"]:
            if only and r["id"] not in only:
                continue
            png = os.path.join(OUT, r["id"] + ".png")
            jpg = os.path.join(OUT, r["id"] + ".jpg")
            if os.path.exists(jpg) and not a.redo:
                continue
            t0 = time.time()
            try:
                resp = page.goto(r["url"], wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4500)
                page.screenshot(path=png)
                im = Image.open(png).convert("RGB")
                im.save(jpg, quality=82)
                os.remove(png)
                code = resp.status if resp else 0
                r["http"] = code
                r["status"] = "captured" if code and code < 400 else "failed"
                r["captured"] = time.strftime("%Y-%m-%d")
                print(r["id"], code, flush=True)
            except Exception as e:
                r["status"] = "failed"
                r["error"] = str(e)[:120]
                print(r["id"], "FAILED", str(e)[:80], flush=True)
            json.dump(cat, open(CAT, "w"), indent=1)
            time.sleep(max(0, 4.0 - (time.time() - t0)))
        br.close()


if __name__ == "__main__":
    main()
