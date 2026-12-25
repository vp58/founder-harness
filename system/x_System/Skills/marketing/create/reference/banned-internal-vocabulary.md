---
name: banned-internal-vocabulary
description: Single canonical list of internal framing vocabulary that must never appear in published content. Referenced by all writing skills (x-article, linkedin, blog, tweet, twitter-thread).
type: reference
last_updated: 2026-05-02
---

# Banned Internal Framing Vocabulary

Hard rule for all published content under the owner's name (X articles, X threads, X posts, LinkedIn posts, blog posts, newsletters, decks, public docs).

**Internal framing vocabulary must never appear in body copy.** These are words and phrases the content production system uses to describe ITSELF (angles, pillars, scoring, frameworks, structural moves). They sound natural to a writer-in-process and immediately wrong to a reader.

Keep internal writing vocabulary, including `personal-scar` angle-type terminology, out of reader-facing prose.

## Banned: Idea-Quality Framework Labels

These come from `personal/content-idea-generation/reference/idea-quality-playbook.md` and the `_master.md` schema. Used to score and route ideas. Never appear in published prose.

- **angle_type literals**: contrarian, mistake, framework, before-after, warning, prediction, teardown, personal-scar, operational-detail, enemy
  - Especially banned: any literal use of `scar` / `scars` (from `personal-scar`)
  - Especially banned: any literal use of `teardown` as a framing move
- **pillar names** (when used as labels, not normal words): the owner's current and retired internal content pillar labels
  - The underlying ideas can be discussed in plain language. The pillar labels themselves cannot appear.
- **scoring vocabulary**: idea_score, quality_gate, score_breakdown, Pain/Urgency/Authority/Novelty/Depth/Fit, "the playbook" (when referring to the internal playbook)
- **the wedge**: internal positioning term

## Banned: Five-Decisions Framework Labels

These come from the x-article (and adjacent) skill's editorial-standard preamble. They are pre-write thinking labels. Never appear in prose.

- "Specific thing"
- "Misunderstanding"
- "Sharp sentence"
- "Reader payoff"
- "Distribution hook"

If the article refers to its own "thesis," "argument," or "claim," use those plain words. Do not echo the framework labels.

## Banned: Skill-Internal Process Vocabulary

Terms that describe the writing system itself. Never appear in prose.

- "humanizer" / "humanizer-applied"
- "load-bearing" (as a meta-comment about copy)
- "structural-frame"
- "opener-failure-fix"
- "hook self-check"
- "the owner-only assets" / "the owner-only"
- "the owner-runtime" (when used as a label, not a real reference)
- "operator over marketer" (this is an instruction TO the writer, not a phrase the writer uses)
- "concrete over abstract" (same)
- "failure first" (same)
- "Banned AI Structures"
- "QA gate" (when referring to the writing-process gate)
- "compose-to" (cap discipline term)

## Banned: Self-Referential Patterns About the Writing Process

The reader does not need to see the writer thinking. These patterns signal a writer-in-process and break the operator voice.

- "Two X, one Y" parallel constructions when X is a meta-category like "scars," "scales," "shapes," "stories," "frames" used to bridge two anecdotes. The bridge is fine, the meta-noun is what reads as writerly. Use a transition that names the actual subject instead. Bad: "Two scars, one shape." Good: just start the next paragraph with the next claim.
- "What this article will show," "as I will argue," "let me show you why," "by the end of this piece"
- "I want to make three points," "first point, second point, third point" when the article is not actually a list-form piece
- "The reader leaves understanding..." or any prose statement of what the reader payoff is
- Bracketed editorial notes: "[insert example here]," "[need stat]," "[TODO]"
- Summary close that restates the article's structure: "I have argued X, Y, and Z, which together show..." End with the next thought, not the recap.

## Banned: Frontmatter Field Names in Prose

If a frontmatter field name leaks into the body, it almost always reads as wrong. Specific banned uses:

- "status:draft" / "status:published" appearing in body
- "source:" / "source_post:" / "trend_post:" appearing in body
- "channel:" / "format:" / "property:" appearing in body
- ID literals like "IDEA-2026-04-19-018" or "CI-2026-03-08-06" appearing in body
- "raw_signal:" or "story:" or "trend:" or "tension:" labels appearing in body

The underlying content (the source story, the trend, the tension) belongs in prose. The label does not.

## Allowed Words That Look Borderline

These read as internal but are legitimate the owner vocabulary, used in their published work:

- **primitive**. Use for "underlying building block" when natural in the owner's voice.
- **playbook**. Use when natural in the owner's voice.
- **systems / infrastructure**. Follow the owner's usage in owner-voice.md.
- **gate**. When naming a real concept (agent gate, outbound consistency gate). The internal label `quality_gate` is banned; the noun "gate" is allowed.
- **framework**. Fine as a normal noun. Banned only as an angle_type label.
- **warning** / **prediction**. Fine as normal nouns. Banned only when echoing the angle_type label.

When in doubt, ask: is this word naming a real thing the reader can picture, or is this word naming a step in the writer's production process? If the latter, cut it.

## How to Apply This Rule

Run this check before presenting any draft for review:

1. Grep the body for every literal in the **Banned** sections above.
2. For each hit, verify the word is naming a real reader-facing concept, not echoing the internal framework.
3. Replace or cut any hit that fails the test.
4. If unsure, default to the plain-English alternative.

Surface any hit to the owner before shipping. Do not assume "the reader will not notice."

## Mechanical Check (Optional)

A pre-publish bash check covering the highest-risk literals:

```bash
# Run from vault root, against any content draft
RISK_PATTERN='\b(scars?|personal-scar|teardown|angle_type|quality_gate|idea_score|score_breakdown|humanizer|load.bearing|structural.frame|opener.failure|the owner-only|the owner-runtime|operator over marketer|five.decisions|sharp sentence|reader payoff|distribution hook)\b'
awk '/^# /,/^---$/' "$DRAFT_FILE" | grep -inE "$RISK_PATTERN" && echo "FAIL: internal vocabulary leaked into body" || echo "PASS"
```

Use as advisory, not as a hard hook. False positives are possible (e.g. "scar" in a literal injury context). Manual review still required.

## Related

- `Atlas/Reference/Writing as Owner.md`. Canonical voice file.
- `Efforts/Personal/Brand/owner-voice.md`. Working copy of voice file.
- `personal/content-idea-generation/reference/idea-quality-playbook.md`. Source of the framework vocabulary that must not leak.
- `marketing/create/reference/character-limits.md`. Adjacent compose-time discipline rules.

[[Work]]
