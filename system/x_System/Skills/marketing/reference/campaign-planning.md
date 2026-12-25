# Campaign Planning & Pipeline (marketing skill reference)
# Extracted from SKILL.md. Campaign structure, output format, pipeline management.

## Campaign Structure (`campaign [product] [goal]`)

1. **Goal definition**: What success looks like (signups, demos, awareness, downloads)
2. **Audience**: Who are we targeting (persona, company size, industry, role)
3. **Channels**: Which channels to activate (see `reference/channels.md`)
4. **Content calendar**: What to publish, where, when
5. **Assets needed**: List every piece of content and creative required
6. **Measurement**: How we will track results
7. **Dependencies**: What needs to happen first (approvals, assets, tool setup)

### Campaign Output Format

```markdown
# Campaign: [Name]

## Goal
[One sentence]

## Audience
[Persona description]

## Timeline
[Start] to [End]

## Channel Plan

| Week | Channel | Content | Owner | Status |
|------|---------|---------|-------|--------|
| 1 | LinkedIn | Launch post | the owner | draft |
| 1 | Email | Announcement | Marketing | draft |
| 2 | Blog | Deep dive | Content lead | idea |

## Assets Required
- [ ] [Asset 1] - [type] - [owner]
- [ ] [Asset 2] - [type] - [owner]

## Measurement
- KPI 1: [metric] - [target]
- KPI 2: [metric] - [target]
```

## Pipeline Management

Track content across products and channels. Pipeline lives in `x_System/Assistant/marketing/_pipeline.md`.

| Status | Meaning |
|--------|---------|
| idea | Captured, not yet committed |
| planned | Committed, assigned, deadline set |
| in-progress | Being created |
| review | Draft complete, needs approval |
| ready | Approved, waiting for publish date |
| published | Live |
| retired | Taken down or replaced |

### Pipeline File Format

```markdown
# Marketing Content Pipeline

Last updated: YYYY-MM-DD

## Active

| ID | Product | Type | Channel | Title | Status | Owner | Due |
|----|---------|------|---------|-------|--------|-------|-----|
| M001 | YourCompany | linkedin | LinkedIn | ... | draft | the owner | 2026-03-01 |

## Ideas Backlog

| Product | Type | Channel | Idea | Source |
|---------|------|---------|------|--------|
| YourCompany | blog | Website | ... | competitive gap |

## Growth Ideas Database

**When adding a marketing or growth idea to "the list":**

- **Product A**: append a row to the growth experiments tracker
  - Columns: Name, Status, Assignee, Category, Created Date, Start Date, End Date, Prediction, Cost, Probability, Effort, Leads
  - Use `valueInputOption='USER_ENTERED'` and append to the next empty row
- **Other products**: if the product/company is not specified, ask the owner before adding. Each product may have its own tracker.

**Trigger**: any time the owner says "add this to the list", "add to growth ideas", "add as a marketing campaign idea", or similar. Add to the appropriate tracker and confirm the row was added.

## Recently Published

| ID | Product | Type | Channel | Title | Published | Link |
|----|---------|------|---------|-------|-----------|------|
```
