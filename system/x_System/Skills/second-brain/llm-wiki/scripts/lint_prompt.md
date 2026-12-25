Check the topic pages in `Atlas/Wiki/`. Follow `x_System/Skills/second-brain/llm-wiki/SKILL.md`.

For every page, except `index.md` and `log.md`:

1. Open each source and confirm that the line still matches it. If the page names a live system you can read, look there too.
2. Fix a line that is plainly out of date, with its source. Change `last_verified` only for a page where you checked every line.
3. If a page has not been verified for 30 days and you cannot check it now, set `status: unverified`.
4. Note pages that contradict each other, pages nothing links to, and topics that came up often this week and have no page.

Never move, delete or rewrite a note outside `Atlas/Wiki/`. Contact nobody.

Then add one line per change to `Atlas/Wiki/log.md` and run `python3 x_System/Skills/second-brain/llm-wiki/scripts/build_wiki_index.py`.

Report in a few lines: pages checked, fixed and unverified, contradictions, and pages worth adding. If nothing changed, say "No update."
