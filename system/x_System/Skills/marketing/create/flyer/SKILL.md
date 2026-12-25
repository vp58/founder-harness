---
name: flyer
description: Extreme compression collateral. Event handout, booth leave-behind, or quick-scan insert. 3-4 bullets and a CTA.
argument-hint: [product] [audience/segment]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-03-02
exportable: true
---

# Sub-skill: Flyer

Create ultra-compressed single-page collateral for any product. Flyers are event handouts, booth leave-behinds, conference inserts, and anything that needs to communicate value in under 5 seconds of scan time. Less content than a one-pager. Think billboard, not brochure.

## Before Writing

Resolve the product slug from `reference/registry.md`, then load:
- `reference/copilot.md` (marketing copilot directives)
- `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-brand.md` (if exists)
- `{reference_path}/{slug}-facts.md`
- `{reference_path}/{slug}-positioning.md`
- `{reference_path}/{slug}-{purpose}.md` (match the purpose)

Customer stories are optional for flyers. Only load if you need a single proof metric.

## Page Structure

Single page. Mostly visual. Minimal text.

```
+--------------------------------------------------+
|                                                  |
|  [HEADLINE: 5-8 words]                           |
|  [Tagline: 8-12 words, optional]                 |
|                                                  |
+--------------------------------------------------+
|                                                  |
|  BODY                                            |
|  3-4 bullets (solution highlights)               |
|  Bold label + 6-8 words each                     |
|                                                  |
+--------------------------------------------------+
|                                                  |
|  METRICS STRIP                                   |
|  2-3 key numbers displayed large                 |
|  e.g., 5,000+ integrations | SOC 2 | Thousands of customers |
|                                                  |
+--------------------------------------------------+
|                                                  |
|  CTA                                             |
|  URL + QR code placeholder                       |
|                                                  |
+--------------------------------------------------+
```

## Arc Mapping

| Brief arc section | Flyer zone | Density |
|-------------------|-----------|---------|
| hook | Headline | 5-8 words |
| solution | Body bullets | 3-4 bullets, 6-8 words each |
| proof | Metrics strip | 2-3 numbers |
| cta | Footer | URL + QR code |

Problem, differentiator, and detailed proof sections are dropped entirely. A flyer sells the solution and drives to a URL. The problem is addressed implicitly by the headline framing.

## Density Rules

| Zone | Word budget |
|------|------------|
| Full page | 60-100 words |
| Headline | 5-8 words |
| Tagline | 8-12 words (optional) |
| Body bullet | 6-8 words after bold label |
| Metric | Number + 2-3 word label |
| CTA | URL only (no prose) |

Under 100 words total. If you are writing sentences, you are writing too much for a flyer.

## Visual Rules

- Can be portrait or landscape depending on use case
- Brand colors dominate. The flyer IS the brand.
- Large headline (biggest text element on the page)
- Metrics displayed as oversized numbers
- Generous white space (50%+ of the page should be empty or brand color)
- QR code in the CTA zone linking to the landing page or demo
- Company logo prominent (header or integrated with headline)
- No paragraphs. No prose blocks. Only headlines, bullets, and numbers.

## Cut Priority

When space is tight:

1. Drop tagline
2. Reduce bullets from 4 to 3
3. Reduce metrics from 3 to 2
4. Remove one bullet (keep the 2 strongest)

## Emphasis Priority

1. **Headline.** It carries the entire message. If someone reads nothing else, the headline should communicate what the product does.
2. **Metrics strip.** Social proof in numbers. Scannable from 3 feet away.
3. **QR code / URL.** The conversion mechanism. Make it easy to find.

## Audience Segment Application

For flyers, audience segmentation is lighter. If a segment is specified:
- Adjust headline language to match the segment's primary pain point
- Choose metrics most relevant to that audience (e.g., HIPAA badge for healthcare, customer count for general)
- Body bullets should favor the segment's preferred value props

## Voice Checklist

Before finalizing:
- [ ] Headline is 5-8 words, punchy, declarative
- [ ] No em dashes (---) anywhere. Zero exceptions.
- [ ] Total word count is under 100
- [ ] No sentences (only bullets and fragments)
- [ ] QR code or URL is present
- [ ] Metrics are oversized and scannable
- [ ] Page is at least 50% white space or brand color

## Generation Notes

Flyers should be generated as:
- **Image-skill render** (portrait `3:4` or landscape `4:3`). Use `marketing/create/image/SKILL.md`.
- **Markdown draft** for manual design.

Flyers are the most visual of the print formats. The image prompt should emphasize brand color, typography hierarchy, and white space over content density.

## QA Checklist

Before final delivery, verify:
- [ ] The page passes a 5-second scan: one dominant headline, 3-4 bullets max, one obvious CTA
- [ ] Headline, metric, and CTA are readable at arm's length
- [ ] Copy stays under the format budget and has not turned into brochure-style sentences
- [ ] Any proof is compressed to one metric or proof fragment, not a full case study
- [ ] White space and hierarchy dominate more than decorative elements
- [ ] The QR code, URL, or follow-up path is present, correct, and easy to spot
- [ ] Design audit passed (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit on rendered flyer; no critical issues)
- [ ] Any screenshot, mockup, or device illustration keeps UI only on the actual visible screen area, never on lids, bezels, backs, keyboards, or other impossible surfaces

## Related

- `create/one-pager/SKILL.md` (when more content is needed)
- `{reference_path}/{slug}-{purpose}.md` (content source)
- `{reference_path}/{slug}-brand.md` (visual identity)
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

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
