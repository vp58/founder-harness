---
name: skill-doctor
description: Audits the skills library against real agent transcripts. Scores past Claude Code sessions for process efficiency and code quality, then proposes evidence-backed SKILL.md edits. Read-only by default.
user-invocable: true
argument-hint: "[all|repo] [days]"
allowed-tools: Read, Write, Bash, Grep, Glob, Agent
deps: [skill-update]
version: 1.1
last_updated: 2026-09-12
---

# Skill Doctor

Grades the vault's own skills by reading back over how past agent sessions actually went, rather than by reading the skills themselves. It samples recent Claude Code transcripts, scores each against an efficiency rubric and a code-quality rubric, isolates the failed sessions, and proposes concrete SKILL.md edits traced to a specific moment in a specific session.

Third-party, from Warp's open-source `common-skills` repo (`.agents/skills/skill-doctor`), vendored here. Upstream instructions kept verbatim at `references/upstream-SKILL.md`; this file is the vault wrapper and supersedes it where they differ.

Run it when you want the skills library audited from evidence instead of from memory, or when you are asking which skills are actually working.

## Dependencies

- `x_System/Skills/_index.md` - the skill inventory this audit reports against
- `x_System/Skills/skill-update/SKILL.md` - the skill that applies changes; skill-doctor only proposes them
- Claude Code transcripts under `~/.claude/projects/` - the evidence, read-only

## What it is good at

- Finding the same avoidable failure recurring across unrelated sessions. Convergence across independent scoring batches is the strong signal; a single flagged session usually is not.
- Finding rules that live in prose and keep getting broken, which is the tell that the rule belongs in code instead.
- Finding skills that never fire. The inventory it emits (`skill_usage` in `inventory.json`) is arguably more valuable than the scores. Check whether dormant skills include quality-control checks that should be running.

## What it cannot do

State this plainly whenever reporting its output. It scores **process efficiency, not instruction correctness.** It asks whether the agent worked directly toward the result, never whether the skill's instructions were true, complete, or self-consistent.

Review evidence quality, consistency across related skills, gaps in rule coverage and agreement between documentation and implementation by hand. The scorer cannot reliably detect those defects. Treat it as a complement to human review, never a replacement, and never let its clean score stand in for correctness.

## Workflow

1. Collect. Run `scripts/collect_sessions.py` with `--out` pointed at a scratch dir outside the vault. It writes `inventory.json` plus condensed transcripts.
2. Read `inventory.json`. Check `stats.sessions_sampled` is non-zero and read `skill_usage` for the dormancy picture.
3. Score. Read `scorers/efficiency.md` and `scorers/code-quality.md`, then score each transcript. Fan out across parallel local subagents for anything over ~6 transcripts. Pre-brief every scorer on vault conventions (see Rules) or it will score them as waste.
4. Aggregate. A session fails when any applicable raw score is below 0.5. Only failed sessions may motivate a suggestion.
5. Propose. Follow `references/skill-improvements.md`, whose bar is deliberately conservative: propose nothing unless a missing or wrong instruction caused the failure and fixing it would have prevented it. Proposing nothing is a valid successful outcome.
6. Report. Verify every finding against the real file before reporting it. Say which findings are real and which are the generic rubric misreading our conventions.
7. For a finding that merits a proposed change, use the correction intake boundary below. Do not overwrite a live skill or treat a score as behavioral validation.

## Correction Intake Boundary

Use the [central correction contract](../skill-update/reference/correction-contract.md) when converting an eligible finding into a reviewed correction packet. Preserve the existing read-only audit and scratch-output rules: the audit alone creates no queue record. Only an authorized intake action may call `validate_correction.py capture INPUT_JSON` to add a sanitized packet to the existing `_drafts` queue. It deduplicates by stable source reference and owner across pending and archived records.

Label an agent inference as a hypothesis. A transcript efficiency score, a proposed diff and agreement between scorers are not verified behavior evidence or an explicit user correction. Keep private transcripts and excerpts in their original local evidence location; never put them into a committed packet, fixture or model input. Synthetic examples must remove real customer content and secrets.

Reuse the improvement guidelines to identify the owning fix, then require the central review/apply/complete checks for an authorized change through skill-update. Behavioral evidence requires the declared cases, baseline and repeated candidate results; a fake client verifies the harness only, and recorded replay must remain labeled as replay. Do not upgrade missing or inconclusive evidence to passed. Approval, validation, application and resolution remain separate; an explicit current-task authorization need not be requested again.

## Rules

- **Read-only on the skills library.** Installing this skill is not accepting its suggestions. Never apply a proposed diff without explicit approval of that specific change. Proposed files go to the scratch dir, never over a live SKILL.md.
- **Never upload transcripts, session files, or any excerpt of them, anywhere.** They contain private business conversation and may contain secrets. Scoring runs in local agents only. No third-party service, no pastebin, no hosted report.
- **Verify before reporting.** The scorers work from condensed transcripts and will assert things about files they never opened. Open the file and confirm the defect exists before it reaches the owner.
- **Pre-brief the scorers on house conventions.** Long P0 safety rules, mandatory end-asset verification, outbound approval gates, and reading several instruction files at session start are deliberate here. An unbriefed generic rubric scores all of them as waste.
- Keep audit artifacts in a fresh scratch directory per run, never the vault. The separately authorized, sanitized correction packet created by the shared intake helper is the sole exception; it contains no private transcript excerpts.
- Do not commit the report or any transcript output to git.
- A proposed SKILL.md edit that adds a rule or conditional states the stakes it protects, per `x_System/Skills/thinking/principle-first/SKILL.md`.

## Data handling

Audited before first run and safe: `collect_sessions.py` is Python stdlib only with no networking imports; its only subprocess calls are two `git rev-parse` invocations. `render_report.py` writes a self-contained local HTML file and its only URL is a static Warp marketing link. Nothing is uploaded and nothing calls out. Re-audit if the vendored scripts are ever refreshed from upstream.

## Operational gotchas

- **The collector only globs one level deep** (`root.glob("*/SKILL.md")`). A bare run misses skills nested more than one level deep. Pass a repeated `--skills-dir` for every parent directory holding skills. 
- **Sampling is heavily recency-biased.**  Do not read the sample as representative of the window; raise `--max-sessions` or run it more often instead.
- **The code-quality rubric is mostly dead weight here.** This is an operations vault, not a code repo, so nearly every session returns `insufficient_evidence` and only the efficiency half really applies. Expect that and do not treat it as a problem.
- `--harness auto` scans Codex and Warp too. Pass `--harness claude` to keep it to Claude Code.
- macOS has no `timeout` binary; do not wrap the collector in one.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| No sessions sampled | `sessions_sampled` is 0 | Raise `--days`, widen `--repo` scope, or use `--all-conversations` |
| No skills discovered | `skills_found` is 0 | Missing `--skills-dir` paths; see gotchas above |
| A scoring subagent never returns | No result after the others finish | Report on the batches that did return and say plainly which were missing; do not imply full coverage |
| Scorer asserts a defect that is not real | File does not match the claim | Drop the finding and say the rubric misread a convention |

## Provenance

Source: `github.com/warpdotdev/common-skills`, path `.agents/skills/skill-doctor`, open source. Announced by Ben Holmes (Warp) on 2026-08-28. Vendored rather than referenced so runs do not depend on a network fetch.
