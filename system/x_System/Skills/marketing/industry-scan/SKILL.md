---
name: industry-scan
description: Quick web scan for specific industry stories in AI agents, SaaS M&A, healthcare compliance updates, and competitor moves. Surfaces concrete stories with source URLs, named actors, and riff angles for the Daily Brief and content ideation.
user-invocable: true
argument-hint: "[ai|saas|healthcare|competitors|all]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
deps: [vault-ace]
version: 1.1
last_updated: 2026-03-06
exportable: true
---

# Skill: Industry Scan

Quick external intelligence scan. Surfaces 3-5 concrete industry stories relevant to the owner's company: its industry, its customers' industries, the rules they work under and its direct competitors.

Feeds into both the Daily Brief (awareness) and content idea generation (raw material for posts).

Important: this skill is a story discovery system, not a trend-label generator. A generic pattern like "supply chains are getting harder" is not enough. The output must anchor the pattern in a specific current story the owner can riff off: a company launch, customer incident, product release, lawsuit, earnings comment, funding/M&A event, regulatory update, public failure, or named executive/operator take.

## Trigger

- Called by `morning-pulse` orchestrator
- `/marketing/industry-scan` (direct invocation)
- "Industry news", "what's happening in our industry", "competitor check"

## Inputs

- `$FOCUS` (default: `all`) - focus area: industry, customers, rules, competitors, all

## Workflow

### Step 1: WEB SEARCH (parallel queries)

Run 4-6 targeted web searches:

Read the company's industry, customers and competitors from `x_System/Assistant/USER.md` and `Atlas/Companies/`. If they are not there, ask the owner once and save the answer.

**The industry:** news, mergers and funding from the last 48 hours, in the words the industry uses.

**Customers:** what changed this week for the kind of company that buys from the owner.

**Rules:** new or changed law and enforcement that touches the owner or their customers, last 7 days.

For a freight company that might be: "container rates", "trucking company acquisition", "port closure", "driver hours rule change".

**Competitors:**
- Search for recent news about the direct competitors identified in the owner's company and market context.
- Search for startups and AI developments using terms specific to the owner's industry and product category.

### Step 2: EXTRACT STORY OBJECTS

Convert every promising result into a story object before ranking it. Do not keep abstract trend labels without a story.

Required fields:

| Field | Requirement |
|---|---|
| `story_headline` | The concrete story, not the broad trend |
| `source_url` | Direct URL to the source |
| `source_artifact` | Exact article/post/report/newsletter title, author or publication, date, platform, and URL |
| `trend_evidence` | Observable evidence if calling it trending: likes, reposts, comments, views, upvotes, shares, saves, public rank, or repeated high-engagement discussion; include date checked |
| `source_type` | primary, reputable-media, newsletter, analyst, social, or internal |
| `published_or_observed` | Date if available; otherwise "observed today" |
| `named_actors` | Companies, people, products, regulators, customers, or communities involved |
| `what_happened` | One factual sentence |
| `underlying_trend` | The broader pattern this story illustrates |
| `tension` | What makes the story debatable, surprising, uncomfortable, or non-obvious |
| `why_it_matters` | Practical relevance to YourCompany or the owner's personal brand |
| `riff_angle` | A hookable take the owner could post, stated as an argument |
| `pillar_hint` | One of the pillars in `x_System/Assistant/content/pillars.md`, or blank |

Reject results where:
- The source is just a generic trend recap with no event, actor, or concrete proof point.
- The story cannot support a specific riff beyond "this is important."
- The only possible angle is "the market is growing" or another obvious conclusion.
- The source is a promotional press release and no independent or primary-detail value exists.

### Step 3: FILTER AND RANK

From search results, filter for:
- Direct relevance to the owner's businesses (YourCompany) or personal brand pillars
- Actionable intelligence (not just noise)
- Recency (prefer last 24-48 hours)
- Story specificity: named actor, event, number, conflict, or decision
- Riffability: The owner can make a sharper argument from it, not only summarize it
- Trend evidence when an item is called trending. Recency alone is not enough.

Rank by:

| Signal | Weight |
|--------|--------|
| Direct competitor move (launch, funding, acquisition) | 10 |
| Market shift affecting YourCompany positioning | 9 |
| Rule change that touches the owner or their customers | 8 |
| Concrete story with named actor, number, and tension | 8 |
| Major funding round in adjacent space | 6 |
| Thought leadership piece with contrarian angle | 5 |
| General industry trend confirmation without a story | 0 |

### Step 4: FORMAT

```
INDUSTRY SCAN

1. **[Story headline]** ([source], [date])
   - Source artifact: [exact article/post/report title + author/publication + URL]
   - Trend evidence: [likes/reposts/comments/views/upvotes/rank/date checked, or "related/current, not verified trending"]
   - What happened: [factual one-sentence summary]
   - Underlying trend: [broader pattern]
   - Tension: [why this is interesting or uncomfortable]
   - Why it matters: [YourCompany/the owner relevance]
   - Riff angle: [argument the owner could make]

Story-to-content picks:
- [Best story]: [why it is the best riff candidate]
- [Second story]: [why it is worth watching]
```

### Step 5: RETURN

When called from morning pulse, return formatted section. When called directly, present inline and optionally save to `Inbox/Industry Scan YYYY-MM-DD.md`.

## Error Handling

| Source | On failure |
|--------|-----------|
| Web search (all queries) | Return: "Industry scan unavailable - web search failed." Do not block morning pulse. |
| Web search (partial) | Proceed with results from successful queries. Note which categories had no results. |
| WebFetch (article detail) | Use search snippet only. Do not retry. |

## Rules

- Maximum 5 stories. Quality over quantity.
- Every bullet must include WHY it matters to the owner, not just what happened.
- Include source URLs for every item.
- If nothing significant happened, say so and skip the section.
- Do not include items that are just promotional content or press releases with no substance.
- The "content angles" line feeds into `personal/content-idea-generation` when both run in the same morning pulse.
- Because industry scan feeds content mining, every story must include a source artifact that can be copied directly into a content idea as `trend_post:` or `source_post:`. Do not output a story if the exact source URL/title is unavailable.
- Do not describe a story as trending unless the scan includes trend evidence. If metrics cannot be verified, write `related/current, not verified trending`.
- If the owner asks whether a specific post or source is trending, answer with the proof: likes, reposts, comments, views, upvotes, shares, rank, date checked, and why it cleared the bar. If that proof is missing, explicitly say it is not verified trending.
- Never output a top trend list unless each trend is attached to a specific story. The story is the content hook; the trend is only the interpretation.

## Related

- `morning-pulse` - calls this as a step
- `personal/content-idea-generation` - consumes industry scan output for idea generation
- `marketing` - broader marketing orchestrator

[[Work]]
