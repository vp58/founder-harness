---
name: product-bd-pulse
description: YourProduct business development bot. Runs the weekday YourProduct BD pulse. Finds and ranks people (not just companies) who will partner with YourProduct: brand ambassadors and promoters, integrations, tool partnerships, events and nonprofits; keeps the Attio list "YourProduct BD Targets" current; nudges the owner to reach out on Instagram, X, LinkedIn and email; builds referral paths and the "who can you intro me to" list. Use for "YourProduct BD", "business development for YourProduct", "brand ambassadors for YourProduct", "who should I meet for YourProduct", "who can you intro me to", "YourProduct partnerships". Pure financial investors are excluded from BD unless they actively partner.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, WebFetch, WebSearch
argument-hint: "daily | research <category> | intro-list"
deps: [utilities/attio, comms/person-research, comms/company-research, comms/outbound-consistency, comms/manage-attio-lead-lists, marketing/gtm-ledger, thinking/principle-first, thinking/right-problem-first]
version: 1.1
last_updated: 2026-12-04
---

# YourProduct BD Pulse

Continuously identify and manage BD targets in the configured CRM, remind the owner to reach out through their preferred channels, build referral networks, and keep a ready "who can you intro me to?" list for ongoing business development.

Single source of truth: `Efforts/Tasks/Active/Run YourProduct Business Development.md`. Every run reads it first and updates its `## Current state`, `last_touched` and `verified_at`.

Attio list: **YourProduct BD Targets** (people), list id `00000000-0000-4000-8000-384067385505`, slug `product_bd_targets`. Person tag `YourProduct BD`. Fields: Category (multi: Strategic advisor (a partner who promotes or advises), Brand spokesperson, Integration, Tool partnership, Event, Nonprofit, Connector), Stage (Researched, Intro path found, Intro requested, Nudged the owner, Contacted, In conversation, Deal in progress, Won, Parked, Not a fit), Stakes score (1 to 10), What they get, What YourProduct gets, Fit reason, Best channel, Intro path, Next nudge, Last verified, Sources.

## Focus BD on partnerships

The principle: a BD target is someone who will DO something with YourProduct: endorse it, promote it, co-market it, integrate with it, give it a stage, run a pilot, or make intros. Ask "if this closes, what active partnership work does this person do for YourProduct?" If the honest answer is none, they are not a BD target.

- **Someone whose only help is one introduction** is not a target. Name them as the way in on the target's entry.
- **Someone who will not do any of this** stays off the list, however well known they are. The owner decides doubtful cases.

## High-priority strategic platform partnerships

The principle: a major strategic platform whose product sits adjacent to ours is worth a live conversation, not an email exchange. High-value strategic relationships build best in live conversation.

- **Ask for a call.** Ask for a call with the owner. Let the other side suggest times. Never propose a slot or book the call. Route booking links without suggested dates to the owner or their designated scheduling assistant. Use the owner's preferred meeting platform.



- Avoid repeated follow-ups after the owner's own email is out. When the owner's last message to a partner is unanswered, the pulse stages no follow-up, nudge or "bumping this" draft, and never proposes one. Their reply reopens the thread; the call ask rides on that reply. Only the owner asking for a follow-up, or a real deadline on their side, overrides this.

## Already integrated means partnerships first

The principle: when YourProduct already connects to a company's product, we are their integration partner, not a stranger pitching the boss. What is at stake is the first impression with the one team whose job is to say yes to partners (listings, sign-in allowlists, co-marketing). Going over their head to the CEO first skips that team and is hard to undo.

- **Check first, every run.** Before scoring or picking a person at any company, run `python3 x_System/Skills/comms/product-bd-pulse/scripts/product_integrations.py --check "<company>"`. It reads YourProduct's built-in connector list live from the configured product repository and branch, never a hand-kept note. Exit 0 means YourProduct integrates. Exit 2 means the code could not be read: say so, do not guess.
- **First move is the partnerships person.** For an integrated company, the target is whoever runs partnerships, integrations or the partner program (Head of Partnerships, partner or alliances lead, integrations lead), current role confirmed from two dated sources. A free partner or integration application counts as the partnerships door. The CEO, founder or president is a later move, or a cc only when the owner says so.
- **Read our own history first.** Before calling a path "cold", read prior partner campaign notes, partner research docs, and company notes in the configured CRM. Look for named contacts, prior meetings with anyone on your team and shared customers.
- **The ask is integration-side and free:** a listing on their integrations page, adding YourProduct to their sign-in allowlist, a joint piece of content. Never pricing, a paid tier or anything commercial (purchase intent gate).
- **Example:** For an integrated SaaS partner, start with their Head of Partnerships (especially if a teammate already met them at an industry event) rather than cold-pitching their CEO. Likewise, if an integrated partner runs a technology partner program, enter through that program instead of targeting the CEO. And for a major platform where YourProduct runs natively, start with its partner and app-store team rather than an executive.

## When the owner says no to a target

Set the entry to Not a fit and leave it there. Before adding anyone, check for an existing Not a fit entry. Only the owner reopens one.

## Categories

1. Strategic advisors: high-profile operators or ambassadors who pair an advisory relationship with active promotion or product partnership.
2. Brand spokespeople: recognizable figures who represent the product publicly. High-effort promotion typically requires meaningful long-term alignment, not just a one-off arrangement.
3. Integrations: apps YourProduct connects to, and app marketplaces.
4. Tool partnerships: co-marketing with other tools and adjacent ecosystem products.
5. Events: stages, summits and conferences where YourProduct gets in front of investors, partners and buyers.
6. Cause partners and nonprofits: mission-aligned organizations and foundations for cause partnerships and pilots.
7. Connectors: people in the owner's network who can intro to the targets above.

## The stakes system (how targets are ranked)

From `thinking/principle-first`: find the verb, name the stakes. For a BD target, ask what actually happens if this deal closes, to whom, and whether it can be undone. Score 1 to 10 on:

- **What they get (their stake):** equity, a brand fit, their mission, a story they want told. A target with nothing at stake does not move. High-profile partners need real upside to promote actively.
- **What YourProduct gets:** capital, distribution, reach, credibility, a pilot, a stage. Rank by the most valuable outcome (`thinking/right-problem-first`), not the most famous name.
- **Reachability:** a warm path in the owner's network beats a cold famous name. Score the person, then the path.

Write both "what they get" and "what YourProduct gets" on every list entry. Score 8+ means nudge this week.

## Daily beat (cron mode, weekdays)

1. **Read state.** `git pull` via safe-pull, the task file, the Attio list (`POST /v2/lists/00000000-0000-4000-8000-384067385505/entries/query`) and the tail of this thread's conversation file.
2. **Advance existing targets from evidence.** For every entry not Parked, Won or Not a fit: search every connected mailbox, Slack, Teams (non-core, 20 second cap), Attio notes and the vault for replies or intros since the last run. Move the Stage only on evidence, with a dated Attio note quoting it and the link. Sent means handled: never re-nudge a thread the owner already sent.
3. **Find 3 to 5 new people.** For every company, first run `scripts/product_integrations.py --check "<company>"`; if YourProduct integrates, the person is its partnerships lead (see "Already integrated means partnerships first"). Rotate categories so each gets coverage every week. Fan out per `intelligent-fan-out-system-design`: many search phrasings, news from the last 90 days, at least three rounds where each round's results seed the next (a fund's portfolio leads to its partners, a celebrity's company leads to its business team). Always name a person, not only a company. Verify the current role from a dated source this run.
4. **Screen every new person.** First the BD test: how will this person actively partner with YourProduct? Exclude passive financial contacts from this list. Run `outbound-consistency/scripts/prior_context_check.py --propose --person "<name>"` (all registry sources) and, when an email is known, `product_contact_screen.py`. Record any existing tie (investor, customer, friend, co-investor) in the fit reason. Drop anyone on "YourProduct Do Not Contact" or tagged `No YourProduct marketing`.
5. **Write to Attio.** Complete person record per the Attio P0 completeness rule (socials as full URLs, unknown stays blank, never guess an email), tag `YourProduct BD`, list entry with every field, and a dated note with sources. Investors and celebrities go in Attio only, never HubSpot.
6. **Pick today's moves (at most 3).** Highest stakes score with a usable channel and nothing already sent. For each move prepare the work, not a suggestion:
   - **Email:** run `employment_check.py record` and `relationship_check.py record`, then stage with `request_approval.py --no-wait --send-operation gmail_send` so it arrives as a card with an Approve button plus a Gmail draft.
   - **Instagram, X, LinkedIn DM:** the owner sends these by hand. Write the DM copy into a dated Attio note on the person and give them the profile deep link plus the Attio record link. Never paste the DM body into Discord (the draft post gate refuses it). Agents never drive LinkedIn, Instagram or any Meta surface in a browser and never send DMs.
   - **Warm intro ask:** find the connector in Attio (strongest connection, shared company, shared event) and stage the intro-request email to the connector as a card. Follow `comms/intro` rules.
7. **Refresh the intro list.** Update the `## Who can you intro me to` section of the task file: the top 10 open BD targets by stakes score (active partners only), one line each (name, role, why). This is the list the owner reads out when someone offers an intro.
8. **Ledger and log.** One GTM ledger row per new target batch and per staged outreach (`marketing/gtm-ledger/scripts/log_activity.py --category "Business development" --product YourProduct`). Log to today's daily log with tag `[product-bd-pulse]`. Commit and push.
9. **Post to the owner's channel**. Lead with the one or two moves that matter, each with the deep link and what is already prepared. Then new targets in one line each. Short lines, plain English. If nothing new for the owner, post nothing at all: no "No update." line. Silent days stay silent; the daily log records the run.

## Hard limits

- Never send anything. Emails go only as Approve cards plus Gmail drafts. DMs are the owner's by hand.
- Introduce YourProduct fresh with a clear one-line value proposition. Do not assume familiarity or jump straight to new features unless the person already uses YourProduct. Fresh means the reader has never heard of YourProduct: before writing any intro, check available team messages, vault notes and CRM records for anyone who already met or pitched this person. If one did, name that conversation lightly, skip the intro and lead with what is new. Copy the person who owns the relationship, if any, only with the owner's approval.
- Never commit the owner's time or book calls. Route call requests and booking links to the owner or their designated scheduling assistant without suggesting dates.
- No pricing, no financials (ARR, revenue, burn, valuation, customer counts) in any outreach. No offer of equity terms, valuation or deal terms in any draft: that is the owner's decision. A draft can say the owner would love to explore working together; it never proposes commercial terms.
- No spending, no paid sponsorships, no purchase intent. Event outreach asks for speaking or partnership, never "how much is a booth".
- No disclosure of non-public YourProduct or YourCompany facts. Follow all approved brand messaging and compliance copy rules.
- Never invent a contact detail. Unverified stays blank.

## Premise check (shared rule premise-check-before-suggesting)

Before any suggestion leaves this job, follow principle 16 of `x_System/Skills/thinking/proactive-skill-design/SKILL.md`: name the premises, check each at its source, give each suggestion a one-line premises-checked record, and run the batch through `python3 x_System/Scripts/premise_gate.py check <file>`. A failed gate means the run posts nothing for that suggestion.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `product-bd-pulse` (`routine_type: goal_driven`).

- **Outcome:** Convert verified partner targets into active YourProduct distribution, ambassador, launch, integration, stage, or pilot commitments. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Verified partner replies, warm intros booked, and active pilots per 14 days. **Review horizon:** 14 days. **Harm if stalled:** partners who would have helped hear nothing and move on.
- **Move:** Advance existing Attio YourProduct BD Targets entries from fresh evidence, screen and record 3 to 5 qualified new partner targets, refresh the intro map, and stage at most 3 ready moves (email drafts via `request_approval.py`, DM notes in Attio). Never stop at a status report.
- **Experiment:** When the highest-converting partner angle or outreach hook is uncertain, log one bounded experiment in `state/experiments.jsonl` specifying `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never send outbound messages, spend money, or drive LinkedIn or Meta surfaces without existing approval.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl` and every reply in the owner's channel since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update ranking or outreach patterns after two repeated results.
- **Discovery:** Search across current CRM, inbox, chat, social, and public partner sources by what they contain (not a fixed tool list), expanding up to 3 rounds from people, companies, and integrations discovered, and log newly productive sources.
- **Output:** Carry the prepared moves and direct links in the owner's channel. When nothing is new or actionable for the owner, post nothing. Keep all existing approval, safety, and no-send gates unchanged.
