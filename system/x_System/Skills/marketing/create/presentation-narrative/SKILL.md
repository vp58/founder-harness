---
name: presentation-narrative
description: Narrative engine for presentations. Extracts key content from any source (calls, vault notes, URLs, voice dumps), selects the right storytelling framework for the audience and deck type, and produces a structured content brief that feeds into the pitch-deck rendering skill.
argument-hint: "[topic, audience, or source material]"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, ToolSearch, WebSearch, WebFetch
version: 1.1
last_updated: 2026-05-25
exportable: true
---

# Skill: Presentation Narrative Engine

Transforms raw input (topics, calls, vault notes, URLs, voice dumps, freeform ideas) into a structured, compelling presentation content brief. This skill is the *thinking layer* that sits upstream of the pitch-deck *rendering layer*.

**What this skill does:** Content strategy, narrative structure, audience adaptation, story flow, and slide content crafting.

**What this skill does NOT do:** Visual generation, image prompts, PDF assembly, Drive upload. Those belong to `marketing/create/pitch-deck/SKILL.md`.

**Integration:** This skill's output is a content brief that the pitch-deck skill consumes at Step 1 (BRIEF) and Step 3 (OUTLINE). When both skills are invoked together ("make a deck about X"), this skill runs first, then hands off to pitch-deck.

## Dependencies

- `Atlas/Reference/Presentation Content Frameworks - Deep Research.md`: Framework reference library
- `x_System/Skills/comms/person-research/SKILL.md`: Audience research
- `x_System/Skills/comms/company-research/SKILL.md`: Target company research
- `x_System/Skills/comms/call-prep/SKILL.md`: Call/meeting context
- `x_System/Skills/utilities/api/gmail-api/SKILL.md`: Email history search
- Attio MCP tools: CRM records, call recordings, notes
- `x_System/Skills/utilities/api/hubspot/SKILL.md`: HubSpot CRM calls, Zoom/support call metadata, and recording review transcripts
- `x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py`: Wispr Flow background meeting notes, AI summaries, typed notes, and transcripts (plus `wispr-flow` MCP)
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md`: Downstream consumer of this skill's output

## Workflow

```
1. INTAKE      -> Parse what the user wants to present and to whom
2. EXTRACT     -> Pull structured content from all source material
3. ANALYZE     -> Identify the most valuable, interesting, surprising points
4. FRAMEWORK   -> Select the right narrative framework for this deck type + audience
5. ARCHITECT   -> Build the narrative arc, slide-by-slide content, and flow
6. VALIDATE    -> Quality checks against framework rules and audience fit
7. OUTPUT      -> Produce the content brief for pitch-deck skill consumption
```

### Step 1: INTAKE

Parse the user's request to determine:

- **Topic:** What is this presentation about?
- **Source material:** Where does the content come from? (vault notes, call recordings, URLs, voice dumps, documents, freeform ideas)
- **Audience:** Who will see this? (role, seniority, company, industry, what they care about)
- **Purpose:** What should the audience do/think/feel after? (buy, approve, learn, invest, partner)
- **Deck type:** Infer from context (see Framework Selection below)
- **Constraints:** Time limit, slide count preference, specific points to include/exclude

If the user provides minimal input (e.g., "make a deck about our vault work"), infer reasonable defaults and proceed. Only ask when ambiguity would lead to a fundamentally wrong deck.

**Deck type classification:**

| Deck Type | Signals |
|-----------|---------|
| Sales/Pitch | Targeting a prospect, company name, "pitch to", "sell to" |
| Investor | "Fundraise", "investor", "board", seed/series |
| Strategy/Recommendation | Internal, "we should", "proposal to leadership", recommendations |
| Keynote/Vision | Conference, demo, "show our work", thought leadership |
| Case Study/Results | Customer story, results, ROI, "what we did for" |
| Onboarding/Education | New hire, training, "how to", walkthrough |
| Board Update | Board meeting, quarterly update, stakeholder report |
| Demo/Showcase | Product demo, feature walkthrough, "show how it works" |

### Step 2: EXTRACT

Pull structured content from every available source. The goal is to build a comprehensive raw material pool before deciding what makes the cut.

**Source processing by type:**

**Voice dumps / freeform text:**
Extract and tag each point:
- Key messages the user wants to land (tag: `must-include`)
- Stories or anecdotes mentioned (tag: `story`)
- Data points or metrics cited (tag: `proof`)
- Opinions or emphasis ("I really want to highlight...") (tag: `emphasis`)
- Audience-specific angles (tag: `audience-angle`)
- Slide ideas already envisioned (tag: `pre-structured`)

**Call recordings / transcripts:**
Search Attio, Wispr Flow (`python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<name or company>" --json` + `wispr-flow` MCP), Gong, HubSpot, and the Google Meet "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`; list via `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json`, then read the "Notes by Gemini" Doc with `docs_to_md.py <doc-id> --account work`, see `utilities/call-recordings` Phase F; canonical source list `utilities/call-recordings/CALL_SOURCES.md`) for relevant recordings. For HubSpot, inspect associated call objects and load recording review transcripts when available. Extract:
- Pain points the prospect/customer articulated in their own words
- Specific objections raised
- "Aha moments" where the conversation shifted
- Outcomes or results discussed
- Language and terminology the audience uses (mirror this in the deck)

**Vault notes:**
Search Atlas/Companies, Atlas/People, Efforts/Work/Meetings, previous decks. Extract:
- Company profile details relevant to the narrative
- Relationship history and context
- Previous deck content that worked (or didn't)
- Meeting notes with key decisions or reactions

**URLs / web content:**
Fetch and extract:
- Value propositions from product/company pages
- Customer testimonials and case studies
- Market data, industry trends, competitive context
- News, announcements, recent developments

**Email history:**
Search Gmail for relevant threads. Extract:
- Prior proposals or pitches sent
- Pain points mentioned in correspondence
- Decisions made, timelines discussed
- Tone and formality level of the relationship

**Output:** A structured `raw_material` document organized by source, with every extracted point tagged by type (must-include, story, proof, emphasis, audience-angle, pre-structured, pain-point, objection, outcome, context).

### Step 3: ANALYZE

This is the critical thinking step. Not everything extracted belongs in the deck. The goal is to identify the points that will create the most impact for this specific audience.

**Value scoring framework:**

Rate each extracted point on three dimensions (1-5 each):

1. **Relevance to audience:** How much does this specific audience care about this point? A CFO cares about ROI; a CTO cares about architecture. Score based on the audience's role, priorities, and known pain points.

2. **Surprise/insight value:** Is this something the audience already knows, or will it shift their thinking? Common knowledge scores 1. A counterintuitive data point scores 5. The best presentations teach something new.

3. **Proof strength:** How concrete and credible is this point? Vague claims ("we're the best") score 1. Specific metrics with named customers ("reduced onboarding time by 40% at Acme Corp") score 5.

**Composite score = Relevance x Surprise x Proof** (max 125). Points scoring below 27 (all 3s) are candidates for cutting unless they're structural connectors.

**Selection rules:**

- A 10-slide deck supports 8-10 key points (one per content slide, plus title/closing)
- Always include the user's `must-include` points regardless of score
- Prioritize `story` points: one strong story is worth three bullet points
- Ensure at least 2 `proof` points make the cut (data/metrics/testimonials)
- If cutting hurts, the deck probably needs more slides, not fewer points per slide

**Output:** A ranked list of the top points with scores, organized into candidate groupings. Flag any surprising omissions (high-value points that didn't make the cut) for user review.

### Step 4: FRAMEWORK

Select the narrative framework based on deck type and audience. Each framework provides a structural skeleton that determines slide order, content flow, and emotional arc.

**Framework selection matrix:**

| Deck Type | Primary Framework | Secondary Layer |
|-----------|------------------|-----------------|
| Sales/Pitch | **Raskin 5-Element** | Pyramid Principle for data slides |
| Investor | **Raskin 5-Element** + modified Hero's Journey | SCQA for problem framing |
| Strategy/Recommendation | **Pyramid Principle** + SCQA opener | Assertion-Evidence for each slide |
| Keynote/Vision | **Duarte Sparkline** | Hero's Journey for emotional arc |
| Case Study/Results | **STAR** (Situation-Task-Action-Result) | Raskin for framing the "big change" |
| Onboarding/Education | **Progressive Disclosure** | Pyramid for each section |
| Board Update | **Pyramid Principle** (answer-first) | SCQA per topic area |
| Demo/Showcase | **Duarte Sparkline** (before/after) | StoryBrand for positioning |

**Framework reference sheets:**

#### Raskin 5-Element (Sales/Pitch)
```
Slide flow:
1. Name a Big, Relevant Change in the World
   - Not your product. Not a problem. A SHIFT that creates urgency.
   - "The way [industry] works is fundamentally changing because..."

2. Show There Will Be Winners and Losers
   - The change creates stakes. Those who adapt win; those who don't, lose.
   - Use real examples of companies on each side.

3. Tease the Promised Land
   - Paint the happy future for those who get it right.
   - This is the CUSTOMER's transformed state, not your product.
   - Be specific: what does their day look like? What metrics change?

4. Introduce Features as "Magic Gifts"
   - NOW (and only now) introduce your product/solution.
   - Frame as the tool that helps the hero reach the Promised Land.
   - Each feature maps to a Promised Land outcome.

5. Present Evidence You Can Make It Real
   - Customer success stories of others who reached the Promised Land.
   - Metrics, logos, testimonials, case studies.

HARD RULE: No product before step 4. If the product appears in slides 1-3, restructure.
```

#### Pyramid Principle (Strategy/Recommendation)
```
Slide flow:
1. Executive Summary: State the answer/recommendation first
2. SCQA Opener:
   - Situation: agreed-upon starting context
   - Complication: why we can't stay here
   - Question: what should we do?
   - Answer: the recommendation (restated with more detail)
3-N. Supporting Arguments (MECE groups):
   - Each argument is one slide
   - Each slide title is an assertion (sentence, not topic label)
   - Evidence below proves the assertion
   - Groups must be Mutually Exclusive, Collectively Exhaustive
N+1. Implications / Next Steps

HARD RULE: Read-the-titles test. Reading only slide titles should tell the complete argument.
```

#### Duarte Sparkline (Keynote/Vision)
```
Slide flow:
1. Open with "What Is" (current reality the audience recognizes)
2. Contrast with "What Could Be" (the better future)
3. Oscillate between What-Is and What-Could-Be:
   - Each What-Is creates tension (this is broken/hard/slow)
   - Each What-Could-Be releases tension (imagine if...)
   - The gap between them IS the story
4. Build to a climax: the biggest What-Could-Be moment
5. End with "New Bliss": the transformed world after adoption

Include at least one S.T.A.R. moment:
- Something They'll Always Remember
- Types: dramatic demonstration, shocking statistic, evocative visual, memorable soundbite

HARD RULE: The audience is the hero. The presenter/product is the mentor.
```

#### STAR (Case Study/Results)
```
Slide flow:
1. Hook: the headline result ("73% fewer errors in 90 days")
2. Situation: who the customer is, their context, their scale
3. Task: the specific challenge they faced
   - Use the customer's own words if available
   - Name the friction points concretely
4. Action: what was done (the solution, the process)
   - Progressive reveal: don't dump all features at once
   - Show the journey, not just the destination
5. Result: measurable outcomes, before/after
   - Specific metrics beat vague improvements
   - Quote from the customer if available
6. Implications: what this means for the audience

HARD RULE: Lead with the result (slide 1), not the setup. The result earns attention for the story.
```

#### StoryBrand 7-Part (Marketing/Messaging)
```
Slide flow:
1. Character: the customer and what they want
2. Problem: external (what's in the way), internal (how it feels), philosophical (why it's wrong)
3. Guide: your brand enters with empathy + authority
4. Plan: simple steps (3 max) to solve the problem
5. Call to Action: direct ("start now") + transitional ("learn more")
6. Failure: what happens if they don't act (stakes)
7. Success: the transformation (before/after)

HARD RULE: Customer is the hero. Brand is the guide. If the brand is positioned as the hero, restructure.
```

#### Progressive Disclosure (Education/Onboarding)
```
Slide flow:
1. Overview: the big picture (what they'll learn and why it matters)
2. Foundation: core concept #1 (simplest, most essential)
3. Build: concept #2 builds on #1
4. Extend: concept #3 builds on #1+#2
5. Apply: practical application combining all concepts
6. Practice/Next Steps: what to do with this knowledge

Each concept slide follows:
- Assertion title (what this means, not what this is)
- Visual evidence or example
- One takeaway
- Bridge to next concept ("now that you understand X, let's look at how Y...")

HARD RULE: Never introduce a concept that depends on something not yet covered.
```

### Step 5: ARCHITECT

Build the full narrative structure, slide by slide. This is where extracted content meets framework structure.

**For each slide, define:**

```json
{
  "number": 1,
  "framework_role": "What role this slide plays in the framework (e.g., 'Raskin Element 1: Big Change')",
  "title": "Action title as a sentence/assertion, max 8 words",
  "key_message": "The ONE thing the audience should take away from this slide",
  "content_items": [
    "Each bullet/item as a complete idea, max 12 words",
    "Parallel structure across all items",
    "Specific data beats vague claims"
  ],
  "source_material": "Which extracted points feed this slide (by tag/ID)",
  "emotional_beat": "tension | release | proof | surprise | connection | urgency",
  "transition_to_next": "How this slide connects to the next (logical bridge)",
  "presenter_note": "What the presenter should SAY that isn't on the slide"
}
```

**Architecture rules (always enforced):**

**Foundation Layer (from MBB methodology):**
1. **Action titles:** Every slide title is a sentence that states the slide's conclusion. Not a topic label. "Staff follow different steps every time" not "Process inconsistency."
2. **One message per slide:** If a slide has two ideas, split it.
3. **MECE grouping:** When grouping arguments, groups must be mutually exclusive and collectively exhaustive.
4. **60-second absorption:** Every slide must be absorbable in under 60 seconds.
5. **Source everything:** No unsourced data claims. If a stat appears, its source must be traceable.
6. **Read-the-titles test:** Reading only the slide titles should tell the complete story.

**Narrative Layer (from selected framework):**
- Apply the framework's slide flow from Step 4
- Map extracted content to framework slots
- Ensure every framework element is represented (no skipping steps)
- Validate framework-specific hard rules (e.g., Raskin: no product before step 4)

**Flow Layer (from storytelling principles):**
1. **Emotional arc:** Alternate between tension and release. Don't stack 4 problem slides in a row.
2. **Progressive disclosure:** Build complexity gradually. Don't front-load all the data.
3. **Bookending:** The opening and closing should mirror each other thematically.
4. **Breathing room:** Use section divider slides between major topic shifts.
5. **The Rule of Three:** Group supporting points in threes when possible.

**Content writing rules:**
- Max 4-5 items per slide. Fewer is better.
- Each item: complete idea in 12 words or fewer.
- No filler words. Every word earns its place.
- Parallel structure: all items in a list follow the same grammatical pattern.
- Data claims need specificity: "73% fewer errors" not "significant reduction."
- Titles are slogans, not labels.
- NEVER use em dashes. Use commas, periods, colons, or restructure.

### Step 6: VALIDATE

Run quality checks before producing the final output.

**Structural validation:**

1. **Read-the-titles test:** Extract all slide titles in order. Read them as a paragraph. Does the argument make sense? Is there a clear narrative arc? If not, restructure.

2. **Framework compliance:** Check every framework-specific hard rule:
   - Raskin: No product before element 4?
   - Pyramid: Answer stated first? MECE groups?
   - Duarte: What-is/what-could-be oscillation present?
   - STAR: Result leads?
   - StoryBrand: Customer is hero, not brand?

3. **SUCCESs checklist** (from Made to Stick):
   - [ ] **Simple:** Is the core message stripped to its essence?
   - [ ] **Unexpected:** Is there at least one moment that breaks expectations?
   - [ ] **Concrete:** Are ideas vivid and specific, not abstract?
   - [ ] **Credible:** Are claims backed by data, authority, or testimony?
   - [ ] **Emotional:** Does it make the audience feel something?
   - [ ] **Stories:** Is there at least one narrative thread (not just facts)?

4. **Audience fit check:**
   - Does the language match how this audience talks?
   - Are the proof points credible for this audience's context?
   - Is the CTA appropriate for their decision-making authority?
   - Would a person in this role find this deck valuable or generic?

5. **Flow check:**
   - Does each slide logically lead to the next?
   - Are transitions explicit (not just topic-adjacent)?
   - Is the emotional arc varied (not flat or all tension)?
   - Does the opening hook earn attention for the rest?
   - Does the closing create a clear next step?

**If any check fails:** Fix the issue in the architecture before producing the brief. Do not ship a brief that fails validation.

### Step 7: OUTPUT

Produce the content brief in the format the pitch-deck skill expects.

**Output file:** Save to `{reference_path}/{slug}-{purpose}.md` where reference_path resolves from the product registry. If no product context, save to the deck's working directory.

**Content brief format:**

```markdown
---
name: {slug}-{purpose}
type: content-brief
framework: {selected framework name}
audience: {audience description}
deck_type: {deck type from Step 1}
created: {YYYY-MM-DD}
---

# Content Brief: {Deck Title}

## Narrative Arc

{Framework name}: {arc summary}

Slide flow:
1. {framework_role}: {title}
2. {framework_role}: {title}
...

## Read-the-Titles Test

> {All slide titles as a flowing paragraph. This should read as a coherent argument.}

## Audience Profile

**Who:** {role, seniority, company}
**What they care about:** {top 3 priorities}
**Language they use:** {key terms, jargon, framing}
**Decision authority:** {what they can approve/champion}
**Known objections:** {likely pushback points}

## Slides

### Slide 1: {type}
**Framework role:** {e.g., "Raskin Element 1: Big Change"}
**Title:** {action title}
**Key message:** {single takeaway}
**Content:**
{content items}
**Source:** {which extracted material feeds this}
**Emotional beat:** {tension/release/proof/surprise/connection/urgency}
**Presenter note:** {what to say, not show}
**Transition:** {bridge to next slide}

### Slide 2: {type}
...

## Proof Points Registry

| Claim | Source | Strength |
|-------|--------|----------|
| {specific claim} | {source} | {strong/moderate/weak} |

## Audience Adjustments

If adapting for a different audience segment:

| Segment | Emphasis Shift | Swap In | Swap Out |
|---------|---------------|---------|----------|
| {e.g., CFO} | {ROI, cost savings} | {financial metrics} | {technical details} |
| {e.g., CTO} | {architecture, integration} | {technical proof} | {ROI projections} |

## Do Not Include

- {Things explicitly excluded by the user}
- {Points that scored low in analysis}
- {Common mistakes for this framework}

## SUCCESs Scorecard

| Criterion | Score (1-5) | Evidence |
|-----------|-------------|----------|
| Simple | {score} | {why} |
| Unexpected | {score} | {why} |
| Concrete | {score} | {why} |
| Credible | {score} | {why} |
| Emotional | {score} | {why} |
| Stories | {score} | {why} |
```

**After producing the brief:**

1. Present the read-the-titles test to the user as a quick validation: "Here's your deck's story in one paragraph."
2. Show the slide outline as a table (number, type, framework role, title).
3. Highlight the 2-3 strongest points and the framework choice rationale.
4. Ask if they want to proceed to visual generation (pitch-deck skill) or refine the content first.

## Audience Adapter

When the user says "adapt this for [different audience]" on an existing brief:

1. Load the existing brief.
2. Consult the Audience Adjustments table.
3. Apply the segment-specific swaps:
   - Swap emphasis to match the new audience's priorities
   - Replace proof points with audience-relevant ones
   - Adjust language/terminology
   - Modify the CTA to match their decision authority
4. Re-run the read-the-titles test and SUCCESs checklist.
5. Save as a new brief variant: `{slug}-{purpose}-{segment}.md`

**Common audience adaptations:**

| Audience | Emphasize | De-emphasize | Language |
|----------|-----------|--------------|----------|
| CEO/Board | Vision, market position, strategic impact | Technical details, process | "Market opportunity", "competitive advantage" |
| CFO | ROI, cost reduction, payback period | Features, workflows | "Cost per unit", "margin impact", "payback" |
| CTO/VP Eng | Architecture, integration, security, scale | Business cases, ROI | "API", "latency", "throughput", "compliance" |
| VP Operations | Efficiency, automation, error reduction | Strategy, vision | "Throughput", "cycle time", "error rate" |
| HR/People | Employee experience, retention, compliance | Technical specs | "Onboarding", "engagement", "turnover" |
| End Users | Ease of use, time savings, daily workflow | Strategy, ROI | "Click", "minutes saved", "no more manual" |
| Investors | TAM, traction, team, unit economics | Feature details | "ARR", "NRR", "CAC/LTV", "runway" |

## Standalone vs. Integrated Use

**Standalone:** Run this skill alone when the user wants to think through presentation content without generating visuals yet. Output is the content brief.

**Integrated with pitch-deck:** When the user says "make a deck about X":
1. This skill runs Steps 1-7 to produce the content brief.
2. The pitch-deck skill picks up at its Step 1 (BRIEF), loading the content brief.
3. The pitch-deck skill's Step 2 (GATHER) adds any additional custom research.
4. The pitch-deck skill's Step 3 (OUTLINE) uses the brief's narrative arc and slide specs to structure the visual outline, adding imagery pool and visual_notes.
5. The rest of the pitch-deck pipeline proceeds as normal.

## Rules

- Always select a framework explicitly. Never produce an outline without naming which framework it follows and why.
- The read-the-titles test is mandatory. If titles don't tell the story, the architecture is wrong.
- Content quality over quantity. Cut ruthlessly. A 10-slide deck with 10 strong points beats a 20-slide deck with 20 mediocre points.
- Mirror the audience's language. If they say "workflows," don't say "processes." If they say "ROI," don't say "value."
- Every data claim must be traceable to a source. "Industry-leading" is not a data claim.
- Presenter notes are not optional. The best slides have less text than the presenter says. The note captures what isn't on the slide.
- NEVER use em dashes in any output.
- When adapting for different audiences, change the emphasis and proof points, not the core story. The narrative arc should hold across segments.

## Related

- `Atlas/Reference/Presentation Content Frameworks - Deep Research.md`: Full framework research
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md`: Downstream rendering pipeline
- `x_System/Skills/comms/person-research/SKILL.md`: Audience research
- `x_System/Skills/comms/company-research/SKILL.md`: Target company research

[[Work]]
