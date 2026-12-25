"""Hook half of share_gate.py: stop file shares that go around the secret scan.

Called by outbound_send_gate_hook.py on every Bash command (Claude and Codex).
violation(command, cwd) returns '' to allow, or the reason to block.

It reads the command and any local script the command runs, and blocks:
  1. a Drive access grant to an address outside our own companies;
  2. an upload to a file request, or of anything from the Data Samples folder,
     unless every file named has a clean receipt from share_gate.py check.
Standard library only: the hook runs with python -I -S.
"""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
RECEIPTS = os.path.join(os.path.dirname(HERE), 'Assistant/state/share-gate-receipts.jsonl')
OURS = ('company.example', 'product.example', 'site-b.example', 'site-c.example', 'ops.example', 'blog.example',
        'site-d.example', 'gserviceaccount.com', 'you@personal.example')
SELF = ('create_google_doc.py', 'share_gate.py', 'share_gate_detect.py', 'secret_scan.py', 'test_share_gate.py')
SCRIPT = re.compile(r'''[^\s"'`;|&()<>]+\.(?:py|js|mjs|cjs|ts|sh)\b''')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
GRANT = re.compile(r'/permissions\b|permissions\(\)\.create|permissions\s+create')
WRITES = re.compile(r'''POST|emailAddress|\.create\(|permissions\s+create''')
UPLOAD = re.compile(r'set_input_files|setInputFiles|file_upload|uploadType=|\bcurl\b[^\n]*(?:\s-F|--form|--upload-file|\s-T\s)|requests\.(?:post|put)')
OUTSIDE = re.compile(r'dropbox\.com/request|Data Samples')
FILES = re.compile(r'''["']((?:~|/)[^"'\n]+\.[A-Za-z0-9]{2,5})["']''')
OPEN = re.compile(r'''type\\*["']?\s*[:=]\s*\\*["']?(?:anyone|domain)\b''')
DOC_SHARE = re.compile(r'create_google_doc\.py\b.*?\s--share\b', re.S)
USE = 'Use x_System/Scripts/share_gate.py (check, share or replace), which scans the exact bytes for exposed keys first.'


def _sources(command, cwd):
    yield command
    for m in list(dict.fromkeys(SCRIPT.findall(command)))[:12]:
        p = os.path.expanduser(m)
        p = p if os.path.isabs(p) else os.path.join(cwd or os.getcwd(), p)
        if os.path.basename(p) in SELF:
            continue
        try:
            if os.path.isfile(p) and os.path.getsize(p) < 1_000_000:
                with open(p, encoding='utf8', errors='replace') as f:
                    yield f.read()
        except OSError:
            continue


def _is_ours(address):
    """The whole domain, or one under it. notacme.com is not acme.com."""
    a = address.lower()
    host = a.rpartition('@')[2]
    return any(a == o.lower() if '@' in o else host == o.lower() or host.endswith('.' + o.lower()) for o in OURS)


def _external(text):
    return sorted({e for e in EMAIL.findall(text) if not _is_ours(e)})


def _receipts():
    try:
        with open(RECEIPTS) as f:
            return {json.loads(x)['sha256'] for x in f if x.strip()}
    except (OSError, ValueError, KeyError):
        return set()


def violation(command, cwd=None):
    # Reading, searching or editing a file is not running it.
    if re.match(r'\s*(?:cat|sed|grep|rg|head|tail|wc|ls|git|diff|less)\b[^;&|\n]*$', command):
        return ''
    for text in _sources(command, cwd):
        if DOC_SHARE.search(text):
            return 'this shares a new document without the secret scan. Make it without --share first. ' + USE
        if GRANT.search(text) and WRITES.search(text):
            if OPEN.search(text):
                return 'this opens a Drive file to anyone with the link, or to a whole company. The owner does that in Drive, by hand.'
            who = _external(text)
            if who:
                return 'this gives an outside address access to a Drive file without the secret scan. ' + USE
        if OUTSIDE.search(text) and UPLOAD.search(text):
            names = [os.path.expanduser(p) for p in FILES.findall(text)]
            files = [p for p in names if os.path.isfile(p) and not p.endswith(('.py', '.js', '.sh', '.json'))]
            good = _receipts()
            if not files:
                return 'this uploads sample data, and the files are not named in full, so they cannot be checked. ' + USE
            for p in files:
                with open(p, 'rb') as f:
                    if hashlib.sha256(f.read()).hexdigest() not in good:
                        return '%s has no clean secret-scan receipt. ' % os.path.basename(p) + USE
    return ''
