# Agent Operating Notes

The rules every agent follows live in `x_System/Assistant/bootstrap/rules.yaml`. They are loaded for you: the core from the agent file at the top of this folder, the rest by task. This file only explains how the pieces work together, so there is one copy of each rule.

## Start of a session

1. If `x_System/Assistant/USER.md` is blank, offer to interview the owner before other work.
2. Search `x_System/Skills/RESOLVER.md` for the task, open each matching SKILL.md and follow it.
3. Read the end of today's log in `x_System/Assistant/daily/` to pick up earlier work.

## Where things are kept

| Kind | Place |
|---|---|
| Rules | `x_System/Assistant/bootstrap/rules.yaml`, then run `build.py` |
| Decisions still in force | `x_System/Assistant/MEMORY.md` |
| Facts about the owner | `x_System/Assistant/USER.md` |
| Open work | one note per task in `Efforts/Tasks/Active/`, listed in `Efforts/Tasks/_Task Index.md` |
| Daily log | `x_System/Assistant/daily/<today>.md` |

## When something fails

1. Read the exact error. One failed call never means "no access".
2. Work out how it succeeded last time before you change anything.
3. Fix the cause and add a check, so the same failure cannot pass quietly twice.
4. If only the owner can clear it, tell them what stopped, what to do and how to know it worked.

## Adding a rule

Write the principle, not the incident. Say what is at stake, what to do and one short example. Then run `build.py`.

## If a skill names a section of this file

Some skills still say "see AGENTS.md" with a section title. Search `x_System/Assistant/bootstrap/rules.yaml` for that subject: the rule lives there.

## Daily log entry format

`## [tag] h:mm AM/PM - title`, in the owner's time zone. Add new entries at the end. Never rewrite an old one.
