---
name: google-docs
description: Create or update Google Docs from markdown or structured notes with proper heading/list formatting, Drive sharing, and QA checks. Use for call prep docs, briefs, and sales notes that must be delivered as Google Docs.
argument-hint: "[source note or text] [optional existing Google Doc link]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 1.17
last_updated: 2026-12-22
exportable: true
---

> **Credentials note:** Credentials are stored in macOS Keychain (service `harness-secret`). Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.

# Sub-skill: Google Docs

Use this when the user wants a document in Google Docs format, especially when source content starts as markdown in the vault.

## Explicit account routing and access failures

Follow `utilities/gws-auth/SKILL.md` and `security/credential-access/SKILL.md` first. Select `work` or `personal` explicitly through `x_System/Scripts/gws-acct`. Do not use native authentication or config-directory account selection. Never enumerate credential directories or substitute another account after a credential failure.

For a discovery request explicitly spanning work and personal, inspect each intended identity independently and report coverage separately. An inaccessible credential or rejected route does not establish a document sharing gap. A Docs URL's `/u/0/` or `/u/1/` is not authoritative account identity. Only infer a sharing gap from actual API evidence, and preserve uncertainty when coverage is incomplete.

## Default Workflow

1. Resolve input source:
- markdown file path in vault, or
- raw text from user, or
- existing Google Doc link to update.
2. Normalize content before upload:
- remove YAML frontmatter
- convert headings (`#`, `##`, `###`) to document headings
- convert list markers (`-`, `1.`) to real bullets/numbered lists
- strip wiki-link wrappers (`[[...]]`) and inline code ticks when needed.
3. Choose update mode:
- `update-in-place` if user provides a Google Doc link/ID
- `create-new` otherwise.
4. Write to Google Docs using the Docs API (`batchUpdate`).
5. Set sharing. Call and meeting prep goes only to the named people who need it (`--share-with <email>`, repeatable), never an open link, because it holds customer history; `md_to_gdoc.py` enforces this for any prep title. Other documents default to private (shared only with named people via `--share-with <email>`) unless the user explicitly asks for open-link sharing.
6. Run QA checks before returning the link.

## P0: The Reader Contract (documents are artifacts, not audit trails)

A document is written for a reader. If it would embarrass you in front of a senior manager at a top company, it is not finished. Apply this to every Google Doc, whether it is internal or shared, on creation and on every edit.

**Never add a banner, notice, status block, ruling, changelog, or "IMPORTANT" callout at the top of a document. No exception, under any circumstance.** A new ruling or constraint gets folded into the section of the body where it belongs, written as ordinary prose. If it has no home in the body, it does not go in the document at all.

Hard rules for the body:

- No inline ids, hashes, file paths, record ids, call ids, session ids, sha references, or vault paths anywhere in the body.
- No system or process vocabulary leaking into prose: no "dispatched", "ledger", "transcript blocked", "as of", "canon", "supersedes", "per the ruling", "verified end to end".
- No dates stamped into sentences, headings, or titles that do not need them. A guide is "Pitch Gap-Fill Guide", not "Pitch Gap-Fill Guide, 2026-08-24". Drop the date from cross-references to other documents too.
- No editorial notes explaining where a line came from, how it was sourced, what was tightened, or which tool failed to fetch it.
- No bracketed provenance, no "(id 12345)", no "[from the Gong transcript]".
- Preserve the person's own words verbatim when tidying. Formatting is the job, rewriting is not.

If a date or a source genuinely matters, put it in one short line at the end of the document. Never in a banner at the top.

The test before you hand over a link: does this read as though a competent person wrote it for another person?

**Root cause.** Documents get written as audit trails for the author rather than as artifacts for a reader, stamping in every date, id, and provenance note that helped during the build. That is the same defect as the standing deliverable rule: a deliverable is the final clean thing and carries no audit trail (this applies to Google Docs, Sheets, and Slides, not only video or image deliverables). The audit trail belongs in the transcript, the vault note, or the log, never in the document being handed to a person. Never paste internal rulings as banners across reader-facing docs or leave raw machine notes in the body. Avoid dated draft headers naming authors, chat citations, or sections that narrate the internal conversation that produced the document.

**Mandatory pre-publish gate.** Every path that writes a Google Doc body must call `assert_no_trace_markers()` from `x_System/Skills/marketing/create/google-docs/scripts/trace_marker_check.py` on the fully rendered title + body text immediately before the insert/batchUpdate call. It is wired into `md_to_gdoc.py` (the shared converter) and into `google-drive-api/scripts/create_google_doc.py`. A one-off script that builds its own text must import and call it too; do not hand-roll a separate check. If it raises, rewrite the content as a final reader-facing document rather than stripping the flagged phrase and resubmitting the same draft structure.

## P0: Link every reference (interlinking contract)

Whenever a document mentions another document, a sheet, a deck, a page, a recording, a transcript, or any other resource, that mention must be a hyperlink applied to the text itself. Never leave a bare title the reader has to go and find, and never paste a raw URL into the prose.

This works with the Reader Contract above, not against it. An id or URL sitting in the body as text is contamination; that same id turned into a link on the resource's name is exactly what we want. So the fix for most references is conversion, not deletion.

- Wrong: `see the Pitch Assets Overview, id GOOGLE_FILE_ID`
- Wrong: `see the Project Overview (https://docs.google.com/document/d/DOC_ID/edit)`
- Right: the words `Pitch Assets Overview` carrying the link.

Rules:

- Only link when you can resolve the reference to a real URL from Drive, the vault, or data already in hand. If you cannot resolve it confidently, leave the plain text. A wrong link is worse than no link.
- Verify the link resolves before inserting it. A document full of dead links is worse than the problem being fixed.
- Do not go hunting across Drive for every passing mention. Link what resolves cheaply; leave the rest as prose.

Apply links with `updateTextStyle` and `fields: "link"`, setting `textStyle.link.url` over the range of the resource's name.

## Formatting Style Contract (Mandatory)

Every generated Google Doc must follow this style map:

- Title line, `Heading 1`, exactly once at the top
- Primary sections, `Heading 2`
- Subsections, `Heading 3`
- Bulleted content as real bullets, not dash-prefixed text
- Ordered steps as real numbered lists, not inline "1)" text
- Markdown tables converted to real Google Docs tables via `insertTable` + cell text insertion
- No YAML frontmatter in final doc body
- No Obsidian wiki-link syntax in final doc body
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.

Additional formatting requirements:

- One blank line between major sections
- Tables must have exactly one blank line below them
- Lists must have exactly one blank line above and exactly one blank line below
- Prose paragraphs must have exactly one blank line between them
- Exception: compact directory/path listings (for example `Atlas/    What you know`) should stay tightly grouped, with no forced blank line between each row
- Exception: short list-intro lines (for example `Notes are markdown with YAML frontmatter`) should remain directly attached to the bullet list they introduce, with no forced blank line between intro and first bullet
- Exception: compact file listings (for example `SOUL.md    How Claude should communicate`) should stay tightly grouped, with no forced blank line between each row
- Exception: checklist rows (for example `[ ] Item`, `- [ ] Item`, or `☐ Item`) should stay tightly grouped, with no forced blank line between each row
- Keep paragraphs short, maximum 3 to 4 sentences per paragraph
- Preserve source order unless user asks for restructuring
- Use sentence case for headings unless source has established title case

### Spacing Decision Rules (Apply in this Order)

1. Keep compact structural rows grouped with no forced blank lines between adjacent rows:
- directory/path rows, for example `Atlas/    What you know`
- file rows, for example `SOUL.md    How Claude should communicate`
- checklist rows, for example `[ ] Item`, `- [ ] Item`, `☐ Item`
2. Keep short list-intro lines attached to the list/checklist they introduce (no blank line before first item).
3. Apply one blank line below tables.
4. Apply one blank line above and below lists.
5. Apply one blank line between prose paragraphs.

If rules conflict, compact-structure exceptions (rules 1-2) win over generic paragraph spacing.

## API Strategy

**Uses `gws` CLI (Google Workspace CLI) for all Docs and Drive operations. Never use Zapier MCP tools or raw Python googleapiclient.**

### Google Docs API via gws (only path)

**NEVER use Drive HTML upload/import as a substitute. Always use the Docs API for formatting.**

#### Create a new doc

```bash
x_System/Scripts/gws-acct work docs documents create --json '{"title": "Doc Title"}'
```

#### Read doc content

```bash
x_System/Scripts/gws-acct work docs documents get --params '{"documentId": "DOC_ID"}'
```

#### Insert text and apply styles (batchUpdate)

```bash
x_System/Scripts/gws-acct work docs documents batchUpdate --params '{"documentId": "DOC_ID"}' --json '{
  "requests": [
    {"insertText": {"location": {"index": 1}, "text": "Content here\n"}},
    {"updateParagraphStyle": {"range": {"startIndex": 1, "endIndex": 13}, "paragraphStyle": {"namedStyleType": "HEADING_1"}, "fields": "namedStyleType"}}
  ]
}'
```

#### Formatting workflow

1. Parse markdown into structured elements (headings, bullets, numbered lists, bold, plain text).
2. Build the full text string with `\n` between elements.
3. Insert all text at index 1 in one `insertText` request.
4. Apply `updateParagraphStyle` with `namedStyleType` for headings (HEADING_1, HEADING_2, HEADING_3). Reset all non-heading paragraphs to NORMAL_TEXT explicitly.
5. Apply `createParagraphBullets` with `bulletPreset` for bullet and numbered lists.
6. Apply `updateTextStyle` with `bold: true` for bold text ranges.
7. Apply paragraph spacing (see Standard Spacing Values below) in a separate batch after styles.
8. Send style requests in batches of 30 to stay within API limits.

#### Standard Spacing Values (apply on every doc build)

Always apply these via `updateParagraphStyle` with `fields: "spaceAbove,spaceBelow,lineSpacing"` after inserting content. These are mandatory, not optional.

| Style | spaceAbove | spaceBelow | lineSpacing |
|---|---|---|---|
| HEADING_1 | 0pt | 12pt | 120 |
| HEADING_2 | 20pt | 6pt | 120 |
| HEADING_3 | 14pt | 4pt | 120 |
| NORMAL_TEXT (body + bullets) | 0pt | 8pt | 115 |

Apply spacing in one pass after all heading/bullet styles are set. Loop every non-empty paragraph, match its `namedStyleType`, and apply the corresponding spacing row. Batch in groups of 30.

#### BCG-style professional formatting (use for proposals, board docs, investor materials)

When the document needs to look like a consulting deliverable (BCG, McKinsey, Bain quality):

1. **Font:** Set entire doc to Arial via `updateTextStyle` with `weightedFontFamily`.
2. **Font sizes:** H1 = 18pt, H2 = 13pt, H3 = 11pt, body/bullets = 10pt, table cells = 9pt.
3. **Strategic bold:** Bold key figures, metrics, and takeaway phrases throughout body text, not just section labels. Every paragraph should have 2-5 bolded terms that a reader scanning the doc would catch.
4. **Line spacing:** Body paragraphs at 115% line spacing, 6pt space below, 2pt space above. H2 gets 16pt above, 4pt below. H3 gets 10pt above, 2pt below.
5. **Tables:** Bold both the header row AND the first column (term/label column). Use 9pt font in tables for density.
6. **Bullets:** Use real `createParagraphBullets` for any list of 3+ items. Bold the lead-in phrase of each bullet (e.g., "Headcount optimization:").

Apply these via `updateTextStyle`, `updateParagraphStyle` after all content is inserted. Process font/size in one batch, then spacing in another, to avoid index conflicts.

#### Shell escaping with gws

When calling `gws` from Python `subprocess.run`, pass `--json` as a list element directly (not via shell). Use a subprocess argument list beginning with `/bin/bash`, the absolute `gws-acct` path, and the explicit account, followed by API arguments and the JSON payload. Use a clean environment instead of shell=True. This avoids shell escaping issues with parentheses, dollar signs, and nested quotes in JSON payloads.

#### Key batchUpdate request types

- `insertText`: insert text at a location
- `updateParagraphStyle`: apply heading styles (HEADING_1, HEADING_2, HEADING_3, NORMAL_TEXT)
- `createParagraphBullets`: convert paragraphs to real bullet/numbered lists
- `updateTextStyle`: bold, italic, font size, color
- `insertTable`: insert a real table with specified rows and columns
- `deleteContentRange`: remove content (note: cannot include final newline of a segment)

#### Table insertion workflow

Markdown tables must become real Google Docs tables, not text approximations.

1. During text insertion, place a `TABLE_PLACEHOLDER\n` marker where each table should go.
2. After applying all text styles, re-read the doc to find placeholder paragraph indices.
3. Process tables in reverse order (so earlier indices stay valid):
   a. Delete the placeholder text with `deleteContentRange`.
   b. Insert the table with `insertTable` at the same index.
   c. Re-read the doc to get cell start indices.
   d. Fill cells with `insertText` (process cells in reverse row/col order).
   e. Bold the header row with `updateTextStyle`.
   f. After filling the table, insert a blank line (`\n`) immediately after the table's `endIndex` to ensure spacing below the table. Without this, the next paragraph crowds the table border.

#### Shared-drive safety

- Always resolve the doc ID through Drive API with `supportsAllDrives: true`
- If lookup fails, classify the failure through the credential-access procedure; do not switch accounts as a fallback
- Prefer the account where `capabilities.canEdit: true`

```bash
x_System/Scripts/gws-acct work drive files get --params '{"fileId": "DOC_ID", "fields": "id,name,capabilities,driveId", "supportsAllDrives": true}'
```

#### Sharing

Run this open-link command only when the user explicitly requests public link sharing, never for call prep, sales notes, proposals, board docs, or internal documents. Prefer `md_to_gdoc.py --share-with <email>`.

```bash
x_System/Scripts/gws-acct work drive permissions create --params '{"fileId": "DOC_ID"}' --json '{"role": "reader", "type": "anyone"}'
```

## Known Failure Modes (Lessons Learned)

- **Raw markdown in Google Doc**: happens when `.md` is uploaded as plain text via Drive.
  Fix: always use Docs API `batchUpdate` for formatting. Never upload raw files via Drive.
- **Drive HTML import produces inconsistent formatting**: HTML uploaded via Drive gets unpredictably converted. Headings, tables, and lists often render incorrectly.
  Fix: do not use Drive HTML import. Use Docs API `batchUpdate` with `insertText` + `updateParagraphStyle` + `createParagraphBullets`.
- **Scope/auth issues** (`insufficient scopes`): token missing required scopes.
  Fix: inspect the actual granted scopes through the protected consumer. Additional grants require approved provisioning; never run native auth or a browser flow as recovery.
- **Edge-case list formatting**: mixed nested markdown may flatten.
  Fix: normalize to simple top-level bullets/numbered lines before conversion.
- **Shared drive false 404**: doc opens in browser but API returns not found.
  Fix: include `supportsAllDrives=True` on the intended account and inspect API evidence. Report incomplete coverage rather than substituting credentials.
- **deleteContentRange cannot include final newline**: the last `\n` in a segment is protected.
  Fix: exclude the final newline from delete ranges.
- **No spacing below tables**: Google Docs tables have no built-in bottom margin, so the next paragraph sits flush against the table border.
  Fix: always insert a blank line (`\n`) at the table's `endIndex` after filling cells. This must happen after all cell content is written (since writing cells shifts indices).
- **Shell escaping breaks JSON payloads**: using `shell=True` with `subprocess.run` and inline JSON causes syntax errors when content contains parentheses, dollar signs, or apostrophes.
  Fix: use the canonical `gws-acct` wrapper with list arguments, never shell=True. Use the canonical account wrapper with an explicit profile and clean environment. Do not inherit credential or config overrides.

## Screenshot of the finished doc

Every created or edited doc gets a screenshot of the real document in the same reply. Export it to PDF with `x_System/Skills/utilities/api/google-drive-api/scripts/export_file.py <doc-url> <scratch>/doc.pdf`, render pages with `pdftoppm -png -r 110`, save the images under `x_System/Attachments/`, look at them, and attach them. PDF export is cleared. A `route_not_reviewed` error from `gws-acct` only means that wrapper lacks the export route; it is never a reason to skip the screenshot.

## Reshare Rule

After every edit to a Google Doc, always reshare the link in chat. This applies to initial creation, in-place updates, formatting fixes, and any partial edits. Never assume the user can find the link from a previous message.

## Update-In-Place Rule

When user gives an existing Google Doc link, update that document ID in place if possible. Do not silently create a different doc unless update fails; if fallback creates a new doc, state that clearly and provide the new link.

Before in-place update:
- verify doc resolves through Drive API with `supportsAllDrives=True`
- verify edit rights on active token (`capabilities.canEdit=true`)

## QA Checklist

Before returning a link:
- [ ] Doc opens and sharing permissions are correct
- [ ] Content is not raw markdown syntax
- [ ] Headings render as headings, not prefixed text
- [ ] Bullets/numbered lists render as real lists
- [ ] Every list has exactly one blank line above and below
- [ ] Prose paragraphs have exactly one blank line between them
- [ ] Compact directory/path listings are kept tightly grouped (no forced per-row blank lines)
- [ ] Short list-intro lines stay attached to their following bullet list (no forced blank line before first bullet)
- [ ] Compact file listings are kept tightly grouped (no forced per-row blank lines)
- [ ] Checklist rows are kept tightly grouped (no forced per-row blank lines)
- [ ] Tables have one blank line below them
- [ ] Source sections were carried over (no truncation)
- [ ] No em dashes (---) anywhere in the document. Zero exceptions.
- [ ] Paragraph spacing applied: H1 0/12pt, H2 20/6pt, H3 14/4pt, body 0/8pt, all at correct lineSpacing
- [ ] Returned link is the final document link (updated in place when requested)
- [ ] Google Doc link is reshared in chat after every edit, not just on initial creation
- [ ] Heading hierarchy follows H1 > H2 > H3 style map
- [ ] Markdown tables are rendered as real tables

## Script Location Rule

Any helper scripts for this skill must live under:
`x_System/Skills/marketing/create/google-docs/scripts/`

Do not create helper scripts for this skill at vault root.

## Related

- `x_System/Skills/marketing/create/SKILL.md` (content router)
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md` (when output is a deck instead of a doc)

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.
