---
name: marketing/create/copy/value-equation
description: The default way we write persuasive copy. Scores every line on Hormozi's Value Equation (dream outcome, likelihood, time delay, effort), fixes the weakest lever, and swaps to one of nine other lenses when the reader or format calls for it. Use for website copy, landing pages, homepage or use case page rewrites, headlines, subheads, buttons, ads, one-pagers, decks, listings, marketing emails and cold outreach emails, and any "improve this copy" ask.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
deps: [marketing/create/copy, thinking/right-problem-first]
version: 1.1
last_updated: 2026-12-22
exportable: true
---

# Value Equation Copy (the default)

This is the default copywriting system for websites, landing pages, marketing emails, and other persuasive copy.

```
          Dream outcome x Likelihood it works for me
Value  =  ------------------------------------------
                 Time delay x Effort
```

**What is at stake:** a stranger gives a line about two seconds. If it says how the product works instead of what they get, how sure it is, how soon and how little they do, they leave and never see the good part.

**This skill decides what a line says. The brand or voice guide decides how it sounds.** When they disagree, the voice guide wins the wording and the line is written again.

## The method, in order

1. **Right problem first.** Name the reader and their most painful problem, with evidence (`thinking/right-problem-first`). The equation cannot save a line about a small problem.
2. **Read the live copy,** not a draft or an old audit. List every line with its word count and what sits beside it: screenshot, chat mock, chart, button.
3. **Score each line 0 to 2 on the four levers.**

| Lever | 0 | 2 | Ways to move it |
|---|---|---|---|
| Dream outcome | Names a feature | Names the result in the reader's own words | Finish "so that..." and keep only that half |
| Likelihood | Bare claim | Something they can check | Real customer words, a counted number, a named tool, a track record |
| Time delay | Silent | A true time, start or finish | "in 30 seconds", "every Monday morning", "before each owner call" |
| Effort | Lists steps for them | Says what they stop doing | "without writing a reminder", "no new app" |

4. **Fix the weakest lever only.** One line carries one or two levers. The section carries all four. Hormozi's own point: bigger promises are the easy, lazy half. Time and effort are where competitors are weak, so look there first.
5. **Keep what already wins.** A line that scores 6 or more stays. So does a line the owner picked or wrote, and every customer quote, word for word. Say "keep" and why.
6. **Check the line for invention, not for exactness** (next section).
7. **Fit the slot:** same word count or shorter, same number of lines, same place. A copy job never moves layout.
8. **Read it cold.** Cover the rest of the page. Can a stranger say what they get? Read it beside its own screenshot: does the picture show the thing the line promises?
9. **Show before and after per section** with the lever each change moved, plus the lines kept.

## What we never invent, and what we leave alone

Copy is judged by how well it performs. Between two lines, ship the one that will win. Never weaken, flag or hold a line because a word is loose.

- Never invent a specific number, customer, quote or result. No source, no number: use the strongest plain outcome.
- Ordinary sales language is fine and is not a finding: "never miss a renewal", "every", "always", "the whole office", "some of the largest", "for a limited time" on an offer we really run.
- When a count changes on one page, search the whole site for the old count and report every page that now disagrees.
- Use urgency on a real offer: for example, "For a limited time, get bonus starter credits" when you actually run that promotion. Do not make up an offer, price, refund guarantee, end date or "3 spots left" count.
- Sample data inside a product mock stays in the mock. It is never the sales line beside it.

## The nine other lenses

Start with the Value Equation. Switch when the reader's situation matches. For "give me variations", write one per lens and label each.

| Lens | Switch to it when |
|---|---|
| Problem, agitate, solve | The reader feels the pain but has not named it: cold ads, first line of a guide |
| Before, after, bridge | A customer story or case study |
| Jobs to be done | They are choosing a way to get a job done, not a tool: use case pages |
| April Dunford, contrast with today's way | They already have a habit or rival: comparison and alternatives pages |
| PersonB Schwartz, unique mechanism | A crowded market where every promise sounds the same |
| Claude PersonC, reason why | A claim that sounds too good: say why it is true |
| PersonD Ogilvy, clear and specific | Headlines for search, listings, directories |
| Joanna Wiebe, customer's own words | We have real reviews or call quotes to lift from |
| Ann Handley, plain and human | Help text, onboarding, product messages, anything stiff |

## How it fits each surface

| Surface | How to use it | What wins over it |
|---|---|---|
| Homepage, landing and use case pages | Full method. Headline: outcome plus time or effort. Subhead: how, in one sentence. Proof band: likelihood. Steps and FAQ: effort. Closing ask: time. | Site rules: subheads under 85 characters, headlines 3 lines or fewer, the search phrase in the title and headline where true |
| Ads | One lever per ad, tested one against another | Platform rules, `create/meta-ad`, YourProduct claims |
| Marketing emails and newsletters | Subject: outcome or time. Body: one outcome, one proof, one ask. The button names what they get. | The property's email skill |
| Plain-text cold outreach emails | **Thinking tool only, never the wording.** See below. | Plain, direct prose |
| Personal replies, internal messages, legal, family, hiring | Do not use it | Out of scope for marketing copy |
| Decks, one-pagers | One lever per slide title. Likelihood gets the most room: buyers check. | The format skill |
| SEO articles and guides | Title, intro promise and ask only. The body answers the question. | The blog skill |
| Social posts in the owner's name | Not the default. Use a system from `create/writing-systems`. | Voice first, writing systems |
| YourCompany feature videos and feature release emails | Not for the title slide, first line or email subject: those name the feature in plain words (`create/video/reference/script-writing-system.md`, "YourCompany feature videos: what, why, how, where"). The "Dream outcome" score applies only to the "why it matters" line. | The feature video framework |
| Directory listings | Short product overview and key outcomes in plain, factual vendor voice. | Platform listing guidelines |

### Plain-text cold outreach emails

Plain-text outreach works better when it is direct rather than structured like an ad. Use the equation to check the substance, then write concisely:

| Lever | How it fits in plain-text outreach |
|---|---|
| Dream outcome | The one light sentence on why it matters to them |
| Likelihood | Concrete context or verifiable proof rather than a bare claim |
| Time delay | A small, concrete first step (such as a short walkthrough) |
| Effort | Low-friction setup or hands-on onboarding support |

If a lever is missing, add one plain clause. Avoid hype words like "zero", "10x", "instantly", or stacked benefit lines.

## Before it ships

- **YourProduct:** they, never it. Never lead with approval. No "no credit card". Channels in the order text, email, Slack, Microsoft Teams. No jargon such as pull request for non-technical readers. Read `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md`.
- **YourCompany:** its voice and facts files through `marketing/reference/loading-protocol.md`.
- No em dashes. Plain words over marketing words.
- **Live page:** start from the latest live version, change only text, and ship every language the page has. Then prove it: compare the page structure before and after with `scripts/copy_only_diff.py` (the tags must be identical and only words may differ) and look at desktop and phone.
- The owner's own words are direction for the idea, not copy to paste, unless they hand over an exact line.

## Worked examples

| Before | After | What moved |
|---|---|---|
| Get the notes from every call. | Turn every call into finished work. | Outcome. Notes are a commodity; finished follow-ups are not |
| Ask, approve, ship | Ask once, get it done | Effort. Three steps for them became one |
| (body was sample data) "Eleven work orders open across six communities. Oldest is Unit 14..." | YourProduct finds the oldest open work orders and shows who is holding each one up. | Outcome. The sample data was already in the chat beside it |
| Your property software and every team, working as one. | Stop copying work between your systems. | Effort. A slogan became a chore they lose |
| "Give the reminders to YourProduct." + button "See YourProduct in action" | "Finish the access review. Stop begging managers." + button "Finish my access review" | Outcome. Handing a chore to the product is not a payoff, and the button names what they get |
| More doors, not more hours. | Kept | Outcome and effort in five words, and it landed with real buyers at a trade show |

Store full before-and-after copy analyses alongside each target page's notes.

## Learning

When the owner changes or rejects a line, add the pair to the table above in the same turn with the reason. When a page has enough traffic to read, record signups before and after in the page's note. Until then, say plainly that the lift is not measured.

## Sources

- Hormozi, *$100M Offers*, "The Value Equation"
- The other lenses: `../references/copy-canon.md`

[[Work]]
