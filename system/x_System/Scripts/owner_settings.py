#!/usr/bin/env python3
"""The owner's settings (x_System/Assistant/owner.yaml), for every script that needs a personal choice.

Standard library only, so any script or hook can import it. Usage from a script anywhere in the folder:

    import sys; from pathlib import Path
    sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
    import owner_settings as owner
    owner.get("time_zone")

An empty value means the owner has not chosen. Callers skip the check that needs it rather than guess.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

DEFAULTS = {
    "name": "", "sign_off": "", "signature_title": "", "time_zone": "", "time_label": "",
    "work_hours": "", "work_email": "", "personal_email": "", "company": "", "product": "",
    "domain": "", "approval": "chat", "approver_id": "", "discord_server": "", "slack_user_id": "", "assistant": "", "packs": [],
}


def home() -> Path:
    env = os.environ.get("HARNESS_HOME")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    return next((p for p in here.parents if (p / "x_System/Assistant").is_dir()), here.parents[2])


def path() -> Path:
    return home() / "x_System/Assistant/owner.yaml"


def _value(raw: str):
    if raw.strip().startswith('"'):      # written by the installer: a # inside the quotes is part of the value
        try:
            return json.JSONDecoder().raw_decode(raw.strip())[0]
        except ValueError:
            pass
    raw = raw.split(" #", 1)[0].strip()
    if raw.startswith("[") and raw.endswith("]"):
        return [x.strip().strip("'\"") for x in raw[1:-1].split(",") if x.strip()]
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "'\"":
        return raw[1:-1]
    return raw


def load() -> dict:
    out = dict(DEFAULTS)
    try:
        text = path().read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m:
            out[m.group(1)] = _value(m.group(2))
    return out


def get(key: str, default=None):
    val = load().get(key, DEFAULTS.get(key))
    return default if val in ("", None, []) and default is not None else val


def time_zone() -> str:
    """The owner's IANA time zone, else this computer's, else UTC."""
    zone = get("time_zone") or os.environ.get("TZ", "")
    if not zone:
        zone = os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]
    return zone or "UTC"


def time_label() -> str:
    """How times are labelled, such as CET. Blank means the time zone's own abbreviation for today (CET or CEST)."""
    if get("time_label"):
        return get("time_label")
    try:
        import datetime as _dt
        from zoneinfo import ZoneInfo
        return _dt.datetime.now(ZoneInfo(time_zone())).strftime("%Z")
    except Exception:
        return ""


def sign_offs() -> list[str]:
    """Accepted closing words, such as ["Thanks,", "Cheers,"]. Several may be given, separated by |."""
    raw = get("sign_off") or ""
    return [s.strip() for s in raw.split("|") if s.strip()]


def signoff_pattern() -> str | None:
    """A regex for the closing block (sign-off line then the owner's name), or None when no name is set."""
    name, words = get("name"), sign_offs()
    if not name or not words:
        return None
    return r"\n(" + "|".join(re.escape(w) for w in words) + r")\s*\n" + re.escape(name) + r"\b"


def packs() -> list[str]:
    val = get("packs")
    return val if isinstance(val, list) else [v for v in str(val or "").split(",") if v.strip()]


def service(name: str) -> str:
    """What this computer's own scheduler calls one of this folder's jobs, or "" when the job is not scheduled here
    (never turned on, on another of your computers, or a computer that uses cron)."""
    import plistlib
    here = home().resolve()
    for f in sorted((Path.home() / "Library/LaunchAgents").glob(f"com.harness.*.{name}.plist")):
        try:
            spec = plistlib.loads(f.read_bytes())
            if Path(spec["WorkingDirectory"]).resolve() == here:
                return spec["Label"]
        except Exception:      # a file nobody can read names no job of ours
            continue
    return ""


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "service":
        print(service(sys.argv[2]))
    elif len(sys.argv) > 1:
        print(get(sys.argv[1]) or "")
    else:
        print(json.dumps(load(), indent=1))
