---
name: content-organize
description: Weekly content system maintenance. Dedup, enrich, sharpen hooks, prune stale ideas, select next-14-days items, and surface repurpose opportunities. Called by /content weekly.
argument-hint: (none -- runs full pass)
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
version: 1.0
last_updated: 2026-04-05
exportable: true
---

# Sub-skill: Content Organize (Weekly Maintenance)

Full weekly maintenance pass over `_master.md`. Keeps the idea store clean, ensures every idea has a hook, prunes stale items, and selects the next cycle's queue. Called by `/content weekly`.

## Before Running

Load:
- `x_System/Assistant/content/_master.md` -- full idea store
- `x_System/Skills/marketing/reference/registry.md` -- active products
- `x_System/Assistant/content/_state.json` -- last maintenance date
- For each active product with backlog ideas: `{reference_path}/{slug}-content-themes.md` (if exists) -- for pillar alignment scoring
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` -- mandatory when processing `property:[owner]` ideas

Run before changing anything:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py validate
```

If validation reports selected the owner ideas without passing quality metadata, fix those before selecting any new ideas.

## Phase 1: Dedup Inbox

1. Load all ideas from `## Inbox` (may be 10-50+ from daily mining runs)
2. For each pair of inbox ideas, check topic overlap:
   - Same event/news source (e.g., two ideas from the same Gong call)
   - Same topic with different framing (keep the stronger hook)
   - Same hook from different sources (keep, mark one as near-duplicate)
3. For duplicates: keep the stronger hook version, archive the weaker one with reason `| archive-reason:duplicate:{kept-id}`
4. Log: "Deduped N of M inbox ideas"

## Phase 2: Enrich and Sharpen

For each inbox idea without a `hook:` field (or with `hook:suggested -`):
1. Review the raw signal (source, title)
2. Apply the hook quality test: "Is there a specific experience, number, or contrarian take here?"
3. If yes: write the hook in one sentence. Update the idea line.
4. If no: flag for manual review or archive with reason `| archive-reason:no-hook-possible`

For every idea based on a trending article, social post, newsletter item, report, external URL, or public source:
1. Preserve existing `trend_post:`, `source_post:`, `story:`, `trend:`, `tension:`, `raw_signal:`, and URL metadata exactly unless you are correcting an obvious typo.
2. If the idea only has a broad `source:` value such as `industry-scan-output`, `source:url`, or `gmail-work`, inspect the source note or linked URL and add `trend_post:` or `source_post:` before promoting it.
3. Do not promote a source-derived idea to Backlog or Next 14 Days unless the source artifact is recoverable from the idea line itself.

For ideas missing `pillar:`:
1. Check the product's `{slug}-content-themes.md`
2. Match the idea topic to the closest pillar
3. Update the `pillar:` field

### The owner idea-quality enrichment

For every `property:[owner]` idea in Inbox, Backlog, or Next 14 Days:

1. Load the idea-quality playbook.
2. Ensure `pillar:` is a name from `x_System/Assistant/content/pillars.md`.
3. If the idea uses a pillar that is no longer in the file, propose the closest one and keep the story and the hook as they are. If none fits, leave `pillar:needs-review`.
4. Ensure `angle_type:` exists and is one of the 10 approved angle types.
5. Ensure `idea_score:`, `score_breakdown:`, and `quality_gate:` exist.
6. If unscored, score it now using Pain, Urgency, Authority, Novelty, Depth, and Commercial Fit.
7. Apply the gate:
   - 24-30: `quality_gate:pass`
   - 20-23: `quality_gate:revise`, keep in Inbox or Backlog but do not select
   - below 20: `quality_gate:fail`, archive unless there is `quality_exception:{reason}`

Do not promote an owner idea to Backlog or Next 14 Days unless it has a hook, pillar, angle_type, idea_score, score_breakdown, and `quality_gate:pass`.

If the current store contains legacy owner ideas with missing fields, run:

```bash
python3 x_System/Skills/content/scripts/content_markdown_tools.py migrate-owner-playbook
```

Then manually score only the ideas being considered for Backlog, Next 14 Days, or Drafting. Do not fabricate pass scores for old ideas just to fill the queue; leave uncertain ideas as `quality_gate:needs-review`.

## Phase 3: Promote to Backlog

For inbox ideas that now have a hook and complete fields:
1. For other people's ideas, move to `## Backlog` when complete.
2. For `property:[owner]` ideas, move to `## Backlog` only when `quality_gate:pass` and `idea_score >= 24`.
3. Keep `quality_gate:revise` or `quality_gate:needs-review` ideas in Inbox with a short note on what needs sharpening.
4. Archive `quality_gate:fail` ideas with `archive-reason:idea-quality-fail` unless the owner explicitly overrides.
5. Update `status:backlog` for promoted ideas.

## Phase 4: Prune Stale Items

Staleness thresholds:
- `## Inbox` items older than 30 days without a hook: archive with reason `stale-no-hook`
- `## Backlog` items older than 60 days not selected: archive with reason `stale-unselected`
- `## Next 14 Days` items older than 21 days not in drafting: demote to backlog (not archived, just de-prioritized)

When archiving, always append the reason and date:
```
| archive-reason:{reason} | archived:YYYY-MM-DD
```

Log: "Pruned N stale items (X to archive, Y demoted from next-14)"

## Phase 5: Select Next-14-Days

Goal: maintain 5-8 ideas in `## Next 14 Days` across all active properties.

1. Count current `## Next 14 Days` items per property. If any property has fewer than 2 items, it is a priority.
2. Score backlog ideas using this priority order:
   a. **The owner idea quality score** -- for `property:[owner]`, `idea_score` and `quality_gate:pass` are mandatory
   b. **Personal experience or real number** -- highest leverage (authentic, hard to copy)
   c. **Timely/news-hooked** -- needs to be published within 7-14 days or loses freshness
   d. **Multi-property** (`property:[company,owner]` or similar) -- higher distribution leverage
   e. **Pillar alignment** -- aligns to active strategic pillars from content-themes files
   f. **Weekly idea board diversity** -- for the owner, try to include Sharp POV, Pain Mirror, Teaching, Proof or Scar, and Category Take
   g. **Format diversity** -- if last 3 next-14 items are all `format:linkedin`, bias toward `thread` or `youtube`
3. Select up to 5 ideas per run (don't over-fill; leave capacity for new ideas)
4. Move selected ideas from `## Backlog` to `## Next 14 Days`
5. Update `status:next-14-days`
6. Preserve all `trend_post:`, `source_post:`, `story:`, `trend:`, and `tension:` fields while moving the line. Do not rewrite selected idea lines in a way that drops source artifacts.
7. Run validation. If any selected idea fails the owner quality gate, undo that selection and leave it in Backlog or Inbox.
8. Post Discord `#content` notification for each selection: "QUEUED: {title} [{property}]"

## Phase 6: Repurpose Scan

1. Load all `## Published` ideas
2. For each published idea:
   - Was it published more than 7 days ago?
   - Does it have 0 derivative ideas (no other idea with `source:{this-id}`)?
3. Collect all flagged items
4. Present to user (or log in automation context): "Repurpose opportunities: {N} published ideas with no derivatives"
5. If the user says yes, run `content repurpose {id}` for each one

## Phase 7: Update State

1. Update `_state.json`:
   - `last_weekly_maintenance`: current timestamp
   - Recount all `total_ideas`, `ideas_by_property`, `ideas_by_status`, `ideas_published_last_30_days`
   - derive all counts from `_master.md`; never hand-edit counts
   - preferred command: `python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state`
2. Post Discord `#content` maintenance summary:
   ```
   WEEKLY MAINTENANCE COMPLETE
   Inbox processed: {N} ideas
   Deduped: {D}
   Promoted to backlog: {P}
   Pruned (stale): {S}
   Added to next-14-days: {Q}
   Repurpose opportunities: {R}
   Total ideas: {total} across {properties}
   ```

## Maintenance Log Entry

Append to `## Activity Log` section at bottom of `_master.md`:

```
- {YYYY-MM-DD}: [WEEKLY MAINTENANCE] {summary line matching Discord post}
```

## Rules

- Never archive an idea without a written reason
- Never select next-14-days ideas without at least a `hook:` field
- Never select a `property:[owner]` idea for next-14-days unless it has `quality_gate:pass` and `idea_score >= 24`, or an explicit `quality_exception:{reason}`
- If a property has no backlog ideas, note it in the summary so mining can be targeted
- Prefer selecting timely ideas even if they score lower on authenticity (they expire), but do not override the owner idea-quality gate without an explicit exception
- End every weekly pass by running `validate`; do not report completion if validation still has errors in selected or drafting ideas

## Related

- Parent router: `content/SKILL.md`
- `content/mine/SKILL.md` -- feeds the inbox this skill processes
- `personal/content-ideas/SKILL.md` -- delegates weekly maintenance here for property:owner

[[Work]]
