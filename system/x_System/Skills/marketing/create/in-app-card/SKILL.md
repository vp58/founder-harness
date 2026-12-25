---
name: in-app-card
description: Make and judge small in-app announcement cards (HubSpot CTA, pop-up, slide-in, in-app message, product announcement) shown to people already using a product, such as the YourCompany My Work card announcing YourProduct. Holds the size limits, the method, the research on which style converts best, the results for cards 1 to 55 and how many people a test needs.
argument-hint: [product] [audience] [how many cards]
user-invocable: true
allowed-tools: Read, Write, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-12-24
exportable: false
---

# Skill: In-App Card

A card interrupts someone who opened the app to do their own work. At stake: a wasted interruption of a customer, and a one-time chance to show them something worth a click. So a card earns its place with one reason to click, understood in about three seconds, and it never covers the work.

## Style guidance

A small, plain card that looks like part of the app: one short line about one job, a small sample of the finished work, one sentence, one button. No cover photo, video, character or loud colour. Nobody has published a test of this exact case, so only our own test settles it.

| Evidence | What it says | Limit |
|---|---|---|
| [Chameleon 2025](https://www.chameleon.io/benchmark-report) | Text-only in-app messages completed 44%, with image 29%, with video 21%. Advice: 26 words at most | Vendor data, a pattern across companies, not a cause |
| [HubSpot emails](https://blog.hubspot.com/marketing/plain-text-vs-html-emails-data) | The plainer email won every test. The images version had 21% lower click-through | Email, no sample sizes |
| [Nielsen Norman Group 2007](https://www.nngroup.com/articles/banner-blindness-original-eyetracking/) | The more native an ad looks, the more it gets looked at | Old, measures looking |
| [Section, June 2026](https://www.sectionai.com/ai/the-ai-proficiency-report) | 82% of 5,026 US knowledge workers could not pick out what an AI agent is | So name the job beside the term |
| [Washington State University 2024](https://www.eurekalert.org/news-releases/1052886) | Products described as using AI were less popular | Consumer products |
| Against: [phone notification study](https://interruptions.net/literature/Bahir-CHIEA19.pdf) | 48.9% clicks with an image, 17.8% text only. A button took 35% to 42% | One line among many on a phone |
| Against: Wisepops website pop-ups | 5.71% with an image, 3.98% without | Different campaigns, strangers |
| [Button shape replication](https://arxiv.org/abs/2512.24521) | Button shape effects about 100 times smaller than first claimed | Covers shape, NOT colour |

Full write-up: research document. Re-read a source before quoting it again, and never stretch it past what it tested.

## Surface limits (YourCompany My Work, bottom left)

- 420 px wide. Keep it under about 415 px tall at the tested screen size so it stays clear of the task list. The renderer prints height, gap to the list, overflow and word count.
- Bottom left. Check that the help bubble and card leave every button accessible.
- One button and a close button. The button says what opens next, and that page must load and show what the card describes.
- Our cards run 38 to 48 words with labels. We have not tested the 26-word advice.

## Method

1. Read the results below, plus `../image/product/feedback.md`, `../copy/value-equation/SKILL.md`, `../../taste/SKILL.md` and the brand voice file.
2. Write each idea as one sentence with the product and audience removed. If two say the same thing, replace one. Ideas already shown do not count as new.
3. Verify every fact and count at its source that day. Counts on a card must add up. Example data carries the word "Example".
4. Render at real size inside the app, never only as a loose card. Open every image.
5. Critique on two different models and fix. Then rank blind: shuffle new cards with all old ones, no names and no hint of which are new (prompt in `scripts/judge.md`), two shuffles, two models. Ask for same-idea pairs and anything untrue or insulting. Remake those.
6. Report blind rankings as AI opinions, never as customer results.
7. Add the set to the YourProduct image gallery. Preview only: nothing changes in HubSpot without the owner's word.

Give each helper its own folder. Keep reusable scripts separate from temporary data so cleanup cannot delete them.

## Wording limits for YourProduct cards

YourProduct is "they". Introduce them fresh. Never use: "not just a chatbot", "no credit card", approval as the hook, replacing a hire, prices, competitor names, dog jokes, "you can now", hype words, a staff badge, a logo wall. Channel order: text, email, Slack, Microsoft Teams.

## Results so far

Six blind rankings of all 35 by AI reviewers. Average place over the last four (1 is best):

| Card | Idea | Place |
|---|---|---|
| 7 | The finished Monday report | 1.25 (first in five of six) |
| 16 | Sells the result | 3 |
| 1 | Four choices | 4.25 |
| 27 | An agent that finds their own work | 6.5 |
| 17 | Strong message, loud pink and red | 9.25 |
| 30 | Spots 14 failed payments first | 9.25 |
| 31 | One question in place of four searches | 10.75 |

- 4 and 18 also fit the evidence. 5, 15, 19, 21, 22 and 24 go against it (character, photo, drawing or loud colour).
- 28 (won't make up a number) split reviewers, from 5th to 35th.
- Cards 26 to 35: checks the bill, finds the job, won't guess, job title, spots trouble, one question, find your department, no copy and paste, workflow or agent, ready for the call. Small wording changes to 26, 30 and 33 came after the last ranking.
- Dropped: a dictionary card explaining "AI agent" (last or near last every time), a staff badge, a project deadline, instructions already written, agent against chatbot.
- Pattern: showing a finished job beats teaching the term.

## Building parallel use case sets

For example, take two cards with distinct hooks and adapt each to the same ten use cases. Cards 36 to 45 are 29 and 46 to 55 are 31, in the same order: new hires, compliance, offboarding, sales, projects, month-end close, maintenance, vendors, customer renewals, reporting.

- Only the use case text and the button change. Layout, headline and body sentence are the originals. In 31 the "One answer" box now holds a sample question and answer.
- Choose common use cases by grouping authorized, aggregated workflow names by job. Treat name matches as rough estimates. Remove use cases that repeat an existing card's message.
- Take each example from the page its button opens. Have blind reviewers identify each card's use case and flag any overlap. Repeat the review after wording changes.
- Treat AI reviewer rankings as opinions. Use click data to assess actual performance.
- An answer box holds two lines of question and two of answer. The renderer stops when a card goes over. Never edit card text with `sed`: `&` in the replacement repeats the match and garbles `&rsquo;`.

## Test size

- Estimate reach by counting approved recipients who opened the target screen in the past 30, 14 and 7 days. Count again before a test.
- Use the expected audience per variant and baseline click rate to calculate the smallest lift the test can reliably detect. Limit the number of variants accordingly.
- First compare two distinct messages. Then test the winning message in white against colour with the same words. Count sign-ups as well as clicks.
- Check previous campaigns in HubSpot and Intercom for a baseline click rate.

## Building it in HubSpot (if you use it)

- HubSpot's [A/B test](https://knowledge.hubspot.com/ctas/ab-test-your-calls-to-actions) runs only on website pages, landing pages and blog posts, and needs a beta switched on. For the app, make two slide-ins, each shown to its own half of the approved list.
- Its docs do not say that one row can have its own colour, so a colour band or quote box goes in as an image. Headline, body and button stay real text.
- Open each button link and look at the first screen. Use a section anchor if the link otherwise opens on an unrelated sign-up form.
- Keep the current build sheet in the campaign task note.

