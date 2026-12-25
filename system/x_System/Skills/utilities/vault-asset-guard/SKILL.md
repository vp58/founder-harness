---
name: vault-asset-guard
description: Keeps images, PDFs, video, audio, archives and other binary files out of the note folders and out of git. Use whenever a job creates, downloads, moves, uploads or commits a file that is not text.
user-invocable: false
allowed-tools: Read, Bash, Grep, Glob
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Vault Asset Guard

Git keeps every version of every file forever. One committed video makes every future copy of this folder slower, and removing it later means rewriting history. So binaries live in one folder that git ignores.

## Where files go

| File | Place |
|---|---|
| Work in progress | a temporary folder outside this one |
| Something to keep | `x_System/Attachments/<topic or date>/` |
| A website image | that website's own repository |
| Something to share | the owner's file storage, or the page it is published on |

Never put generated or downloaded files in `Efforts/`, `Inbox/`, `Atlas/`, `Calendar/`, `x_System/Assistant/` or `x_System/Skills/`. One exception: an image that a skill needs to work, when the owner asked for it to be kept there.

## Check before you call the job done

```bash
cd "__HARNESS_HOME__"
git status --porcelain | grep -iE '\.(png|jpe?g|gif|webp|heic|pdf|docx|xlsx|pptx|mp4|mov|mp3|wav|m4a|zip|dmg)"?$'
git diff --cached --name-only | grep -iE '\.(png|jpe?g|gif|webp|heic|pdf|docx|xlsx|pptx|mp4|mov|mp3|wav|m4a|zip|dmg)$'
```

No output means nothing binary is waiting to be committed. For anything listed, move it to `x_System/Attachments/`, fix the notes that point at it, and run the check again.

`x_System/Attachments/` is not in git, so it is not backed up by git. Tell the owner to include it in their computer's normal backup.
