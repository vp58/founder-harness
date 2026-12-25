---
name: comms/linkedin
description: LinkedIn DM channel policy for draft presentation, approval gating, URL formatting, and EA delegation for sending.
user-invocable: false
allowed-tools: Read
version: 1.3
last_updated: 2026-09-22
exportable: true
---

# LinkedIn Channel Rules

Use this skill for LinkedIn DMs drafted or sent on the owner's behalf.

## Gratitude and Respect

If the person has given us anything, the message opens by acknowledging it, before any link, any ask, and any product talk. This is the DEFAULT for every reply.

"Given us anything" covers: did us a favour, did work for us, replied at all, offered time, a call, an intro, a listing or access to their people, agreed to look at something we asked them to look at, gave feedback, or told us a straight no.

The acknowledgement must be SPECIFIC to what they did, in their peer voice, never a template phrase repeated across a batch. A reply that hands over the deliverable before recognising the person FAILS. Canonical rule and examples: `x_System/Skills/comms/email/SKILL.md`, "Gratitude and Respect".

For Sales Navigator prospecting, personalized InMail batches, or campaigns that must reconcile Attio and HubSpot, also load and follow `x_System/Skills/comms/linkedin-inmail-campaign/SKILL.md`.

Load with:
- `x_System/Skills/comms/SKILL.md` (shared policy)
- `x_System/Skills/comms/outbound-consistency/SKILL.md` (mandatory contradiction gate)

## Casual, No Sign-off

Rule: keep LinkedIn messages casual and omit any sign-off line.

Use the owner's LinkedIn voice. For a casual message, try "Hey" plus first name, one or two short lines and the link. A sign-off is optional because LinkedIn already shows the sender's name. Casual is not sloppy: keep it true and inside the product copy rules. Apply the same guidance to campaign briefs and templates for anyone sending by hand.

## Recipient First, Intro Second

the first sentence is about them (their article, list, role, talk, company, or what they said or gave) and the real connection to us; who the owner is comes second, in a few words. Never open with "I'm the owner", "I'm one of the founders", "I am the founder", "My name is", "I run", "We built" or "YourCompany is". Enforced by email_qa_gate.py and create_html_draft.py. Applies to LinkedIn connection notes and DMs too.

## Never Draft Purchase Intent (P0 hard rule)

Never draft, propose, or dispatch anything that expresses intent to purchase, requests pricing or a quote, asks for a proposal, SOW or contract, selects or shortlists a package, tier or plan, asks about scope of work, deliverables or what a first month or phase would cover, asks a vendor to break out or re-cut a number, or otherwise advances a commercial engagement. The only authorisation is the owner explicitly and specifically instructing that message, for that vendor.

Interest they showed on a call, in a meeting, or in a transcript is NOT authorisation. Neither is a vendor following up, an existing thread, a prior meeting they took, or an agent's inference.

Default when a vendor shares pricing, packages, a proposal or an SOW: no reply, or a neutral acknowledgement that commits to nothing and asks for nothing. Do not name a preferred package, ask what is included, or request a breakdown. Surface it to the owner and ask what they want. When in doubt, ask them first.

This binds DRAFTS as much as live dispatches, and it holds on every channel. It sits alongside the zero-spend payment gate: that rule stops us paying, this one stops us moving them toward paying. Detail: `Atlas/Reference/Purchase Intent Gate.md`.

## Scope of this skill

This skill governs LinkedIn DIRECT MESSAGES only. Publishing a post to the LinkedIn feed is a different action with a different answer: it is available through the Blotato relay, documented in `x_System/Skills/utilities/api/blotato-api/SKILL.md`, composed per `x_System/Skills/marketing/create/linkedin/SKILL.md`. Nothing in this skill says LinkedIn publishing is impossible, and nothing here may be cited to claim it.

## No Browser Automation on LinkedIn, Ever (P0 hard rule)

**No agent drives LinkedIn through a browser. Not via Codex browser control, not via Playwright, not via browser-use, not via CDP against a real Chrome profile, not via any headless or headful driver, not via any future tool.** This covers logging in, reading a profile, resolving a profile URL, checking connection state, issuing a connection request, and composing or reading a DM.

**Why:** LinkedIn's terms do not allow automated use of a personal account, and it can restrict an account that does it. The owner would lose the account and every contact in it.

**What this means in practice:**

- A message in the owner's name goes out only by the owner's own hand. An agent prepares the text and the list, and stops there. A person who helps the owner may paste approved text only if the owner has decided so and said who.
- LinkedIn exposes no direct API to this system for messaging, so on the DM channel, preparing copy is the entire scope of agent work. Publishing to the LinkedIn feed is a DIFFERENT action and it IS available, through the sanctioned Blotato relay: `x_System/Skills/utilities/api/blotato-api/SKILL.md`. Blotato is a server-side relay that never touches linkedin.com from a browser. That path publishes to the feed; it cannot deliver a direct message and it cannot produce a real tag or mention.
- A LinkedIn-only contact with no email address is **not reachable by any automated channel.** Say so plainly. Never leave such a contact queued in a status that implies a path exists, and never report a LinkedIn follow-up as pending or due as though the system could execute it.
- Connection state, reply state, and whether someone answered on LinkedIn cannot be checked by an agent. Ask the owner. Fail closed: report LinkedIn reply status as unverified rather than inferring it.

## Draft Presentation Contract

When showing a LinkedIn DM draft for review:

1. State context: `New message - LinkedIn DM` or `Reply - LinkedIn DM thread with [Name]`
2. Show headers: From (`the owner, LinkedIn`) and To (full name + company/title)
3. Show body in a code block
4. Never send without explicit confirmation

## Formatting Rules

1. Use raw URLs only (no markdown hyperlinks)
2. No email signature block
3. No sign-off line. LinkedIn already shows who wrote it

## Gate Rule

Before drafting or delegating LinkedIn messages, run `x_System/Skills/comms/outbound-consistency/SKILL.md`.
If contradiction status is FAIL, stop and request explicit override.

## How a message goes out

The owner opens LinkedIn and sends it by hand. Give them, for each person: the name, a link to the profile, and the exact text ready to paste.

If the owner has decided that a helper may paste approved text for them, give the helper the same three things, only after the owner approved that exact text. An agent never does it.

[[Work]]
