#!/usr/bin/env python3
"""Keep credentials out of agent session logs. Never prints or stores a value.

Why: a shell redirect slip or careless command can print an API token into a
session log, exposing secrets to disk and model context. The
rule "check length only" is a rule about care, and care fails. This makes the
log itself unable to hold the value.

How it works:
  * get-secret.sh calls remember() each time it reads a credential, BEFORE the
    value is handed over. Only salted one-way fingerprints of its long random
    parts are kept, in a private file.
  * hook   PostToolUse hook, every tool. Replaces any known credential, or
           anything shaped like a provider key, in the tool result. Claude Code
           applies this before the result reaches the model or the session log.
           If the check itself breaks, the whole result is withheld.
  * sweep  Masks known credentials that reached a log another way (Codex,
           background output files). Overwrites in place at the same length, so
           a log still being written is never damaged.

Limits: a value with no random part of 20+ characters (a short portal password)
has no fingerprint; security_validator.py blocks printing those directly.
"""
import fcntl
import hashlib
import hmac
import json
import os
import re
import signal
import sys
import time

STORE = os.environ.get('SECRET_GUARD_STORE') or os.path.expanduser('~/.cache/harness-keychain/fingerprints.json')
MASK = '[CREDENTIAL HIDDEN]'
WITHHELD = ('[OUTPUT WITHHELD: the credential guard could not check this result, so it was not logged. '
            'The command did run. Rerun a narrower read-only command to see its result.]')
MIN = 20
RUN = re.compile(r'[A-Za-z0-9_-]{%d,}' % MIN)
# Provider key shapes that open something by themselves. Kept narrow on purpose:
# links and "password = x" text stay visible so normal work is not disturbed.
SHAPES = re.compile(
    r'(?<![A-Za-z0-9_-])(?:'
    r'[MNO][A-Za-z\d_-]{23,27}\.[A-Za-z\d_-]{6}\.[A-Za-z\d_-]{27,}'        # Discord bot
    r'|pat-(?:na|eu)\d-[0-9a-f]{8}-[0-9a-f-]{20,}'                          # HubSpot
    r'|xox[abeoprsc]-[A-Za-z0-9-]{20,}|xapp-\d-[A-Za-z0-9-]{20,}'           # Slack
    r'|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{40,}'
    r'|sk-(?:ant-|proj-|svcacct-|or-)[A-Za-z0-9_-]{20,}'
    r'|(?:sk|rk)_live_[A-Za-z0-9]{10,}|ops_[A-Za-z0-9_-]{60,}'
    r'|lin_(?:api|oauth)_\w{20,}|ntn_\w{35,}|GOCSPX-[\w-]{20,}|ya29\.[\w-]{20,}|1//0[\w-]{30,}'
    r'|SG\.[\w-]{16,}\.[\w-]{16,}|EAA[A-Za-z0-9]{60,}'
    r'|eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{16,}'                              # a sign-in token, such as Microsoft's
    r'|AIza[\w-]{35}|glpat-[\w-]{20,}|npm_[A-Za-z0-9]{36}|pypi-[\w-]{50,}|whsec_[A-Za-z0-9+/]{24,}|(?:sk|rk)_test_[A-Za-z0-9]{16,}'
    r'|shp(?:at|ss|ca|pa)_[a-fA-F0-9]{32}|pat[A-Za-z0-9]{14}\.[a-f0-9]{64}|\d{8,10}:AA[\w-]{33}|hf_[A-Za-z0-9]{34}|xai-[A-Za-z0-9]{60,}'
    r'|sbp_[a-f0-9]{40}|dop_v1_[a-f0-9]{64}|AGE-SECRET-KEY-1[A-Z0-9]{50,}|ATATT3[\w=-]{50,}|figd_[\w-]{30,}|dckr_pat_[\w-]{20,}'
    r'|(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|rediss?|amqps?)://[^\s:/@]{1,80}:(?=[^\s@/]*\d)[^\s@/<>\[$]{10,}@[\w.-]+'
    r'|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]{40,8000}?-----END [A-Z ]*PRIVATE KEY-----'
    r')')


try:      # every kind of key the file scanner knows is hidden here too. Without it the list above still works
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import secret_scan
    KNOWN = [rx for _, level, rx in secret_scan.RULES if level == 'key']
    STAND_IN = secret_scan.PLACEHOLDER
except Exception:
    KNOWN, STAND_IN = [], None


def random_looking(s):
    return len(s) >= MIN and any(c.isdigit() for c in s) and any(c.isalpha() for c in s)


def digest(salt, s):
    return hmac.new(salt, s.encode(), hashlib.sha256).hexdigest()[:32]


def load():
    """(salt, {length: {digest}}). Missing store = nothing read yet on this host."""
    try:
        with open(STORE) as f:
            d = json.load(f)
    except FileNotFoundError:
        return b'', {}
    by = {}
    for h, n in d['prints'].items():
        by.setdefault(int(n), set()).add(h)
    return bytes.fromhex(d['salt']), by


def remember(value):
    """Record fingerprints of one credential (bytes or str). Idempotent."""
    if isinstance(value, bytes):
        value = value.decode('utf8', 'replace')
    parts = {p for p in RUN.findall(value) if random_looking(p)}
    if not parts:
        return 0
    os.makedirs(os.path.dirname(STORE), mode=0o700, exist_ok=True)
    fd = os.open(STORE + '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with open(STORE) as f:
                d = json.load(f)
        except FileNotFoundError:
            d = {'salt': os.urandom(32).hex(), 'prints': {}}
        salt = bytes.fromhex(d['salt'])
        new = {digest(salt, p): len(p) for p in parts}
        if all(h in d['prints'] for h in new):
            return 0
        d['prints'].update(new)
        tmp = '%s.%d' % (STORE, os.getpid())
        out = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(out, 'w') as f:
            json.dump(d, f)
        os.replace(tmp, STORE)
        return len(new)
    finally:
        os.close(fd)


def spans(text, salt, by):
    """[(start, end)] of every known credential part or provider key shape."""
    found = [m.span() for m in SHAPES.finditer(text)]
    found += [m.span('s') for rx in KNOWN for m in rx.finditer(text) if not STAND_IN.search(m['s'])]
    if by:
        seen = {}
        for m in RUN.finditer(text):
            run = m.group()
            if run not in seen:
                hit = []
                if random_looking(run):
                    size = len(run)
                    for n, prints in by.items():
                        if n > size:
                            continue
                        # Glued text (KEY_<value>, \n<value>) shifts the start. Short
                        # runs are checked at every offset, long ones at the edges.
                        gap = size - n
                        at = range(gap + 1) if gap <= 200 else (*range(65), *range(gap - 64, gap + 1))
                        hit += [(i, i + n) for i in at if digest(salt, run[i:i + n]) in prints]
                seen[run] = hit
            found += [(m.start() + a, m.start() + b) for a, b in seen[run]]
    found.sort()
    merged = []
    for a, b in found:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return merged


def mask(text, salt, by):
    out, at = [], 0
    for a, b in spans(text, salt, by):
        out += [text[at:a], MASK]
        at = b
    return ''.join(out) + text[at:]


def walk(x, fn):
    if isinstance(x, str):
        return fn(x)
    if isinstance(x, dict):
        return {fn(k): walk(v, fn) for k, v in x.items()}
    if isinstance(x, list):
        return [walk(v, fn) for v in x]
    return x


def withhold(resp):
    """Same shape as the tool's own result, with every text field replaced."""
    if isinstance(resp, dict) and 'stdout' in resp:
        return {**{k: v for k, v in resp.items() if not isinstance(v, (str, list, dict))},
                'stdout': '', 'stderr': WITHHELD}
    return WITHHELD


def emit(resp):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'updatedToolOutput': resp}}))


def cmd_hook():
    resp = None

    def late(*_):
        raise TimeoutError
    try:
        # Must end before the hook timeout in settings.json, or raw text passes.
        signal.signal(signal.SIGALRM, late)
        signal.alarm(20)
        resp = json.load(sys.stdin).get('tool_response')
        if os.environ.get('SECRET_GUARD_TEST_CRASH'):
            raise RuntimeError
        salt, by = load()
        clean = walk(resp, lambda s: mask(s, salt, by))
        signal.alarm(0)
    except BaseException:
        signal.alarm(0)
        emit(withhold(resp))
        return 0
    if clean != resp:
        emit(clean)
    return 0


def cmd_sweep(dirs, since):
    """In-place, same-length masking. Prints counts and paths only."""
    salt, by = load()
    files = hits = 0
    failed = []
    for d in dirs:
        for root, subs, names in os.walk(os.path.expanduser(d)):
            subs[:] = [s for s in subs if s != 'memory']      # notes an agent keeps for you, not output
            for name in names:
                p = os.path.join(root, name)
                if not name.endswith(('.jsonl', '.log', '.output', '.txt', '.out', '.err', '.json')):
                    continue
                try:
                    st = os.lstat(p)
                    if (st.st_mode & 0o170000) != 0o100000 or st.st_mtime < since:
                        continue
                    files += 1
                    with open(p, 'r+b') as f:
                        # latin-1 maps one byte to one character, so offsets are exact.
                        found = 0
                        while True:
                            at = f.tell()
                            chunk = f.read(8 << 20)
                            if not chunk:
                                break
                            if len(chunk) == 8 << 20:
                                chunk += f.readline()
                            end = f.tell()
                            for a, b in spans(chunk.decode('latin-1'), salt, by):
                                f.seek(at + a)
                                f.write(b'X' * (b - a))
                                found += 1
                            f.seek(end)
                    if found:
                        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
                        hits += found
                        print('masked %d in %s' % (found, p))
                except OSError as e:
                    failed.append('%s (%s)' % (p, type(e).__name__))
    print('sweep: %d files checked, %d masked, %d unreadable' % (files, hits, len(failed)))
    for x in failed[:5]:
        print('unreadable:', x)
    return 1 if failed else 0


def main(a):
    if a[:1] == ['hook']:
        return cmd_hook()
    if a[:1] == ['sweep'] and len(a) >= 3:
        return cmd_sweep(a[2:], time.time() - float(a[1]) * 3600)
    print('usage: secret_output_guard.py hook | sweep HOURS DIR [DIR ...]', file=sys.stderr)
    return 64


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
