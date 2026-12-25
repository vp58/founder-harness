#!/usr/bin/env python3
"""Publish a post or thread to X through the OFFICIAL API, OAuth 2.0 user context.

The bird/cookie path is unsupported. This publishes via
POST /2/tweets using a refresh-token-backed user context that renews itself, so
it does not silently expire the way the browser session did.

SAFETY, in order:
  1. Dry run is the DEFAULT. Publishing requires --confirm.
  2. Owner's standing rule: nothing goes out under their name without them
     approving the exact content. --confirm means they approved this exact text.
  3. Hard ceilings live in x_client.py: 5 posts/day, 50 posts/month.
  4. The projected cost is printed before anything is sent.

COST: $0.015 a plain post, $0.20 if the post contains a URL.

Usage:
  python3 post_x.py "text"                      # dry run, shows cost
  python3 post_x.py "part 1" "part 2"           # dry run of a thread
  python3 post_x.py "text" --confirm            # publishes
  python3 post_x.py --whoami                    # verify identity, posts nothing
  python3 post_x.py --usage                     # spend so far
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x_client as x  # noqa: E402

LIMIT = 280


def main() -> int:
    p = argparse.ArgumentParser(description='Post to X via the official API.')
    p.add_argument('text', nargs='*', help='post text; multiple become a thread')
    p.add_argument('--confirm', action='store_true',
                   help='actually publish. Without this it is a dry run.')
    p.add_argument('--whoami', action='store_true',
                   help='verify the user context. Publishes nothing.')
    p.add_argument('--usage', action='store_true', help='show spend so far')
    args = p.parse_args()

    if args.usage:
        print(json.dumps(x.usage_summary(), indent=2))
        return 0

    if args.whoami:
        try:
            me = x.whoami()
        except x.XError as exc:
            print(f'User context not available: {exc}', file=sys.stderr)
            return 1
        print(f'Authorised as @{me.get("username")} ({me.get("name")}), id {me.get("id")}')
        return 0

    if not args.text:
        p.error('give at least one text, or use --whoami / --usage')

    over = [(i, len(t)) for i, t in enumerate(args.text, 1) if len(t) > LIMIT]
    if over:
        for i, n in over:
            print(f'Part {i} is {n} characters, over the {LIMIT} limit.',
                  file=sys.stderr)
        return 2

    cost, lines = x.project_post_cost(args.text)
    print(f'{len(args.text)} post(s), projected cost ${cost:.3f}')
    for line in lines:
        print(line)
    led = x.usage_summary()
    print(f'Today so far: {led.get("posts", 0)}/{x.POST_DAILY_CAP} posts. '
          f'This month: {led.get("month_posts", 0)}/{x.POST_MONTHLY_CAP}.')
    print()
    for i, t in enumerate(args.text, 1):
        print(f'--- part {i} ({len(t)} chars) ---\n{t}\n')

    if not args.confirm:
        print('DRY RUN. Nothing was published. Add --confirm to publish, and only '
              'after Owner has approved this exact text.')
        return 0

    try:
        posted = x.post_tweets(args.text, confirm=True)
    except x.XError as exc:
        print(f'Publish failed: {exc}', file=sys.stderr)
        print('Nothing was published. There is no cookie fallback.', file=sys.stderr)
        return 1
    for d in posted:
        print(f'Published: https://x.com/i/status/{d["id"]}')
    print(f'Spend now: {json.dumps(x.usage_summary())}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
