#!/usr/bin/env python3
"""Live post stats for drafts: read fresh, record the read time, block stale numbers.

Rule live-stats-in-drafts: never let stale social metrics linger in drafts.
For example, a morning content job might read a
launch post's stats once (e.g., 100,000 views, 600 bookmarks, 40 reposts)
and those same figures sat in social drafts and a teammate's Slack card
for 14 hours; by evening, live bookmarks had fallen to 585, so
"600 people bookmarked it" had become false.

The stake: a number in a post under Owner's name, or in a message to a teammate,
is a public claim. It has to be true when it is shown and when it goes out.

Commands
  read  --id ID                 live read through the official X API, logged with its time
  check --file F [--id ID]      re-read live and compare every stat figure in F (exit 3 stale,
                                exit 4 cannot read fresh, exit 0 pass or no stats)
  refresh --file F --out O      write O with every stat figure replaced by the live value
  guard(texts)                  import hook for publishers: SystemExit with a plain reason

A figure counts as a stat when it equals a value this ledger ever recorded for a
tracked post (every read is logged), or when --id is given and it is close to a live
metric. A figure passes only if it is not above the live value and not more than
TOLERANCE below it. Unreadable live stats block (fail closed); they never pass.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
LEDGER = HERE.parent / 'state' / 'stat_reads.jsonl'
TRACKED = HERE.parent / 'state' / 'tracked_posts.json'
FIELDS = {
    'impression_count': 'views', 'bookmark_count': 'bookmarks', 'retweet_count': 'reposts',
    'like_count': 'likes', 'reply_count': 'replies', 'quote_count': 'quote posts',
}
TOLERANCE = 0.01      # a figure may lag the live count by at most 1 percent
MIN_ABS_SLACK = 2     # or by 2, whichever is larger (small counts move by ones)
NUM_RE = re.compile(r'(?<![\w.])(\d{1,3}(?:,\d{3})+|\d{2,})(?![\w])')


def _et(ts: dt.datetime) -> str:
    try:
        from zoneinfo import ZoneInfo
        t = ts.astimezone(ZoneInfo(_owner_settings.time_zone()))
    except Exception:
        t = ts
    return t.strftime('%b %-d, %-I:%M %p ET')


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def tracked() -> dict:
    try:
        return json.loads(TRACKED.read_text())
    except Exception:
        return {}


def history() -> list[dict]:
    if not LEDGER.exists():
        return []
    out = []
    for line in LEDGER.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def live_read(tweet_id: str, source: str = 'live_stats.py') -> dict:
    """Official X API read. Raises on any failure (callers fail closed)."""
    import x_client as x
    res = x.get_tweet(tweet_id)
    m = (res.get('tweet') or {}).get('public_metrics') or {}
    if not m:
        raise RuntimeError('X API returned no public metrics for post ' + tweet_id)
    rec = {'tweet_id': tweet_id, 'read_at': _now().isoformat(), 'metrics': m, 'source': source}
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open('a') as f:
        f.write(json.dumps(rec) + '\n')
    return rec


def _num(s: str) -> int:
    return int(s.replace(',', ''))


def stat_figures(text: str, tweet_ids: list[str] | None = None) -> list[tuple[str, int, str, str]]:
    """(raw, value, tweet_id, metric) for every figure that is a recorded stat of a tracked post."""
    hist = history()
    ids = tweet_ids or sorted({h['tweet_id'] for h in hist} | set(tracked()))
    seen = {}
    for h in hist:
        if h['tweet_id'] not in ids:
            continue
        for k, v in (h.get('metrics') or {}).items():
            if k in FIELDS and isinstance(v, int) and v >= 20:
                seen.setdefault(v, (h['tweet_id'], k))
    out = []
    for m in NUM_RE.finditer(text):
        raw = m.group(1)
        v = _num(raw)
        if 1900 <= v <= 2100 and ',' not in raw:
            continue  # a year
        if v in seen:
            if v < SMALL_STAT and not _stat_context(text, m):
                continue  # a small figure that is not about post stats
            out.append((raw, v, *seen[v]))
    return out


# Incident: a blog change log contained a percentage (e.g., "44% overlap") that happened to
# match a tracked post's repost count, so the gate tried a live X read, a second computer
# could not read the X key, and the whole Slack update was blocked. A figure under SMALL_STAT counts as a
# post stat only when a stat word sits right next to it ("42 reposts", "likes: 880") and it is
# not a percentage. Large figures (exact matches like 100,000) still count anywhere.
# A word like "shared" near a calendar date can match
# STAT_WORD_RE while the day matches a tracked post's quote_count, causing a spurious X API
# call (and a block on a transient Keychain timeout) over a calendar date. Skip calendar dates
# and clock times for figures under SMALL_STAT.
SMALL_STAT = 1000
STAT_WORD_RE = re.compile(r'view|impression|bookmark|repost|retweet|like|repl|quote|engagement|share|save', re.I)
_MONTHS = (
    r'Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|'
    r'Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?'
)
MONTH_BEFORE_RE = re.compile(r'\b(?:' + _MONTHS + r')\.?\s+$', re.I)
MONTH_AFTER_RE = re.compile(r'^\s+(?:' + _MONTHS + r')\.?\b', re.I)
ISO_DATE_BEFORE_RE = re.compile(r'\b\d{4}-\d{1,2}-$')
SLASH_DATE_BEFORE_RE = re.compile(r'(?<!\d)(?:0?[1-9]|1[0-2])/$')
SLASH_DATE_AFTER_RE = re.compile(r'^/(?:0?[1-9]|1[0-2])/\d{2,4}\b')
TIME_BEFORE_RE = re.compile(r'\b\d{1,2}:$')
TIME_AFTER_RE = re.compile(r'^:\d{2}\b')


def _is_date_or_time(text: str, m: re.Match, v: int) -> bool:
    if ',' in m.group(1):
        return False
    before = text[max(0, m.start() - 20):m.start()]
    after = text[m.end():m.end() + 20]
    if 1 <= v <= 31:
        if MONTH_BEFORE_RE.search(before) or MONTH_AFTER_RE.search(after):
            return True
        if ISO_DATE_BEFORE_RE.search(before):
            return True
        if SLASH_DATE_BEFORE_RE.search(before) and not after.startswith('/'):
            return True
        if SLASH_DATE_AFTER_RE.search(after):
            return True
    if 0 <= v <= 59 and (TIME_BEFORE_RE.search(before) or TIME_AFTER_RE.search(after)):
        return True
    return False


def _stat_context(text: str, m: re.Match) -> bool:
    v = _num(m.group(1))
    if _is_date_or_time(text, m, v):
        return False
    after = text[m.end():m.end() + 30]
    if after.lstrip().startswith(('%', 'percent')):
        return False
    before = text[max(0, m.start() - 30):m.start()]
    return bool(STAT_WORD_RE.search(after.split('\n')[0]) or STAT_WORD_RE.search(before.split('\n')[-1]))


def _closest_metric(v: int, metrics: dict) -> str | None:
    best, bd = None, None
    for k in FIELDS:
        lv = metrics.get(k)
        if not isinstance(lv, int) or lv < 20:
            continue
        d = abs(lv - v) / max(lv, 1)
        if d <= 0.15 and (bd is None or d < bd):
            best, bd = k, d
    return best


def evaluate(text: str, tweet_id: str | None = None, source: str = 'check') -> dict:
    """Re-read live and judge each stat figure. Never passes on a failed read."""
    figs = stat_figures(text, [tweet_id] if tweet_id else None)
    ids = sorted({f[2] for f in figs} | ({tweet_id} if tweet_id else set()))
    if not ids:
        return {'status': 'no_stats', 'figures': []}
    reads, problems, rows = {}, [], []
    for tid in ids:
        try:
            reads[tid] = live_read(tid, source)
        except Exception as e:  # noqa: BLE001
            return {'status': 'unreadable', 'tweet_id': tid,
                    'reason': f'could not read post {tid} live from the X API ({type(e).__name__}: {e}); '
                              'a number that cannot be read fresh blocks the draft'}
    if tweet_id and not figs:
        # no ledger match yet: map each figure to its closest live metric
        met = reads[tweet_id]['metrics']
        for m in NUM_RE.finditer(text):
            v = _num(m.group(1))
            k = _closest_metric(v, met)
            if k:
                figs.append((m.group(1), v, tweet_id, k))
    for raw, v, tid, k in figs:
        lv = reads[tid]['metrics'].get(k)
        slack = max(MIN_ABS_SLACK, int(lv * TOLERANCE)) if isinstance(lv, int) else 0
        ok = isinstance(lv, int) and v <= lv and lv - v <= slack
        rows.append({'figure': raw, 'metric': FIELDS[k], 'live': lv, 'ok': ok})
        if not ok:
            problems.append(f'{raw} {FIELDS[k]} in the draft, live now {lv:,}')
    r0 = next(iter(reads.values()))
    return {'status': 'stale' if problems else 'pass', 'figures': rows, 'problems': problems,
            'read_at': r0['read_at'], 'read_at_et': _et(dt.datetime.fromisoformat(r0['read_at'])),
            'metrics': {t: reads[t]['metrics'] for t in reads}}


def refreshed_text(text: str, result: dict, tweet_id: str | None = None) -> str:
    """Replace each stat figure with its live value, same comma style."""
    figs = stat_figures(text, [tweet_id] if tweet_id else None)
    if tweet_id and not figs:
        met = result['metrics'][tweet_id]
        for m in NUM_RE.finditer(text):
            k = _closest_metric(_num(m.group(1)), met)
            if k:
                figs.append((m.group(1), _num(m.group(1)), tweet_id, k))
    out = text
    for raw, _v, tid, k in sorted(figs, key=lambda f: -len(f[0])):
        lv = result['metrics'][tid][k]
        new = f'{lv:,}' if (',' in raw or lv >= 1000) else str(lv)
        out = re.sub(r'(?<![\w.,])' + re.escape(raw) + r'(?![\w])', new, out)
    return out


def write_sidecar(path: Path, result: dict) -> None:
    Path(str(path) + '.stats.json').write_text(json.dumps(
        {'checked_at': _now().isoformat(), 'read_at': result.get('read_at'),
         'read_at_et': result.get('read_at_et'), 'metrics': result.get('metrics'),
         'figures': result.get('figures')}, indent=1))


def guard(texts: list[str], label: str = 'post') -> None:
    """Publisher and stager hook. SystemExit with a plain reason on stale or unreadable stats."""
    for i, t in enumerate(texts):
        r = evaluate(t, source=f'guard:{label}')
        if r['status'] == 'unreadable':
            raise SystemExit(f'BLOCKED (live-stats-in-drafts): part {i + 1}: {r["reason"]}.')
        if r['status'] == 'stale':
            raise SystemExit('BLOCKED (live-stats-in-drafts): part ' + str(i + 1) + ' carries stale numbers ('
                             + '; '.join(r['problems']) + f', read {r["read_at_et"]}). Run: python3 '
                             'x_System/Skills/utilities/api/x-api/scripts/live_stats.py refresh --file <draft> '
                             '--out <new draft>, then rerun the anti-slop and writing-system checks on the new bytes.')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('read'); p.add_argument('--id', required=True)
    for name in ('check', 'refresh'):
        p = sub.add_parser(name)
        p.add_argument('--file', required=True)
        p.add_argument('--id')
        if name == 'refresh':
            p.add_argument('--out', required=True)
    a = ap.parse_args()
    if a.cmd == 'read':
        r = live_read(a.id, 'read')
        print(json.dumps({**r, 'read_at_et': _et(dt.datetime.fromisoformat(r['read_at']))}, indent=1))
        return 0
    text = Path(a.file).read_text()
    r = evaluate(text, a.id, a.cmd)
    if a.cmd == 'refresh' and r['status'] in ('stale', 'pass'):
        Path(a.out).write_text(refreshed_text(text, r, a.id))
        r2 = evaluate(Path(a.out).read_text(), a.id, 'refresh-verify')
        write_sidecar(Path(a.out), r2)
        r = {**r2, 'refreshed_from': a.file, 'out': a.out}
    elif r['status'] == 'pass':
        write_sidecar(Path(a.file), r)
    print(json.dumps(r, indent=1))
    return {'pass': 0, 'no_stats': 0, 'stale': 3, 'unreadable': 4}[r['status']]


if __name__ == '__main__':
    sys.exit(main())
