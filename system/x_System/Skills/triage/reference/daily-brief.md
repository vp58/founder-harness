# Daily brief

One page per day: `Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md`. The morning pulse starts it, and triage adds to it. Never make a second one for the same date.

## Format

```markdown
---
date: YYYY-MM-DD
tags: [Daily-Brief]
---

# Daily Brief YYYY-MM-DD

## Today
**Today:** <the one result>, because <what is at stake>
**When:** <time>

Also:
- <task that fits>, <time or length> [link](https://...)

## Exceptions
## Needs you
## Prepared for you
## Calendar
## Waiting on others
## Good to know
## Not checked
```

Only `## Today` is always there. Leave out every section with nothing in it.

| Section | What belongs there |
|---|---|
| Today | The plan from `x_System/Skills/personal/day-planning/SKILL.md`: one result and why, then only what fits in the free hours |
| Exceptions | Failed deliveries, customs holds, outages, safety, failed payments, complaints that are getting worse, unfamiliar sign-ins, suspected fraud |
| Needs you | Decisions, answers and signatures only the owner can give, each with your recommendation |
| Prepared for you | Drafts, comparisons and files that are ready, with links |
| Calendar | Outside meetings with their preparation, clashes, and invitations without an answer |
| Waiting on others | Who owes what, since when, and when to ask |
| Good to know | Information without an action: receipts, confirmations, deliveries on their way, news about the owner's topics |
| Not checked | Each source that could not be read, and why |

## Rules

- "Today" and "Needs you" hold at most three moves together. The rest stays in the task list.
- Each item is one or two sentences, with a link the owner can open and a name for where it came from. When the source is a note, link the note: `[[Lease notes]]`.
- An item is written only after its source was read today. If it could not be confirmed, it says "not confirmed".
- Write in the owner's language, but keep the headings, the words "Today" and "because" in the first line, and "Nothing needs you" on a quiet day as they are. Scripts look for them.
- An item appears once. When it changes, change its line.
- Never write over the owner's own notes in the page.
- Newsletters are not listed one by one. Name one only if it changes a decision.
- Nothing is archived or deleted by writing the brief. If the owner turned on archiving, end with one line: how many, which kind, and where the list is.

## Add to the page safely

```bash
python3 x_System/Skills/triage/reference/upsert_daily_brief_section.py \
  "Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md" \
  --heading "## Needs you" --content-file <file>
```

It replaces that one section or adds it at the end. Read the section first, and keep the lines that still hold. Without commands, edit the section by hand.

## Check it

```bash
python3 x_System/Skills/triage/reference/validate_daily_brief.py "Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md"
```

It looks for a missing main result, a section that is there twice, items without a link, and gaps nobody filled. It cannot tell whether something is true. That is your part.
