#!/usr/bin/env python3
"""Rebuild showcase tables in the Second Brain Demo Showcase index."""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from pathlib import Path

VAULT_ROOT = Path(__file__).resolve().parents[5]
SHOWCASE_DIR = VAULT_ROOT / "Efforts" / "Work" / "Second Brain Demo Showcase"
DEMOS_DIR = SHOWCASE_DIR / "Demos"
INDEX_PATH = SHOWCASE_DIR / "Second Brain Demo Showcase - Index.md"


def parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}

    data: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"')
    return data


def normalize_cell(value: str) -> str:
    return value.replace("|", "\\|").strip() if value else ""


def replace_section(text: str, start_marker: str, end_marker: str, section_content: str) -> str:
    pattern = re.compile(re.escape(start_marker) + r".*?" + re.escape(end_marker), re.DOTALL)
    replacement = f"{start_marker}\n{section_content.rstrip()}\n{end_marker}"
    if not pattern.search(text):
        raise RuntimeError(f"Missing markers: {start_marker} ... {end_marker}")
    return pattern.sub(replacement, text)


def as_int(value: str, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def calc_showcase_score(demo: dict[str, str]) -> int:
    existing = as_int(demo.get("showcase_score", ""), default=0)
    if existing > 0:
        return max(1, min(10, existing))

    wow = as_int(demo.get("wow_factor_score", "0"))
    proof = as_int(demo.get("proof_strength_score", "0"))
    repeatability = as_int(demo.get("repeatability_score", "0"))
    ttv = as_int(demo.get("ttv_minutes", "0"), default=999)

    base = 0.45 * wow + 0.35 * proof + 0.20 * repeatability
    if ttv <= 10:
        bonus = 1.0
    elif ttv <= 20:
        bonus = 0.5
    elif ttv <= 45:
        bonus = 0.0
    else:
        bonus = -1.0
    return max(1, min(10, round(base + bonus)))


def has_proof(demo: dict[str, str]) -> str:
    src = demo.get("source_conversation", "")
    artifacts = demo.get("artifacts", "")
    screens = demo.get("screenshots", "")
    return "yes" if src or artifacts not in ("", "[]") or screens not in ("", "[]") else "no"


def build_hero10(demos: list[dict[str, str]]) -> str:
    ranked = sorted(demos, key=lambda d: (-as_int(d["calc_score"]), as_int(d.get("ttv_minutes", "999")), d.get("date", "")))
    top = [d for d in ranked if d.get("status", "") in ("showcase-ready", "polished", "drafted")][:10]
    if not top:
        return "_No demos yet._"

    lines = ["| Rank | Demo | Score | TTV (min) | Audience | Note |", "|---|---|---:|---:|---|---|"]
    for idx, demo in enumerate(top, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(idx),
                    normalize_cell(demo.get("title", "")),
                    str(as_int(demo["calc_score"])),
                    str(as_int(demo.get("ttv_minutes", "0"), 0)),
                    normalize_cell(demo.get("audience_primary", "")),
                    f"[[{demo.get('file_stem', '')}]]",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def build_quickwins(demos: list[dict[str, str]]) -> str:
    pool = [d for d in demos if as_int(d.get("ttv_minutes", "999"), 999) <= 20]
    pool = sorted(pool, key=lambda d: (-as_int(d["calc_score"]), d.get("date", "")))[:15]
    if not pool:
        return "_No quick wins yet._"

    lines = ["| Demo ID | Title | TTV | Score | Skills | Note |", "|---|---|---:|---:|---|---|"]
    for demo in pool:
        lines.append(
            "| "
            + " | ".join(
                [
                    normalize_cell(demo.get("demo_id", "")),
                    normalize_cell(demo.get("title", "")),
                    str(as_int(demo.get("ttv_minutes", "0"), 0)),
                    str(as_int(demo["calc_score"])),
                    normalize_cell(demo.get("skills_used", "")),
                    f"[[{demo.get('file_stem', '')}]]",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def build_top30(demos: list[dict[str, str]]) -> str:
    showcase_ready = [d for d in demos if d.get("status", "") == "showcase-ready"]
    ranked = sorted(showcase_ready, key=lambda d: (-as_int(d["calc_score"]), as_int(d.get("ttv_minutes", "999"), 999), d.get("date", "")))[:30]
    if not ranked:
        return "_No demos yet._"

    lines = ["| Rank | Demo ID | Title | Score | TTV | Category | Note |", "|---|---|---|---:|---:|---|---|"]
    for idx, demo in enumerate(ranked, start=1):
        lines.append(
            "| "
            + " | ".join(
                [
                    str(idx),
                    normalize_cell(demo.get("demo_id", "")),
                    normalize_cell(demo.get("title", "")),
                    str(as_int(demo["calc_score"])),
                    str(as_int(demo.get("ttv_minutes", "0"), 0)),
                    normalize_cell(demo.get("category", "")),
                    f"[[{demo.get('file_stem', '')}]]",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def build_tracker(demos: list[dict[str, str]]) -> str:
    if not demos:
        return "_No demos yet._"

    lines = [
        "| Demo ID | Title | Status | Score | TTV | Wow | Proof | Category | Source | Note |",
        "|---|---|---|---:|---:|---:|---|---|---|---|",
    ]
    for demo in demos:
        lines.append(
            "| "
            + " | ".join(
                [
                    normalize_cell(demo.get("demo_id", "")),
                    normalize_cell(demo.get("title", "")),
                    normalize_cell(demo.get("status", "")),
                    str(as_int(demo["calc_score"])),
                    str(as_int(demo.get("ttv_minutes", "0"), 0)),
                    str(as_int(demo.get("wow_factor_score", "0"), 0)),
                    has_proof(demo),
                    normalize_cell(demo.get("category", "")),
                    normalize_cell(demo.get("source_conversation", "")),
                    f"[[{demo.get('file_stem', '')}]]",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def build_category_counts(demos: list[dict[str, str]]) -> str:
    if not demos:
        return "_No demos yet._"

    counter = Counter(d.get("category", "unassigned") or "unassigned" for d in demos)
    lines = ["| Category | Count |", "|---|---:|"]
    for category, count in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"| {normalize_cell(category)} | {count} |")
    return "\n".join(lines)


def update_last_synced(text: str, today: str) -> str:
    pattern = re.compile(r"^(last_synced:\s*)(\d{4}-\d{2}-\d{2})$", re.MULTILINE)
    if pattern.search(text):
        return pattern.sub(rf"\g<1>{today}", text)
    return text


def main() -> None:
    if not INDEX_PATH.exists():
        raise FileNotFoundError(f"Index file missing: {INDEX_PATH}")

    DEMOS_DIR.mkdir(parents=True, exist_ok=True)

    demos = []
    for path in sorted(DEMOS_DIR.glob("*.md")):
        fm = parse_frontmatter(path)
        if not fm:
            continue
        fm["file_stem"] = path.stem
        fm["calc_score"] = str(calc_showcase_score(fm))
        demos.append(fm)

    demos.sort(key=lambda d: (d.get("date", ""), d.get("demo_id", "")), reverse=True)

    text = INDEX_PATH.read_text(encoding="utf-8")
    today = dt.date.today().isoformat()
    text = update_last_synced(text, today)
    text = replace_section(text, "<!-- AUTO_HERO10_START -->", "<!-- AUTO_HERO10_END -->", build_hero10(demos))
    text = replace_section(text, "<!-- AUTO_QUICKWINS_START -->", "<!-- AUTO_QUICKWINS_END -->", build_quickwins(demos))
    text = replace_section(text, "<!-- AUTO_TOP30_START -->", "<!-- AUTO_TOP30_END -->", build_top30(demos))
    text = replace_section(text, "<!-- AUTO_TRACKER_START -->", "<!-- AUTO_TRACKER_END -->", build_tracker(demos))
    text = replace_section(text, "<!-- AUTO_CATEGORY_START -->", "<!-- AUTO_CATEGORY_END -->", build_category_counts(demos))

    INDEX_PATH.write_text(text, encoding="utf-8")
    print(f"Synced {len(demos)} demo(s) -> {INDEX_PATH}")


if __name__ == "__main__":
    main()
