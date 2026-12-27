---
name: work-checker
description: "Checks finished work of any kind (pages, research, status reports, setups, code) from every agent and job that reports in the owner's channel, by having a different agent open the real thing behind each claim. Runs by itself after the work is posted, on whichever configured model has capacity, so it never delays anything. Use when asked to check, retune, or switch between the cheap, balanced and thorough choices, or when a thread's agent is handed a finding from it."
user-invocable: true
argument-hint: "status | choose 1|2|3 | pick | run --now"
triggers: work checker, checker agent, check finished work, independent checker, verify agent work, is the checker working, cheap balanced thorough checker, switch the checker
allowed-tools: Read, Bash, Grep, Glob
deps: [thinking/proactive-skill-design, automations/always-on, utilities/api/discord-api]
version: 2.1
last_updated: 2026-12-24
exportable: true
---

# Work checker

Stake: the reader acts on a finished result without checking it. A false claim costs a wrong decision or another round. A false alarm sends an agent to redo good work.

## What it does

1. Reads the latest finished result in every Discord thread and channel, whoever posted it: chat workers, the ChatGPT side, scheduled jobs, either Mac. Discord is the one place they all report.
2. Puts the most important first: money, "sent" and "live", "all" and "none", and steps the reader is told to take. What does not fit this round waits for the next, for up to a day.
3. A judge from any available model picks the 3 to 6 claims that would hurt most. It has no tools. It names what it wants opened, and our code opens it, read only: pages, Discord and Slack threads, Google files, both mailboxes, vault files, commits.
4. A fault needs the exact claim, what was opened and what was seen. "Could not open it" is never a fault.
5. A second look decides alone, on another company's model when one is free. Only a fault both saw goes further.
6. The thread's own agent gets it, opens the source itself, and fixes or rejects it. It posts only when the reader was told something false they could act on. When a scheduled job or another assistant wrote it, the checker's own thread takes it. the owner's channel gets it only when no agent could start.
7. Every catch goes on one list, with how it ended. A catch nobody closed is asked about again after 3, 12 and 24 hours, and after a day it leads the evening line.

It reads only. It never blocks, sends, edits or approves anything, and no gate depends on it.

## Where to see it

Every catch: what was wrong, how serious, who fixed it, the proof, false alarms, and mistakes the owner caught first. The round and every verdict update it, with no deploy (`scripts/catches.py` writes one row in the store the site reads). Around 9 PM one line goes in the checker's thread, only when something was caught or is still open.

Treat the status page as link-accessible, so it carries general descriptions only: no names, amounts, or health, tax, legal and family matters. `safe()` replaces a sentence that says too much with a plain stand-in. The details stay in the linked thread.

When the owner corrects something the checker had already passed, record it: `scripts/work_check.py missed "one general sentence" --link <their message>`.

## The one setting

`scripts/work_check.py choose 1|2|3`. When the owner replies 1, 2 or 3 in the checker's thread, run it and confirm in one line.

| Choice | When | Who looks |
|---|---|---|
| 1 cheap | once a day, 6 PM | one judge, the 15 most important results |
| 2 balanced (default) | every hour, 7 AM to 11 PM | one judge, up to 12 an hour, the rest carries over |
| 3 thorough | within about 10 minutes of each result | two judges from different companies, up to 12 each time |

## Which model runs it

Always the model router (`router/route.py` through `scheduled_worker.managed_text`), with no credentials listed here. It falls back when a provider is at its limit, reserves separate capacity for interactive chats, and leaves a 10 percent headroom buffer. When nothing is free, the round waits and tries again in 10 minutes. Work is never marked checked without a verdict.

## It never switches itself off

A loop brake (a daily ceiling far above normal, per choice in `config.json`) makes it wait. When most recent findings were wrong, it keeps checking and writes findings down without starting anyone for up to 2 days. Both report "degraded" with the reason and the next look.

## If you were handed a finding

Open the source yourself first. Then run `scripts/work_check.py verdict <id> fixed|wrong "what you saw" --proof <link> --plain "one general sentence for the page"`. A true detail with no consequence is "wrong" too. Say "wrong" freely: it is how the checker is tuned.

## What it does not cover

- Results that never reach Discord: files a job leaves in the vault, work done in a terminal, drafts inside another app. Those keep their own checks.
- Approval cards, which run every send check before they are shown.
- Taste, tone, strategy, or whether the request was understood. Automated checks do not catch these reliably.

## Before changing it

Rerun it on past work, half with a real fault and half accepted, and compare with no checker. Judge each extra finding on its merits: apparent "false alarms" on accepted replies can be real mistakes that went unnoticed.

Files: `scripts/judge.py` (one check), `scripts/evidence.py` (what can be opened), `scripts/work_check.py` (the round), `scripts/catches.py` (the list, the page, asking again), `config.json`, `state/ledger.jsonl`, `scripts/test_work_check.py`.
