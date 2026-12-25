---
name: proactive-skill-design
description: The principles and build guide for proactive skills, meaning any skill, job, daily or weekly beat, coach, nudge or watcher that runs on its own and brings the owner moves without being asked. Use before you create, rebuild, review or tune up a proactive skill or recurring job. Covers the stakes, sixteen principles, the six blocks every goal-driven routine carries, how to schedule one, and how to prove the first run worked.
argument-hint: "[the proactive skill or job to design or review]"
user-invocable: true
allowed-tools: Read, Grep, Glob, Bash
version: 2.0
exportable: true
deps: [thinking/principle-first, thinking/right-problem-first]
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Proactive Skill Design

A proactive skill spends the owner's attention without being asked. When it is good, work moves while they sleep. When it is bad, they stop reading it, and then they miss the one message that mattered. Design for that stake.

## The sixteen principles

1. **Stakes first.** Say what goes wrong for whom if this job does not exist. If nothing does, do not build it.
2. **Check what already happened.** Before suggesting a move, look for it in sent mail, the calendar, the task folders and the daily logs. A suggestion the owner already acted on costs trust.
3. **Look everywhere the answer could be.** Search by meaning across every source the owner has connected, not one keyword in one folder. Name any source you could not read.
4. **Do the work, then show it.** Bring the draft, the comparison or the prepared file. Never bring "you should think about".
5. **Take the shot.** When a choice is open, pick a sensible default, build on it, and let the owner correct it.
6. **At most three moves, best first.** One is better.
7. **One update per place per day.** Several jobs that report to the same place share one message.
8. **Quiet is a result.** Nothing useful means no message. A line in the run record is enough.
9. **Every message stands alone.** It says what this is about, what changed, what the owner does next, and links to the source. It makes sense read cold.
10. **Priority by stakes, owner by role.** Rank by what is lost if it waits, not by what is newest.
11. **Learn on every run.** Record what the owner used, ignored or corrected, and let the next run change because of it.
12. **One learning skill per job.** Two jobs with the same purpose become one.
13. **Fail loudly, and only once.** A source that could not be read is reported as unread, never as empty.
14. **Safety gates still apply.** A schedule is not permission. Sending, paying, publishing, deleting and booking wait for the owner's yes on the exact action.
15. **Prove the first run at the end asset.** Open the thing it was meant to produce and read it. An exit code is not proof.
16. **Check the premise before you suggest.** Name the facts the suggestion depends on and check each one at its source: do we have or do this today, what does the other side ask for in their own words, has the owner declined this before, and what would make them reject it on sight. Drop anything that rests on a fact you could not confirm. Give each suggestion one line of evidence.

## Two kinds of routine

- **Fixed output**: the same thing every time, such as a daily brief or a backup check. Write `routine_type: fixed_output` in the frontmatter.
- **Goal driven**: it is meant to move a number or an outcome. Write `routine_type: goal_driven` and include all six blocks below. Without them it repeats itself for months and nobody can say whether it helped.

### The six blocks of a goal-driven routine

1. **Outcome.** The result, for whom, by when, and how you will measure it.
2. **Move.** The one thing this run will do towards it.
3. **Experiment.** Eight fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, `result_and_next_decision`. Change one variable at a time.
4. **Learning.** Mark each past move `used`, `ignored`, `corrected`, `successful`, `failed` or `still_running`. Read these marks before choosing the next move.
5. **Discovery.** When the known moves run dry, search again in up to three rounds: new words, a wider time window, then neighbouring topics. Record what each round found.
6. **Output.** What the owner sees, where, and its largest allowed size.

Copy `reference/skill-template.md` to start.

## Build it

1. Search the skills folder and the schedules for a job that already does this. Extend it if you find one.
2. Write the skill from the template.
3. Run it once by hand on real data, with every outside action turned off. Read the result as the owner would.
4. Keep three to five real cases it must get right and three it must stay quiet on. Rerun them after every change.
5. Schedule it. Add a file to `x_System/Assistant/schedules/`, using an existing one as the pattern, then let the owner turn it on with `.harness/bin/harness schedules --enable <name>`. Nothing runs until they do.
6. Send messages to the owner only through `python3 x_System/Scripts/notify.py --message "..."`, so they arrive in the place the owner chose.
7. After the first scheduled run, open the end asset and check it. Then check again after a week whether the owner used anything it brought.

## Review an existing one

Ask in this order: Has the owner acted on it in the last month? Does it repeat something another job says? Does it bring work or only observations? Is every suggestion backed by a checked fact? Fix the first "no" before you look further. A job nobody has used for a month is paused, with one line telling the owner why.
