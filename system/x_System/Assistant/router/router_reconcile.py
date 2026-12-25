"""Read-only local reconciliation. CLI threads are not billing or account proof."""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import time
import route


def summarize(records, cutoff):
    decisions = {}
    runs, issues, outcomes = Counter(), Counter(), Counter()
    for line in records:
        try:
            row = json.loads(line)
            if datetime.fromisoformat(row['at']).timestamp() < cutoff:
                continue
        except (ValueError, TypeError, KeyError, OverflowError):
            issues['malformed'] += 1
            continue
        rid = row.get('route_id')
        if row.get('event') == 'route' and rid:
            decisions[rid] = row
        if row.get('event') != 'run':
            continue
        seat = row.get('served_by') or 'none'
        runs[seat] += 1
        outcomes['unknown' if row.get('rc') is None else 'failed' if row['rc'] else 'ok'] += 1
        if row.get('empty') or any(a.get('empty') for a in row.get('attempts',[])):
            issues['blank_attempts_in_run'] += 1
        dec = decisions.get(rid)
        if not dec:
            issues['unlinked'] += 1
            if seat in ('codex-max','claude-main'):
                issues['unlinked_reserve'] += 1
            continue
        tried = set()
        for attempt in row.get('attempts') or [{'account':seat}]:
            k = attempt.get('account')
            ranks = dec.get('ranks',{})
            if k == 'none':
                continue
            if k not in ranks:
                issues['outside_decision'] += 1
            elif ranks[k] and any(v < ranks[k] and key not in tried for key,v in ranks.items()):
                issues['reserve_without_prior_attempt'] += 1
            tried.add(k)
    return dict(runs=runs, outcomes=outcomes, flags=issues)


def profile_counts(cutoff):
    # Multiple computers can share a profile. Never attribute threads by folder alone.
    profiles = {}
    reg = route.load_registry()
    for key,a in reg['accounts'].items():
        if a['launcher']=='codex' and route.config_dir(a):
            profiles.setdefault(Path(route.config_dir(a)).resolve(),[]).append(key)
    counts = {}
    for path, keys in profiles.items():
        db = path/'state_5.sqlite'
        if not db.is_file():
            continue
        name = '+'.join(sorted(keys))
        try:
            con = sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=2)
            try:
                counts[name] = con.execute("select count(*) from threads where created_at>=? and originator='codex_exec'",(cutoff,)).fetchone()[0]
            finally:
                con.close()
        except sqlite3.Error:
            counts[name] = 'unavailable'
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--hours',type=float,default=2)
    args = parser.parse_args()
    if not 0 < args.hours <= 744:
        parser.error('hours must be positive and at most 744')
    cutoff = time.time()-3600*args.hours
    with open(route.DECISIONS) as src:
        data = summarize(src,cutoff)
    data.update(host=os.uname().nodename.split('.')[0],hours=args.hours,
                cli_threads_by_profile_not_seat=profile_counts(cutoff))
    print(json.dumps(data,sort_keys=True))
