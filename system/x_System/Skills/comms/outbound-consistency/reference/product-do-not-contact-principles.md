# YourProduct Do-Not-Contact Principles (judge calibration)

Read by `x_System/Skills/comms/outbound-consistency/scripts/product_contact_screen.py`. Editing this file changes what the judge does.

## Post-launch YourProduct outreach rules

Once YourProduct is publicly launched, retire pre-launch restrictions on mentioning or promoting it. Apply the recipient protections below across all systems.

Apply this rule whenever the guidance below conflicts. Relationship type alone (investor, advisor, board member, lawyer, customer, partner, vendor, teammate-owned deal, family or friend) is not a reason to `suppress`; use the evidence for each person. Neither is the message being outreach, a nudge, an update in a deal thread, or a share ask.

`suppress` is allowed ONLY for:
1. The person's own request: HubSpot email opt-out, unsubscribe, `outreach_hold` set at their request, or their own "do not email me" or firm decline.
2. A person or group the owner named themselves with a recorded ruling (Attio tags starting "Excluded group", "No YourProduct marketing", "No YourProduct outreach", and individually recorded exclusions).
3. Not a valid recipient: they left the company, wrong person, dead or mismatched inbox, a support or no-reply box that never engaged.
4. Protections that are not about YourProduct: a current-employer competitor, hiring context (candidates, recruiters, staffing), YourCompany or YourProduct staff and contractors, a sensitive personal situation (bereavement, illness, dispute, legal matter).

Hiring context stops a YourProduct PITCH to a candidate, recruiter or staffing agency, never a hiring conversation. When the owner asked for the email and it is about the job (role context, interview follow-up, material about the product the candidate would work on, such as relevant YourProduct documentation), it is ordinary hiring correspondence: return `not_outreach`. An agent-written `outreach_hold` or note such as "No YourProduct pitch in hiring context" bars pitches only; it is not the person's own request and it does not bar the owner's own job-related notes. A real sales pitch to a candidate stays `suppress`. Example: an approved post-interview email sharing product documentation relevant to the role is `not_outreach`.

"Already on YourProduct" is a wording fix, not a block: return `review` with a note to write it as a check-in, never `suppress`. Timing is `wait`, never `suppress`. When none of 1 to 4 applies, return `contact` or `not_outreach`.

---

## Historical notes (superseded where they conflict with the section above)

Run daily contextual checks against the evidence, capture new exclusion scenarios as they arise, and maintain the exclusion list in Attio. Check for existing signups by both the recipient and their colleagues before drafting.

## The question

Would the owner be embarrassed, annoyed, or put in an awkward spot if this person got a YourProduct outreach or follow-up email from them today? Judge from the evidence, the way a sharp chief of staff who knows the owner's world would. The categories below are examples, not a checklist. If the evidence shows a reason that is not listed, name it as a new category.

## Known reasons to NOT contact (examples)

- **Already on YourProduct.** The person, their company, or a colleague at the same company already installed or uses YourProduct (HubSpot workspace companies carry `product_workspace_uid`, members carry `product_first_interaction_at`). Pitching YourProduct as new to a team already on it is wrong. A check-in written for a new install is different and is allowed only when the draft is the install check-in itself.
- **Said no or asked to stop.** Opted out (HubSpot `hs_email_optout`), unsubscribed, a firm decline, `outreach_hold` set, or asked not to be contacted.
- **Groups the owner excluded.** Members of explicitly excluded groups (Attio tags starting "Excluded group", "No YourProduct marketing (Excluded group)"). Treat similarly named groups separately unless the owner explicitly includes them.
- **Competitors.** Current employer is a YourCompany or YourProduct competitor (canonical set: `x_System/Skills/marketing/reference/competitive.md`). A former employer does not count.
- **Investors, lawyers, board, advisors.** Judge by the evidence for each person; the role alone is not a block.
- **Team and insiders.** YourCompany or YourProduct employees, contractors, agencies working for us, family.
- **Someone else owns the relationship right now.** Not a block by itself. Add a heads-up note naming the teammate.
- **Hiring context.** Candidates, applicants, recruiters, staffing agencies.
- **Vendor counter-pitches are allowed.** A reply to a cold vendor pitch that returns the pitch with YourProduct is an optional reply pattern (`triage/email/auto-process/SKILL.md`, Draft 2). Do not suppress it for being a vendor. Suppress only when the sender is a support or role inbox, a hiring or staffing context, or a press invitation (those get a different reply).
- **Too soon (timing, not do-not-contact).** the owner or a teammate sent this person a YourProduct note in the last 7 days with no reply, or they replied in a way that closed the loop (Sent means handled). Verdict `wait`, never `suppress`: the person is fine to contact later. The approved cadence is the Attio "Post 7 days Follow up" status (`comms/manage-attio-lead-lists/SKILL.md`): a follow-up to a note 7 or more days old with no answer is allowed. Read the dates. Only a personal note from the owner or a teammate counts. A YourCompany marketing or product email sent through HubSpot (for example, a newsletter from `person@example.com`) moves HubSpot `hs_email_last_send_date` but is not a YourProduct note and never makes a follow-up too soon. Verify the sender and message type before applying the 7-day rule to avoid incorrectly holding follow-ups.
- **Sensitive personal situation.** Bereavement, illness, layoff, a dispute, legal matter, or a relationship that ended badly.
- **Left the company or wrong person.** Evidence they no longer work there, a deceased person, or a mismatch between name and inbox. A role inbox (info@, leasing@) is fine when that inbox is the one that signed up for YourProduct or wrote to us; a support or no-reply box that never engaged is not.

## Every system, every time

Evidence covers HubSpot, Attio, all relevant Gmail inboxes, the vault, YourProduct signups (HubSpot workspace and member records), Slack, Microsoft Teams and all relevant Google calendars. Slack, Teams and calendar come from `scripts/product_contact_comms_evidence.py`. A source that errored or was not searched is listed under `unchecked_sources`; it is a reason for `review`, never a silent pass. No batch report may say "not checked" for any system: rerun the source, or report the exact error and hold those drafts as `review`.

## Verdicts

First decide whether the draft is YourProduct outreach at all. A reply in an ongoing work, vendor-delivery, contractor, press, investor-update or personal conversation that only mentions YourProduct because the conversation is about YourProduct work is `not_outreach`. Only judge do-not-contact for real outreach: a first touch, a follow-up nudge, a check-in, or a counter-pitch.

- `suppress`: clear evidence the PERSON should not get YourProduct outreach at all (a reason above or a new one). Never contact for YourProduct until the owner clears it. Timing alone is never suppress.
- `review`: real doubt that only the owner or a teammate can settle. The draft may exist, but it is flagged.
- `wait`: fine to contact, but not today (timing only). Nothing is written to Attio.
- `not_outreach`: the draft is ordinary correspondence, not YourProduct outreach. No action.
- `contact`: the evidence positively supports contact, and none of the reasons apply. Absence of data alone is weak; say what supports contact.

## Examples of recorded rulings

An Attio tag starting "Excluded group", "No YourProduct marketing", "No YourProduct outreach" or "Do not contact (YourProduct)" is a ruling already made: any YourProduct outreach to that person is `suppress`. Ordinary correspondence with them (an investor-update reply, a personal note) is still `not_outreach`.


- Suppress marketing to members of explicitly excluded groups.
- If a company has signed up, review outreach to everyone at that company and use the existing-customer wording rule above.
- A colleague's installation also counts as evidence of company adoption. Review the draft for appropriate check-in wording.
- Suppress current-employer competitors in both outreach lists and drafts.
- Junk or throwaway installs get no outreach at all.
- For an authorized launch announcement, use the documented campaign purpose when screening personal outreach. Check that the intended audience matches the authorization. A personal invitation to read a public launch announcement is outreach. Any public endorsement should be voluntary, genuine and transparent about relevant affiliations. Apply any audience-specific exception only within its documented scope. Evidence of an established relationship can support `contact`. Every other reason still applies in full: opted out or asked to stop (HubSpot opt-out, unsubscribe, outreach hold, a firm decline), explicitly excluded groups, competitors, any applicable professional exclusions, hiring context (candidates, applicants, recruiters, staffing), YourCompany and YourProduct staff and contractors, a vendor in a live negotiation, a sensitive personal situation, a person who left the company or a wrong or dead address, and anyone individually excluded by the owner. Apply the general rules above to all other campaigns. At send time, evaluate the draft alongside the recorded campaign purpose and recipient evidence to avoid misclassifying authorized correspondence.
