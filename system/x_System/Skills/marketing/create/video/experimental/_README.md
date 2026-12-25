# Experimental video engines (VIDEO TOOLS ONLY)

> Staging lane for NEW video render tools under evaluation. This lane is VIDEO-ONLY. Only video render engines/tools live here.
> Leave this lane empty when no new tool is under evaluation.

## Purpose

Test a new AI video tool / render system in parallel with the stable production pipeline WITHOUT touching production. Production engines live in `../production/`; this is the staging lane.

## How to add an engine under evaluation

1. Create `experimental/<tool>/` with its own `SKILL.md`.
2. In its frontmatter set `lane: experimental` and `engine: <tool>`.
3. It does NOT have to satisfy the full `_contracts/engine-contract.md` yet. Use it to test the tool's real output on real briefs.
4. Keep it isolated: no orchestrator (yourco-daily, etc.) should depend on an experimental engine. Production stays untouched.

## How to promote to production

When the tool implements `_contracts/engine-contract.md` (same inputs, same outputs, passes the QA gate on real jobs):

1. Move `experimental/<tool>/` -> `../production/<engine>/<look>/`.
2. Flip its frontmatter `lane: production`.
3. Register it in `_index.md`'s Video Production section.
4. Switch it into a pipeline by changing the orchestrator's `engine:` config value (no orchestrator rewrite).

## Scope guard

Non-video experiments do NOT belong here. If a future general experimental area is wanted, it gets its own home; this stays video-only.
