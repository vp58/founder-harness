#!/usr/bin/env python3
"""Which computers share this folder, for any script that needs to know. With one computer it answers just that one.

    import sys; from pathlib import Path
    sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
    import network
    network.this()                      # "studio"
    network.with_label("render")        # ["server-1", "server-2"]
    network.address("server-1")         # "maya@server-1.example", or "" when agents may not reach it

The list is x_System/Assistant/network.json. Change it with: x_System/Scripts/harness network
Never write a computer's name or address into a script or a skill. Give the computer a label and ask for the label.
"""
from __future__ import annotations

import hashlib
import json
import re
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner_settings as owner  # noqa: E402


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _own() -> dict:
    """What this computer keeps for itself, outside the shared folder."""
    root = owner.home().resolve()
    return _json(Path.home() / ".config/founder-harness" / hashlib.sha256(str(root).encode()).hexdigest()[:8] / "computer.json")


def this() -> str:
    """This computer's name in the list, or its host name when there is no list."""
    host = re.sub(r"[^a-z0-9]+", "-", socket.gethostname().split(".")[0].lower()).strip("-")[:31]
    return _own().get("computer") or host or "this-computer"


def computers() -> dict[str, dict]:
    """Every computer in the list. An address another computer gave or changed is left out until the owner says yes to it here."""
    agreed, ids = _own().get("addresses") or {}, _own().get("address_ids") or {}
    listed = _json(owner.home() / "x_System/Assistant/network.json").get("computers") or {}
    out = {n: {"os": c.get("os", ""), "labels": list(c.get("labels") or []), "address": c.get("address") if c.get("address") and agreed.get(n) == c["address"] and ids.get(n, c.get("id")) == c.get("id") else ""} for n, c in listed.items()}
    return out or {this(): {"os": "mac" if sys.platform == "darwin" else "linux", "labels": [], "address": ""}}


def with_label(label: str) -> list[str]:
    return [n for n, c in computers().items() if label in c["labels"]]


def address(name: str) -> str:
    return computers().get(name, {}).get("address", "")


def is_this(name: str) -> bool:
    return name == this()


if __name__ == "__main__":
    me = this()
    for name, c in computers().items():
        print(name + (" (this one)" if name == me else "") + ": " + ", ".join(filter(None, [c["os"], *c["labels"], c["address"]])))
