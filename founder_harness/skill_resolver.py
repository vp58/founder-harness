"""Two-pass on-demand skill resolver (entity pass + action pass).

Loads only the skills that match a task's intent instead of stuffing every instruction
file into every prompt. Reads YAML frontmatter from `skills/*/SKILL.md`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SkillEntry:
    name: str
    path: Path
    description: str
    triggers: tuple[str, ...]
    entities: tuple[str, ...]


def _parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def index_skills(skills_dir: Path) -> list[SkillEntry]:
    entries: list[SkillEntry] = []
    if not skills_dir.exists():
        return entries
    for skill_md in sorted(skills_dir.rglob("SKILL.md")):
        meta = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        name = meta.get("name") or skill_md.parent.name
        desc = meta.get("description") or ""
        triggers = tuple(
            t.strip().lower()
            for t in (meta.get("triggers") or "").split(",")
            if t.strip()
        )
        entities = tuple(
            e.strip().lower()
            for e in (meta.get("entities") or "").split(",")
            if e.strip()
        )
        entries.append(
            SkillEntry(
                name=name,
                path=skill_md,
                description=desc,
                triggers=triggers,
                entities=entities,
            )
        )
    return entries


def resolve_skills(task: str, skills_dir: Path, limit: int = 5) -> list[SkillEntry]:
    """Pass 1: entity matches first. Pass 2: action/keyword matches."""
    entries = index_skills(skills_dir)
    task_low = task.lower()
    tokens = set(re.findall(r"[a-z0-9_-]{3,}", task_low))

    entity_hits: list[SkillEntry] = []
    action_scored: list[tuple[int, SkillEntry]] = []

    for entry in entries:
        if any(ent in task_low for ent in entry.entities):
            entity_hits.append(entry)
            continue
        score = 0
        for trig in entry.triggers:
            if trig in task_low:
                score += 3
        hay = set(re.findall(r"[a-z0-9_-]{3,}", f"{entry.name} {entry.description}".lower()))
        score += len(tokens & hay)
        if score > 0:
            action_scored.append((score, entry))

    action_scored.sort(key=lambda x: (-x[0], x[1].name))
    ordered = entity_hits + [e for _, e in action_scored]
    return ordered[:limit]
