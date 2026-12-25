---
name: vault-ace
description: The filing rules for this folder. Where each kind of note goes, how it is named, tagged and linked, and how people and company notes are kept. Every skill that writes a note follows it.
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Vault ACE

ACE stands for Atlas, Calendar and Efforts: what you know, when it happened, and what you are doing. A note in the right place with two good links gets found again. A note without them is lost, however good it is.

Read when needed: `reference/wiki-linking.md`, `reference/people-profiles.md`, `reference/content-lifecycle.md`.

## The folders

```
Inbox/                    quick capture; empty it often
  Daily Briefs/           written by the morning brief
Atlas/                    what you know
  Ideas/                  your own plans and thinking
  People/Work/  People/Personal/
  Companies/  Places/
  R&D/                    to read, watch or try
  Sources/                already used, worth keeping
  Stories/                things that happened, told as stories
  Reference/              how things work here, and standing decisions
Calendar/YYYY/            diary and processed captures
Efforts/                  what you are doing
  Work/                   projects, one folder each; Meetings & Sessions/ for calls
  Personal/               health, money, home, hobbies
  Tasks/                  see the task-management skill
x_System/                 instructions, scripts and logs; not for notes
```

Make a subfolder when the third note of a kind arrives, not before. Always write to this folder itself, never to a temporary copy of it.

## Where does it go?

1. About a person, company or place: their note in `Atlas/`. Update it if it exists.
2. A meeting, call or recording: `Efforts/Work/Meetings & Sessions/`.
3. Something you are working on: that project in `Efforts/`.
4. Your own idea, plan or belief: `Atlas/Ideas/`.
5. Something to read or try: `Atlas/R&D/`. Once used: `Atlas/Sources/`.
6. A story from your life: `Atlas/Stories/`.
7. A diary entry: `Calendar/YYYY/`.
8. A standing decision or how-to: `Atlas/Reference/`.
9. Not sure: `Inbox/`, and say so.

## Names

| Kind | Pattern |
|---|---|
| Person, company, place | `Full Name.md` |
| Meeting | `YYYY-MM-DD - Who - Topic.md` |
| Diary | `YYYY-MM-DD.md` |
| Everything else | a title you would search for |

Use spaces and plain words. No codes. Search for an existing note with a similar name before you make one.

## Top of every note

```yaml
---
date: YYYY-MM-DD
tags:
  - Research/Article
---
```

`date` is the day it was made. `tags` is always a list. Keep any other fields that are already there.

**Tags** say what kind of note it is, not who it is about. Use the most exact one. Main tags: `People`, `Work`, `Ideas`, `Research`, `Sources`, `Stories`, `Finance`, `Wellness`, `Task`, `daily-note`. Go one level deeper with a slash, such as `People/Work`, `Work/Meeting`, `Research/Book`. Letters, numbers, `-`, `_` and `/` only: a space, `&` or a full stop breaks a tag in Obsidian. No new main tag without the owner's yes. No tags in the text itself.

## Links

- Link each person, company and project at first mention: `[[Full Name]]`.
- End a real note with `## Related` and the two to five notes that matter most.
- Anything that came from outside has `## Sources` with the exact link.
- Every note links to at least one other note.

## Files that are not notes

Images, PDFs, audio, video and other binaries go to `x_System/Attachments/` or the owner's file storage. Link to them from the note. See `x_System/Skills/utilities/vault-asset-guard/SKILL.md`.

## Obsidian

This folder opens in Obsidian (a free app for linked notes), and works without it. If the owner uses it, open a new note for them:

```bash
open "obsidian://open?path=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1],safe=""))' "__HARNESS_HOME__/Inbox/Example.md")"
```

Files that end in `.base` are saved views for Obsidian. Leave them where they are.

## Before you finish

- [ ] Right folder, clear name, no duplicate
- [ ] `date` and exact `tags`
- [ ] People, companies and projects linked
- [ ] `## Related`, and `## Sources` if it came from outside
- [ ] New facts about a person or company added to their note
- [ ] A promise or next step is a task

Never write a password or key in a note. Never delete a note: archive it.
