#!/usr/bin/env python3
"""Human body-integrity QA gate (post-generation vision judge, hero and inline).

Added after a competitor-comparison page shipped a YourCompany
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
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

BODY_QA_PROVIDER = os.environ.get("YOURCO_BODY_QA_PROVIDER", "claude")  # claude | openai
BODY_QA_MODEL = os.environ.get("YOURCO_BODY_QA_MODEL", "sonnet" if BODY_QA_PROVIDER == "claude" else "gpt-4.1")
# Calibration on a 7-image comparison-page test set: Claude sonnet and
# opus both flagged the orphan pen hand and passed the 6 clean images. gpt-4o and
# gpt-4o-mini missed it every time; gpt-4.1 caught it 1 run in 3. Gemini returned 402.
SECRET_SCRIPT = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"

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


def _fetch_openai_key() -> str:
    proc = subprocess.run([SECRET_SCRIPT, "openai-api-key"], capture_output=True,
                          text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            f"get-secret.sh failed for openai-api-key: {proc.stderr.strip() or 'empty output'}")
    return proc.stdout.strip()


def _ask(image_path: Path, api_key: str, model: str | None = None) -> dict:
    import urllib.error
    import urllib.request

    mime = "image/webp" if image_path.suffix.lower() == ".webp" else (
        "image/jpeg" if image_path.suffix.lower() in (".jpg", ".jpeg") else "image/png")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    body = json.dumps({
        "model": model or BODY_QA_MODEL,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": JUDGE_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}", "detail": "high"}},
        ]}],
        "response_format": {"type": "json_object"},
        "temperature": 0.0,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"OpenAI HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"OpenAI request failed: {exc}") from exc
    try:
        return json.loads(payload["choices"][0]["message"]["content"])
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"OpenAI response malformed: {payload!r}") from exc


def _ask_claude(image_path: Path) -> dict:
    import re
    import shutil
    claude = shutil.which("claude") or "__HOME__/.local/bin/claude"
    prompt = (f"Use the Read tool to open the image at {image_path.resolve()}, then answer. "
              + JUDGE_PROMPT)
    try:
        proc = subprocess.run(
            [claude, "-p", "--model", BODY_QA_MODEL, "--allowedTools", "Read",
             "--output-format", "text", prompt],
            capture_output=True, text=True, timeout=300, cwd=str(image_path.resolve().parent))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"claude judge failed to run: {exc}") from exc
    out = proc.stdout or ""
    blocks = re.findall(r"\{.*\}", out, flags=re.S)
    for blob in reversed(blocks):
        try:
            v = json.loads(blob)
            if isinstance(v, dict) and "ok" in v:
                return v
        except json.JSONDecodeError:
            continue
    raise RuntimeError(f"claude judge returned no JSON verdict (rc={proc.returncode}): {out[-300:]!r}")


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


def _is_claude_capacity_error(exc: RuntimeError) -> bool:
    """Return true only for explicit Claude quota/capacity failures."""
    message = str(exc).lower()
    return any(marker in message for marker in (
        "quota limit",
        "usage limit",
        "rate limit",
        "capacity limit",
    ))


def _judge_with_openai_fallback(image_path: Path, reason: RuntimeError) -> tuple[bool, dict]:
    """Blocked: primary provider quota never fails over to a secondary API.

    Failover-guard policy: never automatically switch to a
    secondary paid API for automation. Fail closed and alert the error channel.
    """
    import sys as _sys
    _sys.path.insert(0, str(Path(SECRET_SCRIPT).parent))
    from consumption_guard import ConsumptionSwitchBlocked, block
    try:
        block("body-integrity QA", "Claude", "OpenAI API",
              f"Claude hit a capacity limit: {reason}")
    except ConsumptionSwitchBlocked as exc:
        raise RuntimeError(str(exc)) from reason
    api_key = _fetch_openai_key()
    verdicts = []
    for _run in range(3):
        last_exc = None
        for _attempt in range(3):
            try:
                verdicts.append(_ask(image_path, api_key, model="gpt-4.1"))
                last_exc = None
                break
            except RuntimeError as exc:
                last_exc = exc
        if last_exc is not None:
            raise last_exc
    detail = {
        "provider": "openai-fallback",
        "model": "gpt-4.1",
        "fallback_reason": str(reason),
        "runs": len(verdicts),
    }
    for verdict in verdicts:
        if not _verdict_ok(verdict):
            return False, {**detail, "failed_verdict": verdict}
    return True, {**detail, "verdict": verdicts[0]}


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
    key = _fetch_openai_key() if BODY_QA_PROVIDER == "openai" else ""
    verdicts = []
    for _ in range(max(1, runs)):
        last_exc = None
        for _attempt in range(3):  # the model occasionally refuses a person image; retry
            try:
                verdicts.append(_ask_claude(p) if BODY_QA_PROVIDER == "claude" else _ask(p, key))
                last_exc = None
                break
            except RuntimeError as exc:
                last_exc = exc
        if last_exc is not None:
            if BODY_QA_PROVIDER == "claude" and _is_claude_capacity_error(last_exc):
                return _judge_with_openai_fallback(p, last_exc)
            raise last_exc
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
