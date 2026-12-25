"""Lets one folder live on many computers, each with its own paths. Git runs this file; it needs nothing but Python.

In the shared repository every path to the folder or the home directory is a stand-in (__HARNESS_HOME__, __HOME__).
Each computer sees its own real paths. `filter` does that swap as git reads and writes files, and `merge` joins two
versions of a small JSON file by key, so two computers can each add a line.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE, HOME = b"__HARNESS_HOME__", b"__HOME__"


def _default(before: bytes) -> bool:
    """Does this end in the name part of a shell default, such as ${X, ${1, ${!name or ${a[b[0]]? The dash and the path come next."""
    at = len(before)
    if before.endswith(b"]"):
        depth = 0
        while at:
            at -= 1
            depth += {b"]": 1, b"[": -1}.get(before[at:at + 1], 0)
            if not depth:
                break
    return re.search(rb"\$\{(?:!?\w+|[@*#?$!-])$", before[:at]) is not None


def clean(data: bytes, roots: list[str], home: str) -> bytes:
    """This computer's paths become stand-ins. A binary file is left as it is."""
    if b"\0" in data[:8000]:
        return data
    for path, mark in [*((r, HERE) for r in roots), (home, HOME)]:
        if path and path != "/":
            # A short home such as /root is also the end of /mnt/root, so there it counts only where a path can begin:
            # after a space or sign, an option (-I/root/include), a shell default (${X:-/root}), a written \n, or a colour code.
            begins = rb"((?<![\w.})~*-])(?:-[A-Za-z]+)?|:-|\\[abfnrtv]|\[[\d;]*m|(?<=-))" if path.count("/") == 1 else b"()"
            unsure = path.count("/") == 1
            data = re.sub(begins + re.escape(path.encode()) + rb"(?![\w-])", lambda m, mark=mark, unsure=unsure: m[0] if unsure and not m[1] and m.string[:m.start()].endswith(b"-")
                          and not _default(m.string[max(0, m.start() - 500):m.start() - 1]) else m[1] + mark, data)
    return data


def smudge(data: bytes, root: str, home: str) -> bytes:
    """Stand-ins become this computer's paths."""
    if b"\0" in data[:8000]:
        return data
    return data.replace(HERE, root.encode()).replace(HOME, home.encode())


def merge(base, ours, theirs, agreed: bool = False):
    """Three versions of a JSON object into one. A key only one side changed takes that side; both changed keeps ours.
    With agreed (the list of computers and jobs): off and removed win, then what the others already have."""
    if not (isinstance(ours, dict) and isinstance(theirs, dict)):
        if agreed and isinstance(base, dict):      # one side took a computer out, the other has a new one under its name: that one stays
            for new in (ours, theirs):
                if isinstance(new, dict) and new.get("id") != base.get("id"):
                    return new
        if agreed and ours != base and theirs != base:
            if all(isinstance(v, list) and v for v in (base, ours, theirs)) and ours[:len(base)] == theirs[:len(base)] == base:      # both only added to the end, such as a backup each
                return [*theirs, *(v for v in ours if v not in theirs)]
            return KeyError if KeyError in (ours, theirs) else theirs
        return theirs if ours == base else ours
    base, out = base if isinstance(base, dict) else {}, {}
    for k in [*ours, *(k for k in theirs if k not in ours)]:
        b, o, t = (d.get(k, KeyError) for d in (base, ours, theirs))
        got = merge(b, o, t, agreed)
        if got is not KeyError:
            out[k] = got
    if agreed and isinstance(out.get("jobs"), dict) and isinstance(out.get("computers"), dict):
        out["jobs"] = _jobs(base, ours, theirs, out["computers"])
    return out


def _jobs(base: dict, ours: dict, theirs: dict, computers: dict) -> dict:
    """Which computers run which job. Each job is joined as one thing, its computers with the marks of their turns, so no computer
    stays on a job without the mark its yes belongs to. A computer that was taken out is on none."""
    out, sides = {}, [d.get("jobs") or {} for d in (base, ours, theirs)]
    for name in dict.fromkeys([*sides[1], *sides[2]]):
        b, o, t = (s.get(name) for s in sides)
        turns = lambda j: (j or {}).get("turns") or {}
        if o == b or t == b:
            job = t if o == b else o
        elif not o or not t:      # turned off wins, unless it only went because its computer was taken out: then who was added meanwhile stays
            left, gone_from = o or t, theirs if o else ours
            was = (b or {}).get("on", [])
            job = None
            if was and not set(was) & set(gone_from.get("computers") or {}):
                job = {**left, "on": [c for c in left["on"] if c not in was or turns(left).get(c) != turns(b).get(c)]}
        else:
            job, first = t, (b or {}).get("on") or []
            if first and o["on"][:len(first)] == t["on"][:len(first)] == first:      # both only added to the end, such as a backup each
                job = {**t, "on": [*t["on"], *(c for c in o["on"] if c not in t["on"])]}
            marks = {c: turns(t).get(c) if c not in o["on"] or c in t["on"] and turns(t).get(c) != turns(b).get(c) else turns(o).get(c) for c in job["on"]}
            job = {**job, "turns": marks}
        if job and (on := [c for c in job["on"] if c in computers]):
            out[name] = {**job, "on": on}
            if "turns" in job:
                out[name]["turns"] = {c: m for c, m in job["turns"].items() if c in on and m}
                if not out[name]["turns"] and "turns" not in (t or o):
                    del out[name]["turns"]
    return out


KEY = re.compile(r"([a-z_]+):")


def _settings(text: str) -> dict[str, str]:
    """owner.yaml in pieces: each setting with the list lines under it, and every other line under its own text."""
    out, last = {}, ""
    for line in text.splitlines():
        if m := KEY.match(line):
            last = m[1]
            out[last] = line
        elif last and re.match(r"\s*- ", line):
            out[last] += "\n" + line
        else:
            last, n = "", 0
            while (at := f"\0{line}\0{n}") in out:      # the same heading or an empty line, once more
                n += 1
            out[at] = line
    return out


def _not_flat(text: str) -> bool:
    """A setting written twice, or one that goes on below its line: joining those piece by piece would choose for the owner."""
    keys = [m[1] for line in text.splitlines() if (m := KEY.match(line))]
    return len(keys) != len(set(keys)) or any(line.strip() and not re.match(r"\s*(#|- )|---|\.\.\.", line) and not KEY.match(line) for line in text.splitlines())


def merge_owner(base: str, ours: str, theirs: str) -> str | None:
    """Two computers changed different settings: both count. None when they changed the same one."""
    b, o, t = map(_settings, (base, ours, theirs))
    for key in [*o, *(k for k in t if k not in o)]:
        was, here, there = b.get(key), o.get(key), t.get(key)
        if here == there or there == was:
            continue
        if here == was:
            o[key] = there
        elif key == "packs":      # a pack turned on or off on either one
            sets = [set(re.findall(r"[\w-]+", re.sub(r"#.*", "", (x or "").partition(":")[2]).replace("\n  -", " "))) - {"-"} for x in (was, here, there)]
            o[key] = "packs: [" + ", ".join(sorted((sets[1] | (sets[2] - sets[0])) - (sets[0] - sets[2]))) + "]"
        else:
            return None
    return "".join(v + "\n" for v in o.values() if v is not None)


def _read(stream) -> bytes | None:
    """One packet of git's filter protocol. None is the end of a list."""
    size = stream.read(4)
    if not size:
        raise EOFError
    n = int(size, 16)
    return stream.read(n - 4) if n else None


def _list(stream) -> list[bytes]:
    out = []
    while (p := _read(stream)) is not None:
        out.append(p)
    return out


def serve(root: str, home: str, stdin=None, stdout=None) -> None:
    """git's long-running filter protocol (gitattributes, "filter.<driver>.process"): one process handles every file."""
    i, o = stdin or sys.stdin.buffer, stdout or sys.stdout.buffer

    def send(*parts: bytes) -> None:
        for p in parts:
            for at in range(0, len(p), 65000):
                piece = p[at:at + 65000]
                o.write(b"%04x" % (len(piece) + 4) + piece)
        o.write(b"0000")
        o.flush()

    _list(i)
    send(b"git-filter-server\n", b"version=2\n")
    _list(i)
    send(b"capability=clean\n", b"capability=smudge\n")
    while True:
        try:
            head = dict(x.rstrip(b"\n").split(b"=", 1) for x in _list(i))
        except EOFError:
            return
        data = b"".join(_list(i))
        data = clean(data, [root], home) if head.get(b"command") == b"clean" else smudge(data, root, home)
        send(b"status=success\n")
        send(data)
        send()


def main(argv: list[str]) -> int:
    if argv[0] == "filter":
        serve(argv[1], argv[2])
        return 0
    if argv[0] == "table":      # base, ours, theirs of the guide: the table of computers is written again from the list, so it never collides
        block = re.compile(rb"(<!-- computers -->\n).*?(<!-- /computers -->)", re.S)
        paths = [Path(p) for p in argv[1:4]]
        for p in paths:
            p.write_bytes(block.sub(rb"\1\2", p.read_bytes()))
        return min(1, abs(subprocess.run(["git", "merge-file", "-q", str(paths[1]), str(paths[0]), str(paths[2])]).returncode))
    if argv[0] == "latest":
        Path(argv[2]).write_text(max(Path(p).read_text(encoding="utf-8") for p in argv[2:4]), encoding="utf-8")
        return 0
    if argv[0] == "owner":
        texts = [Path(p).read_text(encoding="utf-8") for p in argv[1:4]]
        if any(map(_not_flat, texts)):
            return min(1, abs(subprocess.run(["git", "merge-file", "-q", argv[2], argv[1], argv[3]]).returncode))
        out = merge_owner(*texts)
        if out is None:      # git's own marks around the two answers, so nobody misses that there is a choice
            subprocess.run(["git", "merge-file", "-q", argv[2], argv[1], argv[3]])
            return 1
        Path(argv[2]).write_text(out, encoding="utf-8")
        return 0
    if argv[0] == "merge":      # base, ours, theirs: the answer goes into ours
        load = lambda p: json.loads(Path(p).read_text(encoding="utf-8") or "{}")
        try:
            base = load(argv[1])
        except ValueError:
            base = {}
        out = merge(base, load(argv[2]), load(argv[3]), agreed=argv[4:5] == ["x_System/Assistant/network.json"])
        Path(argv[2]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
