#!/usr/bin/env python3
"""Design QA for UI mocks: Apple HIG-style spacing, alignment, padding, type scale and contrast (P0).

Checklist cards need balanced spacing above and below
the tasks. Apply consistent spacing and alignment standards to
every UI mock throughout the video.

Every element a kit marks data-ui="mock" (a product or category UI card) is checked across the WHOLE video, not
one scene: the composition is seeked headless every --step seconds and each mock is judged once it has settled
(its box did not move over the next 0.25 s).

Measured checks (each finding carries the time and the mock's title):
  balance   content sits vertically centred in its card body: the empty bands above and below the content may
            differ by at most 24 px, and together may not exceed 30 percent of the body (to prevent excessive vertical
            whitespace).
  rhythm    rows inside a data-ui-rows list share one height (+-2 px) and one gap (+-2 px).
  grid      every padding and gap inside a mock is on the 4 pt half-step of the 8 pt grid (borders exempt).
  type      every text run inside a mock is at or above the aspect floor (48 px 16:9, 36 px 9:16).
  contrast  text against its effective background is at least 3:1 (WCAG large text; all mock text is large).
Vision check: a contact sheet of every settled mock (cropped, labelled with time) goes to Claude through the
Claude Code CLI on the subscription (claude -p, no API key) with an Apple HIG rubric. Any HIGH finding fails.

Usage: design_qa.py <project> [--json-out f] [--step 0.5] [--no-vision] [--model opus]
Exit 0 = pass, 1 = findings, 2 = tool error.
"""
import argparse, json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from motion_qa_gate import serve  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

MEASURE_JS = r"""() => {
  const lum = c => { const m = c.match(/[\d.]+/g); if (!m) return null; const [r,g,b] = m.slice(0,3).map(v => { v = v/255; return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); }); return { L: 0.2126*r+0.7152*g+0.0722*b, a: m.length > 3 ? +m[3] : 1 }; };
  const bgOf = e => { for (let x = e; x; x = x.parentElement) { const c = getComputedStyle(x).backgroundColor; const l = lum(c); if (l && l.a > 0.5) return l.L; } return 1; };
  const vis = e => { for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x); if (+s.opacity < 0.99 || s.visibility === 'hidden' || s.display === 'none') return false; } return true; };
  const out = [];
  document.querySelectorAll('[data-ui="mock"]').forEach((w, wi) => {
    const r = w.getBoundingClientRect();
    if (!vis(w) || r.width < 50 || r.right < 0 || r.left > innerWidth || r.bottom < 0 || r.top > innerHeight) return;
    const body = w.querySelector('[data-ui-body]'); if (!body) return;
    const bs = getComputedStyle(body), br = body.getBoundingClientRect();
    const top = br.top + parseFloat(bs.paddingTop), bot = br.bottom - parseFloat(bs.paddingBottom);
    let cT = 1e9, cB = -1e9; const issues = [], sig = [];
    body.querySelectorAll('*').forEach(e => {
      const s = getComputedStyle(e), er = e.getBoundingClientRect();
      if (er.width < 2 || er.height < 2) return;
      const leaf = !e.children.length || e.tagName === 'svg' || [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const painted = (lum(s.backgroundColor) || {a: 0}).a > 0.1 || parseFloat(s.borderTopWidth) > 0;
      if (vis(e) && (e.tagName === 'svg' || (e.closest('svg') === null && (leaf || painted)))) { cT = Math.min(cT, er.top); cB = Math.max(cB, er.bottom); sig.push([er.left, er.top, er.width, er.height].map(Math.round).join(',')); }
      ['paddingTop','paddingBottom','paddingLeft','paddingRight','rowGap','columnGap'].forEach(k => {
        const v = parseFloat(s[k]); if (v > 4 && Math.abs(v/4 - Math.round(v/4)) > 0.05) issues.push({check:'grid', detail: k + ' ' + v.toFixed(1) + 'px is off the 8 pt grid', where: (e.textContent||'').trim().slice(0,30)});
      });
      const txt = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (txt && vis(e)) {
        const fs = parseFloat(s.fontSize), floor = innerHeight > innerWidth ? 36 : 48;
        if (fs < floor - 0.5) issues.push({check:'type', detail: 'text ' + fs + 'px under the ' + floor + 'px floor', where: e.textContent.trim().slice(0,30)});
        const f = lum(s.color), b = bgOf(e);
        if (f) { const cr = (Math.max(f.L,b)+0.05)/(Math.min(f.L,b)+0.05); if (cr < 3) issues.push({check:'contrast', detail: 'contrast ' + cr.toFixed(2) + ':1 under 3:1', where: e.textContent.trim().slice(0,30)}); }
      }
    });
    if (cB > cT) {
      const a = Math.max(0, cT - top), z = Math.max(0, bot - cB), H = bot - top;
      if (Math.abs(a - z) > 24 || (a + z) > 0.3 * H) issues.push({check:'balance', detail: 'empty band above ' + Math.round(a) + 'px, below ' + Math.round(z) + 'px of a ' + Math.round(H) + 'px body', where: ''});
    }
    body.querySelectorAll('[data-ui-rows]').forEach(L => {
      const rs = [...L.children].map(c => c.getBoundingClientRect());
      if (rs.length < 2) return;
      const hs = rs.map(x => x.height), gs = rs.slice(1).map((x, i) => x.top - rs[i].bottom);
      if (Math.max(...hs) - Math.min(...hs) > 2) issues.push({check:'rhythm', detail: 'row heights ' + hs.map(Math.round).join('/'), where: ''});
      if (gs.length > 1 && Math.max(...gs) - Math.min(...gs) > 2) issues.push({check:'rhythm', detail: 'row gaps ' + gs.map(Math.round).join('/'), where: ''});
    });
    const title = (w.firstElementChild && w.firstElementChild.textContent || '').trim().slice(0, 40);
    out.push({ wi, title, rect: [r.left, r.top, r.width, r.height].map(Math.round), sig: sig.join('|'), issues });
  });
  return out;
}"""

RUBRIC = """You are a senior product designer reviewing UI cards inside an explainer video against Apple Human Interface
Guidelines craft standards. Open and look at the image %s. Each cell is one UI card, labelled with its time and title.
Judge ONLY the UI cards themselves (each crop is exactly one card; ignore anything at the crop edge that is not the card): spacing on an 8 pt grid, even and consistent padding and row spacing, content vertically
centred in its card (no large empty bands above or below content), alignment of icons, checkboxes and text on shared
baselines and edges, consistent corner radii, clear type hierarchy, sufficient contrast, nothing cramped or touching
an edge, nothing floating in empty space. Real product UI conventions are fine (a kanban column may have empty room
below its card; a drop canvas may show empty space before fields arrive).
Calibration: the measured checks already enforce vertical balance, row rhythm and the 8 pt grid to within 24 px,
so do not raise differences smaller than about 24 px, and do not flag content that is centred in its card. Judge
the card as it is in this frame, not against other frames. HIGH is for a clear, visible defect a viewer would
notice: overlapping or clipped elements, content touching an edge, edges that should line up but visibly don't,
broken or unreadable glyphs, a card that looks empty or unfinished, or obviously uneven spacing.
Return ONLY JSON: {"findings":[{"time":<seconds>,"title":"<card>","severity":"HIGH|MEDIUM|LOW","issue":"...","fix":"..."}]}
HIGH means a designer at Apple would send it back (clearly uneven or excessive spacing, misalignment, cramped or
clipped content). Return {"findings":[]} if every card meets the bar."""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("--json-out"); ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--no-vision", action="store_true"); ap.add_argument("--model", default="opus"); ap.add_argument("--out-dir")
    a = ap.parse_args()
    proj = os.path.abspath(a.project)
    html = open(os.path.join(proj, "index.html")).read()
    W, H = int(re.search(r'data-width="(\d+)"', html).group(1)), int(re.search(r'data-height="(\d+)"', html).group(1))
    dur = float(re.search(r'data-duration="([\d.]+)"', html).group(1))
    out = a.out_dir or tempfile.mkdtemp(prefix="design-qa-")
    os.makedirs(out, exist_ok=True)
    findings, crops, seen = [], [], {}
    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome"); pg = b.new_page(viewport={"width": W, "height": H})
            pg.route(re.compile(r".*\.(mp3|wav)$"), lambda r: r.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load")
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)")
            pg.evaluate("document.fonts.ready.then(() => 1)"); pg.wait_for_timeout(400)
            t = 0.0
            while t < dur:
                pg.evaluate("t => { window.__timelines.main.seek(t, false); return 0; }", t)
                m1 = pg.evaluate(MEASURE_JS)
                pg.evaluate("t => { window.__timelines.main.seek(t, false); return 0; }", t + 0.25)
                m2 = {x["wi"]: (x["rect"], x["sig"]) for x in pg.evaluate(MEASURE_JS)}
                pg.evaluate("t => { window.__timelines.main.seek(t, false); return 0; }", t + 0.75)
                m3 = {x["wi"]: (x["rect"], x["sig"]) for x in pg.evaluate(MEASURE_JS)}
                m2all = dict(m2)
                still = {k for k, v in m2.items() if m3.get(k, (None,))[0] == v[0]}   # the card itself is not moving
                m2 = {k: v for k, v in m2.items() if m3.get(k) == v}   # settled = nothing inside changed over the next 0.75 s
                pg.evaluate("t => { window.__timelines.main.seek(t, false); return 0; }", t)
                for x in m1:
                    if x["wi"] not in still or m2all[x["wi"]][0] != x["rect"]:
                        continue  # the card is still sliding in or out
                    settled = m2.get(x["wi"]) == (x["rect"], x["sig"])
                    for i in (x["issues"] if settled else []):  # measured checks only on settled cards; vision sees every still card
                        key = (x["wi"], i["check"], i["detail"], i["where"])
                        if key not in seen:
                            seen[key] = 1
                            findings.append(dict(i, t=round(t, 2), title=x["title"], severity="HIGH"))
                    # one crop per mock per 2 s of screen time for the vision pass
                    ck = (x["wi"], int(t // 2))
                    if not a.no_vision and ck not in seen:
                        seen[ck] = 1
                        rx, ry, rw, rh = x["rect"]; pad = 0
                        fn = os.path.join(out, "mock-%06.2f-%d.png" % (t, x["wi"]))
                        pg.screenshot(path=fn, clip={"x": max(0, rx - pad), "y": max(0, ry - pad), "width": min(W, rw + 2 * pad), "height": min(H, rh + 2 * pad)})
                        crops.append((t, x["title"], fn))
                t = round(t + a.step, 3)
            b.close()
    finally:
        srv.shutdown()
    verr = None
    if not a.no_vision and crops:
        from PIL import Image, ImageDraw
        # one crop per distinct (title, 4 s window) keeps the sheet readable
        pick, last = [], {}
        for c in crops:
            if c[0] - last.get(c[1], -99) >= 4:
                pick.append(c); last[c[1]] = c[0]
        pick = pick[:24]
        cw, chh, cols = 640, 520, 4
        rows = (len(pick) + cols - 1) // cols
        sheet = Image.new("RGB", (cw * cols, (chh + 40) * rows), "white"); d = ImageDraw.Draw(sheet)
        for k, (tt, ti, fn) in enumerate(pick):
            im = Image.open(fn); im.thumbnail((cw - 10, chh - 10))
            x0, y0 = (k % cols) * cw, (k // cols) * (chh + 40)
            sheet.paste(im, (x0 + 5, y0 + 40)); d.text((x0 + 8, y0 + 10), "%.2fs  %s" % (tt, ti), fill="black")
        sp = os.path.join(out, "design-sheet.png"); sheet.save(sp)
        from polish_vision import ask_claude
        res, verr = ask_claude(RUBRIC % sp, out, a.model)
        if res:
            for f in res.get("findings", []):
                if str(f.get("severity", "")).upper() == "HIGH":
                    findings.append({"check": "vision", "t": f.get("time"), "title": f.get("title", ""), "detail": f.get("issue", ""), "where": f.get("fix", ""), "severity": "HIGH"})
    rep = {"project": proj, "findings": findings, "vision_error": verr, "mocks_cropped": len(crops)}
    if a.json_out:
        json.dump(rep, open(a.json_out, "w"), indent=1)
    for f in findings:
        print("  %-8s t=%-7s [%s] %s %s" % (f["check"], f["t"], f["title"], f["detail"], ("(" + f["where"] + ")") if f.get("where") else ""))
    if verr:
        print("design_qa: vision pass failed: %s" % verr); sys.exit(2)
    print("design_qa: %s (%d finding(s), %d mock crops judged)" % ("FAIL" if findings else "PASS", len(findings), len(crops)))
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
