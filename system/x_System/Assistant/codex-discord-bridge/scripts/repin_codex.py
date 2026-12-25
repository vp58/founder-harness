#!/usr/bin/env python3
"""Re-pin the installed Codex CLI for the bridge after an upgrade.

Computes the version, launcher and native binary hashes and the official
experimental schema bundle hash from the INSTALLED codex, and writes
codex_pins.json. It refuses (exit 2) when the ServerRequest method set
changed, or when a protocol method the bridge calls disappeared: those need
a human code review of appserver.py, not a re-pin.

Usage: python3 scripts/repin_codex.py [--codex /opt/homebrew/bin/codex] [--check]
  --check   report whether the installed codex matches the pins; write nothing.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from codex_discord_bridge import codex_auth  # noqa: E402

PINS = ROOT / "codex_discord_bridge" / "codex_pins.json"
BRIDGE_CLIENT_METHODS = {"thread/start", "thread/resume", "turn/start", "turn/steer", "turn/interrupt", "hooks/list"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codex", default="/opt/homebrew/bin/codex")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    codex = Path(a.codex)
    env = codex_auth.child_environment()
    version = subprocess.run([str(codex), "--version"], env=env, text=True, capture_output=True, timeout=15).stdout.strip()
    launcher = codex.resolve(strict=True)
    native = launcher.parents[1] / "node_modules/@openai/codex-darwin-arm64/vendor/aarch64-apple-darwin/bin/codex"
    with TemporaryDirectory(prefix="codex-schema-") as tmp:
        r = subprocess.run([str(codex), "app-server", "generate-json-schema", "--experimental", "--out", tmp],
                           env=env, text=True, capture_output=True, timeout=60)
        if r.returncode:
            print("schema generation failed:", r.stderr[-500:]); return 1
        root = Path(tmp)
        bundle = codex_auth._schema_bundle_hash(root)
        server = json.loads((root / "ServerRequest.json").read_text())
        client = json.loads((root / "ClientRequest.json").read_text())
    methods = set()
    for v in server.get("oneOf", []):
        methods.update(v.get("properties", {}).get("method", {}).get("enum", []))
    client_methods = set()
    for v in client.get("oneOf", []):
        client_methods.update(v.get("properties", {}).get("method", {}).get("enum", []))
    new = {
        "version": version, "launcher_realpath": str(launcher), "launcher_sha256": sha(launcher),
        "native_realpath": str(native), "native_sha256": sha(native), "schema_bundle_sha256": bundle,
    }
    old = json.loads(PINS.read_text())
    same = all(old.get(k) == v for k, v in new.items())
    print(json.dumps({"installed": version, "pinned": old.get("version"), "matches_pins": same}))
    if a.check:
        return 0 if same else 3
    if methods != codex_auth.EXPECTED_SERVER_REQUEST_METHODS:
        print("REFUSED: ServerRequest methods changed; review appserver.py first.",
              "added", sorted(methods - codex_auth.EXPECTED_SERVER_REQUEST_METHODS),
              "removed", sorted(codex_auth.EXPECTED_SERVER_REQUEST_METHODS - methods))
        return 2
    missing = BRIDGE_CLIENT_METHODS - client_methods
    if missing:
        print("REFUSED: client methods the bridge calls are gone:", sorted(missing)); return 2
    if same:
        print("already pinned"); return 0
    new["reviewed_at"] = datetime.date.today().isoformat()
    new["review_note"] = f"Re-pinned from {old.get('version')} by repin_codex.py; ServerRequest set and bridge client methods unchanged."
    PINS.write_text(json.dumps(new, indent=2) + "\n")
    print("pins updated:", old.get("version"), "->", version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
