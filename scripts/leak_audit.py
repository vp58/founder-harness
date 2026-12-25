#!/usr/bin/env python3
"""Zero-leak privacy, PII, and secret audit scanner for public repository staging.

Hardened scanner rules:
- Fails closed if target directory does not exist or contains zero scannable files
- Never prints raw matched secret values into stdout or CI logs (redacted previews only)
- Blocks symlinks inside the staging tree (never follows links outside the repo)
- Skips only its own exact repo-relative path (`scripts/leak_audit.py`), never arbitrary filenames
- Detects private keys, Anthropic/OpenAI/GitHub/Slack/Stripe/Google/Notion/Linear/JWT/Bearer tokens,
  local user paths, raw IPv4s (loopback and documentation ranges allowed), US phone numbers, non-example emails, and em dashes
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules", ".harness-build"}
PROSE = {".md", ".txt", ".html", ".yaml", ".yml", ""}
SELF_REL_PATH = Path("scripts/leak_audit.py")

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("local-home-path", re.compile(r"/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+")),
    ("private-key-header", re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY")),
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{24,}")),
    ("stripe-key", re.compile(r"(?:sk|rk)_live_[A-Za-z0-9]{16,}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("slack-webhook", re.compile(r"hooks\.slack\.com/services/[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9]+")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("notion-token", re.compile(r"(?:ntn_|secret_)[A-Za-z0-9]{20,}")),
    ("linear-key", re.compile(r"lin_api_[A-Za-z0-9]{20,}")),
    ("jwt-token", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("bearer-token", re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{24,}")),
    ("discord-webhook", re.compile(r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+")),
    ("ipv4-address", re.compile(r"\b(?!127\.|0\.0\.0\.0\b|192\.0\.2\.)(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("us-phone", re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
    (
        "non-example-email",
        re.compile(
            r"[A-Za-z0-9._%+-]+@(?!example\.com\b|[a-z0-9.-]+\.example\b|users\.noreply\.github\.com\b|github\.com\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
        ),
    ),
    ("em-dash", re.compile(r"\u2014")),
]


def redact_match(raw: str) -> str:
    """Return a safe redacted preview without echoing raw secret material."""
    if len(raw) <= 4:
        return f"<redacted len={len(raw)}>"
    return f"{raw[:2]}***<len={len(raw)}>"


def scan_repo(root: Path, extra_banned: list[str] | None = None) -> tuple[list[str], int]:
    findings: list[str] = []
    if not root.exists() or not root.is_dir():
        return ([f"target directory does not exist: {root}"], 0)

    extra_res = [
        (f"banned-term:{term}", re.compile(re.escape(term), re.I))
        for term in (extra_banned or [])
        if term
    ]
    all_patterns = PATTERNS + extra_res
    scanned_files = 0

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        cur_dir = Path(dirpath)
        for d in list(dirnames):
            dp = cur_dir / d
            if dp.is_symlink():
                findings.append(f"{dp.relative_to(root)}: [symlink-blocked] directory symlink not allowed")
                dirnames.remove(d)
        for fname in sorted(filenames):
            path = cur_dir / fname
            rel = path.relative_to(root)
            if path.is_symlink():
                findings.append(f"{rel}: [symlink-blocked] file symlink not allowed")
                continue
            if rel == SELF_REL_PATH or rel == Path(".git"):  # .git is a file in a linked worktree
                continue
            scanned_files += 1
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                findings.append(f"{rel}: [binary-file] binary or non-UTF-8 file detected")
                continue

            for lineno, line in enumerate(text.splitlines(), start=1):
                for name, pat in all_patterns:
                    if name == "em-dash" and path.suffix not in PROSE:  # scripts that check for em dashes must contain one
                        continue
                    m = pat.search(line)
                    if m:
                        findings.append(f"{rel}:{lineno}: [{name}] matched {redact_match(m.group(0))}")

    if scanned_files == 0:
        findings.append(f"no scannable files found under {root}")

    return (findings, scanned_files)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = Path(args[0]) if args else Path(".")
    extra = args[1:] if len(args) > 1 else []
    hits, file_count = scan_repo(target.resolve(), extra_banned=extra)
    if hits:
        print(f"LEAK AUDIT FAILED ({len(hits)} hit(s)):", file=sys.stderr)
        for h in hits:
            print("  -", h, file=sys.stderr)
        return 1
    print(f"LEAK AUDIT PASSED: 0 hits across {file_count} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
