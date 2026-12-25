"""Host-local subscription evidence. Balance changes are never billed to a job."""
from datetime import datetime
import collections
import json
import math
import os
from pathlib import Path
import re
import socket
import sqlite3
import time
from contextlib import closing

ROOT = Path.home()/'.local/state/harness'
DB = ROOT/'subscription-usage.sqlite3'
PERIOD = 14 * 86400


def connect():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if DB.is_symlink():
        raise ValueError('unsafe meter state')
    fd = os.open(DB, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    db = sqlite3.connect(DB, timeout=15)
    db.execute('PRAGMA busy_timeout=15000')
    has_schema = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone())
    if not has_schema:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript("""
          CREATE TABLE IF NOT EXISTS samples(seat TEXT, at REAL, balance REAL, hold REAL);
          CREATE INDEX IF NOT EXISTS seat_at ON samples(seat,at);
          CREATE TABLE IF NOT EXISTS jobs(at REAL, job TEXT, seat TEXT, result TEXT,
                                            input INTEGER, cached INTEGER, output INTEGER);
        """)
    elif str(db.execute('PRAGMA journal_mode').fetchone()[0]).lower() != 'wal':
        db.execute('PRAGMA journal_mode=WAL')
    return db


def observe(seat, balance, at=None):
    """Serialize account observations. Repeated reads don't extend a hold."""
    at = time.time() if at is None else at
    if isinstance(balance, bool):
        raise ValueError('invalid balance')
    value = None if balance is None else float(balance)
    if value is not None and (not math.isfinite(value) or value < 0):
        raise ValueError('invalid balance')
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        last = db.execute('SELECT at,balance,hold FROM samples WHERE seat=? ORDER BY at DESC LIMIT 1',(seat,)).fetchone()
        hold = last[2] if last else 0
        if last and at < last[0]:
            raise ValueError('out-of-order observation')
        if value is not None:
            if last and value < last[1] - 1e-6:
                hold = at + 3600
            if not last or value != last[1] or at-last[0] >= 600:
                db.execute('INSERT INTO samples VALUES(?,?,?,?)',(seat,at,value,hold))
        elif last:
            raise ValueError('balance no longer verifiable')
        return hold if hold > at else None


def record(job, seat, result, usage=None):
    usage = usage or {}
    vals = [usage.get(k) for k in ('input_tokens','cached_input_tokens','output_tokens')]
    vals = [v if type(v) is int and v>=0 else None for v in vals]
    with closing(connect()) as db, db:
        db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?)',(time.time(), job, seat, result, *vals))


def report(days=14):
    start = time.time()-86400*days
    r = dict(host=socket.gethostname(), days=days, balances={}, jobs=[], codex_threads={},
             accounting='Account balance deltas are not job charges. Thread totals include cached tokens; do not add to job counters.')
    if DB.exists():
        with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True,timeout=15)) as db:
            db.execute('PRAGMA busy_timeout=15000')
            db.row_factory=sqlite3.Row
            for row in db.execute('SELECT * FROM samples WHERE at>=? ORDER BY at',(start,)):
                a=r['balances'].setdefault(row['seat'],dict(first=row['balance'],first_at=row['at']))
                a.update(last=row['balance'],last_at=row['at'],net_change=round(row['balance']-a['first'],6),
                         hold_until=row['hold'] if row['hold']>time.time() else None)
            r['jobs']=[dict(x) for x in db.execute("""SELECT job,seat,result,count(*) attempts,
                count(input) measured,sum(input) input,sum(cached) cached,sum(output) output
                FROM jobs WHERE at>=? GROUP BY job,seat,result ORDER BY sum(input) DESC""",(start,))]
    # Retain explicit job labels from the cron and router ledgers. Do not
    # invent token totals for providers without a usage receipt.
    logs = Path(__file__).resolve().parents[1]/'logs'
    for field, path in [('cron',logs/'agent-runs.jsonl'), ('router',logs/'router/decisions.jsonl')]:
        counts = collections.Counter()
        if path.exists():
            with path.open(errors='replace') as lines:
                for line in lines:
                    try:
                        if field=='router' and '"run"' not in line:
                            continue
                        row=json.loads(line)
                        if field=='router' and row.get('event')!='run':
                            continue
                        if datetime.fromisoformat(str(row.get('at') or row.get('started_at')).replace('Z','+00:00')).timestamp()<start:
                            continue
                        job=(row.get('job') or row.get('task_type') or 'unknown').split(':')[0]
                        seat=row.get('served_by') or row.get('agent') or 'none'
                        if re.fullmatch('[a-zA-Z0-9_.-]{1,90}',job):
                            counts[job,seat]+=1
                    except (ValueError,AttributeError,TypeError):
                        continue
        r[field+'_runs']=[dict(job=j,seat=s,runs=n) for (j,s),n in counts.most_common()]
    # Same local thread ledger as the audit. Only match known prefixes, never export prompt text.
    path=Path.home()/'.codex/state_5.sqlite'
    prefixes=(('run an automated site-b blog refresh','site-b-blog-refresh'),
              ('your previous attempt reported site_b_blog_refresh','site-b-blog-refresh-retry'),
              ('run an automated blog refresh','blog-refresh'),('run a fully-automated bofu','yourco-bofu-page'),
              ('write one original buyer guide','site-a-guides'),('publish one article on','site-a-publish'),
              ('you are an adversarial reader','voice-lab'),('you check whether a social','writing-systems'),
              ('you check an email template','template-qa'),('you edit a real saas','template-edit'),
              ('read and execute the cx worker','cx-chat'),('you are the headless worker for the daily yourco','yourco-video'),
              ('read and run every step of x_system/skills/marketing/websites/site-c','site-c-daily'))
    if path.exists():
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            labels={}
            for tid,src,origin,p,n in db.execute("""SELECT id, source,originator,lower(substr(first_user_message,1,200)),tokens_used
                FROM threads WHERE created_at>=? ORDER BY created_at""",(start,)):
                p=p or ''
                job=next((name for prefix,name in prefixes if p.startswith(prefix)), 'unclassified')
                if origin=='codex-discord-bridge':
                    job='codex-discord-bridge'
                elif p.startswith('read /') and '/skills/' in p:
                    skill=p.split('/skills/',1)[1].split('/skill.md')[0]
                    if re.fullmatch('[a-z0-9/_-]+',skill):
                        job=skill
                if 'subagent' in src:
                    try: job=labels.get(json.loads(src)['subagent']['thread_spawn']['parent_thread_id'],job)
                    except (KeyError,ValueError,TypeError): pass
                labels[tid]=job
                d=r['codex_threads'].setdefault(job,dict(threads=0,tokens=0))
                d['threads']+=1
                d['tokens']+=n or 0
    return r
