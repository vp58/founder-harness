---
name: skill-drafts
description: Go through proposed new skills and proposed corrections that wait for the owner's decision. Shows each one, then approves, rejects or edits it. Use for "skill drafts", "pending skills", "review the proposals" or "approve that skill".
user-invocable: true
argument-hint: "[list | review <name> | approve <name> | reject <name>]"
allowed-tools: Read, Write, Edit, Glob, Grep, Bash
deps: [skill-update, vault-ace]
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Skill drafts

Proposals wait in `x_System/Skills/_drafts/` until the owner decides. Nothing in that folder is active.

There are two kinds. A **new skill** is a normal skill file with `status: draft`. A **correction** changes a skill that exists, and holds one `correction-json` block.

## List

Show each waiting file with its name, one line on what it would do, and its date. If there are none, say so.

## Review

Show what it does, when it would be used, and an example of what it gives. Say if another skill already covers it. Point out anything that sends, spends, deletes or runs on a schedule. Then ask: approve, change or reject?

## Approve a new skill

Only after the owner's clear yes to this one.

1. Pick the folder under `x_System/Skills/`. If a skill is already there, stop: it is a change, so use `x_System/Skills/skill-update/SKILL.md`.
2. Write `SKILL.md` without the draft fields.
3. Rebuild the lists: `python3 x_System/Assistant/bootstrap/build_skills.py`.
4. Move the draft to `x_System/Skills/_drafts/archive/`, with `status: approved` and the date.
5. Try it once on a real example, and show the result.

## Reject

Ask for the reason in a few words. Move the file to `archive/` with `status: rejected`, the date and the reason, so it does not come back.

## Corrections

Read `x_System/Skills/skill-update/reference/correction-contract.md`. Keep four facts apart, because each can be true without the others:

| Fact | Question |
|---|---|
| Decision | Did the owner say yes? |
| Check | Was it tested, and how? |
| Applied | Is it in the skill now? |
| Outcome | Is the problem gone? |

```bash
python3 x_System/Skills/skill-update/scripts/validate_correction.py check PACKET --artifacts BUNDLE --phase review
python3 x_System/Skills/skill-update/scripts/validate_correction.py archive PACKET --artifacts BUNDLE
```

A missing test stays visible as missing. "Approved" does not mean tested.

## Never

- Never approve for the owner, and never treat silence as a yes.
- Never overwrite an existing skill with a draft.
- Never delete the archive.
