#!/usr/bin/env python3
"""Search recent X posts (last 7 days) through the OFFICIAL X API.

The sanctioned way for research workers to answer "has anyone on X ..."
questions. Uses the same app-only bearer as fetch_x.py. Never scrape x.com
with WebFetch (it returns 402) and never use a cookie session.

Cost: $0.005 per post returned. --max caps results (10 to 100, default 20).
Enforces READ_DAILY_CAP from x_client before the request leaves.

Usage:
  python3 search_x.py --query '"example.com" OR url:example.com -is:retweet'
  python3 search_x.py --query 'claude code subscription' --max 50 --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x_client as x  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description='Search recent X posts (7 days).')
    p.add_argument('--query', required=True, help='X v2 search query')
    p.add_argument('--max', type=int, default=20, help='10 to 100 results')
    p.add_argument('--json', action='store_true', help='print raw JSON')
    a = p.parse_args()
    n = max(10, min(100, a.max))
    led = x.usage_summary()
    if led.get('reads', 0) + n > x.READ_DAILY_CAP:
        print(f'blocked: daily read ceiling ({x.READ_DAILY_CAP}) would be exceeded', file=sys.stderr)
        return 2
    params = urllib.parse.urlencode({
        'query': a.query, 'max_results': n,
        'tweet.fields': 'created_at,public_metrics,author_id,entities,note_tweet,article,conversation_id',
        'expansions': 'author_id', 'user.fields': 'username,name'})
    try:
        data = x._request(f'{x.API}/2/tweets/search/recent?{params}',
                          headers={'Authorization': f'Bearer {x.app_bearer()}'})
    except x.XError as e:
        print(f'X search failed: {e}', file=sys.stderr)
        return 1
    rows = data.get('data') or []
    x.record('read', len(rows), len(rows) * x.COST_READ)
    if a.json:
        print(json.dumps(data, indent=2))
        return 0
    users = {u['id']: u for u in (data.get('includes') or {}).get('users', [])}
    print(f'{len(rows)} results for: {a.query}')
    for t in rows:
        u = users.get(t.get('author_id'), {})
        handle = u.get('username', '?')
        print(f"- {t.get('created_at', '')} @{handle} https://x.com/{handle}/status/{t['id']}")
        print('  ' + x.full_text(t).replace('\n', ' '))
    return 0


if __name__ == '__main__':
    sys.exit(main())
