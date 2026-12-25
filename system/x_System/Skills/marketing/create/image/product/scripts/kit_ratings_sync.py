#!/usr/bin/env python3
"""Feed Owner's ratings from the YourProduct kit review page back into the kit and this skill.

Source of truth: the append-only ratings log sheet the review page writes to
(a private review page, served by a serverless rating function).

Each run:
  1. Folds the log into the current state per source image (vote up/down/none, hidden).
  2. Writes data/kit_ratings.json (this skill) for any agent picking YourProduct images.
  3. Rewrites the auto block in ../feedback.md: liked (use in the kit), disliked
     (never recommend again), hidden, per batch and theme tallies, recent changes.
  4. Keeps a "Liked picks" folder in the kit Drive in step with the thumbs up:
     one shortcut per file of every liked image, removed when the like is removed.

Silent when nothing changed. Runs hourly (scheduled background job).
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import json, sys, pathlib, urllib.request, urllib.parse, datetime, zoneinfo

sys.path.insert(0, '__HARNESS_HOME__/x_System/Scripts')
from google_token_supplier import PROFILES, supply

SKILL = pathlib.Path(__file__).resolve().parents[1]
CATALOG = SKILL / 'data' / 'kit_review_catalog.json'
OUT = SKILL / 'data' / 'kit_ratings.json'
FEEDBACK = SKILL / 'feedback.md'
SHEET_ID = 'GOOGLE_FILE_ID'
IMAGES_FOLDER = 'GOOGLE_FILE_ID'
PAGE = 'https://pages.example/your-page/'
START, END = '<!-- kit-ratings:auto:start -->', '<!-- kit-ratings:auto:end -->'
ET = zoneinfo.ZoneInfo(_owner_settings.time_zone())

# Social images board hides: same hourly job, separate tab. Never blocks the kit sync.
try:
    import subprocess as _sp
    _sp.run([sys.executable, str(pathlib.Path(__file__).resolve().parent / 'board_hides_sync.py')], timeout=120)
except Exception as _e:
    print(f'board_hides_sync failed: {_e}', file=sys.stderr)

t = supply(PROFILES['work'], 'https://www.googleapis.com/auth/drive')
H = {'Authorization': 'Bearer ' + (getattr(t, 'value', None) or t)}


def api(method, url, body=None):
    hh = dict(H)
    data = None
    if body is not None:
        data = json.dumps(body).encode(); hh['Content-Type'] = 'application/json'
    with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=hh), timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def et(ts):
    d = datetime.datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone(ET)
    return d.strftime('%b %-d, %Y %-I:%M %p ET')


cat = json.loads(CATALOG.read_text())
groups = {g['id']: g for g in cat['groups']}
batches = {b['id']: b['title'] for b in cat['batches']}

rows = api('GET', f'https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}/values/ratings!A2:E20000').get('values', [])
state, log = {}, []
for row in rows:
    if len(row) < 4 or row[1] not in groups or row[2] not in ('vote', 'hidden'):
        continue
    ts, gid, field, value = row[:4]
    s = state.setdefault(gid, {'vote': 'none', 'hidden': False, 'ts': ''})
    if field == 'vote': s['vote'] = value
    else: s['hidden'] = value == 'true'
    s['ts'] = max(s['ts'], ts)
    log.append((ts, gid, field, value))


def entry(gid):
    g = groups[gid]
    p = g['variants'][g['primary']]
    return {'id': gid, 'title': g['title'], 'batch': batches.get(g['batch'], g['batch']), 'theme': g['theme'],
            'drive': p['view'], 'files': [v['view'] for v in g['variants']], **state.get(gid, {})}


liked = [entry(i) for i, s in state.items() if s['vote'] == 'up']
disliked = [entry(i) for i, s in state.items() if s['vote'] == 'down']
hidden = [entry(i) for i, s in state.items() if s['hidden']]
result = {'source': PAGE, 'sheet': f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit',
          'rated': len(liked) + len(disliked), 'total': len(groups),
          'liked': liked, 'disliked': disliked, 'hidden': hidden}
prev = json.loads(OUT.read_text()) if OUT.exists() else {}
changed = {k: prev.get(k) for k in ('liked', 'disliked', 'hidden')} != {k: result[k] for k in ('liked', 'disliked', 'hidden')}

# Drive: Liked picks folder of shortcuts, kept in step with the thumbs up.
q = urllib.parse.urlencode({'q': f"'{IMAGES_FOLDER}' in parents and name='Liked picks' and trashed=false",
                            'supportsAllDrives': 'true', 'includeItemsFromAllDrives': 'true', 'fields': 'files(id,webViewLink)'})
f = api('GET', 'https://www.googleapis.com/drive/v3/files?' + q).get('files')
picks = f[0] if f else api('POST', 'https://www.googleapis.com/drive/v3/files?supportsAllDrives=true&fields=id,webViewLink',
                           {'name': 'Liked picks', 'mimeType': 'application/vnd.google-apps.folder', 'parents': [IMAGES_FOLDER]})
q = urllib.parse.urlencode({'q': f"'{picks['id']}' in parents and trashed=false", 'pageSize': 1000, 'supportsAllDrives': 'true',
                            'includeItemsFromAllDrives': 'true', 'fields': 'files(id,shortcutDetails(targetId))'})
have = {x['shortcutDetails']['targetId']: x['id'] for x in api('GET', 'https://www.googleapis.com/drive/v3/files?' + q).get('files', []) if x.get('shortcutDetails')}
want = {}
for e in liked:
    for v in groups[e['id']]['variants']:
        want[v['fid']] = v['name']
for fid, name in want.items():
    if fid not in have:
        api('POST', 'https://www.googleapis.com/drive/v3/files?supportsAllDrives=true&fields=id',
            {'name': name, 'mimeType': 'application/vnd.google-apps.shortcut', 'parents': [picks['id']], 'shortcutDetails': {'targetId': fid}})
for fid, sid in have.items():
    if fid not in want:
        api('PATCH', f'https://www.googleapis.com/drive/v3/files/{sid}?supportsAllDrives=true', {'trashed': True})
result['liked_picks_folder'] = picks['webViewLink']

if not changed and OUT.exists():
    sys.exit(0)
result['synced'] = datetime.datetime.now(ET).strftime('%b %-d, %Y %-I:%M %p ET')
OUT.write_text(json.dumps(result, indent=1))

# Tallies per batch and theme: what Owner likes and rejects.
tally = {}
for gid, s in state.items():
    g = groups[gid]
    k = (batches.get(g['batch'], g['batch']), g['theme'])
    t = tally.setdefault(k, {'up': 0, 'down': 0, 'hidden': 0})
    if s['vote'] in ('up', 'down'): t[s['vote']] += 1
    if s['hidden']: t['hidden'] += 1
total = {}
for g in cat['groups']:
    k = (batches.get(g['batch'], g['batch']), g['theme']); total[k] = total.get(k, 0) + 1

L = [START, '## Kit review ratings (auto, do not edit by hand)', '',
     f"Owner rates every kit image on the [review page]({PAGE}). Synced {result['synced']}. "
     f"{result['rated']} of {result['total']} source images rated. [Ratings log]({result['sheet']}) · [Liked picks in Drive]({picks['webViewLink']})", '',
     '**How to use this:** liked images are approved for the kit and are the style anchors for new YourProduct batches. '
     'Disliked images are never recommended, reused or used as a reference again. Hidden only means hidden from the page.', '']
L += ['### Liked: use in the kit', ''] + ([f"- [{e['title']}]({e['drive']}): {e['batch']}, {e['theme']}" for e in liked] or ['- None yet.']) + ['']
L += ['### Disliked: never recommend', ''] + ([f"- [{e['title']}]({e['drive']}): {e['batch']}, {e['theme']}" for e in disliked] or ['- None yet.']) + ['']
L += ['### By batch and theme', '', '| Batch | Theme | Liked | Disliked | Hidden | Images |', '|---|---|---|---|---|---|']
L += [f'| {b} | {th} | {v["up"]} | {v["down"]} | {v["hidden"]} | {total.get((b, th), 0)} |' for (b, th), v in sorted(tally.items())] or ['| none | | | | | |']
L += ['', '### Recent changes', '']
for ts, gid, field, value in log[-25:][::-1]:
    what = {'up': 'thumbs up', 'down': 'thumbs down', 'none': 'cleared vote'}.get(value) if field == 'vote' else ('hid' if value == 'true' else 'unhid')
    L.append(f'- {et(ts)}: {what}, {groups[gid]["title"]} ({batches.get(groups[gid]["batch"])})')
L.append(END)
block = '\n'.join(L)

text = FEEDBACK.read_text() if FEEDBACK.exists() else (
    '# YourProduct Image: Feedback\n\nOwner\'s ratings and corrections on YourProduct images. Read before every new YourProduct batch.\n'
    'Agents add dated lessons under "Lessons from ratings" (his words, source link). The auto block is rewritten '
    'hourly by `scripts/kit_ratings_sync.py`.\n\n## Lessons from ratings\n\n- (none yet)\n\n')
if START in text:
    text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
else:
    text = text.rstrip() + '\n\n' + block + '\n'
FEEDBACK.write_text(text)
print(f"synced: {len(liked)} liked, {len(disliked)} disliked, {len(hidden)} hidden")
