#!/usr/bin/env python3
"""Find live credentials in files before they leave us. Never prints a value.

Why this exists: a live third-party key format can slip into an exported file
when an exporter only redacts by a short list of patterns, and
gitleaks' stock rules miss that key format too. So this scanner:
  * reads the exact bytes that will be shared, inside zips and Office files too;
  * looks at the text as written AND decoded (URL, HTML and JSON escapes);
  * runs our rules plus gitleaks' own as a second, independent opinion;
  * fails closed: anything it cannot read is a finding, never a pass.

Findings carry the file, line, kind and a short one-way fingerprint. Values are
never printed, logged or stored.

  secret_scan.py scan PATH [PATH ...] [--json OUT] [--allow-media]
  secret_scan.py clean SRC DST       writes a copy with every hit blanked
  secret_scan.py site DIR            built website: live keys only, skips media

Exit 0 clean, 1 findings, 2 could not scan (treat as a block).
"""
import argparse
import gzip
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import zipfile

ALLOW_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'secret_scan_allow.json')
MARK = '[CREDENTIAL REMOVED]'
MAX_DEPTH, MAX_BYTES = 4, 600 * 1024 * 1024

# (kind, severity, pattern). Group 's' is the secret part; no group = whole match.
# key  = opens a system by itself.  link = a URL that acts without a sign-in.
# word = a value written next to a word such as password.
_V = r'[A-Za-z0-9_.~+/%-]'
RULES = [
    ('Ably key', 'key', r'(?<![\w.-])(?P<s>[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{6}:[A-Za-z0-9_-]{16,})'),
    ('Signed login token (JWT)', 'key', r'(?P<s>eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{5,})'),
    ('Stripe key', 'key', r'\b(?P<s>(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|whsec_[A-Za-z0-9+/]{20,})'),
    ('Slack token', 'key', r'(?P<s>xox[abeoprsc]-[A-Za-z0-9-]{10,}|xapp-\d-[A-Za-z0-9-]{20,})'),
    ('Slack webhook', 'key', r'hooks\.slack\.com/(?:services|workflows|triggers)/(?P<s>[A-Za-z0-9/_-]{20,})'),
    ('Discord webhook', 'key', r'discord(?:app)?\.com/api/webhooks/(?P<s>\d+/[\w-]{30,})'),
    ('Automation webhook', 'key',
     r'(?:hooks\.zapier\.com/hooks/(?:catch|standard)/|webhook\.office\.com/|hook\.(?:[\w-]{1,12}\.)?make\.com/'
     r'|hook\.integromat\.com/|logic\.azure\.com[:\w]*/workflows/|/webhook(?:-test)?/)(?P<s>[\w@/-]{16,})'),
    ('GitHub token', 'key', r'\b(?P<s>gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{40,})'),
    ('AWS key', 'key', r'\b(?P<s>(?:AKIA|ASIA)[0-9A-Z]{16})\b'),
    ('Google key', 'key', r'(?P<s>AIza[0-9A-Za-z_-]{35}|ya29\.[\w-]{20,}|GOCSPX-[\w-]{20,}|\b1//0[\w-]{30,})'),
    ('AI provider key', 'key', r'\b(?P<s>sk-(?:ant-|proj-|svcacct-|or-)[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}|hf_[A-Za-z0-9]{30,}|xai-\w{40,})'),
    ('Azure key', 'key', r'(?<![A-Za-z0-9])(?P<s>[A-Za-z0-9]{52}JQQJ9[A-Za-z0-9]{5,27})'),
    ('Private key file', 'key', r'(?P<s>-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[^"]{0,8000}?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|(?=")|\Z))'),
    ('Vendor key', 'key',
     r'(?<![\w-])(?P<s>SG\.[\w-]{16,}\.[\w-]{16,}|SK[0-9a-f]{32}|pat-(?:na|eu)\d-[0-9a-f-]{30,}|lin_(?:api|oauth)_\w{20,}'
     r'|ntn_\w{35,}|secret_[A-Za-z0-9]{40,}|glpat-[\w-]{20,}|npm_\w{36}|dop_v1_\w{60,}|shp(?:at|ss|ca)_\w{30,}|ATATT3[\w=-]{50,}'
     r'|key-[0-9a-f]{32}|figd_[\w-]{30,}|sntry[su]_[\w=+/-]{30,}|rnd_\w{28,}|re_[A-Za-z0-9]{8}_\w{20,}|dckr_pat_[\w-]{20,}|pypi-[\w-]{50,}|pat[A-Za-z0-9]{14}\.[a-f0-9]{64}|\d{8,10}:AA[\w-]{33}(?![\w-])|AGE-SECRET-KEY-1[A-Z0-9]{50,}'
     r'|EAA[A-Za-z0-9]{60,}|sbp_[0-9a-f]{40}|tk_live_\w{20,}|CFPAT-[\w-]{40,}|PMAK-[\w-]{50,}|rk_live_\w+)'),
    ('Login inside an address', 'key',
     r'\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|rediss?|amqps?|https?|s?ftp|smtps?)://[^\s:/@"\\<>]{1,80}:(?P<s>[^\s@/"\\<>\[]{3,})@[\w.-]+'),
    ('Login header', 'key', r'(?i)\b(?:authorization["\\]*\s*[:=]\s*["\\]*(?:bearer|basic|token)|bearer)\s+(?P<s>[A-Za-z0-9_\-.=+/]{24,})'),
    ('Token in a link', 'link',
     r'(?i)[?&;](?:amp;)?(?:[a-z0-9]+[_-])*(?:key|token|accesstoken|idtoken|auth|sig|signature|apikey|secret|jwt|otp|pwd|passw(?:or)?d|passcode|credential|magic|invite|invitation|ticket)'
     r'=(?P<s>' + _V + r'{12,}=*)'),
    ('Unsubscribe or account link', 'link',
     r'(?i)https?://[^\s"\\<>)]{0,300}?(?:unsub(?:scribe)?|opt[-_]?out|reset[-_]?password|password[-_]?reset|magic[-_]?link|verify[-_]?email|email[-_]?preferences|manage[-_]?preferences|accept[-_]?invit\w*|invitations?|invite)'
     r'[^\s"\\<>)]{0,60}?[/=](?P<s>(?=[\w.%~+-]*\d)' + r'[A-Za-z0-9_.%~+-]{20,}=*)'),
    ('Recording link with password', 'link',
     r'(?i)zoom\.us/(?:j/\d+\?[^\s"\\<>]*?pwd=|rec/(?:share|play|download)/)(?P<s>[\w.~-]{10,})'),
    ('Written password or key', 'word',
     r'(?i)(?<![a-z])(?:pass(?:word|wd|code|phrase)|pwd|api[_ -]?key|secret(?:[_ -]?key)?|client[_ -]?secret|access[_ -]?key|(?:access|auth|refresh|bearer)[_ -]?token|private[_ -]?key)s?'
     r'["\'\\*`]*\s*(?:is\s*:?|:|=>?)\s*["\'\\*`]*(?P<s>(?=[^\s"\'\\,;<>)]*(?:\d|[!@#$%^&*]))[^\s"\'\\,;<>)\[\]{}*]{6,})'),
]
RULES = [(k, s, re.compile(p)) for k, s, p in RULES]
PLACEHOLDER = re.compile(r'(?i)removed|redacted|x{5,}|\*{3,}|<[^>]+>|your[_-]?|example|placeholder|^\$|^time=|\{\{|\.\.\.|^https?:|^(.)\1+$')
MEDIA = ('.mp3', '.mp4', '.m4a', '.wav', '.mov', '.webm', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.heic', '.psd', '.ico', '.woff', '.woff2', '.ttf', '.otf')
OFFICE = ('.zip', '.docx', '.xlsx', '.pptx', '.epub', '.jar', '.whl', '.odt', '.ods')


class CannotScan(Exception):
    pass


def fingerprint(v):
    return hashlib.sha256(v.encode('utf8', 'replace')).hexdigest()[:12]


def allowlist():
    if not os.path.exists(ALLOW_FILE):
        return {}
    d = json.load(open(ALLOW_FILE))
    bad = [k for k, v in d.items() if len(str(v.get('reason', ''))) < 20]
    if bad:
        raise CannotScan('allowlist entry without a real reason: %s' % bad)
    return d


def _decode(t):
    """The same text with URL, HTML and JSON escapes undone."""
    d = t.replace('\\/', '/')
    d = re.sub(r'\\u00([2-7][0-9a-fA-F])', lambda m: chr(int(m.group(1), 16)), d)
    d = html.unescape(d) if '&' in d else d
    for _ in range(2):
        d = urllib.parse.unquote(d) if '%' in d else d
    # Quoted-printable soft breaks split tokens across lines in raw email.
    return re.sub(r'=\r?\n', '', d)


def hits(text):
    """[(kind, severity, value, start, end)] for one string, as written."""
    out, taken = [], []
    for kind, sev, rx in RULES:
        for m in rx.finditer(text):
            v = m.group('s')
            if PLACEHOLDER.search(v) and sev != 'key':
                continue
            if 'REMOVED' in v or 'REDACTED' in v.upper():
                continue
            a, b = m.span('s')
            if any(a < y and b > x for x, y in taken):
                continue
            taken.append((a, b))
            out.append((kind, sev, v, a, b))
    return out


def scan_text(name, text):
    res, seen = [], set()
    for variant, t in (('', text), (' (encoded)', _decode(text))):
        if variant and t == text:
            continue
        for kind, sev, v, a, _ in hits(t):
            fp = fingerprint(urllib.parse.unquote(v))
            if (kind, fp) in seen:
                continue
            seen.add((kind, fp))
            res.append({'file': name, 'line': t.count('\n', 0, a) + 1, 'kind': kind, 'severity': sev,
                        'fingerprint': fp, 'length': len(v), 'via': 'rules' + variant})
    return res


def texts(name, data, depth=0, allow_media=False):
    """Yield (name, text) for every readable part; raise CannotScan otherwise."""
    low = name.lower()
    if depth > MAX_DEPTH:
        raise CannotScan('%s: archives nested too deep' % name)
    if data[:2] == b'\x1f\x8b':
        yield from texts(name + '!gz', gzip.decompress(data), depth + 1, allow_media)
        return
    if data[:4] == b'PK\x03\x04':
        z = zipfile.ZipFile(io.BytesIO(data))
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES:
            raise CannotScan('%s: too large when opened' % name)
        inner_office = low.endswith(OFFICE[1:])
        for i in z.infolist():
            if i.is_dir():
                continue
            if i.flag_bits & 1:
                raise CannotScan('%s: password-protected archive' % name)
            # Pictures inside an Office file are read as media like any other.
            if inner_office and i.filename.lower().endswith(('.bin', '.fntdata', '.odttf', '.emf', '.wmf')):
                continue
            yield from texts(name + '!' + i.filename, z.read(i), depth + 1, allow_media)
        return
    if data[:5] == b'%PDF-':
        exe = shutil.which('pdftotext') or '/opt/homebrew/bin/pdftotext'
        if not os.path.exists(exe):
            raise CannotScan('the free program that reads PDFs is missing. On a Mac: brew install poppler. On Linux: sudo apt install poppler-utils')
        r = subprocess.run([exe, '-layout', '-', '-'], input=data, capture_output=True, timeout=120)
        if r.returncode:
            raise CannotScan('%s: PDF could not be read' % name)
        t = r.stdout.decode('utf8', 'replace')
        if len(t.strip()) < 20 and not allow_media:
            raise CannotScan('%s: PDF has no readable text (a scan or picture)' % name)
        if not allow_media:      # the text says nothing about a picture next to it
            seen = subprocess.run([os.path.join(os.path.dirname(exe), 'pdfimages'), '-list', '-'], input=data, capture_output=True, timeout=120)
            if seen.returncode or len(seen.stdout.splitlines()) > 2:
                raise CannotScan('%s: this PDF has a picture in it; a person has to look at that' % name)
        yield name, t
        return
    if low.endswith(MEDIA) or data[:4] in (b'\x89PNG', b'GIF8', b'RIFF') or data[:3] in (b'\xff\xd8\xff', b'ID3'):
        if not allow_media:
            raise CannotScan('%s: audio, video or picture; a person has to check it' % name)
        return
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        yield name, data.decode('utf16', 'replace')
        return
    if b'\0' in data[:8192]:
        raise CannotScan('%s: unknown binary format' % name)
    yield name, data.decode('utf8', 'replace')


def _gitleaks(parts, values=None):
    """Second opinion. Any failure to run is a block, not a pass.
    values: optional list that receives the raw hits, for clean_text only."""
    exe = shutil.which('gitleaks') or '/opt/homebrew/bin/gitleaks'
    if not os.path.exists(exe):
        raise CannotScan('the free scanner gitleaks is missing. On a Mac: brew install gitleaks. On Linux: github.com/gitleaks/gitleaks/releases')
    # Through memory only: the text and what is found in it never touch the disk.
    whole = '\n\n'.join(t for _, t in parts)
    r = subprocess.run([exe, 'stdin', '--no-banner', '--log-level', 'error', '--exit-code', '0', '--report-format', 'json', '--report-path', '-'],
                       input=whole, capture_output=True, encoding='utf8', errors='replace', timeout=600, cwd='/')
    if r.returncode or not r.stdout.strip():
        raise CannotScan('gitleaks failed (exit %s). It must be version 8.19 or newer' % r.returncode)
    out, seen = [], set()
    for x in json.loads(r.stdout):
        v = x['Secret']
        if 'REMOVED' in v:
            continue
        if values is not None:
            values.append(v)
        where = [(n, t.count('\n', 0, t.find(v)) + 1) for n, t in parts if v in t] or [(parts[0][0] if len(parts) == 1 else 'one of these files', x['StartLine'])]
        for n, line in where:
            if (n, line, v) not in seen:
                seen.add((n, line, v))
                out.append({'file': n, 'line': line, 'kind': 'gitleaks: ' + x['RuleID'], 'severity': 'key',
                            'fingerprint': fingerprint(urllib.parse.unquote(v)), 'length': len(v), 'via': 'gitleaks'})
    return out


def scan_items(items, allow_media=False, second_opinion=True):
    """items: iterable of (name, bytes). Returns (findings, problems)."""
    allowed, parts, problems, found = allowlist(), [], [], []
    for name, data in items:
        try:
            for n, t in texts(name, data, allow_media=allow_media):
                parts.append((n, t))
        except CannotScan as e:
            problems.append(str(e))
        except Exception as e:  # unreadable is never clean
            problems.append('%s: could not be read (%s)' % (name, type(e).__name__))
    for n, t in parts:
        found += scan_text(n, t)
    if second_opinion and parts:
        try:
            known = {(f['file'], f['fingerprint']) for f in found}
            found += [g for g in _gitleaks(parts) if (g['file'], g['fingerprint']) not in known]
        except (CannotScan, subprocess.TimeoutExpired, OSError, ValueError) as e:
            problems.append('second scanner: %s' % e)
    return [f for f in found if f['fingerprint'] not in allowed], problems


def read_paths(paths):
    for p in paths:
        if os.path.isdir(p):
            for a, ds, fs in os.walk(p):
                ds.sort()
                for f in sorted(fs):
                    if f != '.DS_Store':
                        q = os.path.join(a, f)
                        yield os.path.relpath(q, p), open(q, 'rb').read()
        else:
            yield os.path.basename(p), open(p, 'rb').read()


_URL = re.compile(r'https?:(?:\\?/){2}(?:[^\s"<>\\)]|\\u[0-9a-fA-F]{4}|\\/)+')


def clean_text(text):
    """Blank every hit. Encoded hits are blanked where they sit; a link that
    still hides one after that is blanked whole."""
    for _ in range(3):
        hs = sorted(hits(text), key=lambda h: h[3], reverse=True)
        for _, _, _, a, b in hs:
            text = text[:a] + MARK + text[b:]
        if not hs:
            break
    dec = _decode(text)
    if dec != text:
        for _, _, v, _, _ in hits(dec):
            for form in {v, urllib.parse.quote(v, safe=''), urllib.parse.quote(v, safe='-_.~'),
                         urllib.parse.quote(v, safe='').lower(), v.replace('/', '\\/')}:
                text = text.replace(form, MARK)
        if hits(_decode(text)):
            text = _URL.sub(lambda m: MARK if hits(_decode(m.group())) else m.group(), text)
    second = []
    _gitleaks([('text', text)], second)
    for v in sorted(set(second), key=len, reverse=True):
        text = text.replace(v, MARK)
    return text


def report(found, problems, out=sys.stdout):
    agg = {}
    for f in found:
        agg.setdefault((f['file'], f['kind']), []).append(f['line'])
    for (fn, k), ln in sorted(agg.items()):
        print('FOUND  %s: %s, %d (lines %s%s)' % (fn, k, len(ln), ', '.join(map(str, sorted(set(ln))[:6])),
                                                  ', ...' if len(set(ln)) > 6 else ''), file=out)
    for p in problems:
        print('UNREAD ' + p, file=out)


def scan_site(root):
    """Pages anyone can open. Ordinary links are fine there; live keys never are."""
    n, found, allowed = 0, [], allowlist()
    for a, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(a, f)
            if not f.lower().endswith(('.html', '.htm', '.js', '.mjs', '.json', '.txt', '.md', '.csv', '.xml', '.map', '.svg', '.css', '.env', '.yml', '.yaml')):
                continue
            n += 1
            with open(p, encoding='utf8', errors='replace') as h:
                t = h.read()
            t = re.sub(r'base64,[A-Za-z0-9+/=]+', 'base64,', t)  # embedded pictures look random
            found += [x for x in scan_text(os.path.relpath(p, root), t)
                      if x['severity'] == 'key' and x['fingerprint'] not in allowed]
    if not n:
        print('UNREAD no pages found in ' + root)
        return 2
    report(found, [])
    print('%d page files, %s' % (n, 'CLEAN' if not found else '%d live keys' % len(found)))
    return 1 if found else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('scan')
    s.add_argument('paths', nargs='+')
    s.add_argument('--json')
    s.add_argument('--allow-media', action='store_true')
    c = sub.add_parser('clean')
    c.add_argument('src')
    c.add_argument('dst')
    w = sub.add_parser('site')
    w.add_argument('dir')
    a = ap.parse_args(argv)
    if a.cmd == 'site':
        return scan_site(a.dir)
    if a.cmd == 'clean':
        t = open(a.src, encoding='utf8', newline='').read()
        n = clean_text(t)
        if n.count('\n') != t.count('\n'):
            sys.exit('line count changed; not written')
        if a.src.endswith('.jsonl'):
            for line in n.split('\n'):  # not splitlines: real text holds U+2028
                if line.strip():
                    json.loads(line)
        with open(a.dst, 'w', encoding='utf8', newline='') as f:
            f.write(n)
        print('written, %d blanked' % (n.count(MARK) - t.count(MARK)))
        return 0
    found, problems = scan_items(read_paths(a.paths), allow_media=a.allow_media)
    report(found, problems)
    if a.json:
        with open(a.json, 'w') as f:
            json.dump({'findings': found, 'unread': problems}, f, indent=1)
    if problems:
        return 2
    print('CLEAN' if not found else '%d findings' % len(found))
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
