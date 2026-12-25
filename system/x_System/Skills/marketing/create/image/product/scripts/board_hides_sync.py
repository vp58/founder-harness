#!/usr/bin/env python3
"""Feed Owner's Hide choices on the YourProduct social images board back into the YourProduct image skill.

Board: the private social images board page (noindex).
When configured, the source of truth is the append-only "board_hides" tab of the YourProduct ratings sheet, written by
the owner-pages Pages Function functions/api/product-board-hide.js.

Each run:
  1. Folds the log into the current hidden set (newest row per image id wins).
  2. Writes data/board_hides.json: every hidden image with its line, batch and file.
  3. Rewrites the board-hides auto block in ../feedback.md with the hidden list per batch,
     so the next YourProduct batch reads what he did not like.

Read-only on the sheet. Silent when nothing changed. Runs from the ratings sync script
(hourly scheduled job) and by hand.
A hide is a dislike signal, not a rule: turn a clear pattern into a dated lesson by hand.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.request
import zoneinfo

sys.path.insert(0, '__HARNESS_HOME__/x_System/Scripts')
from google_token_supplier import PROFILES, supply

SKILL = pathlib.Path(__file__).resolve().parents[1]
OUT = SKILL / 'data' / 'board_hides.json'
FEEDBACK = SKILL / 'feedback.md'
SHEET_ID = 'GOOGLE_FILE_ID'
TAB = 'board_hides'
PAGE = 'https://pages.example/your-page/'
GALLERY = pathlib.Path('__HOME__/Websites/owner-pages/src/pages/example-page/index.astro')
START, END = '<!-- board-hides:auto:start -->', '<!-- board-hides:auto:end -->'
ET = zoneinfo.ZoneInfo(_owner_settings.time_zone())


def catalog():
    """id -> (line, batch title, full image path) from the running gallery source."""
    out = {}
    if not GALLERY.exists():
        return out
    src = GALLERY.read_text()
    for m in re.finditer(r'<section id="([^"]+)"(.*?)(?=<section id=|\Z)', src, re.S):
        h = re.search(r'<h2>(.*?)</h2>', m.group(2), re.S)
        title = html.unescape(re.sub(r'<[^>]+>', '', h.group(1))).strip() if h else m.group(1)
        for full, thumb, cap in re.findall(
                r'<figure class="card"><a href="([^"]+)"><img src="([^"]+)"[^>]*/?></a><figcaption>(.*?)</figcaption>',
                m.group(2), re.S):
            iid = re.sub(r'(-t)?\.(webp|png|jpg|jpeg)$', '', pathlib.Path(thumb).name).lower()
            out.setdefault(iid, (html.unescape(re.sub(r'<[^>]+>', '', cap)).strip(), title, full))
    return out


def main():
    t = supply(PROFILES['work'], 'https://www.googleapis.com/auth/spreadsheets')
    tok = getattr(t, 'value', None) or t
    req = urllib.request.Request(
        f'https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values/{TAB}!A2:D50000',
        headers={'Authorization': 'Bearer ' + tok})
    rows = json.load(urllib.request.urlopen(req, timeout=60)).get('values', [])
    state = {}
    for r in rows:
        if len(r) < 3 or r[2] not in ('true', 'false'):
            continue
        ts, iid, val = r[0], r[1], r[2]
        if iid not in state or ts >= state[iid][0]:
            state[iid] = (ts, val == 'true')
    cat = catalog()
    hidden = []
    for iid, (ts, on) in sorted(state.items(), key=lambda kv: kv[1][0], reverse=True):
        if not on:
            continue
        line, batch, full = cat.get(iid, ('(not in gallery)', '', ''))
        hidden.append({'id': iid, 'line': line, 'batch': batch, 'image': full, 'hidden_at': ts})
    payload = {'page': PAGE, 'sheet': f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit',
               'hidden_count': len(hidden), 'changes_logged': len(rows), 'hidden': hidden}
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if {k: v for k, v in old.items() if k != 'synced'} == payload:
        return
    payload['synced'] = dt.datetime.now(ET).strftime('%b %-d, %Y %-I:%M %p ET')
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1) + '\n')

    L = [START, '## Social images board: hidden by Owner (auto, do not edit by hand)', '',
         f'Owner hides images he does not like on the [YourProduct social images board]({PAGE}). '
         f'Synced {payload["synced"]}. {len(hidden)} hidden. Treat each as a dislike: never reuse its scene, '
         'layout or line as a reference. A clear pattern becomes a dated lesson under "Lessons from ratings".', '']
    by = {}
    for h in hidden:
        by.setdefault(h['batch'] or 'Unknown batch', []).append(h)
    for b, items in by.items():
        L += [f'### {b}', ''] + [f'- {h["line"]}' for h in items] + ['']
    if not hidden:
        L += ['- Nothing hidden yet.', '']
    L.append(END)
    block = '\n'.join(L)
    text = FEEDBACK.read_text() if FEEDBACK.exists() else '# YourProduct Image: Feedback\n'
    if START in text:
        text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:
        text = text.rstrip() + '\n\n' + block + '\n'
    FEEDBACK.write_text(text)
    print(f'board hides synced: {len(hidden)} hidden')


if __name__ == '__main__':
    main()
