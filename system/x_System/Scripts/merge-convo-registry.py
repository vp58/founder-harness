#!/usr/bin/env python3
"""Git merge driver for x_System/Assistant/conversations/_registry.json.

The cx-chat dispatch system reads this file live, so a text merge that leaves
conflict markers breaks every Discord thread lookup.
Merge rule: union of conversations keyed by session_id; when both sides changed
one conversation, keep the side with the later last_message_at (ties: ours);
by_thread is a union (ours wins on a clash); last_regenerated is the later value.
Usage (git): merge-convo-registry.py %O %A %B. Writes the result to %A.
Exit 0 on a clean merge, 1 if any side is not valid JSON (git then reports a
conflict and vault-sync aborts the merge instead of leaving markers).
"""
import json
import sys


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def main(base_path, ours_path, theirs_path):
    try:
        base, ours, theirs = load(base_path), load(ours_path), load(theirs_path)
    except (OSError, ValueError):
        return 1
    if not all(isinstance(x, dict) for x in (ours, theirs)):
        return 1
    base = base if isinstance(base, dict) else {}
    merged = dict(theirs)
    merged.update(ours)
    convs = {}
    b_c = base.get('conversations') or {}
    o_c = ours.get('conversations') or {}
    t_c = theirs.get('conversations') or {}
    for key in list(o_c) + [k for k in t_c if k not in o_c]:  # keep the writer's order
        o, t = o_c.get(key), t_c.get(key)
        if o is None or t is None:
            # Present on one side only: a new conversation, or a removal on the other.
            one = o if o is not None else t
            if key in b_c and one == b_c[key]:
                continue  # unchanged on one side, removed on the other: honour the removal
            convs[key] = one
        elif o == t or t == b_c.get(key):
            convs[key] = o
        elif o == b_c.get(key):
            convs[key] = t
        else:
            convs[key] = t if str(t.get('last_message_at', '')) > str(o.get('last_message_at', '')) else o
    merged['conversations'] = convs
    threads = dict(theirs.get('by_thread') or {})
    threads.update(ours.get('by_thread') or {})
    merged['by_thread'] = {k: v for k, v in threads.items() if v in convs}
    merged['last_regenerated'] = max(str(ours.get('last_regenerated', '')), str(theirs.get('last_regenerated', '')))
    with open(ours_path, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(merged, indent=2) + '\n')  # same format as conversations/scripts/lib.py
    return 0


if __name__ == '__main__':
    raise SystemExit(main(*sys.argv[1:4]))
