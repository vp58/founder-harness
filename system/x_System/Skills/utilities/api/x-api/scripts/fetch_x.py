#!/usr/bin/env python3
"""Fetch a tweet by URL or ID through the OFFICIAL X API.

Use official APIs
with real keys only. This file has no cookie or GraphQL session fallback.

Resolvers:
  official   (default) X API v2 GET /2/tweets via app-only bearer, minted at
             runtime from the consumer key/secret. Costs $0.005 per post read.
  fxtwitter  Free unofficial public mirror, no credential, no cost. Kept as an
             explicit opt in for zero-cost lookups. It is NOT an official
             interface, so it is never the automatic default and never a silent
             fallback. Ask for it deliberately with --resolver fxtwitter.

Usage:
  python3 fetch_x.py --url https://x.com/user/status/123
  python3 fetch_x.py --id 123 --raw
  python3 fetch_x.py --url <url> --resolver fxtwitter     # free, unofficial
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x_client as x  # noqa: E402

FXTWITTER_API = 'https://api.fxtwitter.com/status/{id}'


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Fetch a tweet by URL or ID.')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--url', help='x.com or twitter.com status URL')
    g.add_argument('--id', dest='tweet_id', help='numeric status ID')
    p.add_argument('--raw', action='store_true', help='print full JSON')
    p.add_argument('--resolver', choices=['official', 'fxtwitter'],
                   default='official')
    return p.parse_args()


def extract_tweet_id(url: str | None, raw_id: str | None) -> str:
    if raw_id:
        if not raw_id.isdigit():
            raise SystemExit(f'Not a numeric tweet id: {raw_id}')
        return raw_id
    m = re.search(r'(?:x|twitter)\.com/[^/]+/status(?:es)?/(\d+)', url or '')
    if not m:
        raise SystemExit(f'Could not extract a tweet id from: {url}')
    return m.group(1)


def via_official(tweet_id: str) -> dict:
    res = x.get_tweet(tweet_id)
    t, inc = res['tweet'], res['includes']
    users = {u['id']: u for u in inc.get('users', [])}
    author = users.get(t.get('author_id'), {})
    media = [{'type': m.get('type'),
              'url': m.get('url') or m.get('preview_image_url')}
             for m in inc.get('media', [])]
    return {'resolver': 'official', 'id': t.get('id'),
            'text': x.full_text(t),
            'author_name': author.get('name', ''),
            'author_handle': author.get('username', ''),
            'created_at': t.get('created_at', ''),
            'url': f'https://x.com/{author.get("username", "i")}/status/{t.get("id")}',
            'metrics': t.get('public_metrics', {}), 'media': media}


def via_fxtwitter(tweet_id: str) -> dict:
    req = urllib.request.Request(
        FXTWITTER_API.format(id=tweet_id),
        headers={'User-Agent': 'Harness-xapi-resolver/1.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode('utf-8'))
    t = data.get('tweet') or {}
    if not t:
        raise x.XError('fxtwitter returned no tweet')
    a = t.get('author') or {}
    return {'resolver': 'fxtwitter (unofficial, free)', 'id': str(t.get('id', tweet_id)),
            'text': t.get('text', ''), 'author_name': a.get('name', ''),
            'author_handle': a.get('screen_name', ''),
            'created_at': t.get('created_at', ''), 'url': t.get('url', ''),
            'metrics': {'like_count': t.get('likes'), 'retweet_count': t.get('retweets')},
            'media': [{'type': m.get('type'), 'url': m.get('url')}
                      for m in ((t.get('media') or {}).get('all') or [])]}


def main() -> int:
    args = parse_args()
    tweet_id = extract_tweet_id(args.url, args.tweet_id)
    try:
        result = (via_fxtwitter(tweet_id) if args.resolver == 'fxtwitter'
                  else via_official(tweet_id))
    except x.XError as exc:
        print(f'Fetch failed ({args.resolver}): {exc}', file=sys.stderr)
        print('There is no cookie fallback. Fix the credential or pass '
              '--resolver fxtwitter for a free unofficial lookup.', file=sys.stderr)
        return 1
    if args.raw:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    print(f'Author: {result["author_name"]} (@{result["author_handle"]})')
    if result.get('created_at'):
        print(f'Date: {result["created_at"]}')
    print(f'URL: {result["url"]}')
    print(f'Resolver: {result["resolver"]}')
    print()
    print(result.get('text') or '(no text)')
    if result.get('media'):
        print('\nMedia:')
        for m in result['media']:
            print(f'  - [{m.get("type")}] {m.get("url")}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
