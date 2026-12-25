#!/usr/bin/env python3
"""Git merge driver for machine-written JSON state and JSONL ledgers.

Usage: merge-state-json.py %O %A %B %P

When multiple processes write these files, one text conflict can stop sync for the whole
vault. .json: 3-way merge by key; a value changed on both sides
takes the side whose document carries the latest timestamp; list additions from both
sides are kept. .jsonl: every row from both sides is kept, except a row that another
row already contains in full. Exit 1 (git keeps the conflict) if anything fails to parse.
"""
import json, re, sys

STAMP = re.compile(r'20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d')
MISSING = object()


def merge(base, ours, theirs, prefer_ours):
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    if isinstance(ours, dict) and isinstance(theirs, dict):
        b, out = base if isinstance(base, dict) else {}, {}
        for k in list(ours) + [k for k in theirs if k not in ours]:
            value = merge(b.get(k, MISSING), ours.get(k, MISSING), theirs.get(k, MISSING), prefer_ours)
            if value is not MISSING:
                out[k] = value
        return out
    if isinstance(ours, list) and isinstance(theirs, list) and isinstance(base, list):
        n = len(base)
        if ours[:n] == base and theirs[:n] == base:   # append-only on both sides
            return ours + [x for x in theirs[n:] if x not in ours[n:]]
    if ours is MISSING or theirs is MISSING:          # deleted here, edited there: keep the edit
        return theirs if ours is MISSING else ours
    return ours if prefer_ours else theirs


def merge_json(base, ours, theirs):
    latest = lambda t: max(STAMP.findall(t), default='')
    docs = [json.loads(t) if t.strip() else MISSING for t in (base, ours, theirs)]
    result = merge(docs[0], docs[1], docs[2], latest(ours) >= latest(theirs))
    indent = re.match(r'[\[{]\n( +)', ours)
    text = json.dumps(result, indent=len(indent.group(1)) if indent else None,
                      ensure_ascii=ours.isascii() and theirs.isascii())
    return text + ('\n' if ours.endswith('\n') else '')


def merge_jsonl(base, ours, theirs):
    rows = []
    for text in (ours, theirs):
        for line in text.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            inside = lambda a, b: isinstance(a, dict) and isinstance(b, dict) and a.items() <= b.items()
            try:
                if text is theirs and any(row == r or inside(row, r) for _, r in rows):
                    continue
                if text is theirs:
                    rows = [(l, r) for l, r in rows if not inside(r, row)]
            except TypeError:
                pass
            rows.append((line, row))
    return ''.join(line + '\n' for line, _ in rows)


def main():
    path = sys.argv[4]
    try:
        texts = [open(p, encoding='utf-8').read() for p in sys.argv[1:4]]
        result = (merge_jsonl if path.endswith('.jsonl') else merge_json)(*texts)
    except (OSError, ValueError) as exc:
        print('merge-state-json: %s: %s' % (path, exc), file=sys.stderr)
        return 1
    with open(sys.argv[2], 'w', encoding='utf-8') as fh:
        fh.write(result)
    return 0


if __name__ == '__main__':
    sys.exit(main())
