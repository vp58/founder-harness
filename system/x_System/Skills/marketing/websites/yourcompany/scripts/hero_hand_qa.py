#!/usr/bin/env python3
"""Hero hand-anatomy QA gate (post-generation vision judge).

Check hero images before publication for malformed hands, including a
hand with fingers fused into a claw or merging into a robot-arm joint. That
defect passed all 36 deterministic verifier checks because none of them read
finger anatomy. This check looks at the finished
picture and rejects anatomically broken hands so the pipeline regenerates.

Usage (CLI):
    python3 hero_hand_qa.py --image /tmp/hero_b1_xxx.png
    exit 0 = hands OK (or no assessable hands); exit 1 = broken hands

Importable:
    from hero_hand_qa import judge_hands
    score, reason = judge_hands("/path/to/image.png")  # raises on judge failure

Escape hatch: YOURCO_SKIP_HAND_CHECK=1 bypasses the gate (offline runs / tests).



"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HAND_MIN_SCORE = 3  # reject scores 1 and 2 (clearly malformed); 3+ is acceptable

JUDGE_PROMPT = (
    "You are inspecting one AI-generated image for HUMAN HAND / FINGER defects only. "
    "Ignore everything else (composition, background, objects, faces, text).\n\n"
    "Look at every visible human hand. Judge anatomical correctness:\n"
    "  - correct, plausible hands (including a natural open palm, a relaxed hand at "
    "the side, or a hand resting flat on a surface) are GOOD\n"
    "  - BROKEN means: wrong number of fingers, fused or merged fingers, a melted or "
    "smeared hand, fingers blending into an object, extra or missing fingers, a "
    "claw-like or boneless deformation, or two hands tangled into one mass\n\n"
    "Special cases that are NOT defects (score 5): no hands visible at all; hands "
    "hidden behind the back, in pockets, or cropped out of frame; a hand whose "
    "fingers are simply held together in a clean mitten-like open-palm gesture as "
    "long as the silhouette is natural.\n\n"
    "Scoring rubric (be calibrated, not trigger-happy):\n"
    "  5 = hands clearly natural, OR no assessable hands\n"
    "  4 = minor softness at the fingertips but the hand is plausible\n"
    "  3 = somewhat soft or ambiguous but not clearly broken\n"
    "  2 = a noticeable deformity (e.g. fused fingers, wrong finger count)\n"
    "  1 = grossly malformed or melting hand\n\n"
    'Respond with ONLY a JSON object: {"score": <int 1-5>, "reason": "<one short '
    'sentence naming the specific hand issue, or \'natural hands\' / \'no assessable '
    'hands\'>"}'
)


def judge_hands(image_path: str) -> tuple[int, str]:
    """Return (score 1-5, reason). Raises RuntimeError on any judge failure."""
    sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
    from subscription_vision import ask_json
    verdict = ask_json(JUDGE_PROMPT, [image_path], need=("score", "reason"), job="hero-hand-qa")
    try:
        score = int(verdict["score"])
    except (ValueError, TypeError) as exc:
        raise RuntimeError(f"judge response malformed: {verdict!r}") from exc
    if score < 1 or score > 5:
        raise RuntimeError(f"judge returned out-of-range score {score}")
    return score, str(verdict["reason"]).strip()


def passes(image_path: str) -> tuple[bool, int, str]:
    """Convenience wrapper. Honors YOURCO_SKIP_HAND_CHECK. Returns (ok, score, reason)."""
    if os.environ.get("YOURCO_SKIP_HAND_CHECK") == "1":
        return True, 5, "skipped via YOURCO_SKIP_HAND_CHECK"
    score, reason = judge_hands(image_path)
    return score >= HAND_MIN_SCORE, score, reason


def main() -> int:
    ap = argparse.ArgumentParser(description="Hero hand-anatomy QA gate")
    ap.add_argument("--image", required=True)
    ap.add_argument("--json", action="store_true", help="print JSON verdict")
    args = ap.parse_args()
    try:
        ok, score, reason = passes(args.image)
    except RuntimeError as exc:
        print(f"HAND_QA ERROR: {exc}", file=sys.stderr)
        return 2  # judge unreachable: distinct from a clean reject
    verdict = {"score": score, "reason": reason, "ok": ok, "min": HAND_MIN_SCORE}
    if args.json:
        print(json.dumps(verdict))
    else:
        print(f"HAND_QA: score={score}/5 ok={ok} reason={reason!r}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
