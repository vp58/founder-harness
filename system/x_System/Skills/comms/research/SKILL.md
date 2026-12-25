---
name: research
description: Research and enrich R&D items in Atlas/R&D/. Detects source type (YouTube, website, book, podcast, etc.), pulls content, writes summaries and key takeaways, and updates the daily brief.
argument-hint: [count or "Title"]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Skill: R&D Research

Processes pending items in `Atlas/R&D/` by detecting the source type, fetching or researching content, and enriching each note with a summary, key takeaways, and relevance to the owner.

**Read referenced skills as needed during execution.** This skill uses:
- `x_System/Skills/marketing/channels/youtube/transcript/SKILL.md` for YouTube videos
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md` for Google Docs
- `x_System/Skills/vault-ace/SKILL.md` for filing and tagging conventions

## Arguments

Argument: $ARGUMENTS (default: all pending)

- `/research`: process all pending items
- `/research 5`: process only the 5 oldest pending items (batch size limit)
- `/research "Title"`: process a specific item by title (partial match OK)

## Vault Root

Always use: `__HARNESS_HOME__/`

---

## Safety Tiers

### Tier 1 (no confirmation needed)
- Scan R&D folder, read notes, detect source types, count pending items
- Fetch web content, pull YouTube transcripts, run web searches
- Read existing vault notes for context

### Tier 2 (soft confirmation, present plan, wait for "OK")
- Enrich notes with summaries and takeaways (batch approval before writing)
- Update frontmatter status fields
- Upsert `## Research` section in daily brief

---

## Step 1: Scan and Identify Pending Items

Glob `Atlas/R&D/*.md` and read the frontmatter of each file. An item is pending if:
- It has `status: pending` in frontmatter, OR
- It has no `status` field at all

Sort pending items by file modification date (oldest first).

### Apply argument filter

- If $ARGUMENTS is a number N: take only the N oldest pending items
- If $ARGUMENTS is a quoted string: find items whose title contains that string (case-insensitive)
- If $ARGUMENTS is empty or "all": take all pending items

### Present scan results

```
R&D RESEARCH QUEUE
Total items in Atlas/R&D/: [X]
Pending research: [Y]
Processing: [Z] items (argument: {all | N | "title"})

| # | Title | Source Type | Age |
|---|-------|-------------|-----|
| 1 | A Thousand Brains Book | Book | 4 years |
| 2 | DIY Project | Website | 8 months |
| 3 | Some YouTube Video | YouTube | 2 weeks |

Proceed? [Yes / Edit list / Skip]
```

---

## Step 2: Detect Source Type

For each pending item, read the full note content and classify:

| Detection Logic | Source Type | Tag |
|----------------|-------------|-----|
| URL contains `youtube.com` or `youtu.be` | YouTube | `R&D/Video` |
| URL contains `instagram.com` | Instagram | `R&D/Website` |
| URL contains `docs.google.com` | Google Doc | `R&D/Article` |
| URL contains `podcasts.apple.com` or `spotify.com/episode` or "podcast" in title/tags | Podcast | `R&D/Podcast` |
| Has a URL (any other domain) | Website/Article | `R&D/Article` or `R&D/Website` |
| No URL + title suggests a book (contains "Book", author name pattern "Title - Author", or known book title) | Book | `R&D/Book` |
| No URL + title suggests a show/movie (contains "show", "movie", "series", "watch", "episodes") | Watch | `R&D/Watch` |
| No URL + none of the above | Generic | `R&D` |

**Where to find the URL:**
- Frontmatter `url` or `source_url` field
- Frontmatter `source` field if it's a URL
- First URL found in the note body (scan for `http://` or `https://`)

---

## Step 3: Research Each Item

Process items sequentially. For each item, use the appropriate strategy:

### YouTube Video

1. Extract video ID from URL (after `v=` or after `youtu.be/`)
2. Pull transcript using the youtube-transcript skill:
   ```python
   from youtube_transcript_api import YouTubeTranscriptApi
   import warnings
   warnings.filterwarnings('ignore')
   api = YouTubeTranscriptApi()
   transcript = api.fetch(video_id)
   full_text = ' '.join(seg.text for seg in transcript)
   ```
3. If transcript fails (captions disabled), fall back to WebSearch for the video title + "summary"
4. Summarize the transcript into 2-4 paragraphs
5. Extract 3-5 key takeaways
6. Note the channel name, video duration, and publication date if available

### Website/Article

1. Fetch the URL using WebFetch with prompt: "Extract the full article content, including title, author, publication date, and main text. Summarize in 2-4 paragraphs and list 3-5 key takeaways."
2. If WebFetch fails (paywall, 404, etc.), fall back to WebSearch for the article title + domain
3. Summarize the content

### Instagram

1. Try WebFetch on the URL (often limited due to auth)
2. If content is insufficient, WebSearch for the post description or username + context
3. Note limitations in the summary ("Instagram content; limited preview available")

### Google Doc

1. Use the Google Drive API skill to fetch the document content
2. Summarize the content
3. Note the document title and owner

### Book

1. WebSearch for: "{book title} book summary key ideas"
2. WebSearch for: "{book title} book review"
3. Synthesize findings into a summary covering: what the book is about, the author's main thesis, and why it matters
4. Extract key ideas and notable quotes if found
5. Note the author, publication year, and page count if available

### Podcast

1. If a URL is available, try WebFetch for show notes or episode page
2. WebSearch for: "{podcast title} episode summary" or "{podcast name} {episode title} notes"
3. Summarize the episode content, speakers, and main discussion points
4. Extract key quotes or insights if available

### Generic (no URL, not a book)

1. WebSearch for the note title or main keywords in the note body
2. Gather context and write a brief summary of what this appears to be about
3. If it's clearly a concept or idea (not a content item), note that and suggest it may belong in Atlas/Ideas/ instead

---

## Step 4: Enrich Each Note

After researching, rewrite each note with the enriched template. Preserve any existing content that adds value (personal notes, email excerpts, context about who recommended it).

### Enriched Note Template

```markdown
---
date: {original date from frontmatter, or today if none}
tags:
  - R&D
  - R&D/{type: Book, Article, Video, Podcast, Website, Watch, Tool}
  - {any additional existing tags worth keeping}
status: researched
researched_date: YYYY-MM-DD
source_url: {URL if available}
---

# {Title}

## Summary

{2-4 paragraph summary of the content. Write in clear, direct prose. No em dashes.}

## Key Takeaways

- {3-5 bullet points of the most important ideas}

## Relevance

{1-2 sentences on why this matters to the owner specifically. Connect to the owner's work, documented interests, or goals. Reference USER.md and MEMORY.md context if needed. If unclear, write a general relevance statement about the topic.}

## Source

{URL, author, publication date, channel/publication name. Whatever provenance info is available.}

## {Preserved Sections}

{If the original note had personal notes, email excerpts, or other unique content, preserve them here under their original heading or a "Original Notes" heading.}

## Related

- [[relevant vault notes found by searching the vault]]
```

### Template Rules

- **Preserve original content.** If the note already has personal notes, transcripts, or context, keep them. The research adds to the note; it doesn't replace unique content.
- **Search the vault for Related links.** Use Grep/Glob to find 2-4 existing notes that connect to this item's topic, people, or themes.
- **Use existing tags plus the R&D subtype.** If the note already has `Wellness` or `Work/Strategy` tags, keep them alongside the R&D tag.
- **Keep the `From/DayOne` tag** if present (legacy import marker).
- **If the note was already well-researched** (has a summary, takeaways, transcript), just add the `status: researched` field and `researched_date` to frontmatter. Don't re-summarize good existing content.

### Already-Researched Detection

Before rewriting, check if the note already has substantive content (500+ characters of body text excluding frontmatter, URLs, and location lines). If so:
- Read the content carefully
- If it already has a summary and takeaways (like a previously summarized podcast note), just add/update frontmatter fields (`status`, `researched_date`, `source_url`) and skip rewriting
- If it has raw content but no summary (like a DIY project note with just a parts list), add a summary and takeaways above the existing content

---

## Step 5: Update Daily Brief

After processing all items, upsert the `## Research` section in today's daily brief at `Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md`.

If the daily brief doesn't exist yet, don't create one just for this. Instead, note the research results in the daily log (Step 6).

If the daily brief exists, update the `## Research` section in place (replace existing section body or create once if missing):

Use section-upsert helper:

```bash
python3 x_System/Skills/triage/reference/upsert_daily_brief_section.py \
  "Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md" \
  --heading "## Research" \
  --content-file /tmp/research_section.md
```

Example:
```markdown
## Research

- **The Clockwork Orchard**: A fictional book about coordinating mechanical gardeners. Useful for illustrating distributed decision-making. [[The Clockwork Orchard - Fictional Reading Notes]]
- **DIY Project**: A community-sourced parts list for a budget build. Useful for comparing materials and costs. [[DIY Project - Parts List]]
```

---

## Step 6: Update Daily Log

Append a session summary to `x_System/Assistant/daily/YYYY-MM-DD.md`:

```markdown
## Research

Processed [X] R&D items via /research.
- {Title 1} ({source type}): researched
- {Title 2} ({source type}): researched
- {Title 3} ({source type}): skipped (already researched)
```

---

## Step 7: Present Results

After all items are processed, show a summary:

```
RESEARCH COMPLETE

| # | Title | Type | Status | Notes |
|---|-------|------|--------|-------|
| 1 | A Thousand Brains Book | Book | Enriched | Added summary + takeaways |
| 2 | DIY Project | Website | Enriched | Added summary above parts list |
| 3 | Research Podcast | Podcast | Skipped | Already well-researched |

Items processed: [X]
Items enriched: [Y]
Items skipped (already done): [Z]
Daily brief updated: Yes/No
```

---

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| WebFetch failure | URL returns error or empty content | Log as "unable to fetch", mark item as needing manual review |
| Transcript unavailable | YouTube video has no captions | Note in R&D card: "No transcript available", use title and description only |
| Duplicate detection | Item already exists in Atlas/Sources/ with same title | Skip processing, mark as "already researched" |
| Rate limit (web search) | 429 from search provider | Wait 30 seconds, retry once |
| Invalid URL | Malformed URL in R&D note | Flag to user, skip item |

---

## Rules

- Never use em dashes in any output, notes, or file content
- Files saved to vault must use vault root path, never worktree path
- Never delete existing content from notes; only add to them
- Never delete vault files without explicit confirmation
- All tags follow the vault-ace taxonomy
- Wiki links use exact note titles: `[[Exact Title]]`
- Search the vault before adding wiki links to confirm the note exists
- For YouTube videos, always attempt transcript first before falling back to search
- Batch size limit: if processing more than 10 items, pause after every 10 and ask to continue

[[Work]]
