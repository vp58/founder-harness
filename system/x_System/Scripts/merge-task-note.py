#!/usr/bin/env python3
"""Git merge driver for notes with frontmatter (task notes, conversation records).

Usage: merge-task-note.py %O %A %B %P   (base, ours->result, theirs, path)

Task rankers can rewrite the same frontmatter fields, so
plain text merges can produce conflicts that interrupt vault sync.
Merge by field to prevent conflicts when two processes edit
neighbouring fields.
The merge now works on fields, not lines:

* Frontmatter, field by field. Only one side changed a field: that side wins.
  Both changed it: a completed note wins, then the side touched last. Status, snooze
  and completion move together; a snooze still in the future beats a bot's wake-up.
  Every value that loses is appended to logs/merge-dropped-fields.jsonl, and stays in
  the parent commit, so nothing disappears silently.
* Body. A normal 3-way merge; where both sides wrote in one place, both are kept.
* Generated _Task Index.md takes the incoming side (regen-index.py rewrites it).
  A page of your own with that name is merged like any other text.

Exit 1 (git keeps the conflict) if a file cannot be parsed.
"""
import datetime, json, os, re, subprocess, sys, tempfile

GENERATED = '_Task Index.md'
STATE = ('task_status', 'status', 'snooze_until', 'completed')
DONE = {'completed', 'done', 'cancelled'}
KEY = re.compile(r'^([A-Za-z_][\w-]*)\s*:(.*)$')
STAMP = re.compile(r'(\d{4}-\d{2}-\d{2})(?:[T ]+(\d{1,2}):(\d{2})(?::\d{2})?\s*([AP]M)?)?')
VAULT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def split(text):
    """(ordered {field: raw lines}, body) or None when there is no frontmatter."""
    lines = text.split('\n')
    if lines[0].rstrip() != '---':
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == '---'), None)
    if end is None:
        return None
    fields, key = {}, ''
    for line in lines[1:end]:
        m = KEY.match(line)
        if m:
            key = m.group(1)
            if key in fields:
                raise ValueError('duplicate field ' + key)
            fields[key] = [line]
        else:
            fields.setdefault(key, []).append(line)
    return fields, '\n'.join(lines[end + 1:])


def norm(raw):
    """Field value ignoring quoting style; absent, null and empty are the same."""
    if raw is None:
        return ''
    m = KEY.match(raw[0])
    first = (m.group(2) if m else raw[0]).strip()
    if len(raw) == 1 and len(first) > 1 and first[0] == first[-1] and first[0] in '"\'':
        first = first[1:-1].replace("''", "'") if first[0] == "'" else first[1:-1].replace('\\"', '"')
    value = '\n'.join([first] + [x.strip() for x in raw[1:]]).strip()
    return '' if value in ('null', '~', '[]') else value


def stamp(value):
    m = STAMP.search(value or '')
    if not m:
        return ''
    hour = int(m.group(2) or 0)
    if m.group(4):
        hour = hour % 12 + (12 if m.group(4) == 'PM' else 0)
    return '%s %02d:%s' % (m.group(1), hour, m.group(3) or '00')


def merge_fields(base, ours, theirs, today, dropped):
    get = lambda side, k: norm(side.get(k))
    done = [(get(s, 'task_status') or get(s, 'status')).lower() in DONE for s in (ours, theirs)]
    touched = [max(stamp(get(s, k)) for k in ('last_touched', 'last_message_at', 'verified_at')) for s in (ours, theirs)]
    newest = ours if touched[0] >= touched[1] else theirs
    winner = ours if done[0] and not done[1] else theirs if done[1] and not done[0] else newest

    state = [k for k in STATE if k in base or k in ours or k in theirs]
    changed = [any(get(s, k) != get(base, k) for k in state) for s in (ours, theirs)]
    if done[0] != done[1]:
        state_side = winner
    elif changed[0] != changed[1]:
        state_side = ours if changed[0] else theirs
    else:
        parked = [stamp(get(s, 'snooze_until'))[:10] > today and get(s, 'snooze_until') != get(base, 'snooze_until')
                  for s in (ours, theirs)]
        state_side = newest if parked[0] == parked[1] else ours if parked[0] else theirs

    out = {}
    for k in list(ours) + [k for k in theirs if k not in ours]:
        a, b, o = get(ours, k), get(theirs, k), get(base, k)
        if k in state:
            side = state_side
        elif a == b:
            side = ours if k in ours else theirs
        elif b == o:
            side = ours
        elif a == o:
            side = theirs
        elif k == 'message_count' and a.isdigit() and b.isdigit():
            side = ours if int(a) >= int(b) else theirs
        elif stamp(a) and stamp(b) and re.search(r'(_at|_date|_checked|_touched|_pushed|_nudged)$', k):
            side = ours if stamp(a) >= stamp(b) else theirs
        elif k.startswith('card_') and done[0] == done[1] and stamp(get(ours, 'card_state_date')) != stamp(get(theirs, 'card_state_date')):
            side = ours if stamp(get(ours, 'card_state_date')) > stamp(get(theirs, 'card_state_date')) else theirs
        else:
            side = winner
        other = theirs if side is ours else ours
        if get(other, k) not in (get(side, k), o):
            dropped.append({'field': k, 'kept': get(side, k)[:2000], 'dropped': get(other, k)[:2000]})
        if k in side:
            out[k] = side[k]
    return out


def merge_body(base, ours, theirs):
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, text in (('ours', ours), ('base', base), ('theirs', theirs)):
            paths.append(os.path.join(tmp, name))
            with open(paths[-1], 'w', encoding='utf-8', errors='surrogateescape', newline='') as fh:
                fh.write(text)
        run = subprocess.run(['git', 'merge-file', '-p', '-L', 'ours', '-L', 'base', '-L', 'theirs'] + paths,
                             stdout=subprocess.PIPE)
    if run.returncode < 0 or run.returncode > 127:
        raise ValueError('git merge-file failed')
    out, i = [], 0
    lines = run.stdout.decode('utf-8', 'surrogateescape').split('\n')
    while i < len(lines):
        if run.returncode == 0 or lines[i] != '<<<<<<< ours':
            out.append(lines[i]); i += 1
            continue
        mid = lines.index('=======', i)
        end = lines.index('>>>>>>> theirs', mid)
        a, b = lines[i + 1:mid], lines[mid + 1:end]
        text_a, text_b = [x for x in a if x.strip()], [x for x in b if x.strip()]
        if all(x in text_a for x in text_b):
            out += a
        elif all(x in text_b for x in text_a):
            out += b
        else:
            # A heading or fenced block must not run into the other side's text.
            plain = lambda xs: all(re.match(r'\s*- ', x) for x in xs)
            out += a + ([] if plain(text_a) and plain(text_b) else ['']) + b
        i = end + 1
    return '\n'.join(out)


def merge_note(base, ours, theirs, today=None, dropped=None):
    today = today or datetime.date.today().isoformat()
    dropped = [] if dropped is None else dropped
    parts = [split(t) for t in (base or '---\n---\n', ours, theirs)]
    if parts[1] is None or parts[2] is None:
        raise ValueError('no frontmatter')
    if parts[0] is None:
        parts[0] = ({}, base)
    fields = merge_fields(parts[0][0], parts[1][0], parts[2][0], today, dropped)
    head = [line for raw in fields.values() for line in raw]
    return '\n'.join(['---'] + head + ['---', '']) + merge_body(parts[0][1], parts[1][1], parts[2][1])


def main():
    path = sys.argv[4] if len(sys.argv) > 4 else ''
    base, ours, theirs = [open(p, encoding='utf-8', errors='surrogateescape', newline='').read() for p in sys.argv[1:4]]
    if os.path.basename(path) == GENERATED and all('/task-management/scripts/regen-index.py`' in t for t in (ours, theirs)):
        result, dropped = theirs, []
    else:
        dropped = []
        try:
            result = merge_note(base, ours, theirs, dropped=dropped)
        except ValueError as exc:
            print('merge-task-note: %s: %s' % (path, exc), file=sys.stderr)
            return 1 if subprocess.run(['git', 'merge-file', '-L', 'ours', '-L', 'base', '-L', 'theirs',
                                        sys.argv[2], sys.argv[1], sys.argv[3]]).returncode else 0
    with open(sys.argv[2], 'w', encoding='utf-8', errors='surrogateescape', newline='') as fh:
        fh.write(result)
    if dropped:
        try:
            with open(os.path.join(VAULT, 'x_System/Assistant/logs/merge-dropped-fields.jsonl'), 'a') as fh:
                fh.write(json.dumps({'at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                                     'path': path, 'fields': dropped}) + '\n')
        except (OSError, UnicodeError):
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
