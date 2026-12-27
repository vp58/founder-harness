---
name: copy
description: Product-agnostic copywriting system for persuasive messaging, copy audits, and conversion-focused rewrites across decks, one-pagers, emails, landing pages, ads, and social. Use when the user asks to write better copy, improve existing messaging, create pitch or fundraising narrative, or adapt copy to a brand voice.
argument-hint: "[deliverable] [product or brand] [goal]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-11-25
exportable: true
---

# Sub-skill: Copy

Product-agnostic copywriting engine. Use this before writing or revising any persuasive message.

Before polishing: is this the prospect's most painful problem / most valuable outcome? If not, change the problem or outcome first. This skill polishes language only after that check. Canonical: `x_System/Skills/thinking/right-problem-first/SKILL.md`.

This skill is not tied to one business. It extracts demand, pain, desired outcomes, proof, and offer clarity, then adapts output to the product and brand context.

## Required Inputs

At minimum, capture:
- Audience
- Problem/pain
- Desired outcome
- Offer
- Action to take (CTA)

The problem and outcome must be the prospect's most painful problem and most valuable business outcome, not just any available pain. If you cannot name those from evidence, stop and fix that before drafting or rewriting.

If any are missing, infer from context and continue. Ask only when ambiguity would materially change the output.

## Default method: the Value Equation

Every website, landing page, ad, collateral and marketing email line is written with `value-equation/SKILL.md`: score the line on dream outcome, likelihood, time delay and effort, fix the weakest lever, invent nothing, keep what already wins. It also says when to switch to one of the nine other lenses, and how it applies to emails, where `comms/email/VOICE.md` owns the wording.

## Loading Order

1. `x_System/Skills/thinking/right-problem-first/SKILL.md` (run the practical check before any polish)
2. `x_System/Skills/marketing/reference/loading-protocol.md`
3. Product references resolved via registry (`facts`, `voice`, `positioning`, and purpose brief when available)
4. `Atlas/Reference/Writing as Owner.md` when writing as the owner
5. `value-equation/SKILL.md` (the default method; run every step)
6. `references/copy-canon.md` in this skill for persuasion frameworks and model selection

## Core Workflow

### 1) Situation Analysis

Run the Right Problem First check before this diagnosis. If the work is about the wrong problem, do not continue into polish.

Build a short diagnosis before writing:
- Stage of awareness: unaware, problem-aware, solution-aware, product-aware, most-aware
- Message sophistication: first claim in category or crowded market
- Trust level: low, medium, high
- Purchase friction: low, medium, high
- Primary emotional driver: gain, fear of loss, status, certainty, speed, ease

### 2) Messaging Strategy

Define:
- One sentence value proposition
- One sentence unique mechanism
- 3 proof anchors (data, case, authority, specificity)
- 3 objection reversals
- CTA strength and urgency model

### 3) Output Architecture

Pick a structure based on deliverable:
- Email and outreach: Problem -> Stakes -> Mechanism -> Proof -> CTA
- Landing page: Headline -> Subhead -> Problem -> Solution -> Proof -> Objections -> CTA
- Deck narrative: Why now -> Problem -> Cost of inaction -> Solution -> Proof -> Offer -> Next step
- Rewrite/optimization: Keep intent, improve clarity, specificity, rhythm, and force

### 4) Style Adaptation

Apply brand and channel fit:
- Match sentence length and tone to `voice` file
- Pick the wording that will perform best; never invent a fact, number, customer or result, and never soften a line over small inexact wording (rule `marketing-copy-performance-first`)
- Match channel behavior (email, deck, ad, social)
- Tighten to one dominant idea per section

### 5) Final QA

Pass only if all are true:
- The work is about the prospect's most painful problem and most valuable outcome, not a polished version of a weaker problem
- Clear audience and pain in first screen/slide/paragraph
- Benefit is specific, not generic
- Proof is concrete
- CTA is explicit
- No empty hype that would lower response
- No em dashes (---) anywhere. Zero exceptions.

## Deliverable Modes

### A) New Copy

When creating from scratch, produce:
- Message strategy block (value prop, mechanism, proof, objections)
- Draft v1
- Alternate angle v2 (different hook and emotional lever)

### B) Copy Audit and Rewrite

When improving existing content, produce:
- What is weak (clarity, specificity, proof, sequence, CTA)
- Proposed changes with rationale
- Revised copy

### C) Deck Copy Support

For pitch, sales, or fundraising decks:
- Run this skill first to produce slide-level narrative copy
- Then hand off visual build to `marketing/create/pitch-deck/SKILL.md`
- If user asks for copy-only, stop before rendering

### D) One-Pager or Two-Pager Support

- Run this skill for headline, subhead, proof strip, CTA, and objection handling
- Hand off layout/rendering to the corresponding collateral sub-skill

## Persuasion Rules

- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- Right problem first: never polish language around a low-value problem
- Lead with stakes before features
- Prefer specifics over adjectives
- Put the strongest proof we have next to the biggest promise
- Use one dominant promise per asset
- Remove every sentence that does not move belief or action

## Rewrite Heuristics

- Weak: "powerful solution"
- Better: "cut onboarding time from 21 days to 6 days"

- Weak: "easy to use"
- Better: "operators can publish a compliant workflow in under 20 minutes"

## Output Contract

Default output order:
1. `Diagnosis`
2. `Message Strategy`
3. `Draft`
4. `Alternative Angle`
5. `QA Notes`

## Related

- `x_System/Skills/thinking/right-problem-first/SKILL.md`
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md`
- `x_System/Skills/marketing/create/one-pager/SKILL.md`
- `x_System/Skills/marketing/create/two-pager/SKILL.md`
- `x_System/Skills/marketing/create/meta-ad/SKILL.md`
- `x_System/Skills/marketing/reference/loading-protocol.md`
- `x_System/Skills/marketing/reference/content-types.md`

[[Work]]

## YourProduct messaging rules

- **"Adopt" theme.** The team adopts YourProduct: AI tools get rolled out, teammates get adopted. Use it in the adoption beat of the launch story, calls to action ("Adopt YourProduct for your team"), onboarding and sales answers to "nobody uses our AI". At most one adopt line per asset, never hire and adopt in one sentence, no numbers, and avoid literal adoption metaphors so YourProduct stays positioned purely as a workplace teammate. Use the "your team adopts YourProduct" framing consistently across positioning and onboarding copy. Full theme and starter lines: `Efforts/YourProduct/Handbook/How We Position YourProduct.md`, section "Positioning theme: your team adopts YourProduct".
- **Channel order.** Use the channel order specified in YourProduct's brand guidelines. If no order is specified, lead with the channels most relevant to the audience. Keep the order consistent across product messaging and documentation.
- **Product positioning.** Lead with a specific, verifiable benefit that distinguishes YourProduct for its intended audience. Check competitive claims against current alternatives and use the owner's approved positioning.

## YourProduct is "they" and "them", never "it"

Brand positioning guidelines use personal pronouns for YourProduct rather than "it". Canon: `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md`, Pronouns, and `Efforts/YourProduct/Brand/YourProduct - Brand Line.md`.

In every YourProduct ad, script, narration line, subtitle, end card, CTA, headline and primary text: when a pronoun stands for YourProduct, write "they", "them" or "their". Never "it" or "its". "Text them. Email them." not "Text it. Email it." "They email your vendors" not "It emails your vendors". Where a pronoun adds nothing, repeat the name: "Try YourProduct at product.example", not "Try it". Do not force "they" into every sentence: "YourProduct" plus a verb is always fine. "It" for other things (the leak, the work, the email) is unaffected. Before delivery, search the copy for "it" and "its" and check what each one points to. Only update live website copy for pronoun changes when explicitly requested.

## Approval is never the headline

Approval is a minor optional setting, not the core message to highlight in every ad. Position YourProduct as a teammate that knows what needs approval, rather than making approval the headline or subhead of ads.

For any YourProduct ad, video script, headline, subhead, primary text or end card: lead with the work YourProduct does as a teammate. Never make approval the hook, headline, subhead, end card or a pillar. Never show an Approve tap in every scene, and never write slogans such as "nothing sends until you approve" or "YourProduct drafts. You approve." One passing mention is the most, and only when it helps the story. Approvals are an optional per-tool setting; YourProduct judges what needs a person's OK. Canonical: rule `approval-not-headline` in rules.yaml; mechanical check `check_approval_headline` in `comms/outbound-consistency/scripts/email_qa_gate.py`.

## Variations and the owner's pick

**Each variation is a different idea, never one idea in several use cases, photos or wordings**. When a design is already in play, each variation tests one conversion lever (proof, offer, who chooses, length, focal point, urgency, the ask) and changes whatever components that test needs, while the core concept stays recognisable. Same parts with new bullets is too little; nothing left of the concept is too much. Parts an agent or critic added, such as a YourProduct face row, are never fixed.

When the owner asks for creative copy or a script (ad copy, headlines, hooks, video scripts), run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium script --property <property> --job "<job>" --caller copy`, write one version per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Skip for exactly-one-version asks, edits to an existing draft, outbound messages to people, and unattended crons. Writing rules and edit results stay with the voice lab. Detail: `marketing/taste/SKILL.md`.
