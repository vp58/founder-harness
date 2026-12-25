---
name: product-customer-story
description: YourProduct case study, customer story and testimonial page skill for product.example. Use for any "case study", "customer story", "testimonial page", "success story" or "build <customer>" for a YourProduct customer, and for adding a customer story section to a use-case page, the homepage or the customers index. Covers the order of work (raw sources, permission ledger, real assets, voice pack, then writing), writing through the customer, evergreen time, small-team positioning, concise titles, the in-scene hero (logo, company name and city drawn into the scene, never pasted on top), the data-file build and story band on product.example, the preflight checks, publishing after owner and customer approval, and the one sign-off ask through the relationship owner.
argument-hint: [customer name]
user-invocable: true
allowed-tools: Read, Edit, Write, Bash, Glob, Grep, WebFetch
deps: [marketing/websites/yourproduct-web, marketing/create/image, marketing/create/image/product, marketing/voice-lab, marketing/websites/yourcompany/blog/case-study]
version: 2.0
last_updated: 2026-12-14
---

# YourProduct Customer Story

Built from customer story editing principles. Each editorial lesson is traced in `LEDGER.md` to the principle or check below. The golden example, with why each part is the way it is, is `GOLDEN.md`. The YourCompany case study skill (`marketing/websites/yourcompany/blog/case-study/SKILL.md`) is for company.example WordPress stories; use it here only for its system crawl.

The bar: the first draft the owner sees already meets every principle below, so they never give the same correction twice.

## The seven principles

Each principle applies across customer stories.

**1. Tell it through the customer, in the brand voice, never as a report.**
Load the voice pack before writing a word, keep the customer's vivid lines, write scenes, not status bullets.
Illustrative example: replace a summary of setup decisions with a scene showing the customer responding to a message.

**2. The customer is shown at their best and nothing in the story ages.**
Keep customer size descriptions accurate and evergreen, avoiding point-in-time headcounts. No calendar dates or aging words in our own copy, durations instead. Illustrative example: describe how a small team grew its portfolio over several months. Quotes stay verbatim even when they say "new".

**3. Real assets first, and the customer's identity lives inside the picture.**
Pull the real logo, the real headshot and the real location before drafting. The hero draws the logo, company name and city onto a real surface in the scene itself. Show the customer's win through industry-specific props, such as a "LEASED" sticker on a "FOR RENT" sign. Default hero: YourProduct on their own with the brand in the scene.

**4. Titles are short, concrete and the same everywhere.**
Headline 36 characters or fewer, section headings 32. The headline starts with the customer's short name as its subject and states a concrete result the reader can picture (a number, an outcome); "adopts YourProduct", "chose YourProduct" or "meets YourProduct" is an event, not a result; one useful format is "How <customer> <result>". One title everywhere: the page H1, the hero text if any, the search title and the share card make the same claim. The search title is exactly the headline plus " | YourProduct"; never a different claim, a longer variant or a product tagline. Illustrative title: "How CompanyA saves time".

**5. Permission is a ledger from the customer's own words, never a teammate's summary.**
Before anything ships, list what the customer approved (exact quotes, credit, use) against what the story uses (facts, logo, photo, drawing, extra words). Check Slack, relevant Gmail accounts, HubSpot emails and the call recordings for the customer's own written OK. Confirm the customer has obtained any required internal sign-off before publication. Everything beyond the approval goes into one sign-off ask; nothing is quietly dropped or quietly used.

**6. The owner decides when to publish after customer clearance.**
Build to a noindex preview. Obtain explicit customer clearance for all intended uses and the owner's approval before publishing. Then send the live link and invite changes through the relationship owner. Never contact the customer directly.

**7. A finished story is distributed, not parked.**
The same turn it publishes, its proof goes where buyers decide: the matching use-case page, then the homepage quotes and the customers index, through the reusable story band (Step 9), in every language the host page has.

## Method: the order of work for customer stories

Do these in order. Complete source collection, permissions and asset checks before drafting to reduce revisions.

### Step 1. Raw sources and the working note

- Pull the rawest record: the full call transcripts (Gong, every call with the customer, not only the first), every Slack and Teams thread about the customer read in full, the testimonial thread, customer-shared usage examples, the customer's own website.
- Working note: `Efforts/YourCompany/Marketing/Case Studies/<Company> - YourProduct Customer Story.md`. A claims table with every fact, its date and its source link. The note keeps the dates; the page does not.

### Step 2. Permission ledger (principle 5)

One row per quote: its exact approved wording character for character (including any corrections supplied by the customer), status (approved, asked, not asked), who approved, where, and for what use. Each approved row links the exact message where the customer (or the teammate relaying the customer) gave it, and says which. A relayed approval is recorded as relayed, and the customer's own OK goes into the sign-off ask. Then two columns: approved (those quotes, the credit line exactly as approved, the use) and used (story facts, logo, headshot, drawing of the person, any extra words of theirs). For example, approval of quotes and attribution for a blog post may leave facts, logo and headshot awaiting clearance.

### Step 3. Real assets (principle 3)

- Logo from the customer's own site, largest size, vector first. Headshot from a source tied to the person, with an identity check in the note (cross-check against authoritative company and CRM records). City from the site footer or contact page.
- Gather them by default, even when they are not yet cleared: include them in a private preview and the sign-off request before public use.
- Files to `x_System/Attachments/<slug>-story/`, never git, except the web copies the page serves from `public/customer-stories/<slug>/`.

### Step 4. Voice pack (principle 1)

Run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel customer-story --task <customer>` and read the whole pack: `Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md`, then `Efforts/YourCompany/Marketing/yourco-customer-stories.md`. Write the printed receipt id into the working note as `voice_receipt: <id>`; preflight checks it. A story is told through the customer, not in the owner's voice; any line posted as the owner (a LinkedIn share, a founder note) uses `--channel linkedin` or `--channel blog`. YourProduct rules for every surface (YourProduct is "they", upright on two legs; approval never the headline; no "no credit card" claim; introduce YourProduct fresh; never name competitors or the connector provider) live in `x_System/Assistant/bootstrap/generated/rules/company.md`.

### Step 5. Write it (principles 1, 2, 4)

- The customer is the protagonist. Tell what happened in moments; do not explain how YourProduct works. A sentence whose subject is YourProduct's connections, settings, workspace or architecture is explanation and goes (for example, a list of connected tools). Product facts appear only as what the customer did or saw in a moment (for example, the customer received an answer to an invoice question). The facts box names the customer's own system (for example, "Property system: <system>"), never a list of connections.
- Pronouns from the record: how the customer refers to themselves and how teammates refer to them on calls and threads. The "never infer pronouns from a name" default is about guessing; it does not mean avoiding pronouns the record gives. Use the first name once per paragraph at most, then the pronoun; never open two sentences in a row, or two sections in a row, with the name. Preflight counts this (`--story`). Illustrative example: "PersonA opened the report. They checked the totals." If the record is silent, write around it.
- Approved quotes verbatim, never trimmed or merged. Approval does not cap the voice: keep a vivid unapproved line in the draft and add it to the sign-off ask. Every vivid line of the customer's that is not on the page goes in a `## Lines left out` list in the working note, each marked "in the ask" or "principle 2"; every "in the ask" line is in the sign-off ask, so the customer can approve it. Preflight checks the list exists. Exception: a line that breaks principle 2 stays out and is not asked.
- Never the report layout (bold label plus two or three sentences per line, or a heading plus two short sentences); that format is for messages to the owner. Every section is at least one full scene: a paragraph of four or more sentences with who, where, what was said and what happened, in the customer's words where possible. Preflight flags a section under 60 words of prose.
- Editor pass, written down: after the first full draft, write a short `## Editor pass` in the working note with two lists, each with at least one entry. Wrong: what is unproven, overstated or wrong, and the fix. Missing: the vivid line, the customer's words, the moment, the stakes, and where each now sits in the prose (the stakes go in our prose too, not only in a quote block). A pass that only removes is a failure because it can erase the customer's stakes. Preflight checks the section exists.
- Evergreen: durations and relative time ("on the first setup call", "a week later", "in under four months"); a recurring holiday without its year ("Thanksgiving Day"); no "recently", "this year", "new company" in our words. Machine dates in structured data stay.
- Evergreen sizing: avoid point-in-time headcounts unless company size is an approved point of the story.
- No customer financials, no invented or rounded-up numbers, every fact traceable to the claims table. Shortening never sharpens a claim ("nearly doubled" never becomes "doubled"; growth before adoption cannot be attributed to the product).

### Step 6. Titles (principle 4)

Measured on the live `CustomerStory.astro` (390px phone, 1440px desktop): headline 36 or fewer (2 lines on a phone, 1 on desktop), section heading 32 or fewer, search title 60, description 160. Sentence case, no colon-and-subtitle, no closing period, no hype. The slug and URL never change when a headline does.

### Step 7. The hero: brand and place inside the scene (principle 3)

- Three or four concepts, each a place the brand truly lives in that industry: a yard sign with a city rider, the logo painted on an office window, a vehicle door decal, a polo, a clipboard; for a scene of the win, the industry's own props, true to the detail (a rental is "FOR RENT", not "For Lease"). The city through true local details (verified landscape, architecture and vegetation) plus the city name lettered on a real surface. No invented landmarks, no other organisations' marks, no decorative brand shapes in the scene.
- How: copy `scripts/inscene_hero_example.py` and change CONCEPTS, LOGO_RULE and CITY. It calls `image_provider.generate_image` (standard profile, Azure gpt-image-2, no paid fallback) with `image_paths=[YourProduct identity reference, the customer's logo, the headshot if the person is in it]`, the YourProduct PRESERVE and PHYSICS clauses from `marketing/create/image/product/scripts/product_scene.py`, and a BRAND MARK clause that describes the logo in words and spells every word letter by letter. Check logo fidelity on every concept. `product_scene.py generate` as is does not work here (its style clause bans text and logos). Never generate a plain scene and composite the logo, name or headshot on top.
- Accuracy: crop the logo area at full size and compare with the source logo (mark, letterforms, spelling, colours). Nearly right is a fail; regenerate. Drop a tagline the surface would not carry.
- The default hero also shows the win with one true prop: a property-management illustration could show YourProduct holding house keys beside a sign; a rental win can carry a LEASED sticker on a FOR RENT sign; an insurer's could be a finished inspection letter. Location alone is not the story.
- The person, two versions, both shown to the owner in the preview message so they can pick: one with the person drawn in YourProduct's illustrated style (a faithful, flattering likeness from the headshot, doing something true, never a photoreal fake) and one with YourProduct alone. Lead with YourProduct alone; offer the person version, use it only if the owner picks it and the customer has approved it.
- Native sizes, each composed for its frame, never cropped from another: hero 2048x1152, share 1216x640, square 1088x1088 (the square feeds the story band). Upright YourProduct, round paw-hands, one hidden paw-print. Every batch goes on the YourProduct image gallery page in the same turn. Keep the earlier set in Attachments.
- Every image on a story is a finished brand asset: sharp, evenly lit, no blur or colour cast. A blurry video still is never shipped as is.

### Step 8. Build on product.example and preflight

- Repo `yourcompany/product-website` only. A story is one entry in `src/data/customer-stories.ts` rendered by `src/components/CustomerStory.astro` at `/customers/<slug>/`, assets in `public/customer-stories/<slug>/`. Set `bandImage` to the square. `published: false` keeps it noindex and out of the sitemap.
- Branch, draft PR, preview link. Run preflight before the owner sees it:
  - `python3 x_System/Skills/marketing/websites/yourproduct-web/customer-story/scripts/story_preflight.py --note "<working note>" --repo <product-website checkout> --story <slug> --name <first name>`. It checks the voice receipt, the permission ledger, asset and editor pass sections in the note, the story's name repetition, scene length and search title, then runs the site gate.
  - The site gate (`scripts/validate-customer-stories.mjs`, in `npm run build` and CI on every PR) fails on: a title over its limit, a colon or closing period in a headline, a calendar date, year or aging word in our copy, point-in-time headcount wording, a `/customer-stories/` file that is not committed, a published story whose hero alt does not name the company and city in the scene, a published story without a share image.
  - By hand on the preview: HTTP 200, the hero renders, quotes match the approval character for character, a screenshot at phone and desktop.

### Step 9. Publish, distribute, sign-off (principles 6 and 7)

- After recorded customer clearance and owner approval: `published: true`, merge with CI green, verify the public URL at phone and desktop, in the sitemap, share card shows the hero.
- Same turn, distribute: add `<CustomerStoryBand slug="<slug>" id="<page>-customer-story" />` (`src/components/CustomerStoryBand.astro`) to the matching use-case page, placed right after the page's main promise (on `/use-cases/property-management/` it sits under the hero's "More doors, not more hours.", after the integrations band). The band leads with the pull quote and the exact approved credit, shows the city, the story's own description and the square in-scene image, and links to the story. It shows no portrait or separate logo, and each placement must be covered by the customer's approval. Translate its framing in `src/i18n/manual-translations/customer-story-band.json`; the quote is translated for meaning and labelled "Quote translated from English" on non-English pages; the link stays on the English story until the story is translated. Homepage quotes (`HomeQuotes.astro`) and the customers index reuse the same data.
- Sign-off: one staged card (request_approval.py, Approve button) to the relationship owner in the thread where the quotes were approved. It lists every used-beyond-approved item from the ledger, plus the drawing and the no-drawing version if a drawing exists, in evergreen wording. Before publish it asks for sign-off; after publish it thanks, sends the live link and invites changes. When the page changes while the card is unsent, restage it (it retires the old one). Never say a card is below until request_approval.py has returned and confirmed successful staging.

## Lessons that live elsewhere (loaded by their own owners)

- Voice first for any writing: core rule `voice-first`, `marketing/voice-lab`.
- In-scene brand marks for any customer or partner image: `marketing/create/image/SKILL.md` ("Customer and partner brand in the scene").
- Title limits and story content checks: product-website `scripts/validate-customer-stories.mjs`.
- Briefs to workers state the outcome the owner asked for, never a method that contradicts it: `x_System/Assistant/cx-chat-listener/CLAUDE.md` ("Outcome over method rule").

## Open questions for the owner (taste, not yet decided)

Set these editorial preferences before standardizing the format:

1. First person or third? Long customer quotes carrying the story, or third person with quotes as punctuation in a conventional case study?
2. How much story versus product detail?
3. Section structure: problem, what YourProduct does, one moment, what comes next, or one running narrative?
4. Register: warm and conversational like the customer's speech, or the cleaner YourCompany case study register?

Record their answers here with their words and the date, then remove the question.

## Changelog

- Use professional images with industry-appropriate props and no added shapes in scenes. Keep the title consistent, base approval on the customer's own words and verify internal sign-off. Follow the assets-first order, include the story band and distribution step, run preflight and the site gate, and consult `LEDGER.md` and `GOLDEN.md`.

- Publish only after approval and follow up with the customer.

