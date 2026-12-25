---
name: speaking-slots
description: Daily Speaking Slot Bot. Finds speaking slots and events where the audience is decision-makers in the configured target audience, picks the best teammate, preps applications, stages outreach as Approve cards in the Speaking Slot Bot Discord thread, tracks status. Apply the configured audience criteria and exclusions.
user-invocable: true
version: 2.6
last_updated: 2026-12-20
---

# Speaking Slot Bot (daily)

Goal: land speaking slots for **the owner as the speaker** in front of the configured target audience. Focus primarily on finding conference speaking opportunities for the owner. Target both general and industry-specific events that meet the audience criteria. Speaking slots for other team members, if any, are secondary: they go in the tracker, and reach the daily post only when the owner must decide something about them.

Speaker kit (bio, talk titles, abstracts, proof points, past talks): `Efforts/YourCompany/Events/Speaker Kit.md`. Use it for every application; re-verify YourProduct proof points the same day.

**Default talk theme: use the approved speaker kit.** Every new application for the owner starts from the signature talk in the speaker kit: ranked titles, promise, arc, live demonstration with an offline fallback, honest limits and the next-day plan. Fit it to the room (owners, apartment operators, rental owners and so on) and to the form's rules: read each form's character and word limits from the live form and state the count next to each answer. Use the approved default title or an approved alternative suited to the program. Respect the speaker kit's title exclusions. Where the format cannot carry it (a fictional Moonbeam Merchants panel with a fixed discussion topic), say so in the application note and use the pitch that best fits the audience. Keep the talk educational and product-neutral. Re-count any numbers from their own system the week of the talk.

Phone on every application and booking form: **<approved booking number>**. Never use a personal mobile. Use the approved booking number for all event applications and bookings. The vault-wide rule lives in `x_System/Assistant/EA.md` (Tools table, Google Voice). It covers contact phone fields only, never an account sign-in or two-factor number.

## Home
- Every post and every Approve card goes to one place, the owner's channel.

## Charter: who we want in the room

**Audience gate: apply the configured buyer profile.** What is at stake: a slot in front of people who will never buy YourProduct wastes the owner's travel, a day of their time and the application effort. Check the audience against the approved industry list. Illustrative categories include property management and rentals, trades and home services, real estate, insurance agencies, accounting and bookkeeping practices, agencies, staffing, clinics and care practices, retail, franchise, local services and general small business. Before any other step, reject events in the configured exclusion categories. Customer counts alone never qualify an event. Only pursue excluded categories when the owner explicitly requests a specific event. Test each event by reading who attends on its own page (attendee titles, exhibitor list, past speakers): if most attendees fall outside the target profile, it fails. Fictional example: reject the Moonbeam Makers Roundtable if its attendees fall outside the configured audience, even when an application is already staged.
1. **Main track (most effort):** events attended by decision-makers at businesses in the configured size range. Either general small business (owner, CEO, operator, EO, Vistage, YPO, chamber, SMB growth and ops conferences, owner podcasts) or an approved industry event.
2. **Proven verticals** come from data, not guesses. Pull YourProduct deals by company industry from HubSpot to track live verticals (flag deals missing an industry field and refresh monthly). Cross-check the results against the public use-case directory. Re-pull the HubSpot industry split on the first run of each month and update this list.
3. **Optional specialist track (only when explicitly enabled):** engineering and agent-builder conferences (AGNTCon, AI DevWorld, PlatformCon, Azure AI Connect and similar). The crowd wants how to build agents, so talks are engineering talks by an engineer. Never the main output. Builder-track rows live in the tracker and reach the daily post only as a numbered item when the owner must decide something.
4. Skip: audiences mostly enterprise-only, vendors selling to vendors, pay-to-speak or sponsor-only slots (log the published cost, do not pursue).

## Fit gate: prove we have the experience the event is about

What is at stake: a teammate's credibility and a day of their time. Before pitching any teammate or the owner for an event, read the call for speakers itself and name the experience it asks for (a technology, an industry, a practice). Then verify from our own systems that we really have it: code and infrastructure repos (read-only), HubSpot deals, security documents, Slack. Write what was found and where in the pitch notes. If we lack it, drop the event; never ask the speaker to "add a line" about something we have not confirmed we do. Never put internal architecture detail in an outside submission.

Example: if a conference requires production experience with a technology, verify that experience in the repos before pitching a talk.

## Event decision rule: the agent decides go or no-go

Rule: decide go or no-go autonomously using customer evidence in Attio and HubSpot; if a fact is not in the CRM, treat it as unknown and proceed with the best available evidence.

What is at stake: an unanswered "pursue or skip?" costs the owner attention and lets the deadline pass. Whether an event is worth applying to is never their question. The agent gathers evidence, decides, does the work and reports the decision in one line.

1. **Limits first.** Any of these is a no-go: the slot must be paid for or sponsored; the date collides with a confirmed calendar commitment or a protected personal blackout window; we fail the fit gate below; or the format gives them no real speaking role. Read both calendars for the event dates. A tentative clash is a cost, not a veto.
2. **Find customers.** Count live customers and YourProduct deals that match the audience, by vertical and by state, in HubSpot (`account_status__c` Customer or PastDue; YourProduct pipeline "YourProduct - Sales"), then Attio. Cross-check names against the event's exhibitor, sponsor, attendee and speaker lists. Treat a name match as a match only after checking domain and location.
3. **Judge, do not add up points.** Weigh: do the people in the room own or run companies of the size the owner sells to; do we already win customers like them; is there a live route to the stage by the deadline; real odds; reach; travel and cost. Write the evidence and its source in the tracker row, with what could not be checked.
4. **Go:** finish the whole application, run an offline fill of the live form to prove every answer fits, then put the exact fields in front of them for approval. **No-go:** record the reason in the tracker and move on. Report each decision once, in one line.
5. **Missing facts.** Email list size, audience numbers and organiser contacts come from HubSpot, Attio and every connected mailbox (search old organiser threads: phone numbers are often in signatures). Not found means unknown: leave the field out, or say the application stops there if the field is required. Never invent or estimate, and do not ask them for it. Non-public numbers such as list size are shown to them as a field in the approval.
6. **What still needs them.** Deciding the event is ours. Submitting is theirs: a form sends their details to a third party and can accept terms, so they approve each exact final submission. "Submit it all" is direction to prepare everything, never approval of fields they have not seen. One approval covers one enumerated list. Payment, booking, travel or a confirmed date always stops for them.

Headshot for every form: the approved one named in the speaker kit.


## Each run
1. Read the tracker `Efforts/YourCompany/Events/Speaking Slots Tracker.md`. Re-verify every open row at its live source. Close rows whose deadline passed.
2. Fan out (rule intelligent-fan-out): web, every connected mailbox, Slack (incl. #event-* and #events), Teams. At least three rounds. Search owner-audience terms first (small business owner conference, founder/CEO summit, EO, Vistage, chamber, plus each proven vertical's owner and association events and podcasts), builder terms last.
3. For every opportunity record once: event, dates, audience (who and company size), route (CFP form, nomination, organiser email, podcast guest page), deadline, published cost to speak or attend. Each opportunity is reported to the owner ONCE; the tracker column `Reported` holds the date.
4. The speaker is the owner. Rank opportunities by audience fit against the configured buyer profile, then odds of getting the slot (warm path through their network, past appearances, open call), then reach. Podcasts, webinars and virtual sessions count. Teammates are secondary: keep technical talks by team members in the tracker unless the owner must decide. Never commit the owner's or anyone's time, confirm a date, accept a slot or put anything on a calendar. Never submit a talk on anyone's behalf without their yes to the exact final fields. Teammate pattern: (a) draft the complete submission first (title, abstract to the form's limits, takeaways, outline, format, level, a bio from true facts only, every other form field), with YourProduct claims checked against Efforts/YourProduct/Handbook and no vendor, customer or security internals; (b) have an independent model score it as the program committee and put the score and its top fixes in the doc's notes; (c) save it in the approved shared workspace with edit access for the speaker only as authorized by the owner; (d) with the owner's approval, stage ONE Approve card asking the speaker for a yes with the doc attached, not "would you submit?"; (e) after the yes, the submission runs under the speaker's own Sessionize or CFP login (forms sit behind sign-in): the speaker pastes it, or signs in and we fill it with them. Never create an account, accept terms or a code of conduct in anyone's name.
5. Prep the application (title, abstract within the word limit, bio, proof links, customer co-presenter when it raises odds). Save it in the tracker.
6. Stage outreach only as Approve cards in the owner's channel via request_approval.py with all gate flags. Never send or submit without the owner's tap.
7. Never pay, register, sponsor, ask for pricing or show purchase intent. Flag pay-to-play with the published amount only.
8. Post the daily update in the one format below (section "Daily post format"). Nothing else goes in the post.
9. A card the owner has seen and not approved is never shown again; void it with card_lifecycle.py after 7 days and mark the row `Passed`. Errors go to #errors.

## Daily post format

This is the only rule for what the daily post looks like.

What is at stake: The owner reads the post in seconds and acts. Anything they have to decode, or that is not theirs to act on, costs them time and hides the real asks.

1. **Shape:** one lead line, "Waiting on you (N):", then a numbered list. Nothing before it and nothing after it except the Approve cards the run staged.
2. **Each item stands alone,** readable with no memory of the thread, in plain words: what to do (a verb first), why it matters (what it unlocks or what is lost), the deadline as an absolute date, and one direct link to the exact page, form, doc or card. Name events and people in full the first time.
3. **Order by deadline,** soonest first. Items with no deadline go last.
4. **Only real, open items.** Re-verify each one at its source the same run (the live form or call page, the Gmail thread with SENT labels, the pending card, the doc) and drop anything already done, answered or moot. A thing an agent can do or look up is never an item: do it first.
5. **New events** never appear as "pursue or skip?". The agent decides (section "Event decision rule"). An event reaches the list only when its finished application is ready for their approval, or when a payment, booking or date needs them.
6. **Never in the post:** coverage notes, lists of what was searched or not searched, judge, backend, quota or staging status, re-verified-and-unchanged rows, footnotes, sources lists, skipped events, "Checked" or "Not checked" sections. Those go in the tracker and the daily log. Errors go to #errors.
7. **Quiet day:** when nothing waits on the owner, post nothing (shared rule no-update-few-words; a background job with nothing for them stays silent).
8. **One post per day.** If the scheduled run fails, it never re-posts later in an older shape; the next scheduled run posts the current list.

Example item: "1. **Approve your Regional Business Summit application (small business owners, Mar 17).** Every answer is filled in and attached. Your approval submits it. [Form](link)"

## Scope: the region the owner chose, every category
Set the region with the owner first. The text below uses the US and Canada as the example. Search every category where the owner's buyers gather: industry, vendor, general business and creator-led events.
1. Geography for the owner is the whole US and Canada. Distance is a tie-breaker and a cost note (virtual, same city, short flight, long flight), never a filter. Near-home travel stays the rule for remote teammates.
2. "Few events exist" is a claim to disprove with data. Each run works the full map, by category: industry and trade associations across all industries (national, state and provincial chapters), vendor and software user conferences whose customers are owners, horizontal SMB events (chambers, SBDC, SCORE, Small Business Expo cities, Inc., EO, Vistage, YPO, TAB, EOS, Scaling Up, family business, franchise, women and minority owner groups, CFIB and BDC in Canada), influencer and creator-led business events, AI-for-operators events, peer groups and masterminds, webinars, virtual summits and podcasts.
3. "Call closed" never ends a row. Record the route: open call, application, programme chair or education committee, chapter meetings, webinar series, invitation, member-only, sponsor-only.
4. The durable asset is the Google Sheet "<event opportunity tracker>" (https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit, verify each row against its live source before reporting it). Each daily run adds new events to it, never re-reports a row, and posts only new decisions. Sponsor-only or pay-to-speak rows are listed as facts, ranked last, never inquired about.
5. Rank: owner fit (companies of the size the owner sells to) first, then odds of getting the slot, then whether the route is open now, then cost and distance as a note.

## Cost rule: nearest speaker, cheap to reach
Guideline: keep travel costs low by finding speaking opportunities near each speaker's base, prioritizing regional hubs for remote teammates and North American events near where the owner will be at the time.
1. Match every opportunity to the nearest suitable speaker on the roster below. The owner stays the main speaker for owner audiences in North America; teammates speak near where they live.
2. Record travel burden per event in plain words: virtual, same city, short train or drive, short flight, long-haul. Never invent dollar figures.
3. For remote teammates: rank virtual, then same city, then short trip. For the owner: distance never drops an event anywhere in the US or Canada (see the scope section above); it is a tie-breaker only.
4. If the organiser's public page says it covers speaker travel or hotel, note it as a fact with the link.
5. The owner's location: read home base from USER.md and check their calendar for the next 6 months (read-only) to rank against where they will be that month (including planned trips or retreats). Anything else unknown: rank from home base.
6. Teammate matches are listed, never asked. Nobody on the roster has agreed to speak. No message to a teammate is staged unless the owner names the person.
7. Team home locations are internal. Never put them in any outbound text.

## Speaker roster (possible speakers, none asked; refresh monthly from Slack profile timezones and vault notes)
| Person | Role | Base (source) | Can speak on |
|---|---|---|---|
| The owner | <Role from USER.md> | <Home City> (USER.md) | <Verified areas of expertise> |
| <Optional team speaker> | <Verified role> | <Confirmed location and travel availability> | <Verified areas of expertise> |







## Regional shortlist (example format; re-verify at source)
- Example Engineering Conf, <Region A>, <Dates>, CFP closes <Date>: Engineering teammates, same city. https://sessionize.com/example-conf/
- Example AI Conf, <Region B>, CFP closes <Date>: short flight for nearby engineers. https://sessionize.com/example-ai-conf
- Example Industry Summit, <Region B>, <Dates>, deadline unconfirmed. https://sessionize.com/example-industry-summit
- Track open regional gaps per speaker (owner, CS, or support audiences near each teammate's base) for the next search run.

## Premise check (shared rule premise-check-before-suggesting)

Before any suggestion leaves this job, follow principle 16 of `x_System/Skills/thinking/proactive-skill-design/SKILL.md`: name the premises, check each at its source, give each suggestion a one-line premises-checked record (kept in the tracker, not the post), and run the batch through `python3 x_System/Scripts/premise_gate.py check <file>`. A failed gate means the run posts nothing for that suggestion.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `speaking-slots-daily` (`routine_type: goal_driven`).

- **Outcome:** Land high-fit speaking slots for the owner in front of companies of the size the owner sells to without wasting time on wrong-room events. **Owner role:** CEO (fallback: Marketing Lead). **Primary measure:** Qualified speaking submissions sent and accepted per quarter, with zero failed-premise pitches. **Review horizon:** 30 days. **Harm if stalled:** High-trust founder speaking opportunities miss CFP deadlines or waste time on mismatched audiences.
- **Move:** Research upcoming CFPs, check every premise (audience fit, tech stack truth, travel budget, prior declines) via premise_gate.py, stage ready submission cards, and surface only deadline-ordered actions waiting on the owner.
- **Experiment:** When testing talk abstracts or topic angles with uncertain CFP acceptance lift, log one bounded experiment in state/experiments.jsonl (never submit, pay, or accept without approval). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read state/active-agent-learning.jsonl and replies in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Fan out across industry conferences, podcasts, partner events, inbox invites, and web CFP boards across up to 3 rounds.
- **Output:** Post only a plain numbered list of deadline-ordered actions waiting on the owner with direct links in the owner's channel; post nothing when nothing waits on them.

## Before ranking

- Apply the owner's configured audience criteria before considering event reach. Check approved speaker availability before ranking travel opportunities.
