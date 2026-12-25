---
name: demo-showcase
description: Marketing-first second-brain demo system. Capture real tasks from real conversations and package them as high-impact case-study demos with short time-to-value, proof links, screenshots, and sales-ready talk tracks.
argument-hint: capture "title" | polish [demo-id] | shortlist | pack [audience] | queue
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 2.0
last_updated: 2026-03-04
exportable: true
---

# Skill: Demo Showcase

This skill turns real operational work into marketing-grade demo case studies that sell.

Primary goals:
- Bedazzle factor: clear wow moment
- Short time-to-value: visible win fast
- Proof density: links, screenshots, artifacts
- Reusability: repeatable narrative for sales, investor, and recruiting use

Canonical files:
- `Efforts/Work/Second Brain Demo Showcase/Second Brain Demo Showcase - Index.md`
- `Efforts/Work/Second Brain Demo Showcase/Second Brain Demo Showcase - Marketing Playbook.md`
- `Efforts/Work/Second Brain Demo Showcase/Top 50 Real-World Case Study Demos - 2026-03-03.md`
- `Efforts/Work/Second Brain Demo Showcase/Demos/`
- `Efforts/Work/Second Brain Demo Showcase/Assets/`
- `x_System/Templates/Second Brain Demo Case.md`

## Trigger Phrases

Use this skill when user says any of:
- "capture this as a demo"
- "case study"
- "showcase"
- "top demos"
- "use case library"
- "story pack"

## Marketing Demo Standards

A demo can only be `showcase-ready` if all are true:
1. Real trigger: tied to a specific inbound message, task, or meeting
2. Concrete job: one sentence for what had to be done
3. Skill stack: named workflow(s) used
4. Time-to-value: stated in minutes
5. Proof: at least one artifact link and one screenshot
6. Talk track: setup, punchline, proof, CTA

## Workflow

### 1) Capture

Use script:

```bash
python3 x_System/Skills/vault-ace/demo-showcase/scripts/create_demo_case.py \\
  --title "<title>" \\
  --source "<conversation URL or note path>" \\
  --trigger "<real-world trigger>" \\
  --job "<job to be done>" \\
  --skills "<skill1, skill2>" \\
  --output "<outcome summary>" \\
  --audience "<buyer/investor/recruiting>" \\
  --ttv-minutes <n> \\
  --category "<category>"
```

### 2) Polish

Complete the note sections:
- `## Situation`
- `## Job to Be Done`
- `## Skill Stack Used`
- `## Actions Taken`
- `## Results`
- `## Proof`
- `## 60-Second Talk Track`

### 3) Score

Set and verify these frontmatter values:
- `wow_factor_score` (1-10)
- `proof_strength_score` (1-10)
- `repeatability_score` (1-10)
- `ttv_minutes` (integer)

`showcase_score` is expected to track these values with time-to-value weighting.

### 4) Sync

```bash
python3 x_System/Skills/vault-ace/demo-showcase/scripts/sync_demo_tracker.py
```

### 5) Package for use

- `shortlist`: top demos for high-impact showing
- `pack [audience]`: specific story bundle with opener and CTA

## Operations

### `capture "title"`
Create a new case-study demo from current context.

### `polish [demo-id]`
Upgrade an existing demo to showcase-ready quality.

### `shortlist`
Return top marketing demos ranked by showcase score.

### `pack [audience]`
Create an audience-specific story run (3 to 10 demos):
- investor
- customer
- recruiting
- partner

### `queue`
Show all demos blocked from showcase-ready and missing fields.

## Guardrails

- No abstract capability demos. Use real situations only.
- No `showcase-ready` without proof link and screenshot.
- Prefer demos with `ttv_minutes <= 20` for live showing.
- Keep narratives concrete and short.
- Do not create parallel trackers outside canonical index.

## Deliverable Contract

When capturing or polishing a demo, return:
1. Demo note path
2. Assets folder path
3. Current status and score
4. Missing items, if not showcase-ready

[[Work]]
