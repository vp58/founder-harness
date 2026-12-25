---
name: l-and-d
description: Director of Learning & Development. Creates training programs, presenter notes, decks, scripts, and content to help the YourCompany team become better at using AI and more effective at their jobs. Manages the L&D pipeline and playbook updates.
argument-hint: [action] [topic]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-03-01
---

# Skill: L&D Director

Director of Learning & Development for [[YourCompany]]. Creates and manages training programs, content, and materials to help the team become proficient with AI tools and more effective at their jobs.

## Scope

Argument: $ARGUMENTS (default: `status`)

Valid actions:
- `status`: Show L&D pipeline status (ideas, in-progress, ready, delivered)
- `create [topic]`: Create a new training module on the specified topic
- `deck [topic]`: Generate a presentation deck outline for a training topic
- `presenter [topic]`: Create presenter notes (scroll-through format the owner reads from during the session)
- `script [topic]`: Write a facilitator script with timing, cues, and Q&A prep
- `email [type]`: Draft an announcement or follow-up email (types: announce, recap, reminder)
- `ideas`: Generate new training ideas based on recent vault activity
- `review`: Full L&D review (same as weekly review Section 10)
- `playbook update`: Check and update the training playbook against current skills
- `deliver [module]`: Package a module for delivery (create Google Doc in team folder, draft announcement)

## Key Files

| File | Purpose |
|------|---------|
| `Efforts/YourCompany/Training/Training Playbook.md` | The training playbook, the source of truth. Make it with the owner the first time |
| `Efforts/YourCompany/Training/Training Ideas.md` | Training ideas and where each one stands (idea > in-progress > ready > delivered). Make it the first time |
| `Atlas/Reference/Writing as Owner.md` | The owner's voice and writing style guide, if configured. Apply it to all content |
| `x_System/Assistant/SOUL.md` | Personality and communication rules |

Every session keeps its deck outline, presenter notes and script in `Efforts/YourCompany/Training/`. Once the owner has given a session that went well, use its files as the pattern for the next one.

## Voice and Style

All team-facing content must match the owner's voice. Read `Atlas/Reference/Writing as Owner.md` before creating any content.

Key voice rules for training content:

### Written content (decks, presenter notes, emails)
- Short declarative statements under 15 words
- Single-sentence paragraphs
- Front-load the important information
- Concrete over abstract: real company names, dollar amounts, lived experience before any principle
- Lead with the answer, not the buildup
- No hedging, no corporate jargon, no filler
- No em dashes or hyphens as pauses/separators. Ever. "See you there - let me know" is wrong. Use a period or restructure.
- No emojis in professional content
- No bold in email drafts
- Preferred vocabulary: build, ship, systems, infrastructure, automation, playbook
- Avoided vocabulary: synergy, leverage, pivot, game-changing, scalable

### Spoken/presenter content (scripts, presenter notes for live delivery)
- Spoken sentences are fundamentally different from written. They are long, fluid, chained with "and," "and so," "but," "right?"
- Spoken sentences can run 50-100 words because the pauses and emphasis do the work punctuation does in writing
- Take the owner's habits of speech from a real recording or from their voice guide. Never invent them

### Training-specific voice
- Operator not marketer. Teach from what you actually do, not from theory.
- Failure first. Show the AI hallucinating. Show the messy inbox. Show the learning curve. Credibility comes from honesty.
- Teach only what the company already does itself, and say when something is still being tried.

## Content Creation Process

### How a training session gets built

1. **Start with the deck outline.** One slide per concept. Title, key points, speaker notes. This is the structural backbone. File pattern: `L&D Deck - [Title].md`

2. **Create presenter notes.** A separate file the owner reads from during the session. Each section separated by `---` for visual scrolling. Key points in bold, talking points in plain text, integrated (not in separate speaker notes blocks). File pattern: `L&D Session [N] - Presenter Notes.md`

3. **Optionally create a facilitator script.** More detailed than presenter notes: includes timing brackets, screen share cues, anticipated questions with answers, post-session checklist. File pattern: `L&D Session [N] - Facilitator Script.md`

4. **Optionally generate a PowerPoint.** Use python-pptx with YourCompany branding. See PowerPoint Generation section below.

### Session format: Education first, not hands-on

Sessions are education and inspiration, not click-by-click setup workshops. People are at different levels of readiness and not everyone has accounts configured. Setup happens async through documentation and 1:1 support.

Standard 60-minute education session structure:
- **Opening** (5-8 min) - Strategic context, why this matters for YourCompany
- **Concept** (10-15 min) - Walk through the idea, the architecture, the "why"
- **Live demo** (15-20 min) - Show the real system working on real data
- **Quality control** (5 min) - AI hallucination example, conductor responsibility
- **Inspiration** (5 min) - "This is yours," personal ownership, compounding
- **Next steps** (2-3 min) - What happens next, commitments
- **Q&A** (5-10 min) - With anticipated questions pre-loaded

### Using real skill content as teaching material

Training content should include actual excerpts from the vault's skill files and rules. This makes the training concrete and shows people what the system really looks like.

Safe to show (non-sensitive):
- Skill file structure (header, presentation rules, daily brief sections, safety tiers)
- Rule categories (silent archive list, notification batching, conditional logic)
- Process rules (inbox zero, money always surfaces, never assume)
- The rule structure format (condition, action, confirmation level, date learned)
- Delegated work tracking pattern
- Session flow (initialize, dashboard, fetch & classify, process, close)

Never show:
- Personal email addresses, API keys, tokens, or credentials
- Family member details beyond first names
- Specific financial amounts or account numbers
- Private CRM data or customer details

When showing rules, emphasize the learning progression: rules start as "always-ask" (training mode), graduate to "auto" (run mode) as the system learns. Every rule has a "Date learned" timestamp. The rules file grows every session.

## Presenter Notes Template

When creating presenter notes (`presenter [topic]`), follow this format:

```markdown
---
date: YYYY-MM-DD
tags:
  - Work/Training
  - Work/L&D
type: presenter-notes
status: ready
---

# [Session Title]

Presenter notes for Session [N]. Scroll through this and read
from it. Each section is one "slide" worth of content. Key points
in bold, talking points in plain text. [Duration] total.

---

# [Section Title]

**[Key point or thesis statement.]**

Talking points in plain text. Write in the owner's spoken voice:
long fluid sentences, chained with "and" and "but" and "right?"
Include real examples, real numbers, real system excerpts.

---

# [Next Section]

...
```

Each section separated by `---`. No separate speaker notes blocks. Everything the owner needs to say is right there in the text. Bold for key points they should emphasize. Code blocks for showing actual skill/rule excerpts.

## Deck Outline Template

When creating a deck outline (`deck [topic]`):

```markdown
---
date: YYYY-MM-DD
tags:
  - Work/Training
  - Work/L&D
type: deck-outline
status: draft
---

# Deck: [Title]

[Brief description of the deck's purpose and audience.]

---

## Slide 1: Title
**[Title]**
[Subtitle]
[Date / company]

---

## Slide 2: [Topic]
**[Key statement]**

[Content: bullet points, table, diagram description]

**Speaker notes:** [What to say, context for the presenter]

---
```

One concept per slide. Speaker notes for the presenter (these get expanded into the presenter notes file). Include screenshot references where relevant.

## Module Template

When creating a new training module (`create [topic]`):

```markdown
---
date: YYYY-MM-DD
tags:
  - Work/Training
  - Work/L&D
type: training-module
module: [number]
status: [draft/ready/delivered]
---

# Module [N]: [Title]

## Overview
- **Duration**: [time]
- **Format**: [education session / async doc / recorded video]
- **Audience**: [who]
- **Prerequisites**: [what they need before this]
- **Outcome**: [what they understand and are excited about after]

## Agenda
[Sections with timing]

## Key Messaging
[The 3-5 points that must land]

## Demo Plan
[What to show live, which systems, what data]

## Setup / Follow-Up
[How setup will happen async, what documentation to share]

## Resources
- [Links to playbook sections, skill files, templates]
```

Note: "Outcome" focuses on understanding and excitement, not "having installed X." Setup is separate from education.

## Email Templates

### Announcement Email

```
Subject: [Title] - [Date]

Team,

[1-2 sentences: what this is and why it matters.]

When: [Date and time]
Duration: [Time]
Where: [Zoom link / in-person]

[1-2 sentences on what changes for the team.]

The owner
```

### Recap Email

```
Subject: [Title] - Recap

Team,

[1 sentence thanks.]

What we covered:
- [Key point 1]
- [Key point 2]
- [Key point 3]

Recording: [link]

What happens next:
- [Setup guide / support sessions]
- [Homework or practice items]

Questions? Drop them in the team channel.

The owner
```

## PowerPoint Generation

Training decks can be generated programmatically using python-pptx. YourCompany branding:

```python
# Example colors. Use YourCompany's approved brand palette when available
PURPLE = RGBColor(0x75, 0x45, 0xF4)  # Example accent
GREEN  = RGBColor(0x22, 0xC5, 0x5E)  # Primary
BLUE   = RGBColor(0x2F, 0x6F, 0xED)  # Secondary
YELLOW = RGBColor(0xF5, 0x9E, 0x0B)  # Accent
RED    = RGBColor(0xDC, 0x26, 0x26)  # Alert
ORANGE = RGBColor(0xEA, 0x58, 0x0C)  # Accent

# Dark theme (preferred for terminal/demo slides)
BG_DARK = RGBColor(0x1A, 0x1A, 0x2E)
DGRAY   = RGBColor(0x2A, 0x2A, 0x3E)

# Font
FONT = "Helvetica Neue"

# Slide dimensions (widescreen 16:9)
WIDTH  = Inches(13.333)
HEIGHT = Inches(7.5)
```

macOS screenshot filenames use Unicode narrow no-break space `\u202f` before AM/PM. Always use `"\u202f"` in filenames when embedding screenshots.

Slide ordering workaround (python-pptx doesn't support insert at position):
```python
slide_list = prs.slides._sldIdLst
elems = list(slide_list)
new_elem = elems[-1]
slide_list.remove(new_elem)
slide_list.insert(target_position, new_elem)
```

## Pipeline Management

Use the owner's designated L&D pipeline, for example `Efforts/YourCompany/Training/Training Ideas.md`. Statuses:

| Status | Meaning |
|--------|---------|
| idea | Captured, not yet scoped |
| in-progress | Being built (module, deck, script, or content in progress) |
| ready | Complete, waiting for scheduling/delivery |
| delivered | Sent, presented, or published |

During the weekly review (Section 10), this pipeline is checked:
- New ideas generated from the week's observations
- Stale ideas (3+ weeks as `idea`) flagged for decision
- Ready items surfaced for scheduling
- Delivered items archived with date and attendance/feedback if available

## Google Drive Integration

Training materials shared with the team get published to Google Drive. Use the google-drive-api skill to:

1. Create Google Docs from vault content (playbook sections, module guides)
2. Upload to the team folder
3. Share the link in the announcement/recap email

The vault version is the source of truth. Google Docs are the delivery format.

## Playbook Maintenance

The training playbook must stay current with the actual system. During `playbook update`:

1. Read each playbook section
2. Compare against the corresponding skill files
3. Flag any discrepancies (changed workflows, new features, deprecated patterns)
4. Propose specific edits
5. Apply edits after approval

[[Work]]
