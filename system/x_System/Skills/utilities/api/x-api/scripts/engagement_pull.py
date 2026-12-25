#!/usr/bin/env python3
"""Pull every engagement with one X post through the official X API (read only).

Collects replies (whole conversation), quote posts and reposters, merges them
into a JSON state file and keeps any status/draft fields already in it, so it
can be re-run to pick up new engagement without losing tracker progress.

Usage:
  python3 engagement_pull.py --post-id 100000000006473729 \
      --state x_System/Assistant/state/yourproduct-engagement-x.json

Costs: $0.005 per post returned; respects READ_DAILY_CAP in x_client.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import x_client as x  # noqa: E402

TF = 'created_at,public_metrics,author_id,note_tweet,conversation_id,in_reply_to_user_id,referenced_tweets'
UF = 'username,name,description,public_metrics,verified'


def _get(path: str, params: dict) -> dict:
    led = x.usage_summary()
    if led.get('reads', 0) + int(params.get('max_results', 100)) > x.READ_DAILY_CAP:
        raise x.XError('daily read ceiling would be exceeded')
    q = urllib.parse.urlencode(params)
    data = x._request(f'{x.API}{path}?{q}', headers={'Authorization': f'Bearer {x.app_bearer()}'})
    n = len(data.get('data') or [])
    x.record('read', n, n * x.COST_READ)
    return data


def _paged(path: str, params: dict, limit_pages: int = 5):
    token = None
    for _ in range(limit_pages):
        p = dict(params)
        if token:
            p['pagination_token' if 'search' not in path else 'next_token'] = token
        d = _get(path, p)
        yield d
        token = (d.get('meta') or {}).get('next_token')
        if not token:
            break


def _user_row(u: dict) -> dict:
    return {'handle': u.get('username'), 'name': u.get('name'),
            'followers': (u.get('public_metrics') or {}).get('followers_count', 0),
            'bio': u.get('description', '')}


def pull(post_id: str) -> dict:
    root = _get(f'/2/tweets/{post_id}', {'tweet.fields': TF, 'expansions': 'author_id', 'user.fields': UF})
    root_t = root['data']
    owner = {u['id']: u for u in root.get('includes', {}).get('users', [])}[root_t['author_id']]['username']
    items = []

    def add(kind, d):
        users = {u['id']: u for u in (d.get('includes') or {}).get('users', [])}
        for t in d.get('data') or []:
            u = users.get(t.get('author_id'), {})
            row = _user_row(u)
            row.update({'id': t['id'], 'kind': kind, 'text': x.full_text(t),
                        'created_at': t.get('created_at'),
                        'likes': (t.get('public_metrics') or {}).get('like_count', 0),
                        'url': f"https://x.com/{u.get('username')}/status/{t['id']}",
                        'in_reply_to': next((r['id'] for r in t.get('referenced_tweets') or []
                                             if r['type'] == 'replied_to'), None)})
            items.append(row)

    for d in _paged('/2/tweets/search/recent', {
            'query': f'conversation_id:{post_id}', 'max_results': 100,
            'tweet.fields': TF, 'expansions': 'author_id', 'user.fields': UF}):
        add('reply', d)
    for d in _paged(f'/2/tweets/{post_id}/quote_tweets', {
            'max_results': 100, 'tweet.fields': TF, 'expansions': 'author_id', 'user.fields': UF}):
        add('quote', d)
    reposters = []
    try:
        for d in _paged(f'/2/tweets/{post_id}/retweeted_by', {'max_results': 100, 'user.fields': UF}):
            reposters += [_user_row(u) for u in d.get('data') or []]
            x.record('read', 0, 0)
    except x.XError as e:
        reposters = [{'error': str(e)}]
    own = pull_own_replies(['owner', 'yourproductai'], root_t.get('created_at'))
    # people answering YourProduct's own replies (threads under quote posts are outside the root conversation)
    seen_ids = {i['id'] for i in items}
    try:
        for d in _paged('/2/tweets/search/recent', {
                'query': f'to:yourproductai -from:yourproductai', 'max_results': 100,
                'start_time': root_t.get('created_at'),
                'tweet.fields': TF, 'expansions': 'author_id', 'user.fields': UF}):
            before = len(items)
            add('reply', d)
            items[before:] = [i for i in items[before:] if i['id'] not in seen_ids]
    except x.XError as e:
        print(f'to:yourproductai search failed: {e}', file=sys.stderr)
    return {'post_id': post_id, 'owner': owner, 'own_replies': own, 'root_text': x.full_text(root_t),
            'metrics': root_t.get('public_metrics'), 'items': items, 'reposters': reposters,
            'pulled_at': dt.datetime.now().isoformat(timespec='seconds')}


def pull_own_replies(handles: list[str], since: str | None) -> list[dict]:
    """Every reply our own accounts posted since the launch post, with the exact
    post id each one answers. Status is per post: a reply only closes the post
    it threads under, never every post by the same person."""
    out = []
    for h in handles:
        u = _get(f'/2/users/by/username/{h}', {'user.fields': 'username'})['data']
        for d in _paged(f"/2/users/{u['id']}/tweets", {
                'max_results': 100, 'exclude': 'retweets', 'start_time': since,
                'tweet.fields': TF}):
            for t in d.get('data') or []:
                to = next((r['id'] for r in t.get('referenced_tweets') or [] if r['type'] == 'replied_to'), None)
                if to:
                    out.append({'by': h, 'id': t['id'], 'in_reply_to': to, 'text': x.full_text(t),
                                'created_at': t.get('created_at')})
    return out


def completeness(d: dict) -> dict:
    """Explain X's reply count against what we hold, so a gap is never silent."""
    root = d['post_id']
    direct = [i for i in d['items'] if i['kind'] == 'reply' and i.get('in_reply_to') == root]
    shown = (d.get('metrics') or {}).get('reply_count', 0)
    return {'x_reply_count': shown, 'direct_replies_held': len(direct),
            'gap': shown - len(direct),
            'note': 'X counts can include replies it hides as spam, from protected or deleted accounts; '
                    'a positive gap means re-check by hand'}


def merge(state_path: Path, fresh: dict) -> dict:
    old = json.loads(state_path.read_text()) if state_path.exists() else {}
    keep = {i['id']: i for i in old.get('items', [])}
    seen = {i['id'] for i in fresh['items']}
    # never drop a person: anything an earlier pull found stays, even if search misses it now
    fresh['items'] += [dict(i, missed_by_last_pull=True) for k, i in keep.items() if k not in seen]
    for it in fresh['items']:
        prev = keep.get(it['id'], {})
        for k in ('status', 'draft', 'note', 'priority', 'who'):
            if k in prev:
                it[k] = prev[k]
        it.setdefault('status', 'new')
    fresh['completeness'] = completeness(fresh)
    fresh['items'] = sorted(fresh['items'], key=lambda i: i['created_at'] or '')
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(fresh, indent=2, ensure_ascii=False) + '\n')
    return fresh


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument('--post-id', required=True)
    p.add_argument('--state', required=True)
    a = p.parse_args()
    try:
        data = merge(Path(a.state), pull(a.post_id))
    except x.XError as e:
        print(f'pull failed: {e}', file=sys.stderr)
        return 1
    new = sum(1 for i in data['items'] if i.get('status') == 'new')
    print(f"{len(data['items'])} replies+quotes ({new} without a draft), "
          f"{len(data['reposters'])} reposters; X shows {data['metrics']}")
    print('completeness', json.dumps(data['completeness']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
