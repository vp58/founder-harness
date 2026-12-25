#!/usr/bin/env python3
"""Launch and Content Calendar: the one list behind every launch surface.

The Google Sheet "Launch and Content Calendar" (work Drive, private) is the only
place a launch date, post, email or team ask is edited. Tabs:
  Moments         one row per commitment (owning role, contributing roles, informed roles)
  Roles           roster: role, holder, backup, cover dates, next holder and handover date
  Lists           dropdown values (products, campaigns, channels, item types, statuses)
  Open decisions  Owner's open calls; values stay "To decide" until they set them
  My work         name picker: To do first, then FYI, filtered through Roles

Everything else reads from it:
  owner-pages rolling launch calendar and launch checklist  <- src/data/launch-calendar.json
  launch ticker Monday run                                   <- `digest` and `publish`
  daily drift check on the HubSpot email tracker (read only) <- `check`

Usage:
  launch_calendar.py pull              write the JSON, print whether it changed
  launch_calendar.py publish           pull, then commit, push, deploy and verify live if changed
  launch_calendar.py mywork NAME       print NAME's To do and FYI from the sheet rules
  launch_calendar.py digest            this week's work per person (for the Monday post)
  launch_calendar.py check [--post]    compare the email tracker with Moments; --post sends new drift to the launch thread
  launch_calendar.py audit [--fix] [--post]  date, sort, duplicate and stale-status check on the sheet itself
  launch_calendar.py add FILE.json     the ONE write path for new rows (list of {Date, What, ...}); validates first
  launch_calendar.py daily             publish, audit and record drift quietly for the human launch pulse

Sheet rules (owner instruction, launch prep thread: keep the calendar current):
  Date and End date hold real dates only, Time ET holds a time only (Eastern), Timing note holds words
  only ("Month only", "Evenings", "Any day it is ready"), never a date. The sheet's validation rejects
  anything else. Every view sorts itself by date then time, undated rows last. Never write rows with
  a hand-made USER_ENTERED call: use `add`, which writes dates as serials and text as RAW text.

Read-only on the email tracker, always. Never shares the sheet. Never posts,
schedules or emails anything outward.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

VAULT = Path('__HARNESS_HOME__')
sys.path.insert(0, str(VAULT / 'x_System/Skills/marketing/aio-outreach/scripts'))
import sheets_rest as s  # noqa: E402

SHEET_ID = 'GOOGLE_FILE_ID'
SHEET_URL = f'https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit'
TRACKER_ID = 'GOOGLE_FILE_ID'  # configured HubSpot Email Send Tracker, read only
SITE = Path('__HOME__/Websites/owner-pages')
DATA = SITE / 'src/data/launch-calendar.json'
PAGE_URL = 'https://pages.example/your-page/'
CHECKLIST_URL = 'https://pages.example/your-page/'
THREAD = 'YOUR_THREAD_ID'  # launch prep thread
STATE = VAULT / 'x_System/Skills/automations/launch-ticker/state/launch-calendar-drift.json'
SEND = VAULT / 'x_System/Scripts/notify.py'
EPOCH = dt.date(1899, 12, 30)


def _get(rng):
    q = {'valueRenderOption': 'UNFORMATTED_VALUE', 'dateTimeRenderOption': 'SERIAL_NUMBER'}
    return s._request('GET', SHEET_ID + '/values/' + urllib.request.quote(rng), q).get('values', [])


def _date(v):
    if v in ('', None):
        return ''
    if isinstance(v, (int, float)):
        return (EPOCH + dt.timedelta(days=int(v))).isoformat()
    return str(v)


def _time(v):
    if isinstance(v, (int, float)) and v:
        mins = round((v % 1) * 1440)
        h, mnt = divmod(mins, 60)
        return f'{(h % 12) or 12}:{mnt:02d} {"AM" if h < 12 else "PM"}'
    return str(v or '')


def _split(v):
    return [x.strip() for x in str(v or '').split(',') if x.strip()]


def read():
    rows = _get('Moments!A1:S2000')
    head = rows[0]
    moments = []
    for r in rows[1:]:
        r = list(r) + [''] * (len(head) - len(r))
        rec = dict(zip(head, r))
        if 'Timing note' in rec:  # column E was renamed from When; pages still read "When"
            rec['When'] = rec.pop('Timing note')
        if not str(rec.get('What', '')).strip():
            continue
        rec['Date'], rec['End date'], rec['Time ET'] = _date(rec['Date']), _date(rec['End date']), _time(rec['Time ET'])
        moments.append({k: (v if isinstance(v, str) else str(v)) for k, v in rec.items()})
    today = dt.date.today()
    roles = {}
    for r in _get('Roles!A2:I200'):
        r = list(r) + [''] * 9
        if not r[0]:
            continue
        holder = r[1] or 'Not set'
        cf, ct, ho = r[3], r[4], r[7]
        if isinstance(ho, (int, float)) and today >= EPOCH + dt.timedelta(days=int(ho)) and r[6]:
            holder = r[6]
        elif isinstance(cf, (int, float)) and isinstance(ct, (int, float)) and \
                EPOCH + dt.timedelta(days=int(cf)) <= today <= EPOCH + dt.timedelta(days=int(ct)) and r[2]:
            holder = r[2]
        roles[r[0]] = {'holder': r[1] or 'Not set', 'backup': r[2] or 'Not set', 'now': holder,
                       'next': r[6] or '', 'handover': _date(ho) if isinstance(ho, (int, float)) else str(ho or ''),
                       'notes': r[8] or ''}
    decisions = []
    for r in _get('Open decisions!A2:D100'):
        r = list(r) + [''] * 4
        if r[0]:
            decisions.append({'decision': r[0], 'value': str(r[1]), 'status': r[2], 'changes': r[3]})
    return moments, roles, decisions


def payload():
    moments, roles, decisions = read()
    for m in moments:
        m['Owner now'] = roles.get(m['Owner role'], {}).get('now', 'Not set')
    return {'sheet': SHEET_URL, 'moments': moments, 'roles': roles, 'decisions': decisions}


def pull():
    data = payload()
    text = json.dumps(data, indent=1, ensure_ascii=False) + '\n'
    old = DATA.read_text() if DATA.exists() else ''
    if text != old:
        DATA.write_text(text)
    return text != old, data


def _run(cmd, cwd=SITE, timeout=900):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def publish(force=False):
    changed, data = pull()
    if not changed and not force:
        print('no change')
        return False
    _run(['git', 'add', str(DATA.relative_to(SITE))])
    c = _run(['git', 'commit', '-m', '[launch-calendar] sync from the Launch and Content Calendar sheet', '--', str(DATA.relative_to(SITE))])
    print(c.stdout[-300:], c.stderr[-300:])
    p = _run(['git', 'push'], timeout=120)
    if p.returncode:
        _run(['git', 'pull', '--rebase'], timeout=120)
        p = _run(['git', 'push'], timeout=120)
    print('push rc', p.returncode)
    d = _run(['./deploy.sh'], timeout=1500)
    print('deploy rc', d.returncode, d.stdout[-400:])
    if d.returncode:
        raise SystemExit('deploy failed: ' + d.stderr[-400:])
    # live check: a sample of row ids must appear on the page
    verify_live(data)
    return True


def verify_live(data):
    """Rows dated from tomorrow on must appear on the live page by id."""
    soon = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    probe = [m['ID'] for m in data['moments'] if m.get('ID') and m['Status'] != 'Done'
             and (m['End date'] or m['Date'] or '') >= soon][:3]
    for attempt in range(6):
        html = urllib.request.urlopen(urllib.request.Request(PAGE_URL + '?v=' + str(time.time()),
                                      headers={'Cache-Control': 'no-cache', 'User-Agent': 'Mozilla/5.0 (launch-calendar check)'}), timeout=30).read().decode()
        if all(f'data-id="{i}"' in html for i in probe):
            print('live ok')
            return True
        time.sleep(10)
    raise SystemExit('live check failed')


def _roles_of(name, roles):
    return {r for r, v in roles.items() if v['now'] == name}


def mywork(name, data=None, upcoming_days=None):
    data = data or payload()
    mine = _roles_of(name, data['roles'])
    today = dt.date.today()
    todo, fyi = [], []
    for m in data['moments']:
        if m['Status'] == 'Done':
            continue
        last = m['End date'] or m['Date']
        if last and last < (today - dt.timedelta(days=1)).isoformat():
            continue
        if upcoming_days is not None and m['Date'] and m['Date'] > (today + dt.timedelta(days=upcoming_days)).isoformat():
            continue
        if m['Owner role'] in mine or mine & set(_split(m['Contributing roles'])):
            todo.append(m)
        elif mine & set(_split(m['Informed roles'])):
            fyi.append(m)
    return sorted(mine), todo, fyi


def _line(m):
    when = m['When'] or m['Date']
    return f"{m['ID']} {when}: {m['What']} [{m['Owner role']}, {m['Status']}]"


def digest(days=7):
    data = payload()
    people = sorted({v['now'] for v in data['roles'].values()})
    out = []
    for p in people:
        roles, todo, fyi = mywork(p, data, days)
        if not todo:
            continue
        out.append(f'**{p}** ({", ".join(roles)}): {len(todo)} to do, {len(fyi)} FYI in the next {days} days')
        out += ['- ' + _line(m) for m in todo[:8]]
    return '\n'.join(out)


def _norm(t):
    return re.sub(r'[^a-z0-9]+', ' ', str(t).lower()).strip()


def check():
    """Compare the email tracker (read only) with the email rows in Moments."""
    rows = s._request('GET', TRACKER_ID + '/values/' + urllib.request.quote('Email Queue!A1:T1000'), {}).get('values', [])
    head = rows[0]
    ix = {h: i for i, h in enumerate(head)}
    today = dt.date.today().isoformat()
    tracker = {}
    for r in rows[1:]:
        r = r + [''] * len(head)
        subj, status, raw = r[ix['Subject Line']].strip(), r[ix['Status']].strip(), r[ix['Send Date']].strip()
        if not subj or status in ('Sent', 'Skipped'):
            continue
        date = ''
        if raw:
            mm, dd, yy = raw.split('/')
            date = f'20{yy[-2:]}-{int(mm):02d}-{int(dd):02d}'
        tracker[_norm(subj)] = {'subject': subj, 'date': date, 'status': status}
    moments, _, _ = read()
    emails = {_norm(m['What']): m for m in moments if m['Item type'] == 'Email'}
    drift = []
    for k, t in tracker.items():
        m = emails.get(k)
        if t['date'] and t['date'] < today and t['status'] == 'Queued':
            drift.append(f"Email tracker still says Queued for a past date: \"{t['subject']}\" ({t['date']}).")
        if not m:
            if not t['date'] or t['date'] >= today:
                drift.append(f"In the email tracker, not on the calendar: \"{t['subject']}\" ({t['date'] or 'no date'}, {t['status']}).")
            continue
        if (m['Date'] or '') != t['date']:
            drift.append(f"Date differs for \"{t['subject']}\": tracker {t['date'] or 'no date'}, calendar {m['Date'] or 'no date'} ({m['ID']}).")
    for k, m in emails.items():
        if k not in tracker and m['Status'] != 'Done' and (m['Date'] or '9') >= today:
            drift.append(f"On the calendar, not open in the email tracker: \"{m['What']}\" ({m['ID']}, {m['Date'] or 'no date'}).")
    return drift


MOMENT_COLS = ['ID', 'Date', 'End date', 'Time ET', 'Timing note', 'Product', 'Campaign', 'What', 'Channel',
               'Item type', 'Owner role', 'Contributing roles', 'Informed roles', 'Status', 'Decision', 'Asset',
               'Detail link', 'Notes', 'Decided where']
DATE_LIKE = re.compile(r'^\s*(\d{1,4}[/-]\d{1,2}([/-]\d{1,4})?|(mon|tue|wed|thu|fri|sat|sun)\w*\s+\w+\s+\d{1,2}(\s+\d{4})?)\s*$', re.I)


def _serial(iso):
    return (dt.date.fromisoformat(iso) - EPOCH).days


def _raw_rows():
    rows = _get('Moments!A1:T2000')
    return rows[0], [list(r) + [''] * (len(rows[0]) - len(r)) for r in rows[1:]]


def add(items):
    """The one write path. items: list of dicts keyed by column name; Date/End date ISO, Time ET 'HH:MM'."""
    head, rows = _raw_rows()
    seen = {(r[1], _norm(r[7]), r[8]) for r in rows if str(r[7]).strip()}
    nums = [int(str(r[0])[1:]) for r in rows if re.match(r'^M\d+$', str(r[0]))]
    out, skipped = [], []
    for it in items:
        if not str(it.get('What', '')).strip() or not it.get('Owner role'):
            raise SystemExit(f'refused: every row needs What and Owner role: {it}')
        for k in ('Date', 'End date'):
            if it.get(k):
                dt.date.fromisoformat(it[k])  # raises on anything that is not YYYY-MM-DD
        if it.get('End date') and (not it.get('Date') or it['End date'] < it['Date']):
            raise SystemExit(f'refused: End date before Date: {it}')
        note = str(it.get('Timing note', it.get('When', '')) or '')
        if DATE_LIKE.match(note):
            raise SystemExit(f'refused: Timing note holds a date; put it in Date: {note!r}')
        d = _serial(it['Date']) if it.get('Date') else ''
        key = (d, _norm(it['What']), it.get('Channel', ''))
        if key in seen:
            skipped.append(it['What'])
            continue
        seen.add(key)
        nums.append(max(nums or [0]) + 1)
        rec = dict(it, **{'ID': f'M{nums[-1]:03d}', 'Timing note': note})
        rec['Date'] = d
        rec['End date'] = _serial(it['End date']) if it.get('End date') else ''
        if it.get('Time ET'):
            hh, mm = it['Time ET'].split(':')
            rec['Time ET'] = (int(hh) * 60 + int(mm)) / 1440
        out.append([rec.get(h, '') for h in head])
    if out:
        s._request('POST', SHEET_ID + '/values/' + urllib.request.quote('Moments!A1') + ':append',
                   {'valueInputOption': 'RAW', 'insertDataOption': 'INSERT_ROWS'}, {'values': out})
    return [r[0] for r in out], skipped


def audit(fix=False):
    """Check the sheet as a reader would. Returns (fixed, needs_owner)."""
    head, rows = _raw_rows()
    ix = {h: i for i, h in enumerate(head)}
    today = (dt.date.today() - EPOCH).days
    fixed, ask, writes, seen = [], [], [], {}
    for n, r in enumerate(rows, start=2):
        if not str(r[ix['What']]).strip():
            continue
        rid, d, e, note = r[0], r[ix['Date']], r[ix['End date']], r[ix['Timing note']]
        for col, v in (('Date', d), ('End date', e)):
            if v not in ('', None) and not isinstance(v, (int, float)):
                ask.append(f'{rid}: {col} is not a real date ("{v}"). I did not guess it.')
        if isinstance(note, (int, float)):
            lab = (EPOCH + dt.timedelta(days=int(note))).strftime('%B %Y') if note == d and \
                (EPOCH + dt.timedelta(days=int(note))).day == 1 else ''
            if note == d:
                writes.append({'range': f'Moments!E{n}', 'values': [[lab]]})
                fixed.append(f'{rid}: a date in Timing note became "{lab or "blank"}".')
            else:
                ask.append(f'{rid}: Timing note holds a different date than Date. I did not guess which is right.')
        if not r[ix['Owner role']]:
            ask.append(f'{rid}: no owner role.')
        last = e if isinstance(e, (int, float)) else d
        if isinstance(last, (int, float)) and last < today - 1 and r[ix['Status']] not in ('Done', 'Held', 'Cancelled'):
            ask.append(f'{rid} "{r[ix["What"]]}" was due {_date(last)} and still says {r[ix["Status"]]}. Done, moved or dropped?')
        k = (d, _norm(r[ix['What']]), r[ix['Channel']])
        if k in seen:
            ask.append(f'{rid} looks like a copy of {seen[k]} (same date, title and channel).')
        seen.setdefault(k, rid)
    view = s._request('GET', SHEET_ID + '/values/' + urllib.request.quote("'My work'!B4:D2000"),
                      {'valueRenderOption': 'UNFORMATTED_VALUE', 'dateTimeRenderOption': 'SERIAL_NUMBER'}).get('values', [])
    keys = [(r[0] if r and isinstance(r[0], (int, float)) else 99999) + (r[2] if len(r) > 2 and isinstance(r[2], (int, float)) else 0.9999) for r in view]
    if keys != sorted(keys):
        ask.append('The My work view is out of date order. Its formula was changed by hand.')
    if fix and writes:
        s._request('POST', SHEET_ID + '/values:batchUpdate', body={'valueInputOption': 'RAW', 'data': writes})
    return fixed, ask


def post_audit(fixed, ask):
    st = STATE.with_name('launch-calendar-audit.json')
    sig, prev = record_audit(fixed, ask)
    if not ask or prev.get('sig') == sig:
        return False
    msg = ('Launch list check: these need your call. I fixed what was safe and changed no date.\n' +
           '\n'.join('- ' + a for a in ask[:12]) + f'\nList: {SHEET_URL}')
    subprocess.run([sys.executable, str(SEND), '--channel-id', THREAD, '--message', msg], timeout=120)
    return True


def record_audit(fixed, ask):
    """Persist machine findings for the model-led pulse without posting raw rows."""
    st = STATE.with_name('launch-calendar-audit.json')
    sig = hashlib.sha256('\n'.join(sorted(ask)).encode()).hexdigest()
    prev = json.loads(st.read_text()) if st.exists() else {}
    st.parent.mkdir(parents=True, exist_ok=True)
    st.write_text(json.dumps({'sig': sig, 'checked': dt.datetime.now().isoformat(timespec='minutes'),
                              'fixed': fixed, 'ask': ask}, indent=1) + '\n')
    return sig, prev


def post_drift(drift):
    sig, prev = record_drift(drift)
    if not drift or prev.get('sig') == sig:
        return False
    msg = ('Launch calendar check: the HubSpot email tracker and the launch calendar disagree. '
           'I read the tracker only and changed nothing in it.\n' + '\n'.join('- ' + d for d in drift[:12]) +
           f'\nCalendar: {SHEET_URL}\nNothing for you unless a date above is wrong in the calendar.')
    subprocess.run([sys.executable, str(SEND), '--channel-id', THREAD, '--message', msg], timeout=120)
    return True


def record_drift(drift):
    """Persist tracker drift for the model-led pulse without posting raw rows."""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    sig = hashlib.sha256('\n'.join(sorted(drift)).encode()).hexdigest()
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    STATE.write_text(json.dumps({'sig': sig, 'checked': dt.datetime.now().isoformat(timespec='minutes'),
                                 'drift': drift}, indent=1) + '\n')
    return sig, prev


def main(argv):
    cmd = argv[1] if len(argv) > 1 else 'pull'
    if cmd == 'pull':
        print('changed' if pull()[0] else 'no change')
    elif cmd == 'publish':
        publish(force='--force' in argv)
    elif cmd == 'mywork':
        roles, todo, fyi = mywork(argv[2])
        print('Roles:', ', '.join(roles) or 'none')
        print('To do:'), [print(' ', _line(m)) for m in todo]
        print('FYI:'), [print(' ', _line(m)) for m in fyi]
    elif cmd == 'digest':
        print(digest())
    elif cmd == 'check':
        d = check()
        print('\n'.join(d) or 'no drift')
        if '--post' in argv:
            post_drift(d)
    elif cmd == 'audit':
        fixed, ask = audit(fix='--fix' in argv)
        print('\n'.join(['fixed: ' + f for f in fixed] + ['ask: ' + a for a in ask]) or 'clean')
        if '--post' in argv:
            post_audit(fixed, ask)
    elif cmd == 'add':
        ids, skipped = add(json.loads(Path(argv[2]).read_text()))
        print('added', ids, 'skipped duplicates', skipped)
    elif cmd == 'daily':
        fixed, ask = audit(fix=True)
        record_audit(fixed, ask)
        publish()
        drift = check()
        record_drift(drift)
        print(f'quiet maintenance: {len(fixed)} safe fixes, {len(ask)} review candidates, {len(drift)} tracker differences')
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
