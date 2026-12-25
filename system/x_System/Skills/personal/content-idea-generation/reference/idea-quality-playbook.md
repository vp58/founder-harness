# Idea quality playbook

How to tell a good content idea from a weak one before anyone writes a draft. Every skill that captures, scores or picks ideas for the owner uses it.

## The one question

> Why is this idea worth attention now, from this owner?

If the answer is weak, the idea waits. A short list of strong ideas beats a long queue.

## The owner's pillars

The pillars are the few arguments the owner wants to be known for. They live in one file, `x_System/Assistant/content/pillars.md`.

- Read that file before you score or pick anything. Use the names exactly as written there.
- If it holds no pillar yet, stop and ask the owner the questions at the top of the file, one at a time. Write down their answers in their words, and show them the result. Never pick pillars for them.
- An idea outside every pillar can still run, with `pillar_exception:true` and a reason. Several exceptions on the same theme are a hint that a pillar is missing. Tell the owner.

## From topic to idea

An idea is ready when it has a sharp sentence the draft can be built on. Answer four questions:

1. What exactly happened?
2. What do most people get wrong about it?
3. How does the owner see it?
4. What is the simplest sentence that says that?

Example, from an invented freight company:

- Weak: "Communication matters in logistics."
- Strong: "Nobody was angry that the truck was late. They were angry that they found out from their own customer."

If the strong sentence will not come, the idea stays in `revise`. More fields do not repair it.

## Where good ideas sit

Look for the overlap of four things: what the owner knows from doing it, what the reader needs now, what people are already talking about, and what the owner can say more exactly than others.

"Business", "leadership" and "productivity" are too wide. After ten posts a stranger should be able to say what this person talks about.

## Angle types

Give each idea one `angle_type`. It sharpens the point. It does not set the format.

| angle_type | Pattern |
|---|---|
| `contrarian` | Most people think X. I think Y, because of this. |
| `mistake` | The mistake teams make with X. |
| `framework` | How I think about X. |
| `before-after` | The old way and the new way. |
| `warning` | This breaks when you reach X. |
| `prediction` | Why X will look different in a few years. |
| `teardown` | Why this popular idea or tool fails. |
| `personal-scar` | I used to think X. Now I think Y. |
| `operational-detail` | What this looks like on an ordinary day. |
| `enemy` | The real problem is Y, not X. |

## Score

Score 1 to 5 on each:

| Dimension | Question |
|---|---|
| Pain | Does the reader already feel this problem? |
| Urgency | Does it touch something they care about now? |
| Authority | Has the owner lived it? |
| Novelty | Is the view different from what is already out there? |
| Depth | Could it carry several posts? |
| Commercial Fit | Does it reach the people the owner wants to reach? |

- 24 to 30: `quality_gate:pass`
- 20 to 23: `quality_gate:revise`, stays in the inbox
- below 20: `quality_gate:fail`, archived unless the owner says otherwise
- not sure: `idea_score:unscored | quality_gate:needs-review`, and it is not picked

The score is a judgement that helps compare ideas. It does not predict reach.

## Fields

```
| pillar:{a name from pillars.md}
| angle_type:{angle type}
| idea_score:{0-30}
| score_breakdown:Pain{n}/Urgency{n}/Authority{n}/Novelty{n}/Depth{n}/Fit{n}
| quality_gate:{pass|revise|fail|needs-review}
```

For ideas that will be drafted soon:

```
| story:{the event, customer moment or detail}
| misunderstanding:{what most people get wrong}
| sharp_sentence:{the owner's view in one sentence}
```

## Portfolio Balance And Source Mix

A list read from the newest note down is full of whatever was written up last, often things that went wrong. Good conversations are written up less. Correct for that when you pick.

Take candidates from each of these before ranking, and say how many came from each. If one is empty, say so.

1. Customer and prospect conversations
2. What is moving in the market
3. What is being built and works
4. Decisions and positions taken
5. What the owner believes that others underrate
6. Things that went wrong

Starting limits for the list you present, which the owner can change:

| Part of the list | Limit |
|---|---|
| Things that went wrong in the owner's own systems | 20 percent |
| One pillar | 40 percent |
| One source | 35 percent |

If a limit bites, look further in the sources you used least. Do not pad. A failure earns its place when the reader can use what was learned and the fix is done.

## Weekly mix

| Slot | Question |
|---|---|
| A clear view | What does the owner believe that others play down? |
| The reader's pain | What problem do they already feel? |
| Teaching | What would help them think better about it? |
| Proof | What has the owner seen themselves? |
| The market | What is changing? |

## Ideas from the news

Start from one real story, not from a trend. Record what happened, who was involved, the date, the link, and why it is surprising or open to argument. Then write the bridge:

```
This story is not interesting because [the news].
It is interesting because [what it shows].
```

- Weak: "Supply chains are getting more complex."
- Strong: "A port closed for two days and one carrier told its customers within the hour. The owner's point: being first with bad news is a service people pay for."

Call something trending only when you can show the numbers and the day you read them. Otherwise call it `related/current`.

## Reject or hold an idea when

- it is a topic with no point
- it has no story, number or detail behind it
- anyone in the field could have written it
- it only repeats what its source already says
- it needs facts that must stay private, or would identify a customer or colleague who has not agreed
- it claims something the owner has not done or does not believe

## Each month

Read what was published and what came back. Which pillars and angles brought replies from the right people? Which felt flat? Say how many posts each answer rests on, because a few posts prove little. Suggest changes to `pillars.md`. The owner decides.

When a post is live, add what is known to its line:

```
| performance:views{n}/comments{n}/saves{n}/inbound{n}
| resonance:{what readers said}
| next_derivative:{a follow-up}
```
