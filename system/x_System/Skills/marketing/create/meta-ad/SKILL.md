---
name: meta-ad
description: Meta Ads creative generation. Ad copy (headlines, primary text, descriptions) + image briefs per placement. Enforces hard character caps per element at compose time per marketing/create/reference/character-limits.md.
argument-hint: "[product] [objective] [placement]"
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob
version: 1.1
last_updated: 2026-04-25
exportable: true
---

# Content Type: Meta Ad

> **Copy default:** pick the lever each ad pulls (outcome, likelihood, time or effort) with `marketing/create/copy/value-equation/SKILL.md`, one lever per ad.

> **The creative is the targeting (P0, rules `meta-ads-never-narrow-audience` and `meta-ads-recommendation-safety`).** When the approved campaign uses broad targeting (Advantage+ audience on, country, minimum age), the copy, on-screen text and spoken lines guide who Meta finds. Name the buyer and their desk-side job in the hook. Never pair a brief with interest, job-title or lookalike suggestions, and never propose swapping creative into a launched ad set: reserve new creative for the next approved test ad set. Copy that leads the landing page somewhere the page does not follow hurts lead quality, so match the ad promise to the page headline. Full checks: "Recommendation safety gate" in `marketing/meta-ads/SKILL.md`.

Generates Meta Ads copy and creative briefs. Always produce 3-5 variants for A/B testing. Load product voice and positioning before writing.

## Before Writing

- Judge paid Meta copy and taglines by results within the owner's approved brand guidelines. Test retired or off-message wording only with the owner's approval. See `marketing/meta-ads/SKILL.md` "Ad copy and taglines".

**Review recent content first:**
- Scan `Efforts/Work/Create/meta-ad/` for the last 10 days of ad sets. Read them. Note hooks, angles, and copy patterns to avoid repeating.

**Keywords (P0):** every variant passes the "Keywords for Meta Ads" checklist in `x_System/Skills/marketing/meta-ads/SKILL.md`: explicit audience callout on screen in the hook, role keyword on screen and spoken, role keyword in the first 125 characters of primary text and in the headline, one primary role keyword per variant.

## Dependencies

- `x_System/Skills/marketing/meta-ads/reference/creative-specs.md` - dimensions and text limits
- `x_System/Skills/comms/SKILL.md` - voice rules (, tone)
- `{reference_path}/{slug}-voice.md` - product voice
- `{reference_path}/{slug}-positioning.md` - product positioning
- `{reference_path}/{slug}-facts.md` - product facts and metrics

## Hard Character Cap (Compose-Time Enforcement)

Source: `marketing/create/reference/character-limits.md` (verified 2026-04-25). Each ad element has its own cap. Compose to the recommended value, never the maximum.

| Element | Recommended | Hard Maximum | Compose to | Notes |
|---|---|---|---|---|
| **Primary text** | **125 chars** | 63,206 chars | **125** | Above 125 hidden behind "See more" on mobile. Hard cap is technically 63,206 but anything beyond 125 is invisible to most viewers. |
| **Headline** | **27-40 chars** | **255** chars (varies by placement, Reels Overlay only 10) | **27** | Reels Overlay placement caps at 10 chars. Most placements truncate at 27. |
| **Description** | **25 chars** | **30 chars** | **25** | Often hidden depending on placement. |
| Link display URL | 30 chars | 30 chars | 30 | Auto-generated from URL |

**Rule**: Your core message MUST land within the **recommended** column, not the hard maximum. Write for truncation. The hard maxes exist for edge cases; never compose to them.

### After every draft (initial AND every revision):

1. Run exact byte count for each ad element separately:
   - `echo -n "$PRIMARY_TEXT" | wc -c`
   - `echo -n "$HEADLINE" | wc -c`
   - `echo -n "$DESCRIPTION" | wc -c`
2. If any element exceeds its **recommended** value, redraft. The recommended values reflect what users actually see; the hard maxes reflect what the API will accept. Always optimize for the recommended.
3. For Reels Overlay placement, verify headline <= 10 chars or remove from Reels placement entirely.
4. Record verified counts per element in working doc YAML frontmatter, per variant:
   ```yaml
   variants:
     - id: v1
       primary-text-chars: 118
       headline-chars: 24
       description-chars: 23
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-04-25)
   ```

### Failure mode

If an element exceeds its recommended cap, the message will be truncated where users see it. The ad may serve, but performance will degrade. Always rewrite to fit the recommended cap, not the hard cap.

## Ad Copy Templates by Objective

### Conversion (Demo Request / Free Trial)

**Primary text pattern**: Pain point + solution + social proof
```
[Pain point in 1 sentence]. [Product] [benefit]. [Social proof].
```

Example variants:
1. "Compliance deadlines slip through the cracks. YourCompany catches every one. Thousands of customers use YourCompany."
2. "Manual processes cost your team 20 hours a week. YourCompany automates them in minutes."
3. "Your SOC 2 audit is coming. YourCompany keeps every control documented and current."

**Headline pattern**: Action + benefit
```
[Verb] + [Specific Benefit]
```
Examples: "Automate Compliance", "Book a Demo", "Try Free for 14 Days", "See It in Action"

**Description pattern**: Proof or detail
```
[Social proof stat] or [Specific detail]
```
Examples: "Thousands of customers use YourCompany", "No credit card required", "Set up in 5 minutes"

### Awareness (Brand / Product Launch)

**Primary text pattern**: Big claim + context
```
[Bold statement about the category]. [What makes this different]. [Invitation to learn more].
```

**Headline pattern**: Category claim
Examples: "The Future of Compliance", "AI Employees, Today", "Workflow Automation, Reimagined"

### Traffic (Blog / Content)

**Primary text pattern**: Curiosity hook + value preview
```
[Question or surprising stat]. We [broke down / analyzed / built] [topic]. [What they'll learn].
```

**Headline pattern**: Content title (shortened)
**Description**: "Read the full guide" or "5-minute read"

### Retargeting

**Primary text pattern**: Reminder + urgency + offer
```
[Reference to their previous visit]. [Reminder of key benefit]. [CTA with urgency].
```

Examples:
1. "Still evaluating workflow tools? See why teams switch to YourCompany in their first week."
2. "You checked out our pricing. Let us show you the ROI. Book a 15-minute demo."

## Hook Patterns (First Line)

The first line of primary text is everything. It determines if users stop scrolling.

**Patterns that work for B2B:**
1. **Pain question**: "Still tracking compliance in spreadsheets?"
2. **Bold stat**: "Companies waste 20% of revenue on inefficient processes."
3. **Social proof lead**: "Thousands of customers use YourCompany."
4. **Contrarian**: "You don't need more project management tools."
5. **Before/after**: "Before YourCompany: 40-hour audit prep. After: 4 hours."

**Base-rate shapes to test.** These opener patterns come from observational research on organic X posts. Treat them as hypotheses for testing. They are not proven on Meta. Each new test ad set carries at least one of them as a hook variant, placed after the target audience callout. Use the campaign's hook rate and cost per proven signup to decide which variants to keep. Full table: `writing_systems.py hooks`.
- **Hidden price:** "Property managers: paying the plumber fast feels cheaper than digging up the warranty. It isn't."
- **Everybody wants, nobody wants:** "Everybody wants a tidy garden. Nobody wants to pull the weeds." Best fit for YourProduct: the boring part is the work YourProduct does.
- **Don't, fact, instead:** "Don't spend the ninth writing late notices one by one. The replies are where the money is. Instead, send YourProduct the list."
- **Stat shock:** only with a sourced number read that day. Never invent one.

Run `python3 x_System/Skills/marketing/create/writing-systems/scripts/writing_systems.py hookcheck --file <primary text>` on each variant and put the opener and its verdict in the variant label. A below-base opener ("The one question...", "I used to think...") is swapped unless the owner wrote it.

**Patterns to AVOID:**
- Generic openers ("Looking for a better way to...")
- Buzzword soup ("Leverage synergies to optimize...")
- Questions with obvious answers ("Want to save time?")
- All caps or excessive punctuation

## Variant Generation

Always produce 3-5 variants with different:
1. **Hook type** (pain, stat, proof, contrarian, or a base-rate shape above), with the hookcheck verdict
2. **Value prop angle** (time savings, compliance, visibility, automation)
3. **CTA style** (direct ask, soft invitation, curiosity)

Label variants clearly: Copy A, Copy B, Copy C, etc.

## Image Brief Generation

**No placeholders or editable elements.** Every generated image must be 100% complete and final. Never generate images with placeholder zones, empty areas for user-added content, or any element requiring manual editing. If a concept calls for a real photo, use a stylized abstract representation instead.

For each ad, generate an image brief that maps to `marketing/create/image/SKILL.md`:

```
Image Brief:
- Subject: [what the image shows]
- Style: [product screenshot / stat graphic / social proof / lifestyle]
- Aspect ratio: [from creative-specs.md]
- Brand: [load from voice/{slug}-brand.md]
- Text overlay: [headline if applicable, keep under 20% of image area]
- Mood: [professional, clean, modern / urgent, bold / warm, approachable]
```

**For product screenshots**: Use actual YourCompany UI if available, or describe the screen to generate.
**For stat graphics**: Big number, supporting context, brand colors.
**For social proof**: Customer quote, their logo (if permission), clean background.

### YourProduct ad creative uses Character Bible v2

When YourProduct has an approved character design, use the owner's current character guide and reference assets for every Meta ad image that shows it. Use the approved version consistently and avoid superseded visual styles.

- **Look:** copy the colours, body shape, face and line style from the approved character guide word for word into the prompt.
- **Image-to-image, always:** convert `bible-v2--turnaround-reference.webp` to PNG and pass it as `--reference`, and pass a fitting bible v2 scene (for office ads `bible-v2--d01-office-desk-working.webp`) as `--style-reference` to `image/character/scripts/generate_character.py` with `--body-plan biped --expected-paws 4`. The default style reference is not bible v2, so never leave it on default for ads.
- **Keep all four paws visible.** A tablet held in both paws hides one and fails the paw check. Hold props in one paw.
- **Reference run:** `x_System/Attachments/yourproduct-meta-ad-sample/bible-v2/` (1:1 and 9:16), shown on the YourProduct gallery under Meta ad creative samples.

## Output Format

Present each variant as:

```
**Variant [A/B/C]** ([hook type] + [angle])

Primary: [text]
Headline: [text]
Description: [text]
CTA: [button text]
Image brief: [1-2 sentence description]
```

After all variants, add:
```
Recommended test: Variant [X] vs Variant [Y]
Rationale: [why these two are the most different/interesting to compare]
```

## Voice Rules (from comms)

- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- No exclamation marks in B2B copy
- Conversational but authoritative
- Specific over vague (numbers > adjectives)
- Short sentences (especially for mobile)
- Active voice only

## QA Checklist

Before handing off ad variants, verify:
- [ ] Each variant is materially different in hook or angle, not just light wording swaps
- [ ] Primary text, headline, and description all fit inside recommended limits, not merely the hard maximums
- [ ] The core message lands before truncation in feed placements
- [ ] CTA button choice matches the objective and the destination page intent
- [ ] No claim, metric, or social proof exceeds what the loaded facts can support
- [ ] No em dashes (---) anywhere in ad copy or image text. Zero exceptions.
- [ ] The image brief names one clear focal idea and does not require overcrowded overlays
- [ ] Design audit passed on ad creative images (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit; no critical issues)
- [ ] Any screenshot, mockup, phone, laptop, monitor, or other device-based creative keeps UI only on the real visible screen area, never on lids, bezels, backs, keyboards, or other impossible surfaces

## Working Document (Mandatory)

Every Meta Ad set must be saved as a working document at:

`Efforts/Work/Create/meta-ad/YYYY-MM-DD {Campaign Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/review/live), `platform: Meta`, `objective` (conversion/awareness/traffic/retargeting), `product`
- All ad copy variants (A/B/C)
- Image briefs and Drive links for generated assets
- Test recommendations

Create this document when drafting begins. Update `status` as the campaign progresses.

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.

## YourProduct is "they" and "them", never "it"

Follow the product's documented pronoun rules consistently. Canon: `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md`, Pronouns, and `Efforts/YourProduct/Brand/YourProduct - Brand Line.md`.

Use the owner's approved YourProduct pronouns in ads, scripts, narration, subtitles, end cards, CTAs, headlines and primary text. If the brand uses they/them, follow these examples. Never "it" or "its". "Text them. Email them." not "Text it. Email it." "They email your vendors" not "It emails your vendors". Where a pronoun adds nothing, repeat the name: "Try YourProduct at product.example", not "Try it". Do not force "they" into every sentence: "YourProduct" plus a verb is always fine. "It" for other things (the leak, the work, the email) is unaffected. Before delivery, search the copy for "it" and "its" and check what each one refers to. Edit the live YourProduct website only with the owner's approval.

## Approval is never the headline

Lead with the primary customer benefit and describe approval controls accurately when relevant. Give secondary features space in proportion to their importance to the buyer.

For any YourProduct ad, video script, headline, subhead, primary text or end card: lead with the work YourProduct does as a teammate. Never make approval the hook, headline, subhead, end card or a pillar. Never show an Approve tap in every scene, and never write slogans such as "nothing sends until you approve" or "YourProduct drafts. You approve." One passing mention is the most, and only when it helps the story. Verify approval behavior against current public product documentation before making any claim. Canonical: rule `product-approval-not-headline` in rules.yaml; mechanical check `check_product_approval_headline` in `comms/outbound-consistency/scripts/email_qa_gate.py`.

## Taste checkpoint

**Variations and the owner's pick.** When the owner asks for this asset to be made, run `python3 x_System/Skills/marketing/taste/scripts/taste.py variations --medium ad --property <property> --job "<job>" --caller meta-ad` (add `--level flagship` for flagship work), make one variation per returned slot, show them labelled A, B, C with no technique names, ask "Which one do you pick? (A, B or C)", and log their answer with `taste.py pick --run <run_id> --choice <letter>`. Then ship the picked one under this skill's own rules. Skip when they ask for exactly one version, for content-only edits and for unattended crons. Detail: `marketing/taste/SKILL.md` "Variations and the pick".

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
