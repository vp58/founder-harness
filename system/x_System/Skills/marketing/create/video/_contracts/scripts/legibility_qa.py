#!/usr/bin/env python3
"""Phone-size legibility gate.

Why this exists: an early video shipped small unit labels and metric pills that read
fine on a monitor but were a smudge on a phone, which is where the videos are actually watched. Only the vision
gate (an LLM looking at a contact sheet) noticed, and only sometimes. This gate measures it deterministically.

How it works
  1. Seeks the composition headless at --rate samples/sec (default 2).
  2. At each sample, finds every visible text run (opacity through the ancestor chain >= 0.5, on screen, 2+ chars)
     and its EFFECTIVE rendered font size: computed font-size times the element's accumulated transform scale.
  3. Converts that to phone pixels: a phone shows the whole frame about 360 px wide, whatever the aspect
     (16:9 shown letterboxed, 9:16 full screen), so phone_px = effective_px * 360 / frame_width.
  4. HIGH finding when a text run sits below the floor (default 9 phone px: 48 px in a 1920-wide 16:9 frame,
     27 px in a 1080-wide 9:16 frame) for at least --min-hold seconds. Short-lived sizes during a scale-in are
     ignored by the hold rule.
  5. Vertical card floor (vertical card text minimum 36 px, cards at least 85% of frame
     width): in a portrait frame (height > width) the effective floor is raised to at least --vertical-min-px
     frame pixels at a 1080-wide frame (36 px = 12 phone px), so any UI or card text under 36 px in a 1080-wide
     9:16 frame is a HIGH finding. This only ever raises the floor; --floor still applies when it is higher.

  6. App surfaces ([data-ui], native sheet system): real software has quiet text. Only runs that must be
     read (data-ui-role "focus" or "read") are held to the floor. Other app text on a surface that marks its focus is
     held to --quiet-floor (6.8 phone px). A surface with no marked focus gets no relief: every word meets the floor.
  7. A whole app window ([data-window]) is drawn at real size, so most of its text is quiet by nature and has
     no floor. The words marked read or focus must reach read_floor (videos/yourco-studio-shared/ui-sizes.json) in at least one
     held close-up. Before this, the 48 px floor on a whole window is what made builders squeeze it into huge controls.

Opt-outs: an element (or ancestor) with data-qa-allow containing "small_text" is skipped, for deliberate fine print
such as a legal footnote. Use sparingly; the default is that every word on screen must be readable on a phone.

Exit 0 = pass, 1 = HIGH findings, 2 = tool error.
Usage: legibility_qa.py <project-dir> [--json-out F] [--rate 2] [--floor 9] [--phone-width 360] [--min-hold 1.0]
       [--vertical-min-px 36]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SCAN_JS = """
([phoneW]) => {
  const W = window.innerWidth, H = window.innerHeight, k = phoneW / W, out = [];
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  let n;
  while ((n = tw.nextNode())) {
    const txt = (n.nodeValue || '').trim();
    if (txt.length < 2) continue;
    const e = n.parentElement; if (!e || seen.has(e)) continue; seen.add(e);
    if (['SCRIPT', 'STYLE', 'TITLE'].includes(e.tagName)) continue;
    if (e.closest('[data-qa-allow*="small_text"]')) continue;
    const cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    let op = 1, a = e; while (a && a.nodeType === 1) { op *= parseFloat(getComputedStyle(a).opacity || '1'); a = a.parentElement; }
    if (op < 0.5) continue;
    const rg = document.createRange(); rg.selectNodeContents(n); const r = rg.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.right < 0 || r.bottom < 0 || r.left > W || r.top > H) continue;
    // accumulated transform scale: rendered box vs layout box of the parent element
    const br = e.getBoundingClientRect();
    const sc = e.offsetWidth > 0 ? br.width / e.offsetWidth : (e.offsetHeight > 0 ? br.height / e.offsetHeight : 1);
    const fs = parseFloat(cs.fontSize || '16') * (isFinite(sc) && sc > 0 ? sc : 1);
    const u = e.closest('[data-ui]'), quiet = !!u && !!u.querySelector('[data-ui-role="focus"],[data-ui-role="read"]') && !e.closest('[data-ui-role="focus"],[data-ui-role="read"]');
    out.push({ quiet, win: !!e.closest('[data-window]'), text: txt.slice(0, 40), fs: Math.round(fs * 10) / 10, phone: Math.round(fs * k * 10) / 10,
               x: Math.round(r.left), y: Math.round(r.top) });
  }
  return out;
}
"""

SIZES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../../../videos/yourco-studio-shared/ui-sizes.json")))


def window_note(best, r):
    """Remember the sizes each read text in a whole window reaches."""
    if not r["quiet"]:
        best.setdefault(r["text"], []).append(r["fs"])


def window_findings(best, width, height):
    """Read text in a whole window that never gets a held close-up (two samples in a row's worth, so 1 s at 2/s)."""
    floor = SIZES["window"]["9:16" if height > width else "16:9"]["read_floor"] * width / (1080 if height > width else 1920)
    return [{"severity": "high", "text": k, "rendered_px": v[1], "phone_px": round(v[1] * 360 / width, 1), "t_range": [0, 0],
             "msg": "%r in a whole window never gets a close-up: %.0f px at best, needs %.0f. Move the camera in, never enlarge the control" % (k, v[1], floor)}
            for k, v in ((k, sorted(v, reverse=True)) for k, v in best.items()) if len(v) >= 2 and v[1] < floor - 0.5]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=2.0)
    ap.add_argument("--floor", type=float, default=9.0, help="minimum text size in phone pixels")
    ap.add_argument("--phone-width", type=float, default=360.0)
    ap.add_argument("--min-hold", type=float, default=1.0)
    ap.add_argument("--quiet-floor", type=float, default=6.8, help="floor for quiet text on a marked app surface")
    ap.add_argument("--vertical-min-px", type=float, default=36.0,
                    help="portrait frames: minimum text size in frame px at 1080 wide (raises --floor, never lowers it)")
    a = ap.parse_args()
    index_html = os.path.join(a.project, "index.html")
    if not os.path.exists(index_html):
        print("no index.html in", a.project, file=sys.stderr); return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    meta = comp_meta(index_html)
    if meta["H"] > meta["W"]:
        # vertical kit floor: 36 px at 1080 wide, scaled to phone px; only ever raises the floor
        a.floor = max(a.floor, a.vertical_min_px * a.phone_width / 1080.0)
    best, runs = {}, {}  # text -> {t0, t1, min_phone, fs, n}
    srv = serve(a.project)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            step = 1.0 / a.rate
            for i in range(int(meta["DUR"] * a.rate)):
                t = round(i * step, 3)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                for r in pg.evaluate(SCAN_JS, [a.phone_width]):
                    if r["win"]:
                        window_note(best, r); continue
                    if r["phone"] >= (a.quiet_floor if r["quiet"] else a.floor):
                        continue
                    key = r["text"]
                    e = runs.get(key)
                    if e and t - e["last"] <= step * 1.5:
                        e["last"] = t; e["n"] += 1
                        if r["phone"] < e["min_phone"]:
                            e["min_phone"], e["fs"] = r["phone"], r["fs"]
                    else:
                        if e and e["last"] - e["t0"] >= a.min_hold:
                            e.setdefault("done", []).append((e["t0"], e["last"], e["min_phone"], e["fs"]))
                        prev_done = e.get("done", []) if e else []
                        runs[key] = {"t0": t, "last": t, "n": 1, "min_phone": r["phone"], "fs": r["fs"], "done": prev_done}
            b.close()
    finally:
        srv.shutdown()
    findings = window_findings(best, meta["W"], meta["H"])
    for key, e in runs.items():
        spans = list(e.get("done", []))
        if e["last"] - e["t0"] >= a.min_hold:
            spans.append((e["t0"], e["last"], e["min_phone"], e["fs"]))
        if not spans:
            continue
        worst = min(spans, key=lambda s: s[2])
        findings.append({"severity": "high", "text": key, "t_range": [spans[0][0], spans[-1][1]],
                         "rendered_px": worst[3], "phone_px": worst[2], "floor_phone_px": a.floor,
                         "need_px": round(a.floor * meta["W"] / a.phone_width),
                         "msg": "%r renders %.0fpx (%.1fpx on a phone, floor %.0f): make it at least %dpx, t=%.1f-%.1f" % (
                             key, worst[3], worst[2], a.floor, round(a.floor * meta["W"] / a.phone_width), spans[0][0], spans[-1][1])})
    findings.sort(key=lambda f: f["phone_px"])
    res = {"pass": not findings, "floor_phone_px": a.floor, "frame_width": meta["W"], "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=2)
    if findings:
        print("LEGIBILITY: FAIL, %d text run(s) too small for a phone" % len(findings))
        for f in findings[:40]:
            print(" -", f["msg"])
        return 1
    print("LEGIBILITY: pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
