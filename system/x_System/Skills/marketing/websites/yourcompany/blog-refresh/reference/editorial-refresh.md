# Editorial Refresh Reference

Use this file when rewriting intros, patching sections, changing product framing, adding FAQs, or deciding whether to preserve, modernize, replace, or remove material.

## Contents

- Editorial Default
- Case Study Exception
- Common Refresh Modes
- Section Surgery Policy
- Decision Taxonomy
- Preservation-Critical Material
- Weak Old Posts
- Editorial Pass
- SEO and AI-Answer Checks
- Anti-Patterns

## Editorial Default

- Preserve strong material by default.
- Improve weak material by default.
- Do not flatten rich articles into generic summaries.
- Do not remove accurate, engaging examples, stories, references, or explanatory beats solely because they are old, not AI-native, or not the single strongest possible example.
- If preservation and tightening conflict, preserve.

## Case Study Exception

If the post is a case study, the editorial default becomes conservative and mechanical.

For case studies:
- prefer link repair, date refresh, author refresh, featured-image compliance, and factual corrections
- preserve the customer narrative, proof structure, and section flow unless something is clearly broken or false
- avoid broad rewrites, modernization passes, and new framing layers unless they are required to fix a real problem
- do not inject fresh statistics, trend framing, or category-level thought-leadership material into a case study by default
- treat the body as mostly preserve-in-place

## Common Refresh Modes

### 1. Link Repair

Use when the main issue is dead links, redirects, or outdated external references.

Allowed changes:
- replace broken external links
- replace weak internal links
- tighten nearby anchor text if needed

Do not:
- rewrite unrelated paragraphs

### 2. Metadata Refresh

Use when the page needs a stronger title, excerpt, meta description, category set, or hero image.

Allowed changes:
- title
- excerpt
- SEO description
- categories
- featured image
- post date on the draft version
- author

Do not:
- change title or canonical slug unless explicitly requested
- rewrite the body unless the metadata change requires a matching intro adjustment

### 3. Intro Refresh

Use when the article opens weakly, has dated framing, or buries the answer.

Allowed changes:
- TL;DR
- first 2 to 4 paragraphs
- `<!--more-->` placement, always confirm it sits directly after paragraph 2 of body text and before any iframe, TOC, CTA, or `<h2>`

Do not:
- rewrite later sections unless they directly conflict with the new opening

### 4. Section Patch

Use when 1 to 3 sections are outdated or weak.

Allowed changes:
- replace or tighten named sections only
- update examples, tools, screenshots, or product framing inside those sections
- delete or merge sections that no longer deserve to exist
- replace obsolete category logic instead of padding it with newer examples

Do not:
- reorder the whole article
- rewrite untouched sections for stylistic consistency only

### 5. CTA / Product Framing Refresh

Use when the article still points to outdated YourCompany positioning or weak conversion paths.

Allowed changes:
- replace old product language
- update CTA copy and links
- add one subtle product integration paragraph. When the paragraph describes how YourCompany integrates with other systems, lead with the canonical phrase from `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`. Do not lead with Zapier, Tray, or Power Automate.

Litmus before refreshing integration framing: is this article TEACHING a user how to use a specific integration (keep the existing framing), or POSITIONING what YourCompany IS (update to the canonical lead)?

Do not:
- turn the article into a sales page

### 6. FAQ Add-On

Use when the body is still sound but the page needs stronger search completeness.

Allowed changes:
- add 3 to 5 FAQs near the end
- add FAQ schema payload if the workflow supports it

Do not:
- duplicate obvious body headings

## Section Surgery Policy

- do not default to preserving every old heading
- if a section is obsolete, remove it
- if two sections now belong together, merge them
- if the old category framing is wrong, replace the section rather than padding it
- prefer newer, stronger sections over weak legacy categories
- if a section is weak but still contains the strongest article example or explanatory beat, preserve that material and rewrite around it

## Decision Taxonomy

Classify every major paragraph, example, or reference as one of:

- `preserve-as-is`
- `preserve-and-modernize`
- `replace`
- `remove`

Definitions:

`preserve-as-is`
- still accurate
- still useful
- still interesting
- still structurally appropriate

`preserve-and-modernize`
- core value remains
- framing, context, links, or supporting detail need updating

`replace`
- original material no longer works
- but its role in the article still matters

`remove`
- no longer helps enough
- no replacement is necessary
- removal does not flatten the article

## Preservation-Critical Material

Before editing, identify and preserve where possible:
- strongest examples
- strongest stories or anecdotes
- strongest explanatory beats
- strongest references that still improve understanding

If such material is removed, record it in the Removal Ledger and explain why preservation was not appropriate.

## Weak Old Posts

If an old post is weak:
- still run the refresh
- prioritize the highest-leverage improvements first
- do not try to solve every weakness if doing so would exceed refresh scope
- use the refresh envelope on the most important weak areas

## Editorial Pass

After research, link checks, and asset checks, run a real editorial pass on the refreshed draft.

Check for:
- additive accumulation, where new facts or tools were added without removing weaker old material
- repeated setup language across multiple sections
- sections doing more than one job
- paragraphs that repeat the same point in different words
- examples, tools, or proof points that are valid but not valuable or relevant enough to keep
- over-explaining that makes the post feel heavier instead of sharper
- lists that include specialist tools as if they were core defaults

Editorial rules:
- cut before adding more, but do not cut for the sake of cutting
- preserve evergreen interesting content over aggressive compression
- remove stale, inconsistent, irrelevant, redundant, or clearly weak content
- each section should make one clean argument
- keep the strongest current tools, replace aging tools that no longer deserve their place
- when a new section absorbs an old one, rewrite for flow instead of preserving both sets of explanation
- prefer clarity, pace, and sharp judgment
- preserve depth if cutting would make the article thinner or more generic

Fail conditions:
- the draft reads like an old article with new paragraphs pasted on top
- multiple sections repeat the same AI-era framing
- the article is materially longer without being materially sharper
- the copy still contains legacy explanation that survived only because nobody cut it
- the article has become flatter, blander, or more generic than the source

## SEO and AI-Answer Checks

For the edited scope, check:
- the target keyword or query intent still matches the page
- the opening answers the question early enough for search and AI systems
- the edited sections use current terminology
- internal links support the current YourCompany product story
- FAQs are added if they materially improve completeness
- the article still feels like a refresh, not a scope overstep
- the article speaks to the current year and market reality without tying itself to a specific month
- the recommendations reflect current AI-native techniques such as triage, agent-assisted drafting, enterprise search, workflow orchestration, and context-rich execution where relevant
- the content includes current internal YourCompany examples when they materially sharpen the advice
- the article avoids unsupported claims about workflow software or YourCompany and stays accurate and fair
- the draft has passed an editorial pruning pass, not just a factual update pass

## Anti-Patterns

Fail the refresh if it shows:

- `flattening`
  - rich article becomes a thinner generic explainer
- `legacy purge`
  - useful old material removed just because it is old
- `optimization override`
  - freshness or SEO goals damage article quality
- `mechanical tightening`
  - examples, references, or depth cut without deeper editorial gain
- `scope overstep`
  - refresh drifts too far from the original article
