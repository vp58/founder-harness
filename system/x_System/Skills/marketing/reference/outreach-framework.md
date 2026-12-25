# Outreach Email Framework

Universal meta-framework for any outreach, sales, partnership, or follow-up email. Load this alongside the product-specific resources file before drafting anything. Applies regardless of product, channel, or recipient.

---

## The Principle

Every outreach email must do three things in order:

1. Show you understand their specific situation
2. Deliver one piece of value relevant to that situation
3. Make it easy to take the next step

Generic emails fail at step 1. They lead with the product, not the person. The email should feel like it was written specifically for this person, because it was.

---

## Step 1: Identify the Persona

Before writing, answer:
- What is their role and what do they care about most?
- What stage is their company at?
- What is their relationship to what you're sharing (potential customer, partner, investor, internal user, media)?
- What is the connection context (how did you meet, who introduced you)?
- What are they working on right now that intersects with what you're offering?

**Persona archetypes and what to lead with:**

| Persona | What They Care About | Lead With | Best Proof |
|---------|---------------------|-----------|------------|
| Startup founder / CEO | Speed, cost, unlocking enterprise deals | Headcount savings, faster onboarding, closing bigger deals | Approved startup case studies with verified cost or time savings |
| Enterprise ops / compliance leader | Risk reduction, audit readiness, policy enforcement | Eliminating audit surprises, enforcing every step at scale | Approved enterprise and public-sector compliance case studies |
| VC / fund manager | Fund ops efficiency, deal ops automation, due diligence | Automating repeatable fund tasks, OFAC/KYC, compliance at scale | Approved fund operations and due diligence examples |
| Platform partner (ecosystem contact) | Shared customers, integration depth, internal tooling, competitive signals | Native integration and relevant public use cases | Published integration case studies relevant to the partner's ecosystem |
| Investor / ventures arm | Traction, market positioning, founder credibility and product vision | Approved growth metrics, profitability, customer references and market opportunity | Current financial and adoption figures approved for the intended audience |
| Media / content | Story angle, unusual stat, founder authenticity | Compelling narrative, specific number, "we did X so you don't have to" | An authorized customer quotation or published outcome |
| IT / security / procurement | Compliance certs, data ownership, integration risk, IT burden | SOC 2 Type II, HIPAA, no IT dependency, audit trail | Security page, enterprise customer logos |

---

## Step 2: Structure

```
[GREETING: First name, casual. "Hey [First name]," / "Hi [First name],". Never skip. Never "Dear [Full Name]".]

[CONTEXT: 1 sentence. Reference point, how you met, who connected you, why you're writing now.]

[THEIR SITUATION: 1-2 sentences. Name their specific situation, role, or pain. Not generic.
Specific to their company, stage, or what they're working on.]

[VALUE + PROOF: 2-3 sentences. How what you're sharing addresses their specific situation.
One concrete proof point with a number or named customer, use exact data from yourco-outreach-resources.md.
Up to two links, each on its own line after a sentence ending with a colon. Raw URLs only.]

[SECONDARY HOOK (optional): 1-2 sentences. A second angle, connection, or intro you can offer.]

[CTA: 1 sentence. One clear, low-friction ask. Never more than one ask per email.]

[SIGN-OFF: "Thanks, the owner" (default) or "Cheers, the owner" (casual/Australian).
Email: include full signature block. LinkedIn: just "Thanks,\n[First name]", no sig block.]
```

Hard limits:
- **No hard word cap.** Keep it as short as the story allows (usually 90 to 160 words), but never cut the greeting, the reason for writing or the lead-in to hit a number. Voice and flow: `x_System/Skills/comms/email/VOICE.md`.
- One angle per email. If you have two angles, write two emails.
- One CTA. If you have two asks, pick the more important one.
- Two links maximum. One product/industry page, one case study. Each link goes on its own line after a sentence ending with a colon. The sentence introduces what's at the link; the raw URL sits alone on the next line. Never embed links mid-sentence with parentheses. Never use markdown hyperlinks (`[text](url)`), raw URLs only. Never dump links as a list at the bottom.
- One proof point. One customer or number. Not a list.

Make the strongest argument you can in as few sentences as the situation allows.

---

## Step 3: Match Proof to Persona

Never use enterprise logos for startup audiences. Never use startup proof for enterprise procurement.

| Audience | Use This Proof |
|----------|---------------|
| Startup / growth-stage | Published growth-stage examples with measurable efficiency gains |
| Enterprise / regulated | Approved examples of enterprise governance, compliance and operational scale |
| Financial services / VC | Published fund management and financial operations examples |
| Platform partner (prospective) | A relevant published integration example with a verified outcome |
| Platform partner (existing customer) | Lead with verified integration depth and potential joint opportunities |
| Healthcare | Approved healthcare case study with verified time savings |
| Media / content | Authorized quotations and published customer stories |

---

## Step 4: Match Links to Situation

Never link to the homepage when a more specific page exists. The link should feel like you pulled it specifically for them.

| Recipient situation | Best link |
|--------------------|-----------|
| Startup scaling compliance | https://company.example/soc-2-compliance-software/ or /client-onboarding-software/ |
| Enterprise / regulated vertical | https://company.example/industries/[vertical]/ |
| Platform partner intro | https://company.example/platform/integrations/ + relevant case study |
| VC / fund ops | https://company.example/industries/venture-capital/ + relevant published fund operations case study |
| Healthcare | https://company.example/industries/healthcare/ |
| Competitive context | https://company.example/case-study-[relevant-example]/ |
| General intro with no specific angle | https://company.example/ + most relevant case study |

---

## Step 5: Subject Line

Works:
- Reference how you met: "Good meeting you at [event]"
- Name their situation: "Onboarding compliance for [company type]"
- Reference a mutual: "Intro from [name]"
- Curiosity gap: "How [company] streamlines onboarding"
- Under 8 words

Doesn't work:
- Feature dump: "SOC 2, HIPAA, 8000 integrations..."
- Vague: "Following up" / "Quick question" / "Checking in"
- Salesy: "Ready to transform your operations?"

---

## Product-Specific Resources

Load alongside this framework based on what you're writing about:

| Product / Topic | Load |
|----------------|------|
| YourCompany (any YourCompany email) | `reference/sales/yourco-outreach-resources.md` |
| the owner personal brand | `reference/voice/owner-voice.md` + `Atlas/Reference/Writing as Owner.md` |

Check the current product registry before drafting outreach. Pitch only active products approved for promotion.

---

## Common Mistakes

- Dropping the product name cold with no lead-in ("We built X"). Use a natural introduction consistent with the sender's voice (`comms/email/VOICE.md`).
- Describing the product before naming their situation
- Using proof that doesn't match their stage or industry
- Linking to the homepage instead of a specific relevant page
- Two asks in one email
- No specific proof point (just claims)
- Copying the same email to different people with different roles
- **Missing the greeting.** Every message needs "Hey [Name]," or "Hi [Name],". Never jump straight into the body.
- **Paraphrasing proof points.** Use exact data from `yourco-outreach-resources.md`. Preserve the approved organization description, exact measurement and reporting period.
- **Using markdown hyperlinks.** `[text](url)` does not render in email or LinkedIn. Always use raw URLs on their own line after a colon.
- **Sign-off-less messages.** "Thanks, the owner" is the default close. Never end with just "the owner" alone.

[[Work]]
