# Output Template

The vault note template for processed Loom videos. Used by the main skill workflow in Step 6 (BUILD DOCUMENT).

## Template

```markdown
---
date: {YYYY-MM-DD}
tags:
  - Work/Recording
  - Work/Loom
source_url: {loom_url}
duration: {MM:SS}
transcript_source: {yt-dlp-vtt | mcp-loom | whisper}
---

# {Video Title}

**Recorded:** {date if available, otherwise "Unknown"}
**Duration:** {MM:SS}
**Presenter:** {name if identifiable, wiki-linked}

## Summary

{2-3 paragraph summary of the full video content. What is being shown, why it matters, key decisions or demonstrations. Written in clear, direct prose. No bullet points here.}

## Key Takeaways

- {Takeaway 1}
- {Takeaway 2}
- {Takeaway 3}
- {Up to 5 total}

## Sections

### 1. {Section Title}

![[loom-{slug}-01.png]]

{Transcript excerpt for this section, cleaned up for readability. Remove filler words and false starts but preserve meaning. Written as flowing text, not raw transcript lines.}

**Key point:** {One sentence summary of what this section covers.}
<small>{start} to {end}</small>

### 2. {Section Title}

![[loom-{slug}-02.png]]

{Transcript excerpt for this section.}

**Key point:** {One sentence summary.}
<small>{start} to {end}</small>

{Repeat for each section...}

## Full Transcript

<details>
<summary>Expand full transcript</summary>

[00:00] {text}
[00:15] {text}
[00:32] {text}
...

</details>

## Related

- [[relevant vault notes]]
- [[people mentioned]]

## Sources

- [Loom recording]({loom_url}) (Loom)

[[Work]]
```

## Template Rules

1. The **Sections** area is the reusable content. Each section should be self-contained enough to copy into a Slack message, email, or other note without needing surrounding context.
2. Section titles should be descriptive actions or topics, not timestamps. Good: "Setting Up the Integration". Bad: "2:30 to 4:15".
3. Screenshot embeds go immediately after the section heading, before the transcript text.
4. The full transcript goes in a collapsed `<details>` block to keep the note scannable.
5. Timestamp format in sections: `MM:SS` for videos under 1 hour, `H:MM:SS` for longer.
6. If the presenter is identifiable (from Loom metadata or name in recording), wiki-link them using their verified name, e.g. `[[Presenter Name]]`.
7. If specific products, features, or companies are mentioned, wiki-link on first mention: `[[YourCompany]]`.
8. Never use em dashes in any part of the output.
9. Tags must be YAML list format in frontmatter.
10. Always include the Sources section with the original Loom URL labeled `(Loom)`.
11. Include `source_url` in frontmatter for machine-readable access.
12. The `transcript_source` field records which method was used: `yt-dlp-vtt`, `mcp-loom`, or `whisper`.

## Screenshot Naming

Pattern: `loom-{slug}-{NN}.png`

Where:
- `{slug}` is derived from the video title: lowercase, spaces to hyphens, strip special characters, max 40 characters
- `{NN}` is zero-padded two-digit sequence (01, 02, 03...)
- Files saved to: `x_System/Attachments/`

Example: Video titled "Q1 Product Demo for Team" produces `loom-q1-product-demo-for-team-01.png`
