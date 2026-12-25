---
name: screenshot-sanitizer
description: Sanitize demo screenshots via the image generation skill. Replaces PII (names, emails, companies) with plausible placeholders and cleans UI noise. Makes screenshots presentation-ready for marketing, sales decks, and public demos.
user-invocable: true
argument-hint: "[path/to/screenshot.png] [mode: pii|clean|polish|data-clean|full]"
allowed-tools: Read, Write, Bash
version: 1.2
last_updated: 2026-03-03
---

# Skill: Screenshot Sanitizer

Takes a raw product screenshot and uses the image generation skill to produce a clean, sanitized version suitable for marketing decks, sales materials, and public demos. Replaces real customer data with plausible placeholders and removes visual noise.

## Dependencies

- `x_System/Skills/marketing/create/image/SKILL.md` - required render path, prompt patterns, crop-then-resize
- Input: `x_System/Screenshots/` (default source)
- Output: `x_System/Attachments/sanitized/`

## Rendering Path

Always run sanitization through `x_System/Skills/marketing/create/image/SKILL.md`. Do not pin or hard-code a model in this skill.

## Modes

| Mode | What it does |
|------|-------------|
| `pii` | Replace names, emails, company names, phone numbers with plausible placeholders only. Preserve all layout and visual structure. |
| `clean` | Remove UI noise: browser chrome, notification dots, debug panels, personal Slack visible in background, desktop icons, taskbar. |
| `polish` | Apply brand polish: clean whitespace, align to YourCompany color palette, preserve watermarks and attribution, tidy visual clutter. |
| `data-clean` | Clean list and record content for demo clarity: deduplicate repeated items, simplify unclear labels, normalize product names, and remove internal shorthand/acronyms. |
| `full` | All four modes combined. Default when no mode specified. |

## Prompts

### PII Mode

```
Edit this screenshot to replace all personally identifiable information with realistic but fictional placeholders. Replace:
- Real customer names with fictional character names from popular movies, TV shows, or books (for example: "Leia Organa", "Ellen Ripley", "Hermione Granger", "Tony Stark", "Frodo Baggins")
- Real company names with generic ones like "Acme Corp", "Summit Healthcare", "Blue River Capital"
- Real email addresses with placeholder format: "person@example.com", "person@example.com"
- Real phone numbers with US format placeholders: "555-010-0100"
- Any usernames, account IDs, or internal identifiers with fictional equivalents
- Dollar amounts with approximate fictional values (preserve scale: if original is ~$50K, use "$47,500")

Do not replace people with role labels like "Team Member", "Contact", or "Account Owner". Always use fictional person names.

Preserve all layout, spacing, UI chrome, colors, fonts, and visual structure exactly. Only change the text content of the data fields. The screenshot must look identical except the data is now fictional.
```

### Clean Mode

```
Clean up this screenshot to remove visual noise and make it presentation-ready. Remove or hide:
- Browser address bar, browser tabs, bookmarks bar
- Operating system taskbar, dock, menu bar
- Desktop icons or wallpaper visible in the background
- Notification badges and unread count dots on browser tabs or icons
- Debug panels, developer tools, console windows
- Personal Slack messages or other personal apps visible in the background
- Cursor if visible
- Any partially visible windows behind the main app

Keep the core application interface intact. Fill removed areas with clean white or the app background color. The result should look like a clean product screenshot with no distracting context.
```

### Polish Mode

```
Polish this product screenshot to make it presentation-quality for a sales deck or marketing material. Apply these improvements:
- Clean up any visual compression artifacts or jagged edges
- Ensure the background is a clean white or light neutral if currently messy
- Tighten any visible whitespace inconsistencies in the UI
- Remove any visible scrollbars unless they are part of the content being shown
- Preserve actual application states. If a completed state is needed, use a screenshot captured after loading finishes.
- Ensure text appears crisp and readable

Preserve all actual content and data. Only improve visual quality and presentation polish.
```

### Data-Clean Mode

```
Clean and normalize visible data so the screenshot looks tidy and demo-ready while preserving structure.

- Deduplicate repeated or near-duplicate items in lists and favorites.
- Preserve existing semantic UI icons (list icons, section icons, favorite icons, glyphs) exactly where they exist. Do not remove, replace, or flatten icons.
- Keep list counts intentionally clean:
  - Favorites: if cluttered, collapse to 3 clear, distinct items.
  - Lists: remove duplicates and keep only distinct, understandable entries.
- Replace internal acronyms and jargon with plain labels:
  - Example: "YourCompany Investors" -> "Investors"
  - Remove company-name prefixes unless needed for clarity.
- Normalize product, feature, and demo names so they are readable and generic:
  - Example: "Show you a demo of project alpha" -> "Show you a product demo"
  - Resolve awkward casing, spacing, and punctuation.
- Sweep body text, not only headers. Email previews, snippets, and descriptions must also be sanitized.
- Replace specific internal names with neutral placeholders:
  - Person names -> fictional character names from well-known movies/TV/books (for example "Arya Stark", "Sherlock Holmes", "Katniss Everdeen")
  - Company/product names -> generic labels ("Product Demo", "Customer Portal", "Investors")
- Remove or rewrite unclear fragments so all remaining text reads as intentional UI copy.

Preserve the UI layout and hierarchy. Do not redesign the interface. Make content clean, non-sensitive, and presentation-friendly.
```

### Full Mode (default)

Combine all four prompts into one pass:

```
Edit this screenshot to make it completely presentation-ready for a marketing deck or public demo. Apply all of the following:

1. PII REPLACEMENT: Replace all real names, emails, company names, phone numbers with realistic fictional placeholders. For person names, use fictional character names from popular movies/TV/books (e.g. "Hermione Granger", "Tony Stark"). Do not use role labels like "Team Member". Preserve visual layout exactly.

2. UI CLEANUP: Remove browser chrome (address bar, tabs, bookmarks), OS taskbar/dock/menu bar, desktop icons, notification badges, debug panels, any personal apps visible in background.

3. POLISH: Clean up compression artifacts, ensure crisp white backgrounds, remove scrollbars from non-content areas, tidy whitespace.

4. DATA HYGIENE: Clean visible data content for demo clarity. Deduplicate repeated list items, collapse cluttered favorites to 3 distinct items, remove unclear acronyms/internal shorthand (e.g. "YourCompany Investors" -> "Investors"), and normalize awkward product/demo names into clean human-readable labels.

5. ICON INTEGRITY: Preserve existing UI icons in place. Do not strip icons from list rows, favorites, sections, or nav.
6. TEXT SWEEP: Sanitize all visible text zones, including list rows, favorites, email subject lines, and email/body preview snippets.

The output should look like a professional product screenshot taken directly from a polished demo environment, with no real customer data and no distracting context.
```

## Script

## Sanitization Engine

Invoke the **image generation skill** (`marketing/create/image/SKILL.md`) for all screenshot sanitization. The `image` skill handles:
- Model selection
- API authentication
- Pre-processing (resizing screenshots wider than 1920px)
- Error handling (safety filters, text-only responses)

**PROMPTS:**

The `image` skill should be called with one of the following specialized prompts:

- **pii**: "Edit this screenshot to replace all personally identifiable information with realistic but fictional placeholders. Replace real names with fictional character names from popular movies/TV/books. Do not use role labels like Team Member. Replace companies, emails, and phone numbers. Preserve all layout, spacing, UI chrome, colors, fonts, and visual structure exactly."
- **clean**: "Clean up this screenshot to remove visual noise. Remove browser chrome (address bar, tabs, bookmarks), OS taskbar/dock, desktop icons, and notification badges. Keep the core application interface intact."
- **polish**: "Polish this product screenshot for a sales deck. Clean up compression artifacts, ensure clean white backgrounds, and tidy whitespace. Preserve all actual content."
- **data-clean**: "Clean and normalize visible list and record content for demo clarity. Deduplicate repeated items, collapse cluttered favorites to 3 distinct entries, remove internal acronyms (for example 'YourCompany Investors' to 'Investors'), and normalize awkward product/demo names while preserving layout. Preserve existing UI icons exactly and do not strip them."
- **full**: "Make this screenshot completely presentation-ready. 1. Replace all PII with realistic fictional placeholders. 2. Remove browser/OS chrome and visual noise. 3. Clean up artifacts and tidy whitespace. 4. Perform data hygiene by deduplicating lists/favorites, simplifying unclear labels, and normalizing product/demo names. 5. Preserve existing UI icons and icon positions. 6. Sanitize text in all zones including email preview/body snippet text. Output: a professional screenshot with no real data and no distracting context."

**File structure:**

- **Input**: `x_System/Screenshots/`
- **Output**: `x_System/Attachments/sanitized/{original-stem}-sanitized-YYYY-MM-DD.png`

**Coordination Logic:**

1. Identify the input screenshot and mode (default: `full`).
2. Invoke the **image generation skill** (`marketing/create/image/SKILL.md`) with the selected prompt and the source image data.
3. Run QA checks on the returned image:
   - No sensitive data remains.
   - No original names remain (example failure: an original contact's first name still visible).
   - Lists/favorites are deduplicated and readable.
   - Internal acronyms/company shorthand are simplified.
   - Product/demo names look clean and intentional.
   - Email subject lines and preview/body snippets are sanitized, not just headers.
   - Existing semantic UI icons are still present where they were in the source screenshot.
   - UI still sits on the real screen/canvas surfaces only, never on bezels, device backs, browser chrome shells, or other impossible locations introduced by regeneration.
4. Run a model-based audit pass on the generated image and extract remaining proper nouns, company/product names, and internal acronyms.
5. If either manual QA or audit fails, run a correction pass and re-audit. Repeat until PASS, max 4 total passes.
6. If PASS is not reached, report failure and do not mark completion.
7. Save the final PNG to the `sanitized/` directory.
8. Open the sanitized file immediately using Obsidian URI (`obsidian://open?path=...`), then show the output path and embed the result: `![[{filename}]]`.

## Workflow

### When invoked via /yourcompany/screenshot-sanitizer

1. Identify the input screenshot path from arguments. If none given, list `x_System/Screenshots/` and ask which file to sanitize.
2. Identify the mode from arguments (default: `full`).
3. Run the coordination logic above.
4. Open the sanitized output immediately in Obsidian.
5. Show the output path and embed the result.
6. Ask if the result needs another pass or a different mode.

### Inline (during triage or other skills)

When a screenshot path is mentioned and sanitization is needed, run with `full` mode and return the output path.

## Rules

- Never delete or modify the original screenshot. Output only to `sanitized/`.
- The `image` skill is the single source of truth for model selection and API patterns.
- If the API returns no image (only text), surface the error. Do not silently fail.
- After sanitization, always open the output file immediately in Obsidian via URI, then return the path and embed snippet.
- Never strip existing semantic UI icons from lists, favorites, section headers, or navigation.
- Do not mark completion until QA passes all checks in Coordination Logic step 3.
- Do not mark completion until both manual QA and model-based audit PASS.
- Use explicit forbidden-term checks for known leaks from prior runs (for example: original contact names, internal project codenames, company name, or internal shorthand acronyms).
- For person-name replacements, ensure outputs are fictional character names and not role labels (for example do not output `Team Member`, `Contact`, `Owner` as a substitute for a person).
- Treat impossible UI placement as a hard QA failure. If a regenerated screenshot puts UI on a lid, bezel, chassis, or any other wrong surface, regenerate again.

## Edge Cases

| Case | Handling |
|------|----------|
| Large screenshot (> 1920px wide) | Handled by `image` skill (auto-resize) |
| JPEG input | Handled by `image` skill (pass MIME type, output PNG) |
| Multi-monitor screenshot | Treat as single image; `clean` mode will strip OS chrome |
| Dark mode UI | No special handling needed; prompts work for both light and dark |
| Image-generation request refused (safety filter) | Retry with `pii` only mode (no UI changes) |
| Model returns text only | Raise error, surface to user |

## Related

- `x_System/Skills/marketing/create/image/SKILL.md` - image generation pipeline reference
- `x_System/Screenshots/` - input source folder
- `x_System/Attachments/sanitized/` - output folder

[[Work]]
