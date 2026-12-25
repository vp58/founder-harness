---
name: content-mine
description: Automated content idea extraction across all configured sources (vault, Slack, Microsoft Teams, Gong, Attio, HubSpot, Gmail, screenshots, industry scan). Reads _sources.json for source list; no sources are hardcoded. Run it by hand or from a content schedule.
argument-hint: "[--source <source-id>] [--dry-run]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, ToolSearch
deps: [slack-api, teams-api]
version: 1.4
last_updated: 2026-09-24
exportable: true
---

# Sub-skill: Content Mining

Automated extraction engine. Reads all configured sources from `_sources.json`, runs extraction handlers for each eligible source, deduplicates against existing ideas, and writes net-new ideas to `_master.md` inbox.

## Before Running

Load:
- `x_System/Assistant/content/_sources.json` -- source registry
- `x_System/Skills/marketing/reference/registry.md` -- active products for property detection
- For each active product: `{reference_path}/{slug}-facts.md` -- for property signal matching (also load `{reference_path}/{slug}-positioning.md` only if it exists; it is optional and its absence is not a gap)
- `x_System/Assistant/content/_master.md` -- existing ideas for dedup
- `x_System/Assistant/content/_performance_summary.md` -- measured outcomes and current coverage limits; use only when the sample supports a repeated pattern
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` -- mandatory for any `property:[owner]` candidate

Read: `x_System/Assistant/content/_state.json`

Optional argument: `--source <source-id>` to run a single source only. `--dry-run` to preview without writing.

## Step 1: Determine Eligible Sources

For each source in `_sources.json`:
1. Check `enabled: true`
2. Check `last_scanned`: if null or more than `scan_window_days` ago, mark as eligible
3. If `--source` argument provided, only run that source
4. Track per-source run result: `ran`, `new_ideas`, `duplicates`, `failed`, and `error`. Do not silently skip eligible sources; if a source is intentionally deferred, include that in the run summary.

## Step 2: Extract by Source Type

Run all eligible sources. For large source sets (more than 4), run in parallel.

### Type: vault

1. Glob files matching `path` + `glob` pattern (or just `path` recursively if no glob)
2. Filter to files modified within `scan_window_days`
3. Read each file
4. Scan for content signals:
   - Surprising insights or observations (unexpected data, counterintuitive findings)
   - Real numbers (revenue, percentages, counts, time savings, costs)
   - Decisions made (especially ones with non-obvious rationale)
   - Customer quotes or feedback
   - Contrarian takes or challenges to conventional wisdom
   - Product moments (launches, bugs fixed, features shipped)
   - Personal experiences (wins, failures, first-time events)
5. For each signal, draft a candidate idea: title as hook (not topic), suggested property, suggested format

For industry scan, morning pulse, daily brief, and newsletter-derived vault notes, preserve the story layer. Do not extract only the abstract trend. A valid trend-derived candidate needs: named actor, specific event, source/date when available, underlying trend, tension, and the owner riff angle.

When the signal comes from a particular trending post, social post, newsletter item, article, report, or public source, preserve that artifact explicitly as `trend_post` or `source_post`. Include the post title, author/handle, date, platform/publication, and URL when available. This metadata must be written into `_master.md` on the same idea line and shown later when ideas are presented to the owner.

### Type: gong or call recordings

1. Load `x_System/Skills/utilities/call-recordings/SKILL.md` and its canonical `CALL_SOURCES.md` plus `sources.json`. Do not maintain a smaller source list here.
2. Pull the complete bounded window through every source whose canonical status is `confirmed`, and scan every `likely` source. This includes Attio, Wispr Flow (`wispr_meetings.py` locally + `wispr-flow` MCP), Gong, HubSpot, Zoom, Google Meet, email-delivered AI notetakers, voice recorder apps, meeting notes, filed vault transcripts, Google Docs, Slack, Teams, and Loom. Use each source's documented read path, deduplicate by recording id or start time plus participants, and report the full coverage ledger. A single source label in `_sources.json` schedules the canonical engine; it does not narrow the engine to that vendor.
3. For each transcript, extract:
   - Customer pain points or objections (product content: customer problem framing)
   - Success stories or wins (case study material)
   - Competitor mentions (competitive positioning content)
   - Feature requests (product insight content)
   - Surprising customer quotes (social proof content)
4. Draft candidate ideas: property matches the product being sold

### Type: attio

1. Use Attio MCP tools to pull recent call notes and comments
2. Scan for same signals as gong type
3. Draft candidate ideas

### Type: slack

1. Load `x_System/Skills/utilities/api/slack-api/SKILL.md`
2. Pull messages from the configured `channels` list for the last `scan_window_days`
3. Scan for content signals:
   - Customer mentions or feedback in customer-facing channels
   - Product wins or incidents in product/engineering channels
   - Industry discussions or news links
   - Team insights or observations
4. Draft candidate ideas. Property: match to product context of the channel.

### Type: teams

1. Load `x_System/Skills/utilities/api/teams-api/SKILL.md` and use its verified YourCompany tenant environment.
2. Resolve joined teams and channels live. Pull channel messages, replies, and chats for the last `scan_window_days`; use the configured `channels` as semantic names to prioritize, not as persisted IDs.
3. Scan for the same content signals as Slack: customer feedback, product wins or incidents, industry discussion, shared links, and team insights.
4. Draft candidate ideas. Property: match to the team, channel, chat, and message context.
5. Report Teams coverage independently as `Teams=ok`, `Teams=empty`, or `Teams=blocked`; include the concrete reason when blocked. A Teams failure does not erase successful Slack results, and a Slack failure does not erase successful Teams results.

### Type: gmail

1. Load `x_System/Skills/utilities/api/gmail-api/SKILL.md` with the configured `account`
2. Pull emails from the last `scan_window_days`
3. Focus on: customer emails (feedback, questions, objections), investor emails (market signals), industry newsletter content, competitor announcements
4. Draft candidate ideas

For the personal account, exclude private categories before candidate generation: health, family matters, personal finance, taxes, legal matters, authentication codes, credentials, travel documents, and purely personal correspondence. Presence in the mailbox is never consent to turn private material into content.

### Type: screenshot

1. Glob `x_System/Screenshots/` for files modified within `scan_window_days`
2. Read each image using the Read tool
3. Extract: what is shown, what's the noteworthy observation, what content angle does this suggest?
4. Draft candidate ideas

## Step 3: Stage Candidates

After all sources complete, collect all candidate ideas into a staging list. Each candidate has:
- `title`: the hook-first title
- `property`: detected from signal-word matching against registry products
- `type`: inferred
- `format`: inferred
- `source`: source-id from _sources.json
- `raw_signal`: one-line description of the original signal (for audit trail)
- `trend_post` or `source_post`: exact trending post, social post, newsletter item, article, or public source being riffed on, with URL/title/author/date when available
- `story_to_riff_off`: for trend/news/competitor candidates, the concrete story being used as the content hook
- `underlying_trend`: the broader pattern the story illustrates
- `tension`: what makes the story non-obvious, debatable, uncomfortable, or timely
- `pillar`: for `property:[owner]`, one of the owner's pillars in the idea-quality playbook
- `angle_type`: for `property:[owner]`, one of the 10 angle matrix types
- `idea_score`: for `property:[owner]`, 0-30 using the six-factor scoring rubric
- `score_breakdown`: compact Pain/Urgency/Authority/Novelty/Depth/Fit breakdown
- `quality_gate`: `pass`, `revise`, `fail`, or `needs-review`

### The owner candidate generation rules

For every `property:[owner]` candidate, apply the full idea-quality playbook:

1. Test the content wedge: what the owner knows unusually well, what the audience cares about, what the market is paying attention to, and what the owner can say more sharply than others.
2. Map to one of the pillars in `x_System/Assistant/content/pillars.md`.
3. Assign one angle type from the matrix:
   - `contrarian`, `mistake`, `framework`, `before-after`, `warning`, `prediction`, `teardown`, `personal-scar`, `operational-detail`, `enemy`
4. Score 1-5 across Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
5. Reject candidates below 20. Do not write `quality_gate:fail` candidates to the Inbox unless there is a specific audit reason to preserve them, and then include `archive-reason:idea-quality-fail` or keep them in a rejected section of the run summary instead of the active pipeline.
6. Prefer fewer high-quality ideas. A run that captures 3 strong ideas is better than 10 generic ones.
7. For trend-based the owner candidates, reject the candidate if it cannot name the exact story being riffed on. "Supply chains are getting harder" is a trend label, not an idea. "A port closed for two days and one carrier told its customers within the hour" is a story the owner can add to.
8. For trend/news/public-source candidates, reject or hold the candidate if it cannot preserve a `trend_post:` or `source_post:` artifact with at least a title or URL. Do not write source-derived ideas with only `source:industry-scan-output`, `source:gmail-work`, or `source:url`.

## Step 4: Property Detection

For each candidate without a confident property match:
1. Load signal words from `{slug}-facts.md` for each active product (and `{slug}-positioning.md` only if it exists)
2. Score each candidate against each product
3. Assign: strong match = single property, multiple matches = multi-property, no match = `[owner]`

## Step 5: Dedup

For each candidate, run a dedup check against `_master.md`:
1. Search for ideas with overlapping title words or similar topic signals
2. Use qmd lex search: `searches=[{type:'lex', query:'{first 5 words of title}'}]`
3. If a match exists with score > 0.7: mark as `duplicate:{existing-id}` and skip
4. If a match exists with score 0.5-0.7: capture but add `| note:near-duplicate:{id}` for triage review
5. No match: proceed to write

Before writing, also deduplicate Slack and Teams candidates against each other by source URL, quoted text, named event, actor, and event time. When the same event was cross-posted, keep one candidate, preserve both source IDs in `source`, and note `cross_posted:slack+teams` in the audit trail.

## Step 6: Write to Inbox

For each net-new candidate:
0. If `property:[owner]` and `quality_gate:fail`, do not write it to `_master.md`; include it in "Rejected" in the run summary. If `quality_gate:needs-review`, write only when the source signal is unusually strong, and make sure it remains `status:inbox`.
1. Generate ID: `IDEA-{today}-{###}` (sequential for the day)
2. If the candidate has no confident hook (just a topic), append `hook:suggested - {draft hook}` generated from context
3. Write line to `## Inbox` in `_master.md`:
   ```
   - [ ] IDEA-{date}-{###} | {title} | property:[{slug}] | type:{type} | format:{format} | channel:{channel} | pillar:{pillar} | source:{source-id} | hook:{hook} | status:inbox
   ```
   For `property:[owner]`, append:
   ```
   | angle_type:{angle_type} | idea_score:{score} | score_breakdown:Pain{n}/Urgency{n}/Authority{n}/Novelty{n}/Depth{n}/Fit{n} | quality_gate:{pass|revise|fail|needs-review}
   ```
   For trend/news-derived ideas, append compact story metadata when available:
   ```
   | trend_post:{title/author/date/url} | story:{named actor + event} | trend:{underlying trend} | tension:{why it matters}
   ```
   If the source artifact is an article, report, newsletter, or page rather than a social/trending post, use:
   ```
   | source_post:{title/publication/date/url} | story:{named actor + event} | trend:{underlying trend} | tension:{why it matters}
   ```

## Step 7: Update State

1. Update `last_scanned` in `_sources.json` for each source that ran
2. Update `_state.json`:
   - `last_mine_run`: current timestamp
   - `total_ideas`: recount from _master.md
   - `ideas_by_property`: recount by property tag
   - `ideas_by_status`: recount by status tag
3. Run:
   ```bash
   python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state
   python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
   ```
4. If validation returns errors, include the top errors in the run summary and do not claim the mining run completed cleanly.

## Step 8: Post Summary to Discord

Post to the owner's channel via `x_System/Scripts/notify.py`:

```
MINED: {N} new ideas captured
Sources: {source-id-1} ({n1}), {source-id-2} ({n2}), ...
Duplicates skipped: {D}
Total inbox: {total inbox count across all properties}
```

If `--dry-run`: print the summary to chat instead of writing anything.

Also include:
- Rejected the owner candidates by reason (`fail`, duplicate, confidential, too generic)
- `needs-review` candidates written to Inbox
- Sources with stale or null `last_scanned`

## Idea Quality Bar

Only extract ideas that pass this quality bar:
- Has a specific first-person experience, real number, or non-obvious observation
- For trend/news ideas: has a specific story to riff off, not only a trend label
- Could answer "would the owner (or YourCompany) actually say something interesting about this?"
- NOT: generic topic, obvious statement, rehashed news without original angle

Discard signals that are too generic. Fewer high-quality ideas is better than many weak ones.

For `property:[owner]`, the stricter playbook wins over the generic bar:

- Must answer: "Why is this idea worth attention now, from the owner specifically?"
- Must map to one of the owner's pillars, or include an explicit `pillar_exception:true` reason.
- Must include one `angle_type`.
- Must have an `idea_score` and `quality_gate`.
- Only `quality_gate:pass` ideas are eligible for backlog promotion and future drafting.

## Error Handling

If a source fails (API unavailable, auth error):
- Log the error: `source:{id} failed: {reason}`
- Continue with remaining sources
- Include failed sources in the Discord summary: "Sources with errors: {source-id} -- {reason}"
- Update `last_scanned` to null for failed sources so they retry next run
- Treat Slack and Teams as independent sources. Continue when either one fails, and include both coverage states in the summary.

## Called By

- The daily content schedule ( priority sources: vault-inbox, voice-notes, gong-calls, attio-calls, industry-scan, slack-industry-news, teams-industry-news)
- `nightly-helper/SKILL.md` (nightly, priority sources: slack-channels, teams-channels, gmail-work)

Note: `slack-industry-news` and `teams-industry-news` are narrow workplace-communications sources that the daily run owns. The bulk `slack-channels` and `teams-channels` sources remain nightly-helper's responsibility, so the two callers do not duplicate API calls.
- Manual: `/content mine` or `/content mine --source vault-inbox`

## Related

- Parent router: `content/SKILL.md`
- `content/capture/SKILL.md` -- manual capture (single ideas)
- `content/organize/SKILL.md` -- downstream: dedup and triage after mining

[[Work]]
