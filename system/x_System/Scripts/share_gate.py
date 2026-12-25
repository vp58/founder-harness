#!/usr/bin/env python3
"""The one way files leave us for an outside party.

Nothing is shared until the file passes secret_scan.py: its exact bytes, or for a
Google file the Office copy Google makes of it. Any finding, any
unreadable file and any scanner failure blocks. This never replaces Owner's
approval: sharing and replacing both need --approval naming their code or words.

  share_gate.py check PATH [PATH ...] [--for "who"]
        Scan local files before a portal or Dropbox upload. Clean files get a
        receipt; the upload hook lets only files with a receipt go out.
  share_gate.py share DRIVE_ID --to person@example.com [--to ...] --approval "code NN"
        Scan every file under a Drive file or folder as stored in Drive, then
        add view-only access and read the access back.
  share_gate.py replace DRIVE_ID LOCAL --approval "code NN"
        Scan LOCAL, replace the Drive file's content at the same link, read the
        checksum back. Who can open it does not change.
  share_gate.py audit [--alert]
        Re-scan everything any registered recipient can open right now. Catches
        files added to a folder after it was shared. --alert posts to #errors.

Exit 0 clean or done, 1 blocked, 2 could not check (also a block).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import secret_scan  # noqa: E402

STATE = os.path.join(VAULT, 'x_System/Assistant/state')
RECEIPTS = os.path.join(STATE, 'share-gate-receipts.jsonl')
BUYERS = os.path.join(STATE, 'share-gate-recipients.json')
ERRORS_CHANNEL = '100000000007366903'
API = 'https://www.googleapis.com/drive/v3/'
FIELDS = 'id,name,mimeType,size,md5Checksum'
EXPORT = {'document': ('application/vnd.openxmlformats-officedocument.wordprocessingml.document', '.docx'), 'presentation': ('application/vnd.openxmlformats-officedocument.presentationml.presentation', '.pptx'),      # not plain text: that leaves out pictures and link addresses
          'spreadsheet': ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xlsx')}


class Blocked(Exception):
    pass


_token = None
ACCOUNT = 'work'


def token():
    global _token
    if _token is None:
        from google_token_supplier import PROFILES, TokenUnavailable, supply
        for i in range(5):  # the credential read times out when the Mac is overloaded
            try:
                _token = supply(PROFILES[ACCOUNT], 'https://www.googleapis.com/auth/drive').value
                break
            except TokenUnavailable as e:
                if i == 4:
                    raise Blocked('no Google access right now: %s' % e) from None
                time.sleep(3)
    return _token


def call(method, url, body=None, headers=None, raw=False, timeout=120):
    for i in range(4):
        rq = urllib.request.Request(url, data=body, method=method,
                                    headers={'Authorization': 'Bearer ' + token(), **(headers or {})})
        try:
            with urllib.request.urlopen(rq, timeout=timeout) as r:
                b = r.read()
            return b if raw else json.loads(b or b'{}')
        except urllib.error.HTTPError as e:
            # Only reads are retried: a repeated write could act twice.
            if method == 'GET' and e.code in (403, 429, 500, 502, 503) and i < 3:
                time.sleep(3 * (i + 1))
                continue
            raise Blocked('Drive answered %s to %s' % (e.code, method)) from None
        except OSError as e:
            if method != 'GET' or i == 3:
                raise Blocked('Drive not reachable (%s)' % type(e).__name__) from None
            time.sleep(3)


def api(path, **q):
    return API + path + '?' + urllib.parse.urlencode({'supportsAllDrives': 'true', **q})


def listing(q):
    out, page = [], None
    while True:
        p = {'q': q, 'fields': 'nextPageToken,files(%s)' % FIELDS, 'pageSize': 200, 'includeItemsFromAllDrives': 'true'}
        if page:
            p['pageToken'] = page
        r = call('GET', api('files', **p))
        out += r['files']
        page = r.get('nextPageToken')
        if not page:
            return out


def tree(fid, prefix=''):
    f = call('GET', api('files/' + fid, fields=FIELDS))
    if not f['mimeType'].endswith('.folder'):
        return [(prefix + f['name'], f)]
    out, todo = [], [(prefix, fid)]
    while todo:
        pre, d = todo.pop()
        for c in listing("'%s' in parents and trashed=false" % d):
            if c['mimeType'].endswith('.folder'):
                todo.append((pre + c['name'] + '/', c['id']))
            else:
                out.append((pre + c['name'], c))
    return out


def content(f):
    """(name suffix, the bytes to scan): the file itself, or the Office copy of a Google file."""
    if f['mimeType'].startswith('application/vnd.google-apps.'):
        kind = f['mimeType'].rsplit('.', 1)[-1]
        if kind not in EXPORT:
            raise Blocked('%s: Google %s files cannot be read by the scanner' % (f['name'], kind))
        mime, ext = EXPORT[kind]
        return ext, call('GET', api('files/%s/export' % f['id'], mimeType=mime), raw=True)
    b = call('GET', api('files/' + f['id'], alt='media'), raw=True, timeout=300)
    if f.get('md5Checksum') and hashlib.md5(b).hexdigest() != f['md5Checksum']:
        raise Blocked('%s: download did not match Drive' % f['name'])
    return '', b


def receipts():
    out = {}
    if os.path.exists(RECEIPTS):
        for line in open(RECEIPTS):
            if line.strip():
                r = json.loads(line)
                out[r['sha256']] = r
    return out


def rules_version():
    h = hashlib.sha256()
    for p in (secret_scan.__file__, secret_scan.ALLOW_FILE):
        if os.path.exists(p):
            h.update(open(p, 'rb').read())
    return h.hexdigest()[:12]


def write_receipts(items, dest):
    os.makedirs(STATE, exist_ok=True)
    now, ver = time.strftime('%Y-%m-%dT%H:%M:%S%z'), rules_version()
    with open(RECEIPTS, 'a') as f:
        for name, data in items:
            f.write(json.dumps({'sha256': hashlib.sha256(data).hexdigest(), 'md5': hashlib.md5(data).hexdigest(),
                                'name': name, 'for': dest, 'at': now, 'rules': ver}) + '\n')


def require_clean(items, dest):
    if not items:
        raise Blocked('nothing to scan')
    found, problems = secret_scan.scan_items(items)
    secret_scan.report(found, problems)
    if found or problems:
        raise Blocked('%d exposed values, %d unreadable files. Nothing was shared.' % (len(found), len(problems)))
    write_receipts(items, dest)
    print('CLEAN  %d files' % len(items))


def need_approval(text):
    # This can only check that you wrote down what the owner said. It cannot check that they said it, so never make one up.
    if not re.search(r'(?i)\bcode\s*\d{2}\b|https://(?:discord\.com|yourcompany\.slack\.com)/|\byes\b.*\b20\d\d-\d\d-\d\d\b', text or ''):
        raise Blocked('--approval must quote the owner\'s yes with its date (for example: "yes, share it" 2027-01-31), name their two-digit code or link their message')


def buyers():
    return json.load(open(BUYERS)) if os.path.exists(BUYERS) else {}


def cmd_check(a):
    items = list(secret_scan.read_paths(a.paths))
    require_clean(items, a.dest)


def cmd_share(a):
    need_approval(a.approval)
    files = tree(a.id)
    items = []
    for n, f in files:
        ext, b = content(f)
        items.append((n + ext, b))
    require_clean(items, ', '.join(a.to))
    # A file added or changed while we scanned would go out unscanned.
    if sorted((n, f.get('md5Checksum')) for n, f in tree(a.id)) != sorted((n, f.get('md5Checksum')) for n, f in files):
        raise Blocked('the folder changed during the scan; run again')
    reg = buyers()
    for e in a.to:
        reg.setdefault(e.lower(), {'since': time.strftime('%Y-%m-%d'), 'items': []})
        if a.id not in reg[e.lower()]['items']:
            reg[e.lower()]['items'].append(a.id)
    os.makedirs(STATE, exist_ok=True)
    with open(BUYERS, 'w') as f:  # registered first, so an audit always covers a half-finished share
        json.dump(reg, f, indent=1, sort_keys=True)
    for e in a.to:
        call('POST', api('files/%s/permissions' % a.id, sendNotificationEmail='false'),
             json.dumps({'type': 'group' if a.group else 'user', 'role': 'reader', 'emailAddress': e}).encode(),
             {'Content-Type': 'application/json'})
    got = call('GET', api('files/%s/permissions' % a.id, fields='permissions(type,role,emailAddress)'))['permissions']
    have = {p.get('emailAddress', '').lower() for p in got}
    missing = [e for e in a.to if e.lower() not in have]
    if missing:
        raise Blocked('access did not appear for %s' % missing)
    print('SHARED view only with %s' % ', '.join(a.to))


def cmd_replace(a):
    need_approval(a.approval)
    data = open(a.local, 'rb').read()
    require_clean([(os.path.basename(a.local), data)], 'replace ' + a.id)
    perms = 'permissions(id,type,role,emailAddress,domain)'
    before = call('GET', api('files/' + a.id, fields='name,' + perms))
    if before['name'] != os.path.basename(a.local):
        raise Blocked('that Drive file is called %s, not %s' % (before['name'], os.path.basename(a.local)))
    call('PATCH', 'https://www.googleapis.com/upload/drive/v3/files/%s?uploadType=media&supportsAllDrives=true' % a.id,
         data, {'Content-Type': 'application/octet-stream'}, timeout=300)
    after = call('GET', api('files/' + a.id, fields='md5Checksum,' + perms))
    if after['md5Checksum'] != hashlib.md5(data).hexdigest():
        raise Blocked('checksum mismatch after upload')
    key = lambda d: sorted(json.dumps(p, sort_keys=True) for p in d.get('permissions', []))  # noqa: E731
    if key(before) != key(after):
        raise Blocked('access changed during the replace; check the file')
    print('REPLACED %s at the same link, checksum matches, access unchanged' % before['name'])
    print('Old versions: Drive keeps them for people who can edit; viewers cannot open them.')


def cmd_audit(a):
    reg, seen, bad, checked = buyers(), {}, [], 0
    if not reg:
        raise Blocked('no registered recipients')
    # Only a pass under today's rules counts; new rules re-check old files.
    ok = {r['md5'] for r in receipts().values() if r['rules'] == rules_version()}
    for e in sorted(reg):
        for f in listing("'%s' in readers and trashed=false" % e.replace("'", "\\'")):
            if not f['mimeType'].endswith('.folder'):
                seen.setdefault(f['id'], (f, set()))[1].add(e)
    for f, who in seen.values():
        if f.get('md5Checksum') in ok:
            continue
        checked += 1
        try:
            ext, b = content(f)
            found, problems = secret_scan.scan_items([(f['name'] + ext, b)])
        except Blocked as e:
            found, problems = [], [str(e)]
        if found or problems:
            kinds = sorted({x['kind'] for x in found}) + problems
            worst = min([{'key': 0, 'word': 1, 'link': 2}[x['severity']] for x in found] or [1])
            bad.append((worst, f, sorted(who), len(found), kinds))
        else:
            write_receipts([(f['name'], b)], 'audit')
    print('%d files open to %d outside addresses, %d scanned now, %d with findings' % (len(seen), len(reg), checked, len(bad)))
    lines = []
    for _, f, who, n, kinds in sorted(bad, key=lambda x: (x[0], x[1]['name'])):
        lines.append('- [%s](<https://drive.google.com/file/d/%s/view>): %d found (%s). Open to: %s'
                     % (f['name'], f['id'], n, '; '.join(kinds)[:160], ', '.join(who)))
    print('\n'.join(lines))
    if bad and a.alert:
        msg = ('**Exposed values in files an outside recipient can open**\nThe share check re-read every file outside recipients can '
               'open and found values that must not be there. Fix: clean each file with secret_scan.py, then replace it '
               'through share_gate.py on Owner\'s code.\n' + '\n'.join(lines))[:1900]
        r = subprocess.run([sys.executable, os.path.join(VAULT, 'x_System/Scripts/notify.py'),
                            '--channel-id', ERRORS_CHANNEL, '--message', msg], capture_output=True, text=True, timeout=180)
        print('alert posted' if r.returncode == 0 else 'ALERT FAILED: ' + (r.stderr or r.stdout)[-300:])
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--account', choices=('work', 'personal'), default='work', help='the Google account that owns the file')
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check')
    c.add_argument('paths', nargs='+')
    c.add_argument('--for', dest='dest', default='')
    s = sub.add_parser('share')
    s.add_argument('id')
    s.add_argument('--to', action='append', required=True)
    s.add_argument('--group', action='store_true', help='the address is a Google group')
    s.add_argument('--approval', required=True)
    r = sub.add_parser('replace')
    r.add_argument('id')
    r.add_argument('local')
    r.add_argument('--approval', required=True)
    u = sub.add_parser('audit')
    u.add_argument('--alert', action='store_true')
    a = ap.parse_args(argv)
    global ACCOUNT
    ACCOUNT = a.account
    try:
        return {'check': cmd_check, 'share': cmd_share, 'replace': cmd_replace, 'audit': cmd_audit}[a.cmd](a) or 0
    except Blocked as e:
        print('BLOCKED: %s' % e)
        return 1
    except Exception as e:  # never let a crash look like a pass
        print('BLOCKED: check could not finish (%s: %s)' % (type(e).__name__, str(e)[:200]))
        return 2


if __name__ == '__main__':
    sys.exit(main())
