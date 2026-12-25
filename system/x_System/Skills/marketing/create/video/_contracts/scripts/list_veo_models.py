#!/usr/bin/env python3
"""List Veo / Omni video model ids visible on the Gemini API key. LIST ONLY.

Does not generate video, does not start a paid predictLongRunning job.
Intended to run on a machine where get-secret.sh can read the Gemini API key.

usage: python3 list_veo_models.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

BASE = "https://generativelanguage.googleapis.com/v1beta"
INTERESTING = ("veo", "omni", "video")


def load_key() -> str:
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Scripts/get-secret.sh", "gemini-api-key"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    key = proc.stdout.strip()
    if not key or proc.returncode != 0:
        print(
            "ERROR: could not read the Gemini API key from the keychain. "
            "Run this on the configured machine. Do not paste the key into chat.",
            file=sys.stderr,
        )
        sys.exit(1)
    return key


def main() -> int:
    key = load_key()
    url = f"{BASE}/models"
    req = urllib.request.Request(url, headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:500]
        print(f"HTTP {e.code} listing models: {body}", file=sys.stderr)
        return 2
    models = data.get("models") or data.get("data") or []
    hits = []
    for m in models:
        name = m.get("name") or m.get("id") or ""
        short = name.split("/")[-1]
        blob = json.dumps(m).lower()
        if any(token in blob for token in INTERESTING):
            hits.append(short)
    print("Interesting model ids (name contains veo, omni, or video):")
    if not hits:
        print("(none)")
    else:
        for h in sorted(set(hits)):
            print(h)
    print()
    print("Known shut-down Gemini API preview ids (do not use):")
    print("veo-3.1-generate-preview")
    print("veo-3.1-fast-generate-preview")
    print("veo-3.1-lite-generate-preview")
    print()
    print("Documented replacements (may or may not appear above):")
    print("gemini-omni-1.2-flash  (Gemini API migration target)")
    print("veo-3.1-generate-001, veo-3.1-fast-generate-001, veo-3.1-lite-generate-001")
    print("(those three are documented on Gemini Enterprise Agent Platform)")
    print()
    print("This run did not generate a video.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
