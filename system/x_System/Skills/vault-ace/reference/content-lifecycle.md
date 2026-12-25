# From capture to archive

## The path of a note

1. **Captured** in `Inbox/`. Speed matters, order does not.
2. **Filed** by triage: right folder, tags, links, tasks taken out. See `x_System/Skills/triage/notes/SKILL.md`.
3. **Used and updated.** New facts go into the existing note, with a date.
4. **Archived.** Finished work moves to an `Archive/YYYY/` folder inside its area. Diary entries stay in `Calendar/YYYY/`. Nothing is deleted.

Something to read moves from `Atlas/R&D/` to `Atlas/Sources/` once it has been used. Add what you took from it, and change its tag from `Research` to `Sources`.

## Layouts

**Meeting**

```markdown
---
date: YYYY-MM-DD
tags:
  - Work/Meeting
---
# Who - Topic

**There:** [[Person]], [[Person]]

## Decided
## Promised (who, what, by when)
## Still open
## Notes

## Related
- [[Company]]

## Sources
- [Recording or transcript](link)
```

**Something to read or try**

```markdown
---
date: YYYY-MM-DD
tags:
  - Research/Article
---
# Title

What it is, who suggested it, and why it might matter. Link.
```

**Diary**

```markdown
---
date: YYYY-MM-DD
tags:
  - daily-note
---
# YYYY-MM-DD

What happened, who was there, what was decided.
```

**Story**

```markdown
---
date: YYYY-MM-DD
tags:
  - Stories
---
# Title

Told in the owner's own voice. Do not add details they did not give.

## Related
- [[Person]]
```

## Sources

Anything that came from outside says where, so it can be checked later.

- Link to the exact message, page or document, not to the app.
- Say what it is: `(work email, 2 March)`, `(shared drive)`, `(web, read 2 March)`.
- Several sources: list them all. Say which one a disputed fact came from.
- No link possible, such as a phone call: write who said it, and when.
