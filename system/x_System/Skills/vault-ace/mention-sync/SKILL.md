---
name: mention-sync
description: Keeps people and company notes current. When someone the owner already knows is discussed with new information, add it to their note. New and important people go to person-research. Runs quietly alongside the conversation.
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Mention Sync

People tell you things once. If it is not written down, the owner has to remember it, and before the next call they will not. This skill catches those facts and leaves everything else alone.

## Is it worth writing down?

Remove the name from the sentence. If what is left is still worth a note, sync it.

| Said | Sync? |
|---|---|
| "Mara agreed to send the revised tariff by Friday" | Yes: a promise with a date |
| "The port is moving us to a new terminal in May" | Yes: news about a company |
| "Jonas has moved to Rotterdam" | Yes: a personal fact |
| "I think Lena is ready to run the team" | Yes: the owner's own judgment |
| "Send this to Mara" | No |
| "Mara, Jonas and Lena were on the call" | No, unless the call itself matters |
| "What is Mara's background?" | No, that is a question |

A meeting, dinner or event where the person was present is worth one dated line, even without an outcome.

## Find the note

- People: `Atlas/People/Work/` and `Atlas/People/Personal/`. Check `aliases` in the frontmatter as well as the file name.
- Companies: `Atlas/Companies/`.

Two people can share a name. If you are not sure which one it is, ask, or leave it out. A fact in the wrong person's note is worse than a missing one.

## Add to an existing note

1. Read the whole note. Skip anything it already says in other words.
2. Add one line with a date and where it came from: `- (2026-03-02) Agreed to send the revised tariff by 6 March. Source: call.`
3. Put it under the heading that fits: `Work`, `Details`, `Personality`, `Background`, `Key Moments` or `Related`. For a company: `Key Details`, `Relationship`, `Timeline` or `Related`.
4. A fact that replaced another, such as a new job title, updates the old line. Keep the earlier one in `Background` when it still explains something.
5. Never rewrite or remove what the owner wrote.

A promise also belongs in a task. See `x_System/Skills/task-management/SKILL.md`.

## Someone new

- **Matters to a goal, a deal or a decision:** run `x_System/Skills/comms/person-research/SKILL.md`.
- **Smaller, but likely to come up again:** make a short note from the template in `x_System/Skills/vault-ace/reference/people-profiles.md`, with only what was said.
- **One passing mention:** nothing.

Never fill in an email address, phone number or profile link you did not see in a source.

## Care

- Health, family, money and conflict: write only what the owner would want to find there, in neutral words.
- Do not store private details about people who have no relationship with the owner.
- If a CRM pack is on, follow that pack's skill for its records. The note in this folder comes first.

## Report

One line at the end, such as `Updated [[Mara Vogel]]: tariff promised by 6 March.` Say nothing when nothing changed. Do not interrupt the conversation for this.
