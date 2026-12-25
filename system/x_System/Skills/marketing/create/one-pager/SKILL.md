---
name: one-pager
description: Single-page product summary. Maximum compression of a content brief into one scannable page.
argument-hint: [product] [audience/segment]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# Sub-skill: One-Pager

Create single-page product summaries for any product. One letter-size page (or equivalent). Maximum compression. Used for sales handouts, partnership introductions, event collateral, and executive summaries where a two-pager is too much.

## Before Writing

Resolve the product slug from `reference/registry.md`, then load:
- `reference/copilot.md` (marketing copilot directives)
- `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-brand.md` (if exists)
- `{reference_path}/{slug}-facts.md`
- `{reference_path}/{slug}-positioning.md`
- `{reference_path}/{slug}-{purpose}.md` (match the purpose)
- `{reference_path}/{slug}-customer-stories.md` (for proof examples)

If the user specifies an audience segment, find the matching row in the brief's audience table and filter content accordingly.

## Page Structure

Single page. Everything above the fold. Two-column layout maximizes information density.

```
+--------------------------------------------------+
|                                                  |
|  [HEADLINE: 6-8 words from brief hook]           |
|  [Subhead: 10-15 words]                          |
|                                                  |
+-------------------------+------------------------+
|                         |                        |
|  LEFT COLUMN            |  RIGHT COLUMN          |
|                         |                        |
|  PROBLEM                |  PROOF                 |
|  2-3 bullet items       |  1-2 customer metrics  |
|  6-10 words each        |  Company + number      |
|                         |  + optional quote       |
|  SOLUTION               |                        |
|  Platform overview      |  KEY METRICS           |
|  (2-3 sentences)        |  3-4 stats as large    |
|  3 key features         |  numbers with labels   |
|  Bold label + 8-12      |                        |
|  words each             |                        |
|                         |                        |
+-------------------------+------------------------+
|                                                  |
|  CTA FOOTER                                      |
|  1 action + URL + compliance badges              |
|                                                  |
+--------------------------------------------------+
```

## Arc Mapping

| Brief arc section | One-pager zone | Density |
|-------------------|---------------|---------|
| hook | Headline + subhead | 6-8 word headline, 10-15 word subhead |
| problem | Left column: problem bullets | 2-3 bullets, 6-10 words each |
| solution | Left column: solution block | Overview + 3 feature bullets |
| proof | Right column: proof block | 1-2 metrics with customer name |
| differentiator | Folded into solution bullets | Not a separate section |
| cta | Footer | 1 action + URL + badges |

Differentiators do not get their own section on a one-pager. Fold the strongest differentiator into a solution bullet instead.

## Density Rules

| Zone | Word budget |
|------|------------|
| Full page | 180-250 words |
| Headline | 6-8 words |
| Subhead | 10-15 words |
| Problem bullet | 6-10 words |
| Solution overview | 20-30 words |
| Feature bullet | 8-12 words after bold label |
| Customer proof | 20-30 words each |
| Metric stat | Number + 3-5 word label |
| CTA | 6-10 words |

A one-pager is a compression exercise. If it reads like a shortened two-pager, it has too many words. Every zone should feel like a headline.

## Visual Rules

- Portrait orientation (8.5" x 11" or A4)
- Brand colors from `{reference_path}/{slug}-brand.md` or `{reference_path}/{slug}-facts.md`
- Two-column layout for the body (problem/solution left, proof/metrics right)
- Large metric numbers (the most scannable element on the page)
- Minimal prose. Bullets, numbers, and bold labels dominate.
- One company logo (yours) in the header or footer, not the body
- Compliance badges in the CTA footer (small, not prominent)
- White space between zones. Do not pack the page edge to edge.

## Cut Priority

When space is tight:

1. Reduce proof from 2 to 1 customer metric
2. Drop customer quotes (keep metrics only)
3. Compress problem from 3 to 2 bullets
4. Shorten solution overview to 1 sentence
5. Reduce feature bullets from 3 to 2

## Emphasis Priority

1. **Headline + metrics.** On a one-pager, these are what get read. Everything else supports them.
2. **Solution features.** The reader needs to understand what the product does in 3 bullets.
3. **Single proof point.** One strong customer metric is more powerful than two weak ones.

## Audience Segment Application

Same as two-pager: find the segment row in the brief, filter problem bullets and proof examples to match, use segment-specific language.

## Voice Checklist

Before finalizing:
- [ ] Headline is 6-8 words, declarative
- [ ] No em dashes (---) anywhere. Zero exceptions.
- [ ] Total word count is under 250
- [ ] Metrics are the most visually prominent element
- [ ] No section has more than 3 bullets
- [ ] CTA is a single action
- [ ] Content traces back to the brief

## Generation Notes

One-pagers can be generated as:
- **Image-skill render** (portrait, single page). Use `3:4` or `2:3` aspect ratio.
- **Markdown draft** for manual design.
- **PDF** (single page).

## QA Checklist

Before marking a one-pager complete, verify:
- [ ] The document fits one page cleanly without cramped overflow or hidden density
- [ ] Headline, proof metric, and CTA form the top visual hierarchy on first glance
- [ ] The column balance supports scanning instead of burying proof or CTA
- [ ] The strongest numbers are visually prominent and only repeated where they earn the space
- [ ] Every section still traces back to the brief and no generic filler crept in during compression
- [ ] If rendered, the page remains portrait, print-ready, and brand-consistent
- [ ] Design audit passed (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit on rendered page; no critical issues)
- [ ] Any screenshot, mockup, or device illustration keeps UI only on the actual visible screen area, never on lids, bezels, backs, keyboards, or other impossible surfaces

## Related

- `create/two-pager/SKILL.md` (when more space is needed)
- `{reference_path}/{slug}-{purpose}.md` (content source)
- `marketing/create/image/SKILL.md` (image generation)
- Parent skill: `marketing/SKILL.md`

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.

## Taste checkpoint

**Variations and the owner's pick.** When the owner asks for this asset to be made, run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium deck --property <property> --job "<job>" --caller one-pager` (add `--level flagship` for flagship work), make one variation per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Then ship the picked one under this skill's own rules. Skip when they ask for exactly one version, for content-only edits and for unattended crons. Detail: `marketing/taste/SKILL.md` "Variations and the pick".

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
