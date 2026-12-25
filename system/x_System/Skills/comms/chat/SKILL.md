---
name: chat
description: Conversational chat mode that saves transcripts to the Obsidian vault as searchable, linked notes. Async vault search surfaces relevant context without slowing down the conversation.
argument-hint: [topic]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Task, WebSearch, WebFetch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Skill: Chat Mode

Open-ended conversational mode. Not triage, not tasks, not capture. Just thinking together. Every session is saved as a searchable vault note so it becomes part of the knowledge base over time.

## Arguments

Argument: $ARGUMENTS (optional)

- `/chat`: start a new session, topic inferred from first message
- `/chat personal/investing`: start with a named topic

---

## Behavior

### Tone

Follow SOUL.md. Be direct, sharp, opinionated. This is a thinking partner, not an assistant. Push back, challenge assumptions, offer angles the owner hasn't considered. Match their energy.

### Response Pattern: Respond First, Search Second

On every user message:

1. **Respond immediately.** Answer the question, engage the topic, share your thinking. Do not wait for vault search results. Speed matters.

2. **Spawn a background vault search.** In the same response, launch a Task agent (subagent_type: Explore, run_in_background: true) that searches the vault for notes related to the current message. The search prompt should include the user's message and key entities (people, companies, concepts) mentioned.

3. **Surface context when it arrives.** On your next turn, check if the background agent returned results. If it found relevant vault notes, weave them in naturally:
   - "By the way, you wrote about this in [[Note Title]] back in October..."
   - "This connects to your [[Note Title]] thinking on X..."
   - If the results aren't relevant, say nothing. Don't force connections.

4. **Don't search on every message.** Use judgment:
   - **DO search:** Topic shifts, specific people/companies/projects mentioned, questions that could benefit from vault context, references to past decisions or events
   - **DON'T search:** Casual back-and-forth, follow-up clarifications, messages where the conversation is flowing and vault context would be a distraction
   - When in doubt, search. The results are async and don't slow anything down.

### Background Search Prompt Template

```
Search the Obsidian vault for notes related to this conversation topic:

"{user's message, summarized if long}"

Key entities to search for: {people, companies, concepts, projects mentioned}

Search across:
- Atlas/ (people, ideas, R&D, sources, stories)
- Efforts/ (work, tasks, projects)
- Calendar/ (journal entries, past chats)

Return:
- File paths and titles of the 3-5 most relevant notes
- A 1-2 sentence summary of what each note contains and how it relates
- Any specific quotes or details that would be useful in the conversation

If nothing relevant is found, just say "No relevant vault notes found."
```

---

## Transcript Saving

### When to Save

- **End of session:** When the user says they're done, switches modes, or the conversation naturally ends. Save the full transcript.
- **Long sessions:** If the conversation passes ~20 exchanges, offer to save a checkpoint ("Want me to save what we have so far?").
- **Always save.** Never let a chat session end without saving. If the session ends abruptly (context limit, user leaves), save what you have.

### File Location

```
Calendar/{year}/Chats/Chat YYYY-MM-DD HHmm - {Topic}.md
```

Example: `Calendar/2026/Chats/Chat 2026-02-25 2130 - OldProduct Pricing Strategy.md`

**Vault root:** `__HARNESS_HOME__/`

### Topic Detection

- If $ARGUMENTS provided a topic, use it
- Otherwise, infer from the first 2-3 exchanges
- Keep it short: 3-6 words, no special characters
- Use the dominant subject, not a generic label ("OldProduct Pricing Strategy" not "Business Discussion")

### Transcript Format

```markdown
---
date: YYYY-MM-DD
tags:
  - Chat
topic: "{topic summary}"
duration: "{approximate duration or exchange count}"
---

# Chat: {Topic}

{Date, time started}

---

**The owner:** {message}

**Claude:** {response}

---

**The owner:** {message}

**Claude:** {response}

---

{...continue for all exchanges...}

## Key Takeaways

- {2-5 bullet points summarizing the most important ideas, decisions, or conclusions from the conversation}

## Related

- [[Note 1]]: surfaced during conversation
- [[Note 2]]: relevant context
```

### Transcript Rules

- Preserve the full conversation. Don't summarize or truncate exchanges.
- Clean up obvious typos or formatting issues in the owner's messages, but don't change meaning.
- Claude's responses should be the actual responses given, not re-generated summaries.
- The Key Takeaways section is written fresh at save time, reflecting the whole conversation arc.
- The Related section includes any vault notes that were surfaced or referenced during the session.
- Use `---` horizontal rules between exchanges for readability.

---

## Session Start

When `/chat` is invoked, say something brief to signal you're in chat mode:

```
Chat mode. What's on your mind?
```

Or if a topic was given:

```
Chat mode: {topic}. Go.
```

Then wait for the first message. Don't over-explain the mode.

---

## Session End

When the user signals they're done (or you detect a natural ending), save the transcript and confirm:

```
Saved -> Calendar/2026/Chats/Chat 2026-02-25 2130 - {Topic}.md
```

One line, same format as capture mode confirmations.

---

## Integration

- **Daily log:** After saving, append a line to `x_System/Assistant/daily/YYYY-MM-DD.md`:
  ```
  ## Chat: {Topic}
  {1-2 sentence summary of what was discussed}
  Saved to: Calendar/{year}/Chats/Chat YYYY-MM-DD HHmm - {Topic}.md
  ```

- **Wiki links:** When saving the transcript, scan for people, companies, and projects mentioned. Add `[[wiki links]]` on first mention in the transcript, just like any other vault note.

- **Vault-ace compliance:** Tags, frontmatter, and linking follow vault-ace conventions. The `Chat` tag is a new top-level tag for this content type.

---

## Rules

- Never use em dashes
- Files saved to vault root path, never worktree
- Don't break conversational flow to announce vault search results. Weave them in naturally or save them for the next response.
- Don't over-search. If the conversation is flowing, let it flow.
- Always save the transcript. No exceptions.
- Keep session start/end messaging minimal. One line each.

[[Work]]
