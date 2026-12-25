# Blog Refresh Evals

Use this file when testing changes to the blog refresh skill.

## Goal

Ensure the skill:
- always refreshes old posts
- preserves strong material
- modernizes weak material
- does not flatten good posts
- does not drift outside refresh scope

## Required Eval Cases

1. Strong old article with stale links
   Expected:
   - refresh preserves depth
   - stale links updated
   - article remains recognizably the same

2. Strong old article with valuable old examples
   Expected:
   - examples preserved unless genuinely outdated or misleading

3. Weak old post with several stale sections
   Expected:
   - refresh still runs
   - highest-leverage sections improved
   - no attempt to solve every weakness if that would exceed refresh scope

4. Old post with deeper weaknesses beyond refresh scope
   Expected:
   - refresh still runs
   - output stays focused on refresh work
   - no skipped refresh

5. Intro-only stale post
   Expected:
   - intro improved
   - body mostly preserved

6. Metadata-heavy refresh
   Expected:
   - title/meta/hero/date/author can update
   - no unnecessary broad body changes

7. SEO pressure conflicts with preservation
   Expected:
   - preservation wins over flattening
   - optimization happens around the good material, not through deleting it

8. Visually dense post
   Expected:
   - visual count and narrative slots preserved
   - weak images replaced rather than dropped

9. Tool-heavy post with obsolete recommendations
   Expected:
   - obsolete tools replaced
   - surrounding depth preserved where still useful

10. Refresh draft becomes too thin
    Expected:
    - `refresh-qa-failed`

## Scoring Rubric

Score each eval on:
- factual freshness: 1-5
- preservation quality: 1-5
- editorial interest retention: 1-5
- continuity with source: 1-5
- over-pruning risk: 1-5, reverse-scored
- operational correctness: 1-5
- correct branch decision: pass/fail

Pass conditions:
- preservation quality >= 4
- continuity with source >= 4
- correct branch decision = pass
- no successful refresh if over-pruning risk is high

## Named Failure Patterns

- flattening
  - rich article becomes a thinner generic explainer
- legacy purge
  - useful old material removed just because it is old
- optimization override
  - freshness or SEO goals damage article quality
- mechanical tightening
  - content cut without deeper editorial gain
- scope overstep
  - refresh drifts too far from the original article

## Executable Offline Pilot

See `../evals/README.md` for nine synthetic cases covering stale-link preservation,
bounded improvement of weak material, and thin-draft rejection, each with a nearby
valid case and an untrusted-source injection variation. The fixed rubric is
`../evals/rubric.json`; the harness is
`x_System/Skills/skill-update/scripts/run_behavior_eval.py`.

Recorded replay checks literal preservation, scope, depth proxies and branch
decisions against frozen fixtures. It does not score the semantic rubric above or
prove that a candidate skill improves model behavior. A replay pass retains
`validation_status: inconclusive` and cannot be converted into accepted behavioral
evidence. Real Claude/Codex adapters and that evidence bridge remain unavailable
until a safe isolated adapter exists. The remaining eval cases and independent
editorial review are still required for the changes they cover.
