# videogen module: remotion-v1 (PRODUCTION)

The current production video-generation engine. This is the HARD-SWAPPABLE stage.

## Contract

- IN: `{composition_id, narration_json, theme="yourco", preset="Landscape"}`
- OUT: a non-zero landscape master MP4 (1920x1080) at `side-project-videos/out/<slug>.mp4`

## How it generates

Uses the Remotion repo at `~/Websites/side-project-videos/`:

```bash
cd ~/Websites/side-project-videos
# preview first (always)
npx remotion render src/index.ts <CompositionId> out/preview-<slug>.mp4 --frames=0-60
# full landscape master
npx remotion render src/index.ts <CompositionId> out/<slug>.mp4
```

Theme: `src/themes/yourco.ts` (Clean Kinetic). Voice via ElevenLabs (xAI fallback).
See `marketing/create/video/production/remotion/product-pipeline/SKILL.md` for the full render rules.

## To HARD-SWAP this stage

Do NOT edit this module to change the engine. Instead:
1. Build the candidate in `../../../sandbox/<engine>/` (Fable, Remotion Image 2.0,
   Gemini, VEO, Hyperframe). Make it satisfy the SAME contract above.
2. When it is ready, create a new sibling module dir `modules/videogen/<engine>-v1/`.
3. Repoint `scripts/production.json` -> `stages.video_generation.production` at it
   and bump `version`. Update the Skill Registry sheet tab to match.
4. The daily runner reads production.json, so it picks up the new engine with zero
   code change to the orchestrator.
