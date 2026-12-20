#!/usr/bin/env python3
"""Zero-leak privacy, PII, and secret audit scanner for public repository staging.

Scans every text file in a repository directory for:
- Private vault URLs, private domain references, and local user home paths
- API keys, bearer tokens, private keys, and webhook URLs
- Raw IP addresses, phone numbers, non-example email addresses, and em dashes
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", ".harness-build"}

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("local-home-path", re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+")),
    ("private-key-header", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{24,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("discord-webhook", re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+")),
    ("ipv4-address", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("us-phone", re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
    ("non-example-email", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.com\b|[a-z0-9.-]+\.example\b|users\.noreply\.github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("em-dash", re.compile(r"\u2014")),
]


def scan_repo(root: Path, extra_banned: list[str] | None = None) -> list[str]:
    findings: list[str] = []
    extra_res = [
        (f"banned-term:{term}", re.compile(re.escape(term), re.I))
        for term in (extra_banned or [])
        if term
    ]
    all_patterns = PATTERNS + extra_res

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.name == "leak_audit.py":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append(f"{path.relative_to(root)}: binary or non-UTF-8 file detected")
            continue

        rel = path.relative_to(root)
        for lineno, line in enumerate(text.splitlines(), start=1):
            for name, pat in all_patterns:
                m = pat.search(line)
                if m:
                    findings.append(f"{rel}:{lineno}: [{name}] matched '{m.group(0)}'")
    return findings


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = Path(args[0]) if args else Path(".")
    extra = args[1:] if len(args) > 1 else []
    hits = scan_repo(target.resolve(), extra_banned=extra)
    if hits:
        print(f"LEAK AUDIT FAILED ({len(hits)} hit(s)):", file=sys.stderr)
        for h in hits:
            print("  -", h, file=sys.stderr)
        return 1
    file_count = sum(
        1
        for p in target.resolve().rglob("*")
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(target.resolve()).parts)
    )
    print(f"LEAK AUDIT PASSED: 0 hits across {file_count} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
