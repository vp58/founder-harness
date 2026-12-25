---
name: comms/email
description: How to write email for the owner and save it as a draft. Covers finding the thread, choosing the account and recipients, writing the reply, saving one unsent draft and handing it over. Sends only with a pack that can send, and only after a yes. Use for any email draft, reply, follow-up or forward.
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [comms]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Email

Read `x_System/Skills/comms/SKILL.md` first. Its rules on approval, research and safety all apply here.

## Which mailbox

| The owner uses | Work with it through |
|---|---|
| Gmail | The Gmail connector, or `x_System/Skills/utilities/api/gmail-api/SKILL.md` |
| Outlook or Microsoft 365 | The Microsoft 365 connector, or `x_System/Skills/utilities/api/microsoft-365/SKILL.md` |
| Something else | A connected mail tool that can read whole threads |
| Nothing yet | Write the draft in this chat, and point to `x_System/Skills/_setup_guides/` |

Answer from the account that got the email. For a new email, use the account that fits the matter. If the owner has several accounts and it is not clear which one, ask.

## Steps

### 1. Find the thread

Search every connected mailbox by address, by name and by subject. Try again with other words before you say that nothing exists. Read the thread to the end, with its attachments, and look at who joined or was removed.

### 2. Check that a reply is needed

- If the owner already answered, or the matter is settled, say so and stop.
- A thank-you or a notice often needs no answer.
- A search can return unsent drafts. Only a message in the sent folder was sent.
- Look at the calendar if a date is involved. A meeting may already have happened.

### 3. Choose who gets it

- Keep everyone who needs to stay in the conversation, unless the owner says otherwise.
- Look every address up in the thread, the contacts or the CRM. Never guess one.
- For a first email, check that the person still works there.
- Point out anyone outside the company when the content is internal.

### 4. Write it

- Use the owner's greeting, sign-off and signature from `x_System/Assistant/owner.yaml` and their voice guide if they have one. If there is none, match their own sent mail.
- Start with the answer or the reason for writing.
- Answer every question in the thread. Use a short list when there are several.
- Make one clear request, and say by when if there is a real date.
- Use a specific subject for a new email: the matter and the names. Never change the subject of a running thread.
- Write links as words that say where they go. Do not leave long bare addresses in a sentence.

### 5. Read it once more

Read the draft as the person who gets it. Then check:

| Check | Question |
|---|---|
| Facts | Does each name, date, number and claim have a source? |
| Questions | Is every question they asked answered? |
| Promises | Does it commit the owner to money, time or work they did not agree to? |
| Privacy | Could anything in it hurt if it were forwarded? |
| Repeats | Did they already get this news or request? |
| Files | Does every attachment open, and is it the right version? |

Fix what fails. Do not hand the owner a list of doubts that you could settle yourself.

### 6. Save one draft

Save it unsent, in the same thread. Keep one draft per thread. Update only a draft you saved yourself and the owner has not changed since. If the owner wrote or changed it, or you cannot tell, leave it as it is, show both versions and ask. Then read it back from the mailbox to check that the text, the recipients and the thread are right.

### 7. Show it

Show the account, recipients, subject and full text, with a link to the draft. Above it, write one or two lines on what you checked. Then ask: "Is this right as written? (yes / edit / no)". If a pack that can send is on, ask: "Send this exactly as shown? (yes / edit / no)".

Many owners prefer to press send themselves, also with such a pack. If so, record that in `x_System/Assistant/USER.md` and stop at the draft.

### 8. After the yes

**In the core, sending is off.** The draft from step 6 is the result. Check that it holds the exact text the owner approved, give them the link, and say that it was not sent and that they press send. Never look for another way to send it.

**If a pack that can send is on:** send exactly what was shown, once. If the tool gives no clear answer, look in the sent folder before you try again, so it does not go out twice. Then report the time and the link.

## Follow-ups

Stay in the same thread. Read it again first. Add a reason to answer now, such as a new fact or an easier choice. Do not send the same links again. After two without an answer, ask the owner if they want to go on.

## Special cases

| Case | Do this |
|---|---|
| A sales pitch | Usually nothing. Never ask for a price unless the owner wants to buy |
| A job application | Be kind and short. Point to the owner's jobs page if they have one |
| A request for a meeting | Say who asks, why, and what the calendar shows. The owner decides |
| An invoice | Show the amount, the date and the seller. Never pay, and never promise to |
| A lawyer | Give the goal and the facts. Let them choose the wording |
| Family and friends | The same care, and never mixed into work notes |
| Many people at once | Show the whole list and every version first. Respect opt-outs |

## When something fails

Say which step failed, with the exact message. Put the text in the task note so it is not lost. Never switch to another account or another tool to get around a block.
