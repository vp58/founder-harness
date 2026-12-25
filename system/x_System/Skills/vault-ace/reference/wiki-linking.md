# Wiki Linking Protocol

Wiki links are the backbone of the knowledge graph. Every note should link to relevant existing notes.

## When Creating Any Note

1. **Scan for people mentions.** Any person named in the note gets a `[[Person Name]]` wiki link on first mention.
2. **Scan for project/company mentions.** Link to `[[YourCompany]]`, `[[Your Project]]`, or other known entities.
3. **Scan for existing note references.** If the content relates to an existing note, link to it.
4. **Add a `## Related` section** at the bottom of substantive notes with wiki links to connected notes.

## Related Section Format

```markdown
## Related

- [[Person Name]]
- [[Project or Company]]
- [[Related Note Title]]
- [[Another Related Note]]
```

## Link Types to Watch For

| What's Mentioned | Link To | Example |
|---|---|---|
| A person by name | Their People profile | `[[Person A]]`, `[[Person B]]` |
| YourCompany | The company note | `[[YourCompany]]` |
| A specific event or story | The story/event note | `[[The night the ferry stopped 2020-01-01]]` |
| A book or article | The R&D or Sources note | `[[Example Book Title]]` |
| A place tied to a story | The story note | `[[Place & Person A]]` |

## Linking Rules

- Wiki links are `[[Exact Note Title]]` -- case-sensitive, must match filename
- Link on FIRST mention in a note, not every mention
- Obsidian resolves links by filename, not path -- moving files doesn't break links
- If you're unsure a note exists, search the vault before linking

[[Work]]
