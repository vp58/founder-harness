---
name: log
description: Use when the owner types /log or $log, says "log this" or "update the log", or asks for a record of this session in today's log.
metadata:
  short-description: Add this session to today's log
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Log, for Codex

This is the Codex copy of the log skill. The full version is `x_System/Skills/log/SKILL.md` in the owner's system folder.

1. Read that file.
2. Follow it, and add the entry to `x_System/Assistant/daily/YYYY-MM-DD.md`.
3. If `/log` is the whole message, do it without asking.
