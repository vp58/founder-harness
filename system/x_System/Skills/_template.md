# Skill template

Copy this into `x_System/Skills/<area>/<skill-name>/SKILL.md`. Then run `python3 x_System/Assistant/bootstrap/build_skills.py` so every agent can find it.

```markdown
---
name: skill-name
description: What it does, and the words you would use to ask for it.
user-invocable: true
allowed-tools: Read
version: 1.0
---

# Skill name

What this does and when it runs, in one paragraph.

## What good looks like

The result you would be happy to receive, and one real example.

## Steps

1. Check what already happened, so nothing is done twice.
2. Do the work.
3. Check the end result where it really lives, not in a log.

## Never

- What it must not do without your approval.

## Learned

- Dated corrections, newest first.
```
