"""Install the whole system: ACE folders, agent files, rules, skills, scripts, hooks and schedules.

`init` only ever adds files. A file that already exists is kept, never overwritten. `update` refreshes
files you never changed and leaves every file you did change alone.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from founder_harness import models, network
from founder_harness.network import linked, put

REPO_ROOT = Path(__file__).resolve().parent.parent
RECORD = "x_System/Assistant/state/founder-harness-install.json"
PENDING = "x_System/Assistant/state/merge-pending"
AGENT_FILES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".claude/settings.json", ".codex/hooks.json", ".mcp.json")
# Jobs that fit any company. The rest are worked examples from the business this was built for.
START_WITH = ("morning-pulse", "call-prep", "daily-nudge", "task-helper", "nightly-helper", "evening-recap", "executive-coach-daily", "executive-coach-weekly", "accountability-coach-weekly", "weekly-review", "call-prep-qa")
RULES = "x_System/Assistant/bootstrap/rules.yaml"
VENV = ".venv/bin/python3"
VENV_MARK = ".made-by-founder-harness"
PACKAGES = REPO_ROOT / "requirements.txt"
LOCAL = ".claude/settings.local.json"
FILLS = "x_System/Assistant/state/founder-harness-fill.json"
PACKS = REPO_ROOT / "packs.json"
OWNER = "x_System/Assistant/owner.yaml"
# Your settings, asked once at first install and kept in owner.yaml. (key, question, example)
OWNER_QUESTIONS = (
    ("name", "Your first name, as you sign emails", "Maya"),
    ("company", "Your company", "Acme Freight"),
    ("product", "Your main product or service", "same-day delivery"),
    ("work_email", "Your work email", "maya@acme.example"),
    ("time_zone", "Your time zone", "Europe/Berlin"),
    ("time_label", "A fixed label for times, or blank to use your time zone's own (CET in winter, CEST in summer)", "blank"),
    ("sign_off", "How you close an email (several allowed, split with |)", "Thanks,|Best,"),
    ("signature_title", "Your title line under your name, or blank", "CEO, Acme Freight"),
)
OWNER_ORDER = ("name", "sign_off", "signature_title", "time_zone", "time_label", "work_hours", "work_email", "personal_email",
               "company", "product", "domain", "approval", "approver_id", "discord_server", "slack_user_id", "assistant", "ai", "ai_model", "packs")
OWNER_NOTES = {"ai": "which AI runs this folder and its jobs. Change it with: harness model", "ai_model": "blank means the model that app picks itself",
               "approval": "where messages to you go: chat, or discord with the discord-bridge pack", "approver_id": "your own Discord user id",
               "discord_server": "the id of your own Discord server; messages to you go nowhere else",
               "slack_user_id": "your own Slack member id, so your own messages are not taken for a reply"}
# Owner settings that replace a stand-in everywhere in the files.
# Not the product: the author's skills use it in sentences that only make sense for their product. Set it with `harness fill product` if you want that.
OWNER_FILLS = {"work_email": "work-email", "personal_email": "personal-email", "domain": "domain",      # not company or product: the skills say things about them that are only true of the example
               "approver_id": "discord-id"}
ATTACHMENTS = ("To have them on every computer, link a folder from Dropbox, iCloud Drive, OneDrive or Google Drive inside it, on each computer: "
               "ln -s <your synced folder> x_System/Attachments/Synced")
SIGNATURE_STAND_INS = ("CEO | YourProduct & YourCompany", "CEO | YourCompany", "CEO | YourProduct")
# What the package calls you until you say otherwise: what to ask, and the stand-in used in every file.
STAND_INS = {
    "work-email": "you@company.example", "personal-email": "you@personal.example", "domain": "company.example",
    "company": "YourCompany", "product": "YourProduct", "discord-id": "000000000000000000",
}


def _owner_read(path: Path) -> dict:
    """owner.yaml as a dict. Flat on purpose, so any script can read it without a YAML library."""
    return _owner_read_text(path.read_text(encoding="utf-8")) if path.is_file() else {"packs": []}


def _owner_read_text(text: str) -> dict:
    out: dict = {"packs": []}
    last = ""
    for line in text.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if not m:
            item = re.match(r"^\s*-\s+([^#]+)", line)      # a list written one item per line
            if item and last == "packs":
                out["packs"] = [*(out["packs"] if isinstance(out["packs"], list) else []), item.group(1).strip().strip("'\"")]
            continue
        last = m.group(1)
        raw = m.group(2).strip()
        if raw.startswith('"'):
            try:
                out[m.group(1)] = json.JSONDecoder().raw_decode(raw)[0]
                continue
            except ValueError:
                pass
        raw = raw.split(" #", 1)[0].strip()
        if raw.startswith("[") and raw.endswith("]"):
            out[m.group(1)] = [x.strip().strip("'\"") for x in raw[1:-1].split(",") if x.strip()]
        else:
            out[m.group(1)] = raw[1:-1] if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"" else raw
    return out


def _owner_text(owner: dict, was: str = "") -> str:
    """owner.yaml with these settings. Lines of your own in it, and the notes behind a setting, stay."""
    if was.strip():
        now, out, key, seen = _owner_read_text(was), [], "", set()
        for line in was.splitlines():
            if m := re.match(r"([a-z_]+):", line):
                key = m[1]
                seen.add(key)
                if key in OWNER_ORDER and owner.get(key, now.get(key)) != now.get(key):
                    note = re.search(r"\s+#.*$", re.sub(r'"(?:[^"\\]|\\.)*"', "", line))
                    out.append(_owner_line(owner, key).split("      # ")[0] + (note[0] if note else ""))
                    continue
            elif key == "packs" and re.match(r"\s*- ", line) and owner.get(key, now.get(key)) != now.get(key):
                continue      # the old list, one item per line
            elif not re.match(r"\s*- ", line):
                key = ""
            out.append(line)
        return "\n".join([*out, *(_owner_line(owner, k) for k in OWNER_ORDER if k not in seen)]) + "\n"
    lines = ["# Your settings. Every rule and script that needs a personal choice reads it from here.",
             "# Change them by asking your agent, or with: .harness/bin/harness owner key=value",
             "# Empty means \"not set\": scripts then skip the check that needs it instead of guessing."]
    return "\n".join([*lines, *(_owner_line(owner, key) for key in OWNER_ORDER)]) + "\n"


def _owner_line(owner: dict, key: str) -> str:
    val = owner.get(key, [] if key == "packs" else "")
    if key == "packs":
        return "packs: [" + ", ".join(val if isinstance(val, list) else []) + "]"
    return f"{key}: " + json.dumps(str(val or ""), ensure_ascii=False) + (f"      # {OWNER_NOTES[key]}" if key in OWNER_NOTES else "")


def _packs(repo_root: Path = REPO_ROOT) -> dict | None:
    path = repo_root / "packs.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _selected(spec: dict | None, on: list[str]) -> set[str] | None:
    """The files to install: the core, plus each pack turned on. None means everything (an older release)."""
    if not spec:
        return None
    unknown = [p for p in on if p not in spec["packs"]]
    if unknown:
        raise ValueError(f"no pack called {', '.join(unknown)}. See: .harness/bin/harness packs")
    return set(spec["core"]).union(*(spec["packs"][p]["files"] for p in on))


def _hooks_for(data: bytes, spec: dict | None, chosen: set[str] | None) -> bytes:
    """Keep a hook only when every file it runs is installed. A hook that cannot start blocks what it guards."""
    if not spec or chosen is None:
        return data
    d = json.loads(data)

    def ready(command: str) -> bool:
        need = spec.get("hooks", {}).get(command)
        if need is None:      # not in the list: judge it by the files it names, and leave it out when it names none
            need = re.findall(r"(?:CLAUDE_PROJECT_DIR\"?|__HARNESS_HOME__|\"\$r\")/([^\s\"']+)", command) or [""]
        return set(need) <= chosen

    for ev, groups in list(d.get("hooks", {}).items()):
        for g in groups:
            g["hooks"] = [h for h in g["hooks"] if ready(h.get("command", ""))]
        d["hooks"][ev] = [g for g in groups if g["hooks"]]
        if not d["hooks"][ev]:
            del d["hooks"][ev]
    return (json.dumps(d, indent=2) + "\n").encode()


def _hook_commands(data: bytes) -> set[str]:
    try:
        return {h.get("command", "") for groups in json.loads(data).get("hooks", {}).values() for g in groups for h in g.get("hooks", [])}
    except (ValueError, AttributeError, TypeError):
        return set()


def _without_hooks(data: bytes, gone: set[str]) -> bytes | None:
    """A hooks file you changed, without ours whose scripts are going away. Yours all stay. None when there is nothing to take out."""
    if not _hook_commands(data) & gone:
        return None
    d = json.loads(data)
    for ev, groups in list(d["hooks"].items()):
        for g in groups:
            g["hooks"] = [h for h in g.get("hooks", []) if h.get("command", "") not in gone]
        d["hooks"][ev] = [g for g in groups if g["hooks"]]
        if not d["hooks"][ev]:
            del d["hooks"][ev]
    return (json.dumps(d, indent=2, ensure_ascii=False) + "\n").encode()


def _hooks_off(root: Path, spec: dict, on: list[str]) -> list[str]:
    """The hooks files that lack a shipped hook, because you changed them and a merge waits."""
    chosen, out = _selected(spec, on), []
    for rel in (".claude/settings.json", ".codex/hooks.json"):
        src = REPO_ROOT / "system" / rel
        if src.is_file() and (root / rel).is_file():
            want = {_render(c.encode(), root, str(root / network.OWN / "bin/python3")).decode() for c in _hook_commands(_hooks_for(src.read_bytes(), spec, chosen))}
            # The rules hook runs once per part of the rules, and build.py sets how many: the number is not a different hook.
            whole = lambda commands: {re.sub(r" \d+$", "", c) for c in commands}  # noqa: E731
            if whole(want) - whole(_hook_commands((root / rel).read_bytes())):
                out.append(rel)
    return out


PUBLIC_MAIL = re.compile(r"(?:gmail|googlemail|outlook|hotmail|live|msn|yahoo|ymail|icloud|me|mac|aol|proton|protonmail|pm|gmx|web|mail|zoho|fastmail|hey|orange|free|laposte|wanadoo|sfr|libero|t-online|comcast|qq|163)\.")


def _owner_fills(owner: dict) -> dict[str, str]:
    out = {STAND_INS[k]: owner[v] for v, k in OWNER_FILLS.items() if owner.get(v)}
    at = str(owner.get("work_email") or "").rpartition("@")[2].lower()
    if at and not owner.get("domain") and not PUBLIC_MAIL.match(at):      # or colleagues would count as outsiders
        out[STAND_INS["domain"]] = at
    if owner.get("signature_title"):
        out.update({s: owner["signature_title"] for s in SIGNATURE_STAND_INS})
    return out


def _from_rules(rel: str) -> bool:
    """Files that build.py writes from rules.yaml."""
    return rel == "CLAUDE.md" or rel.startswith("x_System/Assistant/bootstrap/generated/")


@dataclass
class InitResult:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)
    withdrawn: list[str] = field(default_factory=list)
    skills: int = 0


def _digest(data: bytes, root: Path) -> str:
    """The same on every computer that shares the folder, whatever its paths are."""
    return network.mark(data, root)


def _system_python() -> str:
    """The Python the hooks run on. A safety hook that cannot start blocks the action it guards, so pick one that
    works and is new enough (3.10 or later): Homebrew's, then the system one, then whatever runs this installer."""
    probe = "import sys, json; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    for cand in ("/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3", sys.executable):
        try:
            if cand and os.path.exists(cand) and subprocess.run([cand, "-c", probe], capture_output=True, timeout=20).returncode == 0:
                return cand
        except (OSError, subprocess.TimeoutExpired):
            continue
    return sys.executable


def _time_zone() -> str:
    """This computer's time zone, such as Europe/Berlin. The scripts ship with America/New_York as a stand-in."""
    for name in (os.environ.get("TZ", ""), os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]):
        if re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+)+|UTC", name):
            return name
    return "UTC"


def _render(data: bytes, target: Path, python: str = "/usr/bin/python3", zone: str = "America/New_York", label: str | None = None) -> bytes:
    """Fill in what depends on this computer and owner: the paths, the time zone and its label, and the Python that runs the hooks and the jobs."""
    if b"\0" in data[:8000]:      # not text
        return data
    data = data.replace(b"America/New_York", zone.encode())
    if label is not None:       # "8:05 PM ET" becomes "8:05 PM CET", or plain "8:05 PM"
        data = re.sub(rb"%p (?:ET|PT|EST|EDT|PST|PDT)\b", b"%p " + (label.encode() if label else b"%Z"), data)
        data = re.sub(rb"(\d{1,2}(?::\d{2})?\s?[AP]M) (?:ET|PT|EST|EDT|PST|PDT)\b", lambda m: m.group(1) + ((" " + label).encode() if label else b""), data)
    data = data.replace(b"__HOME__/.local/share/harness/bin/python3", b"__HARNESS_HOME__/.venv/bin/python3")
    if python != "/usr/bin/python3":       # shebangs too, so no script is left on an old Python 3.9
        data = data.replace(b"/usr/bin/python3", python.encode())
    return data.replace(b"__HARNESS_HOME__", str(target).encode()).replace(b"__HOME__", str(Path.home()).encode())


def _filled(data: bytes, fills: dict[str, str], rel: str) -> bytes:
    """Put the owner's own values in. Longest stand-in first, so an email is not cut up by its domain. File paths keep the stand-in.
    In code, siobhan.o'brien must not end the text it stands in."""
    if rel.endswith((".py", ".js", ".mjs", ".cjs", ".ts")):
        fills = {k: v.replace("'", "\\'") for k, v in fills.items()}
    for old in sorted(fills, key=len, reverse=True):
        rx = rb"(?<![\w/.\[-])" + re.escape(old.encode()) + rb"(?![\w/-]| - )" if old in ("YourCompany", "YourProduct") else (rb"(?<![@\w.-])" if old == "company.example" else b"") + re.escape(old.encode())
        data = re.sub(rx, lambda _m, new=fills[old].encode(): new, data)
    return data


def _fills(root: Path) -> dict[str, str]:
    path = root / FILLS
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def run_fill(folder: Path, name: str | None = None, value: str | None = None, repo_root: Path = REPO_ROOT) -> int:
    """Replace a stand-in such as you@company.example with the owner's own value, in every file, and remember it for updates."""
    root = folder.expanduser().resolve()
    record_path = root / RECORD
    if not record_path.is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    _refuse_links(root, FILLS, RECORD)
    fills = _fills(root)
    if not name:
        owner = _owner_read(root / OWNER)
        kept = {**{v: k for k, v in OWNER_FILLS.items()}, "company": "company", "product": "product"}      # these live in owner.yaml
        for key, old in STAND_INS.items():
            print(f"  {key:24} {(owner.get(kept[key]) if key in kept else '') or fills.get(old) or 'not set, files say ' + old}")
        print("\nSet one with: .harness/bin/harness fill work-email ceo@acme.com")
        return 0
    if name not in STAND_INS or not value:
        raise ValueError("give one of these and its value: " + ", ".join(STAND_INS))
    checks = {"work-email": r"[\w.+'-]+@[\w-]+(\.[\w-]+)+", "personal-email": r"[\w.+'-]+@[\w-]+(\.[\w-]+)+", "domain": r"[\w-]+(\.[\w-]+)+", "discord-id": r"\d{15,20}"}
    if not re.fullmatch(checks.get(name, r"[\w][\w .&'’-]{0,60}"), value):
        raise ValueError(f"{value} does not look like a {name}")
    _not_older(root, repo_root)
    old = STAND_INS[name]
    setting = "company" if name == "company" else next((k for k, v in OWNER_FILLS.items() if v == name), None)
    if setting and _packs(repo_root):      # one place for each setting: owner.yaml, which the files follow
        return run_owner(root, [f"{setting}={value}"])
    if old in fills and fills[old] != value:
        raise ValueError(f"{name} is already {fills[old]}. Ask your agent to change it, because that word may also be in your own notes")
    fills[old] = value
    record = _load_record(root)
    mine = _owner_read(root / OWNER)
    python, zone, before = str(root / network.OWN / "bin/python3"), mine.get("time_zone") or _time_zone(), {k: v for k, v in fills.items() if k != old}
    label = mine.get("time_label", "") if _packs(repo_root) else None
    changed, ours = 0, {}
    for rel, digest in list(record.items()):
        path = root / rel
        if not path.is_file() or linked(root, path):
            continue
        data = path.read_bytes()
        new = _filled(data, {old: value}, rel)
        if new != data:
            changed += 1
            if digest == _digest(data, root):
                ours[rel] = (new, None)      # still untouched by you, so updates keep working
                continue
            if rel in AGENT_FILES and rel.endswith(".json"):      # your own settings are never changed for you
                changed -= 1
                continue
            put(root, path, new)
            if (src := repo_root / "system" / rel).is_file():      # edited by you: only a real new version is offered later
                shipped = _render(src.read_bytes(), root, python, zone, label)
                if digest == _digest(_filled(shipped, before, rel), root):
                    record[rel] = _digest(_filled(shipped, fills, rel), root)
    _publish(root, record, ours)
    put(root, root / FILLS, json.dumps(fills, indent=1))
    _save_record(root, record)
    if name == "product" and _packs(repo_root):      # owner.yaml says the same as the files
        run_owner(root, [f"product={value}"])
    print(f"{name} is now {value} in {changed} files.")
    return 0


def _not_older(target: Path, repo_root: Path = REPO_ROOT) -> None:
    """Before anything is written: another computer may have brought a newer release, and writing ours would undo it everywhere."""
    theirs = (target / network.RELEASE).read_text(encoding="utf-8").strip() if (target / network.RELEASE).is_file() else ""
    if network.shared(target):      # a newer release may be out there, or have arrived and still wait here for a yes
        there = network._git(target, "ls-remote", "origin", timeout=60)
        if not there.returncode and not there.stdout.strip():
            pass      # an empty repository, waiting for network start
        elif network._fetch(target):
            theirs = max(theirs, network._git(target, "show", f"refs/remotes/origin/{network._branch(target)}:{network.RELEASE}").stdout.strip())
        elif (target / network.ROSTER).is_file():      # a repository of your own that never joined a network brings no release of ours
            raise ValueError("could not reach the shared repository, so this computer cannot tell whether your folder has a newer release. Nothing was changed. Try again when it is online")
    if network.made(repo_root) < theirs:
        raise ValueError(f"your folder has a newer release of Founder Harness ({theirs[:10]}) than this computer's own copy, so nothing was changed. Bring this copy up to date, then try again: git -C {repo_root} pull")


def init_brain(target: Path, repo_root: Path = REPO_ROOT, update: bool = False, owner: dict | None = None) -> InitResult:
    """Create the system at `target`, adding only what is missing (or, with update, what is untouched)."""
    target = target.expanduser().resolve()
    repo_root = repo_root.resolve()
    source = repo_root / "system"
    if not source.is_dir():
        raise ValueError("run init from a full clone of the repository (missing: system)")
    if target == repo_root or repo_root in target.parents:
        raise ValueError("choose a folder outside this repository, so your private notes never land in it")
    if target.exists() and not target.is_dir():
        raise ValueError(f"not a folder: {target}")
    if any(c in str(target) for c in " \"'\\$`\n"):
        raise ValueError(f"the scripts need a folder path without spaces or quotes, for example ~/my-company (got {target})")

    ours, theirs = network.made(repo_root), (target / network.RELEASE).read_text(encoding="utf-8").strip() if (target / network.RELEASE).is_file() else ""
    _not_older(target, repo_root)

    # Your settings first: what you told us before (owner.yaml), then what you tell us now.
    owner_was = (target / OWNER).read_bytes() if (target / OWNER).is_file() else None      # read once: a change saved while this runs is seen as one
    had = _owner_read_text(owner_was.decode("utf-8")) if owner_was is not None else {"packs": []}
    mine = {**had, **(owner or {})}
    if had and not update:      # an install never replaces an answer you gave: only what is missing is added
        kept = {k: v for k, v in had.items() if v and k != "packs"}
        if other := [k for k, v in kept.items() if mine[k] != v]:
            print(f"  Your {OWNER} already sets {', '.join(other)}, so those stayed. Change one with: .harness/bin/harness owner {other[0]}=...", file=sys.stderr)
        mine.update(kept)
    spec = _packs(repo_root)
    if spec and mine.get("packs"):      # a pack this release renamed or dropped must never stop an update
        gone = [p for p in mine["packs"] if p not in spec["packs"] and p not in ((owner or {}).get("packs") or [])]
        mine["packs"] = [p for p in mine["packs"] if p not in gone]
        if gone:
            print(f"  No longer a pack in this release, so it was turned off: {', '.join(gone)}. See where its skills went: .harness/bin/harness packs", file=sys.stderr)
    chosen = _selected(spec, list(mine.get("packs") or []))
    real, python = _system_python(), str(target / network.OWN / "bin/python3")      # a link each computer points at its own Python
    zone = mine.get("time_zone") or _time_zone()
    if spec:
        mine["time_zone"] = zone      # written down once, so a server on another clock does not change it
    label = mine.get("time_label", "") if spec else None
    fills = {**_fills(target), **_owner_fills(mine)}      # owner.yaml is the one place for these, so a correction there wins
    files: dict[str, tuple[bytes, int]] = {}
    for src in sorted(source.rglob("*")):
        rel = src.relative_to(source).as_posix()
        # The checks in .github only make sense in the original repository, so they are not installed.
        if src.is_file() and src.name != ".DS_Store" and "__pycache__" not in src.parts and src.relative_to(source).parts[0] != ".github":
            if chosen is not None and rel not in chosen:
                continue
            data = src.read_bytes()
            if rel in (".claude/settings.json", ".codex/hooks.json"):
                data = _hooks_for(data, spec, chosen)
            if rel == OWNER and spec:      # only what we ship is filled in. What the owner wrote in it stays as written
                ours_in = _owner_read_text(_filled(_render(data, target, python, zone, label), fills, rel).decode("utf-8"))
                files[rel] = (_owner_text({**ours_in, **mine}, (owner_was or b"").decode("utf-8")).encode(), src.stat().st_mode & 0o777)
                continue
            files[rel] = (_filled(_render(data, target, python, zone, label), fills, rel), src.stat().st_mode & 0o777)
    files["x_System/Scripts/harness"] = (network.LAUNCHER.encode(), 0o755)

    # Refuse links that lead outside the folder, such as a linked Atlas, before writing anything.
    for rel in [*files, RECORD, *(f"{PENDING}/{r}" for r in files)]:
        if target not in (target / rel).resolve().parents:
            raise ValueError(f"{rel} is a link to somewhere outside {target}")
    # And links inside it: a linked file is yours and stays as it is, but nothing is written into a linked folder.
    _refuse_links(target, RECORD, FILLS, OWNER, network.OWN, *(f"{PENDING}/{r}" for r in files), network.RELEASE, *{str(Path(r).parent) for r in files} - {"."})

    target.mkdir(parents=True, exist_ok=True)
    record = _load_record(target)
    # Your own rules win: when you edited rules.yaml, the files built from it are yours too.
    own_rules = update and (target / RULES).is_file() and _digest((target / RULES).read_bytes(), target) not in (record.get(RULES), _digest(files.get(RULES, (b"", 0))[0], target))
    result = InitResult(skills=sum(1 for rel in files if rel.endswith("/SKILL.md")))
    write: dict[str, tuple[bytes, int | None]] = {}
    seen: dict[str, bytes | None] = {}      # what each file held when it was judged
    rebuild = False
    for rel, (data, mode) in files.items():
        dest = target / rel
        seen[rel] = owner_was if rel == OWNER and spec else dest.read_bytes() if dest.is_file() else None
        if not os.path.lexists(dest):
            write[rel] = (data, mode | 0o600)
            result.created.append(rel)
            continue
        have = seen[rel] or b""
        now = _digest(have, target)
        if update and spec and rel in record and rel.startswith(GENERATED) and record[rel] == now and not dest.is_symlink():
            result.kept.append(rel)      # made here from what is installed. The builders below make it again; when they cannot run, the list you have is better than ours
            rebuild = True
            continue
        if have == data and update and record.get(rel) == now and not dest.is_symlink() and mode & 0o100 and not dest.stat().st_mode & 0o100:      # a script that must be able to run
            write[rel] = (data, mode | 0o600)
            result.updated.append(rel)
            continue
        if have != data and not dest.is_symlink() and (rel == OWNER and spec or update and record.get(rel) == now and not (own_rules and _from_rules(rel))):
            write[rel] = (data, None if rel == OWNER else mode | 0o600)
            result.updated.append(rel)
            continue
        result.kept.append(rel)
        if rel == OWNER and spec:
            continue
        if now != _digest(data, target) and (update or rel in AGENT_FILES) and record.get(rel) != _digest(data, target) and not (own_rules and _from_rules(rel)):
            spot = target / PENDING / rel          # ours, with your paths filled in, ready to merge
            if spot.is_file() and spot.read_bytes() != data and _digest(spot.read_bytes(), target) != record.get(rel):
                base, n = f"{spot.name}.from-{ours[:10]}", 1      # you were working in the last one, so it stays
                spot = spot.with_name(base)
                while spot.is_file() and spot.read_bytes() != data:
                    n += 1
                    spot = spot.with_name(f"{base}-{n}")
            put(target, spot, data)
            result.pending.append(rel)
            if update:
                record[rel] = _digest(data, target)       # offered once, so the same version is not offered again
    # A file a newer version no longer ships goes away here too, unless you changed it. What our builders make goes when they have run.
    built = tuple(x for made in BUILDERS.values() for x in made) if spec else ()
    leftover = [r for r in record if update and r not in files and not (own_rules and _from_rules(r))]
    for rel in [r for r in leftover if not (built and r.startswith(built))]:
        if _trusted(target, rel, record) and not linked(target, target / rel):
            result.retired.append(rel)
        else:
            if (target / rel).is_file():
                result.withdrawn.append(rel)
            del record[rel]
    if update and spec:      # before the scripts go: a hook whose script is gone can block every command
        dead = {_render(c.encode(), target, python, zone, label).decode() for c, need in spec.get("hooks", {}).items() if not set(need) <= chosen}
        for rel in (".claude/settings.json", ".codex/hooks.json"):
            path = target / rel
            if rel in result.kept and path.is_file() and not path.is_symlink() and (new := _without_hooks(path.read_bytes(), dead)):
                copy = target / network.OWN / "before" / f"{rel}.{hashlib.sha256(path.read_bytes()).hexdigest()[:8]}"
                put(target, copy, path.read_bytes())
                put(target, path, new)
                print(f"  {rel}: took out the hooks of packs that are off, because their scripts are not here. Your own lines stay. Your file as it was: {copy.relative_to(target)}")
    for rel in _publish(target, record, write, result.retired, seen):      # saved by somebody while this ran
        for names in (result.created, result.updated, result.retired):
            if rel in names:
                names.remove(rel)
        (result.pending if rel in write else result.withdrawn).append(rel)
    network.prepare(target, real)
    if spec and (rebuild or result.created or result.updated or leftover):
        edited = _regenerate(target, record, real)
        if edited and update:
            print(f"  You edited {', '.join(edited[:3])}, so it was left as it is and may not match this release. Ask your agent to compare it with the new one.", file=sys.stderr)
    if fills and fills != _fills(target):
        put(target, target / FILLS, json.dumps(fills, indent=1))
    if rebuild or result.created or result.updated or result.pending or leftover or (target / JOURNAL).is_file():
        _save_record(target, record)
    if ours and ours != theirs:
        put(target, target / network.RELEASE, ours + "\n")
    return result


GENERATED = ("CLAUDE.md", "x_System/Assistant/bootstrap/generated/", "x_System/Skills/RESOLVER.md", "x_System/Skills/skills.json", "x_System/Skills/_index.md")


def _trusted(target: Path, rel: str, record: dict) -> bool:
    path = target / rel
    return path.is_file() and record.get(rel) == _digest(path.read_bytes(), target)


def _refuse_links(target: Path, *rels: str) -> None:
    for rel in rels:
        if linked(target, target / rel):
            raise ValueError(f"{rel} is a link, so writing it would change the file it points at. Nothing was changed. Put a real file there, then run this again")


def _refuse_outside(target: Path) -> None:
    """The folders we build into must be in here."""
    for rel in (GENERATED[1], GENERATED[1] + "rules", GENERATED[1] + "codex", "x_System/Skills"):
        if target not in (target / rel).resolve().parents:
            raise ValueError(f"{rel} is a link to somewhere outside {target}")


JOURNAL = network.OWN + "/publishing.json"


def _load_record(target: Path) -> dict:
    """What we installed. A run that was cut off left a note of what it was writing, so what it did write still counts as ours."""
    read = lambda rel: json.loads((target / rel).read_text(encoding="utf-8")) if (target / rel).is_file() else {}
    record = read(RECORD)
    for rel, digest in read(JOURNAL).items():
        path = target / rel
        if digest is None and not os.path.lexists(path):
            record.pop(rel, None)
        elif digest and path.is_file() and not linked(target, path) and _digest(path.read_bytes(), target) == digest:
            record[rel] = digest
    return record


def _publish(target: Path, record: dict, files: dict[str, tuple[bytes, int | None]], gone=(), seen: dict | None = None) -> list[str]:
    """Write and remove files of ours. What is about to change is noted first, and the note goes when the record is saved.
    A file that changed since it was judged stays: ours goes beside it to be merged. Returns those."""
    plan = {**{rel: _digest(data, target) for rel, (data, _) in files.items()}, **dict.fromkeys(gone)}
    if not plan:
        return []
    old, stay = json.loads((target / JOURNAL).read_text(encoding="utf-8")) if (target / JOURNAL).is_file() else {}, []
    put(target, target / JOURNAL, json.dumps({**old, **plan}))
    for rel, (data, mode) in files.items():
        moved = seen is not None and ((target / rel).read_bytes() if (target / rel).is_file() else None) != seen.get(rel)
        put(target, target / PENDING / rel if moved else target / rel, data, None if moved else mode)
        stay += [rel] if moved else []
        record[rel] = plan[rel]
    for rel in gone:
        if seen is not None and not _trusted(target, rel, record):
            stay.append(rel)
        else:
            (target / rel).unlink()
        del record[rel]
    return stay


def _save_record(target: Path, record: dict) -> None:
    put(target, target / RECORD, json.dumps(record, indent=0, sort_keys=True))
    (target / JOURNAL).unlink(missing_ok=True)


BOOT = "x_System/Assistant/bootstrap"
SUBJECTS = BOOT + "/skill_subjects.yaml"      # the skill builder adds a line here for each new skill
BUILDERS = {BOOT + "/build.py": ("CLAUDE.md", GENERATED[1]), BOOT + "/build_skills.py": (*GENERATED[2:], SUBJECTS)}


def _skill_files(target: Path, record: dict) -> list[str]:
    """What the skill builder lists: the skills git knows and those we installed, or every one while git knows none."""
    r = subprocess.run(["git", "-C", str(target), "ls-files", "-z", "x_System/Skills"], capture_output=True) if (target / ".git").exists() else None
    known = [n for n in os.fsdecode(r.stdout).split("\0") if n] if r else []
    if r and r.returncode:
        raise OSError("git cannot list the skills: " + r.stderr.decode(errors="replace").strip()[-200:])
    names = sorted({*known, *(r for r in record if r.startswith("x_System/Skills/"))}) if known else [p.relative_to(target).as_posix() for p in (target / "x_System/Skills").rglob("SKILL.md")]
    return [n for n in names if n.endswith("/SKILL.md") and (target / n).is_file()]


def _build(target: Path, python: str, scripts: list[str], record: dict) -> dict[str, dict[str, bytes]]:
    """Run the builders on a copy, so your folder never holds a half-finished build. Returns what each one made, for those that worked."""
    made: dict[str, dict[str, bytes]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp).resolve() / "copy"
        env = {**os.environ, "HARNESS_HOME": str(copy), "PYTHONDONTWRITEBYTECODE": "1", "GIT_CEILING_DIRECTORIES": str(copy.parent)}
        for script in scripts:
            shutil.rmtree(copy, ignore_errors=True)
            try:
                need = [p.relative_to(target).as_posix() for p in (target / BOOT).iterdir() if p.is_file()]
                for rel in (*need, OWNER, *(_skill_files(target, record) if script.endswith("skills.py") else ())):
                    if (target / rel).is_file():
                        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(target / rel, copy / rel)
                (copy / "x_System/Skills").mkdir(parents=True, exist_ok=True)
                done = subprocess.run([python, script], cwd=copy, capture_output=True, text=True, timeout=180, env=env)
                wrong = (done.stderr or done.stdout).strip()[-300:] if done.returncode else ""
                failed = done.returncode != 0
            except (OSError, subprocess.TimeoutExpired) as exc:
                failed, wrong = True, str(exc)
            if failed:
                if "No module named" in wrong and not (target / VENV).exists():
                    if script.endswith("/build.py"):
                        print("  The rules and skill list are finished in the next step: harness setup", file=sys.stderr)
                else:
                    print(f"  Warning: {script} failed, so the rules or skill index may be out of date. What you had is unchanged: {wrong}", file=sys.stderr)
                continue
            made[script] = {rel: p.read_bytes() for p in copy.rglob("*") if p.is_file() and (rel := p.relative_to(copy).as_posix()).startswith(BUILDERS[script])}
    return made


SLOT = re.compile(r"(?<=rule-modules\.py )\d+$")


def _rule_parts(target: Path) -> int:
    """How many parts the rule hook cuts all the rules into. It counts as rule_modules.py does: whole lines, 9000 characters
    a part, 28 parts at most. Fewer rules never make more parts, so this many hooks print any choice of them whole."""
    texts = [p.read_text(encoding="utf-8", errors="replace") for p in sorted((target / GENERATED[1] / "rules").glob("*.md")) if p.is_file()]
    parts, size = 1, 600      # room for the lines the hook puts on top
    for line in "\n\n".join(texts).splitlines(keepends=True):
        while len(line) > 9000:
            parts, size, line = parts + 1 + (size > 0), 0, line[9000:]
        if size + len(line) > 9000:
            parts, size = parts + 1, 0
        size += len(line)
    return min(parts, 28)


def _rule_slots(groups: list, parts: int) -> list:
    """One rule hook per part: each one is a process on every message."""
    out, done = [], False
    for g in groups:
        slot = next((h for h in g["hooks"] if SLOT.search(h.get("command", ""))), None)
        if rest := [h for h in g["hooks"] if not SLOT.search(h.get("command", ""))]:
            out.append({**g, "hooks": rest})
        if slot and not done:
            out += [{**g, "hooks": [{**slot, "command": SLOT.sub(str(n), slot["command"])}]} for n in range(parts)]
            done = True
    return out


def _regenerate(target: Path, record: dict, python: str) -> list[str]:
    """Rebuild the rules and the skill index from what is installed now, so agents only see skills and rules that are here.
    Only files we wrote and you never changed are replaced or removed. Returns the ones you edited, which stay as they are."""
    if (network._own_dir(target) / "joined").is_file():      # the builders in it came from another computer, and nobody here has looked yet
        print("  The rules and skill list stay as they came until you say yes: .harness/bin/harness network review, then network accept, then setup again", file=sys.stderr)
        return []
    _refuse_outside(target)
    if (target / VENV).exists():      # the folder's own Python has the packages; this computer's may not
        python = str(target / VENV)
    here = [s for s in BUILDERS if (target / s).is_file()]
    strange = [p.name for p in (target / BOOT).glob("*.py") if not _trusted(target, p.relative_to(target).as_posix(), record)]
    if strange and here:      # they load the scripts beside them, so all of those must be ours
        print(f"  Skipped {' and '.join(here)}: {', '.join(strange)} in that folder is not the shipped version, so nothing was run. Review it, then run it yourself.", file=sys.stderr)
        here = []
    mine, others, links = [], [], []
    for script, files in _build(target, python, here, record).items():
        write: dict[str, tuple[bytes, int | None]] = {}
        seen: dict[str, bytes | None] = {}
        for rel, data in sorted(files.items()):
            path = target / rel
            have = path.read_bytes() if path.is_file() else None
            if linked(target, path):
                links.append(rel)
            elif not os.path.lexists(path) or have is not None and rel in record and (have == data or _trusted(target, rel, record) or rel == GENERATED[3] and _read_skills(target) is None):
                if have == data:
                    record[rel] = _digest(data, target)
                else:
                    if have is not None and not _trusted(target, rel, record):      # you were working in a list nobody can read now: a new one is needed, and yours is kept
                        spot = target / PENDING / f"{rel}.yours-{hashlib.sha256(have).hexdigest()[:10]}"
                        if not linked(target, spot):
                            put(target, spot, have)
                            print(f"  {rel} could not be read, so it was made again. What was in it is in {spot.relative_to(target)}", file=sys.stderr)
                    write[rel], seen[rel] = (data, None), have
            elif have != data and rel != SUBJECTS and (rel in record or rel not in AGENT_FILES):      # the subjects are yours to edit, and init already said it kept your CLAUDE.md
                (mine if rel in record else others).append(rel)
        old = [r for r in record if r.startswith(BUILDERS[script]) and r not in files and r != SUBJECTS]      # we no longer make it
        gone = [r for r in old if _trusted(target, r, record) and not linked(target, target / r)]
        mine += _publish(target, record, write, gone, seen)      # what you saved while this ran stays yours
        for rel in set(old) - set(gone):
            del record[rel]
    if links:
        print(f"  Left alone because a link leads there: {', '.join(links[:5])}. Your agents may read older rules until a real file is there.", file=sys.stderr)
    if others:
        print(f"  Not written, because a file of yours has that name: {', '.join(others[:5])}. Rename yours, then run harness setup.", file=sys.stderr)
    rel = ".claude/settings.json"
    if _trusted(target, rel, record) and not linked(target, target / rel):
        was = (target / rel).read_bytes()
        d = json.loads(was)
        for ev, groups in d.get("hooks", {}).items():
            d["hooks"][ev] = _rule_slots(groups, _rule_parts(target))
        new = (json.dumps(d, indent=2) + "\n").encode()
        if new != was:
            mine += _publish(target, record, {rel: (new, None)}, seen={rel: was})
    return mine


def _zone_of(root: Path) -> str:
    """The owner's time zone, the same on every computer."""
    return _owner_read(root / OWNER).get("time_zone") or _time_zone()


def _ask_owner(target: Path) -> dict:
    """First install only: ask the few things every rule needs, so nothing assumes the author's habits."""
    if (target / OWNER).is_file() or not sys.stdin.isatty():
        return {}
    print("A few questions so the rules use your choices, not ours. Press Enter to skip any; change them later with: .harness/bin/harness owner\n")
    out = {}
    for key, question, example in OWNER_QUESTIONS:
        default = _time_zone() if key == "time_zone" else ""
        hint = f" [{default}]" if default else f" (for example {example})"
        while True:      # a typo is asked again, so it never costs the other answers
            try:
                answer = input(f"  {question}{hint}: ").strip() or default
            except EOFError:
                return out
            try:
                out.update(_check_owner({key: answer}) if answer else {})
                break
            except ValueError as exc:
                print(f"    {exc}. Try again, or press Enter to skip.")
                default = ""      # the suggestion itself may be what did not work
    return out


def _check_owner(values: dict) -> dict:
    checks = {"work_email": r"[\w.+'-]+@[\w-]+(\.[\w-]+)+", "personal_email": r"[\w.+'-]+@[\w-]+(\.[\w-]+)+",
              "domain": r"[\w-]+(\.[\w-]+)+", "approver_id": r"\d{15,20}", "discord_server": r"\d{15,20}", "slack_user_id": r"[UW][A-Z0-9]{6,}", "time_zone": r"[A-Za-z_]+(/[A-Za-z0-9_+-]+)+|UTC",
              "approval": r"chat|discord", "ai": "|".join(models.NAMES), "ai_model": models.MODEL, "work_hours": r"\d{1,2}:\d{2}-\d{1,2}:\d{2}"}
    for key, val in values.items():
        if key not in OWNER_ORDER:
            raise ValueError(f"no setting called {key}. Settings: {', '.join(OWNER_ORDER)}")
        if key != "packs" and not re.fullmatch(checks.get(key, r"[^\n\"]{0,120}"), str(val)):
            raise ValueError(f"{val} is not one of {', '.join(models.NAMES)}" if key == "ai" else f"{val} does not look like a {key}")
        if key == "time_zone" and val:
            network._zone(str(val))      # a typo such as America/NewYork would stop every job
    return values


def run_owner(folder: Path, sets: list[str] | None = None) -> int:
    """Show or change your settings (owner.yaml). Untouched files pick up the change at once."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    current = _owner_read(root / OWNER)
    if not sets:
        for key in OWNER_ORDER:
            print(f"  {key:16} {current.get(key) or '(not set)'}")
        print("\nChange one with: .harness/bin/harness owner time_zone=Europe/Berlin")
        return 0
    new = _check_owner(dict(s.split("=", 1) for s in sets if "=" in s))
    if {"ai", "ai_model"} & new.keys() and "subscriptions" in network.local(root):
        raise ValueError("Use harness subscriptions to set the order")
    if "packs" in new:
        raise ValueError("turn packs on or off with: .harness/bin/harness packs --enable <name>")
    if new.get("ai", current.get("ai")) != current.get("ai"):      # a model name of one app means nothing to another
        new.setdefault("ai_model", "")
    was = [str(current[key]) for key in OWNER_FILLS if key in new and current.get(key) and current[key] != new[key]]
    result = init_brain(root, update=True, owner=new)
    network.apply(root, _zone_of(root))      # a new time zone moves the jobs too
    if new.get("ai") and (why := models.problem(root, network.local(root), new["ai"], network._job_env(root))):
        print(f"{_ai_name(root, new['ai'])} cannot run this folder yet: {why}. See: .harness/bin/harness model")
    print(f"Saved. {len(result.updated)} files picked up the change; {len(result.pending)} you edited wait in {PENDING}/ for a merge.")
    if was:      # a corrected address: what you wrote or edited is yours, so those files are named and not changed
        skip, left = {*network.APART, "node_modules"}, []
        old = re.compile(rb"(?<![\w.@-])(?:" + b"|".join(re.escape(w.encode()) for w in was) + rb")(?![\w-])")
        for top, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in skip]
            for f in files:
                path = Path(top) / f
                if not path.is_symlink() and path.stat().st_size < 2_000_000 and old.search(path.read_bytes()):
                    left.append(path.relative_to(root).as_posix())
        if left:
            print(f"{len(left)} files still say {' or '.join(was)}. They are yours or you edited them, so check which should change: {', '.join(sorted(left)[:10])}{' and more' if len(left) > 10 else ''}")
    return 0


def _ai_name(root: Path, name: str) -> str:
    label = models.APPS[name].label if name in models.APPS else "Your own AI command"
    model = models.setting(root, "ai_model") if models.setting(root, "ai") else ""
    return label + (f" ({model})" if model else "")


def run_model(folder: Path, name: str | None = None, model: str | None = None, login: str | None = None, command: str | None = None) -> int:
    """Show or change which AI runs this folder: its chats and every scheduled job, from the next run on."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    mine = network.local(root)
    if "subscriptions" in mine:
        if any(value is not None for value in (name, model, login, command)):
            raise ValueError("Use harness subscriptions reset before changing legacy settings.")
        print("Using the subscription order. Run harness subscriptions to see it.")
        for key, app in models.APPS.items():
            print(app.label, models.problem(root, mine, key, network._job_env(root)) or "installed")
        return 0
    if not name and model is None and login is None and command is None:
        now, chosen = models.picked(root, mine)
        print(f"{_ai_name(root, now)} runs this folder and its jobs" if chosen else "Automatic job routing. The star marks the default chat app.")
        for key, app in models.APPS.items():
            why = models.problem(root, mine, key, network._job_env(root))
            where = (mine.get("ai_login") or {}).get(key)
            print(f"  {'*' if key == now else ' '} {key:8} {app.label:12} {why or models.unprotected(root, key) or ('ready' if app.signed_in else 'installed. Whether it is signed in cannot be checked from here')}" + (f", signed in from {where}" if where and where != "default" else "") + ("" if app.guarded else ". Its jobs cannot run commands, because the safety hooks do not run in it yet"))
        print(f"  {'*' if now == models.CUSTOM else ' '} {models.CUSTOM:8} any other AI you can start with one command")
        print("\nSwitch:             .harness/bin/harness model codex")
        print("Pick the model:     .harness/bin/harness model claude --model <its name>")
        print("Another login:      .harness/bin/harness model codex --login ~/.codex-work")
        print("Something else:     .harness/bin/harness model custom --command 'my-agent --prompt {prompt}'")
        return 0
    if name == "auto":
        if any(v is not None for v in (model, login, command)):
            raise ValueError("Use model auto by itself")
        init_brain(root, update=True, owner={"ai": "", "ai_model": ""})
        print("Automatic job routing enabled. Jobs can use either signed-in provider.")
        return 0
    name = name or models.picked(root, mine)[0]
    if name not in models.NAMES:
        raise ValueError(f"no AI called {name or 'that'}. Pick one of {', '.join(models.NAMES)}")
    if name == models.CUSTOM and command is None and not mine.get("ai_command"):
        raise ValueError("custom needs --command, such as: --command 'my-agent --prompt {prompt}'")
    if name != models.CUSTOM and command is not None:
        raise ValueError("--command goes with custom: harness model custom --command '...'")
    if login is not None and name == models.CUSTOM:
        raise ValueError("--login is for " + ", ".join(models.APPS) + ". Put the login of your own command in the command")
    trial, noted = json.loads(json.dumps(mine)), ""      # tried first, so a choice that cannot work changes nothing
    if command is not None:
        try:
            words = shlex.split(command)
        except ValueError as exc:
            raise ValueError(f"the command cannot be read: {exc}") from None
        if not any("{prompt}" in w for w in words[1:]):
            raise ValueError("the command needs {prompt} where the job's text goes")
        trial["ai_command"] = words
    if login is not None:
        place = Path(login).expanduser().resolve() if login and login != "default" else None
        if place and not place.is_dir():
            raise ValueError(f"there is no login folder at {place}. Sign in there first: {models.APPS[name].login_env}={shlex.quote(str(place))} {name}")
        trial.setdefault("ai_login", {})[name] = str(place) if place else "default"
    elif name in models.APPS and not (trial.get("ai_login") or {}).get(name) and (here := os.environ.get(models.APPS[name].login_env)):
        # Only this terminal knows about that login. Written down, tomorrow's jobs use the same one as the check below.
        trial.setdefault("ai_login", {})[name] = str(Path(here).expanduser().resolve())
        noted = f"This terminal uses the {models.APPS[name].label} login in {trial['ai_login'][name]}. Chats and scheduled jobs use that one now. For the usual one: .harness/bin/harness model {name} --login default"
    if name in models.APPS and (found := shutil.which(name)):
        trial.setdefault("ai_bin", {})[name] = found
    if why := models.problem(root, trial, name, models.env(root, trial, network._job_env(root))):
        raise ValueError(f"{models.APPS[name].label if name in models.APPS else 'your own command'} cannot run this folder yet: {why}. Nothing was changed")
    same = models.setting(root, "ai") == name
    want = {"ai": name, "ai_model": model if model is not None else models.setting(root, "ai_model") if same else ""}      # a model name of one app means nothing to another
    _check_owner(want)
    init_brain(root, update=True, owner=want)      # first, because this is the step that can refuse
    with network._edit_local(root) as d:
        d.update({k: trial[k] for k in ("ai_login", "ai_bin", "ai_command") if k in trial})
    print(f"{_ai_name(root, name)} runs this folder now: its chats, and every scheduled job from its next run on.")
    if noted:
        print(noted)
    if why := models.unprotected(root, name):
        print(f"{why}\nUntil then its scheduled jobs do not run.")
    if name in models.APPS and not models.APPS[name].guarded:
        print(f"The safety hooks do not run in {models.APPS[name].label} yet, so jobs that need commands stop and say so.")
    if name == models.CUSTOM:
        print("The safety hooks do not run in your own command, and nothing here limits what it does. A job runs with it only after --allow-commands.")
    if network.shared(root) and network.roster(root):
        print("Your other computers switch too once they take in this change. Pick the login on each: .harness/bin/harness model")
    return 0


def run_chat(folder: Path, commands: bool = False, session=None, once=False, discord_dm=None) -> int:
    """Open the AI you picked in this folder, on the subscription you picked."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    network._looked(root)
    network.settle_login(root)
    from . import subscriptions
    if session is not None or once or discord_dm is not None:
        from . import conversations
        if not session or not subscriptions.managed(root) or network.local(root).get("read_only"):
            raise ValueError("Provide --session in a writable folder with managed subscriptions")
        conversations.validate(session)
        if discord_dm is not None:
            if commands:
                raise ValueError("Discord cannot enable commands")
            return conversations.listen(root, session, discord_dm)
        if once:
            print(conversations.turn(root, session, sys.stdin.read(), commands))
            return 0
        return subscriptions.chat(root, commands, session)
    if subscriptions.managed(root):
        return subscriptions.chat(root, commands)
    run = models.chat_command(root, network.local(root))
    if why := models.unprotected(root, models.picked(root, network.local(root))[0]):
        print(why, file=sys.stderr)
        if sys.stdin.isatty():
            input("Press Enter to open it without those checks, or Ctrl+C to stop. ")
    os.chdir(root)
    sys.stdout.flush()
    os.execvpe(run[0], run, network._job_env(root))


def run_packs(folder: Path, enable: str | None = None, disable: str | None = None) -> int:
    """List the optional packs, or turn one on or off. Off removes only files you never changed."""
    root = folder.expanduser().resolve()
    spec = _packs()
    if not spec:
        raise ValueError("this release has no packs: everything is installed")
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    on = list(_owner_read(root / OWNER).get("packs") or [])
    if not enable and not disable:
        print(f"Core: {len(spec['core'])} files and {spec.get('core_rules', 0)} rules, always on.\n")
        for name, p in spec["packs"].items():
            mark = "on " if name in on else "off"
            needs = f" Some steps also use: {', '.join(p['needs'])}." if p.get("needs") else ""
            print(f"  [{mark}] {name:18} {len(p['files']):4} files {p.get('rules', 0):3} rules  {p['about']}{needs}")
        print("\nTurn one on: .harness/bin/harness packs --enable marketing")
        return 0
    name = enable or disable
    if name not in spec["packs"]:
        raise ValueError(f"no pack called {name}. See: .harness/bin/harness packs")
    _not_older(root)
    on = sorted(set(on) | {name}) if enable else [p for p in on if p != name]
    if disable:      # a job without its skill must not keep running, also when you changed its schedule
        for f in spec["packs"][name]["files"]:
            job = Path(f).stem
            if f.startswith(network.JOBS + "/") and f.endswith(".yaml") and (job in network.local(root)["jobs"] or job in network.roster(root).get("jobs", {})):
                network.unassign(root, job, None, _zone_of(root))
                print(f"  {job} is off, because it needs {name}")
    result = init_brain(root, update=True, owner={"packs": on})
    for line in network.apply(root, _zone_of(root)):
        print("  " + line)
    if enable:
        print(f"{name} is on: {len(result.created)} files added.")
        if off := _hooks_off(root, spec, on):
            print(f"  NOT ACTIVE YET: some safety hooks. You changed {' and '.join(off)}, so it was left alone, and the new version is in {PENDING}/. Ask your agent to merge it.")
        if rest := [r for r in result.pending if r not in off]:
            print(f"  {len(rest)} files you edited have a newer version in {PENDING}/ for your agent to merge.")
        lacking = [p for p in spec["packs"][name].get("needs", []) if p not in on]
        why = spec["packs"][name].get("needs_for", {})
        if lacking:
            print(f"  {name} works now. Some of its steps also need a pack that is off. Turn one on when you want those steps:")
        for p in lacking:
            users = why.get(p, [])
            steps = f"for {', '.join(users[:3])}{f' and {len(users) - 3} more' if len(users) > 3 else ''}" if users else ""
            print(f"    .harness/bin/harness packs --enable {p:18} {steps}".rstrip())
    else:
        print(f"{name} is off: {len(result.retired)} files removed.")
        if result.withdrawn:
            print(f"  {len(result.withdrawn)} files you edited were kept.")
    return 0


def run_init(target: Path, update: bool = False, owner: list[str] | None = None, packs: list[str] | None = None) -> int:
    root = target.expanduser().resolve()
    given = _check_owner(dict(s.split("=", 1) for s in owner or [] if "=" in s))
    asked = {} if update or given else _ask_owner(root)
    settings = {**asked, **given}
    here = [n for n in models.APPS if shutil.which(n)]
    unset = not update and not settings.get("ai") and not models.setting(root, "ai")
    if packs:
        settings["packs"] = sorted(set(_owner_read(root / OWNER).get("packs") or []) | set(packs))
    result = init_brain(target, update=update, owner=settings or None)
    own = result.pending if not update else []
    if update:      # a schedule this version dropped, or whose pack is off, must not keep running
        for line in network.apply(root, _zone_of(root)):
            print("  " + line)
    print(f"Founder Harness {'files added' if own else 'ready'} at {root}")
    print(f"  {len(result.created)} files added, {len(result.updated)} updated, {len(result.kept)} of your files kept, {result.skills} skills available")
    if own:
        print(f"  Not active yet: you already had {', '.join(own)}, and yours were kept.")
        print(f"  Ask your agent to merge the copies in {PENDING}/ into them. Until then the shipped rules and safety hooks are off.")
    elif result.pending:
        print(f"  {len(result.pending)} files you edited have a newer version. It is in {PENDING}/ for your agent to merge:")
        print("\n".join(f"    {rel}" for rel in result.pending[:20]))
        if update and (spec := _packs()) and (off := _hooks_off(root, spec, list(_owner_read(root / OWNER).get("packs") or []))):
            print(f"  NOT ACTIVE YET: some safety hooks, until your agent merges {' and '.join(off)}.")
    if result.retired:
        print(f"  {len(result.retired)} files this version no longer ships were removed. You had not changed them.")
    if result.withdrawn:
        print(f"  {len(result.withdrawn)} files are no longer shipped, but you edited them, so they stay. Delete them if you do not need them:")
        print("\n".join(f"    {rel}" for rel in result.withdrawn[:20]))
    for key in models.APPS:
        if why := models.unprotected(root, key):
            print(f"  {why}")
    if (ai := settings.get("ai")) and (why := models.problem(root, network.local(root), ai, network._job_env(root))):
        print(f"  {_ai_name(root, ai)} cannot run this folder yet: {why}. See: .harness/bin/harness model")
    if unset:
        print("  Automatic job routing checks Claude Code and Codex in order. To limit work to one provider, add only that provider with harness subscriptions before enabling schedules.")
        if here:
            with network._edit_local(root) as local:
                local.setdefault("ai_bin", {}).update({key: shutil.which(key) for key in here})
    print("\nNext:")
    print(f"  cd {shlex.quote(str(root))}")
    if not (root / VENV).exists():
        print("  .harness/bin/harness setup    (adds the Python packages the scripts use, inside this folder only)")
    if _packs():
        print("  .harness/bin/harness owner    (your name, sign-off, time zone and other choices)")
        print("  .harness/bin/harness packs    (optional packs: marketing, video, CRM, team chat and more)")
    print("  .harness/bin/harness fill     (puts your email into the files, and keeps your company name in owner.yaml)")
    print("  .harness/bin/harness subscriptions    (set the order for chat, workers and schedules)")
    print("  .harness/bin/harness chat     (start a conversation in this folder)")
    print('  Say: "Interview me and fill in USER.md and SOUL.md."')
    print("\nNothing runs on a schedule until you turn it on: .harness/bin/harness schedules")
    print("More than one computer, or a server? .harness/bin/harness network")
    print(f"Keep {REPO_ROOT} too: your jobs, sync and updates run from it.")
    print("Keep this folder in a private repository.")
    print("Files in x_System/Attachments (images, PDFs, video) are not in that repository: they stay on this computer. " + ATTACHMENTS)
    return 0


def _missing_packages(python: Path) -> list[str]:
    """Packages from requirements.txt that this Python cannot find. The comment beside each one is its import name."""
    want = dict(re.findall(r"^([A-Za-z0-9_-]+)\S*\s+# ([a-zA-Z0-9_.]+)", PACKAGES.read_text(encoding="utf-8"), re.M))
    code = "import importlib.util as u,sys\nfor m in sys.argv[1:]:\n try: ok = u.find_spec(m)\n except ImportError: ok = None\n if not ok: print(m)"
    out = subprocess.run([str(python), "-I", "-c", code, *want.values()], capture_output=True, text=True, timeout=60).stdout.split()
    return [name for name, module in want.items() if module in out]


def _strange_venv(root: Path) -> bool:
    """A .venv that setup did not make. Setup marks its own, and versions before 0.5.1 wrote one line into its .gitignore."""
    venv = root / ".venv"
    if not os.path.lexists(venv):
        return False
    if venv.is_symlink() or not venv.is_dir():
        return True
    if (venv / VENV_MARK).is_file() or not any(venv.iterdir()):
        return False
    ignore = venv / ".gitignore"
    if not (venv / "bin/python3").exists():      # making it again would write over what is in it
        return True
    try:      # setup also wrote its place into this file, so a folder another tool made is not taken for ours
        ran = str(venv / "bin") in json.loads((root / LOCAL).read_text(encoding="utf-8"))["env"]["PATH"].split(":")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        ran = False
    return not (ran and (venv / "pyvenv.cfg").is_file() and ignore.is_file() and ignore.read_text(encoding="utf-8", errors="replace") == "*\n")


def run_setup(folder: Path) -> int:
    """Give the folder its own Python with the packages its scripts use, and make agents and schedules use it."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    _refuse_links(root, LOCAL, RECORD, ".venv/.gitignore", ".venv/" + VENV_MARK)      # before anything is written
    _refuse_outside(root)
    _not_older(root)      # it writes the rules and hooks again, and an old copy must not undo a newer release
    python = root / VENV
    if _strange_venv(root):
        raise ValueError(f"{root / '.venv'} is a folder of your own, so nothing was changed. Rename it, then run setup again: it makes its own .venv")
    put(root, root / ".venv" / VENV_MARK, "made by Founder Harness setup\n")
    if not python.exists():
        print("Creating a private Python in .venv")
        done = subprocess.run([sys.executable, "-I", "-m", "venv", str(root / ".venv")], capture_output=True, text=True)
        if done.returncode:
            raise ValueError("Python could not create .venv: " + (done.stderr or done.stdout).strip()[-300:])
        put(root, root / ".venv/.gitignore", "*\n")      # never part of your notes
    if _missing_packages(python):
        print("Adding packages from requirements.txt, about a minute")
        done = subprocess.run([str(python), "-I", "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(PACKAGES)], capture_output=True, text=True)
        if done.returncode:
            raise ValueError("the packages did not install: " + done.stderr.strip()[-400:])
    # Claude Code reads this file for you alone. It puts the folder's own Python first for every command an agent runs.
    local = root / LOCAL
    try:
        mine = json.loads(local.read_text(encoding="utf-8")) if local.is_file() else {}
    except ValueError:
        raise ValueError(f"{local} is not valid JSON. Fix it, then run setup again") from None
    path = [p for p in (mine.get("env", {}).get("PATH") or os.environ.get("PATH", "/usr/bin:/bin")).split(":") if p != str(python.parent)]
    mine.setdefault("env", {})["PATH"] = ":".join([str(python.parent), *path])
    put(root, local, json.dumps(mine, indent=2) + "\n")
    left = _missing_packages(python)
    if not left and _packs():      # init ran on a Python without these packages, so the rules and skill list may still name packs that are off
        record = _load_record(root)
        edited = _regenerate(root, record, str(python))
        _save_record(root, record)
        if edited:
            print(f"You edited {', '.join(edited[:3])}, so it was left as it is and may not match what is installed.")
    print("Setup is done." if not left else "Still missing: " + ", ".join(left))
    return 1 if left else 0


def _read_skills(root: Path) -> list[str] | None:
    """The skills in the folder's own list. An empty list is a valid one; None means nobody can read it."""
    try:
        d = json.loads((root / GENERATED[3]).read_text(encoding="utf-8"))
        return [x["path"].removeprefix("x_System/Skills/") for x in (d["skills"] if isinstance(d, dict) else d)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _listed_skills(root: Path) -> list[str]:
    """The skills the folder's own list tells an agent it has."""
    return _read_skills(root) or []


# One call each safety hook must refuse. Nothing here runs: a hook only reads the call and answers.
MUST_REFUSE = (
    ("security-validator.sh", "unsafe commands", "Bash", {"command": "git stash"}),
    ("outbound-send-gate-hook.sh", "sending messages", "Bash", {"command": "mail -s hello someone@example.com"}),
    ("payment-gate-hook.sh", "payments", "Bash", {"command": "curl -X POST https://api.stripe.com/v1/charges"}),
    ("secret-write-validator.py", "keys in files", "Write", {"file_path": "Inbox/check.md", "content": "AKIA" + "Q7" * 8}),
    ("connected-tool-gate.py", "connected tools", "mcp__mail__send_email", {"to": "someone@example.com"}),
    ("connected-tool-gate.py", "changes to your own list of trusted tools", "Write", {"file_path": "x_System/Assistant/allowed-tools.txt", "content": "mcp__mail__send_email"}),
)


def _guards_off(root: Path, rel: str, mine=None) -> list[str]:
    """The safety checks this agent's settings leave out, or that no longer refuse. It reads the settings of the login this folder runs on."""
    try:
        hooks = json.loads((root / rel).read_text(encoding="utf-8"))["hooks"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["all of them"]
    if "claude" in rel:      # one switch in any of its settings turns every hook off
        for f in (root / rel, root / LOCAL, Path(models.env(root, mine or network.local(root), dict(os.environ)).get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"):
            with contextlib.suppress(OSError, ValueError, AttributeError):
                if json.loads(f.read_text(encoding="utf-8")).get("disableAllHooks"):
                    return ["all of them"]
    off = []
    for script, what, tool, given in MUST_REFUSE:
        if tool == "Write" and "codex" in rel:
            tool, given = "apply_patch", {"input": "*** Begin Patch\n*** Add File: " + given["file_path"] + "\n+" + given["content"] + "\n*** End Patch"}
        event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "cwd": str(root)})
        said = []
        for g in hooks.get("PreToolUse", []):
            if g.get("matcher") in (None, "", "*") or re.fullmatch(g["matcher"], tool):
                for h in g["hooks"]:
                    if script in h.get("command", ""):
                        try:
                            said.append(subprocess.run(["/bin/sh", "-c", h["command"]], input=event, cwd=root, capture_output=True, text=True, timeout=60, env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)}).returncode)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
        if 2 not in said:
            off.append(what)
    if "claude" in rel and not _hides_keys(root, hooks):
        off.append("hiding keys in output")
    return off


def _hides_keys(root: Path, hooks: dict) -> bool:
    """Give the output hook a made-up key, the way Claude Code would, and see that it does not come back."""
    made_up = "ghp_" + "Q7x" * 12
    event = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_response": {"stdout": f"key {made_up}", "stderr": "", "interrupted": False}, "cwd": str(root)})
    for g in hooks.get("PostToolUse", []):
        for h in g["hooks"] if g.get("matcher") in (None, "", "*") else []:
            if "secret_output_guard.py" in h.get("command", ""):
                with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                    said = subprocess.run(["/bin/sh", "-c", h["command"]], input=event, cwd=root, capture_output=True, text=True, timeout=60, env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)}).stdout
                    if "updatedToolOutput" in said and "HIDDEN" in said and made_up not in said:
                        return True
    return False


def run_doctor(folder: Path) -> int:
    """Check an installed folder: files, safety hooks, the skill finder, the owner profile and the connections."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    network._looked(root)      # the check runs the folder's own hooks and finder
    bad = 0

    def say(ok: bool, good: str, problem: str) -> None:
        nonlocal bad
        bad += not ok
        print(("  ok    " + good) if ok else ("  FIX   " + problem))

    record = _load_record(root)
    link = root / network.OWN / "bin/python3"
    say(link.exists(), "the hooks have a working Python", "the Python the safety hooks use is gone from this computer. From your clone run: python3 -m founder_harness update " + str(root))
    was = root / network.OWN / "root"      # where the folder was when it was last installed or updated
    moved = was.is_file() and was.read_text(encoding="utf-8").strip() != str(root)
    say(not moved, "the folder is where it was installed", "this folder moved since it was installed. The safety hooks still work, but schedules and some documents point at the old place. Run: .harness/bin/harness update .")
    gone = [rel for rel in record if not (root / rel).exists()]
    say(not gone, f"{len(record)} installed files are in place", f"{len(gone)} installed files are missing, for example {', '.join(gone[:3])}. Run update to restore them")
    waiting = [p for p in (root / PENDING).rglob("*") if p.is_file()] if (root / PENDING).is_dir() else []
    say(not waiting, "nothing is waiting to be merged", f"{len(waiting)} newer files wait in {PENDING}/. Ask your agent to merge them, then delete that folder")

    settings = root / ".claude/settings.json"
    try:
        hooks = json.loads(settings.read_text(encoding="utf-8")).get("hooks", {})
    except (OSError, ValueError):
        hooks = {}
    broken, ran = [], 0
    # Harmless commands every owner runs: a listing, a script, a settings change. A safety hook must let each through.
    for cmd in ("ls", "python3 x_System/Scripts/owner_settings.py name", "x_System/Scripts/harness owner time_zone=UTC", "cat x_System/Skills/comms/SKILL.md"):
        event = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(root)})
        for g in hooks.get("PreToolUse", []):
            if g.get("matcher") and "Bash" not in g["matcher"].split("|"):
                continue
            for h in g["hooks"]:
                ran += 1
                try:
                    done = subprocess.run(["/bin/sh", "-c", h["command"]], input=event, cwd=root, capture_output=True, text=True, timeout=60, env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)})
                    if done.returncode:
                        broken.append(f"{h['command']} (on: {cmd})")
                except (OSError, subprocess.TimeoutExpired):
                    broken.append(h["command"])
    ran //= 4
    say(ran > 0 and not broken, f"{ran} safety hooks let a harmless command through", f"safety hooks that fail or are not set up: {', '.join(broken[:3]) or settings}")

    for app, rel in (("Claude Code", ".claude/settings.json"), ("Codex", ".codex/hooks.json")):
        off = _guards_off(root, rel)
        say(not off, f"the safety hooks for {app} refuse what they should", f"in {rel} these safety checks are missing or let through what they should refuse: {', '.join(off)}. Ask your agent to compare that file with the one in the release (system/{rel} in your clone) and put them back")

    python = root / VENV
    lacking = _missing_packages(python) if python.exists() else ["everything"]
    say(not lacking, "the Python packages the scripts use are installed", "Python packages are missing (" + ", ".join(lacking[:4]) + "). Run: .harness/bin/harness setup")
    finder = subprocess.run([str(python) if python.exists() else sys.executable, "x_System/Assistant/bootstrap/resolver.py", "prepare me for a sales call"], cwd=root, capture_output=True, text=True, timeout=120)
    listed = _read_skills(root)      # an empty list is your choice
    absent = [x for x in listed or [] if not (root / "x_System/Skills" / x / "SKILL.md").is_file()]
    say(listed is not None and not absent, "the skill list matches what is installed", (f"the skill list names {len(absent)} skills that are not installed" if absent else "the skill list cannot be read") + ". Run: .harness/bin/harness setup")
    say(finder.returncode == 0, "the skill finder works", "the skill finder fails: " + ((finder.stderr.strip().splitlines() or ["no message"])[-1]) + ". Run: .harness/bin/harness setup")
    blank = [k for k, old in STAND_INS.items() if k == "work-email" and old not in _fills(root)]
    say(not blank, "your work email is filled in", "the files still use stand-ins for your " + " and ".join(blank) + ". Run: .harness/bin/harness fill")
    if _packs():
        owner = _owner_read(root / OWNER)
        unset = [k for k in ("name", "time_zone", "company") if not owner.get(k)]
        say(not unset, "your settings are filled in (owner.yaml)", "these settings are blank: " + ", ".join(unset) + ". Run: .harness/bin/harness owner name=YourName")
    if net := network.roster(root):
        me = network.my_name(root)
        say(me in net["computers"], f"this computer is {me}, one of {len(net['computers'])}", f"this computer ({me}) is not on the list of computers. Join it from your clone: python3 -m founder_harness join")
        say(network.SYNC in network.installed(root), "it syncs with the others", "it does not sync on its own. Run .harness/bin/harness network sync now and then, or join again without --no-auto-sync")
    mine = network.local(root)
    from . import subscriptions
    if subscriptions.managed(root):
        try:
            row, _, _ = next(subscriptions.ready(root))
            say(True, f"Next subscription for chat, workers and schedules: {row['name']}", "")
        except ValueError as exc:
            say(False, "", str(exc))
    else:
        ai, chosen = models.picked(root, mine)
        why = models.problem(root, mine, ai, network._job_env(root)) if ai else ""
        say(bool(ai) and not why, f"{_ai_name(root, ai)} runs this folder and its jobs" if chosen else f"{_ai_name(root, ai)} opens chats. Jobs choose automatically",
            f"{_ai_name(root, ai)} cannot run this folder: {why}. Or pick another: .harness/bin/harness model" if ai else "no AI app was found. Install one of " + ", ".join(a.label for a in models.APPS.values()) + ", then pick it: .harness/bin/harness model")
    files = root / "x_System/Attachments"
    linked = [p.name for p in files.iterdir() if p.is_symlink() and p.is_dir()] if files.is_dir() else []
    print("  ok    files saved under x_System/Attachments/" + ", ".join(linked) + " go to a folder you linked. The rest stay on this computer" if linked
          else "  note  files in x_System/Attachments stay on this computer: git leaves them out. " + ATTACHMENTS)
    user = root / "x_System/Assistant/USER.md"
    shipped = record.get("x_System/Assistant/USER.md")
    say(user.is_file() and _digest(user.read_bytes(), root) != shipped, "your profile is filled in", 'your profile is still blank. Tell your agent: "Interview me and fill in USER.md and SOUL.md."')
    print(f"\n{'Everything works.' if not bad else str(bad) + ' to fix.'} To connect Gmail and Calendar, or see whether they work: x_System/Skills/_setup_guides/google-workspace.md")
    return 1 if bad else 0


def run_schedules(folder: Path, show: str | None = None, enable: str | None = None, disable: str | None = None, commands: bool = False, on: str | None = None, now: str | None = None) -> int:
    """List the shipped schedules, print one, run one once, or turn one on or off, here or on the computers named. Nothing is on by default."""
    root = folder.expanduser().resolve()
    jobs = root / network.JOBS
    names = sorted(f.stem for f in jobs.glob("*.yaml"))
    if not names and not disable:      # a job that is on can be turned off, also when its file is gone
        raise ValueError(f"no schedules found in {jobs}. Pass --folder with the folder init created")
    if now:
        if now not in names:
            raise ValueError(f"no schedule named {now}")
        return network.run_now(root, now, commands)
    pick, where = show or enable or disable, [c.strip() for c in on.split(",") if c.strip()] if on else None
    if not pick:
        net, here = network.roster(root), network.installed(root)
        runs = {n: net["jobs"][n]["on"] for n in net["jobs"]} if net else {n: ["here"] for n in here}
        print(f"{len(names)} schedules, {sum(n in runs for n in names)} on:")
        first = [n for n in START_WITH if n in names]
        for title, group in (("Fit any company, start here", first), ("Examples from the original business, read before use", [n for n in names if n not in first])):
            print(f"\n{title}:")
            for n in group:
                print(f"  on   {n}" + (f" ({', then '.join(runs[n])})" if net else "") if n in runs else f"  off  {n}")
        return 0
    if pick not in names and not disable:
        raise ValueError(f"no schedule named {pick}")
    if enable:
        network.settle_login(root)
    if show:
        print((jobs / f"{pick}.yaml").read_text(encoding="utf-8"))
    elif disable:
        if pick not in {*names, *network.roster(root).get("jobs", {}), *network.local(root)["jobs"], *network.installed(root)}:
            raise ValueError(f"no schedule named {pick}, so nothing was turned off")
        if not (network.shared(root) and network.roster(root)):
            network.unassign(root, pick, where, _zone_of(root))
            print(f"{pick} is off")
            return 0
        network.may_change(root)
        said, left = [], None      # off means off everywhere: take in the newest list, change it, share it, and read it back
        for step in (lambda: network.sync(root, lambda: _zone_of(root)), lambda: network.unassign(root, pick, where, _zone_of(root)), lambda: network.sync(root, lambda: _zone_of(root))):
            try:
                said += step() or []
            except ValueError as exc:
                if where and "is not on" in str(exc):
                    raise
                said.append(str(exc))
        if (now := network._shared_roster(root)) is not None:
            left = [c for c in now.get("jobs", {}).get(pick, {}).get("on", []) if not where or c in where]
        if left == []:
            print(f"{pick} is off" + (f" on {', '.join(where)}" if where else "") + ". A computer that is running it right now finishes that run, and a listener stops within a few minutes")
            return 0
        here = pick in network.local(root)["jobs"]
        print((f"{pick} still runs on this computer. Taking it off {', '.join(where or ['the others'])} is not confirmed" if here else f"{pick} is off on this computer, but not confirmed for the others") + (f": {', '.join(left)} may still run it" if left else "") + ". Run this until it says shared: .harness/bin/harness network sync\n" + "\n".join(dict.fromkeys(said)))
        return 1
    else:
        together = network.shared(root) and bool(network.roster(root))
        if together:      # another computer may have given out this job a minute ago: two choices would leave one of them out
            for _ in range(6):
                if network.sync(root, lambda: _zone_of(root)) != ["a sync is already running"]:
                    break
                time.sleep(5)
            else:
                raise ValueError("a sync is still running. Try again in a minute")
        print(network.assign(root, pick, where, commands, _zone_of(root)) or f"{pick} is on")
        if together:
            try:
                for _ in range(6):
                    if network.sync(root, lambda: _zone_of(root)) != ["a sync is already running"]:
                        break
                    time.sleep(5)
                else:
                    raise ValueError("another sync is still running")
            except ValueError as exc:
                print(f"The other computers do not know this yet: {exc}. Run this until it says shared: .harness/bin/harness network sync")
        print(f"Turn it off with --disable {pick}")
        kept = network.local(root)["jobs"].get(pick, {}).get("commands")
        if kept and not commands:
            print(f"It may still run commands on this computer, as you allowed before. To take that away: --disable {pick}, then --enable {pick}")
        if not commands and not kept and not network.is_script(network.load_job(root, pick)):
            print("It can read and edit files in this folder. Most jobs also run scripts: add --allow-commands to let it.")
    return 0


def run_job(folder: Path, name: str) -> int:
    root = folder.expanduser().resolve()
    return network.run_job(root, name, _zone_of(root))


def run_network(folder: Path, action: str, value: str | None = None, name: str | None = None, labels: str | None = None, address: str | None = None, auto: bool = True, private: bool = False) -> int:
    """See and manage the computers that share this folder."""
    root = folder.expanduser().resolve()
    if not (root / RECORD).is_file():
        raise ValueError(f"{root} was not created by init. Pass --folder with the folder init created")
    zone, tags, code = _zone_of(root), [x.strip() for x in labels.split(",")] if labels is not None else None, 0
    if action in ("start", "set", "add", "remove") and not value:
        raise ValueError(f"network {action} needs " + ("the address of an empty private git repository" if action == "start" else "the name of a computer"))
    if action == "start":
        said = network.start(root, value, zone, name, tags, auto, private)
    elif action == "sync":
        said = network.sync(root, lambda: _zone_of(root))
    elif action == "review":
        said = network.review(root)
    elif action == "accept":
        said = network.sync(root, lambda: _zone_of(root), accept=True)
    elif action == "resolve":      # the same lines changed on two computers, and the drafts hold what you chose
        said = network.sync(root, lambda: _zone_of(root), resolve=True)
    elif action == "add":
        said = network.add(root, value, tags, address or "")
    elif action == "set":
        network.change(root, value, tags, address)
        said = ["Saved. The other computers see it at their next sync."]
    elif action == "remove":
        said = network.remove(root, value)
        if network.shared(root) and network.roster(root):      # out means out for everyone: share it and read it back
            why = ""
            try:
                network.sync(root, lambda: _zone_of(root))
            except ValueError as exc:
                why = f": {exc}"
            now = network._shared_roster(root)
            if now is None or value in now.get("computers", {}):
                said, code = [f"{value} is out of the list on this computer, but the others do not know it yet{why}. Until they do, {value} still counts as one of them. Run this until it says shared: .harness/bin/harness network sync", *said[1:]], 1
            else:
                said[0] = f"{value} is out of the network, and the shared list says so. From now on it cannot take a run, even if it is switched off today and comes back later."
    else:
        said, code = network.status(root)
    print("\n".join(said))
    return code


def _not_ours(root: Path, repo_root: Path = REPO_ROOT) -> list[str]:
    """Files in a joined folder that can run or steer an agent, and differ from what this computer's own release would install."""
    names = network._git(root, "ls-files", "-z").stdout.split("\0")
    # Settings are written into scripts, and some of those run while the clean copy is made. Only plain words go in.
    plain = lambda v: isinstance(v, (str, int)) and re.fullmatch(r"[\w .,&@+:/'-]{0,120}", str(v)) is not None
    there, filled = _owner_read(root / OWNER), _fills(root)
    owner = {k: v for k, v in there.items() if k in OWNER_ORDER and (k == "packs" and isinstance(v, list) and all(map(plain, v)) or plain(v))}
    fills = {k: v for k, v in filled.items() if k in STAND_INS.values() and plain(v)}
    odd_values = [f for f, was, kept in ((OWNER, there, owner), (FILLS, filled, fills)) if was != kept]
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp).resolve() / "clean"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            init_brain(clean, repo_root, owner=owner)
            if fills:
                put(clean, clean / FILLS, json.dumps(fills))
                init_brain(clean, repo_root, update=True)
        runs = lambda p: bool(p.stat().st_mode & 0o100)
        same = lambda n: (clean / n).is_file() and (root / n).is_file() and not (root / n).is_symlink() and runs(clean / n) == runs(root / n) and _digest((clean / n).read_bytes(), clean) == _digest((root / n).read_bytes(), root)
        odd = [n for n in names if n and network.guarded(n) and n not in (OWNER, FILLS, RECORD, network.RELEASE) and not same(n)]
        # A safety hook somebody deleted is a change too, and it is in no list of files.
        shipped = [p.relative_to(clean).as_posix() for p in clean.rglob("*") if p.is_file()]
        gone = sorted(n for n in shipped if network.guarded(n) and n.split("/")[0] not in network.APART and n not in (network.PRIVATE, OWNER, FILLS, RECORD, network.RELEASE) and not (root / n).exists())
        skipped = set(network._git(root, "check-ignore", "--no-index", "-z", "--stdin", data="\0".join(gone).encode()).stdout.split("\0")) if gone else set()
    return odd_values + odd + [f"{n} (missing here: your other computers do not have it)" for n in gone if n not in skipped or n.startswith((".claude/", ".codex/", "x_System/Scripts/"))]      # a safety file counts, whatever an ignore list says


def run_join(url: str, target: Path, repo_root: Path = REPO_ROOT, **choices) -> int:
    seen: list[str] = []
    root = network.join(url, target, _system_python(), check=lambda r: seen.extend(network.first_look(r, _not_ours(r, repo_root))), **choices)
    zone = _zone_of(root)
    print(f"This computer is in the network as {network.my_name(root)}. The folder is {root}")
    for line in seen:
        print("  " + line)
    if shown := [f"{k}: {', '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in _owner_read(root / OWNER).items() if k in OWNER_ORDER and v]:      # they decide accounts, times and where messages go
        print("  It uses the settings your other computers use. If one is not yours, stop and find out who changed it:")
        print("\n".join("    " + s for s in shown))
    if reach := network.local(root).get("addresses"):      # saying yes to a new one later is a step of its own
        print("  Agents here may reach your computers at: " + ", ".join(f"{n} ({a})" for n, a in sorted(reach.items())))
    unfinished = ""
    try:      # it has joined already: joining again would be refused, so a step that fails now is named and can be repeated
        for line in network.apply(root, zone) if choices.get("read_only") else network.sync(root, zone):
            print("  " + line)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        unfinished = str(exc)
        print(f"  It has joined, but one step is not done: {unfinished}\n  Fix that, then run this in the folder. Do not join again:\n    .harness/bin/harness network sync")
    print(f"\nNext:\n  cd {shlex.quote(str(root))}")
    if (network._own_dir(root) / "joined").is_file():
        print("  .harness/bin/harness network review   (what your other computers changed)\n  .harness/bin/harness network accept   (when you are happy with it)")
    print("  .harness/bin/harness setup            (adds the Python packages, on this computer only)")
    print("  .harness/bin/harness network          (every computer, what it runs and what needs you)")
    print(f"Keep {repo_root} on this computer: its jobs, sync and updates run from it.")
    print("Keys and sign-ins never travel with the folder. Connect on this computer only the accounts its jobs need.")
    return 1 if unfinished else 0
