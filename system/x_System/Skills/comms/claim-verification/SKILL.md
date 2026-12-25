---
name: claim-verification
description: Check every fact before it goes into something that matters. Sets what counts as proof, how fresh it must be and how to write what is not proven. Use before a report, offer, contract, public page or message that states numbers, dates, names, quotes or what a product does, and for "is this true" or "check these claims".
user-invocable: true
argument-hint: "[text or file to check]"
allowed-tools: Read, Grep, Glob, Bash, WebSearch, WebFetch
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Claim check

A wrong number in an offer costs money. A wrong quote costs trust. Check first, then write.

## What good looks like

> 14 claims checked. 12 are right. "Founded in 2009" is wrong: the register says 2011. "Fastest in Germany" has no proof, so I changed it to "next-day delivery to 40 cities", which your timetable supports.

## Steps

1. **List the claims.** A claim is anything that could turn out false: numbers, dates, names, job titles, quotes, comparisons ("the first", "the only"), what a product does, what somebody agreed to, and "nothing found".
2. **Find the source for each.** Open it. Read the part that carries the claim, not the headline or the preview.
3. **Judge it** with the table below.
4. **Fix the text.** Correct it, make it weaker so that it is true, or cut it.
5. **Say what you did**, with the source for each important claim.

## What counts as proof

| Claim | Good proof | Not proof |
|---|---|---|
| A number about the owner's business | Their own system or books, read now | An old report, a slide, memory |
| A fact about another company | Its own site, an official register, a signed document | A list site that names no source |
| Someone said it | A transcript, recording or message, word for word | A summary, a recollection |
| Someone agreed to it | Their written yes, or a signature | Silence, "sounds good" about something else |
| A product does this | You tried it, or its current manual says so | A plan, a sales page of a rival |
| It was sent, paid or published | The item itself, seen at the other end | A success message from a tool |
| It does not exist | A search in every place it could be, all of which worked | One empty search |

## How sure

- **Proven**: a good source, read today. State it.
- **Likely**: one weaker source, or an old one. State it with its source and date.
- **Not proven**: leave it out, or write "not confirmed".

Two sources that copy each other count as one. If two good sources disagree, show both and say which you trust and why.

## How fresh

Jobs, prices, laws and counts change. For those, use a source from the past few weeks, or write "as of <date>".

## Extra care

- For a contract, medical, tax or legal question, point to the source and suggest a professional.
- Never make up a source, a link, a quote or a page number.
- A calculation is a claim too. Do it again a second way.
- Ask "who would be hurt if this is wrong?" The more it hurts, the better the proof must be.
