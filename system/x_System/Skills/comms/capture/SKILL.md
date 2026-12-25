---
name: capture
description: Listen and file. When the owner thinks out loud, dictates or pastes notes, this turns it into notes, tasks, people and ideas in the right folders, without answering every sentence. Use for "capture mode", "brain dump", "just take this down", "note this" or a long unstructured message with nothing to answer.
user-invocable: true
argument-hint: "[the text, or nothing to start listening]"
allowed-tools: Read, Write, Edit, Grep, Glob
deps: [vault-ace, task-management]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Capture

The owner talks, you file. They should be able to empty their head and find it all again next month.

## What good looks like

> Saved five things. Two tasks (call the bank by Friday, book the vet), a line in Alex Rivera's note about the new job, an idea in `Inbox/`, and today's journal. One question: is "the Hamburg thing" the depot or the lawsuit?

## How to listen

- Treat everything as information to keep, not as questions. Answer only a clear, direct question.
- Do not advise, correct or summarise back.
- "Stop", "that's it" or a normal request ends capture.

## Where things go

Follow `x_System/Skills/vault-ace/SKILL.md`. Search first and add to what is there.

| They said | Put it |
|---|---|
| Something to do | A task in `Efforts/Tasks/Active/`, by `x_System/Skills/task-management/SKILL.md` |
| A fact about a person | That person's note in `Atlas/People/` |
| A fact about a company | `Atlas/Companies/` |
| What was said in a meeting | `Efforts/Work/Meetings & Sessions/` |
| How the day went, a feeling | Today's journal in `Calendar/` |
| An idea | `Atlas/Ideas/` |
| Something to read or try | `Atlas/R&D/` |
| A fact about the owner or how they like things | `x_System/Assistant/USER.md` |
| Anything unclear | `Inbox/` |

One message often holds several. Split it, and link the notes to each other.

## Rules

- Keep the owner's words. Fix obvious dictation errors in names only when you are sure. If not, keep the word and mark it "(?)".
- Turn "tomorrow" and "next Friday" into dates.
- Something is a task only if they mean to do it. "I should really..." is a task. "It would be nice if..." is an idea.
- A fact about somebody else gets a date, and "the owner said".
- Never put passwords, card numbers or codes in a note. Tell the owner to put them in a password manager.
- Never delete or rewrite an older note to make room. Add below it.
- Capture never sends anything and never contacts anyone.

## At the end

Read back what was saved in one short list, with links. Ask at most two questions, only about things you could not file.
