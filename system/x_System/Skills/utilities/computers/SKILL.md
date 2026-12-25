---
name: computers
description: Manage the computers that share this folder, whether that is one laptop, two computers at home, or several virtual servers. Use when the owner says add a computer, add a server, join, sync, which computer runs this, move this job, give this job a backup, a job did not run, or take a computer out.
user-invocable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Computers

At stake: a job that runs twice sends or edits twice, and a job that runs nowhere fails without a word. The owner decides which computers exist and what each one does. You carry it out.

The guide with every command is `Atlas/Reference/Network and Fleet.md`. Never assume how many computers there are, what they are called, or which system they run.

## Look first

```
.harness/bin/harness network
```

It lists each computer, what it runs, when it was last heard from, and what needs a yes. "Not shared" means there is one computer and nothing to manage.

## Add a computer

1. If the folder is not shared yet, the owner makes an empty private git repository. Then run here: `.harness/bin/harness network start <repository> --name <name>`.
2. The owner gives the new computer its own access to that repository, such as its own deploy key. Never copy a key from one computer to another.
3. On the new computer, in a Founder Harness clone: `python3 -m founder_harness join <repository> <folder> --name <name> --label <what it is good for>`.
4. Show the owner what `.harness/bin/harness network review` lists there. No job runs on the new computer until they accept it with `network accept`.
5. Run `.harness/bin/harness setup` there, then `doctor`. Connect only the accounts its jobs need.

You may not be able to reach the new computer from here. Then give the owner the exact commands to run on it.

## Choose where a job runs

`.harness/bin/harness schedules --enable <job> --on <first>,<backup>`

Then the owner says yes on each of those computers. Pick a computer that stays on for a job that must not be missed. Pick one that has the account, browser or app the job uses. A job that never stops, such as a chat listener, can be on one computer only. After a move it starts there once the old computer has stopped it.

## When a job did not run

Check in this order, and report what you saw, not a guess:

1. `.harness/bin/harness network`: is the job on a computer, and did that computer say yes?
2. Was that computer heard from since the time of the job? Quiet is not proof that it is off.
3. Is that computer holding changes? Until someone accepts them it works from the older version, and right after a join it runs no job at all.
4. Could it reach the private repository? Every run is claimed there first, so without it no job runs.
5. The job's log on that computer: `x_System/Assistant/logs/<job>.log`.

## Never

- Set up a login from one computer to another unless the owner asks for that connection.
- Run `network accept` without showing the owner what `network review` lists.
- Write a computer's name or address into a skill or script. Give it a label and ask `x_System/Scripts/network.py`.
