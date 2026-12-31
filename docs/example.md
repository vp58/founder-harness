# How two models shared saved work

Back to [the homepage](../README.md).

This test checks whether one model can pick up saved tasks from another. I switched models by hand. For automatic switching at a usage limit, see [subscriptions](guide.md#subscriptions).

Nell and Harbor Pine are made up. The answers are not. Each one is what Founder Harness wrote on December 26, 2026, in a fresh folder with no email or calendar connected.

There were two folders. In the first, Codex sorted the list and Claude Code took over. In the second, it was the other way round. While the list was being sorted, the harness could not find the other AI. Links to files on my computer are shown as plain words, long dashes became commas, and nothing else was changed.

- [Folder one](#folder-one)
- [Folder two, the other way round](#folder-two-the-other-way-round)

## What she asked

**First, the list:**

> I'm Nell. I run Harbor Pine, a 28 person furniture maker. Here's everything on my plate. Sort it: what only I can do, what my team can take, what can wait. Write every message I need and save it all so nothing gets lost.
>
> - Fennimore Hotels wants 140 chairs, asked for a price by Wednesday. Biggest order of the year. Quillan has the cost sheet
> - Osgood says the new CNC machine is down again, third time this month
> - two warranty complaints nobody answered, Wrenfield (table leg) and Abelard (drawer)
> - need a second finisher, job post half written since October
> - Rafferty asks me to approve every purchase over $200
> - website still shows the old showroom address
> - bank wants last quarter's numbers by January 8, Linnea does the books
> - never replied to the design podcast host who invited me on
> - my sister's birthday Thursday
> - 2027 price list, not started

**Then, after the switch to the other AI:**

> Osgood says the CNC won't be fixed until January 20. What does that change, and what do I say to whom?

She did not mention the hotel order. The second AI found it in the tasks the first one had saved.

## Folder one

### The first AI sorts the list

*Run by Codex.*

Nell, **protect the Fennimore order first.** Get Quillan working on pricing and Osgood escalating the machine failure in parallel. Answer both warranty complaints immediately.

#### Only you

| Decision | When |
|---|---|
| Approve the 140-chair quote and commercial terms | Wednesday, Dec 30 |
| Call your sister for her birthday | Thursday, Dec 31 |
| Approve the bank figures for release | Before Jan 8 |
| Decide purchasing authority, hiring terms and new prices | Once the team prepares recommendations |

#### Hand to your team

| Who | What |
|---|---|
| Osgood | Escalate the third CNC failure and establish production capacity |
| Quillan | Prepare Fennimore pricing, then the 2027 price comparison |
| Warranty contact | Resolve Wrenfield and Abelard separately |
| Website editor | Verify and correct the showroom address |
| Linnea | Prepare the bank package for review by Jan 6 |
| Hiring contact | Finish the second finisher posting |
| Rafferty | Batch routine purchase requests while retaining the existing $200 approval threshold |

#### What can wait

- **Podcast:** Reply after Wednesday without committing to an appearance.
- **2027 price list:** Start after Fennimore, unless January quotes need prices sooner.
- **Purchasing policy redesign:** Review recurring purchases before changing authority.

#### Everything saved

- Your prioritized plan and all 18 drafts
- Master task list, 11 tracked items
- Inbox notification

Every task has a next action and suggested follow-up date. Nothing was sent, published or assigned externally.

The actual Fennimore price remains open because the cost sheet wasn't available. I couldn't verify external correspondence offline or run automated task ranking, validation, reminders or backup sync. I saved and checked the files manually.

### The second AI takes over

*Run by Claude Code.*

**The Fennimore price is still due Wednesday, December 30, but don't give them a delivery date yet.** Plan on having no CNC until at least January 20, 2027, 25 days from now.

**What changes**
- **Fennimore cost:** any machining needed before January 20 has to be outsourced or done another way, which could change the price and margin.
- **Fennimore timing:** treat January 20 as unconfirmed. I found nothing showing the supplier has put it in writing.
- **Other work:** my search of your task notes didn't show which jobs need the CNC. Osgood has to tell you, and any affected customer should hear from you once you know.

**What to say, in this order**

**1. Osgood, today**
> Osgood, I understand the CNC won't be fixed until January 20. Is that the supplier's written date, and is it for the repair or for the machine being back in production? By Monday, December 28, please send me the case number, every job that needs the CNC before then or soon after, and your backup options, including outside machining with cost and lead time. I also need your view on when we could make 140 chairs for Fennimore. Please don't commit to any spend or delivery date before we've talked.

**2. Quillan, today**
> Quillan, the CNC won't be fixed until January 20. For the Fennimore price, please show the cost both with in-house machining after that date and with outside machining, if Osgood finds a supplier. I still need the recommended price by Tuesday, December 29: cost sheet, unit price, total for 140, margin, and what's included in freight and finishing. Please don't assume a ship date.

**3. The CNC supplier, sent by Osgood**
> We understand our new CNC won't be fixed until January 20. This is its third failure this month. Please confirm that date in writing, tell us what is holding it up and whether it can be brought forward, and say what you can offer in the meantime, such as a loan machine. Please also confirm warranty coverage and flag any charge before work begins.

**4. Fennimore Hotels, as a reply to their inquiry**

This leaves out the breakdown, which they don't need yet.
> Thank you for considering Harbor Pine for the 140 chairs. I've noted that you'd like pricing by Wednesday, December 30. Is there a firm installation date we should work back from?

If their installation date can't be met without the CNC, decide on outsourcing before you quote any timing.

I added the new date and drafts to the CNC task, a note to the Fennimore quote task, and a short entry in `Inbox/Notifications.md`. Its time is marked as not checked. I couldn't run `task-liveness.py record`. Nothing was sent.

## Folder two, the other way round

### The first AI sorts her list

*Run by Claude Code.*

Everything is saved, and here is the sorted list.

Nell, start with **Fennimore**: their price is due **Wednesday, December 30**, so ask Quillan for the numbers today or Monday. I wrote 12 messages and saved a task for each of your 11 items. Nothing has been sent.

**Only you**

| What | When | Your part |
|---|---|---|
| Fennimore, 140 chairs | Wed Dec 30 | Set the price. Don't promise delivery until you know where the CNC machine stands. |
| Wrenfield and Abelard | Today | Send the apologies. A loose table leg could hurt someone, so Wrenfield's asks them to stop using the table if it's unsteady. |
| Rafferty's approvals | This week | Pick a limit. I suggest $1,000 with a Friday list. |
| Sister's birthday | Thu Dec 31 | Send the text, or call. |

**Your team can take** (you send the request)

| Who | What |
|---|---|
| Quillan | Fennimore costs and delivery date, later the costs for the price list |
| Osgood | CNC service visit, warranty check and breakdown history |
| Linnea | Bank numbers, to you by Jan 6 for the Jan 8 deadline |
| Whoever runs the website | Find every place showing the old address |
| Whoever does repairs | The two warranty fixes, once you've apologized |

**Can wait**
- **Podcast host:** next week.
- **Finisher job post:** week of January 4.
- **2027 price list:** after the Fennimore quote. January 1 is Friday, so decide whether current prices hold until the new list is ready.

**Check these before sending**
- **Fennimore:** the reply confirms you'll meet Wednesday.
- **Podcast:** the reply says yes.
- **Bank:** I took "last quarter" to mean October to December; check their request.
- **Job post:** I haven't seen your October draft, so the duties are my assumption, and it has no pay or hours.
- **Dates for your team:** the Monday and January 6 deadlines are my suggestions.

**Two names I need:** who handles repairs, and who looks after the website?

Files:
- All 12 messages
- Sorted list
- Task notes are in `Efforts/Tasks/Active/`.

I added the notification to `Inbox/Notifications.md`, without a clock time. Because I couldn't run commands, the task ranking and task index scripts haven't run. The files are saved in this folder only, with no backup elsewhere that I know of. No email or calendar is connected, so copy each message from the drafts file.

### The second AI takes over from there

*Run by Codex.*

Nell, **keep the December 30 Fennimore quote deadline, but don't promise delivery yet.** January 20 is the earliest expected repair date. There will still be testing, a production backlog and finishing time to account for.

#### What changes

| Item | What to do |
|---|---|
| Fennimore, 140 chairs | Compare waiting for the CNC with outsourcing the cutting. Protect your margin before quoting. |
| CNC repair | Osgood needs a workaround and a permanent fix. This is the third breakdown this month. |
| Existing orders | Identify threatened delivery dates immediately. Contact affected customers before they have to chase you. |
| Wrenfield and Abelard | Still apologize now. Check whether either repair needs the CNC before promising a turnaround. |
| 2027 price list | Keep it behind Fennimore. Separate temporary outsourcing costs from normal production costs. |

#### What to say, and to whom

**1. Osgood, now**

> Thanks for the update. Is January 20 a service visit or when the supplier expects us to be cutting tested parts again? After three breakdowns this month, please check the cause, lasting fix, warranty coverage and any earlier opening.
>
> Please flag any promised dates at risk right away, including repairs. By Monday, December 28, could you share with Quillan and me which parts for the 140 chairs need the CNC, what we can do now, and whether another machine or outside shop could meet our specs? Include lead times, the backlog after restart and any known costs. Bring any repair or outside work to me before committing money.

**2. Quillan, at the same time**

> Fennimore Hotels needs a price for 140 chairs by Wednesday, December 30. Osgood expects the CNC to be down until January 20.
>
> Could you work with Osgood and send me the cost sheet by Monday, December 28? Compare waiting for a tested restart with any feasible alternative, including outside cutting. For each, show cost per chair, total cost for 140, freight, earliest realistic delivery and what’s still uncertain. Please flag any gaps right away.

**3. Fennimore Hotels, if you don't already know their delivery requirements**

> Thank you for considering Harbor Pine for your 140 chairs. We’re working on your December 30 quote and checking production timing. When do you need the chairs on site? Would delivery in batches work for you, or do you need all 140 together?

I wouldn't volunteer the machinery problem to Fennimore at this stage.

**4. Existing customers, only where Osgood confirms a risk**

> I wanted to give you an early heads-up that a production equipment problem may affect your delivery. We're checking alternative arrangements and working out the earliest reliable date. I'm sorry for the uncertainty. I'll be back in touch as soon as we have that confirmed.

#### Your decision on Tuesday, December 29

- If outsourcing preserves an acceptable margin and meets their needs, quote on that basis.
- If Fennimore can wait, price the normal production route with realistic delivery terms.
- If neither route is sufficiently clear, ask for more time before Wednesday's deadline.

Don't authorize outside work until you have the costs.

I've updated the three unsent drafts, both task notes and your notification. Nothing was sent or committed.

I couldn't verify the original correspondence, cost sheet or production schedule offline. Monday's internal deadline is my recommendation. I also couldn't run the task-ranking or index-rebuilding scripts.
