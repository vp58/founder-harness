#!/usr/bin/env python3
"""Record a verified live publication in the canonical content ledger.

This is the single write path for publication receipts. It is deterministic,
idempotent, platform-aware, and safe to exercise against fixture masters.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MASTER = ROOT / "x_System" / "Assistant" / "content" / "_master.md"
VALIDATOR = ROOT / "x_System" / "Skills" / "content" / "scripts" / "content_markdown_tools.py"

IDEA_RE = re.compile(r"^- \[[ xX]\] (?P<id>(?:IDEA|CI)-[^|]+?) \|")
FIELD_RE = re.compile(r"\|\s*([a-zA-Z0-9_-]+):([^|]+)")
PLATFORM_HOSTS = {
    "x": {"x.com", "twitter.com", "www.x.com", "www.twitter.com"},
    "linkedin": {"linkedin.com", "www.linkedin.com"},
    "youtube": {"youtube.com", "www.youtube.com", "youtu.be"},
    "owner-blog": {"blog.example", "blog.example"},
    "yourcompany": {"company.example", "company.example"},
    "facebook": {"facebook.com", "www.facebook.com"},
    "instagram": {"instagram.com", "www.instagram.com"},
    "tiktok": {"tiktok.com", "www.tiktok.com"},
}
FIELD_BASE = {
    "x": "url_x", "linkedin": "url_linkedin", "youtube": "url_youtube",
    "owner-blog": "url_al", "yourcompany": "url_ps",
    "facebook": "url_facebook", "instagram": "url_instagram", "tiktok": "url_tiktok",
}


def fields(line: str) -> dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in FIELD_RE.finditer(line)}


def set_field(line: str, key: str, value: str) -> str:
    pattern = re.compile(rf"(\|\s*{re.escape(key)}:)[^|]+")
    if pattern.search(line):
        return pattern.sub(rf"\g<1>{value} ", line)
    return f"{line.rstrip()} | {key}:{value}"


def validate_url(platform: str, url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("publication URL must be an absolute https URL")
    if platform not in PLATFORM_HOSTS:
        raise ValueError(f"unsupported platform: {platform}")
    if parsed.netloc.lower() not in PLATFORM_HOSTS[platform]:
        raise ValueError(f"URL host {parsed.netloc} does not match platform {platform}")


def next_url_field(existing: dict[str, str], platform: str, url: str) -> tuple[str, bool]:
    base = FIELD_BASE[platform]
    matching = [(k, v) for k, v in existing.items() if k == base or re.fullmatch(rf"{re.escape(base)}_\d+", k)]
    if any(v == url for _, v in matching):
        return next(k for k, v in matching if v == url), True
    if base not in existing:
        return base, False
    index = 2
    while f"{base}_{index}" in existing:
        index += 1
    return f"{base}_{index}", False


def record_publication(master: Path, idea_id: str, platform: str, url: str,
                       published_at: str, publisher: str, account: str = "",
                       experiment_id: str = "") -> dict:
    validate_url(platform, url)
    original = master.read_text()
    lines = original.splitlines()
    match_index = None
    for index, line in enumerate(lines):
        match = IDEA_RE.match(line)
        if match and match.group("id").strip() == idea_id:
            if match_index is not None:
                raise ValueError(f"duplicate idea id in master: {idea_id}")
            match_index = index
    if match_index is None:
        raise ValueError(f"idea not found: {idea_id}")

    line = lines[match_index]
    current = fields(line)
    url_field, duplicate = next_url_field(current, platform, url)
    published_header = lines.index("## Published") if "## Published" in lines else -1
    next_header = next((i for i in range(published_header + 1, len(lines)) if lines[i].startswith("## ")), len(lines)) if published_header >= 0 else -1
    already_in_published = published_header < match_index < next_header
    if duplicate and current.get("status") == "published" and already_in_published:
        return {"idea_id": idea_id, "platform": platform, "url_field": url_field,
                "url": url, "duplicate": True, "changed": False}
    date = published_at[:10]
    line = re.sub(r"^- \[[ xX]\]", "- [x]", line)
    line = set_field(line, "status", "published")
    line = set_field(line, "published", current.get("published") or date)
    line = set_field(line, url_field, url)
    line = set_field(line, f"{platform}_published_at", published_at)
    line = set_field(line, f"{platform}_publisher", publisher)
    if account:
        line = set_field(line, f"{platform}_account", account)
    if experiment_id:
        line = set_field(line, "experiment_id", experiment_id)

    lines.pop(match_index)
    try:
        published_header = lines.index("## Published")
    except ValueError as exc:
        raise ValueError("master is missing ## Published section") from exc
    insert_at = published_header + 1
    while insert_at < len(lines) and not lines[insert_at].startswith("## "):
        insert_at += 1
    while insert_at > published_header + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, line)
    candidate = "\n".join(item.rstrip() for item in lines).rstrip() + "\n"
    if candidate != original:
        master.write_text(candidate)
    return {"idea_id": idea_id, "platform": platform, "url_field": url_field,
            "url": url, "duplicate": duplicate, "changed": candidate != original}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--idea-id", required=True)
    parser.add_argument("--platform", required=True, choices=sorted(PLATFORM_HOSTS))
    parser.add_argument("--url", required=True)
    parser.add_argument("--published-at", default=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"))
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--account", default="")
    parser.add_argument("--experiment-id", default="")
    parser.add_argument("--master", type=Path, default=DEFAULT_MASTER)
    parser.add_argument("--skip-global-validation", action="store_true", help="For isolated fixture masters only")
    args = parser.parse_args()
    result = record_publication(args.master, args.idea_id, args.platform, args.url,
                                args.published_at, args.publisher, args.account, args.experiment_id)
    if args.master == DEFAULT_MASTER and not args.skip_global_validation:
        proc = subprocess.run([sys.executable, str(VALIDATOR), "fix-state"], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr or proc.stdout)
        proc = subprocess.run([sys.executable, str(VALIDATOR), "validate"], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr or proc.stdout)
    saved = args.master.read_text()
    if args.url not in saved:
        raise RuntimeError("publication readback failed")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
