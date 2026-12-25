---
name: teams
description: Write and format a Microsoft Teams channel post for the owner, get their yes on the exact text, and check that it arrived. Use for any post or reply in a Teams channel.
version: 2.0
---

# Posting in Microsoft Teams

A post is read by colleagues under the owner's name and cannot be taken back quietly. So the owner says yes to the exact words, and you check the result in the channel.

## Steps

1. Only draft when the owner asked, or a job they turned on calls for it.
2. Read the channel first: `x_System/Skills/utilities/api/teams-api/scripts/read_channel.py`. The point may have been made already, or belong as a reply.
3. Write it in the owner's voice. If someone helped, answered or gave their time, say what they did and thank them first. Never a stock phrase.
4. Format it, below, and stage a card as in "Posting" of `x_System/Skills/utilities/api/teams-api/SKILL.md`. Any change to the text needs a new card.
5. After the tap, read the message back from the channel before you say it was posted. Give the owner its link.

Never draft anything that agrees to buy, asks for a price or picks a plan, unless the owner asked for exactly that with that vendor. See `Atlas/Reference/Purchase Intent Gate.md`.

## Format

Pass `--teams-html`. Plain text arrives as one block. Markdown does not work: `**bold**` shows its stars.

- Safe: `<p>`, `<br>`, `<b>`, `<i>`, `<u>`, `<s>`, `<ul>`, `<ol>`, `<li>`, `<a href="...">`, `<blockquote>`, `<pre>`, `<code>`.
- Teams drops or changes the rest: styles, classes, tables, pictures by address, large headings.
- Write `&amp;` and `&lt;` for & and < in the text.
- `--teams-subject` puts a bold title on the post. Use it on anything long.

## Checking the result

- Teams changes spaces and line breaks, so compare the words without tags and extra spaces, and the links one by one.
- An answer that says "created" shows that Microsoft took the post, not how it looks. The final look depends on the reader's app, so say you checked the words, not the look.

## Corrections

Agents never edit or delete a post. Stage a short correction as a reply in the same thread, or ask the owner to edit it in Teams.
