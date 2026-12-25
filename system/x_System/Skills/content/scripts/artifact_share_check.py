#!/usr/bin/env python3
"""Sharing check for artifact-post images (content type spec:
x_System/Skills/marketing/create/reference/artifact-post.md).

An artifact image is a picture of a real company record. Once public it cannot be
pulled back, so this check fails closed:

1. OCR the image (tesseract) so every visible word is read.
2. Hard pattern screen: emails, phones, secrets, vault and private links,
   personal hosted pages, money and large internal numbers.
3. Two independent model judges read the OCR text plus the story line and veto
   anything private, customer-identifying or not public.

Exit 0 = pass, 1 = fail, 2 = held (could not check). Prints a JSON verdict.

Usage:
  python3 artifact_share_check.py <image> --story "one line on what it shows"
  python3 artifact_share_check.py <image> --story "..." --no-judge   # screen only, never a pass
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import importlib.util as _ilu
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[4]
_AF_PATH = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
SAMPLES = 2
TIMEOUT_SEC = 180

PATTERNS: list[tuple[str, str]] = [
    ("email address", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("phone number", r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)"),
    ("secret or token", r"(?i)\b(?:sk|pk|xox[abpr]|ghp|gho|AKIA)[-_A-Za-z0-9]{8,}|api[_ -]?key|password|bearer\s+[A-Za-z0-9]|harness-secret|keychain"),
    ("vault path or private link", r"(?i)x_System/|Efforts/|Atlas/|obsidian://|github\.com/your-github-user|/Users/\w+"),
    ("owner-pages link", r"(?i)owner-pages"),
    ("money amount", r"[$£€]\s?\d[\d,.]*\s?[kKmMbB]?"),
    ("internal metric word", r"(?i)\b(?:ARR|MRR|revenue|burn|runway|margin|valuation|headcount|churn)\b"),
    ("account or record id", r"(?i)\b(?:urn:li|sha[:\s]|account[_ ]?id|record[_ ]?id)\b"),
]


def ocr(image: Path) -> str:
    if not shutil.which("tesseract"):
        raise RuntimeError("tesseract not installed")
    r = subprocess.run(["tesseract", str(image), "-", "--psm", "3"], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"tesseract failed: {r.stderr.strip()[:200]}")
    return r.stdout


def screen(text: str) -> list[str]:
    """Privacy screen only. Naming YourProduct is never a reason to hold (rule product-zero-restrictions)."""
    hits = []
    for label, pat in PATTERNS:
        for m in re.finditer(pat, text):
            hits.append(f"{label}: {m.group(0).strip()[:60]}")
    return hits


def _prompt(text: str, story: str) -> str:
    return (
        "You are a strict sharing reviewer. the owner, a founder, wants to post an image of a real "
        "artifact from their own work publicly on LinkedIn. Showing how they run their company (their own rules, "
        "checklists, processes and how their AI agents work) is the intended point of the post, and their own "
        "name is fine. Below is every word OCR read from the image, plus one line on what it shows.\n"
        "Veto first. FAIL if the image text contains or reveals any of: a customer, prospect, investor, "
        "vendor, lawyer or other third party by name or identifiable detail; personal data about anyone; "
        "secrets, credentials, internal URLs, file paths, account or record ids; non-public business numbers "
        "(revenue, ARR, margins, burn, customer counts, headcount, pricing, deal values); unreleased product "
        "details; anything embarrassing or private. Ignore OCR noise. PASS only if a stranger could see every "
        "word with no harm to anyone.\n"
        'Reply with JSON only: {"verdict":"pass"|"fail","findings":["..."]}\n\n'
        f"STORY: {story}\n\nOCR TEXT:\n{text[:6000]}"
    )


def _parse(out: str) -> dict | None:
    for c in reversed(re.findall(r"\{.*\}", out or "", re.S)):
        try:
            obj = json.loads(c)
        except Exception:
            continue
        if isinstance(obj, dict) and "verdict" in obj:
            return obj
    return None


def _one(prompt: str) -> dict:
    try:
        return _one_inner(prompt)
    except Exception as e:  # a crash is "could not check", never a pass
        return {"error": f"judge crashed: {e}"}


def _one_inner(prompt: str) -> dict:
    spec = _ilu.spec_from_file_location("agent_failover", _AF_PATH)
    af = _ilu.module_from_spec(spec)
    spec.loader.exec_module(af)
    ok, out, err, agent = af.call_llm_with_failover(
        prompt,
        codex_extra_args=["--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
        timeout_sec=TIMEOUT_SEC,
        replay_safe=True,
    )
    if not ok:
        return {"error": f"backend failure: {err}", "agent": agent}
    v = _parse(out)
    return {"error": "unparseable judge output", "agent": agent} if v is None else {**v, "agent": agent}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--story", required=True)
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    img = Path(a.image)
    if not img.is_file() or img.stat().st_size == 0:
        print(json.dumps({"status": "held", "reason": "image missing or empty"}))
        return 2
    try:
        text = ocr(img)
    except Exception as e:
        print(json.dumps({"status": "held", "reason": f"OCR unavailable: {e}"}))
        return 2
    hits = screen(text)
    res: dict = {"image": str(img), "ocr_chars": len(text.strip()), "screen_hits": hits}
    if hits:
        res["status"] = "fail"
        print(json.dumps(res, indent=2))
        return 1
    if a.no_judge:
        res["status"] = "held"
        res["reason"] = "screen passed; judges not run, so not cleared"
        print(json.dumps(res, indent=2))
        return 2
    prompt = _prompt(text, a.story)
    with cf.ThreadPoolExecutor(max_workers=SAMPLES) as ex:
        samples = list(ex.map(lambda _: _one(prompt), range(SAMPLES)))
    answered = [s for s in samples if "error" not in s]
    res["judges"] = samples
    if any(str(s.get("verdict", "")).lower() != "pass" for s in answered):
        res["status"] = "fail"
        rc = 1
    elif len(answered) < SAMPLES:
        res["status"] = "held"
        res["reason"] = "a judge could not answer"
        rc = 2
    else:
        res["status"] = "pass"
        rc = 0
    print(json.dumps(res, indent=2))
    return rc


if __name__ == "__main__":
    sys.exit(main())
