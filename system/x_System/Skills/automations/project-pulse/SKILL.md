---
name: project-pulse
description: "Task pulse: take ownership of one task and drive it to done on a cycle the owner names. Use whenever the owner says put a pulse on this, create a pulse, pulse this task, take over this task, own this, run with this, drive this to completion, work on this until it is done, be proactive on this, keep pushing this, stay on this, check in every 30 minutes, every hour or every day until it is done, or run this on a 30 minute cycle. One command starts it, one scheduler runs it on any model, each run learns from the last, tries new routes when blocked, contacts the person who can unblock it only with the owner's approval, escalates near the deadline, speaks only with news or a decision, and stops itself when the result is proven. Automatic pulses for new chats are off until the owner enables them for selected channels. Each enabled pulse runs until its goal is met. Also for: stop the pulse, pause it, change how often, what pulses are running."
user-invocable: true
argument-hint: "<task> [every 30m | hourly | daily 9:40 | weekly mon 10:00] [deadline]"
triggers: default pulse, pulse on every new chat, put a pulse on this, task pulse, create a daily pulse, pulse on this task, take over this task, take over the task and run it, own this task, drive this to completion, drive it to done, be proactive on this, proactive task, work on this until it is done, keep pushing until done, check in every 30 minutes until done, run it on a 30 minute cycle, every hour until it is done, start the pulse, stop the pulse, pause the pulse, what pulses are running, check the pulses, are the pulses working, heal the pulses, daily pulse check
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
deps: [thinking/proactive-skill-design, task-management, comms/outbound-consistency, utilities/research-routing, utilities/api/discord-api]
version: 2.4
last_updated: 2026-12-24
exportable: false
---

# Task pulse

Start a pulse immediately when the owner delegates a task on a recurring cycle. Learn from each run, try new routes, involve the people who can resolve blockers and escalate as deadlines approach.

## What is at stake

Delegated tasks need reliable follow-through. Stalled work, repetitive updates and inaccurate alerts can leave deadlines at risk. So a pulse is an owner. The measure is distance to done, never activity.

## Start one (same turn they say it)

1. **Which task.** Usually the thread you are in. Nothing in their message is a question back to them: pick sensible values, start, then say what you set.
2. **Task note.** Find or create its one note in `Efforts/Tasks/Active/` (rule one-file-per-task). Add a `## Pulse` section:
   - **Done when:** the result in the real world and the proof that shows it (the ticket email, the signed file, the live page).
   - **Path:** the steps from here to done, each with where to check it and who holds it.
   - **People:** who can unblock what, by role, looked up live.
   - **Limits:** anything special to this task. The gates below always apply.
   - **Standing answers:** what they have already settled ("don't ask me about seats again"). Add to it whenever they answer. Never ask one twice. It never covers money, signatures or sends.
3. **Deadline.** Use theirs. If they gave none, find the real one (an event, a price hold, a cutoff) and cite it. Never invent one.
4. **Start it:**
   ```
   python3 x_System/Skills/automations/project-pulse/scripts/pulse.py start \
     --task-note "Efforts/Tasks/Active/<note>.md" --thread <discord thread id> --every 30m \
     --done "<done line>" --quote "<the owner's exact words>" --source-link <message link> [--deadline "2026-12-27 15:17"] [--scope company]
   ```
   `--every` takes 30m, 2h, hourly, daily, "daily 9:40", "weekdays 9:00", "weekly mon 10:00". No frequency named: hourly if the deadline is within 3 days, otherwise daily. `--hours` is 7-23 Eastern unless they say round the clock (0-24). `--scope company` only for company work.
5. **Do the first pulse now, in this turn.** Never answer with only "the pulse is on".
6. Tell them in one line: what done means, how often, the hours, and how to stop it.

Change or end it: `pulse.py list`, `set <slug> --every 1h`, `pause`, `resume`, `stop <slug> --reason "their words"`. When they say it is done or to stop, stop it in that same turn.

Never write a schedule file for a pulse. One LaunchAgent, `com.harness.task-pulse`, looks every 5 minutes and starts whatever is due through `run-cron.sh`.

## The default pulse

Start a default pulse for each eligible new chat and continue until the goal is verified or the owner stops it.

**What is at stake.** They start a chat, gets one answer, and the matter stops there unless they remember it. The default pulse is the memory. It also touches every chat they open, so one needless message costs them many times a day.

- **Which chats:** every new one they start in #chat or #chatgpt. `pulse.py tick` finds them itself, so no listener has to do anything. A chat with a pulse they asked for by name keeps only that one.
- **When:** 1 hour, 2 hours, 5 hours, 1 day, 3 days and 7 days after they started it, then weekly until the goal is met. Runs due at night start at 7 AM. A live back and forth goes first.
- **Is it done?** Before each run, `chat_pulse.py` reads the chat and its Approve cards and names the goal, the proof and what is left. "Done" takes two votes, from two different companies' models when both are available, each quoting the words that show it. Then the pulse switches off and says nothing. A basic question that got its answer is done. A draft, options, a promise or a card they have not tapped is not. Unsure is open. Closing the thread also ends it.
- **It comes back** if they write in that chat again within 14 days, on a fresh ladder. Not if they said to stop.

**What one run does.** Everything in "Each pulse", with these differences:

1. There is no task note unless the chat made one. The chat is the record, so skip the note steps. Make a note only when real work will outlive the chat.
2. Settle the goal in one line from their words and save a better done line with `pulse.py set <slug> --done "..."`. Do not ask them what the goal is when their words show it.
3. Check at the source what happened since the last run: a reply, a send, a page, a file, their answer.
4. Then do the next step they would want and finish it. The best run ends with the work moved and nothing for them to read.
5. What only they know (a preference, a choice, a fact in their head) goes in **one** message with your default already chosen and worked on: "I went with X. Say if you want Y." Gather every open point into that one message.
6. The same ask goes out twice at most. After that, take the default if it can be undone, or work on a part that does not need them.
7. The goal is met: record `--status done` with the proof. Post only if they do not know the result yet.
8. Never invent a task. If all they asked for is there and only extras are left, it is done.

**Their words:** "stop the pulse" in a chat means `pulse.py stop <thread id> --reason "their words"`. "Check this every hour" means a pulse of its own (`start`), which replaces the default one.

**Look at it:** `pulse.py list --chats`, `pulse.py default` (`off` stops all of them), `chat_pulse.py judge <thread id>` shows what the judge says and changes nothing. After any change to the judge, replay `scripts/chat_goal_golden.json`: calling an open chat done is the costly mistake.

## Each pulse

1. **Load.** Run `pulse.py brief <slug>`. It gives the goal, the clock, everything said in the thread since the last run, what was tried, what was learned and what this run must do differently. Then read the task note. Their words since the last run outrank all of it.
2. **Is it already done, or changed?** Check the end asset first, fresh. Then check whether they did the last thing you asked. If the goal is met, go to step 7. If the world changed (price, date, person), fix the path before working on it.
3. **Pick the move that shortens the path most.** Then do it completely: research, build, fill, draft, book-ready link. Finish the step, never describe it. Use the matching vault skill for the step.
4. **Blocked?** Work out why it failed before trying again; the reason picks the next route. Follow the ladder the brief prints:
   - Moves 1 and 2 without progress: a route of a different kind (tool, source, account, host, person), never the same one again.
   - Never ask a teammate for permission. The owner handing over the task is the go-ahead, so go straight to the person who can give the result (customer, partner, organizer). A teammate gets a message only when they hold a fact, an access or an action nobody else has. Their Approve tap on each send, and the payment, booking, signing and live-page gates, still apply.
   - Never ask the owner for permission to stage a card. Staging needs no approval; their tap on the card is the approval. If the repeat-card check parks a card, look at what happened to the earlier one. When something real changed since they saw it (they later sent that person a different email, a reply came in, another route closed), restage with `--facts-changed "<what changed>"`. When nothing changed, leave it parked and say why; do not ask them to type "stage it". Distinguish a card withdrawn by a worker from a card declined by the owner. Apply the repeat-card rules before restaging.
   - Moves 3 and 4: the one person who can unblock it. Do everything up to their step, then stage the ask as an Approve card (`request_approval.py`). Keep another route moving.
   - Move 5 on: one decision for the owner, with the reason, what was tried and the fix already prepared.
   - Waiting on a person is not being stuck. Check for their answer, then move a part that does not need them. Chase after 3 business days, sooner only when the deadline is within a day.
   - A safety gate or a hook that refuses is a stop, not a blocker to route around. Report it.
5. **Prove it.** Read the result where it lands. Write what is now true in the task note: `## Current state`, the step marks with links, `verified_at`.
6. **Speak only if it earns the interruption.** Write the message to a uniquely named file and post with:
   `pulse.py post <slug> --kind ask|news --key <short-name> --file <file>`
   - `ask`: one thing only they can do. Line 1 is the action. One link that opens it ready to use. What it costs to wait, if that is real. Check that it is still open right before posting.
   - `news`: a fact that changes what they do or believes, with the content in it.
   - Neither: post nothing. Exit code 4 means the limits held it. That is a normal end, not something to work around.
   - Same `--key` for the same ask every time. A new key for an old ask is nagging.
   - To them every agent in the thread is one voice. Open with what changed since the last message there, whoever wrote it. `post` reads the thread and sends back an opening they already got from any agent when two readers agree; it allows up to two minutes for that. Check earlier messages from all agents to prevent duplicate requests and updates.
7. **Record, always the last step, even when nothing moved:**
   `pulse.py record <slug> --moved yes|no --outcome worked|failed|waiting --did "..." --next "..." [--route "..." --why "..."] [--waiting-on "..."] [--lesson "..."]`
   - A lesson changes what the next run does. "Checked again" is not a lesson. Add `--lesson-for-all` when it would help any task.
   - Done: post `--kind done` with one line and the proof link, then record with `--status done --evidence <link or file>`. That ends the pulse. Close the task note by its own rules and move it to `Completed/`. Look back once: what would have finished this in half the runs? Save that with `--lesson-for-all`. If the same kind of task will come again, improve the skill that owns it.
8. Commit the note and state with `[pulse-<slug>]` and push. Log one line in the daily log only when something moved.

## Near the deadline

The engine only ever makes the cycle faster than they asked, never slower.

| Time left | Slowest cycle | Same ask repeats after | What changes |
|---|---|---|---|
| Over 3 days | their | 20 hours, 2 asks a day | Find the best route, not the first |
| 3 days | 8 hours | 12 hours | Start the backup route now |
| 1 day | 2 hours | 4 hours | Both routes run. People are asked directly |
| 6 hours | 30 minutes, day and night | 1 hour | Smallest result that still counts. Say the time left in line 1 |
| Passed | their | 20 hours | Say so once with what can still be saved, and their choice |

Deadline escalation permits more than the usual two pushes a day only inside the last day.

## The daily check

Run an independent daily check and repair process for all pulses.

**What is at stake.** Independent checks catch stalled, repetitive or prematurely closed tasks before deadlines are missed. So something other than the pulse reads what it really did, every day.

- **When:** from 10:30 AM, after the morning runs, so a bad morning is repaired the same morning. It looks again at each repaired pulse two hours later. `pulse.py tick` starts it. It covers everything since the last check that finished.
- **What it reads:** each pulse's state and runs, then its thread and the two chat channels in the owner's channel. Never its own report of itself.
- **Fixed checks:** a run that failed, was killed, hangs or never started; a post that never arrived; talking over a chat agent; a new chat with no pulse; two pulses on one task; the task helper or the nudge asking about a pulsed task; gaps in the 5-minute look.
- **Judged checks:** repeats, stale or needless asks, wrong facts, closing too early, staying on after the goal, no progress, off goal. Models from two companies must both stand by a fault with an exact quote. When only one sees it, the other first tries to prove it wrong.
- **Repairs** change the pulse's own state only: run it now, reopen it, stop a hung run, retire an ask, or leave a note the next run must act on (it shows in the brief). They never send anything to anyone else, never touch a gate, and never bring back a pulse they stopped.
- **It learns:** a fault that comes back on a second day, or on three pulses in a week, starts one repair agent (`pulse-repair`) that fixes the cause here and adds a test.
- **Who hears:** nobody when all is well or repaired. #errors gets what could not be repaired. They get one message only when the same pulse still fails after three daily repairs.
- **If the check itself stops:** the task helper's watchdog, a separate job, runs `pulse_health.py alive` every 30 minutes. It restarts a stopped scheduler, and tells #errors when the day's check has not finished by 2:30 PM.

`pulse_health.py run --dry-run` shows faults and changes nothing. `pulse_health.py list` shows what was found and done. After any change to the judging words run `golden_judges.py`: a false alarm makes an agent redo good work.

## Always

- Nothing reaches another person without their Approve tap on the exact draft. No paying, booking, signing, accepting terms or offering their time. The pulse brings it to one tap from done.
- A source that cannot be read is "could not check", never done and never open.
- Any model can run a pulse: everything it needs is in the brief and the note. Put nothing in one model's memory. Claude goes first because it can stage cards; when its allowance is out, the run moves to another subscription.
- A chat worker answering them in the thread goes first; the pulse waits for it, up to 45 minutes. If one starts while a pulse is running, `post` holds the message: record the findings, and the next run posts what the worker left out.
- Each run is told when it will be cut off. Post and record 10 minutes before that.
- When the owner specifies a model, pass `--agent-cmd`, a read-only script that prints `codex`, `claude` or `wait: <why>`, and `--job-name`, a job already in `router/job-scopes.json` that gives that Codex model. Pinned runs never fall over to another model, and a wait is not a missed run. Codex builds; anything that posts, deploys or writes a shared sheet prints `claude`. Example: `feature_video_queue.py lane` with job `yourco-feature-video-build`.
- Fixed reads need no model. If the whole check is a few feeds or fields, pass `--check-cmd`: a read-only script that exits 10 when nothing changed since `PULSE_SINCE` (epoch seconds, start of the last real run), 0 when something did, 1 when a source could not be read. It skips the model only while the task waits on someone, the owner has said nothing new in the thread, and the last real run is under `--quiet-hours` old (4 by default, up to a few days for a slow task). Example: `scripts/share_paperwork_check.py`, every 30 minutes, with a full run at least every 20 hours.
- Three runs in a row without a record: the engine tells them in the thread that nobody is working on it.
- A run killed from outside (a restart, another job's cleanup) starts again within 5 minutes, up to three times in a row. `recover()` in `pulse.py` does it at every tick.

## Learned rules

Read `state/lessons.jsonl` through the brief. When a lesson holds on two different tasks, write it here and delete it there.

- Never retire a job from inside its own run: it can kill the run before the result is saved. The engine ends a pulse by changing its state.
- Anything they have to fit into their life (a table, a class, a flight, a viewing) comes with every workable time found, on several days, earliest first, with our pick marked. One slot makes them ask again. Show these options only to the owner. With the owner's approval, agents may ask others about general availability only. Leave scheduling to the owner or their designated assistant.
- Pinning one model can delay all runs while that model is out of allowance.
- Use one approved shared scheduler for recurring tasks. If a safety hook refuses a scheduling operation, stop and report it.

## Where the design comes from

- **Viktor's Jobs** ([jobs](https://viktor.com/jobs), [scheduled tasks](https://viktor.com/docs/scheduled-tasks)): one message with the outcome, deadline, done line and limits starts it; each run starts fresh from saved notes and a run log; a script can skip an empty run; it asks the one person who knows; standing answers are kept. Apply this skill's deadline and notification rules.
- **Goal-driven task management:** Define a clear endpoint, advance the work daily, recheck each card before showing it and present completed work.

## Related

- [[x_System/Skills/thinking/proactive-skill-design/SKILL]]: the principles under this skill.
- [[x_System/Skills/automations/launch-ticker/SKILL]], `automations/task-helper`: a launch and the whole task list. A task with its own pulse belongs to the pulse.
- Read-only facts for single pulses: configured status checks for published content, document completion, receipts and grouped reservations.
- How to move an existing job to a project pulse: `takeover-candidates.md`.
- **One owner per task:** `pulse.py owned` lists the tasks that have a pulse. The task helper and the daily nudge leave them alone, and both are refused in code (`send_nudge.py`, and `notify.py` for the task helper).
- **Texts they want sent on a later day:** save them in a pack file using a task-specific JSON file in `state/`. `scripts/stage_saved_notes.py` puts the cards up on the day, and `scripts/saved_notes_reminder.py <pack> --install` reminds them once that morning, with one nudge, even when the pulse fails.
- Tests: `scripts/test_saved_notes_reminder.py`, `scripts/test_pulse_golden.py`, `scripts/test_default_pulse.py`, `scripts/test_pulse_health.py`, and `scripts/golden_judges.py` (real models, about 10 minutes).

## Active-agent contract

Loads `thinking/proactive-skill-design` first. `routine_type: goal_driven`.

- **Outcome:** the named task reaches its done line, proven at the real end asset. **Owner role:** the pulse agent, for the owner (fallback: the person named in the task note). **Primary measure:** steps left to done after each run. **Review horizon:** the deadline, or 7 days. **Harm if stalled:** a task they believe is handled is not.
- **Move:** the one that shortens the path most, finished in the same run.
- **Experiment:** when two routes look equal, try one bounded test and record `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule` and `result_and_next_decision` in `state/experiments.jsonl`. Never for something a fixed check can answer.
- **Learning:** each run reads the failed routes, lessons and replies first. A correction from them applies at once; a pattern seen twice becomes a learned rule.
- **Discovery:** up to three rounds per blocker, each using names, terms and systems found in the round before.
- **Output:** one ask, one piece of news, or silence.
