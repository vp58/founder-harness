---
name: approval-asks
description: How to ask the owner for a yes, so they can decide in one read without looking anything up. Use before you ask them to approve a message, a change, a deletion, a purchase or a list of things.
user-invocable: false
allowed-tools: Read, Bash
version: 2.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Asking for approval

The owner's yes is the only thing between an agent and something that cannot be taken back. A yes to something they did not understand is not a yes.

## The shape

Start with the question. Then:

1. **What**: each item by its plain name, with a link. Never only a number or a file name.
2. **Now**: how it is today.
3. **After**: exactly how it will be.
4. **Why**: the reason, in one line.
5. **Against**: the main risk, or the other choice.
6. **If no**: what happens then.

End with one plain question: "Shall I do exactly this?" Put nothing else after it. Other questions go in another message.

For a message to someone else, show the exact text, the sender, the recipients and the subject. `x_System/Skills/comms/SKILL.md` has the steps.

## Example

> May I change the opening hours on the contact page?
>
> **What:** Contact page (link)
> **Now:** Monday to Friday, 9:00 to 17:00
> **After:** Monday to Friday, 8:00 to 18:00
> **Why:** you told Alex on Tuesday that the new hours start on Monday
> **Against:** the phone is not staffed after 17:00 yet
> **If no:** the page stays as it is
>
> Shall I do exactly this?

## What counts as a yes

- A clear yes, after they saw this exact version, in the same conversation.
- It covers these items only, once.
- Not a yes: silence, "looks good" about an earlier version, a yes to a plan, or another agent saying it is fine.
- If you change anything, show it again.

## When a pack asks for a code

In the core, a plain yes is enough. A pack that sends messages or changes live pages may ask for a two-digit code instead, so that a "yes" meant for something else cannot count. Then the code belongs to one exact list, works once, and goes right under that list. Follow the pack's own instructions.
