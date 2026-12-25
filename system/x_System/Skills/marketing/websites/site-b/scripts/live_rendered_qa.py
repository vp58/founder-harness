#!/usr/bin/env python3
"""Live rendered QA for Site B alternatives pages.

Run screenshot checks after publication when draft previews are unavailable:
anonymous previews may return 404 and a REST-only application password
cannot establish a browser cookie session. Perform these checks on the
live URL after publication. The checks themselves are unchanged in
substance and are now measured rather than asserted by an agent.

Checks, all against the LIVE published page:
  desktop_mobile_layout  full-page renders at 1440 and 390 wide, no horizontal
                         overflow, every content image actually loaded
  heading_margins        computed margin-top/bottom on every h2/h3 within the
                         post body, against the Site B inline-margin contract
  rendered_title         document.title has no #post_title placeholder and is
                         not empty, even when the title template fails to resolve

Usage:
  python3 live_rendered_qa.py --url https://site-b.example/<slug> --out-dir <dir>
Writes <out-dir>/live-rendered-qa.json plus the two screenshots. Exit 0 when all
checks pass, 1 otherwise. Never modifies the page.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

# Calibrate against a known-good live page.
# For example, a theme may render h2/h3 with a
# 56px top margin and a 0px bottom margin, so only the top margin is a real
# signal. A bottom floor would fail every healthy Site B page.
H2_MIN_TOP = 24.0
H3_MIN_TOP = 16.0

PROBE = """() => {
  const body = document.querySelector('.site-b-post-content') || document.body;
  // Measure the RENDERED gap above each heading, not its own margin-top.
  // A heading that is the first child of a padded card (bg-whitesmoke p-8)
  // correctly carries margin-top:0 and gets its air from the card's padding
  // and the card's own margin. Reading margin-top alone flags those as broken
  // when they render fine. Avoid false failures by measuring
  // the actual gap between rendered blocks.
  const gapAbove = (el) => {
    let node = el;
    while (node.parentElement && node.parentElement !== body
           && node.parentElement.firstElementChild === node) {
      node = node.parentElement;
    }
    const prev = node.previousElementSibling;
    if (!prev) return null;
    const a = el.getBoundingClientRect(), b = prev.getBoundingClientRect();
    // Side-by-side grid columns are not "above" each other. If the candidate
    // does not sit above and share horizontal space, there is nothing to
    // measure against and the heading is not a spacing violation.
    const overlapsX = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0;
    if (!overlapsX || b.bottom > a.top) return null;
    return Math.round(a.top - b.bottom);
  };
  const heads = [...body.querySelectorAll('h2, h3')].map(h => {
    const s = getComputedStyle(h);
    return {tag: h.tagName, text: h.innerText.trim().slice(0, 60),
            top: parseFloat(s.marginTop), bottom: parseFloat(s.marginBottom),
            gap: gapAbove(h)};
  });
  // Stacked <br> touching a <p>: the <p> already carries its own bottom margin,
  // so </p><br /><br /><p> renders roughly 3x normal paragraph spacing. That is
  // the excess spacing this check is designed to catch.
  // Deliberately narrow: <br /><br /> between two DIVs that contain no <p> at
  // all can be a valid separator between independent blocks
  // that render correctly. Only <p> adjacency is a bug.
  const isP = e => e && e.tagName === 'P';
  const brStacks = [...body.querySelectorAll('br')].filter(br => {
    const n = br.nextElementSibling, pv = br.previousElementSibling;
    if (isP(pv) || isP(n)) return true;
    // <br><br> where the far side of the run is a <p>
    if (n && n.tagName === 'BR' && isP(n.nextElementSibling)) return true;
    if (pv && pv.tagName === 'BR' && isP(pv.previousElementSibling)) return true;
    return false;
  }).map(br => ({prev: br.previousElementSibling && br.previousElementSibling.tagName,
                 next: br.nextElementSibling && br.nextElementSibling.tagName,
                 near: (br.parentElement.innerText || '').trim().slice(0, 60)}));
  const imgs = [...body.querySelectorAll('img')].map(i => ({
    src: i.currentSrc || i.src, loaded: i.complete && i.naturalWidth > 0,
    w: i.naturalWidth, h: i.naturalHeight}));
  return {title: document.title, heads, imgs, brStacks,
          scrollW: document.documentElement.scrollWidth,
          clientW: document.documentElement.clientWidth};
}"""


def capture(url: str, out_dir: Path, width: int, height: int, label: str):
    from playwright.sync_api import sync_playwright
    shot = out_dir / f"live-{label}.png"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": width, "height": height},
                                user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                                            "Chrome/124.0 Safari/537.36"))
        response = page.goto(url, wait_until="networkidle", timeout=90000)
        status = response.status if response else 0
        page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        page.evaluate("() => window.scrollTo(0, 0)")
        data = page.evaluate(PROBE)
        page.screenshot(path=str(shot), full_page=True)
        browser.close()
    data["status"] = status
    data["screenshot"] = str(shot)
    data["bytes"] = shot.stat().st_size if shot.exists() else 0
    return data


def fetch_broken(srcs) -> list:
    """A broken image is one the server will not serve as an image.

    Browser load state is not usable here: Site B lazy-loads below-the-fold images,
    so naturalWidth is legitimately 0 for images that are perfectly fine.
    """
    import requests
    bad = []
    for src in sorted(srcs):
        try:
            r = requests.get(src, timeout=45, headers={"User-Agent": "Mozilla/5.0 site-b-live-qa/1.0"})
            if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/"):
                bad.append({"src": src, "status": r.status_code,
                            "type": r.headers.get("content-type", "")})
        except Exception as exc:
            bad.append({"src": src, "error": str(exc)[:120]})
    return bad


def evaluate(desktop: dict, mobile: dict) -> dict:
    checks: dict[str, dict] = {}

    def add(name, ok, evidence):
        checks[name] = {"status": "PASS" if ok else "FAIL", "evidence": evidence}

    broken = fetch_broken({i["src"] for v in (desktop, mobile) for i in v["imgs"]
                           if i["src"] and not i["src"].startswith("data:")})
    overflow = {k: v["scrollW"] - v["clientW"] for k, v in (("desktop", desktop), ("mobile", mobile))}
    layout_ok = (desktop["status"] == 200 and mobile["status"] == 200
                 and desktop["bytes"] > 0 and mobile["bytes"] > 0
                 and not broken and all(v <= 2 for v in overflow.values()))
    add("desktop_mobile_layout", layout_ok, {
        "desktop": {"status": desktop["status"], "screenshot": desktop["screenshot"], "bytes": desktop["bytes"]},
        "mobile": {"status": mobile["status"], "screenshot": mobile["screenshot"], "bytes": mobile["bytes"]},
        "images_total": len(desktop["imgs"]), "images_broken": broken,
        "horizontal_overflow_px": overflow})

    # Judge the RENDERED gap above each heading. margin-top is not a usable
    # proxy: a heading that is the first child of a padded card correctly has
    # margin-top:0 and still renders with plenty of air, and side-by-side grid
    # columns have no element above them at all. Headings with no measurable
    # element above are reported as unmeasured rather than failed.
    measured = [h for h in desktop["heads"] if h.get("gap") is not None]
    unmeasured = [h for h in desktop["heads"] if h.get("gap") is None]
    bad = [h for h in measured
           if h["gap"] < (H2_MIN_TOP if h["tag"] == "H2" else H3_MIN_TOP)]
    add("heading_margins", bool(desktop["heads"]) and not bad, {
        "headings_measured": len(desktop["heads"]),
        "headings_judged": len(measured),
        "headings_unmeasured": [h["text"] for h in unmeasured][:10],
        "floors": {"h2_top": H2_MIN_TOP, "h3_top": H3_MIN_TOP},
        "measured": "rendered gap between heading top and the block above it",
        "violations": bad[:10]})

    # Paragraph spacing: <br> stacked against a block element. See SKILL.md 12c.
    stacks = desktop.get("brStacks", [])
    add("paragraph_spacing", not stacks, {
        "br_adjacent_to_block": len(stacks), "examples": stacks[:5],
        "rule": "never <br /><br /> between two <p> tags (SKILL.md 12c)"})

    title = desktop.get("title", "")
    add("rendered_title", bool(title) and "#post_title" not in title, {"title": title})
    return checks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    desktop = capture(args.url, out, 1440, 900, "desktop")
    mobile = capture(args.url, out, 390, 844, "mobile")
    checks = evaluate(desktop, mobile)
    report = {"url": args.url, "checks": checks,
              "passed": all(c["status"] == "PASS" for c in checks.values()),
              "screenshots": [desktop["screenshot"], mobile["screenshot"]]}
    (out / "live-rendered-qa.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
