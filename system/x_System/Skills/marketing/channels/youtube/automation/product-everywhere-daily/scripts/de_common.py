"""Shared config, sheet and approval helpers for product-everywhere-daily."""
import json, re, sys
from pathlib import Path
VAULT = Path('__HARNESS_HOME__')
SKILL = Path(__file__).resolve().parents[1]
SHARED = VAULT / 'videos/product-everywhere-shared'
MASTERS = Path.home() / 'VideoWork/masters'
CFG_PATH = SKILL / 'config.json'
sys.path.insert(0, str(VAULT / 'x_System/Skills/marketing/aio-outreach/scripts'))
sys.path.insert(0, str(VAULT / 'x_System/Assistant/scripts'))
from approval_code import STATE as LEDGER  # read only: the approval script owns this file
HEAD = ['Queue #', 'Use case', 'Slug', 'Page URL', 'Keyword', 'US searches/mo', 'Story fit', 'Status',
        'Built date', 'Quality check', 'Video (Drive)', 'YouTube title', 'YouTube URL', 'Published date',
        'Page updated', 'Page PR', 'Rating', 'Session link', 'Notes']


TITLE = 'YourProduct - AI Agent for '  # Title formula: "YourProduct - AI Agent for <audience>", e.g. insurance brokers


def title_errors(title, others=()):
    """The YouTube title is TITLE plus who the video is for. No figure, no story line. others = titles of the other versions."""
    who = title[len(TITLE):]
    bad = [] if title.startswith(TITLE) and re.fullmatch(r'[A-Za-z][A-Za-z &-]*[A-Za-z]', who) else [f'the title must be "{TITLE}<who it is for>", for example "{TITLE}insurance brokers": "{title}"']
    if len(title) > 60:
        bad.append(f'the title is over 60 characters: "{title}"')
    if title.lower() in {o.lower() for o in others}:
        bad.append(f'another version already has the title "{title}"')
    return bad


def cfg():
    return json.loads(CFG_PATH.read_text())


def letter(i):
    s, i = '', i + 1
    while i:
        i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return s


def rows():
    """[(sheet row number, {header: value})], columns found by header name, never by position."""
    import sheets_rest as s
    c = cfg(); v = s.values_get(c['sheet_id'], f"'{c['tab']}'!A1:Z300").get('values', [])
    hdr = [h.strip() for h in v[0]]
    missing = [h for h in HEAD if h not in hdr]
    if missing:
        raise SystemExit(f'sheet columns missing: {missing}')
    return hdr, [(i + 2, dict(zip(hdr, r + [''] * (len(hdr) - len(r))))) for i, r in enumerate(v[1:])]


def setcells(rn, **vals):
    """setcells(5, Status='Building'); use a dict with ** for names with spaces."""
    import sheets_rest as s
    c = cfg(); hdr, _ = rows()
    for k, val in vals.items():
        s.values_update(c['sheet_id'], f"'{c['tab']}'!{letter(hdr.index(k))}{rn}", [[val]])


def row_for(slug):
    hits = [(n, r) for n, r in rows()[1] if r['Slug'] == slug]
    if len(hits) != 1:
        raise SystemExit(f'{slug}: expected one sheet row, found {len(hits)}')
    return hits[0]


def redeemed(code, must_contain, ledger=None):
    """True only when Owner's code was redeemed and its approved list holds this exact line."""
    try:
        data = json.loads(Path(ledger or LEDGER).read_text())
    except (OSError, ValueError):
        return False
    for a in data.get('approvals', []):
        m = a.get('manifest'); m = m if isinstance(m, str) else json.dumps(m, ensure_ascii=False)
        if a.get('code') == str(code) and a.get('status') == 'redeemed' and must_contain in m:
            return True
    return False
