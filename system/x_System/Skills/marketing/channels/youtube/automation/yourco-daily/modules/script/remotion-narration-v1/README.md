# script module: remotion-narration-v1 (PRODUCTION)

Scriptwriting stage, SEPARATE from video generation (that separation is a hard
requirement). Produces the narration JSON the videogen module consumes.

## Contract

- IN: `{topic, feature, duration_sec}`
- OUT: narration JSON at `~/Websites/side-project-videos/scripts/narrations/<slug>.json`
  at 130-145 WPM, with per-segment `text`, `duration_sec`, `visual_direction`.
  Schema is documented in
  `marketing/create/video/production/remotion/product-pipeline/SKILL.md` Phase 1.

## WRITING SYSTEM (P0)

The words themselves are governed by
`x_System/Skills/marketing/create/video/reference/script-writing-system.md`
(the video port of the Default Post-Writing System). Read it before writing or
rewriting any narration. It is referenced, not copied, so the two cannot drift.

**PAS is no longer the structure.** This contract previously prescribed
"PAS structure (Hook / Problem / Solution / Proof / CTA)". That template can produce
generic narration and is
BANNED as a default shape. The idea chooses the shape.

**Staleness gate.** Any turn that re-renders, regenerates, or repairs a video must
first check the narration JSON against the writing system and against the brand's
approved reference recipe. A narration that predates the approved recipe is stale by
definition and must be rewritten BEFORE the render. Never ship a fixed render of an
unfixed script. (Root cause receipt: a past video was re-rendered to
fix voice overlap and shipped its untouched older narration.)

## To HARD-SWAP

Swap the scriptwriting engine (e.g. a different LLM prompt chain, a Codex Spark
research-backed script, a template engine) by building a new sibling module dir
`modules/script/<engine>-v1/` that emits the SAME narration JSON schema, then
repoint `production.json` -> `stages.scriptwriting.production`.

Because script is decoupled from videogen, you can swap either independently: a new
video engine still reads the same narration JSON; a new script engine still feeds
the same renderer.
