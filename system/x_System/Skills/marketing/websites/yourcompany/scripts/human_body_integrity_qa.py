#!/usr/bin/env python3
"""Human body-integrity QA gate (post-generation vision judge, hero and inline).

Added after a published comparison page shipped a YourCompany
inline image where the woman held a folder with both hands while a THIRD,
disembodied hand holding a pen floated out from behind the product card.
It passed the self-graded 22-criterion QA and hero_hand_qa.py (score 5/5),
because hero_hand_qa.py only judges finger shape, not whether every hand is
attached to an arm and shoulder of a visible body.

This judge forces the model to trace every visible hand back to a body,
then counts hands and arms per person. Any orphan hand or arm, or a person
with more than two hands or arms, is a hard FAIL.

Usage (CLI):
    python3 human_body_integrity_qa.py --image /path/image.png [--json]
    exit 0 = body intact (or no person), 1 = broken, 2 = judge unreachable

Importable:
    from human_body_integrity_qa import judge_body
    ok, verdict = judge_body("/path/image.png")   # raises RuntimeError on judge failure

No silent bypass. YOURCO_SKIP_BODY_CHECK=1 is honoured only with a non-empty
YOURCO_SKIP_BODY_CHECK_REASON, and the reason is returned so callers log it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BODY_QA_PROVIDER = "subscription-router"
BODY_QA_MODEL = "subscription vision"
# Calibration on a 7-image test set (1 defective, 6 clean): Claude sonnet and
# opus both flagged the orphan pen hand and passed the 6 clean images. gpt-4o and
# gpt-4o-mini missed it every time; gpt-4.1 caught it 1 run in 3. Gemini returned 402.


JUDGE_PROMPT = (
    "You are a strict QA inspector for AI-generated marketing images. Check ONLY "
    "human body integrity. Ignore UI text, layout, colors and style.\n\n"
    "Step 1. List every person (a person may be partly cropped by the frame edge).\n"
    "Step 2. List EVERY visible human hand and EVERY visible forearm or arm in the "
    "image, including small ones, hands holding pens or devices, and hands or arms "
    "that appear from behind or in front of a screen, card, panel or object.\n"
    "Step 3. For each hand, trace it along its arm to a shoulder. Say which person "
    "it belongs to and whether the full path wrist to forearm to upper arm to "
    "shoulder is plausibly connected and visible (it may pass behind an object only "
    "if it re-emerges on a straight, anatomically possible line to that person's "
    "shoulder). A hand whose arm fades out, smears, ends at an object edge, or "
    "starts from a UI card or empty space is ORPHANED.\n"
    "Step 4. Count hands and arms per person. More than two is a defect.\n\n"
    "Defects: orphaned or floating hand or arm; extra hand or arm; a person holding "
    "something with both hands while another hand of theirs points or writes; a "
    "limb merging into a prop or UI; a smeared or melted limb.\n\n"
    "Respond with ONLY JSON: {\"people\": <int>, \"hands\": [{\"where\": \"...\", "
    "\"belongs_to\": \"person N or none\", \"connected_to_shoulder\": true|false}], "
    "\"max_hands_per_person\": <int>, \"orphan_limbs\": <int>, "
    "\"ok\": true|false, \"reason\": \"<one sentence>\"}. ok is false if any hand "
    "is not connected, orphan_limbs > 0, or max_hands_per_person > 2."
)


def _verdict_ok(v: dict) -> bool:
    hands = v.get("hands") or []
    if any(h.get("connected_to_shoulder") is False for h in hands if isinstance(h, dict)):
        return False
    if any(str(h.get("belongs_to", "")).strip().lower() in ("none", "") for h in hands if isinstance(h, dict)):
        return False
    try:
        if int(v.get("orphan_limbs", 0)) > 0 or int(v.get("max_hands_per_person", 0)) > 2:
            return False
    except (TypeError, ValueError):
        return False
    return bool(v.get("ok", False))


def judge_body(image_path: str, runs: int = 1) -> tuple[bool, dict]:
    """Run the judge `runs` times. Any FAIL fails (conservative). Raises on judge failure."""
    if os.environ.get("YOURCO_SKIP_BODY_CHECK") == "1":
        reason = os.environ.get("YOURCO_SKIP_BODY_CHECK_REASON", "").strip()
        if not reason:
            raise RuntimeError("YOURCO_SKIP_BODY_CHECK=1 requires YOURCO_SKIP_BODY_CHECK_REASON")
        return True, {"skipped": True, "reason": reason}
    p = Path(image_path)
    if not p.exists():
        raise RuntimeError(f"image not found: {image_path}")
    sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "Scripts"))
    from subscription_vision import ask_json
    verdicts = []
    for _ in range(max(1, runs)):
        verdict = ask_json(JUDGE_PROMPT, [p], need=("ok", "hands", "orphan_limbs", "max_hands_per_person"),
                           timeout=300, job="body-integrity-qa")
        if type(verdict["ok"]) is not bool or not isinstance(verdict["hands"], list):
            raise RuntimeError("Malformed subscription verdict")
        verdicts.append(verdict)
    for v in verdicts:
        if not _verdict_ok(v):
            return False, {"provider": BODY_QA_PROVIDER, "model": BODY_QA_MODEL, "failed_verdict": v, "runs": len(verdicts)}
    return True, {"provider": BODY_QA_PROVIDER, "model": BODY_QA_MODEL, "verdict": verdicts[0], "runs": len(verdicts)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Human body-integrity QA gate")
    ap.add_argument("--image", required=True)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    try:
        ok, detail = judge_body(args.image, runs=args.runs)
    except RuntimeError as exc:
        print(f"BODY_QA ERROR: {exc}", file=sys.stderr)
        return 2
    out = {"ok": ok, **detail}
    print(json.dumps(out) if args.json else f"BODY_QA: ok={ok} {json.dumps(detail)[:400]}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
