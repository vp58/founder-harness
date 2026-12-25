#!/usr/bin/env python3
"""
astra_review.py - design-model review of a finished hero image (standard step).

Incident: a reviewer noticed that a held object in a hero image was backwards,
and asked whether the design-model review had run. The scene judge passed a tablet whose screen faced
the viewer while YourProduct was meant to read it. The design reviewer (a design model on the
model subscription) had reviewed only the page layout, never the image.

Every hero image (site pages, blog heroes, ad keyframes) now gets this review
after the scene judge passes and BEFORE it ships. Astra looks for physical and
logical errors a person would spot: held-object orientation, paws, reversed or
readable text, perspective, scale, construction (fences, gates, furniture),
floating or intersecting objects.

Runs on the Codex subscription only, behind codex_allowance.py (never an API
key, never credits). Fails closed: no verdict means not approved.

Usage:
  astra_review.py IMAGE [--context "what the image is for"] [--compare OLD.png]
Exit: 0 ship, 2 blocker found, 3 could not review.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
ALLOWANCE = VAULT / "x_System/Assistant/scripts/codex_allowance.py"

PROMPT = """You are Astra, design lead for product.example. Review the attached image as a strict art director before it ships.
Context: {context}
Find every PHYSICAL and LOGICAL error a person would spot: orientation of held objects (a screen, clipboard, sign or book must face whoever reads it), how paws grip things, paw count and shape (YourProduct has round paw-hands, never human fingers, always upright on two legs), readable, mirrored or reversed text or marks, perspective, scale, shadows, things floating or intersecting, construction that cannot work (a fence with a way around it, a gate that cannot open, impossible furniture), badges or seals implying a certification, anything else odd.
Do not edit any files. Reply with JSON only:
{{"defects": [{{"severity": "blocker|minor", "what": "..."}}], "ship": true|false, "reason": "one sentence"}}"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--context", default="hero illustration for a product.example page")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args()
    img = Path(a.image).resolve()
    if not img.exists():
        print(json.dumps({"ship": False, "error": f"missing image {img}"}))
        sys.exit(3)
    chk = subprocess.run([sys.executable, str(ALLOWANCE), "check"], capture_output=True, text=True)
    try:
        if json.loads(chk.stdout.strip().splitlines()[-1]).get("blocked"):
            print(json.dumps({"ship": False, "error": "Codex allowance used up; waiting for reset, no credits"}))
            sys.exit(3)
    except Exception:  # noqa: BLE001
        print(json.dumps({"ship": False, "error": f"allowance check unreadable: {chk.stdout[-200:]}"}))
        sys.exit(3)
    env = {k: v for k, v in os.environ.items() if k != "OPENAI_API_KEY"}
    proc = subprocess.run(
        ["__HARNESS_HOME__/x_System/Assistant/scripts/agents/codex-worker-exec.sh", "exec", "--model", "gpt-6.3-astra", "-c", "model_reasoning_effort=high",
         "-c", "approval_policy=never", "--sandbox", "read-only", "--skip-git-repo-check",
         "-i", str(img), "-"],
        input=PROMPT.format(context=a.context), capture_output=True, text=True,
        timeout=a.timeout, env=env, cwd=str(img.parent))
    out = proc.stdout or ""
    for blob in reversed(re.findall(r"\{.*\}", out, flags=re.S)):
        try:
            v = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if isinstance(v, dict) and "ship" in v:
            blockers = [d for d in v.get("defects", []) if d.get("severity") == "blocker"]
            v["ship"] = bool(v.get("ship")) and not blockers
            print(json.dumps(v, indent=2))
            sys.exit(0 if v["ship"] else 2)
    print(json.dumps({"ship": False, "error": f"no verdict (rc={proc.returncode}): {(out or proc.stderr)[-300:]}"}))
    sys.exit(3)


if __name__ == "__main__":
    main()
