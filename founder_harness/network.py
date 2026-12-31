"""One company folder on any number of computers: one laptop, two Macs at home, four virtual servers, or all of them.

The parts, and why:
- The folder is shared through one private git repository. Computers never need to reach each other, only that repository,
  so home routers, VPNs, clouds and laptops that sleep all work the same way.
- `x_System/Assistant/network.json` is the list of computers and which of them runs each job. Every computer reads it and
  sets up its own schedules. None of them logs in to another.
- What a computer may do is decided on that computer: its name, the jobs you allowed there, and whether they may run
  commands are kept outside the shared folder (~/.config/founder-harness). A job never starts on a computer by itself.
- Scripts and settings changed on another computer wait until you accept them here, so a weak server cannot quietly
  take over the others.
- A job runs once. Before each run a computer claims that time slot in the repository, and git lets only one claim
  through. That holds for a job on one computer too, so a computer you removed cannot keep running it.

With one computer there is no list, no repository and nothing to set up.
"""

from __future__ import annotations

import email.utils
import http.client
import base64
import calendar
import contextlib
import datetime as dt
import fcntl
import functools
import hashlib
import json
import os
import plistlib
import re
import secrets
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

from founder_harness import portable
from founder_harness import models
from founder_harness.router import METERED_API_ENV_VARS

REPO_ROOT = Path(__file__).resolve().parent.parent
ROSTER = "x_System/Assistant/network.json"
RECORD = "x_System/Assistant/state/founder-harness-install.json"
RELEASE = "x_System/Assistant/state/founder-harness-release.txt"      # which release this folder has, for every computer that shares it
JOBS = "x_System/Assistant/schedules"
DOC = "Atlas/Reference/Network and Fleet.md"
OWN = ".harness"      # this computer's own bits inside the folder: never shared
APART = (OWN, ".venv", ".git")      # taken in from another computer, any of these could run code here unseen
PRIVATE = ".claude/settings.local.json"      # this computer's Python and the "always allow" choices made on it
VENV = ".venv/bin/python3"
SYNC = "network-sync"
SYNC_EVERY = 300
GRACE = int(os.environ.get("HARNESS_BACKUP_WAIT", "900"))      # seconds each backup waits for the computers before it
CLOCK = 600      # two clocks may differ this much, in seconds
TOO_LATE = 12 * 3600      # a job missed by more than this waits for its next time
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
# From another computer, only plain notes and records come in on their own. Everything else can run here, or steer what
# runs here (scripts, skills, schedules, settings, agent files), so it waits for a yes. New kinds of file wait too.
NOTES = re.compile(r"^(?:Atlas|Calendar|Efforts|Inbox)/|^x_System/(?:Attachments|Screenshots|Templates)/|^x_System/Assistant/(?!(?i:(?:schedules|bootstrap|scripts|agents|router)/|owner\.yaml|allowed-tools\.|state/founder-harness-))|^x_System/Skills/(?:.*/)?(?:_?(?:state|logs|data|output|daily)/|_state\.json$)")
PLAIN = re.compile(r"\.(?:md|txt|csv|tsv|jsonl?|html?|pdf|png|jpe?g|gif|webp|heic|svg|docx?|xlsx?|pptx?|ics|eml|vcf|srt|vtt|mp3|m4a|wav|mp4|mov|base|canvas)$", re.I)
STEERS = re.compile(r"(?:^|/)(?:(?:CLAUDE|AGENTS|GEMINI|SKILL|grok)(?:\.\w+)?\.md$|\.)|^x_System/Assistant/(?:triage/rules|SOUL|USER|EA)\.md$|^Atlas/Reference/(?:Payment and Spend Gate|Purchase Intent Gate|Agent Access Control)[^/]*\.md$", re.I)      # the last ones say how to treat your mail, how to work, what agents may do without asking, what may be spent and what stays out of reach
KEYS = re.compile(rb"(?<![A-Za-z0-9])sk-(?=[A-Za-z0-9_-]*[A-Z0-9])(?:ant-|proj-)?[A-Za-z0-9_-]{24,}|xox[abceoprs]-[A-Za-z0-9-]{12,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{40,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
                  rb"|[sr]k_(?:live|test)_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9+/]{24,}|xapp-\d-[A-Za-z0-9-]{20,}"
                  rb"|GOCSPX-[\w-]{20,}|ya29\.[\w-]{40,}|glpat-[\w-]{20,}|npm_[A-Za-z0-9]{36}|pypi-[\w-]{50,}|SG\.[\w-]{16,}\.[\w-]{32,}|shp(?:at|ss|ca|pa)_[a-fA-F0-9]{32}|lin_(?:api|oauth)_[A-Za-z0-9]{32,}|ntn_[A-Za-z0-9]{40,}"
                  rb"|pat-(?:na|eu|ap)\d-[a-f0-9-]{36}|\bpat[A-Za-z0-9]{14}\.[a-f0-9]{64}|\b\d{8,10}:AA[\w-]{33}\b|(?<![\w+/])EAA[A-Za-z0-9]{100,}|(?<![\w+/-])hf_[A-Za-z0-9]{34}\b|xai-[A-Za-z0-9]{60,}|sbp_[a-f0-9]{40}|dop_v1_[a-f0-9]{64}|AGE-SECRET-KEY-1[A-Z0-9]{50,}|ops_ey[\w-]{60,}"
                  rb"|(?<![\w.-])eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{16,}|(?i:\bbearer)[ \t]+(?=[\w.~+/=-]*\d)(?=[\w.~+/=-]*[A-Za-z])[\w.~+/=-]{24,}|\bASIA[0-9A-Z]{16}\b|\b1//0[\w-]{30,}|sk-(?:or|svcacct)-[\w-]{20,}|\bsecret_[A-Za-z0-9]{40,}|\bSK[0-9a-f]{32}\b|(?<![\w-])key-[0-9a-f]{32}\b|\bsntry[su]_[\w=+/-]{30,}|\brnd_(?=\w*\d)[A-Za-z0-9]{28,}|\bre_(?=\w*\d)[A-Za-z0-9]{8}_(?=\w*\d)[A-Za-z0-9]{20,}|\bCFPAT-[\w-]{40,}|\bPMAK-[\w-]{50,}|ATATT3[\w=-]{50,}|figd_[\w-]{30,}|dckr_pat_[\w-]{20,}"
                  rb"|(?<![A-Za-z0-9])[A-Za-z0-9]{52}JQQJ9[A-Za-z0-9]{5,27}|(?<![\w.-])[\w-]{6}\.[\w-]{6}:(?=[\w-]*\d)(?=[\w-]*[A-Z])[\w-]{30,}"
                  # a login inside the address of a database or mail server, with or without a digit in it
                  rb"|\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|rediss?|amqps?|smtps?)://[^\s:/@\"'\\<>{$]{0,80}:(?!(?i:pass(?:word|wd)?|pw|pwd|secret|token|key|x+|change-?me|your[\w-]*)@)[^\s@/\"'\\<>\[{$*]{3,}@(?!(?i:localhost|127\.0\.0\.1)\b)[\w.-]+"
                  # a login inside a web address or a login header. The words a guide uses in their place are fine
                  rb"|\b(?:https?|s?ftp)://[^\s:/@\"'\\<>{$]{1,80}:(?!(?i:pass(?:word|wd)?|pw|pwd|secret|token|key|x+|your[\w-]*)@)[^\s@/\"'\\<>\[{$*]{3,}@[\w.-]+|(?i:\bauthorization[\"'\\]{0,3}\s{0,3}[:=]\s{0,3}[\"'\\]{0,3}(?:basic|token))[ \t]+(?=[\w+/=.-]*(?:\d|[a-z][A-Z]))[\w+/=.-]{16,}"
                  rb"|[?&](?:amp;)?(?i:access_?token|refresh_?token|id_?token|api_?key|client_?secret)=(?=[\w.%~+/-]*\d)(?=[\w.%~+/-]*[A-Za-z])[\w.%~+/-]{20,}"
                  # addresses that act for whoever holds them, the same kinds x_System/Scripts/secret_scan.py knows
                  rb"|\bhooks\.slack\.com/(?:services|workflows|triggers)/[\w/-]{20,}|\bdiscord(?:app)?\.com/api/webhooks/\d+/[\w-]{30,}|\bhooks\.zapier\.com/hooks/(?:catch|standard)/[\w@/-]{10,}|\bhook\.(?:[\w-]{1,12}\.)?(?:make|integromat)\.com/[\w-]{16,}"
                  rb"|\bwebhook\.office\.com/[\w@/-]{30,}|\b(?:logic\.azure|powerplatform)\.com[^\s\"'<>]{1,600}[?&](?:amp;)?sig=[\w%+/-]{16,}|[?&](?:amp;)?sig=(?=[\w%+/-]*\d)[\w%+/-]{40,}(?:=|%3[dD])")


ANY_CASE = re.compile(NOTES.pattern, re.I)


def _as_read(name: str) -> str:
    """A file name the way a Mac reads it: capitals, joined letters and invisible marks make no difference there."""
    return "".join(c for c in unicodedata.normalize("NFKC", name).casefold() if unicodedata.category(c) != "Cf")


def _same_on_a_mac(names) -> set[tuple[str, str]]:
    """Pairs of names that are one file on a Mac: they differ only in capitals, or in how an accent is written."""
    seen, out = {}, set()
    for n in sorted(filter(None, names)):
        key = unicodedata.normalize("NFD", unicodedata.normalize("NFD", n).casefold())
        if key in seen:
            out.add((seen[key], n))
        seen.setdefault(key, n)
    for n in filter(None, names):      # a file "Rota" and a folder "rota" are one name there too
        parts = n.split("/")
        for i in range(1, len(parts)):
            if (file := seen.get(unicodedata.normalize("NFD", unicodedata.normalize("NFD", "/".join(parts[:i])).casefold()))) and file != n:
                out.add((file, n))
    return out


def _files_in(root: Path, version: str) -> set[str]:
    return set(_ok(_git(root, "ls-tree", "-r", "--name-only", "-z", version, timeout=600), "git ls-tree").split("\0")) - {""} if version else set()


def _no_twins(root: Path, theirs: str) -> None:
    """Before their version comes in: would the joined folder hold two names a Mac cannot keep apart? A file renamed on one side is no pair."""
    was, ours, now = (_files_in(root, v) for v in ((_bases(root, theirs) or [""])[0], "HEAD", theirs))
    if new := _same_on_a_mac((ours & now) | ((ours ^ now) - was)) - _same_on_a_mac(now):
        one, two = sorted(new)[0]
        mine, other = (one, two) if one in ours else (two, one)
        raise ValueError(f"another computer shares {other}, and this one has {mine}. A Mac cannot hold both, so nothing was taken in or shared and both files are safe. Rename {mine} here, then sync again")


def guarded(name: str) -> bool:
    return any(not notes.search(n) or not PLAIN.search(n) or STEERS.search(n) for notes, n in ((NOTES, name), (ANY_CASE, _as_read(re.sub("[\u2024-\u2026]", "_", name)))))      # "…" is one character, not a leading dot


def _planted(names) -> list[str]:
    """Names that belong to each computer alone, also the way a Mac reads them (.Harness is .harness)."""
    return sorted({n if _as_read(n) == PRIVATE else n.split("/")[0] for n in names if _as_read(n) == PRIVATE or _as_read(n).split("/")[0] in APART})


# ---------- writing files ----------

def linked(top: Path, path: Path) -> bool:
    """Is this file, or a folder between top and it, a link? Writing there would change something else."""
    return any(p.is_symlink() for p in (path, *path.parents) if top in p.parents)


def put(top: Path, path: Path, data: bytes | str, mode: int | None = None) -> None:
    """The one way this package writes a file: whole or not at all, and never through a link."""
    if linked(top, path):
        raise ValueError(f"{path} is a link, so writing it would change the file it points at. Put a real file there, then run this again")
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        if path.exists():
            mode = path.stat().st_mode & 0o7777
        else:
            os.umask(mask := os.umask(0o077))
            mode = 0o666 & ~mask
    fd, new = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name[:40]}.")
    try:
        with open(fd, "wb") as f:
            f.write(data.encode() if isinstance(data, str) else data)
        os.chmod(new, mode)
        os.replace(new, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(new)
        raise


# ---------- this computer ----------

def folder_id(root: Path) -> str:
    """Two companies on one computer stay apart."""
    return hashlib.sha256(str(root).encode()).hexdigest()[:8]


def _own_dir(root: Path) -> Path:
    return Path.home() / ".config/founder-harness" / folder_id(root)


def local(root: Path) -> dict:
    """This computer's own choices for this folder: its name and the jobs you allowed here."""
    path = _own_dir(root) / "computer.json"
    return {"jobs": {}, "runs": {}, **(json.loads(path.read_text(encoding="utf-8")) if path.is_file() and not _of_another(root) else {})}


def _mark_here(root: Path) -> str:
    """The folder's own mark, made once and never shared. A new folder at the same path has another one."""
    path = root / OWN / "id"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def _of_another(root: Path) -> bool:
    """Do the choices saved for this path belong to a folder that was here before?"""
    path = _own_dir(root) / "computer.json"
    saved = json.loads(path.read_text(encoding="utf-8")).get("folder", "") if path.is_file() else ""
    return bool(saved) and saved != _mark_here(root)


def _set_aside(root: Path) -> None:
    """Schedules and yes answers of a folder that was here before do not count for this one. They are kept beside it, unused."""
    if not (old := _own_dir(root)).is_dir():
        return
    for name in installed(root):
        turn_off(root, name, wait=False)
    n = 1
    while (to := old.with_name(f"{old.name}.before-{n}")).exists():
        n += 1
    old.rename(to)


@contextlib.contextmanager
def _edit_local(root: Path):
    if _of_another(root):
        raise ValueError(f"what this computer saved for {root} belongs to another folder that was there before, so no job runs. Start afresh with: python3 -m founder_harness update {root}")
    folder = _own_dir(root)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(folder / "lock", "w") as gate:      # jobs finish at the same time
        fcntl.flock(gate, fcntl.LOCK_EX)
        data = local(root)
        if here := _mark_here(root):
            data["folder"] = here
        yield data
        put(folder, folder / "computer.json", json.dumps(data, indent=1), 0o600)


def my_id(root: Path) -> str:
    """Two servers made from one image can share a name. This tells them apart."""
    if not (known := local(root).get("id")):
        with _edit_local(root) as d:
            known = d.setdefault("id", secrets.token_hex(8))
    return known


def _here_in(root: Path, net: dict) -> bool:
    """Is this very computer on the list, and may it run jobs?"""
    entry = net.get("computers", {}).get(my_name(root))
    return entry is not None and entry.get("id", my_id(root)) == my_id(root) and not entry.get("read_only") and not local(root).get("read_only")


def hostname() -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", socket.gethostname().split(".")[0].lower()).strip("-")
    return raw[:31] or "this-computer"


def my_name(root: Path) -> str:
    return local(root).get("computer") or hostname()


def system_name() -> str:
    return "mac" if sys.platform == "darwin" else "linux"


LAUNCHER = """#!/bin/sh
# Runs the Founder Harness engine from this computer's clone.
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ENGINE=$(cat "$ROOT/.harness/engine" 2>/dev/null)
[ -d "$ENGINE/founder_harness" ] || {
  SAY="Founder Harness cannot start on this computer, so no job and no sync runs here: the founder-harness folder you downloaded is gone or was moved. Download it again if you need to, go into it and run: python3 -m founder_harness update $ROOT"
  echo "$SAY" >&2
  # One message for the owner. The schedule has nobody to read the line above.
  if [ ! -e "$ROOT/.harness/engine-gone" ] && [ -d "$ROOT/Inbox" ]; then : > "$ROOT/.harness/engine-gone"; printf '\n## %s\n\n%s\n' "$(date '+%Y-%m-%d %H:%M')" "$SAY" >> "$ROOT/Inbox/Notifications.md"; fi
  exit 1
}
PY="$ROOT/.venv/bin/python3"; [ -x "$PY" ] || PY="$ROOT/.harness/bin/python3"
# -I keeps Python from loading a module that happens to lie in the folder it is started from.
exec "$PY" -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from founder_harness.cli import main; sys.exit(main())' "$ENGINE" "$@"
"""


def prepare(root: Path, python: str) -> None:
    """Write this computer's own bits: which Python runs the hooks, and where the engine is."""
    own = root / OWN
    if linked(root, own / "bin"):
        raise ValueError(f"{own} is a link, and what is in it belongs to this folder alone. Remove the link, then run this again")
    mine = (own / "bin/harness").is_file() and b"founder_harness" in (own / "bin/harness").read_bytes()
    if not mine and (other := [n for n in ("bin/harness", "engine", "bin/python3", ".gitignore") if os.path.lexists(own / n) and not (n == ".gitignore" and (own / n).is_file() and (own / n).read_bytes() == b"*\n")]) and not (own / "root").is_file():
        raise ValueError(f"{own} already holds {', '.join(other)}, which Founder Harness did not write. Move that folder away, then run this again")
    if _of_another(root) or not mine and not (own / "root").is_file():
        _set_aside(root)
    (own / "bin").mkdir(parents=True, exist_ok=True)
    if not _mark_here(root):
        put(root, own / "id", secrets.token_hex(8) + "\n")
    was = Path((own / "root").read_text(encoding="utf-8").strip()) if (own / "root").is_file() else root
    if was != root and not was.exists() and _own_dir(was).is_dir() and not _own_dir(root).exists():      # the folder moved: its choices come along
        for name in installed(was):
            turn_off(was, name, wait=False)
        _own_dir(was).rename(_own_dir(root))
    put(root, own / ".gitignore", "*\n")
    link = own / "bin/python3"
    if not link.is_symlink() or os.readlink(link) != python:
        with contextlib.suppress(FileNotFoundError):
            link.unlink()
        link.symlink_to(python)
    put(root, own / "engine", f"{REPO_ROOT}\n")
    (own / "engine-gone").unlink(missing_ok=True)
    put(root, own / "bin/harness", LAUNCHER, 0o755)      # what the scheduler starts. The shared copy could be changed elsewhere
    put(root, own / "root", f"{root}\n")
    if (root / ".git").is_dir() and _git(root, "config", "--local", "filter.harness.process").stdout.strip():
        _configure(root)


def mark(data: bytes, root: Path) -> str:
    """A fingerprint that is the same on every computer, whatever its paths are, and after the folder moved."""
    old = root / OWN / "root"
    roots = [str(root), *([old.read_text(encoding="utf-8").strip()] if old.is_file() else [])]
    return hashlib.sha256(portable.clean(data, roots, str(Path.home()))).hexdigest()


# ---------- the list of computers ----------

def roster(root: Path, starting: bool = False) -> dict:
    path = root / ROSTER
    if not starting and local(root).get("starting"):
        raise ValueError(_unclear(root))
    if not path.is_file():
        if local(root).get("computer") and not starting:      # without the list, two computers would both think they are alone
            raise ValueError(f"the list of computers is missing, so no job runs. Bring it back: git checkout HEAD -- {ROSTER}   or, if another computer deleted it, take it from an older version in git")
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"version": 1, "computers": data.get("computers") or {}, "jobs": data.get("jobs") or {}}


def _roster_text(data: dict) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def _with_table(text: str, data: dict) -> str:
    """The guide with the same list in it, for people and agents to read."""
    rows = ["| Computer | System | Labels | Address | Runs |", "|---|---|---|---|---|"]
    for name, c in data["computers"].items():
        runs = [j + (" (backup)" if v["on"].index(name) else "") for j, v in sorted(data["jobs"].items()) if name in v["on"]]
        rows.append(f"| **{name}** | {c.get('os', '')} | {', '.join(c.get('labels') or [])} | {'given' if c.get('address') else 'not given'} | {', '.join(runs) or 'nothing on a schedule'} |")
    return re.sub(r"(<!-- computers -->\n).*?(<!-- /computers -->)", lambda m: m[1] + "\n".join(rows) + "\n" + m[2], text, flags=re.S)


def _save_roster(root: Path, data: dict) -> None:
    put(root, root / ROSTER, _roster_text(data))
    doc = root / DOC
    if doc.is_file() and not linked(root, doc):      # a guide you keep somewhere else is yours to write
        text = doc.read_text(encoding="utf-8")
        if (new := _with_table(text, data)) != text:
            put(root, doc, new)


def _need(name: str, data: dict) -> str:
    if name not in data.get("computers", {}):
        raise ValueError(f"no computer called {name}. In this network: {', '.join(data.get('computers', {})) or 'none yet'}. If it joined a moment ago, run this first: .harness/bin/harness network sync")
    return name


# ---------- git ----------

def _git(root: Path, *args: str, data: bytes | None = None, timeout: int = 120, env: dict | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})}
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=15")
    who = []
    if args[0] in ("commit", "merge", "commit-tree") and not subprocess.run(["git", "config", "user.email"], cwd=root, capture_output=True).stdout.strip():
        who = ["-c", "user.name=" + my_name(root), "-c", f"user.email={my_name(root)}@harness.invalid"]
    try:
        r = subprocess.run(["git", *who, *args], cwd=root, input=data, capture_output=True, timeout=timeout, env=env)
        return subprocess.CompletedProcess(args, r.returncode, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace"))
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "git took too long")


def _ok(r: subprocess.CompletedProcess, what: str) -> str:
    if r.returncode:
        raise ValueError(f"{what}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def shared(root: Path) -> bool:
    return (root / ".git").is_dir() and _git(root, "remote", "get-url", "origin").returncode == 0


def _git_settings(root: Path) -> dict[str, str]:
    """How this computer's git swaps paths and joins small JSON files."""
    tool = f"{shlex.quote(str(root / OWN / 'bin/python3'))} {shlex.quote(str(REPO_ROOT / 'founder_harness/portable.py'))}"
    return {"filter.harness.process": f"{tool} filter {shlex.quote(str(root))} {shlex.quote(str(Path.home()))}", "filter.harness.required": "true",
            "merge.harness-json.driver": f"{tool} merge %O %A %B %P", "merge.harness-json.name": "join by key",
            "merge.harness-latest.driver": f"{tool} latest %O %A %B", "merge.harness-latest.name": "keep the newest release",
            "merge.harness-owner.driver": f"{tool} owner %O %A %B", "merge.harness-owner.name": "join your settings by name",
            "merge.harness-table.driver": f"{tool} table %O %A %B", "merge.harness-table.name": "write the table again", "core.autocrlf": "false"}


def _get_all(root: Path, key: str) -> list[str]:
    return _git(root, "config", "--local", "--get-all", key).stdout.splitlines()


SWAPPED = ("x_System/**", ".claude/**", ".codex/**", "/CLAUDE.md", "/AGENTS.md", "/GEMINI.md", "/grok.md", "/.mcp.json")
BLOCKS = {"exclude": [f"/{OWN}/", "/.venv/", f"/{PRIVATE}"],
          "attributes": [*(f"{p} filter=harness" for p in SWAPPED), f"/{ROSTER} merge=harness-json", f"/{RECORD} merge=harness-json", "/" + DOC.replace(" ", "?") + " merge=harness-table", "/Inbox/Notifications.md merge=union",
                         "/x_System/Assistant/daily/*.md merge=union", "/x_System/Assistant/owner.yaml merge=harness-owner", f"/{RELEASE} merge=harness-latest"]}      # everyone adds to the day's log
OURS = ("# >>> founder-harness: written by harness network\n", "# <<< founder-harness\n")


def _inner(root: Path) -> list[str]:
    """Projects in this folder that have a git history of their own. Git would share an empty folder for each, so they are left out and named."""
    known, out = (root / ".gitmodules").read_text(encoding="utf-8", errors="replace") if (root / ".gitmodules").is_file() else "", []
    for at, folders, files in os.walk(root):
        here = Path(at).relative_to(root).as_posix()
        if here != "." and (".git" in folders or ".git" in files):
            if f"path = {here}\n" not in known + "\n":
                out.append(here)
            folders[:] = []
        folders[:] = [f for f in folders if f not in (".git", OWN, ".venv", "node_modules")]
    return sorted(out)


def _blocks(root: Path) -> dict[str, list[str]]:
    """Our lines in git's own files. Yours in .gitignore stay as they are, so what must never be shared is said here as well."""
    ignore = REPO_ROOT / "system/.gitignore"
    never = [l for l in ignore.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")] if ignore.is_file() else []
    inner = ["/" + re.sub(r"([\\*?\[\]!# ])", r"\\\1", p) + "/" for p in _inner(root)]
    return {**BLOCKS, "exclude": [*BLOCKS["exclude"], *never, *inner]}


def _with_block(was: bytes, lines: list[str] | None) -> bytes:
    """One of git's own files with our lines between two marks at the end. None takes them out. Every other line is the owner's."""
    text = re.sub(re.escape(OURS[0].encode()) + b".*?" + re.escape(OURS[1].encode()), b"", was, flags=re.S)
    if not lines:
        return text
    return text + (b"" if not text or text.endswith(b"\n") else b"\n") + (OURS[0] + "".join(l + "\n" for l in lines) + OURS[1]).encode()


def _configure(root: Path) -> None:
    """Tell this computer's git how to handle this folder. Kept in .git, so nothing of yours changes."""
    have: dict[str, list[str]] = {}
    for one in _git(root, "config", "--local", "--list", "-z").stdout.split("\0"):
        key, _, val = one.partition("\n")
        have.setdefault(key, []).append(val)
    for key, val in _git_settings(root).items():
        if have.get(key) != [val]:      # every sync comes past here, and nearly always nothing changed
            _ok(_git(root, "config", "--replace-all", key, val), "git config")
    for name, lines in _blocks(root).items():
        path = root / ".git/info" / name
        was = path.read_bytes() if path.is_file() else b""
        if (new := _with_block(was, lines)) != was:
            put(root, path, new)


def _gone(root: Path) -> bool:
    """Was this very computer taken out? A mark of its own says so, and it is asked for before anything new comes in."""
    known = local(root).get("id")
    return bool(known) and not _git(root, "ls-remote", "--exit-code", "origin", f"refs/harness/gone/{known}", timeout=60).returncode


def _fetch(root: Path) -> str:
    """The newest shared version, or "" when it cannot be reached. Kept under its own name: a job may fetch at the same moment."""
    branch = _branch(root)
    if _gone(root):
        return ""
    for wait in (0, 1, 3):
        time.sleep(wait)
        if not _git(root, "fetch", "--quiet", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}", timeout=300).returncode:
            return _git(root, "rev-parse", f"refs/remotes/origin/{branch}").stdout.strip()
    return ""


def _shared_roster(root: Path) -> dict | None:
    """The list as every computer sees it now. None when it cannot be read."""
    sha = _fetch(root)
    body = _git(root, "show", f"{sha}:{ROSTER}") if sha else None
    try:
        return json.loads(body.stdout) if body and not body.returncode else None
    except ValueError:
        return None


def _shared_zone(root: Path) -> str:
    """The owner's time zone in the shared folder, "" when it is not set. Each computer's own clock is never a stand-in."""
    found = re.search(r"""^time_zone:\s*["']?([\w/+-]+)""", _git(root, "show", f"refs/remotes/origin/{_branch(root)}:x_System/Assistant/owner.yaml").stdout, re.M)
    return found[1] if found else ""


def _public(url: str) -> bool | None:
    """True when anyone can read the repository without signing in. None when this cannot be checked from here."""
    m = re.match(r"(https?|ssh)://(?:[^@/]+@)?([\w.-]+)(?::\d+)?/(.+?)(?:\.git)?/?$", url) or re.match(r"()(?:[\w.-]+@)?([\w.-]+):(.+?)(?:\.git)?/?$", url)
    if not m:
        return None
    host = m[2].lower()
    if not m[1].startswith("http"):      # a short name from ~/.ssh/config, or the service's address for port 443
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            found = re.search(r"^hostname (\S+)$", subprocess.run(["ssh", "-G", host], capture_output=True, text=True, timeout=10).stdout, re.M)
            host = found[1].lower() if found else host
    host = {"ssh.github.com": "github.com", "www.github.com": "github.com", "altssh.gitlab.com": "gitlab.com", "altssh.bitbucket.org": "bitbucket.org"}.get(host, host)
    known = host in ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org")
    if not known:      # only a clear "anyone can read this" counts. Your own server may answer elsewhere, so the rest is yours to check
        target = re.sub(r"//[^@/]+@", "//", url) if m[1].startswith("http") else f"https://{host}/{m[3]}.git"
    else:
        target = f"https://{host}/{m[3]}.git"
    env = {"PATH": os.environ.get("PATH", ""), "HOME": "/nonexistent", "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C"}
    try:
        r = subprocess.run(["git", "-c", "credential.helper=", "ls-remote", target], capture_output=True, text=True, timeout=40, env=env)
        if not known:
            return True if not r.returncode else None
        if not r.returncode or re.search(r"could not read Username|terminal prompts disabled|Authentication failed", r.stderr):
            return not r.returncode
        if re.search(r"[Aa]ccess denied|not found|error: 40[134]", r.stderr):      # something said no. That may be a filter on the way, so it proves nothing
            return None
    except subprocess.TimeoutExpired:
        if not known:
            return None
    raise ValueError(f"could not check that the repository is private, because {host} did not answer. Nothing was shared. Try again in a moment")


def _read_ref(root: Path, ref: str) -> tuple[str, dict] | None:
    """(commit, data) of a small record in the shared repository, ("", {}) when there is none, None when it cannot be reached."""
    got = _git(root, "ls-remote", "origin", ref, timeout=60)
    if got.returncode:
        return None
    sha = got.stdout.split()[0] if got.stdout.strip() else ""
    if not sha:
        return "", {}
    if _git(root, "cat-file", "-e", sha).returncode and _git(root, "fetch", "--quiet", "origin", ref, timeout=60).returncode:
        return None
    body = _git(root, "show", f"{sha}:record.json")
    return (sha, json.loads(body.stdout)) if not body.returncode else None


def _small(root: Path, data: dict) -> str:
    """A small record as a version git can send."""
    blob = _ok(_git(root, "hash-object", "-w", "--stdin", data=_hide(json.dumps(data)).encode()), "git")
    tree = _ok(_git(root, "mktree", data=f"100644 blob {blob}\trecord.json\n".encode()), "git")
    return _ok(_git(root, "commit-tree", tree, "-m", "record"), "git")


def _write_ref(root: Path, ref: str, data: dict, expect: str | None) -> bool:
    """Save a small record. With expect, only when nobody changed it since: git refuses the second of two writers."""
    commit = _small(root, data)
    lease = ["--force"] if expect is None else [f"--force-with-lease={ref}:{expect}"]
    return _git(root, "push", "--quiet", "--no-verify", *lease, "origin", f"{commit}:{ref}", timeout=60).returncode == 0


# ---------- when a job is due ----------

def _entries(job: dict) -> list[dict]:
    cal = job.get("calendar") or []
    return [{"Minute": 0, **c} for c in (cal if isinstance(cal, list) else [cal])]


def _zone(name: str):
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name)
    except Exception:
        raise ValueError(f"this computer does not know the time zone {name}. On Linux install the tzdata package") from None


def _instant(at: dt.datetime) -> float:
    """The moment a wall-clock time stands for. A time the clocks skip in spring is due the moment they jump, as cron does it."""
    late, early = at.timestamp(), at.replace(fold=1).timestamp()
    if early >= late:      # an ordinary time, or one that comes twice in autumn: the first
        return late
    after = dt.datetime.fromtimestamp(late, at.tzinfo).utcoffset()
    while late - early > 1:
        mid = (late + early) // 2
        late, early = (mid, early) if dt.datetime.fromtimestamp(mid, at.tzinfo).utcoffset() == after else (late, mid)
    return late


def _day_slots(job: dict, tz, day: dt.date) -> list[tuple[str, float]]:
    """Every time this job is due on one day, earliest first."""
    out = {}
    for c in _entries(job):
        if ("Weekday" in c and c["Weekday"] % 7 != day.isoweekday() % 7) or c.get("Day", day.day) != day.day or c.get("Month", day.month) != day.month:
            continue
        for hour in [c["Hour"]] if "Hour" in c else range(24):
            at = dt.datetime(day.year, day.month, day.day, hour, c["Minute"], tzinfo=tz)
            out[at.strftime("%Y-%m-%dT%H:%M")] = _instant(at)
    return sorted(out.items(), key=lambda s: (s[1], s[0]))


def last_slot(job: dict, zone: str, now: float) -> tuple[str, float] | None:
    """The latest time this job was due, in the owner's time zone, whatever clock this computer uses."""
    tz = _zone(zone)
    today = dt.datetime.fromtimestamp(now, tz).date()
    for back in range(0, 400):
        if past := [s for s in _day_slots(job, tz, today - dt.timedelta(days=back)) if s[1] <= now]:
            return past[-1]
    return None


def _nth(job: dict, zone: str, slot: str) -> list:
    """Which of its day's runs a time is, and that day's times: ["2027-01-04", 1, ["07:30", "18:00"]] for the first."""
    names = [s for s, _ in _day_slots(job, _zone(zone), dt.date.fromisoformat(slot[:10]))]
    return [slot[:10], names.index(slot) + 1, [s[11:] for s in names]]


def _had(ran: list | None, nth: list | None) -> bool:
    """Did this run of the day happen already, at the time it had before? New times stand for the ones that are gone, in their
    order when there are as many, else each for the nearest one. A time that did not change is always its own run."""
    if not ran or not nth or ran[0] != nth[0]:
        return False
    if (this := nth[2][nth[1] - 1]) in ran[3:]:      # its time was moved before the last run, and it had already happened
        return True
    old, new, minutes = ran[2], nth[2], lambda t: int(t[:2]) * 60 + int(t[3:])
    came, gone = [a for a in new if a not in old], [g for g in old if g not in new]
    moved: dict[str, str] = dict(zip(sorted(came), sorted(gone))) if len(came) == len(gone) else {}      # as many as before: the first is still the first
    for _, now, was in () if moved else sorted((abs(minutes(a) - minutes(g)), a, g) for a in came for g in gone):
        if now not in moved and was not in moved.values():
            moved[now] = was
    return moved.get(this) in [*old[:ran[1]], *ran[3:]]


def _and(ran: list | None, nth: list | None) -> list | None:
    """The record of the day after this run. Times of today's plan that stand for a run from before a change are added at the end."""
    return nth and [*nth, *(t for n, t in enumerate(nth[2], 1) if n > nth[1] and _had(ran, [nth[0], n, nth[2]]))]


def _plan(job: dict, zone: str) -> str:
    """The times of a job, to notice when the owner changed them."""
    return json.dumps([_entries(job), zone], sort_keys=True) if job.get("calendar") else ""


def _skipped(job: dict, zone: str, after: str, slot: str, since: float, ran: list | None) -> list[str]:
    """The times between two runs that nobody ran, over the last week. A job that repeats every hour is left out: its next run is near."""
    if any("Hour" not in c for c in _entries(job)):
        return []
    tz, end = _zone(zone), dt.date.fromisoformat(slot[:10])
    return [s for back in range(7, -1, -1) for s, when in _day_slots(job, tz, end - dt.timedelta(days=back))
            if after < s < slot and when > since and not _had(ran, _nth(job, zone, s))]


def _times(slots: list[str]) -> str:
    said = [s.replace("T", " ") for s in slots[-5:]]
    return ", ".join(said) + (f" and {len(slots) - 5} before that" if len(slots) > 5 else "")


def _wait(place: int) -> int:
    """How long a computer leaves a run to the ones before it."""
    return place * GRACE


def _due(job: dict, zone: str, now: float) -> tuple[str, float] | None:
    """The run that is due, by a name every computer agrees on."""
    if job.get("calendar"):
        return last_slot(job, zone, now)
    at = int(now // job["interval"] * job["interval"])
    return dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), at


def _step(every: int, n: int) -> int:
    """A repeating job is woken more often than it runs, so a late or missed wake costs minutes, not a whole run."""
    return max(30, min(300, every // (2 * (n + 1))))


def _here(when: dt.datetime) -> int:
    return int(when.astimezone().utcoffset().total_seconds() // 60)


def wake_times(job: dict, zone: str, now: float | None = None, place: int | None = None) -> list[dict]:
    """When this computer's scheduler should wake the job. Same clock as the owner: the exact times. A different clock,
    such as a server on UTC: that minute of every hour, and `run_job` lets only the real time through. Right all year,
    because no hour is ever converted. In a network (place is this computer's turn, 0 first) also every hour, so a run
    that could not be claimed is tried again, and a backup wakes a quarter of an hour after the one before it."""
    tz, start = _zone(zone), dt.datetime.fromtimestamp(now or time.time(), dt.timezone.utc)
    apart = {int((d := start + dt.timedelta(days=n)).astimezone(tz).utcoffset().total_seconds() // 60) - _here(d) for n in range(0, 372, 6)}
    if apart == {0} and place is None:
        return _entries(job)
    wakes = {c["Minute"] - gap for c in _entries(job) for gap in apart}
    for day in ((start + dt.timedelta(days=n)).date() for n in range(372)):      # a time the clocks skip is due when they jump, at another minute
        for c in _entries(job):
            if "Hour" in c and (at := dt.datetime(day.year, day.month, day.day, c["Hour"], c["Minute"], tzinfo=tz)).replace(fold=1).timestamp() < at.timestamp():
                wakes.add(dt.datetime.fromtimestamp(_instant(at)).minute)
    return [{"Minute": m} for m in sorted({(w + (place or 0) * GRACE // 60) % 60 for w in wakes})]


# ---------- the computer's own scheduler ----------

def _label(root: Path, name: str) -> str:
    return f"com.harness.{folder_id(root)}.{name}"


def _agents() -> Path:
    return Path.home() / "Library/LaunchAgents"


def _cron() -> list[str]:
    if not shutil.which("crontab"):
        raise ValueError("this computer has no cron. Install it (on Debian or Ubuntu: apt install cron), then try again")
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise ValueError("cron did not answer, so nothing was changed. Try again") from None
    if r.returncode and "no crontab" not in r.stderr.lower():      # unreadable is not empty: writing now would wipe the owner's own lines
        raise ValueError(f"could not read this computer's cron table, so nothing was changed: {r.stderr.strip()}")
    return r.stdout.splitlines() if not r.returncode else []


def _set_cron(lines: list[str]) -> None:
    if system_name() == "mac":      # a Mac uses launchd; its cron table is never ours to write
        raise ValueError("this Mac uses launchd, not cron")
    try:
        r = subprocess.run(["crontab", "-"], input="".join(l + "\n" for l in lines), capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        raise ValueError("cron did not answer, so the job is not on. Try again") from None
    if r.returncode:
        raise ValueError(f"cron did not accept the job: {r.stderr.strip()}")


def _edit_cron(change) -> None:
    """Change our own lines and nothing else. Writes only when something is different, and never over a table that moved meanwhile."""
    lock = Path.home() / ".config/founder-harness/cron.lock"
    lock.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(lock, "w") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        for _ in range(5):
            was = _cron()
            new = change(list(was))
            if new == was:
                return
            if _cron() == was:
                return _set_cron(new)
    raise ValueError("the cron table keeps changing. Try again in a minute")


def installed(root: Path) -> set[str]:
    """The jobs this computer's scheduler has for this folder."""
    if system_name() == "mac":
        head = _label(root, "")
        return {p.stem[len(head):] for p in _agents().glob(head + "*.plist")}
    if not shutil.which("crontab"):      # no scheduler, so nothing is in it. One that cannot be read is an error, not an empty one
        return set()
    return {l.rsplit(" ", 1)[1] for l in _cron() if f"# founder-harness {folder_id(root)} " in l}


def _later(root: Path, name: str, plist: Path) -> bool:
    """Is a timed job running right now? A Mac stops a run when its schedule is taken out or written again, so that waits until the run is over."""
    lock = _own_dir(root) / f"{name}.lock"
    if not lock.is_file() or plistlib.loads(plist.read_bytes()).get("KeepAlive"):      # a listener has no end to wait for
        return False
    with open(lock) as gate:
        try:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            pass
    with _edit_local(root) as d:
        d["later"] = sorted({*d.get("later", []), name})
    return True


def catch_up(root: Path, name: str, zone: str) -> None:
    """After a run: what its schedule had to wait for. It has a process of its own, because the Mac ends the job's."""
    with open(_own_dir(root) / f"{name}.lock") as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
    with _edit_local(root) as d:
        d["later"] = [n for n in d.get("later", []) if n != name]
    apply(root, zone)


def _catch_up_after(root: Path, name: str, zone: str) -> None:
    if name in local(root).get("later", []):
        code = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from founder_harness import network; network.catch_up(Path(sys.argv[2]), *sys.argv[3:])"
        subprocess.Popen([sys.executable, "-I", "-c", code, str(REPO_ROOT), str(root), name, zone], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def turn_off(root: Path, name: str, wait: bool = True) -> None:
    if system_name() == "mac":
        plist, service = _agents() / f"{_label(root, name)}.plist", f"gui/{os.getuid()}/{_label(root, name)}"
        if plist.exists():
            if wait and _later(root, name, plist):      # `run_job` starts nothing that is off, so it only finishes what it began
                return
            plist.unlink()      # first, so a job that turns itself off leaves nothing behind
            subprocess.run(["launchctl", "bootout", service], capture_output=True)
            if subprocess.run(["launchctl", "print", service], capture_output=True).returncode == 0:
                raise ValueError(f"macOS is still running {name}. Try again in a minute")
    elif name in installed(root):
        _edit_cron(lambda now: [l for l in now if not l.endswith(f"# founder-harness {folder_id(root)} {name}")])
        if name in installed(root):
            raise ValueError(f"cron still has {name}. Try again in a minute")


def _cron_times(times: list[dict], every: int | None) -> list[str]:
    if every:      # cron counts in minutes: wake often enough, and run_job keeps the real interval
        return [f"*/{max((m for m in (1, 2, 3, 4, 5) if m * 60 <= every), default=1)} * * * *"]
    return [f"{c['Minute']} {c.get('Hour', '*')} {c.get('Day', '*')} {c.get('Month', '*')} {c['Weekday'] % 7 if 'Weekday' in c else '*'}" for c in times]


def turn_on(root: Path, name: str, times: list[dict], every: int | None = None, always: bool = False, args: list[str] | None = None, reload: bool = True) -> None:
    """reload=False leaves a job alone when only its PATH differs, because reloading stops a run in progress. When its times change too,
    it keeps the PATH it was turned on with: a sync may not know where that terminal found your AI app."""
    run = ["/bin/sh", str(root / OWN / "bin/harness"), *(args or ["run-job", name]), "--folder", str(root)]
    path = ":".join(dict.fromkeys([str((root / VENV).parent), *os.environ.get("PATH", "/usr/bin:/bin").split(":")]))
    if system_name() != "mac":
        line = f"cd {shlex.quote(str(root))} && PATH={shlex.quote(path)} {shlex.join(run)} >/dev/null 2>&1".replace("%", r"\%")
        tag = f"# founder-harness {folder_id(root)} {name}"
        new = [f"{at} {line} {tag}" for at in (["* * * * *"] if always else _cron_times(times, every))]
        bare = lambda ls: [re.sub(r"PATH=(?:'[^']*'|\S+) ", "", l) for l in ls]

        def change(now: list[str]) -> list[str]:
            ours = [l for l in now if l.endswith(tag)]
            same = ours == new or (not reload and bare(ours) == bare(new))
            had = None if reload or not ours else re.search(r"PATH=(?:'[^']*'|\S+) ", ours[0])
            put_in = [re.sub(r"PATH=(?:'[^']*'|\S+) ", lambda _: had[0], l, count=1) for l in new] if had else new
            return now if same else [*(l for l in now if not l.endswith(tag)), *put_in]
        _edit_cron(change)
        return
    log = str(root / f"x_System/Assistant/logs/{name}.log")
    spec = {"Label": _label(root, name), "ProgramArguments": run, "WorkingDirectory": str(root), "EnvironmentVariables": {"PATH": path}, "StandardErrorPath": log}
    spec.update({"KeepAlive": True, "ThrottleInterval": 60} if always else {"StartInterval": every} if every else {"StartCalendarInterval": times})
    plist = _agents() / f"{_label(root, name)}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    (root / "x_System/Assistant/logs").mkdir(parents=True, exist_ok=True)
    if not reload and plist.exists():
        spec["EnvironmentVariables"] = plistlib.loads(plist.read_bytes()).get("EnvironmentVariables") or spec["EnvironmentVariables"]
    body = plistlib.dumps(spec)
    if plist.exists():
        old, new = plistlib.loads(plist.read_bytes()), plistlib.loads(body)
        for d in () if reload else (old, new):
            d.pop("EnvironmentVariables", None)
        if old == new and subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{_label(root, name)}"], capture_output=True).returncode == 0:
            return
        if _later(root, name, plist):
            return
    put(_agents(), plist, body)
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{_label(root, name)}"], capture_output=True)
    done = subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)], capture_output=True, text=True)
    if done.returncode:
        plist.unlink()
        raise ValueError(f"macOS did not accept the job: {done.stderr.strip()}")


# ---------- jobs ----------

def flat_yaml(text: str) -> dict:
    """Read a schedule file. The exporter writes args as a JSON list on one line, so no YAML library is needed."""
    out = {}
    for line in text.splitlines():
        key, sep, value = line.partition(": ")
        if sep and not line.startswith((" ", "#", "-")):
            try:
                out[key] = json.loads(value)
            except ValueError:
                try:      # a note after the value: calendar: {"Hour": 7} # Dublin time
                    got, end = json.JSONDecoder().raw_decode(value)
                    out[key] = got if value[end:].lstrip().startswith("#") else value
                except ValueError:
                    plain = re.fullmatch(r"(True|TRUE|False|FALSE)\s*(?:#.*)?", value.strip())
                    out[key] = plain[1].lower() == "true" if plain else value
    return out


def _over_lines(text: str) -> str:
    """The first setting whose value goes on below its own line, or an empty string."""
    key = ""
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or line.strip() in ("---", "..."):
            continue
        if not line.startswith((" ", "\t", "-")) and (m := re.match(r"([\w-]+):(?:\s+(.*))?$", line)):
            key = m[1]
            if re.fullmatch(r"[|>][-+\d]*\s*(?:#.*)?", m[2] or ""):
                return key
        else:
            return key or "a setting"
    return ""


def load_job(root: Path, name: str) -> dict:
    path = root / JOBS / f"{name}.yaml"
    if not re.fullmatch(r"[\w.-]+", name) or not path.is_file():
        raise ValueError(f"no schedule named {name}")
    text = path.read_text(encoding="utf-8")
    job = flat_yaml(text)
    if many := _over_lines(text):
        one = 'prompt: "First this.\\nThen that." The \\n is a new line' if many == "prompt" else 'calendar: {"Hour": 7, "Minute": 30}'
        raise ValueError(f"{name} does not run: {many} in {JOBS}/{name}.yaml is written over several lines, and only the first would be read. Write it on one line, such as {one}")
    whole = lambda v, low, high: type(v) is int and low <= v <= high
    if job.get("calendar") and not all(isinstance(c, dict) and c and all(k in WHEN and whole(v, *WHEN[k]) for k, v in c.items()) for c in (job["calendar"] if isinstance(job["calendar"], list) else [job["calendar"]])):
        raise ValueError(f'{name} does not run: the calendar line in {JOBS}/{name}.yaml cannot be read. Write it with quotes, such as calendar: {{"Hour": 7, "Minute": 30}}')
    for c in _entries(job):
        if c.get("Day", 1) > calendar.monthrange(2024, c.get("Month", 1))[1]:      # 2024 had a February 29
            raise ValueError(f"{name} does not run: the calendar line in {JOBS}/{name}.yaml names day {c['Day']} of month {c['Month']}, which never comes")
    if job.get("interval") and not whole(job["interval"], 60, 366 * 86400):
        raise ValueError(f"{name} does not run: the interval in {JOBS}/{name}.yaml must be a number of seconds, 60 or more")
    if "always_on" in job and type(job["always_on"]) is not bool:
        raise ValueError(f"{name} does not run: always_on in {JOBS}/{name}.yaml must be true or false")
    if sum(map(bool, (job.get("calendar"), job.get("interval"), job.get("always_on")))) > 1:
        raise ValueError(f"{name} does not run: {JOBS}/{name}.yaml says in more than one way when it runs. Keep one of calendar, interval and always_on")
    if "limit_minutes" in job and not whole(job["limit_minutes"], 1, 10080):
        raise ValueError(f"{name} does not run: limit_minutes in {JOBS}/{name}.yaml must be a whole number of minutes, from 1 to 10080")
    if re.search(r"(?m)^\s*delivery\s*:", text) or "delivery" in job:
        delivery = job.get("delivery")
        if (job.get("always_on") or not isinstance(delivery, str)
                or not re.fullmatch(r"discord:[0-9]{5,25}", delivery)
                or len(re.findall(r"(?m)^\s*delivery\s*:", text)) != 1):
            raise ValueError(f"{name} needs one delivery setting on a timed job, such as delivery: \"discord:123456\"")
    return job


def _timed_job(root: Path, name: str) -> dict:
    """A job that is on. Without a time nothing would ever wake it, and nobody would hear about it."""
    job = load_job(root, name)
    if not job.get("calendar") and not job.get("interval") and not job.get("always_on"):
        raise ValueError(f'{name} does not run: no time can be read in {JOBS}/{name}.yaml. Write it on one line, such as calendar: {{"Hour": 7, "Minute": 30}}')
    return job


METERED = METERED_API_ENV_VARS


def _pays(settings: str) -> bool:
    """Yes and nothing else, and no second line that says something different."""
    said = re.findall(r"^pay_per_use:[ \t]*(.*)$", settings, re.M)
    return bool(said) and all(re.fullmatch(r"""(["']?)yes\1[ \t]*(?:#.*)?""", s, re.I) for s in said)


def _pays_here(root: Path) -> bool:
    settings = root / "x_System/Assistant/owner.yaml"
    return settings.is_file() and _pays(settings.read_text(encoding="utf-8"))


def _job_env(root: Path) -> dict[str, str]:
    """What a job gets from this terminal. A key that is billed per use stays out until the owner says so in owner.yaml."""
    pays = _pays_here(root)
    if pays and shared(root):      # taken back on another computer counts at once, also while that change waits here for a yes
        theirs = _git(root, "show", f"refs/remotes/origin/{_branch(root)}:x_System/Assistant/owner.yaml")
        pays = not theirs.returncode and _pays(theirs.stdout)
    out = models.env(root, local(root), {**{k: v for k, v in os.environ.items() if pays or k not in METERED}, "HARNESS_HOME": str(root)})
    if any((root / ".venv").glob("lib/python*/site-packages/yaml")):      # a plain python3 finds the packages, in a chat and in a test run as on a schedule
        out["PATH"] = ":".join(dict.fromkeys([str((root / VENV).parent), *out.get("PATH", "/usr/bin:/bin").split(":")]))
    return out


LIMIT = 180      # minutes. A run that hangs would otherwise block every later one without a word


def _discord_read(route: str):
    with contextlib.closing(http.client.HTTPSConnection("discord.com", timeout=10)) as conn:
        conn.request("GET", "/api/v10/" + route, headers={
            "Authorization": "Bot " + os.environ["DISCORD_BOT_TOKEN"],
            "User-Agent": "DiscordBot (https://github.com/vp58/founder-harness, 1.0)"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Discord read failed")
        return json.loads(response.read())


def _receipt(channel: str, ref: str) -> str:
    """Only Discord can confirm a new bot post in the requested destination."""
    try:
        bot = _discord_read("users/@me")
        if bot.get("bot") is not True or not bot.get("id"):
            return ""
        for msg in _discord_read(f"channels/{channel}/messages?limit=50"):
            body = msg["content"].strip()
            if (msg["channel_id"] == channel and msg["author"]["id"] == bot["id"]
                    and not msg.get("webhook_id") and body.endswith("\n" + ref)
                    and body[:-len(ref)].strip() and re.fullmatch("[0-9]+", msg["id"])):
                return msg["id"]
    except (OSError, ValueError, http.client.HTTPException, KeyError, TypeError, AttributeError):
        pass
    return ""


def _timed_run(root, run, out, minutes, job):
    if "delivery" not in job:
        return _run(root, run, out, minutes), None
    ref = "run-" + secrets.token_hex(16)
    code = _run(root, run, out, minutes, ref)
    return code, _receipt(job["delivery"].split(":")[1], ref) if code == 0 else ""


def _run(root: Path, run: list[str], out, minutes: int, ref: str = "") -> int | None:
    """Run a timed job and everything it starts. None when it was still going at its limit and was stopped."""
    env = _job_env(root)
    env.pop("HARNESS_DELIVERY_REF", None)
    if ref:
        env["HARNESS_DELIVERY_REF"] = ref
    child = subprocess.Popen(run, cwd=root, stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True, env=env)
    done, before = threading.Event(), {}
    threading.Thread(target=lambda: (child.wait(), done.set()), daemon=True).start()

    def stop(sig, frame):      # the computer shuts down, or its scheduler takes the job off
        _stop_group(child)
        raise SystemExit(128 + sig)
    if threading.current_thread() is threading.main_thread():
        before = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
    try:
        if done.wait(minutes * 60):
            return child.returncode
        _stop_group(child)
        return None
    finally:
        for s, h in before.items():
            signal.signal(s, h)


WHEN = {"Hour": (0, 23), "Minute": (0, 59), "Weekday": (0, 7), "Day": (1, 31), "Month": (1, 12)}


def _other_version(root: Path, name: str, job: dict, zone: str = "") -> str:
    """Why this job, as it was read, is not the one the shared folder has as of the last fetch. "" when it is, "?" when git cannot say."""
    if zone and job.get("calendar") and (theirs := _shared_zone(root)) != zone:
        return f"your time zone is {theirs or 'not set'} in the shared folder and {zone} here. It runs again after .harness/bin/harness network sync, and network accept if changes wait"
    differs = _git(root, "diff", "--quiet", f"refs/remotes/origin/{_branch(root)}", "--", f"{JOBS}/{name}.yaml").returncode
    if differs > 1:
        return "?"
    with contextlib.suppress(ValueError, OSError):
        if not differs and load_job(root, name) == job:
            return ""
    return "this computer has another version of this job than the shared folder. It runs again after .harness/bin/harness network sync, and network accept if changes wait" if differs else "its schedule changed a moment ago, so it starts with the new one at the next look"


def _unreadable(root: Path, name: str, why: str) -> None:
    """The schedule has nobody to read this, so it is noted for status and told once."""
    if local(root)["runs"].get(name, {}).get("note") != why:
        with _edit_local(root) as d:
            d["runs"][name] = {**d["runs"].get(name, {}), "ok": False, "note": why}
        _tell_far(root, f"{my_name(root)}: {why}")


NO_COMMANDS = ("\n\nThis run may not run commands. To tell the owner something, do not run notify.py: add it at the end of Inbox/Notifications.md yourself, as a line with ## and the date and time, "
               "then the message. When another step needs a script, do what you can by reading files, and name the step you could not do.")


def is_script(job: dict) -> bool:
    return bool(job.get("command")) or str(job.get("prompt", "")).startswith("EXEC ")


def command(root: Path, name: str, job: dict, commands: bool) -> list[str]:
    """What the job runs on this computer, or a plain reason it cannot."""
    if not job.get("prompt") and not job.get("command"):
        raise ValueError(f"{name} has nothing to run. Read it with --show {name}")
    if not job.get("calendar") and not job.get("interval") and not job.get("always_on"):
        raise ValueError(f"{name} has no time set. Add a line such as calendar: {{\"Hour\": 9, \"Minute\": 0}} to {root / JOBS / (name + '.yaml')}")
    if is_script(job):
        if not commands:
            raise ValueError(f"{name} runs a script, not an agent. Read it with --show {name}, connect the accounts it uses, then add --allow-commands")
        if not (root / VENV).exists():
            raise ValueError(f"{name} needs the Python packages first. Run: .harness/bin/harness setup")
        run = [str(a) for a in job["command"]] if job.get("command") else ["/bin/sh", "-c", job["prompt"][5:]]
        # Any plain python3 runs inside the private .venv, which has the packages.
        if run[0] in ("python3", str(root / OWN / "bin/python3")) or re.fullmatch(r"/(opt/homebrew|usr/local|usr)/bin/python3(\.\d+)?", run[0]):
            run[0] = str(root / VENV)
        return run
    from . import subscriptions
    if subscriptions.managed(root):
        return subscriptions.launch(root, job["prompt"], commands)
    return models.job_command(root, local(root), job["prompt"], commands, NO_COMMANDS)


def _boot() -> str:
    """Changes at every start of the computer, so a copy of its disk is not taken for the computer itself."""
    path = Path("/proc/sys/kernel/random/boot_id")
    if path.is_file():
        return path.read_text().strip()
    return subprocess.run(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], capture_output=True, text=True, timeout=10).stdout.strip()


def _lease_over(root: Path, name: str, sha: str, was: dict) -> bool:
    """May this computer go ahead? Not while another one holds the lease of a job that never stops. A lease is dead when it
    has not changed for a while by this computer's own clock."""
    if not was.get("lease") or not was.get("by"):
        return True
    if was["lease"] == local(root)["runs"].get(name, {}).get("lease") and str(was["lease"]).endswith(_boot() or "?"):
        return True      # ours: its keeper was killed here, and took the job with it
    watch = local(root)["runs"].get(name, {}).get("watch") or ["", 0]
    if watch[0] == sha:
        return time.time() - watch[1] >= LEASE
    with _edit_local(root) as d:
        d["runs"].setdefault(name, {})["watch"] = [sha, time.time()]
    return False


def _clock_off(root: Path) -> float | None:
    """Seconds this computer's clock is ahead of the shared repository's server. None when the server does not say."""
    url = _git(root, "remote", "get-url", "origin").stdout.strip()
    host = re.match(r"(?:\w+://)?(?:[^@/:]+@)?([A-Za-z0-9.-]+\.[A-Za-z0-9-]+)(?=[:/])", url)
    if not host or url.startswith(("/", ".", "file:")):
        return None
    try:
        ask = http.client.HTTPConnection(host[1], 80, timeout=5)      # only the date is read, and a wrong clock could not open a secure connection
        ask.request("HEAD", "/")
        said = email.utils.parsedate_to_datetime(ask.getresponse().getheader("Date") or "")
        ask.close()
        return time.time() - said.timestamp()
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        return None


def _claim(root: Path, name: str, me: str, now: float, slot: str, nth: list | None = None, runs: bool = True) -> tuple[str, str, list | None]:
    """Ask the shared repository for this run: "yes", "no" (another computer has it) or "unreachable". Also the time before it, and
    which run of its day was the last to happen. With runs off, the time is only marked as missed."""
    ref = f"refs/harness/jobs/{name}"
    if (off := _clock_off(root)) is not None and abs(off) > CLOCK:
        return "clock", f"this computer's clock is {_ago(abs(off)).removesuffix(' ago')} {'ahead' if off > 0 else 'behind'}. Set it right, then the job runs again", None
    refused = set()
    for wait in (0, 5, 20, 60):
        time.sleep(wait)
        seen = _read_ref(root, ref)
        if seen is None:
            continue
        sha, last = seen
        if last.get("by") and (last.get("pending") or last["by"] == me) and [last["by"], last.get("slot"), last.get("at")] != [me, slot, now]:      # asked for, and perhaps never started
            if [me, last.get("slot"), last.get("at")] == [last["by"], *(local(root)["runs"].get(name, {}).get("asked") or [0, 0])] or last.get("pending") and (last["by"] == me or now - last.get("at", 0) >= PENDING):
                last = _not_started(last)
            elif last.get("pending") and last.get("slot", "") >= slot:
                return "wait", "", None
        if not _lease_over(root, name, sha, last):      # this job used to be one that never stops, and may still run elsewhere
            return "busy", "", None
        ahead = last.get("slot", "") > slot and last.get("at", 0) > now + CLOCK      # written by a computer whose clock was wrong
        if ahead and off is None:
            return "clock", (f"{last.get('by') or 'another computer'} has already taken a run at a later time than it is here, so one of the two clocks is wrong. Set it right. "
                             f"If it was the other one, free the job with: git push origin :{ref}"), None
        if slot in last.get("taken", []):      # it ran already, on a computer whose clock was ahead
            return "no", last.get("before", ""), None
        if last.get("slot", "") >= slot and not ahead:
            return ("yes" if (last.get("by"), last.get("slot"), last.get("at")) == (me, slot, now) else "no"), last.get("before", ""), last.get("was")
        ran = last.get("ran")
        if _had(ran, nth):      # it ran today, and its time was moved after that
            return "no", last.get("before", ""), ran
        taken = sorted({s for s in [*last.get("taken", []), *([last["slot"]] if ahead else [])] if s > slot})
        if runs:
            with _edit_local(root) as d:      # before it is sent: the answer may be lost
                d["runs"].setdefault(name, {})["asked"] = [slot, now]
        if _write_ref(root, ref, {"slot": slot, "by": me, "at": now, **({"pending": True} if runs else {}), "before": last.get("slot", "") if not ahead else last.get("before", ""), **({"taken": taken} if taken else {}),
                                   **({"ran": now_ran} if (now_ran := _and(ran, nth) if runs and nth else ran) else {}), **({"was": ran} if ran else {})}, sha):
            return "yes", last.get("slot", ""), ran
        refused.add(sha)
    return ("refused" if len(refused) == 1 and seen else "unreachable"), "", None      # nobody else wrote it, and still it did not take ours


PENDING = 300      # seconds. A claim nobody confirmed by then belongs to a computer that lost its connection, and the next one may take it


def _not_started(last: dict) -> dict:
    """The record as it was before a claim whose job never started."""
    return {"slot": last.get("before", ""), "by": "", "at": 0, **({"taken": last["taken"]} if last.get("taken") else {}), **({"ran": last["was"]} if last.get("was") else {})}


def _confirm(root: Path, name: str, me: str, now: float, slot: str) -> bool | None:
    """The last word before the start: the claim is still ours, and from here on nobody else may take it. False when another computer
    has it, None when the repository cannot say. Then nothing starts, and this computer knows later that it never did."""
    ref = f"refs/harness/jobs/{name}"
    for wait in (0, 2, 5):
        time.sleep(wait)
        if (seen := _read_ref(root, ref)) is None:
            continue
        sha, last = seen
        if (last.get("by"), last.get("slot"), last.get("at")) != (me, slot, now):
            return False
        if not last.pop("pending", None) or _write_ref(root, ref, last, sha):      # without the mark, an earlier try did arrive
            return True
    return None


def _give_back(root: Path, name: str, me: str, now: float, slot: str, before: str) -> None:
    """The job never started here, so the next computer may take this run."""
    seen = _read_ref(root, f"refs/harness/jobs/{name}")
    if seen and (seen[1].get("by"), seen[1].get("slot"), seen[1].get("at")) == (me, slot, now):
        _write_ref(root, f"refs/harness/jobs/{name}", {**_not_started(seen[1]), "slot": before}, seen[0])


def _tell(root: Path, text: str) -> None:
    """A note to the owner through their own channel."""
    tool = root / "x_System/Scripts/notify.py"
    if tool.is_file() and not (_own_dir(root) / "joined").is_file():
        subprocess.run([str(root / OWN / "bin/python3"), str(tool), "--message", _hide(text)], cwd=root, capture_output=True, timeout=120, env={**os.environ, "HARNESS_HOME": str(root)})


def _tell_far(root: Path, text: str) -> None:
    """Something is wrong or waits here, and the owner may sit at another computer. The note is in this computer's Inbox, and that may
    not travel for days while something waits for a yes. So it also goes into this computer's own record, until its Inbox was shared."""
    _tell(root, text)
    try:
        many = bool(roster(root))
    except ValueError:      # the list itself is what is wrong
        many = bool(local(root).get("computer"))
    if many and not local(root).get("read_only"):
        with _edit_local(root) as d:
            d["news"] = [*(d.get("news") or []), {"at": time.time(), "text": _hide(text)[:600]}][-10:]


def _paused(root: Path, name: str, why: str, last: dict) -> None:
    """A job that should run now waits for the owner. Told once for each reason, not at every wake."""
    if last.get("note") != why:
        _tell_far(root, f"The {name} job is paused on {my_name(root)}: {why}")


def _hear(root: Path, zone: str) -> None:
    """Tell here what another computer could not share yet."""
    if _git(root, "fetch", "--quiet", "origin", "+refs/harness/computers/*:refs/harness-heard/*", timeout=120).returncode:
        return
    inbox, heard = root / TOLD, local(root).get("heard") or []
    for name in roster(root).get("computers", {}):
        body = _git(root, "show", f"refs/harness-heard/{name}:record.json")
        if name == my_name(root) or body.returncode:
            continue
        for one in json.loads(body.stdout).get("news") or []:
            said = f"{one['text']} (told on {name}, {dt.datetime.fromtimestamp(one['at'], _zone(zone)).strftime('%Y-%m-%d %H:%M:%S')})"
            key = hashlib.sha256(said.encode()).hexdigest()[:16]
            if key in heard:
                continue
            if not (inbox.is_file() and said in inbox.read_text(encoding="utf-8")):      # a third computer may have passed it on already
                _tell(root, said)
            heard = [*heard, key][-200:]
            with _edit_local(root) as d:
                d["heard"] = heard


def _tell_once(root: Path, text: str) -> None:
    """The same trouble at every wake is one message, until it is over."""
    text = _hide(text)
    with _edit_local(root) as d:
        new = d.get("told") != text
        d["told"] = text
    if new:
        _tell_far(root, text)


def _all_clear(root: Path) -> None:
    if "told" in local(root):
        with _edit_local(root) as d:
            d.pop("told", None)


def _cut_words(root: Path, name: str) -> str:
    return f"was cut off before it was done, so it may have done half its work, and it is not run again by itself. Its log is x_System/Assistant/logs/{name}.log on {my_name(root)}"


def _is_going(root: Path, name: str) -> bool:
    """Does a process hold this job's lock right now?"""
    if not (lock := _own_dir(root) / f"{name}.lock").is_file():
        return False
    with open(lock) as gate:
        try:
            fcntl.flock(gate, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def _cut_off(root: Path, name: str) -> str:
    """Call with the job's lock held. A run that is still marked as going then has nobody left who could finish it: the computer
    went down, or the job was killed. The words for the owner, once."""
    if not local(root)["runs"].get(name, {}).get("running"):
        return ""
    why = _cut_words(root, name)
    with _edit_local(root) as d:
        d["runs"][name].update(ok=False, note=why, running=None)
    return f"The {name} job on {my_name(root)} {why}"


def unfinished(root: Path) -> list[str]:
    """Look at every job here for a run that was cut off, and tell the owner."""
    said = []
    for name in [n for n, r in local(root)["runs"].items() if r.get("running")]:
        with open(_own_dir(root) / f"{name}.lock", "w") as gate:
            try:
                fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:      # it is really running
                continue
            said.append(_cut_off(root, name))
    said = [s for s in said if s]
    for text in said:
        _tell_far(root, text)
    return said


def run_job(root: Path, name: str, zone: str, now: float | None = None) -> int:
    """What the scheduler calls. Decides whether this computer runs the job now, runs it, and notes how it went."""
    root, now = root.expanduser().resolve(), now or time.time()
    if (begun := local(root)).get("starting") and name in begun["jobs"]:
        try:
            said, clear = settle(root)
        except (ValueError, OSError) as exc:
            said, clear = [str(exc)], False
        if not clear:
            print("\n".join(said))
            with _edit_local(root) as d:
                d["runs"][name] = {**d["runs"].get(name, {}), "ok": False, "note": said[0]}
            if said != [BUSY]:
                _tell_once(root, said[0])
            return 1
    unfinished(root)
    mine, net = local(root), roster(root)
    me, allowed = my_name(root), mine["jobs"].get(name)
    on = net["jobs"].get(name, {}).get("on", []) if net else [me]
    if allowed is None or me not in on or (net and not _here_in(root, net)):
        print(f"{name} is not on for this computer")
        return 0
    try:
        job = _timed_job(root, name)
    except ValueError as exc:
        _unreadable(root, name, str(exc))
        report(root)
        return 1
    _own_dir(root).mkdir(parents=True, exist_ok=True)
    with open(_own_dir(root) / f"{name}.lock", "w") as gate:
        try:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"{name} is still running")
            return 0
        last, slot, before = mine["runs"].get(name, {}), "", ""

        def note(**what) -> None:
            with _edit_local(root) as d:
                d["runs"][name] = {**d["runs"].get(name, {}), **what}

        def failed(why: str) -> int:
            """It did not start. The run stays open: this computer tries again at its next wake, or a backup takes it."""
            note(ok=False, note=why, told=slot)
            if last.get("told") != slot and not job.get("always_on"):
                _tell_far(root, f"The {name} job did not start on {me}: {why}")
            report(root)
            return 1

        def unreachable() -> int:
            note(ok=False, note="could not reach the shared repository, so it did not take the run")
            return 1

        if job.get("always_on"):
            return _keep_running(root, name, job, bool(allowed.get("commands")), me, note, failed)
        plan = _plan(job, zone)
        since = last.get("since", now) if last.get("plan") == plan else now      # times from before this plan are not missed runs
        if plan and last.get("plan") != plan:
            note(plan=plan, since=since)
        for look in ("own", "shared"):
            if look == "shared" and net:      # the list may have changed since the last sync: a computer that was taken out must not take the run
                fresh = _shared_roster(root)
                if fresh is None:
                    return unreachable()
                on = fresh.get("jobs", {}).get(name, {}).get("on", []) if _here_in(root, fresh) else []
                if me in on and (why := _other_version(root, name, job, zone)):      # two versions of one job could both run today
                    if why == "?":
                        return unreachable()
                    _paused(root, name, why, last)
                    note(ok=False, note=why)
                    return 0
                if me in on and allowed.get("turn", "") != _turn(fresh, name, me):
                    why = "this job was taken away from this computer and given back, so it waits for a new yes here"
                    _paused(root, name, why, last)
                    note(ok=False, note=why)
                    return 0
                if me not in on:
                    note(note="the shared list does not give this computer the job. If you just turned it on, it starts after the next sync")
                    return 0
            due = _due(job, zone, now - _wait(on.index(me)))
            if not due or last.get("slot", "") >= due[0] and last.get("at", 0) <= now + CLOCK:
                if sys.stdout.isatty():      # a person typed this, not the scheduler
                    print(f"{name} has no run waiting now. To run it once anyway: .harness/bin/harness schedules --run-now {name}")
                return 0
            slot = due[0]
        nth, ran = _nth(job, zone, slot) if plan else None, last.get("ran")
        if _had(ran, nth):      # it ran today, and its time was moved after that
            note(slot=slot)
            return 0
        if plan and due[1] < last.get("yes_at", 0):      # its time was moved, and the last new one lies before you turned the job on
            note(slot=slot)
            return 0
        if plan and now - due[1] > TOO_LATE:
            if due[1] > since:
                if net:
                    got, before, ran = _claim(root, name, me, now, slot, nth, runs=False)
                    if got not in ("yes", "no"):
                        return unreachable() if got == "unreachable" else 0      # looked at again at the next wake
                if not net or got == "yes":
                    gone = [*_skipped(job, zone, max(before, last.get("slot", "")), slot, since, ran), slot]
                    _tell_far(root, f"The {name} job did not run at {_times(gone)}. No computer took that run. It is over 12 hours ago, so the job waits for its next time")
            note(slot=slot)
            return 0
        try:
            run = command(root, name, job, bool(allowed.get("commands")))      # before the claim, so a computer that cannot run it never takes it
        except ValueError as exc:
            return failed(str(exc))
        if net:
            got, before, ran = _claim(root, name, me, now, slot, nth)
            if got == "unreachable":
                return unreachable()
            if got == "clock":
                return failed(before)
            if got == "refused":
                return failed("the shared repository can be read, but it does not take the small records that say who runs a job. Allow this computer to write to refs/harness/* there")
            if got == "busy":
                note(note="waits until another computer has stopped it")
                return 0
            if got == "wait":
                note(note="another computer is about to start it. If it does not, this one takes the run at its next look")
                return 0
            if got == "no":
                note(slot=slot, ok=None, note="")      # it ran elsewhere, so trouble from an earlier time is over
                return 0
            fresh = _shared_roster(root)      # asking can take minutes, and the owner may have taken this computer out meanwhile
            if fresh is None:
                _quietly(_give_back, root, name, me, now, slot, before)
                return failed("the shared repository could not be reached just before it started, so nobody could tell whether it is still meant for this computer")
            if not _here_in(root, fresh) or me not in fresh.get("jobs", {}).get(name, {}).get("on", []):
                _give_back(root, name, me, now, slot, before)
                note(note="the job was taken away from this computer just before it started")
                return 0
            if allowed.get("turn", "") != _turn(fresh, name, me):
                _give_back(root, name, me, now, slot, before)
                note(ok=False, note="this job was taken away from this computer and given back, so it waits for a new yes here")
                return 0
            if why := _other_version(root, name, job, zone):      # it was changed while this computer asked for the run
                _give_back(root, name, me, now, slot, before)
                note(ok=False, note="git could not say whether this is the newest version of the job, so it did not start" if why == "?" else why)
                return 0
            if (sure := _confirm(root, name, me, now, slot)) is None:
                return failed("the shared repository could not be reached just before it started, so nobody could tell whether the run is still this computer's. It did not start. The others may count it as started, so a backup may have left it out")
            if not sure:
                note(note="another computer took this run just before it started here")
                return 0
        if plan and (gone := _skipped(job, zone, max(before, last.get("slot", "")), slot, since, ran)):
            _tell_far(root, f"The {name} job did not run at {_times(gone)}. No computer took it. Only the newest missed time, {_times([slot])}, runs now")
        note(slot=slot, at=now, ran=_and(ran, nth), ok=None, note="", running=True, asked=None, delivery_id=None)      # written first: if the computer goes down now, this is what is left
        log = root / f"x_System/Assistant/logs/{name}.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("ab") as out:
                code, receipt = _timed_run(root, run, out, limit := job.get("limit_minutes", LIMIT), job)
        except OSError as exc:
            if net:
                _give_back(root, name, me, now, slot, before)
            note(slot=last.get("slot", ""), ran=last.get("ran"), running=None)
            return failed(str(exc))
        why = "" if code == 0 else f"{f'stopped with code {code}' if code else f'was still going after {limit} minutes, so it was stopped and may have done half its work'}. Its log is x_System/Assistant/logs/{name}.log on {me}"
        code = 1 if code is None else code
        if code == 0 and receipt == "":
            code, why = 1, "Discord delivery unverified. Check the destination before sending again."
        note(ok=not code, delivery_id=receipt or None, note=why, seconds=int(time.time() - now), running=None)
        _catch_up_after(root, name, zone)
    if code:
        _tell_far(root, f"The {name} job failed on {me}: {why}")
    report(root)
    return code


def settle_login(root: Path) -> None:
    """This terminal may point the AI app at another login, and a schedule never sees that setting. So the owner says once which login
    this folder uses, and chats, test runs and schedules all use that one."""
    if "subscriptions" in local(root):
        return
    key = models.picked(root, local(root))[0]
    app = models.APPS.get(key)
    here = os.environ.get(app.login_env, "") if app else ""
    if not here or (local(root).get("ai_login") or {}).get(key):
        return
    here = str(Path(here).expanduser().resolve())
    what = f"This terminal uses the {app.label} login in {here}. Scheduled jobs would use your usual one"
    if not sys.stdin.isatty():
        raise ValueError(f"{what}, so say which one this folder uses. This one: .harness/bin/harness model {key} --login {shlex.quote(here)}   The usual one: .harness/bin/harness model {key} --login default")
    use = input(f"{what}. Use the one in {here} for everything in this folder? Type yes, or no for the usual one: ").strip().lower()
    if use not in ("y", "yes", "n", "no"):
        raise ValueError("no login was picked, so nothing was started")
    with _edit_local(root) as d:
        d.setdefault("ai_login", {})[key] = here if use in ("y", "yes") else "default"


def run_now(root: Path, name: str, commands: bool = False) -> int:
    """One run by hand, on this computer, with its words on the screen. It changes no schedule: the next planned run still comes."""
    root = root.expanduser().resolve()
    _looked(root)
    if local(root).get("read_only"):
        raise ValueError("this computer joined read-only, so it runs no jobs")
    job = load_job(root, name)
    settle_login(root)
    if job.get("always_on"):
        raise ValueError(f"{name} is a listener that never stops, so it has no single run. Turn it on with --enable {name}")
    run = command(root, name, job, commands)      # what a schedule may do is not a yes for this run
    _own_dir(root).mkdir(parents=True, exist_ok=True)
    with open(_own_dir(root) / f"{name}.lock", "w") as gate:
        try:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(f"{name} is running right now. Try again when it is done") from None
        if shared(root) and _pays_here(root) and not _fetch(root):
            raise ValueError("the shared repository does not answer, so nobody can tell whether your yes to a key billed per use still stands. Try again when you are online")
        print(f"running {name} once, here and now", flush=True)
        code, receipt = _timed_run(root, run, None, limit := job.get("limit_minutes", LIMIT), job)
        if code == 0 and receipt == "":
            print("Discord delivery unverified. Check the destination before sending again.")
            return 1
    if code is None:
        print(f"{name} was still going after {limit} minutes, so it was stopped and may have done half its work")
        return 1
    print(f"{name} finished" if not code else f"{name} stopped with code {code}")
    return code


def _clock() -> float:
    """Seconds that also pass while a laptop sleeps, so its lease has run out when it wakes."""
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


LEASE = 900      # a job that never stops moves to another computer after this many quiet seconds
BEAT = 60


# The job hangs on a line to its keeper. When the keeper is killed, the line breaks and the job ends with everything it started.
TIED = "import os,signal,subprocess,sys,threading\nthreading.Thread(target=lambda:(os.read(0,1),os.killpg(0,signal.SIGKILL)),daemon=True).start()\nsys.exit(subprocess.call(sys.argv[1:],stdin=subprocess.DEVNULL)&255)"


def _keep_running(root: Path, name: str, job: dict, commands: bool, me: str, note, failed) -> int:
    """A job that never stops, on one computer at a time. It holds a lease in the shared repository and renews it while it
    runs. It stops when the job was moved, turned off, or the lease cannot be renewed, so its next home never runs beside it."""
    ref, net = f"refs/harness/jobs/{name}", roster(root)

    def not_mine() -> str:
        """Why this computer must not run it, "" when it may, "?" when the shared list cannot be read."""
        if name not in local(root)["jobs"]:
            return "it was turned off"
        if not net:
            return "the folder is shared now, so it starts again as part of the network" if local(root).get("computer") else ""
        fresh = _shared_roster(root)
        if fresh is None:
            return "?"
        if not _here_in(root, fresh) or me not in fresh.get("jobs", {}).get(name, {}).get("on", []):
            return "it was moved or turned off"
        if local(root)["jobs"][name].get("turn", "") != _turn(fresh, name, me):
            return "it was taken away and given back, so it waits for a new yes here"
        return _other_version(root, name, job)

    def renew(sha: str, by: str = me) -> str:
        """The new record, or "" when someone else wrote it or it cannot be reached."""
        if not _write_ref(root, ref, {"by": by, "id": my_id(root), "at": time.time(), "slot": lease["slot"], "lease": token}, sha):
            return ""
        return (_git(root, "ls-remote", "origin", ref).stdout.split() or [""])[0]

    try:
        run = command(root, name, job, commands)
    except ValueError as exc:
        return failed(str(exc))
    if why := not_mine():
        if why != "?" and why != "it was moved or turned off":
            _paused(root, name, why, local(root)["runs"].get(name, {}))
        note(note="could not reach the shared repository" if why == "?" else why)
        return 0
    token = f"{secrets.token_hex(8)} {_boot()}"
    lease = {"sha": "", "good": _clock(), "why": "", "slot": ""}
    if net:
        seen = _read_ref(root, ref)
        if seen is None:
            return failed("could not reach the shared repository")
        sha, was = seen
        lease["slot"] = was.get("slot", "")      # kept, in case this job had set times before
        if not _lease_over(root, name, sha, was):
            note(note=f"waits until {was['by']} has stopped it")
            return 0
        note(lease=token)
        if not (new := renew(sha)):
            return 0
        lease["sha"] = new

    def look() -> None:
        """One look at the list and one renewal. In the background, because a slow network must not hold up the stop."""
        began = _clock()
        try:
            why = not_mine()
            if why == "?":
                return
            if not why and net:
                if new := renew(lease["sha"]):
                    lease["sha"] = new
                elif (now := _read_ref(root, ref)) and now[1].get("lease") == token:      # our own write landed and only the answer was lost
                    lease["sha"] = now[0]
                    return
                elif now:
                    why = "another computer runs it now"
                else:
                    return
            lease.update(good=began, why=why)
        except (ValueError, OSError):      # the list is being written: look again in a moment
            return

    log = root / f"x_System/Assistant/logs/{name}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    stop, child, gone, looking = threading.Event(), None, True, None
    before = {s: signal.signal(s, lambda *_: stop.set()) for s in (signal.SIGTERM, signal.SIGINT)} if threading.current_thread() is threading.main_thread() else {}
    began, next_look, why, code = time.time(), _clock() + BEAT, "", None
    try:
        with log.open("ab") as out:
            child = subprocess.Popen([sys.executable, "-I", "-c", TIED, *run], cwd=root, stdout=out, stderr=out, stdin=subprocess.PIPE, env=_job_env(root), start_new_session=True)
        note(at=began, ok=True, note="", watch=None)
        threading.Thread(target=_quietly, args=(report, root), daemon=True).start()
        while (code := child.poll()) is None and not why:
            if stop.wait(1):
                why = "stopped"
            elif lease["why"]:
                why = lease["why"]
            elif not net and local(root).get("computer"):
                why = not_mine()
            elif net and _clock() - lease["good"] > LEASE * 2 / 3:
                why = "this computer could not reach the shared repository for a while"
            elif _clock() >= next_look and not (looking and looking.is_alive()):
                looking = threading.Thread(target=look, daemon=True)
                looking.start()
                next_look = _clock() + BEAT
    except OSError as exc:
        why = str(exc)
    finally:      # whatever happened: first the whole group stops, then the lease is let go
        if child:
            gone = _stop_group(child)
            child.stdin.close()
        for s, h in before.items():
            signal.signal(s, h)
        if looking:
            looking.join(5)
        if lease["sha"] and gone and not (looking and looking.is_alive()):
            renew(lease["sha"], by="")      # so the next home need not wait
    note(ok=not code and not why, note=why or (f"stopped with code {code}. Its log is x_System/Assistant/logs/{name}.log on {me}" if code else ""), seconds=int(time.time() - began))
    _quietly(report, root)
    return code or 0


def _quietly(what, *args) -> None:
    with contextlib.suppress(ValueError, OSError):
        what(*args)


def _stop_group(child: subprocess.Popen) -> bool:
    """Stop a job and everything it started. True when nothing is left."""
    for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 10)):
        try:
            os.killpg(child.pid, sig)
        except ProcessLookupError:
            child.poll()
            return True
        except PermissionError:      # a Mac says this about a group whose last process has ended
            pass
        end = time.monotonic() + wait
        while time.monotonic() < end:
            child.poll()
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                child.poll()
                return True
            except PermissionError:      # still ending: the group is gone only when the Mac no longer knows it
                pass
            threading.Event().wait(0.1)
    return False


def _looked(root: Path) -> None:
    if (_own_dir(root) / "joined").is_file():
        raise ValueError("first look at what this folder brought to this computer: .harness/bin/harness network review, then .harness/bin/harness network accept")


def _turn(net: dict, name: str, computer: str) -> str:
    """The mark of this computer's present turn at a job. Taken away and given back, it gets a new one, and an old yes does not fit it."""
    return (net.get("jobs", {}).get(name, {}).get("turns") or {}).get(computer, "")


def _keep(job: dict, on: list[str]) -> dict:
    """The same job on fewer computers. Those that stay keep their turn."""
    return {**job, "on": on, **({"turns": {c: t for c, t in job["turns"].items() if c in on}} if job.get("turns") else {})}


def _consent(root: Path, name: str, commands: bool, zone: str, turn: str = "") -> None:
    _looked(root)
    job = load_job(root, name)
    command(root, name, job, commands)
    due = None if job.get("always_on") else _due(job, zone, time.time())
    with _edit_local(root) as d:
        was = name in d["jobs"]
        d["jobs"][name] = {"commands": bool(commands), **({"turn": turn} if turn else {})}
        if due and not was:      # turning a job on never runs the time that just passed, but one that was on still owes its run
            d["runs"][name] = {**d["runs"].get(name, {}), "slot": due[0], "plan": _plan(job, zone), "since": time.time(), "yes_at": time.time()}


NO_FILE = "its schedule file is not in the folder. Turn on its pack again, or turn the job off"


def apply(root: Path, zone: str, again: str = "") -> list[str]:
    """Make this computer's schedules match the list. It only turns on jobs you allowed on this computer.
    `again` is the job somebody turns on by hand right now: it takes the PATH of this terminal, which may know a newer version of your AI app."""
    out, mine, net, me = [], local(root), roster(root), my_name(root)
    want = {n for n, j in net["jobs"].items() if me in j["on"]} if net else set(mine["jobs"])
    if net and not _here_in(root, net):
        want = set()
        if me not in net["computers"]:
            out.append(f"{me} is not in this network any more, so its jobs are off here")
        elif not mine.get("read_only"):
            out.append(f"another computer in this network is called {me} too, so no job runs here. Join again under another name, in a new folder")
    try:
        have = installed(root)
    except ValueError as exc:
        if want or mine["jobs"] or mine.get("auto"):
            raise
        return [*out, str(exc)]      # this computer runs no jobs, so there is nothing to change
    if mine.get("auto") and shared(root) and SYNC not in have and (not net or me in net["computers"]):
        turn_on(root, SYNC, [], SYNC_EVERY, args=["network", "sync"])
    for name in sorted(have - {SYNC}):
        if name not in want or name not in mine["jobs"] or not (root / JOBS / f"{name}.yaml").is_file():
            turn_off(root, name)
            out.append(f"{name} is off here")
    if net and (gone := {n for n, yes in mine["jobs"].items() if n not in want or yes.get("turn", "") != _turn(net, n, me)}):      # a yes covers one turn at a job: given back later, it needs a new one, and never runs a time from before it
        with _edit_local(root) as d:
            for name in gone:
                d["jobs"].pop(name, None)
        for name in gone & have & want:
            turn_off(root, name)
            out.append(f"{name} is off here")
        mine = local(root)
    for name in sorted(want):
        if not (root / JOBS / f"{name}.yaml").is_file():
            out.append(f"{name} is on the list, but its file is not here. Turn on its pack, or take it off the list")
            if name in mine["jobs"] and mine["runs"].get(name, {}).get("note") != NO_FILE:      # the schedule has nobody to read this
                with _edit_local(root) as d:
                    d["runs"][name] = {**d["runs"].get(name, {}), "ok": False, "note": NO_FILE}
                _tell_far(root, f"{name} does not run on {me} any more: {NO_FILE}")
        elif name not in mine["jobs"] and (_own_dir(root) / "joined").is_file():
            out.append(f"{name} is meant for this computer. First look at what came with the folder: .harness/bin/harness network review")
        elif name not in mine["jobs"]:
            out.append(f"{name} waits for your yes on this computer: .harness/bin/harness schedules --enable {name}" + (" --allow-commands" if is_script(load_job(root, name)) else ""))
        else:
            try:
                job = _timed_job(root, name)
            except ValueError as exc:      # one bad file does not keep the other jobs from their times
                out.append(str(exc))
                _unreadable(root, name, str(exc))
                continue
            on = net["jobs"][name]["on"] if net else [me]
            every = _step(job["interval"], len(on)) if job.get("interval") else None
            turn_on(root, name, wake_times(job, zone, place=on.index(me) if net else None) if job.get("calendar") else [], every, bool(job.get("always_on")), reload=name == again)
            if name not in have:
                out.append(f"{name} is on here")
    if net and me not in net["computers"] and SYNC in have:
        turn_off(root, SYNC)
    return out


_HELD: set[tuple[str, int]] = set()
LIST_WAIT = 60      # seconds


def _list_alone(change):
    """For everything that reads the list of computers and writes it back: no sync or other change comes in between."""
    @functools.wraps(change)
    def alone(root: Path, *a, **k):
        me = (str(root), threading.get_ident())
        if me in _HELD or not roster(root, starting=True):      # one computer has no list to lose. A start that was cut off is for the change itself to judge
            return change(root, *a, **k)
        end = time.monotonic() + LIST_WAIT
        while True:
            with _alone_here(root) as free:
                if free:
                    _HELD.add(me)
                    try:
                        return change(root, *a, **k)
                    finally:
                        _HELD.discard(me)
            if time.monotonic() > end:
                raise ValueError("a sync is still running in this folder, so nothing was changed. Try again in a minute")
            time.sleep(0.5)
    return alone


def may_change(root: Path) -> None:
    """A read-only computer cannot tell the others anything, so a change to the list there would only look done."""
    if local(root).get("read_only"):
        raise ValueError("this computer is read-only, so nothing was changed: it cannot tell the others. Run this on a computer that may write")


@_list_alone
def assign(root: Path, name: str, on: list[str] | None, commands: bool, zone: str) -> str:
    """Turn a job on: on this computer, or on the computers named, first choice first and the rest as its backups."""
    job, net, me = load_job(root, name), roster(root), my_name(root)
    if on and not net:
        raise ValueError("this folder is on one computer. Share it first: .harness/bin/harness network start <private git repository>")
    if net:
        may_change(root)
        now_on = net["jobs"].get(name, {}).get("on", [])
        pick = [_need(c, net) for c in on] if on else now_on or [me]
        if not on and me not in pick:
            raise ValueError(f"{name} runs on {', '.join(pick)}. To move it here: --enable {name} --on {me}. To add this computer as a backup: --enable {name} --on {','.join([*pick, me])}")
        if len(set(pick)) != len(pick):
            raise ValueError("name each computer once")
        if any(net["computers"][c].get("read_only") for c in pick):
            raise ValueError("a read-only computer runs no jobs, because it cannot tell the others which runs it took")
        if len(pick) > 1 and job.get("always_on"):
            raise ValueError(f"{name} never stops, so it can run on one computer only")
    if net and me in pick and not _here_in(root, net):
        raise ValueError("this computer cannot run jobs: it joined read-only, or another computer has its name. Join again under another name, in a new folder")
    if net:
        old = net["jobs"].get(name, {}).get("turns") or {}
        turns = {c: old.get(c, "") if c in now_on else secrets.token_hex(4) for c in pick}
    before, mine = json.dumps(net), local(root)
    if net and on and me in now_on and me in turns and mine["jobs"].get(name, {}).get("turn", "") == turns[me]:      # only where it runs changes, so what you allowed here stays
        commands = commands or bool(mine["jobs"].get(name, {}).get("commands"))
    if not net or me in pick:
        _consent(root, name, commands, zone, turns[me] if net else "")      # first, so a job that cannot run here changes nothing
    if net:
        net["jobs"][name] = {"on": pick, "turns": {c: t for c, t in turns.items() if t}}
        _save_roster(root, net)
    try:
        said = [m for m in apply(root, zone, again=name) if m.startswith(name + " ")]
    except (ValueError, OSError, subprocess.SubprocessError):      # you are told it did not work, so it must not start by itself later
        if net:
            _save_roster(root, json.loads(before))
        with _edit_local(root) as d:
            for part in ("jobs", "runs"):
                d[part].pop(name, None)
                if name in mine[part]:
                    d[part][name] = mine[part][name]
        if name not in mine["jobs"]:
            with contextlib.suppress(ValueError, OSError, subprocess.SubprocessError):
                turn_off(root, name)
        raise
    if net:
        others = [c for c in pick if c != me]
        said += [f"It starts on {', '.join(others)} after you say yes there: .harness/bin/harness schedules --enable {name}" + (" --allow-commands" if is_script(job) else "")] if others else []
        if len(pick) > 1:
            said.append(f"{pick[0]} runs it. If {pick[0]} misses a time, {pick[1]} runs it instead, once.")
        if me in pick[1:] and name not in mine["jobs"]:
            said.append(f"This computer is a backup from the next time on. A run that was missed before now is not made up. To do it now: .harness/bin/harness schedules --run-now {name}")
    return "\n".join(said)


@_list_alone
def unassign(root: Path, name: str, on: list[str] | None, zone: str) -> None:
    net = roster(root)
    if net:
        may_change(root)
    now_on = net.get("jobs", {}).get(name, {}).get("on", []) if net else [my_name(root)] if name in local(root)["jobs"] else []
    if wrong := [c for c in on or [] if c not in now_on]:
        raise ValueError(f"{name} is not on {', '.join(wrong)}. It is " + (f"on {', '.join(now_on)}" if now_on else "off"))
    if not net or not on or my_name(root) in on:
        installed(root)      # stops here when the scheduler cannot be read, before anything says the job is off
    if net and name in net["jobs"]:
        left = [c for c in net["jobs"][name]["on"] if on and c not in on]
        net["jobs"][name] = _keep(net["jobs"][name], left)
        if not left:
            del net["jobs"][name]
        _save_roster(root, net)
    if not net or not on or my_name(root) in on:
        with _edit_local(root) as d:
            d["jobs"].pop(name, None)
    apply(root, zone)


# ---------- sharing the folder ----------

def report(root: Path) -> None:
    """Leave this computer's latest news where the others can read it. Only names, times and job results."""
    if not (net := roster(root)) or not shared(root) or local(root).get("read_only") or not _here_in(root, net) or _gone(root):
        return
    mine = local(root)
    jobs = {n: {k: v for k, v in mine["runs"].get(n, {}).items() if k in ("at", "ok", "note", "slot", "running", "delivery_id")} for n in mine["jobs"]}
    held = (_own_dir(root) / "held").read_text().split() if (_own_dir(root) / "held").is_file() else []
    _write_ref(root, f"refs/harness/computers/{my_name(root)}", {"seen": time.time(), "os": system_name(), "release": release(), "jobs": jobs, "waiting": bool(held) or (_own_dir(root) / "joined").is_file(), "trouble": mine.get("trouble") or {}, "news": mine.get("news") or []}, None)


def release(repo: Path = REPO_ROOT) -> str:
    """A short name for the exact release in this clone."""
    path = repo / "packs.json"
    return hashlib.sha256(path.read_bytes() + made(repo).encode()).hexdigest()[:12] if path.is_file() else ""


def made(repo: Path = REPO_ROOT) -> str:
    """When this release was made, such as 2030-01-31T09:00:00Z. Later sorts higher, so an older clone can be told apart."""
    path = repo / "founder_harness/release.txt"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def _branch(root: Path) -> str:
    return _git(root, "branch", "--show-current").stdout.strip() or "main"


def _has_key(stream, size: int) -> bool:
    """Read any size in pieces that overlap, so a key on the seam is still seen."""
    tail = b""
    while size > 0:
        piece = stream.read(min(size, 4_000_000))
        if not piece:
            raise ValueError("could not read everything that would be shared, so nothing was")
        size -= len(piece)
        if KEYS.search(tail + piece) or SIGN_IN.search(tail + piece):
            return True
        tail = piece[-16384:]      # a sign-in can be a few thousand letters long
    return False


def _shipped_as_is(root: Path, name: str, data: bytes) -> bool:
    """Our own files explain what a key looks like. Those exact examples are fine; a key you added to the same file is not."""
    ours = REPO_ROOT / "system" / name
    found = lambda d: {m[0] for rx in (KEYS, SIGN_IN) for m in rx.finditer(d)}
    return ours.is_file() and found(data) <= found(ours.read_bytes())


SIGN_IN = re.compile(rb'"(?:refresh_token|client_secret|private_key|access_token)"\s*:\s*"(?=[^"\s]*\d)[^"\s]{24,}"')      # a sign-in saved as a file, such as token.json
KEY_FILE = re.compile(r"(?i)(?:^|[-_. /])(?:api[-_ ]?keys?|keys?|tokens?|secrets?|passwords?|passwd|credentials?|creds)(?:[-_. ]|$)[^/]*$")


def _hide(text: str) -> str:
    """The same words with any key in them blanked. Messages and status records are shared, and a key can sit in a file name."""
    return KEYS.sub(b"[key hidden]", text.encode("utf-8", "surrogateescape")).decode("utf-8", "replace")


def _named(name: str) -> str:
    """A file name to look for, with only the first letters of a key in it."""
    return KEYS.sub(lambda m: m[0][:3] + b"[key hidden]", name.encode("utf-8", "surrogateescape")).decode("utf-8", "replace")


def _is_a_key_file(name: str, data: bytes) -> bool:
    """Many services hand out keys with no pattern. A file named after a key that holds one long code and nothing else is one."""
    return bool(SIGN_IN.search(data)) or bool(KEY_FILE.search(name) and re.fullmatch(rb"\s*(?=\S*\d)(?=\S*[A-Za-z])[\w+/=.:~-]{20,512}\s*", data))


def _no_keys(root: Path, names) -> None:
    bad = []
    for n in filter(None, names):
        p = root / n
        if KEYS.search(n.encode()):      # the name is shared too
            bad.append(n)
        elif p.is_file() and not p.is_symlink():
            with p.open("rb") as f:
                hit = _has_key(f, p.stat().st_size)
            if hit and not _shipped_as_is(root, n, p.read_bytes()) or not hit and p.stat().st_size < 20_000 and _is_a_key_file(n, p.read_bytes()):
                bad.append(n)
    if bad:
        raise ValueError(f"these files look like they hold a key or password, so nothing was shared: {', '.join(map(_named, bad[:5]))}. Keep the key on this computer (see Atlas/Reference/Secrets Management.md), take it out of the file, then sync again")


def _new_files(root: Path, env: dict | None = None) -> list[str]:
    """What the next version would add or change. Git keeps a copy of a file the moment it is added, so keys are looked for first."""
    changed = _ok(_git(root, "diff", "--name-only", "--no-renames", "-z", env=env, timeout=600), "git diff").split("\0")
    added = _ok(_git(root, "ls-files", "--others", "--exclude-standard", "-z", env=env, timeout=600), "git ls-files").split("\0")
    return [n for n in dict.fromkeys([*changed, *added]) if n and n != PRIVATE]


FILES_STAY = [":(top,icase)x_System/Attachments", ":(top,icase)x_System/Screenshots", ":(top,exclude,glob)**/.gitkeep"]      # never shared


BIG, SMALL = 10_000_000, 1_000_000


def _too_heavy(root: Path, env: dict | None = None) -> list[str]:
    """New files git should not hold, because it keeps every version for ever: anything over 10 MB, and pictures, PDFs and other
    files that are not text. A small one that belongs to a skill or template may go, and so may what came with a release."""
    found = _ok(_git(root, "ls-files", "--others", "--exclude-standard", "-z", env=env, timeout=600), "git ls-files").split("\0")
    if not env and not _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode:      # staged by hand is new too
        found += _ok(_git(root, "diff", "--cached", "--name-only", "--no-renames", "-z", "--diff-filter=A", timeout=600), "git diff").split("\0")
    out = []
    for n in sorted(set(filter(None, found))):
        p = root / n
        if n.startswith(("x_System/Attachments/", "x_System/Screenshots/")) or p.is_symlink() or not p.is_file():
            continue
        with p.open("rb") as f:
            if _is_heavy(n, p.stat().st_size, f.read(8000)):
                out.append(n)
    return out


def _is_heavy(name: str, size: int, start: bytes) -> bool:
    ours = REPO_ROOT / "system" / name
    if ours.is_file() and ours.stat().st_size == size:      # the one that came with the release, not a new file under its name
        with ours.open("rb") as f:
            if f.read(len(start)) == start:
                return False
    drawn = name.lower().endswith((".svg", ".eps", ".ps", ".rtf"))      # pictures and documents that are written as text
    return size > BIG or (drawn or b"\0" in start or start.startswith(b"%PDF")) and not (size <= SMALL and name.startswith(("x_System/Skills/", "x_System/Templates/")) and name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico")))


def _add(root: Path, heavy: list[str], env: dict | None = None) -> None:
    if heavy:
        _ok(_git(root, "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul", data="\0".join([".", *(f":(top,exclude,literal){n}" for n in heavy)]).encode("utf-8", "surrogateescape"), env=env, timeout=900), "git add")
    else:
        _ok(_git(root, "add", "-A", env=env, timeout=900), "git add")


def _stays_here(root: Path, heavy: list[str]) -> list[str]:
    """Say which files were left out, and tell the owner once about each."""
    # a Keynote talk ends in .key, like a key file, so the ignore list leaves it out already. It stays here too, so it is named
    talks = _git(root, "ls-files", "--others", "--ignored", "--exclude=*.key", "-z", "--", "Atlas", "Calendar", "Efforts", "Inbox", timeout=600).stdout.split("\0")
    heavy = [*heavy, *(n for n in talks if n.lower().endswith(".key") and (root / n).is_file() and zipfile.is_zipfile(root / n))]
    before = local(root).get("heavy", [])
    if heavy != before:
        with _edit_local(root) as d:
            d["heavy"] = heavy
    say = lambda names: _hide(f"{', '.join(names[:5])}{f' and {len(names) - 5} more' if len(names) > 5 else ''} stays on {my_name(root)} and is not shared: files over 10 MB, pictures, PDFs and other files that are not text do not belong in git. Move it to x_System/Attachments/ and keep a copy in your own cloud drive")
    if new := [n for n in heavy if n not in before]:
        _tell(root, say(new))
    return [say(heavy)] if heavy else []


def _commit(root: Path) -> list[str]:
    _configure(root)      # a project cloned into this folder since the last time is left out before git sees it
    heavy = _too_heavy(root)
    _no_keys(root, [n for n in _new_files(root) if n not in heavy])
    _add(root, heavy)
    if heavy:
        _git(root, "rm", "--cached", "--quiet", "--ignore-unmatch", "--pathspec-from-file=-", "--pathspec-file-nul", data="\0".join(f":(top,literal){n}" for n in heavy).encode("utf-8", "surrogateescape"))
    _git(root, "rm", "--cached", "--quiet", "--ignore-unmatch", "--", PRIVATE)      # a folder that was in git before may have it
    _git(root, "reset", "--quiet", "--", *FILES_STAY)      # your own .gitignore may let them in
    names = _git(root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").stdout.split("\0")
    if not any(names) and not _git(root, "diff", "--cached", "--quiet").returncode:
        return heavy
    try:
        _no_keys(root, names)
    except ValueError:
        _git(root, "reset", "--quiet")
        raise
    _ok(_git(root, "commit", "--quiet", "-m", f"Sync from {my_name(root)}", timeout=300), "git commit")
    return heavy


def _check_outgoing(root: Path, theirs: str = "", ours: str = "") -> str:
    """Every saved version that would leave, not only the newest: a key you took out again is still in the history.
    Returns the exact version it looked at, and only that one is shared: someone may save another one meanwhile."""
    ours = ours or _ok(_git(root, "rev-parse", "HEAD"), "git rev-parse")
    if twins := _same_on_a_mac(_files_in(root, ours)) - _same_on_a_mac(_files_in(root, theirs)):
        one, two = sorted(twins)[0]
        raise ValueError(f"{one} and {two} use one name that differs only in capitals or accents, and a Mac cannot hold both, so nothing was shared. Rename one of them, then sync again")
    never = [f":(top,icase){p}" for p in (PRIVATE, OWN, ".venv", "x_System/Credentials")] + [":(top,icase,glob)**/.env", ":(top,icase,glob)**/.env.*"]
    never += [f":(top,exclude,icase,glob)**/.env.{x}" for x in ("example", "sample", "template", "dist")]      # those hold no values
    never += FILES_STAY
    held = _ok(_git(root, "log", "--format=", "--name-only", "--diff-filter=AMT", "--full-history", "-m", ours, *([f"^{theirs}"] if theirs else []), "--", *never, timeout=600), "git log")
    if held:
        fix = f"Run: git reset --soft {theirs[:12]}   and sync again" if theirs else f"Share the folder with a fresh history instead. Nothing is deleted: mv {shlex.quote(str(root / '.git'))} {shlex.quote(str(root) + '.old-git')}   and sync again"
        raise ValueError(f"an earlier saved version holds {held.splitlines()[0]}, which belongs to this computer alone, and everyone in the network could read it there. Nothing was shared. {fix}")
    listed = _ok(_git(root, "rev-list", "--objects", ours, *([f"^{theirs}"] if theirs else []), timeout=600), "git rev-list")
    paths = {(p := l.partition(" "))[0]: p[2] or "a commit message or folder" for l in listed.splitlines()}
    bad, heavy = [], []
    with subprocess.Popen(["git", "cat-file", "--batch"], cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as git:
        for sha, name in paths.items():
            git.stdin.write(sha.encode() + b"\n")
            git.stdin.flush()
            head = git.stdout.readline().split()
            if len(head) != 3:
                raise ValueError("could not read everything that would be shared, so nothing was")
            size = int(head[2])
            if size >= 50_000_000 and _is_heavy(name, size, b""):
                heavy.append(name)
            if size < 50_000_000:      # files, and the file names and messages around them
                data = git.stdout.read(size)
                if head[1] == b"blob" and _is_heavy(name, size, data[:8000]):
                    heavy.append(name)
                hit = KEYS.search(data) or head[1] == b"blob" and SIGN_IN.search(data)
                if hit and not (head[1] == b"blob" and _shipped_as_is(root, name, data)) or not hit and head[1] == b"blob" and size < 20_000 and _is_a_key_file(name, data):
                    if head[1] == b"tree":      # say which file name it is, not only the folder
                        here = _git(root, "ls-tree", "--name-only", "-z", sha).stdout.split("\0")
                        bad += [("" if name == "a commit message or folder" else name + "/") + n for n in here if KEYS.search(n.encode())] or [name]
                    else:
                        bad.append(name)
            else:
                left = _Counted(git.stdout, size)
                if _has_key(left, size):
                    bad.append(name)
                left.drain()
            git.stdout.read(1)
        git.stdin.close()
    if not bad and (heavy := [n for n in dict.fromkeys(heavy) if not theirs or _git(root, "cat-file", "-e", f"{theirs}:{n}").returncode]):      # one the others have already may change
        fix = f"Run: git reset --soft {theirs[:12]}   and sync again" if theirs else f"Share the folder with a fresh history instead. Nothing is deleted: mv {shlex.quote(str(root / '.git'))} {shlex.quote(str(root) + '.old-git')}   and sync again"
        raise ValueError(f"an earlier saved version holds {', '.join(map(_named, heavy[:5]))}: a picture, PDF or other file that is not text, or one over 10 MB. Git would copy it to every computer for good, so nothing was shared. {fix}. The file itself stays here, and a sync leaves it out")
    if bad:
        fix = f"Take it out of the file, or rename the file, then run: git reset -q {theirs[:12]}   and sync again" if theirs else "Its git history needs cleaning first. Ask your agent"
        raise ValueError(f"an earlier saved version of {', '.join(map(_named, sorted(set(bad))[:5]))} looks like it holds a key or password, in the text or in the file name, so nothing was shared. {fix}")
    return ours


class _Counted:
    """A stream that knows how much of this file is left."""

    def __init__(self, stream, size: int):
        self.stream, self.left = stream, size

    def read(self, n: int) -> bytes:
        data = self.stream.read(min(n, self.left))
        self.left -= len(data)
        return data

    def drain(self) -> None:
        while self.left and self.read(4_000_000):
            pass


def incoming(root: Path, theirs: str) -> list[str]:
    """Files another computer changed that can run here, or change what runs here. Two histories can meet at more than one
    point, and git joins from all of them, so a file that differs from any one of those points counts as changed."""
    out = set()
    for base in _bases(root, theirs) or ["HEAD"]:
        parts = _ok(_git(root, "diff", "--raw", "--no-renames", "-z", base, theirs), "could not read what changed, so nothing was taken in").split("\0")
        out |= {name for meta, name in zip(parts[::2], parts[1::2]) if guarded(name) or meta.split()[1] in ("120000", "160000", "100755")}
    return sorted(out)


def _bases(root: Path, theirs: str) -> list[str]:
    return _git(root, "merge-base", "--all", "HEAD", theirs).stdout.split()


@contextlib.contextmanager
def _alone_here(root: Path):
    """One start or sync at a time in this folder. Gives False when another one is busy."""
    _own_dir(root).mkdir(parents=True, exist_ok=True)
    if (str(root), threading.get_ident()) in _HELD:      # this command holds it already
        yield True
        return
    with open(_own_dir(root) / "sync.lock", "w") as gate:
        try:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def sync(root: Path, zone, accept: bool = False, resolve: bool = False) -> list[str]:
    """Share this computer's changes, take in the others', then match this computer's jobs to the list."""
    first: list[str] = []
    if local(root).get("starting"):
        try:
            first, clear = settle(root)
        except (ValueError, OSError) as exc:      # the schedule has nobody to read this
            _tell_once(root, str(exc))
            raise
        if not clear or not roster(root):
            raise ValueError("\n".join(first))
    if not shared(root):
        raise ValueError("this folder is not shared yet. Run: .harness/bin/harness network start <private git repository>")
    with _alone_here(root) as free:
        if not free:
            return ["a sync is already running"]
        unfinished(root)
        joined, began, yes = _own_dir(root) / "joined", time.time(), accept
        if accept and joined.is_file() and joined.read_text(encoding="utf-8").startswith(NOT_COMPARED):
            raise ValueError(f"what came with this folder was never compared with your own release, so there is nothing to say yes to yet, and nothing runs here. Run git pull in the Founder Harness clone on this computer, then join again into a new folder. If you wrote something in {root}, copy it over first")
        if accept and joined.is_file():      # one yes at a time: this one covers what came with the folder
            seen = _own_dir(root) / "joined.shown"
            if not seen.is_file() or seen.read_bytes() != joined.read_bytes():
                raise ValueError("you have not looked yet, so there is nothing to say yes to. Look first: .harness/bin/harness network review")
            joined.unlink()
            seen.unlink()
            accept = False
        try:
            out = _sync(root, accept, resolve)
        except ValueError as exc:
            shut = _shut_out(root) if str(exc) == UNREACHABLE else ""
            if shut:
                exc = ValueError(f"{shut}. Its jobs do not run until this works: git -C {root} fetch origin")
            if str(exc) != UNREACHABLE:      # being offline passes by itself. Anything else waits for a person, and the schedule has nobody to read it
                with _edit_local(root) as d:
                    d["trouble"] = {"text": _hide(str(exc))[:600], "since": (d.get("trouble") or {}).get("since") or time.time()}
                _tell_once(root, f"{my_name(root)} stopped sharing with your other computers: {exc}")
                _quietly(report, root)
            raise exc
        with _edit_local(root) as d:
            d.pop("away", None)
            if out[-1:] in (["shared"], ["up to date"]):      # the Inbox went along
                d["news"] = [n for n in d.get("news") or [] if n["at"] >= began]
    try:
        out += _look_at_addresses(root, yes)
        out += apply(root, zone() if callable(zone) else zone)      # read after the merge: the owner may have moved to another time zone
    except (ValueError, OSError, subprocess.SubprocessError) as exc:      # shared, but the times on this computer are not what the list says
        with _edit_local(root) as d:
            d["trouble"] = {"text": _hide(str(exc))[:600], "since": (d.get("trouble") or {}).get("since") or time.time(), "jobs": True}
        _tell_once(root, f"{my_name(root)} could not set its schedules to match the list, so a job there may not run at its time: {exc}")
        _quietly(report, root)
        raise ValueError(f"shared, but the schedules here could not be set: {exc}") from None
    _all_clear(root)
    with _edit_local(root) as d:
        d.pop("trouble", None)
    if my_name(root) in roster(root).get("computers", {}):
        _quietly(_hear, root, zone() if callable(zone) else zone)
    report(root)
    return [*first, *out]


UNREACHABLE = "could not reach the shared repository"
NOT_COMPARED = "everything: it could not be compared with this release yet"


def _no_half_merge(root: Path) -> None:
    if any((root / ".git" / n).exists() for n in ("MERGE_HEAD", "rebase-merge", "rebase-apply")):
        raise ValueError("a merge is half done in this folder. Ask your agent to finish it, then try again")


def _sync(root: Path, accept: bool, settle: bool = False) -> list[str]:
    held, mine, agreed = _own_dir(root) / "held", local(root), _own_dir(root) / "agreed"
    shown = _own_dir(root) / ("shown" if accept else "agreed")      # a yes given before a clash still holds when you settle the clash
    yes = shown.read_text().strip() if (accept or settle) and shown.is_file() else ""
    _no_half_merge(root)
    branch, read_only = _branch(root), mine.get("read_only")
    if not (root / ROSTER).is_file():
        _ok(_git(root, "checkout", "HEAD", "--", ROSTER), "the list of computers is missing")
    if not read_only:
        names = lambda *how: set(filter(None, _ok(_git(root, "diff", *how, "--name-only", "--no-renames", "-z", timeout=600), "git diff").split("\0")))
        if both := sorted(names("--cached") & names()):      # a sync saves the files as they are, and what you staged would be gone
            raise ValueError(f"you staged a version of {', '.join(both[:5])} that differs from the file, and a sync would lose it, so this computer does not sync. Commit it with git commit, or drop it with: git restore --staged <file>. Then sync again")
    said = [] if read_only else _stays_here(root, _commit(root))
    said += [f"{p} has a git history of its own, so it is not shared here. Share it through its own repository" for p in _inner(root)]
    def out_of_it(now: dict) -> list[str]:
        put(root, root / ROSTER, _roster_text(now))      # only here, so its jobs and its own sync go off
        text = f"{my_name(root)} was removed from the network, so its folder takes in nothing more, nothing from it was shared and its jobs are off. Your edits are still in {root}. To use this computer again, join from it into a new folder and copy over what you need"
        _tell_once(root, text)
        return [*said, text]
    if _gone(root):
        net, me = roster(root), my_name(root)
        left = {n: _keep(j, on) for n, j in net["jobs"].items() if (on := [c for c in j["on"] if c != me])}
        return out_of_it({**net, "computers": {n: c for n, c in net["computers"].items() if n != me}, "jobs": left})
    for _ in range(5):
        if not (theirs := _fetch(root)):
            raise ValueError(UNREACHABLE)
        if _git(root, "cat-file", "-e", f"{theirs}:{ROSTER}").returncode:
            raise ValueError(f"another computer deleted the list of computers, so nothing was taken in. Find out which one: git log origin/{branch} -- {ROSTER}")
        if (now := _removed(root, theirs)) is not None:
            return out_of_it(now)
        if _git(root, "merge-base", "--is-ancestor", theirs, "HEAD").returncode:
            risky, before, part = incoming(root, theirs), theirs, None
            if planted := _planted(risky):
                raise ValueError(f"another computer put files in {', '.join(planted)}, which belongs to each computer alone. Nothing was taken in. Find out which computer did it: git log origin/{branch} -- {' '.join(planted)}")
            if not read_only and (risky and mine.get("guard", True) or (_own_dir(root) / "list.agreed").is_file()):
                theirs = _share_list(root, theirs)
            if risky and mine.get("guard", True):
                seen = held.read_text().split() if held.is_file() else []
                seen_at = yes
                # A yes covers exactly what review showed. What came in after it is looked at on its own, in the next round.
                if seen_at and seen_at not in (theirs, before) and not _git(root, "merge-base", "--is-ancestor", seen_at, theirs).returncode and _git(root, "merge-base", "--is-ancestor", seen_at, "HEAD").returncode:
                    part, theirs = roster(root), seen_at      # the list here was just joined with the newest one, so it stays
                elif not seen_at or seen_at not in (theirs, before):
                    put(_own_dir(root), held, f"{theirs}\n")
                    told = _own_dir(root) / "held-told"      # every note synced elsewhere moves `theirs`: only something new that waits is worth a message
                    known = set(told.read_text().splitlines()) if told.is_file() else set()
                    if set(risky) - known:
                        put(_own_dir(root), told, "\n".join(sorted({*known, *risky})) + "\n")
                        _tell_far(root, f"{my_name(root)} is holding changes from another computer: {len(risky)} scripts, skills or settings. Until your yes there, nothing written on {my_name(root)} is shared either. On {my_name(root)} run: .harness/bin/harness network review")
                    return [*said, f"{len(risky)} scripts, skills or settings changed on another computer and wait for your yes. Look first: .harness/bin/harness network review. Then take in what it showed: .harness/bin/harness network accept"]
            (_own_dir(root) / "held-told").unlink(missing_ok=True)      # nothing waits, or the owner said yes: the next change is news again
            if hidden := _only_here(root, theirs):
                raise ValueError(f"another computer now shares {', '.join(hidden[:5])}, and this computer has its own file there that your ignore list keeps out of sharing. Nothing was taken in, so yours is safe. Move or rename yours, then sync again")
            _no_twins(root, theirs)
            mine_was, notes = roster(root), _own_notes(root) if read_only else ""
            base = _git(root, "show", f"{_git(root, 'merge-base', 'HEAD', theirs).stdout.strip()}:{ROSTER}")
            if not read_only and _git(root, "diff", "--quiet", "HEAD", "--", ROSTER).returncode:      # the list was changed here meanwhile: save it, so it is joined and not refused
                _commit(root)
            merged = _git(root, "merge", "--quiet", "--no-edit", "-X", "no-renames", theirs, timeout=600)      # a note's edits never follow it into a script
            if notes:
                with (root / TOLD).open("a", encoding="utf-8") as f:
                    f.write(notes)
            if merged.returncode:
                files = [n for n in _git(root, "diff", "--name-only", "-z", "--diff-filter=U").stdout.split("\0") if n]
                spot, settled = _drafts(root), False
                try:
                    if files and settle and spot.is_dir():
                        _settle_clash(root, spot, files)
                        settled = True
                    elif files:
                        _keep_clash(root, spot, files, theirs)
                finally:
                    if not settled:
                        _git(root, "merge", "--abort")
                if not settled:
                    if yes:
                        put(_own_dir(root), _own_dir(root) / "agreed", yes)
                    raise ValueError(f"the same lines changed on two computers: {', '.join(files)}. Nothing was lost, and nothing is shared until you choose. A draft of each file with both versions in it is in {spot.relative_to(root)}/, next to the other computer's own file. Ask your agent to show you both and to put what you choose in the draft. Then: .harness/bin/harness network resolve"
                                     if files else "could not join the two versions: " + merged.stderr.strip()[-300:])
            if not read_only and roster(root):
                _save_roster(root, part or roster(root))      # the table in the guide follows the joined list
                _commit(root)
            if part is not None:
                yes = ""
                said.append("took in what you looked at")
                continue
            said += _both_changed(root, json.loads(base.stdout) if not base.returncode else {}, mine_was, roster(root))
        for done in (held, agreed, _own_dir(root) / "list.agreed"):
            done.unlink(missing_ok=True)
        if read_only or _git(root, "rev-parse", "HEAD").stdout.strip() == theirs:
            return [*said, "up to date"]
        ours = _check_outgoing(root, theirs)
        if not (pushed := _git(root, "push", "--quiet", "origin", f"{ours}:refs/heads/{branch}", timeout=600)).returncode:
            return [*said, "shared"]
    raise ValueError(f"the shared repository did not take this computer's changes: {pushed.stderr.strip()[-300:]}")


TOLD = "Inbox/Notifications.md"


def _own_notes(root: Path) -> str:
    """What was told on a read-only computer. It never shares, so its own lines would stand in the way of the next version: they are
    taken out here and go back at the end of the file."""
    path, was = root / TOLD, _git(root, "show", f"HEAD:{TOLD}")
    text, base = path.read_text(encoding="utf-8") if path.is_file() and not linked(root, path) else "", was.stdout if not was.returncode else ""
    if text == base or not text.startswith(base):
        return ""
    if was.returncode:
        path.unlink()
    else:
        put(root, path, base)
    return text[len(base):]


def _only_here(root: Path, theirs: str) -> list[str]:
    """Files that arrive where this computer has an ignored one of its own. Git would write over it without a word."""
    new = [n for n in _ok(_git(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", "HEAD", theirs, timeout=600), "git diff").split("\0") if n and (root / n).is_file()]
    ignored = set(_git(root, "check-ignore", "--no-index", "-z", "--stdin", data="\0".join(new).encode()).stdout.split("\0")) if new else set()
    same = lambda n: _git(root, "hash-object", "--", n).stdout.strip() == _git(root, "rev-parse", f"{theirs}:{n}").stdout.strip()
    lost = {n for n in new if n in ignored and not same(n)}
    # A file of yours where a folder arrives, and a folder of yours where a file arrives.
    arriving = [n for n in _ok(_git(root, "diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", "HEAD", theirs, timeout=600), "git diff").split("\0") if n]
    ways = {str(p) for n in arriving for p in Path(n).parents if str(p) != "." and (root / p).is_file()}
    if folders := [n for n in arriving if (root / n).is_dir()]:
        ways |= {n for n in _git(root, "ls-files", "-z", "--others", "--", *folders).stdout.split("\0") if n}
    tracked = set(_git(root, "ls-files", "-z", "--", *ways).stdout.split("\0")) if ways else set()
    return sorted(lost | (ways - tracked))


def _shut_out(root: Path) -> str:
    """Why the shared repository cannot be reached, when waiting does not help: git's own words about access, or two days of silence."""
    said = _git(root, "ls-remote", "origin", "HEAD", timeout=60)
    if said.returncode and re.search(r"permission denied|authentication failed|could not read (?:username|password)|not found|access denied|not authorized|\b40[13]\b|does not appear to be a git repository|host key", said.stderr, re.I):
        return "the shared repository no longer lets this computer in: " + (said.stderr.strip().splitlines() or [""])[0][:200]
    with _edit_local(root) as d:
        away = d.setdefault("away", time.time())
    return "the shared repository could not be reached for two days" if time.time() - away > 2 * 86400 else ""


def _removed(root: Path, theirs: str) -> dict | None:
    """The shared list, when it says this computer was taken out. A computer that just joined, or that takes itself out, is not on
    one side only because its own change has not arrived yet."""
    def at(ref: str) -> dict:
        got = _git(root, "show", f"{ref}:{ROSTER}")
        return json.loads(got.stdout) if not got.returncode else {}

    me, now = my_name(root), at(theirs)
    mine = lambda net: (c := net.get("computers", {}).get(me)) is not None and c.get("id", my_id(root)) == my_id(root)
    if mine(now) or not (any(mine(at(b)) for b in _bases(root, theirs)) or me not in now.get("computers", {}) and me not in roster(root).get("computers", {})):
        return None
    return {"version": 1, "computers": now.get("computers") or {}, "jobs": now.get("jobs") or {}}


def _both_changed(root: Path, base: dict, mine: dict, now: dict) -> list[str]:
    """Name what was changed here and on another computer. When the choice made here lost, the owner is told."""
    said = []
    for pc, had in mine.get("computers", {}).items():
        old, new = base.get("computers", {}).get(pc), now.get("computers", {}).get(pc)
        for key in sorted({*had, *(old or {})}) if old and new else []:
            if had.get(key) != old.get(key) and new.get(key) != had.get(key):
                show = lambda v: ", ".join(v) if isinstance(v, list) else str(v or "nothing")
                said.append(f"the {key} of {pc} was changed here and on another computer. It is now {show(new.get(key))}, as set there. Here it was {show(had.get(key))}. To change it: .harness/bin/harness network set {pc}")
                _tell(root, said[-1])
    on = lambda net, job: net.get("jobs", {}).get(job, {}).get("on", [])
    for job in sorted({*base.get("jobs", {}), *mine.get("jobs", {})}):
        was, had, new = (on(d, job) for d in (base, mine, now))
        if had == was or new == had:
            continue
        if had and set(had) < set(new):
            said.append(f"{job} was changed here and on another computer, and both changes were kept. It now runs on {new[0]}, with {', '.join(new[1:])} as backup in that order")
            continue
        text = f"{job} was changed here and on another computer. It is now {'on ' + ', '.join(new) if new else 'off'}, as set there. Here it was {'on ' + ', '.join(had) if had else 'off'}"
        said.append(text + (f". To have it your way: .harness/bin/harness schedules --enable {job} --on {','.join(had)}" if had else f". To turn it off: .harness/bin/harness schedules --disable {job}"))
        _tell(root, said[-1])
    return said


def _drafts(root: Path) -> Path:
    """Where the two versions of the files in this clash wait. The name follows the versions, so a new clash never overwrites a draft."""
    return root / OWN / "clash" / hashlib.sha256(_git(root, "ls-files", "-u", "-z").stdout.encode("utf-8", "surrogateescape")).hexdigest()[:12]


def _settle_clash(root: Path, spot: Path, files: list[str]) -> None:
    """Take the drafts as the result, inside the merge that is open now."""
    marks = re.compile(rb"^(?:<{7}|>{7})(?: |$)", re.M)
    if open_ := [n for n in files if (spot / n).is_file() and marks.search((spot / n).read_bytes())]:
        raise ValueError(f"both versions are still in {', '.join(str(spot / n) for n in open_[:5])}. Choose, take out the lines with <<<<<<<, ======= and >>>>>>>, then run it again")
    for n in files:
        if (spot / n).is_file():
            put(root, root / n, (spot / n).read_bytes(), (root / n).stat().st_mode & 0o777 if (root / n).is_file() else None)
        else:      # you deleted the draft, so the file goes. Both versions stay in git
            (root / n).unlink(missing_ok=True)
    _no_keys(root, files)
    _ok(_git(root, "add", "-A", "--", *files), "git add")
    _ok(_git(root, "commit", "--quiet", "--no-edit", timeout=300), "git commit")
    for n in files:      # only our drafts go: a note you put beside them stays
        for name in (n, n + ".other-computer"):
            (spot / name).unlink(missing_ok=True)
    for d in sorted((p for p in [spot, *spot.rglob("*")] if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        with contextlib.suppress(OSError):
            d.rmdir()
    if spot.is_dir():
        print(f"You had files of your own beside the drafts. They are still in {spot}")


def _keep_clash(root: Path, spot: Path, files: list[str], theirs: str) -> None:
    """A draft of each file with both versions in it, and the other computer's file as it was, in the folder that is never shared."""
    if spot.is_dir():      # you may be working in it
        return
    half = spot.with_name(spot.name + ".half")      # it gets its name when every draft is there, because a missing draft means "delete this file"
    shutil.rmtree(half, ignore_errors=True)
    for n in files:
        other = subprocess.run(["git", "show", f"{theirs}:{n}"], cwd=root, capture_output=True, timeout=120)
        for name, data in ((n, (root / n).read_bytes() if (root / n).is_file() else b""), (n + ".other-computer", portable.smudge(other.stdout, str(root), str(Path.home())) if not other.returncode else b"(deleted there)\n")):
            (half / name).parent.mkdir(parents=True, exist_ok=True)
            put(root, half / name, data)
    os.rename(half, spot)


def _share_list(root: Path, theirs: str) -> str:
    """Keep the list of computers and jobs in step by itself, while other changes still wait for a yes. Turning a job off must
    not wait for a review. What was last agreed is written down, so an old change is never sent twice. Returns the newest shared version."""
    agreed = _own_dir(root) / "list.agreed"
    texts = [_git(root, "show", f"{c}:{ROSTER}") for c in (_git(root, "merge-base", "HEAD", theirs).stdout.strip(), "HEAD", theirs)]
    if any(x.returncode for x in texts):
        return theirs
    base, ours, now = (json.loads(x.stdout) for x in texts)
    if agreed.is_file():
        base = json.loads(agreed.read_text(encoding="utf-8"))
    joined = portable.merge(base, ours, now, agreed=True)
    text = (json.dumps(joined, indent=1, ensure_ascii=False) + "\n").encode()
    if KEYS.search(text):
        return theirs
    if joined != now:
        blob, index = _ok(_git(root, "hash-object", "-w", "--stdin", data=text), "git"), _own_dir(root) / "list.index"
        index.unlink(missing_ok=True)
        env = {"GIT_INDEX_FILE": str(index)}
        _ok(_git(root, "read-tree", theirs, env=env), "git")
        _ok(_git(root, "update-index", "--cacheinfo", f"100644,{blob},{ROSTER}", env=env), "git")
        commit = _ok(_git(root, "commit-tree", _ok(_git(root, "write-tree", env=env), "git"), "-p", theirs, "-m", f"List from {my_name(root)}"), "git")
        index.unlink(missing_ok=True)
        if _git(root, "push", "--quiet", "origin", f"{commit}:refs/heads/{_branch(root)}", timeout=600).returncode:
            return theirs
        theirs = commit
    put(_own_dir(root), agreed, text)
    _both_changed(root, base, ours, joined)
    live = roster(root)      # someone may have changed the list here while this sync was fetching
    if joined != ours or live != ours:
        _save_roster(root, joined if live == ours else portable.merge(ours, live, joined, agreed=True))
        _commit(root)
    return theirs


def first_look(root: Path, names: list[str]) -> list[str]:
    """After a join: what the folder brought that this computer cannot check against its own release. No job runs until a yes."""
    if not names:
        (_own_dir(root) / "joined").unlink(missing_ok=True)
        return []
    put(_own_dir(root), _own_dir(root) / "joined", "\n".join(names) + "\n")
    return [f"{len(names)} scripts, skills or settings in this folder were changed or added by your other computers. Look before you open an agent here: .harness/bin/harness network review. No job runs here until: .harness/bin/harness network accept"]


def review(root: Path) -> list[str]:
    held, joined = _own_dir(root) / "held", _own_dir(root) / "joined"
    if joined.is_file():
        names = joined.read_text(encoding="utf-8").splitlines()
        put(_own_dir(root), _own_dir(root) / "joined.shown", joined.read_bytes())
        return [f"This folder came from another computer. {len(names)} scripts, skills or settings in it are not the ones this release ships:", *("  " + n for n in names), "",
                "Read them before you open an agent here or turn on a job. Then: .harness/bin/harness network accept"]
    if new := new_addresses(root):
        with _edit_local(root) as d:
            d["addresses_shown"] = {n: [a, roster(root)["computers"][n].get("id")] for n, a in new.items()}
    where = [f"{n} is now reached at {a}. Agents here use that address only after your yes" for n, a in sorted(new.items())]
    if not held.is_file():
        return [*where, "Take them in: .harness/bin/harness network accept"] if where else ["Nothing is waiting."]
    theirs = held.read_text().split()[0]
    put(_own_dir(root), _own_dir(root) / "shown", theirs)
    who = sorted(set(_git(root, "log", "--no-merges", "--format=%s", f"HEAD..{theirs}").stdout.splitlines()))
    return [*where, "Waiting: " + "; ".join(who[:6]), *("  " + n for n in incoming(root, theirs)), "",
            f"Read every line: git diff --no-renames HEAD{'...' if len(_bases(root, theirs)) < 2 else ' '}{theirs[:12]}", "Take them in: .harness/bin/harness network accept"]


def new_addresses(root: Path) -> dict[str, str]:
    """Addresses in the list that nobody said yes to on this computer. Agents here do not get them until then."""
    known = local(root).get("addresses") or {}
    ids = local(root).get("address_ids") or {}      # a yes is for one computer: another one under the same name needs its own
    return {n: c["address"] for n, c in roster(root).get("computers", {}).items() if c.get("address") and (known.get(n) != c["address"] or ids.get(n, c.get("id")) != c.get("id"))}


def _agree_addresses(root: Path, which: dict[str, str]) -> None:
    if which:
        with _edit_local(root) as d:
            d["addresses"] = {**(d.get("addresses") or {}), **which}
            listed = roster(root).get("computers", {})
            d["address_ids"] = {**(d.get("address_ids") or {}), **{n: listed.get(n, {}).get("id") for n in which}}


def _look_at_addresses(root: Path, accept: bool) -> list[str]:
    """After a sync: a yes covers the addresses the review showed. The others wait, and the owner hears it once."""
    new, mine = new_addresses(root), local(root)
    listed = roster(root).get("computers", {})      # a yes is for the computer the review showed, not for another one under its name
    ok = new if not mine.get("guard", True) else {n: a for n, a in new.items() if accept and (mine.get("addresses_shown") or {}).get(n) == [a, listed.get(n, {}).get("id")]}
    _agree_addresses(root, ok)
    if not (wait := {n: a for n, a in new.items() if n not in ok}):
        return []
    text = f"the address of {', '.join(sorted(wait))} was given or changed on another computer and waits for your yes here. Look first: .harness/bin/harness network review. Then: .harness/bin/harness network accept"
    if mine.get("addresses_told") != wait:
        with _edit_local(root) as d:
            d["addresses_told"] = wait
        _tell_far(root, f"{my_name(root)}: {text}")
    return [text]


def _check_name(name: str) -> str:
    if not NAME.fullmatch(name):
        raise ValueError(f"{name} does not work as a name. Use small letters, numbers and dashes, such as studio or server-1")
    return name


def _check_url(url: str) -> str:
    if not re.fullmatch(r"[^\s-][^\s]*", url):
        raise ValueError("that does not look like a git repository address")
    if re.match(r"https?://[^/]*@", url) or re.match(r"\w+://[^/@]*:[^/]*@", url) or KEYS.search(url.encode()):      # it would be saved and shown
        raise ValueError("that address holds a password or a key. Use it without: git@github.com:you/repo.git, or https:// with git's own sign-in")
    return url


def _check_address(address: str) -> str:
    if address and not re.fullmatch(r"[A-Za-z0-9_][\w.-]*@[A-Za-z0-9][\w.:-]*", address):
        raise ValueError(f"{address} does not look like user@host")
    return address


def _wait_for_listeners(root: Path) -> None:
    """A job that never stops, started while this computer was alone, ends before others can take it over. It sees the change by itself."""
    for name in local(root)["jobs"]:
        if (root / JOBS / f"{name}.yaml").is_file() and load_job(root, name).get("always_on"):
            with open(_own_dir(root) / f"{name}.lock", "w") as gate:
                for _ in range(400):
                    try:
                        fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        threading.Event().wait(0.1)
                else:
                    raise ValueError(f"{name} is still running here. Turn it off first: .harness/bin/harness schedules --disable {name}")


def start(root: Path, url: str, zone: str, name: str | None = None, labels: list[str] | None = None, auto: bool = True, private: bool = False) -> list[str]:
    """Turn a folder on one computer into a network of one, ready for more."""
    me = _check_name(name or hostname())
    _check_url(url)
    open_to_all = _public(url)
    if open_to_all is None and not private and not Path(url).expanduser().is_dir():
        raise ValueError("this computer cannot tell whether that repository is private, and your notes will be in it. Check it yourself, then run the same command with --private")
    if open_to_all:
        raise ValueError("anyone can read that repository. Your notes will be in it, so make it private first")
    with _alone_here(root) as free:
        if not free:
            raise ValueError("a start or a sync is running in this folder. Try again in a moment")
        if local(root).get("starting"):      # an earlier start was cut off: first find out how it ended
            said, clear = _settle(root)
            if not clear:
                raise ValueError("\n".join(said))
            if roster(root, starting=True):
                return [*said, *_welcome(root)]
        _start(root, url, me, labels or [], auto, private)
    return [f"This folder is now a network with one computer: {me}." + _auto_sync(root), *_stays_here(root, _too_heavy(root)), *_welcome(root)]


# How a start stays safe. It writes down what it is about to change (local()["starting"]), makes the first shared version
# with a git list of its own, and sends that. Your branch, your staging and your files change only after it arrived, so
# a start that fails has nothing of yours to put back. While it is not known whether it arrived, no job runs here.

def _start(root: Path, url: str, me: str, labels: list[str], auto: bool, private: bool) -> None:
    there = _git(root, "ls-remote", url)
    _ok(there, "this computer cannot reach that repository. Check the address and that this computer may write to it")
    if roster(root, starting=True) and "refs/heads/" in there.stdout:
        raise ValueError("this folder is already a network. See it with: .harness/bin/harness network")
    joined_up, theirs = shared(root), _earlier(root, url, there.stdout)
    if joined_up and "refs/heads/" in there.stdout and not _git(root, "fetch", "--quiet", url, f"refs/heads/{_branch(root)}", timeout=600).returncode and not _git(root, "cat-file", "-e", f"FETCH_HEAD:{ROSTER}").returncode:
        raise ValueError("that repository already holds a network, and a new start would replace its list of computers. Use join, in a new folder")
    if not joined_up and not theirs and local(root).get("left") == url and (root / ".git").is_dir() and not _git(root, "fetch", "--quiet", url, f"refs/heads/{_branch(root)}", timeout=600).returncode:
        back = _git(root, "rev-parse", "FETCH_HEAD").stdout.strip()      # this folder was shared there before. Fine while nobody added anything since
        theirs = back if not _git(root, "merge-base", "--is-ancestor", back, "HEAD").returncode else ""
    if [l for l in there.stdout.splitlines() if "refs/harness/" not in l] and not joined_up and not theirs:
        raise ValueError("that repository is not empty. To bring this computer into an existing network use join; to start one, use an empty repository")
    if not (root / ".git").is_dir():
        _ok(_git(root, "init", "--quiet", "-b", "main"), "git init")
    elif not _git(root, "rev-parse", "--verify", "--quiet", "HEAD").returncode and _git(root, "symbolic-ref", "--quiet", "HEAD").returncode:
        raise ValueError("git is looking at an older saved version in this folder. Go back to your branch first: git switch main")
    _no_half_merge(root)
    if joined_up and _git(root, "remote", "get-url", "origin").stdout.strip() != url:
        raise ValueError("this folder already has a different git repository as origin")
    was, branch, mine = _git(root, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip(), f"refs/heads/{_branch(root)}", local(root)
    if linked(root, root / ROSTER):
        raise ValueError(f"{ROSTER} is a link. Put a real file there, or remove it, then run this again")
    code, meta = lambda b: b if b is None else base64.b64encode(b).decode(), {}
    for n, lines in _blocks(root).items():      # as it is, and as we will write it
        now = p.read_bytes() if (p := root / ".git/info" / n).is_file() else None
        meta[n] = [code(now), code(_with_block(now or b"", lines))]
    with _edit_local(root) as d:
        d["starting"] = {"url": url, "branch": branch, "was": was, "remote": not joined_up, "before": {k: mine[k] for k in ("computer", "guard", "auto") if k in mine},
                         "config": {k: [_get_all(root, k), v] for k, v in _git_settings(root).items()}, "meta": meta}
        d.update(computer=me, guard=True, auto=auto)
    try:
        if not joined_up:
            _ok(_git(root, "remote", "add", "origin", url), "git remote")
        for place in _git(root, "remote", "get-url", "--push", "--all", "origin").stdout.split():      # git can be told to send somewhere else than it reads
            if place != url and (_public(place) or not private):
                raise ValueError(f"this folder's git sends to {place}, not to the address you gave. Remove that setting, or check that nobody else can read it and add --private")
        _wait_for_listeners(root)
        _configure(root)
        parents = [was] if was and was == theirs else [p for p, other in ((was, theirs), (theirs, was)) if p and not (other and _git(root, "merge-base", "--is-ancestor", p, other).returncode == 0)]
        data = {"version": 1, "computers": {me: {"id": my_id(root), "os": system_name(), "labels": labels, "address": ""}}, "jobs": {n: {"on": [me]} for n in local(root)["jobs"]}}
        made = _check_outgoing(root, ours=_first_version(root, me, parents, data))
        sent = set(_ok(_git(root, "ls-tree", "-r", "--name-only", "-z", made), "git ls-tree").split("\0"))
        needed = [RECORD, *(n for n in json.loads((root / RECORD).read_text(encoding="utf-8")) if guarded(n))] if (root / RECORD).is_file() else []
        if left := sorted(n for n in needed if n != PRIVATE and n not in sent and (root / n).is_file()):      # another computer would run without its safety hooks
            raise ValueError(f"your .gitignore leaves out {len(left)} files every computer needs, such as {', '.join(left[:3])}. Nothing was shared. Take the line that covers them out of .gitignore, then start again")
        with _edit_local(root) as d:
            runs = {n: r for n, r in d["runs"].items() if r.get("slot") and n in d["jobs"]}      # done here already, so nobody does them again
            d["starting"]["claims"] = {n: _small(root, {"slot": r["slot"], "by": me, "at": r.get("at", 0), "before": "", **({"ran": r["ran"]} if r.get("ran") else {})}) for n, r in runs.items()}
            d["starting"]["commit"] = made      # from here on it may have arrived
    except BaseException as exc:
        _undo(root)
        if isinstance(exc, ValueError):
            raise ValueError(str(exc).replace("then sync again", "then run network start again") + _as_before(root)) from None
        raise
    why = _send(root, first=True)
    if why:
        _undo(root)
        raise ValueError(f"git push: {why}" + _as_before(root))
    if why is None:
        raise ValueError(_unclear(root))
    _finish(root)


# Words git uses when it never reached the repository. Any other failure may still arrive.
NO = re.compile(r"Permission denied|Authentication failed|could not read Username|terminal prompts disabled|does not appear to be a git repository|[Rr]epository not found|[Aa]ccess denied|returned error: 40[134]")


def _send(root: Path, first: bool = False) -> str | None:
    """Send the first version, with the runs done here so far. "" when it is there, the reason when the server refused it, None
    when nobody can say. Sending the same version twice changes nothing, so an unclear start is settled by sending it again."""
    j, force = local(root)["starting"], "+" if first else ""
    claims = [f"{force}{sha}:refs/harness/jobs/{n}" for n, sha in j.get("claims", {}).items()]
    pushed = _git(root, "push", "--quiet", "--atomic", j["url"], *claims, f"{j['commit']}:{j['branch']}", timeout=900)      # all or nothing: the folder without its records could run a job twice
    if pushed.returncode and "atomic" in pushed.stderr and "not support" in pushed.stderr:
        pushed = _git(root, "push", "--quiet", j["url"], *claims, timeout=900) if claims else None      # the records first, so the folder is never there without them
        if not pushed or not pushed.returncode:
            pushed = _git(root, "push", "--quiet", j["url"], f"{j['commit']}:{j['branch']}", timeout=900)
    if pushed.returncode and re.search(r"refs/harness/\S+ \((?!atomic)", pushed.stderr) and not _arrived(root):
        return "it does not take the small records that say who runs a job. Allow this computer to write to refs/harness/* there"
    if not pushed.returncode or _arrived(root):
        return ""
    said = [l for l in pushed.stderr.splitlines() if not l.startswith("remote:")]
    refused = [l for l in said if re.search(r"\[(remote )?rejected\].* -> " + re.escape(j["branch"].removeprefix("refs/heads/")) + r"( |$)", l) and "lock" not in l]
    # A second try that cannot sign in says nothing about the first one, which may still arrive.
    if pushed.returncode != 124 and (refused or first and NO.search("\n".join(said))):
        return "\n".join(l for l in pushed.stderr.strip().splitlines() if "refs/harness/" not in l and "failed to push some refs" not in l)[-600:]
    return None


def _as_before(root: Path) -> str:
    return "" if local(root).get("computer") else "\nThis folder is still on one computer, and its jobs run as before."


def _welcome(root: Path) -> list[str]:
    return ["To add another computer, give it its own access to the repository, then on that computer:",
            "  git clone https://github.com/vp58/founder-harness.git && cd founder-harness",
            f"  python3 -m founder_harness join {_git(root, 'remote', 'get-url', 'origin').stdout.strip()} ~/{root.name} --name server-1"]


def _auto_sync(root: Path) -> str:
    late = ""
    if local(root).get("auto"):
        late = " It syncs every 5 minutes."
        try:
            turn_on(root, SYNC, [], SYNC_EVERY, args=["network", "sync"])
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            late = f" It does not sync by itself yet, because this computer did not take the schedule ({exc}). Try again with: .harness/bin/harness network sync"
    report(root)
    return late


def _earlier(root: Path, url: str, there: str) -> str:
    """The version an earlier start of this very computer left in the repository, or "" when there is none."""
    ref = f"refs/heads/{_branch(root)}"
    if not (root / ".git").is_dir() or not re.search(rf"\t{re.escape(ref)}$", there, re.M) or _git(root, "fetch", "--quiet", url, ref, timeout=600).returncode:
        return ""
    sha = _git(root, "rev-parse", "FETCH_HEAD").stdout.strip()
    try:
        ids = [c.get("id") for c in json.loads(_git(root, "show", f"{sha}:{ROSTER}").stdout)["computers"].values()]
    except (ValueError, KeyError, AttributeError):
        return ""
    if my_id(root) not in ids:
        return ""
    if len(ids) > 1:
        raise ValueError("an earlier start did arrive, and another computer has joined since. Bring this one in with join, into a new folder")
    return sha


def _no_files(root: Path) -> str:
    """The version git compares with when nothing was saved yet."""
    return _ok(_git(root, "hash-object", "-t", "tree", "-w", "--stdin", data=b""), "git")


def _first_version(root: Path, me: str, parents: list[str], data: dict) -> str:
    """The folder as it is now, with the list of computers in it, saved as a version no branch points at yet."""
    index = _own_dir(root) / "start.index"
    index.unlink(missing_ok=True)
    env, base = {"GIT_INDEX_FILE": str(index)}, parents[0] if parents else _no_files(root)
    _ok(_git(root, "read-tree", base, env=env), "git read-tree")
    heavy = _too_heavy(root, env)
    _no_keys(root, [n for n in _new_files(root, env) if n not in heavy])
    _add(root, heavy, env)
    _git(root, "rm", "--cached", "--quiet", "--ignore-unmatch", "--", PRIVATE, env=env)      # a folder that was in git before may have it
    doc, texts = root / DOC, {ROSTER: _roster_text(data)}
    if doc.is_file() and not linked(root, doc):
        texts[DOC] = _with_table(doc.read_text(encoding="utf-8"), data)
    for rel, text in texts.items():
        blob = _ok(_git(root, "hash-object", "-w", "--stdin", "--path", rel, data=text.encode()), "git hash-object")
        _ok(_git(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env), "git update-index")
    _no_keys(root, _git(root, "diff-index", "--cached", "--name-only", "-z", "--diff-filter=AMT", base, env=env).stdout.split("\0"))
    return _save_list(root, env, parents, me)


def _save_list(root: Path, env: dict, parents: list[str], me: str) -> str:
    tree = _ok(_git(root, "write-tree", env=env, timeout=600), "git write-tree")
    return _ok(_git(root, "commit-tree", tree, *(x for p in parents for x in ("-p", p)), "-m", f"Sync from {me}"), "git commit-tree")


def _on_disk(path: Path, sha: str) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    data = path.read_bytes()
    return hashlib.new("sha1" if len(sha) == 40 else "sha256", b"blob %d\0" % len(data) + data).hexdigest() == sha


def _overlay(root: Path, env: dict, *what: str) -> None:
    """Put what differs (between two versions, or between one and your own staging) on top of the list in env. A file you staged
    exactly as it is on disk is in the shared version already, with the paths swapped."""
    raw = subprocess.run(["git", *what], cwd=root, capture_output=True, timeout=300, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if raw.returncode:
        raise ValueError(f"git {what[0]}: {raw.stderr.decode(errors='replace').strip()[-300:]}")
    parts = raw.stdout.split(b"\0")
    lines = b"".join(b"%s %s\t%s\0" % (meta.split()[1], meta.split()[3], name) for meta, name in zip(parts[::2], parts[1::2])
                     if what[0] != "diff-index" or not _on_disk(root / os.fsdecode(name), meta.split()[3].decode()))
    if lines:
        _ok(_git(root, "update-index", "--add", "--replace", "-z", "--index-info", data=lines, env=env), "git update-index")


def _arrived(root: Path) -> bool | None:
    """Does the shared repository have the version this start sent? None when it cannot be asked."""
    j = local(root)["starting"]
    if not j.get("commit"):
        return False
    got = _git(root, "ls-remote", j["url"], j["branch"], timeout=60)
    if got.returncode:
        return None
    sha = got.stdout.split()[0] if got.stdout.strip() else ""
    if sha in ("", j["commit"]):
        return bool(sha)
    if _git(root, "fetch", "--quiet", j["url"], j["branch"], timeout=300).returncode:
        return None
    return {0: True, 1: False}.get(_git(root, "merge-base", "--is-ancestor", j["commit"], sha).returncode)


def _finish(root: Path) -> None:
    """It arrived. Move the branch on and put the list of computers in place. What you staged stays staged, and a version
    you saved meanwhile is joined in. Doing it twice changes nothing, so a start that was killed here can be finished."""
    j, lock, index = local(root)["starting"], root / ".git/index.lock", root / ".git/index"
    ref, made, own = j["branch"], j["commit"], _own_dir(root) / "start.index"
    env = {"GIT_INDEX_FILE": str(own)}
    for _ in range(100):      # git's own lock: nobody can stage or save a version until the branch and the list match again
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            break
        except FileExistsError:
            threading.Event().wait(0.1)
    else:
        raise ValueError("the folder reached the shared repository, but another git command is busy in this folder, or was cut off and left .git/index.lock behind. When none is running, delete that file and run: .harness/bin/harness network sync")
    try:
        tip, new = _git(root, "rev-parse", "--verify", "--quiet", ref).stdout.strip(), made
        if tip and tip != j["was"]:
            if _git(root, "merge-base", "--is-ancestor", made, tip).returncode == 0:
                new = tip
            else:
                _ok(_git(root, "read-tree", made, env=env), "git read-tree")
                _overlay(root, env, "diff-tree", "-r", "-z", "--raw", "--no-renames", j["was"] or _no_files(root), tip)
                new = _save_list(root, env, [tip, made], my_name(root))
        here = _git(root, "symbolic-ref", "--quiet", "HEAD").stdout.strip() == ref
        if here:
            if new != made or not own.is_file():
                _ok(_git(root, "read-tree", new, env=env), "git read-tree")
            if index.is_file():
                _overlay(root, env, "diff-index", "--cached", "-z", "--raw", "--no-renames", tip or _no_files(root))
            shutil.copy2(own, lock)
        if new != tip:
            _ok(_git(root, "update-ref", ref, new, tip), "git update-ref")
        if here:
            os.replace(lock, index)
    finally:
        lock.unlink(missing_ok=True)
        own.unlink(missing_ok=True)
    _save_roster(root, json.loads(_ok(_git(root, "show", f"{made}:{ROSTER}"), "git show")))
    with _edit_local(root) as d:
        d.pop("starting", None)
        d.pop("left", None)


def _undo(root: Path) -> None:
    """It did not arrive. Your files, branch and staging were never touched, so only git's settings and this computer's own notes go back."""
    j = local(root)["starting"]
    for key, (old, ours) in j["config"].items():
        if _get_all(root, key) == [ours] and old != [ours]:
            _git(root, "config", "--local", "--unset-all", key)
            for val in old:
                _git(root, "config", "--local", "--add", key, val)
    for name, (old, ours) in j["meta"].items():
        path = root / ".git/info" / name
        now = path.read_bytes() if path.is_file() else None
        if now is None or linked(root, path):
            continue
        back = (None if old is None else base64.b64decode(old)) if now == base64.b64decode(ours) else _with_block(now, None)      # you changed it meanwhile: only our lines go
        if back is None:
            path.unlink()
        elif back != now:
            put(root, path, back)
    if j["remote"] and _git(root, "remote", "get-url", "origin").stdout.strip() == j["url"]:
        _git(root, "remote", "remove", "origin")
    (_own_dir(root) / "start.index").unlink(missing_ok=True)
    with _edit_local(root) as d:
        for k in ("computer", "guard", "auto", "starting"):
            d.pop(k, None)
        d.update(j["before"])


def _unclear(root: Path) -> str:
    return ("It is not clear yet whether this folder reached the shared repository, so no job runs on this computer: another computer could be running it too. "
            "When you are online, this settles it: .harness/bin/harness network sync\n"
            f"If that repository is gone, or this stays your only computer, this turns sharing off and the jobs run again: .harness/bin/harness network remove {my_name(root)}")


BUSY = "Sharing this folder is under way right now. Its jobs wait until that is done."


def settle(root: Path) -> tuple[list[str], bool]:
    """Find out how a start that was cut off ended, and finish it or take it back. False while that cannot be known."""
    with _alone_here(root) as free:
        return _settle(root) if free else ([BUSY], False)


def _settle(root: Path) -> tuple[list[str], bool]:
    if not (j := local(root).get("starting")):
        return [], True
    why = "it was cut off before anything was sent" if not j.get("commit") else "" if _arrived(root) else _send(root)
    if why is None:
        return [_unclear(root)], False
    if not why:
        _finish(root)
        _all_clear(root)
        return [f"This folder did reach the shared repository, so it is a network now, and this computer is {my_name(root)}." + _auto_sync(root)], True
    _undo(root)
    _all_clear(root)
    return [f"This folder did not reach the shared repository: {why}." + (_as_before(root) or " Run network start again.")], True


def _stay_alone(root: Path) -> list[str]:
    """The owner's way out when nobody can say whether the start arrived."""
    with _alone_here(root) as free:
        if not free:
            raise ValueError("a start is running in this folder. Try again in a moment")
        if local(root).get("starting") and not _arrived(root):
            _undo(root)
            _all_clear(root)
            return ["Sharing is off. This folder is on one computer, and its jobs run as before.",
                    "If that repository answers again later, do not join another computer to it before you run network start here again."]
        return _settle(root)[0]


def _take_back(root: Path, listed: list[str]) -> None:
    """A join that failed half way: what it wrote goes. A file you saved there meanwhile stays, also under a name the network uses."""
    _git(root, "reset", "--quiet")
    differs = _git(root, "diff", "--name-only", "--no-renames", "-z", timeout=600)
    yours = set(listed) if differs.returncode else set(differs.stdout.split("\0"))
    for n in listed:
        if n and n not in yours and (not linked(root, root / n) or (root / n).is_symlink() and not linked(root, (root / n).parent)):
            with contextlib.suppress(OSError):
                (root / n).unlink()
    for own in (".git", OWN):
        shutil.rmtree(root / own, ignore_errors=True)
    for at, _, _ in os.walk(root, topdown=False):
        with contextlib.suppress(OSError):      # not empty: yours
            os.rmdir(at)


def join(url: str, target: Path, python: str, name: str | None = None, labels: list[str] | None = None, address: str = "", read_only: bool = False,
         guard: bool = True, auto: bool = True, check=None) -> Path:
    """Bring this computer into an existing network. It gets the whole folder and no jobs until you allow them here."""
    root, me = target.expanduser().resolve(), _check_name(name or hostname())
    _check_address(address)
    _check_url(url)
    if _public(url):
        raise ValueError("anyone can read that repository, and what you write here would go into it. Make it private first, then join")
    if any(c in str(root) for c in " \"'\\$`\n"):
        raise ValueError(f"the scripts need a folder path without spaces or quotes (got {root})")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError(f"{root} is not empty. Choose a new folder")
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise ValueError("choose a folder outside the Founder Harness clone")
    place = root
    place.parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=place.parent, prefix=f".{place.name}.joining-"))      # beside it, so a copy that fails has nothing of yours in it
    listed, moved, done = [], False, False
    try:
        _ok(_git(root, "clone", "--quiet", "--no-checkout", url, ".", timeout=1800), "this computer cannot copy the shared repository")
        if _git(root, "cat-file", "-e", f"HEAD:{ROSTER}").returncode:      # a repository on your own server may point at a branch nobody uses
            heads = _git(root, "for-each-ref", "--format=%(refname:lstrip=3)", "refs/remotes/origin").stdout.split()
            held = [h for h in heads if h != "HEAD" and not _git(root, "cat-file", "-e", f"refs/remotes/origin/{h}:{ROSTER}").returncode]
            if len(held) == 1:
                _git(root, "symbolic-ref", "HEAD", f"refs/heads/{held[0]}")
                _ok(_git(root, "branch", "--force", "--track", held[0], f"origin/{held[0]}") if _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode else _git(root, "reset", "--quiet", "--soft", f"origin/{held[0]}"), "git branch")
        listed = _git(root, "ls-tree", "-rz", "--name-only", "HEAD").stdout.split("\0")
        if ROSTER not in listed:
            raise ValueError("that repository does not hold a Founder Harness network. On the first computer run: .harness/bin/harness network start")
        if planted := _planted(listed):
            raise ValueError(f"that repository holds {', '.join(planted)}, which must stay on each computer. Nothing was installed")
        if twins := _same_on_a_mac(listed):
            raise ValueError(f"that repository holds {' and '.join(sorted(twins)[0])}, which a Mac cannot hold side by side. Nothing was installed. Rename one of them on a computer in the network, sync there, then join again")
        known = json.loads(_git(root, "show", f"HEAD:{ROSTER}").stdout)["computers"]
        if read_only and not known.get(me, {}).get("read_only"):
            raise ValueError(f"a read-only computer cannot add itself. On a computer in the network run: .harness/bin/harness network add {me} --read-only, then sync")
        if me in known and not read_only:
            raise ValueError(f"a computer called {me} is already in this network. Pick another --name, or remove the old one first")
        os.umask(mask := os.umask(0o077))
        root.chmod(place.stat().st_mode & 0o7777 if place.is_dir() else 0o777 & ~mask)
        try:
            os.rename(root, place)      # the system only does this when the folder is not there or still empty
        except OSError as exc:
            raise ValueError(f"{place} is not empty any more, or cannot be written ({exc.strerror}). Nothing in it was touched. Choose a new folder") from None
        root, moved = place, True
        prepare(root, python)
        _configure(root)
        _ok(_git(root, "checkout", "--quiet", "HEAD", "--", ".", timeout=1800), "git checkout")
        done = True
    finally:
        if not done and not moved:
            shutil.rmtree(root, ignore_errors=True)
        elif not done:
            _take_back(root, listed)
    with _edit_local(root) as d:
        if read_only and known[me].get("id"):      # it cannot write its own, so it takes the one it was given. Its removal is marked with it
            d["id"] = known[me]["id"]
        d.update(computer=me, read_only=read_only, guard=guard, auto=auto, jobs={}, runs={}, addresses={n: c["address"] for n, c in {**({} if guard else known), me: {"address": address}}.items() if c.get("address")})
    if guard and check:      # closed first, open after the look: when the look itself fails, nothing here runs and nothing syncs
        put(_own_dir(root), _own_dir(root) / "joined", NOT_COMPARED + "\n")
        check(root)
    if not read_only:
        net = roster(root)
        net["computers"][me] = {"id": my_id(root), "os": system_name(), "labels": labels or [], "address": address}
        _save_roster(root, net)
    return root      # its schedule starts with the first sync, so a computer that takes no schedule yet has still joined


@_list_alone
def add(root: Path, name: str, labels: list[str] | None, address: str) -> list[str]:
    """List a computer that may read the folder and never change it. Every other computer adds itself when it joins."""
    may_change(root)
    net = roster(root)
    if not net or name in net["computers"]:
        raise ValueError("share this folder first: .harness/bin/harness network start" if not net else f"{name} is already in this network")
    net["computers"][_check_name(name)] = {"id": secrets.token_hex(8), "os": "", "labels": labels or [], "address": _check_address(address), "read_only": True}
    _save_roster(root, net)
    _agree_addresses(root, {name: address} if address else {})
    return [f"{name} is on the list, read-only. Give it a read-only key to the repository, sync here, then on {name}:",
            f"  python3 -m founder_harness join {_git(root, 'remote', 'get-url', 'origin').stdout.strip()} ~/{root.name} --name {name} --read-only"]


@_list_alone
def change(root: Path, name: str, labels: list[str] | None, address: str | None) -> None:
    may_change(root)
    net = roster(root)
    c = net["computers"][_need(name, net)]
    if labels is not None:
        c["labels"] = [_check_name(l) for l in labels if l]
    if address is not None:
        c["address"] = _check_address(address)
        _agree_addresses(root, {name: address} if address else {})
    _save_roster(root, net)


def _alone_again(root: Path) -> list[str]:
    """The last computer leaves the network: the folder is on one computer again and its jobs keep running. The list goes from the
    shared repository first, so no computer can still take a run from it."""
    me, online = my_name(root), shared(root)
    if online:
        if not (here := _fetch(root)):
            raise ValueError(f"could not reach the shared repository, so nobody can tell whether another computer joined. Try again when you are online. If that repository is gone for good: git -C {root} remote remove origin, then run this again")
        if me in roster(root)["computers"] and not _git(root, "cat-file", "-e", f"{here}:{ROSTER}").returncode:      # not there: an earlier try got this far
            sync(root, _zone_here(root))
        if (_own_dir(root) / "held").is_file():
            raise ValueError("changes from another computer still wait for your yes. Look at them first: .harness/bin/harness network review, then network accept")
        with _alone_here(root) as free:
            if not free:
                raise ValueError("a sync is running in this folder. Try again in a moment")
            if not (theirs := _fetch(root)):
                raise ValueError(f"could not reach the shared repository, so nobody can tell whether another computer joined. Try again when you are online. If that repository is gone for good: git -C {root} remote remove origin, then run this again")
            listed = _git(root, "show", f"{theirs}:{ROSTER}")
            if not listed.returncode:
                if others := sorted(set(json.loads(listed.stdout).get("computers") or {}) - {me}):
                    raise ValueError(f"{', '.join(others)} joined this network, so it is not alone. Run network sync, and remove the others first")
                index = _own_dir(root) / "list.index"
                index.unlink(missing_ok=True)
                env = {"GIT_INDEX_FILE": str(index)}
                _ok(_git(root, "read-tree", theirs, env=env), "git")
                _ok(_git(root, "rm", "--cached", "--quiet", "--", ROSTER, env=env), "git")
                made = _ok(_git(root, "commit-tree", _ok(_git(root, "write-tree", env=env), "git"), "-p", theirs, "-m", f"{me} is on its own again"), "git")
                index.unlink(missing_ok=True)
                _ok(_git(root, "push", "--quiet", "--no-verify", "origin", f"{made}:refs/heads/{_branch(root)}", timeout=600), "the shared repository did not take the change, so nothing changed here. Run this again")
                theirs = made
    kept, ran = {n: j for n, j in roster(root)["jobs"].items() if me in j["on"]}, {}
    for n in kept if online else ():      # a run a backup did is done, also for a computer that is alone from now on
        if (seen := _read_ref(root, f"refs/harness/jobs/{n}")) is None:
            raise ValueError("the shared repository stopped answering, so nobody can tell which runs are done. Run this again when you are online")
        ran[n] = _not_started(seen[1]) if seen[1].get("pending") else seen[1]
    unsure = {}
    for n in kept if not online else ():      # the records are gone with the repository, so the newest time may have run elsewhere: it is left to the owner
        with contextlib.suppress(ValueError):
            job = _timed_job(root, n)
            due = None if job.get("always_on") else _due(job, _zone_here(root), time.time())
            if due and due[0] > local(root)["runs"].get(n, {}).get("slot", ""):
                unsure[n] = due[0]
    url = _git(root, "remote", "get-url", "origin").stdout.strip() if online else ""
    (root / ROSTER).unlink(missing_ok=True)
    with _edit_local(root) as d:
        for n, last in ran.items():
            mine = d["runs"].setdefault(n, {})
            if last.get("lease"):
                continue
            if last.get("slot", "") > mine.get("slot", ""):
                mine["slot"] = last["slot"]
            if last.get("ran") and last["ran"][0] >= (mine.get("ran") or [""])[0]:      # which run of the day it was, also when this computer noted that time as taken
                mine["ran"] = last["ran"]
        for n, slot in unsure.items():
            d["runs"].setdefault(n, {})["slot"] = slot
        if url:
            d["left"] = url      # where it was shared, so sharing can start there again
        d["jobs"] = {n: {"commands": bool(y.get("commands"))} for n, y in d["jobs"].items() if n in kept}
        for k in ("computer", "guard", "auto", "trouble", "told", "away", "read_only"):
            d.pop(k, None)
    if online and not _git(root, "merge-base", "--is-ancestor", "HEAD", theirs).returncode:
        _git(root, "merge", "--ff-only", "--quiet", theirs)
    if online:      # with the address gone, a plain git push has nowhere to go
        _ok(_git(root, "remote", "remove", "origin"), "the list is gone, but git still knows the shared repository. Take it out with git remote remove origin")
    doc = root / DOC
    if doc.is_file() and not linked(root, doc):
        put(root, doc, re.sub(r"(<!-- computers -->\n).*?(<!-- /computers -->)", r"\1One computer, this one.\n\2", doc.read_text(encoding="utf-8"), flags=re.S))
    turn_off(root, SYNC)
    apply(root, _zone_here(root))
    on = sorted(local(root)["jobs"])
    return ["This folder is on one computer again. Nothing is shared any more" + (f", and these jobs keep running here: {', '.join(on)}." if on else ". No job is on."),
            *(f"Nobody can tell whether another computer ran {n} at {_times([slot])}, so it does not run for that time again. If it did not run: .harness/bin/harness schedules --run-now {n}" for n, slot in unsure.items()),
            *([f"The private repository still holds the last shared version, and this folder no longer has its address. To share again later: .harness/bin/harness network start {url}"] if online else [])]


def _zone_here(root: Path) -> str:
    from founder_harness import starter
    return starter._zone_of(root)


@_list_alone
def remove(root: Path, name: str) -> list[str]:
    if local(root).get("starting") and name == my_name(root):
        return _stay_alone(root)
    may_change(root)
    net, out = roster(root), []
    if net and name == my_name(root) and set(net["computers"]) <= {name}:
        return _alone_again(root)
    listed = net["computers"][_need(name, net)]
    if name != my_name(root) and shared(root):      # the name may belong to a replacement by now, and this list may be a week old
        if (newest := _shared_roster(root)) is None:
            raise ValueError(f"could not reach the shared repository, so nobody can tell whether {name} is still the same computer. Nothing was removed. Try again when you are online")
        there = newest.get("computers", {}).get(name)
        if there and there.get("id") != listed.get("id"):
            raise ValueError(f"another computer has the name {name} since this one last synced, so nothing was removed. Run .harness/bin/harness network sync, look at network status, and remove it then if you still want to")
    del net["computers"][name]
    for job in list(net["jobs"]):
        on = [c for c in net["jobs"][job]["on"] if c != name]
        if not on:
            del net["jobs"][job]
            out.append(f"{job} ran only there, so it is off now")
        else:
            net["jobs"][job] = _keep(net["jobs"][job], on)
    _save_roster(root, net)
    _git(root, "push", "--quiet", "--no-verify", "origin", f":refs/harness/computers/{name}")
    if name != my_name(root) and shared(root) and not (listed.get("id") and _write_ref(root, f"refs/harness/gone/{listed['id']}", {"at": time.time()}, None)):
        out.append(f"{name} could not be marked as gone, so its folder may still download new versions by itself until you take away its access")
    return [f"{name} is out of the network. Sync now, and from then on it cannot take a run, even if it is switched off today and comes back later.", *out,
            "Now take away its access: remove its key from the git repository, and the keys and sign-ins you stored on it. Until you do, a person at that computer can still download what you share."]


def _ago(seconds: float) -> str:
    m = int(seconds // 60)
    return "just now" if m < 2 else f"{m} minutes ago" if m < 120 else f"{m // 60} hours ago" if m < 2880 else f"{m // 1440} days ago"


def status(root: Path) -> tuple[list[str], int]:
    """Every computer, what it runs, how the last run went, and what needs you. It only looks: nothing is sent, started or written."""
    if local(root).get("starting"):
        return [_unclear(root)], 1
    net, me, mine = roster(root), my_name(root), local(root)
    for n, r in mine["runs"].items():
        if r.get("running") and not _is_going(root, n):
            r.update(ok=False, note=_cut_words(root, n), running=None)
    if not net:
        runs, bad = [], False
        for n in sorted(mine["jobs"]):
            r = mine["runs"].get(n, {})
            when = f"last run {_ago(time.time() - r['at'])}" if r.get("at") else ""
            failed = r.get("ok") is False and not r.get("running")
            if when and not failed and not r.get("running"):
                when += " (Discord delivery verified)" if r.get("delivery_id") else " (delivery unverified)"
            bad = bad or failed
            runs.append(f"  {n}: " + (f"started {_ago(time.time() - r['at'])}, not done yet" if r.get("running") else ", ".join(filter(None, [when, "failed: " + r.get("note", "") if failed else ""])) or "not run yet"))
        return ["One computer, this one. Nothing to manage.", *(["Jobs:"] + runs if runs else []), "",
                "To add a second computer or a server, make an empty private git repository, then:", "  .harness/bin/harness network start <its address> --name studio"], int(bad)
    news, reach = {}, True
    listing = _git(root, "ls-remote", "origin", "refs/harness/computers/*", timeout=60)
    if listing.returncode:
        reach = False
    for name in net["computers"]:
        got = _read_ref(root, f"refs/harness/computers/{name}") if reach else None
        news[name] = got[1] if got else {}
    out, fix, now = [f"{len(net['computers'])} computers" + ("" if reach else " (the shared repository cannot be reached from here, so this is only the list)")], [], time.time()
    for name, c in net["computers"].items():
        n = news[name]
        if name == me and n:      # what is on here is known here, before the next sync tells the others
            n = {**n, "jobs": {j: mine["runs"].get(j, {}) for j in mine["jobs"]}}
        if c.get("read_only"):
            out.append(f"\n  {name}: read-only, so it cannot send news. Runs: {', '.join(j for j, v in sorted(net['jobs'].items()) if name in v['on']) or 'nothing'}")
            continue
        seen = f"last heard from {_ago(now - n['seen'])}" if n else "no news yet" if reach else ""
        out.append(f"\n  {name}{' (this one)' if name == me else ''}: {', '.join(filter(None, [c.get('os', ''), *(c.get('labels') or []), seen]))}")
        if n and now - n["seen"] > 6 * SYNC_EVERY:
            fix.append(f"{name} has been quiet since {_ago(now - n['seen'])}. It may be asleep, off or cut off from the repository")
        if trouble := mine.get("trouble") if name == me else n.get("trouble"):
            fix.append(f"{name} {'could not set its schedules, so a job may not run at its time' if trouble.get('jobs') else 'stopped sharing'} {_ago(now - trouble['since'])}: {trouble['text']}")
        if name == me and (new := new_addresses(root)):
            fix.append(f"the address of {', '.join(sorted(new))} waits for your yes here: .harness/bin/harness network review")
        if n.get("waiting"):
            fix.append(f"{name} holds changes for your yes. On {name} run: .harness/bin/harness network review")
        if n and n.get("release") != release():
            fix.append(f"{name} and {me} run different versions of Founder Harness. In the clone on each: git pull")
        if not n and any(name in j["on"] for j in net["jobs"].values()):
            fix.append(f"{name} has jobs but never sent any news, so nobody knows whether they run. On {name} run: .harness/bin/harness network sync")
        for job, j in sorted(net["jobs"].items()):
            if name in j["on"]:
                r = n.get("jobs", {}).get(job)
                last = "waits for your yes there" if n and r is None else "" if not r else "failed: " + r.get("note", "") if r.get("ok") is False else f"started {_ago(now - r['at'])}, not done yet" if r.get("running") else f"ran {_ago(now - r['at'])}" + (" (Discord delivery verified)" if r.get("delivery_id") else " (delivery unverified)") if r.get("at") else "not run yet"
                out.append(f"    {job}{' (backup)' if j['on'].index(name) else ''}{': ' + last if last else ''}")
                if last.startswith(("waits", "failed")):
                    fix.append(f"{job} on {name} {last}")
    for job, j in sorted(net["jobs"].items()):
        if not set(j["on"]) & set(net["computers"]):
            fix.append(f"{job} is on {', '.join(j['on'])}, which is not in this network. Choose again: .harness/bin/harness schedules --enable {job} --on <computer>")
    idle = [p.stem for p in (root / JOBS).glob("*.yaml") if p.stem not in net["jobs"]]
    out.append(f"\n{len(net['jobs'])} jobs on, {len(idle)} off.")
    out += ["\nNeeds you:", *("  " + f for f in fix)] if fix else ["Nothing needs you."] if reach else []
    return out, 0 if reach else 1
