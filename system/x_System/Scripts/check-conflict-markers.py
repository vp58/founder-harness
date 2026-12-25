#!/usr/bin/env python3
"""Refuse Markdown files that contain git conflict markers.

Why: a task refresh once committed autostash conflicts into task notes,
and later rank edits carried the markers forward.

A file is flagged only when, outside fenced code blocks, it has an opening
`<<<<<<< ` line, then a `=======` line, then a closing `>>>>>>> ` line, in that
order. A lone `=======` (a setext heading underline) is never enough. Files that
must quote markers in prose can carry a line that is exactly `conflict-markers: allow`.
Scope: *.md only, excluding the obsidian-git plugin code.

Modes:
  --staged          check the index (pre-commit; honours GIT_INDEX_FILE)
  --push            read pre-push stdin and check files changed in the pushed range
  --rev REV         check every changed .md file in REV~1..REV (CI / GitHub API commits)
  FILE ...          check working-tree files (for scripts that write via an API)
Exit 1 and list the files when any are flagged. Exit 0 otherwise.
"""
import re
import subprocess
import sys

ZERO = '0' * 40
EXCLUDE = ('.obsidian/plugins/obsidian-git/',)
OPEN = re.compile(r'^<<<<<<<( |$)')
MID = re.compile(r'^=======\s*$')
CLOSE = re.compile(r'^>>>>>>>( |$)')
FENCE = re.compile(r'^\s*(```|~~~)')
ALLOW = re.compile(r'^conflict-markers: allow\s*$', re.M)
EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'


def in_scope(path):
    return path.endswith('.md') and not any(path.startswith(e) or ('/' + e) in path for e in EXCLUDE)


def has_markers(text):
    if ALLOW.search(text):
        return False
    state, fenced = 0, False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        if OPEN.match(line):
            state = 1
        elif state == 1 and MID.match(line):
            state = 2
        elif state == 2 and CLOSE.match(line):
            return True
    return False


def git(*args):
    return subprocess.run(['git', *args], capture_output=True)


def blob(spec):
    r = git('show', spec)
    return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''


def names(*args):
    r = git(*args, '-z')
    if r.returncode:
        print('check-conflict-markers: git ' + ' '.join(args) + ' failed; refusing (fail closed)', file=sys.stderr)
        sys.exit(2)
    return [p for p in r.stdout.decode('utf-8', 'replace').split('\0') if p]


def blobs(specs):
    """Yield (spec, text) through one git process; one `git show` per file made a large
    push slower than another computer's sync interval, so it lost every race."""
    if not specs:
        return
    # A spec holding a newline would split the request, so read it on its own.
    odd = [s for s in specs if '\n' in s]
    specs = [s for s in specs if '\n' not in s]
    for s in odd:
        yield s, blob(s)
    r = subprocess.run(['git', 'cat-file', '--batch'], input='\n'.join(specs).encode() + b'\n', capture_output=True)
    data, pos = r.stdout, 0
    for s in specs:
        end = data.find(b'\n', pos)
        if r.returncode or end < 0:
            print('check-conflict-markers: git cat-file failed; refusing (fail closed)', file=sys.stderr)
            sys.exit(2)
        head = data[pos:end].split()
        pos = end + 1
        if len(head) == 3 and head[1] == b'blob':
            size = int(head[2])
            yield s, data[pos:pos + size].decode('utf-8', 'replace')
            pos += size + 1
        elif data[pos - 9:pos - 1] == b' missing':
            yield s, ''
        else:
            yield s, blob(s)
            pos += int(head[2]) + 1


def check_rev_range(base, tip):
    paths = [p for p in names('diff', '--name-only', '--diff-filter=ACMR', base, tip) if in_scope(p)]
    return [spec[len(tip) + 1:] for spec, text in blobs([f'{tip}:{p}' for p in paths]) if has_markers(text)]


def main(argv):
    flagged = []
    if argv[:1] == ['--staged']:
        for p in names('diff', '--cached', '--name-only', '--diff-filter=ACMR'):
            if in_scope(p) and has_markers(blob(':' + p)):
                flagged.append(p)
    elif argv[:1] == ['--staged-path'] and len(argv) == 2:
        if in_scope(argv[1]) and has_markers(blob(':' + argv[1])):
            flagged.append(argv[1])
    elif argv[:1] == ['--push']:
        for line in sys.stdin.read().splitlines():
            parts = line.split()
            if len(parts) != 4 or parts[1] == ZERO:
                continue
            local, remote = parts[1], parts[3]
            if remote == ZERO or git('cat-file', '-e', remote + '^{commit}').returncode:
                mb = git('merge-base', local, 'origin/main')
                remote = mb.stdout.decode().strip() if mb.returncode == 0 else EMPTY_TREE
            flagged += check_rev_range(remote, local)
    elif argv[:1] == ['--rev'] and len(argv) == 2:
        flagged = check_rev_range(argv[1] + '~1', argv[1])
    elif argv:
        for p in argv:
            if in_scope(p):
                try:
                    with open(p, encoding='utf-8', errors='replace') as fh:
                        if has_markers(fh.read()):
                            flagged.append(p)
                except OSError:
                    pass
    else:
        print(__doc__)
        return 2
    flagged = sorted(set(flagged))
    if flagged:
        print('BLOCKED: git conflict markers (<<<<<<< / ======= / >>>>>>>) found in:', file=sys.stderr)
        for p in flagged:
            print('  ' + p, file=sys.stderr)
        print('Resolve the markers, then retry. Never bypass with --no-verify.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
