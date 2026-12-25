---
name: git
description: Work safely with git repositories. Bring a repository up to date before you read it or answer any question about it, protect unsaved work, and never overwrite someone else's history. Use before reading, searching or changing code in any repository.
user-invocable: true
allowed-tools: Read, Bash, Grep, Glob
version: 2.0
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Git

**Never answer a question about a repository from a copy you have not just updated.** A copy on this computer can be weeks old or on a forgotten branch. "I looked and it is not there" is then simply wrong. If you cannot update it, say so and mark the answer as unconfirmed.

## Before you read

```bash
git -C <repo> fetch --all --prune
git -C <repo> remote show origin | sed -n 's/.*HEAD branch: //p'     # the real main branch; do not assume "main"
git -C <repo> status -sb                                             # branch, unsaved work, how far behind
```

Then read the latest version directly. This needs no switching and touches nobody's work:

```bash
git -C <repo> grep -n "words" origin/<main branch>
git -C <repo> show origin/<main branch>:path/to/file
git -C <repo> log -5 --format='%h %ad %s' --date=short origin/<main branch>
```

Some repositories only hold a list of other repositories. If you find setup files and no real code, look for that list and read the right one.

## Before you change

1. Unsaved work that is not yours stays exactly as it is. Work in a separate copy: `git worktree add <new folder> -b <branch> origin/<main branch>`.
2. Commit only the files you changed, by name. Never `git add -A` in a shared folder.
3. Do not use `git stash` in a folder that other agents or people share. Someone else can pick up or lose what you stored.
4. A branch with commits that exist nowhere else gets a tag before you move anything: `git tag keep-<name>-<date> <commit>`.
5. Never force-push. Never rewrite history other people have.

## This folder

Bring in changes with `x_System/Scripts/safe-pull.sh`. It stops when your unsaved work would be at risk. Commit your own files with a message that says what changed and why.

Before a push, check for secrets, private data and large files. Once pushed, treat a secret as exposed and replace it. Pushing to a public repository is publishing: the owner says yes first.

## Done means

The commit is on the remote, and you checked: `git fetch && git status -sb` shows nothing ahead. If a website or app is built from it, look at the live result too.

## When access fails

A "not found" from GitHub often means the wrong account, not a missing repository. `gh auth status` shows which account is in use. Do not sign in or switch accounts for the owner. Tell them which account needs access to which repository.
