---
name: second-brain-guard
description: Mandatory security review before any recommendation or change involving where this folder is stored, how it is backed up, synced, shared, sent or disposed of. Use for new hosts, sync services, backup tools, sharing a folder, publishing a repository, giving a tool access to the notes, or wiping a computer.
status: live
user-invocable: false
auto-trigger: true
allowed-tools: Read, Glob, Grep, Bash
version: 2.0
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Second Brain Guard

This folder holds the owner's contacts, plans, finances, health notes and private messages in one place. One careless copy exposes all of it, and a copy cannot be taken back. So review the change before you recommend it, not after.

## When this applies

- A new place to store the folder: cloud drive, server, external disk, another person's computer.
- A new way to move it: sync service, git remote, backup tool, export, plugin with file access.
- Sharing any part with another person or an outside AI service.
- Getting rid of a disk, computer, account or old backup.

It does not apply to ordinary note editing inside the folder.

## The review

Answer all seven in writing. "I do not know" is a fail until you have found out.

1. **What moves?** List the folders. Leave out what is not needed. Credentials never move with notes; they stay in the Keychain or the owner's secret store.
2. **Who can read it?** Name the company, the people with admin access, and the country it is stored in. Check the provider's own documentation today.
3. **Is it encrypted on the way and at rest, and who holds the key?** Prefer encryption where only the owner holds the key. If the provider holds it, say so plainly.
4. **Is it private by default?** For a git remote, confirm with the host that the repository is private. For a shared folder, list who has access now.
5. **What happens if the account is taken over?** Strong sign-in with a second factor is the minimum. An app or hardware key is better than text messages.
6. **Can it be recovered?** There is a second copy somewhere else, and a restore has been tried. A backup nobody has restored is a hope.
7. **Can it be undone?** Say how access is removed and whether the provider really deletes the data, and after how long.

## Hard stops

Stop and tell the owner when any of these is true:

- The folder, or part of it, would become public or readable by link.
- Credentials, identity documents or other people's private data would leave the computer unencrypted.
- The step turns off disk encryption, screen lock, a firewall or a second factor.
- A tool asks for access to the whole computer when it needs one folder.
- A git history that once held private data would be pushed to a wider audience. Deleting a file does not remove it from history.

## Checks you can run

```bash
git -C "__HARNESS_HOME__" remote -v                     # where the folder is pushed
gh repo view <owner>/<repo> --json visibility           # must say PRIVATE
fdesetup status                                          # Mac: disk encryption on or off
git -C "__HARNESS_HOME__" ls-files | grep -iE 'secret|\.env|\.pem|\.key$'   # names that should not be tracked
```

These read only. None of them proves the setup is safe on its own.

## Disposal

Sign out of accounts, remove the computer from the sync service and from the list of trusted devices, revoke its keys, then erase the disk using the maker's own reset. On an encrypted disk, erasing destroys the key. Do not delete the last good copy until a restore from another copy has worked.

## Output

Give the owner this block before the recommendation:

```
Security review: <change>
What moves: <folders>, what stays: <folders>
Who can read it: <names or roles, country>
Encryption: on the way <yes/no>, at rest <yes/no>, key held by <who>
Recovery: <second copy, date last restored>
Undo: <how, how long>
Verdict: safe / safe with these changes / do not do this
```

A change to storage, sharing or deletion is the owner's decision. Show the block, ask, and wait for a clear yes.
