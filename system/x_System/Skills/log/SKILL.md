---
name: log
description: Write what was done in this session into today's log, with files, decisions, checks and what is still open. Use for "/log", "log this", "update the log" or at the end of a piece of work.
user-invocable: true
argument-hint: "[optional: what to stress]"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
deps: [skill-update]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Log

The next session remembers nothing. The log is how it finds out what happened. Write it for somebody who was not there.

## Steps

1. Open `x_System/Assistant/daily/YYYY-MM-DD.md`, today in the owner's time zone. If it is missing, make it, with the heading `# Daily Log - YYYY-MM-DD`.
2. Check that this session is not in it already. If a part is missing, add only that part.
3. Look at what really changed: the files you wrote and `git status --short`. Do not write from memory alone.
4. Add the entry at the end. Never change an older entry.

## The entry

```markdown
## [session] 2:05 PM - <short title>

**Asked:** <one sentence>

**Done**
- <what changed>, `path/to/file.md`

**Decided**
- <decision, and who made it>

**Checked**
- <what you ran or opened, and the result. Say what was not checked>

**Open**
- <what is left, and who has it>

**Linked:** [[Note]], [[Another note]]
```

Leave out a part that has nothing to say. A quick question with no result needs one line, or none.

The word in brackets is who did it: `[session]` for a conversation, the job's name for a scheduled job. If the owner uses more than one computer, add its name to the title. `python3 x_System/Scripts/network.py` shows it.

## Good entries

- Name the file, the number and the date. "Fixed some notes" helps nobody.
- Say plainly what was deleted, moved or sent.
- Write "not tested" when it was not tested.
- Never write a password, a key or a code.
- Link the people, companies and tasks that have notes.

## Look for two more things

**A way of working worth keeping.** If the session went through several steps that will come back, and no skill covers them, save a draft at `x_System/Skills/_drafts/YYYY-MM-DD-<name>.md`, by `x_System/Skills/_template.md`, with `status: draft`. Tell the owner in one line. It stays off until they approve it with `x_System/Skills/skill-drafts/SKILL.md`.

**A correction.** If the owner corrected how something is done, follow `x_System/Skills/skill-update/SKILL.md`. One remark about one case is not yet a rule.

If a decision will still matter next month, add one line to `x_System/Assistant/MEMORY.md`.

## Tell the owner

The title, the link to the log, and anything that waits for them. One or two lines.
