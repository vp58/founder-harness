---
name: always-on
description: Keeps every recurring automation running or healing, never stopped and quiet. Use when a recurring job, pulse, watcher, sender or agent went silent, is paused, not loaded, stuck or turned itself off; when building or changing any recurring job that can pause; when the owner says to turn an automation off or back on; or when repairing one the supervisor named in #errors.
---

# Always on

**Core rule.** An automation must never shut itself off and go silent for days without alerting the owner.

**The stake.** They rely on a recurring job to be working while they are not looking. A job that stops itself costs them every day until they notice, and they find out last. Stopping one risky action is right. Stopping the job is not.

## The model

1. **Three states, no fourth.** `working`, `degraded` (part of it is paused, the rest runs) and `healing` (it is fixing itself). The last two always carry why, and when it looks again. There is no stopped state.
2. **Pause the smallest thing.** One email that cannot be confirmed pauses that email, not the sender. One bad row is set aside, not the queue.
3. **Safety stays closed.** A check that cannot run still blocks the send, publish or payment. The job then retries the check on a schedule. Never resend something that may already have gone.
4. **Nothing to do is a finding.** A job that promises output and has none says so, and keeps saying so once a day.
5. **Someone else watches.** `always_on.py` checks every job on each Mac every 10 minutes. The Macs read each other's heartbeat from GitHub (no login between them). A GitHub check fails, and GitHub emails them, when either Mac goes silent.
6. **Only the owner turns an automation off.** Their words and the link go in the record. A one-time task may end as `finished`, with proof.

## Commands

`x_System/Assistant/scripts/always_on.py`:

- `status`: what is open, what is healing, what is off and why.
- `off LABEL --kind owner --words "their words" --link URL`: turns it off and records it. `--kind finished` needs the proof as words. `--kind replaced --by JOB` needs a job that is running.
- `on LABEL`: removes the record and starts it again.

Never unload, disable, rename or delete a job's schedule file any other way: the supervisor reports it as missing.

## Building or changing a recurring job

- No flag, counter or early exit that ends all future runs. Every retry limit ends in "set this item aside and go on", with a later second look.
- When part of it is paused, call `always_on.report(job, state, why, next_check, since)` on every run, including the runs that do nothing.
- A daily post still goes out on a day when nothing worked, and says why.
- If the job can write "nothing to do" on every run, add its quiet line and its real-run line to `x_System/Assistant/always-on/flags.json` under `logs`, with how many hours of quiet is normal. An old-style stop flag goes under `flags`. A job that publishes in public goes under `publishers`: its own thread, the public list of what it publishes and the longest normal gap. When nothing new appears in time, that thread hears it, not only #errors.
- Give it an entry in `end-assets.d/` as every job needs.
- Test it with failures: sign-in lost, result unconfirmed, five failures in a row, damaged state file, Discord down. The test passes only if a day never goes by in silence.

## Repair

For the agent the supervisor starts on one named job. One job, one run.

1. Read `always_on.py status`, the job's own log and error log, and its skill. Find the cause, not the symptom.
2. Check off.json first. If the owner turned it off, stop here.
3. Do only what can be undone: load the job, restart a stuck helper, set aside one bad row, move a reader to the sign-in route that works, fix a plain bug with its tests passing.
4. Never: send, post or publish by hand what the job would have sent; weaken a check or a gate; kill a run that may be sending; ask for a sign-in or open a Keychain prompt; spend; edit `always_on.py`, `off.json`, the send gates or `run-cron.sh`.
5. Prove it at the real result, not the exit code. If it is not fixed, leave the incident open and post in #errors: what is wrong, what you tried, the one step needed and from whom.
6. Log it in today's daily log as `[always-on]`.

## Files

- `x_System/Assistant/always-on/`: `off.json`, `flags.json` and one heartbeat file per Mac, all in git.
- `~/.local/state/harness/always-on/`: each Mac's own memory of incidents and restarts.
- `.github/workflows/always-on.yml`: the outside check.
- Tests: `x_System/Assistant/scripts/test_always_on.py`.

## What it does not cover

- All computers down at once, or GitHub down: only the GitHub email is left, or nothing until GitHub is back.
- A Mac that restarted and waits for their password. The jobs stay stopped until they sign in, by their own security rule. GitHub emails them.
- A job that runs, writes output and is wrong. That is the daily end-asset check and each job's own tests.
