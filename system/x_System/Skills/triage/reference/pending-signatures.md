# Documents waiting for a signature

A signature is easy to miss and often holds up other people. This keeps one task note per document, from any signing service or a plain attachment.

## When a request arrives

1. **Check that it is real.** Does the owner expect it, from this sender? A request nobody expected is treated as suspect. Never open its link. Ask the sender through an address the owner already had.
2. **Read the document**, not only the message. Say in plain words what the owner would agree to: with whom, for how long, the money, how to get out, and what is unusual.
3. **Make or update one task note**, following `x_System/Skills/task-management/SKILL.md`: `damage`, `due` only if a date is given, `source_link` to the message, and the short reading under `## Current state`.
4. **Say what you recommend**: sign, ask for a change (with the words), or get legal advice.

## Is it still open?

Look at these each time, before you ask the owner:

- a "completed" or "signed by all" message in the mailbox, for the same document
- a signed copy in the files, or in the thread
- the signing service itself, if it is connected
- a newer version, a withdrawn offer, or words such as "we went another way"

Then record it: `python3 x_System/Skills/task-management/scripts/task-liveness.py record --task <id> --verdict done --evidence "..." --source "<link>"`. If you cannot tell, use `unverified` and ask one question. No message is not proof either way.

## Rules

- The owner signs. Never sign, click "agree", or type their name.
- Never open a signing link to test it. Some links work only once. Link the message that holds it.
- Never copy a signing link into a log, a report or a note. It works like a key.
- Ask at most once a day, and only when something changed or the date is close.
