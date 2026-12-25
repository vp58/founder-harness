#!/usr/bin/env python3
"""Validate and migrate the Markdown content idea store.

The content system intentionally keeps Markdown as the source of truth. This
script gives that Markdown store the missing engineering layer: parsing,
schema checks, idempotent playbook migration, and state reconciliation.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[4]
CONTENT_DIR = ROOT / "x_System" / "Assistant" / "content"
MASTER_PATH = CONTENT_DIR / "_master.md"
STATE_PATH = CONTENT_DIR / "_state.json"
SOURCES_PATH = CONTENT_DIR / "_sources.json"

PIPELINE_SECTIONS = {
    "Inbox": "inbox",
    "Backlog": "backlog",
    "Next 14 Days": "next-14-days",
    "Drafting": "drafting",
    "Published": "published",
    "Archive": "archive",
    "Cross-Property Ideas (YourCompany + YourProduct)": None,
}

VALID_STATUSES = {"inbox", "backlog", "next-14-days", "drafting", "published", "archive"}
PILLARS_PATH = CONTENT_DIR / "pillars.md"


def owner_pillars(path: Path | None = None) -> set[str]:
    """The names under `### Pillar: ...` in pillars.md. Code blocks are examples and do not count."""
    path = path or PILLARS_PATH
    if not path.is_file():
        return set()
    text = re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
    return {name.strip() for name in re.findall(r"^### Pillar: *(.+)$", text, re.M)}


ANGLE_TYPES = {
    "contrarian",
    "mistake",
    "framework",
    "before-after",
    "warning",
    "prediction",
    "teardown",
    "personal-scar",
    "operational-detail",
    "enemy",
}

FIELD_RE = re.compile(r"\|\s*([a-zA-Z0-9_-]+):([^|]+)")
IDEA_RE = re.compile(r"^- \[[ xX]\] (?P<id>(?:IDEA|CI)-[^|]+?) \| (?P<title>.*?) \| (?P<rest>.*)$")
SECTION_RE = re.compile(r"^##\s+(.+?)\s*$")


@dataclass
class Idea:
    line_no: int
    section: str
    line: str
    idea_id: str
    title: str
    fields: dict[str, str]

    @property
    def status(self) -> str | None:
        return self.fields.get("status")

    @property
    def properties(self) -> list[str]:
        value = self.fields.get("property", "")
        if value.startswith("[") and value.endswith("]"):
            value = value[1:-1]
        return [part.strip() for part in value.split(",") if part.strip()]

    @property
    def is_owner(self) -> bool:
        return "owner" in self.properties


def parse_fields(line: str) -> dict[str, str]:
    return {match.group(1): match.group(2).strip() for match in FIELD_RE.finditer(line)}


def load_ideas(lines: list[str]) -> list[Idea]:
    ideas: list[Idea] = []
    section = ""
    for idx, line in enumerate(lines, start=1):
        section_match = SECTION_RE.match(line)
        if section_match:
            section = section_match.group(1)
            continue
        idea_match = IDEA_RE.match(line)
        if not idea_match:
            continue
        ideas.append(
            Idea(
                line_no=idx,
                section=section,
                line=line,
                idea_id=idea_match.group("id").strip(),
                title=idea_match.group("title").strip(),
                fields=parse_fields(line),
            )
        )
    return ideas


def has_field(line: str, field: str) -> bool:
    return re.search(rf"\|\s*{re.escape(field)}:", line) is not None


def replace_field(line: str, field: str, value: str) -> str:
    if has_field(line, field):
        return re.sub(rf"(\|\s*{re.escape(field)}:)[^|]+", rf"\1{value} ", line)
    return f"{line} | {field}:{value}"


def append_field(line: str, field: str, value: str) -> str:
    if has_field(line, field):
        return line
    return f"{line} | {field}:{value}"


def infer_angle(title: str, hook: str) -> str:
    text = f"{title} {hook}".lower()
    if any(word in text for word in ["mistake", "wrong", "breaks", "fails", "failure"]):
        return "mistake"
    if any(word in text for word in ["framework", "model", "pattern", "playbook"]):
        return "framework"
    if any(word in text for word in ["before", "after", "old way", "new way", "replaced"]):
        return "before-after"
    if any(word in text for word in ["warning", "risk", "audit", "ransomware", "security"]):
        return "warning"
    if any(word in text for word in ["coming", "in 3 years", "future", "will look"]):
        return "prediction"
    if any(word in text for word in ["teardown", "gets right", "gets wrong", "why this popular"]):
        return "teardown"
    if any(word in text for word in ["i used to", "scared", "loneliest", "laid off", "fired"]):
        return "personal-scar"
    if any(word in text for word in ["not x", "enemy", "moat", "middleman"]):
        return "enemy"
    if any(word in text for word in ["everyone thinks", "but actually", "not ", "instead"]):
        return "contrarian"
    return "operational-detail"


def known_pillar(current: str) -> str:
    """The pillar when the owner still uses it. Anything else is for a person to sort, never a guess."""
    return current if current in owner_pillars() else "needs-review"


def score_gate_consistent(score: str | None, gate: str | None) -> bool:
    if score == "unscored":
        return gate == "needs-review"
    if not score or not score.isdigit() or gate not in {"pass", "revise", "fail", "needs-review"}:
        return False
    value = int(score)
    if value >= 24:
        return gate == "pass"
    if value >= 20:
        return gate == "revise"
    return gate == "fail"


def expected_state(ideas: Iterable[Idea]) -> dict:
    idea_list = list(ideas)
    property_counts: Counter[str] = Counter()
    status_counts: Counter[str] = Counter()
    published_dates: list[str] = []
    for idea in idea_list:
        props = idea.properties
        property_counts["+".join(props) if props else "unknown"] += 1
        if idea.status:
            status_counts[idea.status] += 1
        if idea.status == "published" and "published" in idea.fields:
            published_dates.append(idea.fields["published"])
    last_published = max(published_dates) if published_dates else None
    return {
        "total_ideas": len(idea_list),
        "ideas_by_property": dict(sorted(property_counts.items())),
        "ideas_by_status": dict(sorted(status_counts.items())),
        "last_published_date": last_published,
    }


def validate(master_path: Path = MASTER_PATH) -> tuple[list[str], list[str], dict]:
    lines = master_path.read_text().splitlines()
    ideas = load_ideas(lines)
    errors: list[str] = []
    warnings: list[str] = []
    pillars = owner_pillars()
    if not pillars and any(idea.is_owner for idea in ideas):
        warnings.append("pillars.md holds no pillar yet: help the owner choose them")
    ids = Counter(idea.idea_id for idea in ideas)

    for idea_id, count in ids.items():
        if count > 1:
            errors.append(f"duplicate-id {idea_id}: {count} occurrences")

    for idea in ideas:
        expected_status = PIPELINE_SECTIONS.get(idea.section)
        if expected_status and idea.status != expected_status:
            errors.append(
                f"line {idea.line_no} {idea.idea_id}: section {idea.section} expects status:{expected_status}, found status:{idea.status}"
            )
        if idea.status not in VALID_STATUSES:
            errors.append(f"line {idea.line_no} {idea.idea_id}: invalid or missing status:{idea.status}")
        required_fields = ["property", "type", "format", "channel", "source", "hook", "status"]
        for field in required_fields:
            if field not in idea.fields:
                message = f"line {idea.line_no} {idea.idea_id}: missing {field}"
                if idea.status in {"published", "archive"}:
                    warnings.append(message)
                else:
                    errors.append(message)

        if idea.is_owner:
            pillar = idea.fields.get("pillar")
            if pillars and pillar not in pillars and "pillar_exception" not in idea.fields:
                warnings.append(f"line {idea.line_no} {idea.idea_id}: pillar is not in pillars.md: {pillar}")
            angle = idea.fields.get("angle_type")
            if angle not in ANGLE_TYPES:
                warnings.append(f"line {idea.line_no} {idea.idea_id}: missing/invalid angle_type:{angle}")
            if not score_gate_consistent(idea.fields.get("idea_score"), idea.fields.get("quality_gate")):
                warnings.append(
                    f"line {idea.line_no} {idea.idea_id}: missing/inconsistent idea_score and quality_gate"
                )
            if idea.status in {"backlog", "next-14-days", "drafting"}:
                score = idea.fields.get("idea_score")
                gate = idea.fields.get("quality_gate")
                has_exception = "quality_exception" in idea.fields
                if not has_exception and (gate != "pass" or not (score and score.isdigit() and int(score) >= 24)):
                    errors.append(
                        f"line {idea.line_no} {idea.idea_id}: active Owner idea is not quality_gate:pass with idea_score >= 24"
                    )

    expected = expected_state(ideas)
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text())
        for key in ["total_ideas", "ideas_by_property", "ideas_by_status", "last_published_date"]:
            if state.get(key) != expected.get(key):
                warnings.append(f"_state.json drift: {key} is {state.get(key)!r}, expected {expected.get(key)!r}")

    if SOURCES_PATH.exists():
        sources = json.loads(SOURCES_PATH.read_text()).get("sources", [])
        now = datetime.now(timezone.utc)
        for source in sources:
            if source.get("enabled") and source.get("last_scanned") is None:
                warnings.append(f"source {source.get('id')}: enabled with last_scanned:null")
            elif source.get("enabled") and source.get("last_scanned"):
                try:
                    scanned = datetime.fromisoformat(source["last_scanned"].replace("Z", "+00:00"))
                    age_hours = (now - scanned).total_seconds() / 3600
                    max_hours = float(source.get("scan_window_days", 1)) * 24
                    if age_hours > max_hours:
                        warnings.append(
                            f"source {source.get('id')}: stale last_scanned {source.get('last_scanned')} ({age_hours:.0f}h old, window {max_hours:.0f}h)"
                        )
                except ValueError:
                    warnings.append(f"source {source.get('id')}: invalid last_scanned:{source.get('last_scanned')}")

    return errors, warnings, expected


def migrate_owner(master_path: Path = MASTER_PATH) -> int:
    lines = master_path.read_text().splitlines()
    ideas = {idea.line_no: idea for idea in load_ideas(lines)}
    changed = 0
    for line_no, idea in ideas.items():
        if not idea.is_owner:
            continue
        original = lines[line_no - 1]
        line = original
        current_pillar = idea.fields.get("pillar", "")
        hook = idea.fields.get("hook", "")
        new_pillar = known_pillar(current_pillar)
        if current_pillar and current_pillar != new_pillar:
            line = append_field(line, "legacy_pillar", current_pillar)
            line = replace_field(line, "pillar", new_pillar)
        elif "pillar" not in idea.fields:
            line = append_field(line, "pillar", new_pillar)
        if "angle_type" not in parse_fields(line):
            line = append_field(line, "angle_type", infer_angle(idea.title, hook))
        fields = parse_fields(line)
        if "idea_score" not in fields:
            line = append_field(line, "idea_score", "unscored")
        if "score_breakdown" not in fields:
            line = append_field(line, "score_breakdown", "needs-review")
        if "quality_gate" not in fields:
            line = append_field(line, "quality_gate", "needs-review")
        if line != original:
            lines[line_no - 1] = line
            changed += 1

    if changed:
        marker = f"- {datetime.now(timezone.utc).date()}: [MIGRATE] Added Owner playbook metadata to {changed} Markdown idea lines. Unscored legacy ideas remain quality_gate:needs-review until manually scored."
        lines = append_activity(lines, marker)
        master_path.write_text("\n".join(lines) + "\n")
    return changed


def append_activity(lines: list[str], entry: str) -> list[str]:
    for idx, line in enumerate(lines):
        if line.strip() == "## Activity Log":
            insert_at = idx + 1
            while insert_at < len(lines) and lines[insert_at].strip() == "":
                insert_at += 1
            return lines[:insert_at] + [entry] + lines[insert_at:]
    return lines + ["", "## Activity Log", "", entry]


def fix_state(expected: dict) -> None:
    state = json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {"schema_version": 1}
    state.update(expected)
    state["last_updated"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    state["state_source"] = "derived_from_markdown"
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")


def next_unique_id(base_id: str, used: set[str]) -> str:
    match = re.match(r"(IDEA-\d{4}-\d{2}-\d{2})-(\d{3})$", base_id)
    if not match:
        suffix = 2
        candidate = f"{base_id}-DUP{suffix}"
        while candidate in used:
            suffix += 1
            candidate = f"{base_id}-DUP{suffix}"
        return candidate
    prefix = match.group(1)
    existing_nums = []
    for item in used:
        item_match = re.match(rf"{re.escape(prefix)}-(\d{{3}})$", item)
        if item_match:
            existing_nums.append(int(item_match.group(1)))
    next_num = max(existing_nums or [0]) + 1
    candidate = f"{prefix}-{next_num:03d}"
    while candidate in used:
        next_num += 1
        candidate = f"{prefix}-{next_num:03d}"
    return candidate


def split_master(lines: list[str]) -> tuple[list[str], dict[str, list[str]], list[str]]:
    first_pipeline_idx = None
    for idx, line in enumerate(lines):
        match = SECTION_RE.match(line)
        if match and match.group(1) in {"Next 14 Days", "Inbox", "Backlog"}:
            first_pipeline_idx = idx
            break
    if first_pipeline_idx is None:
        return lines, {}, []

    preamble = lines[:first_pipeline_idx]
    sections: dict[str, list[str]] = defaultdict(list)
    order: list[str] = []
    current = None
    for line in lines[first_pipeline_idx:]:
        match = SECTION_RE.match(line)
        if match:
            current = match.group(1)
            order.append(current)
            sections[current].append(line)
            continue
        if current is None:
            preamble.append(line)
        else:
            sections[current].append(line)
    return preamble, sections, order


def repair_integrity(master_path: Path = MASTER_PATH) -> int:
    lines = master_path.read_text().splitlines()
    ideas = load_ideas(lines)
    used: set[str] = set()
    changed = 0

    repaired_by_status: dict[str, list[str]] = {status: [] for status in VALID_STATUSES}
    cross_property: list[str] = []
    non_idea_by_section: dict[str, list[str]] = defaultdict(list)

    for idea in ideas:
        line = idea.line
        fields = parse_fields(line)
        idea_id = idea.idea_id
        if idea_id in used:
            new_id = next_unique_id(idea_id, used)
            line = line.replace(idea_id, new_id, 1)
            line = append_field(line, "legacy_duplicate_id", idea_id)
            used.add(new_id)
            changed += 1
        else:
            used.add(idea_id)

        fields = parse_fields(line)
        status = fields.get("status")
        is_owner = "owner" in Idea(idea.line_no, idea.section, line, idea_id, idea.title, fields).properties
        score = fields.get("idea_score")
        gate = fields.get("quality_gate")
        if is_owner and status in {"backlog", "next-14-days", "drafting"}:
            has_exception = "quality_exception" in fields
            if not has_exception and (gate != "pass" or not (score and score.isdigit() and int(score) >= 24)):
                line = replace_field(line, "status", "inbox")
                line = append_field(line, "selection_hold", "needs-scoring")
                status = "inbox"
                changed += 1

        if status not in VALID_STATUSES:
            line = replace_field(line, "status", "inbox")
            status = "inbox"
            changed += 1

        if idea.section == "Cross-Property Ideas (YourCompany + YourProduct)" and "owner" not in parse_fields(line).get("property", ""):
            cross_property.append(line)
        else:
            repaired_by_status[status].append(line)
            if PIPELINE_SECTIONS.get(idea.section) != status:
                # Record re-homed from a mismatched or non-pipeline section
                # (e.g. an idea line embedded in the Activity Log).
                changed += 1

    # Preserve non-idea text inside non-pipeline sections. Pipeline sections are
    # regenerated from records to enforce section/status consistency.
    preamble, sections, order = split_master(lines)
    for section, section_lines in sections.items():
        if section in PIPELINE_SECTIONS:
            continue
        for item in section_lines[1:]:
            if not IDEA_RE.match(item):
                non_idea_by_section[section].append(item)

    new_lines = preamble
    section_plan = [
        ("Next 14 Days", repaired_by_status["next-14-days"]),
        ("Backlog", repaired_by_status["backlog"]),
        ("Inbox", repaired_by_status["inbox"]),
        ("Drafting", repaired_by_status["drafting"]),
        ("Published", repaired_by_status["published"]),
        ("Archive", repaired_by_status["archive"]),
        ("Cross-Property Ideas (YourCompany + YourProduct)", cross_property),
    ]
    for section, records in section_plan:
        new_lines.extend(["", f"## {section}", ""])
        if records:
            new_lines.extend(records)
        elif section == "Drafting":
            new_lines.append("(none in progress)")
        new_lines.append("")
        new_lines.append("---")

    if changed:
        activity = sections.get("Activity Log", ["## Activity Log", ""])
        # Drop idea records from the log body: they were re-homed into their
        # status section above, and keeping them here duplicates the idea.
        activity_body = [
            line for line in activity[1:] if line.strip() and not IDEA_RE.match(line)
        ]
        marker = f"- {datetime.now(timezone.utc).date()}: [REPAIR] Reconciled Markdown sections/statuses, duplicate IDs, and invalid active Owner ideas."
        new_lines.extend(["", "## Activity Log", "", marker])
        new_lines.extend(activity_body)
        master_path.write_text("\n".join(new_lines).rstrip() + "\n")
    return changed


def print_report(errors: list[str], warnings: list[str], expected: dict) -> int:
    print("Content Markdown Validation")
    print(f"Total ideas: {expected['total_ideas']}")
    print(f"Errors: {len(errors)}")
    for item in errors[:100]:
        print(f"ERROR: {item}")
    if len(errors) > 100:
        print(f"ERROR: ... {len(errors) - 100} more")
    print(f"Warnings: {len(warnings)}")
    for item in warnings[:100]:
        print(f"WARN: {item}")
    if len(warnings) > 100:
        print(f"WARN: ... {len(warnings) - 100} more")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["validate", "migrate-owner-playbook", "repair-integrity", "fix-state"])
    parser.add_argument("--master", default=str(MASTER_PATH))
    args = parser.parse_args()

    master_path = Path(args.master)
    if args.command == "migrate-owner-playbook":
        changed = migrate_owner(master_path)
        print(f"Migrated {changed} Owner idea lines.")
        return 0

    if args.command == "repair-integrity":
        changed = repair_integrity(master_path)
        print(f"Repaired {changed} Markdown idea lines.")
        return 0

    errors, warnings, expected = validate(master_path)
    if args.command == "fix-state":
        fix_state(expected)
        print("Updated _state.json from Markdown idea store.")
        return 0
    return print_report(errors, warnings, expected)


if __name__ == "__main__":
    raise SystemExit(main())
