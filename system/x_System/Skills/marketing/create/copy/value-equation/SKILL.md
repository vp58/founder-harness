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

Use this system as the default way to write copy for websites and other copywriting tasks, including email copywriting.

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
6. **Prove every claim** (next section).
7. **Fit the slot:** same word count or shorter, same number of lines, same place. A copy job never moves layout.
8. **Read it cold.** Cover the rest of the page. Can a stranger say what they get? Read it beside its own screenshot: does the picture show the thing the line promises?
9. **Show before and after per section** with the lever each change moved, plus the lines kept.

## Truth floor (never traded for a stronger line)

- A number, time or count ships only if the live product, the site or a real customer supports it. No source, no number: use the plain outcome.
- No "never", "always", "guaranteed" or "every" unless it is literally so. "Get renewal offers ready before leases expire" beats "Never miss a renewal".
- When a count changes on one page, search the whole site for the old count and report every page that now disagrees.
- No invented urgency or scarcity. No price, guarantee or offer we do not have.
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
| Plain-text outreach emails | **Thinking tool only, never the wording.** See below. | Conversational voice guide |
| Replies, internal messages, lawyers, family, hiring | Do not use it | Their own rules |
| Decks, one-pagers | One lever per slide title. Likelihood gets the most room: buyers check. | The format skill |
| SEO articles and guides | Title, intro promise and ask only. The body answers the question. | The blog skill |
| Social posts | Not the default. Use a system from `create/writing-systems`. | Voice first, writing systems |
| YourCompany feature videos and feature release emails | Not for the title slide, first line or email subject: those name the feature in plain words (`create/video/reference/script-writing-system.md`, "YourCompany feature videos: what, why, how, where"). The "Dream outcome" score applies only to the "why it matters" line. | The feature video framework |
| Directory listings | Outcome and verified capabilities, in our own plain voice, no hype. | Platform guidelines |

### Plain-text outreach emails

Plain-text outreach works best when it reads like a brief note rather than an ad. Pasting the equation directly into an email makes it sound promotional. Use the equation only to choose the substance:

| Lever | Where it belongs in a plain-text note |
|---|---|
| Dream outcome | The one light sentence on why it matters to them |
| Likelihood | Concrete, verifiable relevance or shared context, which carries more weight than a statistic |
| Time delay | A small first step: "here's a quick 90 second video" |
| Effort | The offer to do it for them: "Happy to jump on a quick call to get it set up too" |

If a lever is missing, add one plain clause in natural wording. Avoid "zero", "10x", "instantly" or stacked benefit lines.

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
| "Give the reminders to YourProduct." + button "See YourProduct in action" | "Finish the access review. Stop begging managers." + button "Finish my access review" | Outcome. Handing a chore to the product is not a payoff, and the button names what they get. The owner has not picked it yet |
| More doors, not more hours. | Kept | Outcome and effort in five words, and it landed with real buyers at a trade show |

Fictional examples: [[Moonbeam Umbrellas Homepage Copy Analysis]] and [[Moonbeam Umbrellas Cloud Rental Value Equation Copy]].

## Learning

When the owner changes or rejects a line, add the pair to the table above in the same turn with the reason. When a page has enough traffic to read, record signups before and after in the page's note. Until then, say plainly that the lift is not measured.

## Sources

- Hormozi, *$100M Offers*, "The Value Equation": `Atlas/Sources/<author>/Books/<book-summary>.md`
- The other lenses: `../references/copy-canon.md`

[[Work]]
