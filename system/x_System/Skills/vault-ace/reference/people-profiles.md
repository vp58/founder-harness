# People and Entity Profiles

People are first-class entities in the vault. When someone is mentioned, they should be linked. When someone new appears, they may need a profile.

## When to Create a New Person Profile

Create a profile when:
- A person is mentioned across 3+ notes
- The owner has an ongoing relationship with them (personal or professional)
- They play a significant role in a story, project, or decision
- The owner explicitly asks for one

## Person Profile Template

File location: `Atlas/People/Personal/` or `Atlas/People/Work/`
Filename: `Full Name.md`

```markdown
---
date: YYYY-MM-DD
tags:
  - People
  - People/Personal (or People/Work)
---
# Full Name

One-line summary: who they are, how the owner knows them.

## Background

Origin, education, career background. What's relevant about their history.

## Work

What they do professionally. Current role, projects, achievements.

## Personality

Key traits, communication style, what makes them tick.

## Interests

Hobbies, passions, things they care about.

## Details

Contact info, specific facts worth remembering (birthday, preferences, etc.)

## Related

- [[the owner]]
- [[Other linked notes]]
```

Adapt sections as needed. A brief work contact might just have a summary and Details. A close friend gets the full treatment.

## Company Profile Template

File location: `Atlas/Companies/`
Filename: `Company Name.md`

```markdown
---
date: YYYY-MM-DD
tags:
  - Work/Company
  - Work/Customer (or Work/Investor, Work/Partner, Work/Competitor as appropriate)
---
# Company Name

One-paragraph summary: what they do, relationship to YourCompany.

## Relationship to YourCompany

How YourCompany interacts with this company. Customer, investor, partner, competitor, prospect, etc.

## Key Details

- **Website:** URL
- **Industry:** sector
- **HQ:** location
- **Employees:** range
- **Founded:** year

### CRM Intelligence

Revenue, funding, people known there, last contact. Taken from the owner's CRM when they have one connected.

## Timeline

- **(YYYY-MM-DD)** Key event or interaction.

## Related

- [[YourCompany]]
- [[Key People at this company]]

## Sources

- Attio record
- Other source links
```

Adapt sections based on what's known. A company from a casual mention might just have a summary, Key Details, and Related. A major customer or investor gets the full treatment.

## Updating Existing Profiles

When new information comes in about a known person:
1. Read their existing profile
2. Add the new information to the appropriate section
3. Add any new wiki links to the Related section
4. Update Details if contact info or facts change

---

## Concept and Entity Management

When a new concept, company, framework, or significant entity appears:

### When to Create a New Entity Note

- A company or organization the owner is working with or evaluating
- A framework or methodology being adopted (e.g., ACE, PARA, OKRs)
- A recurring concept that spans multiple notes
- An investment target or business opportunity

### Entity Note Template

File location: Depends on type (Atlas/Ideas/ for concepts, Efforts/ for active projects, Atlas/R&D/ for things to study)

```markdown
---
date: YYYY-MM-DD
tags:
  - [appropriate tags]
---
# Entity Name

Brief description of what this is and why it matters.

## [Relevant sections based on entity type]

Structure sections to match the entity. Companies get history/team/product sections. Frameworks get overview/principles/application sections. Adapt to what makes sense.

## Related

- [[linked notes]]
```

[[Work]]
