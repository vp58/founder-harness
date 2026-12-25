---
name: product-launch-tracker
description: Capture, file, and follow up on YourProduct launch to-do items. When the owner drops a new launch item ("add X to the launch list", "we also need to Y for launch"), sort it into the right workstream of the YourProduct Launch Master Plan, turn it into a trackable to-do, and keep open items from being dropped.
user-invocable: true
allowed-tools: Read, Edit, Bash, Grep, Glob
argument-hint: "add <item>" | file | followups | status
version: 1.0
last_updated: 2026-07-25
exportable: false
---

# YourProduct launch tracker

Method for every launch, YourProduct or not: the Launch Playbook (`x_System/Skills/marketing/launch-playbook/SKILL.md`). Each launch has a project file in `Efforts/Launches/`; items for a specific launch also get a dated line in that file's Running log.

## One file per task

The task's own file in `Efforts/Tasks/Active/` is the single source of truth: summary, source links and all research. Whenever this workflow researches, verifies, ranks or acts on a task, update that task file in the same run: add a dated `## Research refresh YYYY-MM-DD` section (what was checked, findings, source links), refresh the `## Current state` block near the top (3 to 5 lines: latest verified status, next action, date) and set `last_touched` and `verified_at`. Daily logs, big-rocks, briefs, reports and chat posts may point to the task file but never replace it. See [[Atlas/Reference/Rule - One File Per Task]].

## P0: Build from researched winners, never agent judgment

Standing rule: never create posts from ad-hoc judgment; build every post using frameworks, language, structure, and hooks from researched winning examples, assembling proven elements rather than inventing new ones.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Every element (hook, line two, body structure, list, CTA, length) traces to a named winner. No invented hooks, angles or elements.
- Match the winner's full length and structure (line count, paragraphs, lists, video, CTA, links), not a shortened version.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


> **Master task list:** every open item lives in `Efforts/Tasks/` (index `Efforts/Tasks/_Task Index.md`, view `Efforts/Tasks/_Tasks.base`); this tracker is a project view; its actions live as task notes with `project: YourProduct`. No item may live only here.


The owner is launching YourProduct and will keep dropping launch to-dos over time, in #chat or the launch convo thread ("now I thought of this new thing we have to do"). This skill is how those items get organized, turned into trackable tasks, and followed up so nothing slips. It maintains one living doc: the **YourProduct Launch Master Plan**.

Triggers: any message that adds, sorts, or asks about YourProduct launch work. Examples: "add X to the launch list", "we also need to Y for the YourProduct launch", "put Z under social media", "what's open on the YourProduct launch", "any launch follow-ups due".

## Canonical files

| Thing | Path |
|---|---|
| Master plan (the living tracker) | `Efforts/YourProduct/<launch-plan>.md` |
| This skill | `x_System/Skills/automations/product-launch-tracker/SKILL.md` |
| YourProduct orientation map | `x_System/Skills/product-project-map/SKILL.md` |

## Workstreams (where items get filed)

Every launch item belongs to exactly one workstream in the master plan:

1. **Social Media and Presence** - creating accounts, handles, YourProduct's online profile/voice, profile art.
2. **Team and People** - the YourProduct team signalling they build YourProduct (LinkedIn, bios, who narrates).
3. **Launch Activities** - the launch motion (launch beats, launch platforms, app directory listings, promotional offers, launch date).
4. **Content and Creative** - launch videos, explainers, visual assets, demo assets.
5. **Agencies and Partners** - branding agency, launch agencies, creative-partner selection.
6. **Project Connections** - wiring the separate YourProduct projects into one connected system.
7. **Website and Product Surface** - product.example pages, brand page, Slack App Directory listing, OG images.

If an item fits none, add a new `## Workstream N: <name>` section rather than forcing a bad fit, and note it in the Decision log.

## Workflow

### Mode A: add / file an item (default when the owner drops something)

1. Read `Efforts/YourProduct/<launch-plan>.md` fully first.
2. Reinterpret the item for voice-transcription errors (product/brand/people names especially). If genuinely ambiguous which workstream it belongs to, ask ONE short clarifying question; otherwise infer.
3. Rewrite the raw item as a concrete, trackable to-do. Vague in, specific out ("do social" becomes "Create and brand the X account with the brand mark").
4. Pick the correct workstream. Append the to-do as a checkbox line in that section using the exact format:
   `- [ ] Task text (owner: NAME | TBD, status: todo, follow-up: YYYY-MM-DD or -)`
   - Default owner `TBD`, status `todo`, follow-up `-` unless the owner named them.
   - If a related vault effort exists (video, agency, brand, creative), add a `see [[Note Name]]` link instead of duplicating that work. Use `product-project-map` and a quick vault search to find the real note.
5. If the item duplicates an existing to-do, update that line instead of adding a second.
6. If the item arrived via the Intake section, remove it from Intake once filed.
7. Add a one-line Decision log entry with the date and what was filed.
8. Report back briefly: which workstream it went to and the final task text. Do not dump the whole plan.

### Mode B: follow up (surface open + due items)

1. Read the master plan.
2. Collect every `- [ ]` line where `status` is not `done` and `follow-up` is a date on or before today.
3. Write them into the **Follow-up ledger** section and surface them to the owner (in the thread, or via the morning pulse if run from cron). Fail closed: if you cannot read the plan, say so, do not invent items.
4. For each, ask if they want to advance status, reassign owner, or push the follow-up date.

### Mode C: status update

1. Read the master plan.
2. Set the named item's `status` (todo/doing/blocked/done). Check the box only when `done`.
3. Keep a light Decision log entry for meaningful state changes (done, blocked).

## Rules

- One living doc. Never fork a second launch tracker. All items land in `Efforts/YourProduct/<launch-plan>.md`.
- Connect, do not duplicate. Link existing YourProduct efforts with `see [[Note]]`; never recreate the video/agency/brand work inside the plan.
- Launch prep is internal. This skill files and tracks only; it publishes nothing and contacts no third party.
- Naming: always use the canonical product name ("YourProduct") in strings, separate from the domain or brand mark.
- Keep to-do format exact so Mode B can parse follow-up dates.
- No em dashes in anything written to the plan or the reply.
- Preserve owner/status/follow-up when editing a line; only change what the request targets.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| Plan file missing | Empty Read / FileNotFoundError | Tell the owner the plan is missing at the canonical path; do not silently recreate a blank one |
| Ambiguous workstream | Item fits 2+ or none | Ask one short clarifying question, or open a new workstream and log it |
| Voice mis-transcription | Token does not fit context | Reinterpret phonetically against launch context before acting |
| Duplicate item | Similar to-do already present | Update the existing line, do not add a second |

## Related

- [[Example Product Launch Plan]] - the doc this skill maintains
- `x_System/Skills/product-project-map/SKILL.md` - where every YourProduct project/file/tool lives
- `x_System/Skills/automations/task-helper/SKILL.md` - general task capture (this skill is the launch-specific companion)
- `x_System/Skills/automations/morning-pulse/SKILL.md` - can surface due launch follow-ups
