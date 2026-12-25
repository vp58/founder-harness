---
name: intro-email-writing
description: How to write an introduction email. The default is a note the reader can forward as it is, plus five other shapes for direct introductions, warm introductions, handoffs, asking for an introduction and adding someone to set a time. Read by the intro skill.
user-invocable: false
allowed-tools: Read
deps: [comms, comms/email]
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Writing an introduction

`x_System/Skills/comms/intro/SKILL.md` decides whether to introduce and to whom. This file is only about the words. The owner's own style in `x_System/Skills/comms/email/SKILL.md` comes first where the two differ.

## Rules for every shape

- The first line says why you are writing.
- One or two lines on each person: who they are now, and the one fact that matters to the other.
- One clear reason they should talk. If you cannot write it in a sentence, the introduction is not ready.
- Say who goes next. "I will leave it to you two" is fine. Naming one person is better.
- Under 120 words, not counting a forwardable note.
- Every fact is true and checked today. No praise you could not back up.
- No attachments, unless one of them asked.

## Default: a note they can forward

Use it when you ask someone to pass the owner on to a third person. They must be able to press Forward without writing anything.

Write two parts, with a line between them. The top part is private, for the person you are writing to. The part below is what they forward, so it must make sense to a stranger and hold nothing private.

> Hi Sam,
>
> Would you be open to introducing me to Alex at Example Ltd? I think we can help with the delays you told me about. There is a short note below that you can forward. No problem at all if it is not a good time.
>
> Thanks,
> [owner]
>
> ---
>
> Hi Alex,
>
> [Owner] runs [company], which [what it does, in ten words]. They helped [an example you may name] to [result, with a source].
>
> They would like to ask how you handle [the problem]. If it is of interest, just reply and I will connect you.

The part below the line is written so that Sam could have written it. It ends with one easy question.

## Five other shapes

**1. Direct.** Both already said yes.

> Hi Alex, hi Sam,
>
> Alex, meet Sam. Sam runs purchasing at Example Ltd and is choosing a new carrier this spring. Sam, meet Alex. Alex has run the Hamburg route for nine years.
>
> You both asked for this, so I will step back. Alex, would you like to suggest a next step?

**2. Warm.** Both agreed, and the owner knows one of them well. Add one true, specific line on how you know them: "We worked together for three years on the Rotterdam project."

**3. Handoff.** The owner is passing a conversation to a colleague. Say what was agreed so far, so nobody has to repeat it, and say plainly that the colleague takes it from here.

**4. Asking for an introduction.** To someone the owner knows, about someone they want to meet. Say why this person, why now, and give an easy way to say no. Then add the forwardable note.

**5. Adding someone to set a time.** "I am adding Robin, who looks after my calendar." Add only the people who are needed. Do not offer times that are not checked.

## Subject lines

Names and reason: "Intro: Alex Rivera and Sam Lee, spring freight contract". In an existing thread, keep the subject.

## Check before you show it

1. Would the person described be happy to read their own line?
2. Does each of them know why this is good for them?
3. Is there anything private above or below the line?
4. Is it clear who writes next?
