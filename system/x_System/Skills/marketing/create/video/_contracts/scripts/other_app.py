"""Another company's app drawn in our videos (Slack, for example) looks like that app, not like ours.

When a feature runs inside another app (such as a Slack app), it must live on that app's surface. Its look lives in
videos/yourco-studio-shared/surfaces/<id>.json (palette, fonts, sources) and may be used only inside [data-surface="<id>"],
and only by a video whose SURFACES.json declares that surface.
"""
import json
import os
import re

DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../../../videos/yourco-studio-shared/surfaces"))


def looks(project, folder=DIR):
    """{surface id: {"palette": set, "fonts": set}} for the other companies' apps this video declares."""
    p = os.path.normpath(os.path.abspath(project))
    for base in (p, re.sub(r"-vertical$", "", p)):
        f = os.path.join(base, "SURFACES.json")
        if os.path.exists(f):
            break
    else:
        return {}
    out = {}
    for s in json.load(open(f, encoding="utf-8")).get("surfaces", []):
        q = os.path.join(folder, re.sub(r"[^a-z0-9-]", "", str(s.get("id", ""))) + ".json")
        if os.path.exists(q):
            d = json.load(open(q, encoding="utf-8"))
            out[s["id"]] = {"palette": {h.lower() for h in d.get("palette", [])}, "fonts": set(d.get("fonts", []))}
    return out


# colours and fonts of another app that leak outside its own window. arg: {id: {palette: [], fonts: []}}, brand hexes
LEAK_JS = """([looks, brand]) => {
  const hex = c => { const m = c.match(/rgba?\\((\\d+), (\\d+), (\\d+)(?:, ([\\d.]+))?/); return m && m[4] !== '0' ? '#' + [1, 2, 3].map(i => (+m[i]).toString(16).padStart(2, '0')).join('') : ''; };
  const B = new Set(brand), out = new Set(), only = {}; for (const id in looks) for (const h of looks[id].palette) if (!B.has(h)) (only[h] = only[h] || []).push(id);
  for (const e of (document.getElementById('root') || document.body).querySelectorAll('*')) { const c = getComputedStyle(e), at = (e.closest('[data-surface]') || { getAttribute: () => '' }).getAttribute('data-surface');
    for (const v of [hex(c.color), hex(c.backgroundColor)]) if (only[v] && !only[v].includes(at)) out.add('colour ' + v + ' of ' + only[v][0] + ' used outside its window' + (e.textContent.trim() ? ' on "' + e.textContent.trim().slice(0, 30) + '"' : '')); }
  return [...out]; }""".replace("\\\\", "\\")
