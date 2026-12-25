#!/usr/bin/env python3
"""Create a new marketing-focused demo case note and sync the showcase tracker."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

VAULT_ROOT = Path(__file__).resolve().parents[5]
SHOWCASE_DIR = VAULT_ROOT / "Efforts" / "Work" / "Second Brain Demo Showcase"
DEMOS_DIR = SHOWCASE_DIR / "Demos"
ASSETS_DIR = SHOWCASE_DIR / "Assets"
SYNC_SCRIPT = Path(__file__).resolve().parent / "sync_demo_tracker.py"


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return cleaned[:80] if cleaned else "untitled-demo"


def next_demo_id(today: str) -> str:
    pattern = re.compile(rf"^DSC-{today}-(\d{{2}})")
    max_seq = 0
    for path in DEMOS_DIR.glob(f"DSC-{today}-*.md"):
        match = pattern.match(path.stem)
        if match:
            max_seq = max(max_seq, int(match.group(1)))
    return f"DSC-{today}-{max_seq + 1:02d}"


def calc_showcase_score(wow: int, proof: int, repeatability: int, ttv_minutes: int) -> int:
    base = 0.45 * wow + 0.35 * proof + 0.20 * repeatability
    # Reward short time-to-value.
    if ttv_minutes <= 10:
        bonus = 1.0
    elif ttv_minutes <= 20:
        bonus = 0.5
    elif ttv_minutes <= 45:
        bonus = 0.0
    else:
        bonus = -1.0
    score = round(base + bonus)
    return max(1, min(10, score))


def build_note(
    demo_id: str,
    title: str,
    today: str,
    source: str,
    trigger: str,
    job: str,
    skills: str,
    output_summary: str,
    audience: str,
    category: str,
    ttv_minutes: int,
    wow: int,
    proof: int,
    repeatability: int,
    cta: str,
) -> str:
    showcase_score = calc_showcase_score(wow, proof, repeatability, ttv_minutes)
    return f"""---
demo_id: {demo_id}
title: \"{title}\"
date: {today}
status: captured
category: {category}
source_trigger: \"{trigger}\"
source_conversation: \"{source}\"
job_to_be_done: \"{job}\"
skills_used: \"{skills}\"
audience_primary: {audience}
funnel_stage: consideration
ttv_minutes: {ttv_minutes}
wow_factor_score: {wow}
proof_strength_score: {proof}
repeatability_score: {repeatability}
showcase_score: {showcase_score}
output_summary: \"{output_summary}\"
cta: \"{cta}\"
artifacts: []
screenshots: []
tags:
  - second-brain-demo
  - case-study
  - {category}
---

# Demo: {title}

## Situation
- What happened in the real world: {trigger or 'TBD'}
- Why it mattered in that moment: TBD

## Job to Be Done
- Core job: {job or 'TBD'}
- Constraint: TBD
- Success condition: {output_summary or 'TBD'}

## Skill Stack Used
- Skills/workflows: {skills or 'TBD'}
- Systems touched: TBD

## Actions Taken
1. Trigger received
2. Skill workflow selected
3. Steps executed across systems
4. Deliverable packaged and shared

## Results
- Output produced: {output_summary or 'TBD'}
- Time-to-value (minutes): {ttv_minutes}
- Impact: TBD

## Proof
- Source conversation: {source or 'TBD'}
- Artifact link 1:
- Artifact link 2:
- Screenshot embed 1:
- Screenshot embed 2:

## 60-Second Talk Track
- Setup:
- Punchline:
- Proof:
- CTA: {cta or 'TBD'}

## Replication Notes
- How to repeat this demo quickly:
- Variants by audience:
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new second-brain case-study demo note")
    parser.add_argument("--title", required=True, help="Demo title")
    parser.add_argument("--source", default="", help="Conversation URL or vault path")
    parser.add_argument("--trigger", default="", help="Real-world trigger")
    parser.add_argument("--job", default="", help="Job to be done")
    parser.add_argument("--skills", default="", help="Skill stack used")
    parser.add_argument("--output", dest="output_summary", default="", help="Output summary")
    parser.add_argument("--audience", default="customer", help="Primary audience")
    parser.add_argument("--category", default="workflow-automation", help="Category slug")
    parser.add_argument("--ttv-minutes", type=int, default=20, help="Time to value in minutes")
    parser.add_argument("--wow", type=int, default=8, help="Wow factor score 1-10")
    parser.add_argument("--proof", type=int, default=7, help="Proof strength score 1-10")
    parser.add_argument("--repeatability", type=int, default=8, help="Repeatability score 1-10")
    parser.add_argument("--cta", default="See this run live on your own workflow.", help="Demo CTA")
    args = parser.parse_args()

    today = dt.date.today().isoformat()

    DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    demo_id = next_demo_id(today)
    title_slug = slugify(args.title)
    note_name = f"{demo_id} - {title_slug}.md"
    note_path = DEMOS_DIR / note_name

    if note_path.exists():
        raise FileExistsError(f"Note already exists: {note_path}")

    note_text = build_note(
        demo_id=demo_id,
        title=args.title,
        today=today,
        source=args.source,
        trigger=args.trigger,
        job=args.job,
        skills=args.skills,
        output_summary=args.output_summary,
        audience=args.audience,
        category=args.category,
        ttv_minutes=max(1, args.ttv_minutes),
        wow=max(1, min(10, args.wow)),
        proof=max(1, min(10, args.proof)),
        repeatability=max(1, min(10, args.repeatability)),
        cta=args.cta,
    )
    note_path.write_text(note_text, encoding="utf-8")

    asset_path = ASSETS_DIR / demo_id
    asset_path.mkdir(parents=True, exist_ok=True)

    subprocess.run([sys.executable, str(SYNC_SCRIPT)], check=True)

    print(f"Created demo: {demo_id}")
    print(f"Note: {note_path}")
    print(f"Assets: {asset_path}")


if __name__ == "__main__":
    main()
