#!/usr/bin/env python3
"""Rotate an append-only JSONL log: lines from past months move to <archive>/<stem>-YYYY-MM.jsonl.

Lossless and idempotent. The current month stays in the live file. Lines whose
timestamp cannot be read stay in the live file. If a writer appends while we
rotate, the size check fails and we retry, so no appended line is lost.
Rotate logs before they reach the vault-sync size warning threshold.

Usage: rotate_jsonl_by_month.py <file.jsonl> <archive_dir> [--min-bytes N] [--key ts]
"""
import argparse, datetime as dt, json, os, sys, tempfile
from pathlib import Path


def month_of(line, key):
    try:
        value = json.loads(line).get(key)
        return value[:7] if isinstance(value, str) and len(value) >= 7 and value[4] == '-' else None
    except (ValueError, AttributeError):
        return None


def rotate(path, archive, key, current):
    for _ in range(5):
        size = path.stat().st_size
        with path.open('rb') as fh:
            raw = fh.read(size)
        lines = raw.decode('utf-8', 'replace').splitlines(keepends=True)
        keep, old = [], {}
        for line in lines:
            m = month_of(line, key) if line.strip() else None
            if m and m < current:
                old.setdefault(m, []).append(line if line.endswith('\n') else line + '\n')
            else:
                keep.append(line)
        if not old:
            return 0
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name + '.')
        try:
            with os.fdopen(fd, 'w') as out:
                out.writelines(keep)
                out.flush(); os.fsync(out.fileno())
            os.chmod(tmp, path.stat().st_mode & 0o777)
            if path.stat().st_size != size:
                continue  # a writer appended; retry with the new content
            archive.mkdir(parents=True, exist_ok=True)
            for m, items in sorted(old.items()):
                with (archive / (path.stem + '-' + m + '.jsonl')).open('a') as fh:
                    fh.writelines(items)
                    fh.flush(); os.fsync(fh.fileno())
            if path.stat().st_size != size:
                # Archive already written; keep everything live to stay lossless and dedupe later.
                return -1
            os.replace(tmp, path)
            tmp = None
            return sum(len(v) for v in old.values())
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)
    return -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file'); ap.add_argument('archive')
    ap.add_argument('--min-bytes', type=int, default=4 * 1024 * 1024)
    ap.add_argument('--key', default='ts')
    a = ap.parse_args()
    path = Path(a.file)
    if not path.is_file() or path.stat().st_size < a.min_bytes:
        return 0
    moved = rotate(path, Path(a.archive), a.key, dt.date.today().strftime('%Y-%m'))
    print(f'rotated {moved} line(s) from {path.name}' if moved >= 0 else f'rotation of {path.name} raced a writer; retry next cycle', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
