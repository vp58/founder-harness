---
name: company-research
description: Find out what a company is, how it is doing and what the owner has with it, from the owner's own records first and public sources second. Use before a draft, call, offer or contract with a company, and for "look up this company", "are they a customer", "who are they" or "is this supplier sound".
user-invocable: true
argument-hint: "<company name or website> [why you want to know]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
version: 4.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Company research

Answer three questions: is this the right company, what do we already have with them, and what should the owner know before the next step?

## What good looks like

> **Example Ltd**, freight broker in Hamburg, about 40 people (company site, checked today).
> They bought from you in 2022 and 2023, then stopped. The last email was a complaint about a late refund.
> New since then: a second depot, opened in May (local newspaper).
> Not known: revenue. They do not publish it.

## Steps

### 1. Be sure it is the right company

Fix the website first, then the legal name and the country. Many companies share a name, and one company may trade under several. Check parent, sister and former names. If two still fit, ask.

### 2. Look in what the owner already has

Search by name, by website and by the people there, in every source that is connected:

- `Atlas/Companies/`, `Atlas/People/` and `Efforts/`
- email in every account the owner set up, whole threads
- calendar, meeting notes and transcripts
- chat and shared files
- invoices, orders, contracts and signed documents
- a CRM or order system, if there is one

Settle this in one line: customer now, customer before, asked but never bought, supplier, partner, investor, or no contact. Say what proves it. An invoice proves it. A contact card does not.

### 3. Look at public sources

- their own site: what they sell, to whom, who runs it
- the official company register of their country: legal name, status, directors, filed accounts
- news from the past year
- open jobs, which often show where they are going

For a supplier or a large contract, also check reviews, court or insolvency notices, and whether the address and bank country fit the story.

### 4. When money is the question

- Use at least three years when they exist. One year is not a trend.
- Say what each number is: revenue, profit, orders or an outside estimate. Give the year, the currency and the source.
- Never compare numbers with different meanings.
- An estimate from a data site is an estimate. Call it one.
- If two sources disagree, show both.

### 5. Say how complete it is

For each source: **checked**, **empty**, or **not reached** and why. A failed search is never "nothing found".

## Write it down

Lead with what changes the owner's next step. If the company will matter again, save or update `Atlas/Companies/<Name>.md` with a source and a date for each fact. Link the people. Never overwrite the owner's own words.

For the people there, run `x_System/Skills/comms/person-research/SKILL.md`.

## Limits

- Never invent a number, a customer, a partner or a quote.
- Do not contact the company to find out more. Suggest the question to the owner.
- Do not get around a sign-in or a site that forbids automatic reading.
- Keep what the owner told you in confidence out of any text meant for others.
