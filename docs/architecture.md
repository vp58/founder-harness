# How it is built

Written instructions wear off. A long conversation, a confusing tool result or a hostile email can make a model forget a rule it was given. So the few things that must not go wrong are also checked in code.

There are two parts, and they are separate:

| Part | Where | What it does |
|---|---|---|
| **Your folder** | Made by `founder-harness init` from `system/` | Rules, skills, schedules and the safety hooks. This is what works for you every day |
| **The small library** | `founder_harness/` | Installs and updates your folder, links your computers, and holds a few small checks you can read, test and use in your own code |

The checks in sections 2 to 5 run in `demo`, `bench`, `fleet --demo` and `checkpoint --demo`, offline and on made-up data, and in any program that imports them. **They do not guard your folder. The hooks in section 1 do.**

## 1. Your folder: rules and hooks

- `x_System/Assistant/bootstrap/rules.yaml` is the one place where rules are written. `build.py` next to it writes the instruction file of each AI app and one file of rules per kind of task. `AGENTS.md` is a short file of its own that points Codex to them.
- **Claude Code** runs the hooks in `.claude/settings.json`. Before a shell command or a connected tool (MCP) call runs, they look for sending, paying and writing a key into a file. The `websites-and-seo` pack adds one for taking a live page down. Other hooks load the rules for the task and hide keys in command output.
- **Codex** runs the same checks on commands, connected tools and file edits from `.codex/hooks.json`, once you trust them in Codex. Scheduled jobs trust them by themselves. It does not get the hook that loads rules by task or the one that hides keys.
- **Gemini CLI** gets the rules and skills, and no hooks. Its scheduled jobs run no commands.
- **Where you start** is separate from which account runs the work. The Claude workspace skill, terminal and private Discord listener call the same named turn in `conversations.py`. A folder identity and session name select a private local history. A lock prevents overlapping turns. Only successful pairs enter history. History never grants permission.
- **Which AI runs it** follows the local subscription order for managed turns, workers and scheduled prompts. All use the same account cooldowns, folder hooks and action receipts. Legacy single-app settings still work for native chat. Logins and executable paths stay local.
- Hooks catch mistakes. They do not look inside every program, and they will not stop someone who sets out to get round them. Give each account the smallest access that does the job.

## 2. Rules compiler (`rules_compiler.py`)

- `founder-harness compile` turns one rules file (`config/rules.example.yaml` unless you name another) into `CLAUDE.md`, `AGENTS.md`, `rules/<module>.md` and `rules/index.json`.
- Every rule needs an id, a title, a tier, a statement and an `invariant`: the thing that must stay true.
- `founder-harness compile --check` ends with an error when the written files no longer match the rules.

It is a small version of the idea for your own projects. Your folder uses its own `build.py`.

## 3. Look before you send (`context_sweep.py`)

`run_pre_send_sweep` takes a draft and the sources you hand it. It refuses the draft when:

1. text from outside contains a known pattern of instructions aimed at the agent,
2. the draft contains words that promise a purchase or a contract,
3. a source says the thread was answered, the person has left or the task is closed,
4. a source you marked as core cannot be read.

A source that is not core and cannot be read gives a warning. The first two checks are lists of patterns, so they miss new wording. The library ships one source, which reads from memory. You write the ones for your mailbox or customer system.

## 4. Approve the exact text (`approval_gate.py`)

1. `stage` takes the channel, recipients, subject, text and amount, and makes a SHA-256 fingerprint of them.
2. `approve` records who approved that fingerprint.
3. `execute` makes the fingerprint again. A changed word, amount or address and it raises `GateBlockedError`. Amounts are in whole cents. The channel counts exactly as you wrote it. Capital letters and spaces around an address, the order of the recipients and the extra `metadata` do not count. One approval sends once. Staging a draft again after it went out, or may have gone out, is refused, unless the owner asked to send it a second time, and that needs a new approval. Staging one again before that starts over: it needs a new approval too.
4. If you pass a `verifier`, it checks the result at the destination, and a failed check marks the record `blocked`. By then the message may be out. Without a verifier the record says `"verified": false`.

The records are plain files without a signature. The gate notices a changed draft. It does not stop a program that can write to those files from making up an approval.

## 5. Subscriptions, not surprise bills (`router.py`), and frozen steps (`checkpoint.py`)

- The router takes the first command line tool that is not paid per use, not resting after a rate limit, and below its cap (98 percent unless you change it). When none is left it raises an error.
- It does not read your real allowance. You give it the numbers.
- `sanitize_subprocess_env` removes known API keys from the environment, so a tool cannot quietly switch to paid use.
- `checkpoint.py` freezes the result of a finished step, so a retry does not do it again.

## 6. One computer or many (`network.py`, `portable.py`)

- The shared folder travels through one private git repository. No computer needs a connection to another. Automatic sync runs every 5 minutes.
- `x_System/Assistant/network.json` is the owner's list of computers and jobs. A computer's own name, its accepted jobs and its Python stay outside the shared files, so one computer cannot change another's. The same goes for the addresses of the other computers: a new one is used here only after a yes here.
- Paths are stored as placeholders. A git filter turns them into real ones on each computer, so different home folders and systems share the same files. This covers everything under `x_System`, with the daily log in it, the agent folders and the instruction files. A path you type in a note under `Atlas`, `Calendar`, `Efforts` or `Inbox` stays as you typed it.
- Once a folder is shared, every run of a job is one time slot. A computer claims it before it starts, by pushing to a private ref that only one push can win. A computer cut off from the repository does not run the job. A claim is given back when the job could not start. It counts only once the computer has confirmed it right before the start, so when a computer loses its connection in between, another one may take the run after five minutes. One case stays open on purpose: the repository took that last confirmation, but the answer never reached the computer. It starts nothing and tells you, and the backup leaves the run out, because running it twice could be worse. The first computer tries again when it is back online, within 12 hours. A run that a shutdown cuts off is marked as cut off and told when that computer next looks, and it is never run again by itself. A run missed by more than 12 hours waits for its next time. When a computer missed several times of one job, only the newest is made up. The times that were skipped in the last week are told in a message to you, the newest five by name and the rest as a number, except for a job that runs every hour. When you move the time of a job that already ran today, that run counts for the new time too.
- A job that never stops holds a lease in the same place and renews it every minute. When the lease cannot be renewed, or the job moved, the computer stops the job and everything it started. Another computer may take over after 15 quiet minutes.
- The scheduler starts a launcher that lives outside the shared files, so a changed script cannot run before its review. After a join, files that differ from this computer's own release are listed, and no job runs until the owner accepts them.
- Changed scripts, skills and settings from another computer wait for the owner. A yes merges exactly the commit that was shown. A computer joined with `--trust-network` skips that question. `.claude/settings.local.json` stays on each computer. A key found in a note stops the share. The check knows the key formats of common services, files named after a key and logins inside a web, database or mail server address. It does not know every service: a password written as plain words goes along with the note.
