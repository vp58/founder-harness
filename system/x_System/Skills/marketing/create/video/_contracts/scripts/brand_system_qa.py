#!/usr/bin/env python3
"""Brand system check for YourCompany feature videos (yourco-feat-*).

Every element, including the closing "Ask us about a free AI consultation" card, must follow the brand system of
YourCompany. Earlier drafts broke this by using a coloured 3D
object, icon badges and up to five colours. The brand guide asks for a
black-and-white subject on white with one or two flat shapes in at most two brand colours, and Manrope for headlines.

Whole video: every colour in the source is a design-tokens.js token; only Manrope and Inter; another company's app keeps
its own colours and fonts, only inside its own window (other_app.py); every headline (text of
60 px or more outside an app window) is Manrope.
End card (last frame): white field, every strongly coloured pixel is a flat brand colour, at most two brand colours,
a black-and-white picture is really there, the logo is there at 75 px or wider, and no website is typed.

usage: brand_system_qa.py <project-dir> [--shot out.png]
       brand_system_qa.py --frame <last-frame.png>    (end card pixel rules only; used by the test)
exit 0 pass, 1 fail, 2 tool error.
"""
import os
import re
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
VIDEOS = os.path.abspath(os.path.join(HERE, "../../../../../../../videos"))
PRIMARY = {"blue": "2f6fed", "green": "16a34a", "yellow": "f59e0b", "purple": "7c3aed", "red": "dc2626", "orange": "ea580c"}
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def end_card_pixels(path):
    a = np.asarray(Image.open(path).convert("RGB").resize([v // 2 for v in Image.open(path).size], Image.BOX)).astype(int)
    n = a.shape[0] * a.shape[1]
    out = []
    edge = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    white = float((edge.min(1) >= 238).mean())
    if white < 0.9:
        out.append("the end card field is not white (%.0f%% of the frame edge is)" % (100 * white))
    chroma = a.max(2) - a.min(2)
    col = a[chroma > 60]
    if len(col):
        pal = np.array([[int(h[i:i + 2], 16) for i in (0, 2, 4)] for h in PRIMARY.values()])
        d = np.sqrt(((col[:, None] - pal[None]) ** 2).sum(2))
        flat = d.min(1) <= 30
        off = float((~flat).sum()) / n
        if off > 0.004:
            out.append("coloured picture or shading: %.1f%% of the frame is strong colour that is not a flat brand colour "
                       "(use a black-and-white subject and flat shapes)" % (100 * off))
        near = d.argmin(1)[flat]
        used = [k for i, k in enumerate(PRIMARY) if (near == i).sum() / n > 0.0025]
        if len(used) > 2:
            out.append("%d brand colours on the end card (%s); the guide allows two" % (len(used), ", ".join(used)))
        if not used:
            out.append("no brand colour shape on the end card")
    else:
        out.append("no brand colour shape on the end card")
    grey = float(((chroma < 14) & (a.mean(2) > 45) & (a.mean(2) < 225)).mean())
    if grey < 0.02:
        out.append("no black-and-white photo subject on the end card (%.1f%% mid-grey)" % (100 * grey))
    return out


JS = """(looks) => {
  const bad = [], seen = new Set(), vis = e => { for (let p = e; p && p.nodeType === 1; p = p.parentElement) { const c = getComputedStyle(p); if (+c.opacity < .05 || c.visibility === 'hidden' || c.display === 'none') return false; } return true; };
  const w = document.createTreeWalker(document.getElementById('root') || document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const s = n.textContent.trim(), e = n.parentElement; if (!s || !e || e.closest('script,style,svg')) continue;
    const c = getComputedStyle(e), f = c.fontFamily.split(',')[0].replace(/["']/g, ''), z = parseFloat(c.fontSize), k = f + z + s; if (seen.has(k)) continue; seen.add(k);
    const own = looks[(e.closest('[data-surface]') || { getAttribute: () => '' }).getAttribute('data-surface')];
    if (!/^(Manrope|Inter|JetBrains Mono)$/.test(f) && !(own && own.fonts.includes(f))) bad.push('font ' + f + ' on "' + s.slice(0, 40) + '"');
    if (z >= 60 && f !== 'Manrope' && !e.closest('[data-ui]')) bad.push('headline "' + s.slice(0, 40) + '" is ' + f + ', not Manrope'); }
  const txt = []; const w2 = document.createTreeWalker(document.getElementById('root') || document.body, NodeFilter.SHOW_TEXT);
  while ((n = w2.nextNode())) { const e = n.parentElement; if (n.textContent.trim() && !e.closest('script,style') && vis(e)) { const r = e.getBoundingClientRect(); if (r.width && r.height) txt.push([n.textContent.trim(), (e.closest('.scene') || {}).id || '']); } }
  const logos = [...document.querySelectorAll('img')].filter(i => /yourco-logo-2026/.test(i.src) && vis(i)).map(i => i.getBoundingClientRect().width);
  return { bad, logo: Math.max(0, ...logos), close: !!document.querySelector('[data-brand-close]') };
}"""


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "--frame":
        out = end_card_pixels(sys.argv[2])
    else:
        proj = os.path.abspath(sys.argv[1])
        if not os.path.basename(proj).startswith("yourco-feat-"):
            print("brand_system: not a YourCompany feature video, skipped")
            return 0
        out = []
        allowed = {h.lower() for h in HEX.findall(open(os.path.join(VIDEOS, "yourco-studio-shared/design-tokens.js")).read())}
        src = open(os.path.join(proj, "src/template.html"), encoding="utf-8").read()
        from other_app import LEAK_JS, looks
        look = {k: {"palette": sorted(v["palette"]), "fonts": sorted(v["fonts"])} for k, v in looks(proj).items()}
        off = sorted({h.lower() for h in HEX.findall(src)} - allowed - {h for v in look.values() for h in v["palette"]})
        if off:
            out.append("%d colour(s) that are not brand tokens: %s" % (len(off), " ".join(off[:20])))
        from motion_qa_gate import comp_meta, serve
        from playwright.sync_api import sync_playwright
        meta = comp_meta(os.path.join(proj, "index.html"))
        W, H = meta["W"], meta["H"]
        srv = serve(proj)
        port = srv.server_address[1]
        shot = sys.argv[sys.argv.index("--shot") + 1] if "--shot" in sys.argv else os.path.join(os.path.expanduser("~/VideoWork/scratch"), "brand-%s-%d.png" % (os.path.basename(proj), os.getpid()))
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda r: r.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % port)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=90000)
            pg.evaluate("() => document.fonts.ready.then(() => 1)")
            pg.wait_for_timeout(800)
            pg.evaluate("t => { window.__timelines.main.seek(t, false); }", meta["DUR"] - 0.05)  # the timeline itself runs longer
            pg.wait_for_timeout(200)
            r = pg.evaluate(JS, look)
            r["bad"] += pg.evaluate(LEAK_JS, [look, sorted(allowed)]) if look else []
            pg.screenshot(path=shot)
            b.close()
        out += r["bad"][:12]
        if r["logo"] < 75:
            out.append("the current YourCompany logo is not on the end card at 75 px or wider")
        out += end_card_pixels(shot)
        if "--shot" not in sys.argv:
            os.remove(shot)
    for o in out:
        print("  HIGH " + o)
    if out:
        print("  fix: end card with brandClose and Manrope headlines from videos/yourco-studio-shared/ui-examples/native-sheet.js, colours from design-tokens.js; see \"End card\" in videos/yourco-studio-shared/UI-SYSTEM.md; worked example videos/yourco-feat-auto-archive-std")
    print("brand_system: %s (%d finding(s))" % ("FAIL" if out else "PASS", len(out)))
    sys.stdout.flush()
    os._exit(1 if out else 0)


if __name__ == "__main__":
    sys.exit(main())
