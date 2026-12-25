---
name: second-brain/llm-wiki
description: Short summary pages for the topics the owner comes back to most, kept in Atlas/Wiki. Each page says what is true now, what was decided and where it is written. Use to build, read, update or check a topic page, for "make a wiki page about", "what is the state of" or "check the wiki".
user-invocable: true
argument-hint: "[build <topic> | update <topic> | check]"
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
version: 1.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Topic pages

When facts about one topic are spread over thirty notes, every question means reading thirty notes. A topic page is the short version, with a link to the proof. The notes stay where they are and stay in charge.

## When a page is worth it

The topic comes up often, its facts are in at least three places, and it will still matter in three months. Otherwise do not make one.

## The page

`Atlas/Wiki/<Topic>.md`, one screen long:

```markdown
---
type: wiki
topic: <Topic>
status: current
last_verified: YYYY-MM-DD
tags: [wiki]
---
# <Topic>

## Current state
- <One fact.> Source: [[note]], or a link, with its date.

## Decisions
- YYYY-MM-DD: <what was decided, by whom>. Source: ...

## Open questions
- <question>

## History
- YYYY-MM-DD: <what changed>
```

- Every line under Current state and Decisions has a source. No source, no line.
- A page is a summary. If a note or the real system says something else, that wins, and the page gets fixed.
- Older than 30 days since `last_verified` means "check before you rely on it".
- No passwords or keys. No copies of rules. Link them.

## Build or update

1. Search the whole folder for the topic, and read the notes themselves.
2. Write or change the page. Set `last_verified` only if you checked the facts today.
3. Add one line to `Atlas/Wiki/log.md`: date, page, what changed.
4. Rebuild the index: `python3 x_System/Skills/second-brain/llm-wiki/scripts/build_wiki_index.py`.

When the owner settles a question that a page covers, update that page the same day.

## Answer from the wiki

Open `Atlas/Wiki/index.md`, then the page. Before you tell the owner to act on something, check it at its source.

## Check

Follow `x_System/Skills/second-brain/llm-wiki/scripts/lint_prompt.md`. Once a week is enough. It can run as a scheduled job if the owner wants it.

Never move, delete or rewrite the notes a page is built from.
