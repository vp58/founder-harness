#!/usr/bin/env python3
"""On-screen URL QA gate for YourCompany videos.

Why this exists: brand consistency requires every video about YourCompany to display
the website URL in the exact theme format. Every on-screen appearance of the YourCompany
website (end cards, CTAs, captions, lower thirds) must read exactly "company.example". Never "company.example"
bare, never "https://company.example", never "YourCompany.com". This is an ON-SCREEN TEXT rule only. Spoken
voiceover keeps saying "company dot example" naturally (script-writing-system.md); this gate does not touch
voiceover lines.

How it works (static source lint, no render, no browser)
  1. Scans studio kit JS (label()/url variable/on-screen span literals) for the exact string "company.example"
     used as on-screen text. A bare "company.example" or "https://company.example" or "YourCompany.com" literal in
     one of these on-screen contexts is an error. "company.example" is the only pass.
  2. Scans STORYBOARD.md / CLAIMS.md / BRIEF.md `on_screen_text:` lines (and any line containing
     "end card" or "End card") for the same three wrong forms. Lines that are clearly voiceover
     (`voiceover:`) are skipped even if they contain "company.example", since the spoken form is intentionally
     different from the on-screen form.

Exit code 0 = pass (no wrong on-screen URL forms found), 1 = findings (fail-closed), 2 = tool error.

Usage:
  onscreen_url_qa.py <project-dir-or-file> [<project-dir-or-file> ...] [--dry-run] [--json-out report.json]

--dry-run is accepted as a no-op flag (this gate never renders or writes to project files; it only reads
source and reports), kept for parity with the other QA gates' CLI shape.
"""
import argparse
import json
import os
import re
import sys

WRONG_FORMS = [
    (re.compile(r'(?<!www\.)\bcompany\.example\b'), "company.example"),
    (re.compile(r'https?://(?:www\.)?company\.example'), "https://company.example"),
    (re.compile(r'YourCompany\.com', re.IGNORECASE), "YourCompany.com"),
]
CORRECT = "company.example"

JS_ONSCREEN_HINTS = re.compile(
    r'label\(|url\s*=|url6|urlBox|split\(""\)\.forEach|on_?screen', re.IGNORECASE
)

# Include .html files to catch end-card labels hardcoded as "company.example" in
# src/template.html files.
CODE_EXT = {".js", ".html"}
DOC_EXT = {".md"}


def find_wrong(text):
    hits = []
    for rx, name in WRONG_FORMS:
        for m in rx.finditer(text):
            # skip if this exact match is actually part of the correct form already caught by lookbehind
            hits.append((m.start(), name, m.group(0)))
    return hits


REDUNDANT_DOMAIN_LABEL = re.compile(r'label\([^,]+,\s*"(?:www\.)?company\.example"')
LOGO_HINT = re.compile(r'yourco-logo|IMG\s*\+\s*"yourco-logo', re.IGNORECASE)


def scan_js(path):
    findings = []
    with open(path, "r", errors="replace") as f:
        lines = f.readlines()
    full_text = "".join(lines)
    has_logo = bool(LOGO_HINT.search(full_text))
    for i, line in enumerate(lines, 1):
        if "company.example" not in line.lower() and "yourcompany.com" not in line.lower():
            continue
        # only care about literal on-screen text assignments/calls, not comments about the product/company
        if not JS_ONSCREEN_HINTS.search(line) and '"' not in line and "'" not in line:
            continue
        for start, name, matched in find_wrong(line):
            if CORRECT in line[max(0, start - 4):start + len(matched) + 4]:
                continue
            findings.append({
                "file": path, "line": i, "form": name, "text": line.strip()
            })
        # Redundant-domain-next-to-logo rule (P0): a typed domain label is a defect
        # in any file that also renders the logo mark, since the logo already carries the domain.
        if has_logo and REDUNDANT_DOMAIN_LABEL.search(line):
            findings.append({
                "file": path, "line": i, "form": "redundant domain label next to logo",
                "text": line.strip()
            })
    return findings


def scan_md(path):
    findings = []
    with open(path, "r", errors="replace") as f:
        lines = f.readlines()
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        low = stripped.lower()
        if low.startswith("voiceover:") or low.startswith("- voiceover:"):
            continue  # spoken form is intentionally different, never flagged
        is_onscreen_context = "on_screen_text" in low or "on_screen text" in low
        if not is_onscreen_context:
            continue
        if "company.example" not in low and "yourcompany.com" not in low:
            continue
        for start, name, matched in find_wrong(stripped):
            if CORRECT in stripped[max(0, start - 4):start + len(matched) + 4]:
                continue
            findings.append({
                "file": path, "line": i, "form": name, "text": stripped
            })
    return findings


def scan_target(target):
    findings = []
    if os.path.isfile(target):
        ext = os.path.splitext(target)[1]
        if ext in CODE_EXT:
            findings += scan_js(target)
        elif ext in DOC_EXT:
            findings += scan_md(target)
        return findings
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "capture", "capture-tpl-agent",
                                                 "capture-tpl-policy", "capture-tpl-claims", "renders", "snapshots")]  # renders/: stale compiled copies of old builds
        for fn in files:
            p = os.path.join(root, fn)
            ext = os.path.splitext(fn)[1]
            if ext in CODE_EXT:
                findings += scan_js(p)
            elif ext in DOC_EXT:
                findings += scan_md(p)
    return findings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json-out")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    all_findings = []
    try:
        for t in args.targets:
            if not os.path.exists(t):
                print(f"error: path not found: {t}", file=sys.stderr)
                return 2
            all_findings += scan_target(t)
    except Exception as e:
        print(f"tool error: {e}", file=sys.stderr)
        return 2

    if args.json_out:
        with open(args.json_out, "w") as f:
            json.dump({"findings": all_findings}, f, indent=2)

    if not all_findings:
        if not args.quiet:
            print("onscreen_url_qa: pass, no wrong on-screen URL forms found")
        return 0

    if not args.quiet:
        print(f"onscreen_url_qa: {len(all_findings)} finding(s), must read exactly \"{CORRECT}\"\n")
        for f in all_findings:
            print(f"  [{f['form']}] {f['file']}:{f['line']}: {f['text']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
