# The full guide

For the person who sets it up and looks after it. New here? Start with [the homepage](../README.md).

**How to install the harness, set your subscription order, turn on schedules and use it on several computers.**

## Install

You need Python 3.10+ and one AI app: Codex, Claude Code, Gemini CLI or another one you can start with a command. It runs on macOS and Linux, on one computer or many. Schedules use launchd on a Mac and cron on Linux. Keys are kept in the Mac Keychain, or on Linux in the desktop's key store (`secret-tool`) or in `pass`. With none of these, work that needs a key stops and says so. The package's own scripts never store your keys in a plain file, and agents are told not to.

```bash
git clone https://github.com/vp58/founder-harness.git
cd founder-harness
python3 -m founder_harness init ~/my-company
cd ~/my-company
.harness/bin/harness setup
.harness/bin/harness chat
```

Keep the `founder-harness` folder you cloned: your jobs, sync and updates run from it. If you move it, run `python3 -m founder_harness update ~/my-company` once from its new place.

`init` asks a few questions first: your name, company, work email, time zone, how you label times, how you close an email, and your title line. They go in one settings file, `x_System/Assistant/owner.yaml`, and every rule and script uses them instead of the author's habits. Skip any you like and change them later with `.harness/bin/harness owner key=value`. To install without questions: `init ~/my-company --owner name=Maya --owner time_zone=Europe/Berlin`.

`setup` makes a private Python in `.venv` and adds the packages some skills need. It takes about a minute. Skip it and the skills still work as instructions, but some scripts and schedules will not run, and the rules and the skill index can still name packs you did not install.

Then say: **"Interview me and fill in USER.md and SOUL.md."**

To connect your inbox and calendar, follow the guide for the one you use: `x_System/Skills/_setup_guides/google-workspace.md` or `x_System/Skills/_setup_guides/microsoft-365.md`.

Your settings live in one place, `owner.yaml`: use `.harness/bin/harness owner`. `.harness/bin/harness fill` is for the few details that are written into the files themselves. It lists them, and `fill <name> <value>` puts yours in.

To check the install at any time, run `.harness/bin/harness doctor`. It tests the files, the safety hooks and the skill finder, and says what to fix.

It works on a folder you already use too. It adds what is missing and never overwrites a file of yours. The one file of yours it writes in is `owner.yaml`, if you have one: your answers stay, and it adds the settings you lack and the packs you picked. If you already have your own agent files or settings, it tells you what to merge.

## Subscriptions

Open the company folder in the Claude app’s local Code workspace. Type `/harness project Save our decisions`. In a terminal in that folder, run `.harness/bin/harness chat --session project` and ask what you agreed. Use the same name to switch back. For a client with shell access, pipe one request to `.harness/bin/harness chat --session project --once`. Native app messages outside the skill stay in that app. Its own login still runs the app.

For Discord, set `approver_id` to your user ID with `.harness/bin/harness owner approver_id=YOUR_ID`. Provide `DISCORD_BOT_TOKEN` privately to the listener process. It never asks the key store for the token. Use one local company folder per bot. Shared folders refuse the listener to prevent duplicate actions. Open a DM with the bot and copy the channel ID. Leave `.harness/bin/harness chat --session project --discord-dm CHANNEL_ID` running. Send `!harness What did we agree?` in that DM. The listener links one owner DM to one session. It ignores earlier messages on first start, shared channels and other users. It sends answers to Discord, so use a separate name for work you want to keep off Discord. It never enables commands. If it stops mid-request, check the work before asking again. It skips claimed messages on restart.

Named conversations stay on this computer outside the shared repository. Each turn includes up to 12 recent pairs, limited by size. Switch interfaces after a turn finishes. A new name starts fresh. Earlier answers never authorize an action. Plain `harness chat` keeps its original behavior.

Chat, workers and scheduled prompts use one order per computer. New folders try the usual Claude Code and Codex logins in that order. The first account you add starts a private list and replaces automatic discovery. Each later account joins the end. To limit work to one provider, add only its accounts before enabling schedules. Removing the last account pauses routing.

Sign in once per login folder. For example, run `CODEX_HOME=~/.codex-work codex login` or `CLAUDE_CONFIG_DIR=~/.claude-work claude auth login`. The harness stores folder paths locally. Never put passwords or tokens in these commands.

```bash
.harness/bin/harness subscriptions add main codex
.harness/bin/harness subscriptions add work codex --login ~/.codex-work
.harness/bin/harness subscriptions add backup claude
.harness/bin/harness subscriptions order work main backup
.harness/bin/harness subscriptions
.harness/bin/harness chat
echo "Summarize today's notes" | .harness/bin/harness worker
.harness/bin/harness subscriptions remove backup
```

Only add accounts allowed to see the same work. A replacement can see the task, recent chat turns, partial output and tool receipts. Chat remembers the conversation while open. Type `/quit` to leave. Managed chat or a worker needs `--allow-commands` to run commands. Existing schedule permissions still apply.

Each attempt checks sign-in and safety hooks. There is no live quota check. A usage limit puts that login on cooldown for the reported retry interval or 15 minutes by default. The next login continues automatically. The harness blocks duplicate tool calls in one run. If a tool started without a completion receipt, check the outcome before doing more work. After a completed action, a replacement can review results, write new Markdown or text notes and finish the answer. It reports any remaining actions for review. If all logins are unavailable, rerun the worker with the same input and flags plus `--resume RUN` using the printed run name.

Use `harness subscriptions reset` to restore the previous folder settings. The following commands remain for older installations and the native app interface. A single-app choice uses that app directly without automatic failover.

```bash
.harness/bin/harness model                              # what is installed, signed in and picked
.harness/bin/harness model auto                         # return to automatic routing
.harness/bin/harness model codex                        # switch
.harness/bin/harness model claude --model <its name>    # an exact model, by the name that app uses
.harness/bin/harness model codex --login ~/.codex-work  # another subscription, by its login folder
.harness/bin/harness model custom --command 'my-agent --prompt {prompt}'
.harness/bin/harness chat                               # open the AI you picked in this folder
```

- **It checks first.** A choice that is not installed, not signed in or too old for the safety hooks changes nothing and says why. Gemini CLI has no command that tells whether it is signed in, so open it once yourself.
- **Jobs follow.** A scheduled job uses the new order or single-app choice from its next run. You do not turn it on again.
- **Several subscriptions.** To add a second login, sign in with its own folder once: `CODEX_HOME=~/.codex-work codex login`, or `CLAUDE_CONFIG_DIR=~/.claude-work claude auth login`. Then pass that folder with `--login`. `--login default` goes back to the usual one. The login stays on that computer and is never shared.
- **Several computers.** The choice of AI travels with your folder. Each computer picks its own login.
- **Your own command.** `custom` starts any program that takes the job's text as `{prompt}`, a local model too. You can use `{model}` as well. Open its chat yourself: `harness chat` cannot. The safety hooks do not run in it, so a job needs `--allow-commands` before it uses one.
- **What does not follow yet.** Some optional packs call one AI directly for a step of their own, such as the video checks.

## A core, plus packs

You start with the **core**: the ACE folders, the agent files, the universal safety rules (show the exact draft before anything is sent, read-only previews, no spending without approval, keys kept in your computer's key store and never in this folder), tasks, notes, inbox and calendar, coaching, research, and eleven starter schedules. It works on its own: no chat server and no product of yours needed. In the core, sending is off: an agent may save an unsent draft in your mail or as a note, it shows you the exact text, and only you send it. Reports to you land in `Inbox/Notifications.md` unless you choose another channel in `owner.yaml`.

Everything else ships too, as **optional packs** that stay off until you turn them on: marketing, websites and search, video, ads, content, CRM and sales, team chat, meetings, product operations, finance and documents, Discord control, advanced subscription routing, and the author's own writing style and email checks as a worked example. Files still in privacy review arrive with updates.

```bash
.harness/bin/harness packs                       # list them, with what is on
.harness/bin/harness packs --enable marketing    # turn one on
.harness/bin/harness packs --disable marketing   # turn it off; files you edited stay
```

A pack brings its skills, scripts, rules, hooks and schedules. The rules your agent loads and the skill index are rebuilt from what is installed, so it never sends you to a skill you do not have. `x_System/Skills/_PACKS.md` lists what is in each pack and which other packs some of its steps need. When you turn one on, you are told the same, with the command for each.

## What you get

| Folder | What it is |
|---|---|
| `Atlas/`, `Calendar/`, `Efforts/`, `Inbox/` | The ACE folders: what you know, what happened, what you are working on, and a place to drop things. Opens as an Obsidian vault. |
| `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `grok.md` | What each agent reads first. Built from one `rules.yaml` you edit. |
| `x_System/Skills/` | The workflows: how to triage an inbox, prep a call, write in your voice, run ads, plan a week, and the scripts they call. |
| `x_System/Assistant/` | The machinery: model router, approval gates, chat bridges, coaching and memory files, and the schedules. |
| `x_System/Scripts/`, `x_System/Templates/` | Shared tools and note templates. |
| `.claude/`, `.codex/` | Hooks that check commands before they run. |

## Start with these

Say any of them in plain words once your agent is open:

- "Set up my goals and tell me where my week is really going."
- "Triage my inbox and show me only what needs me."
- "Prep me for my next call."
- "Draft a reply to my most urgent email, and do not send it."
- "What are the three things most likely to grow revenue this week?"

## Turn on the overnight work

Every schedule ships switched off. Scheduled AI prompts use your subscription order unless you kept a single-app setup. Read one with `--show` before you turn it on: some fit only the business they were built for.

```bash
cd ~/my-company
.harness/bin/harness schedules
.harness/bin/harness schedules --show morning-pulse
.harness/bin/harness schedules --run-now morning-pulse
.harness/bin/harness schedules --enable morning-pulse
```

`--run-now` runs it once while you watch and turns nothing on. As shown, the job can read and edit files in your folder and runs no scripts. In Codex it reads files with shell commands inside a sandbox: no internet, and changes only in this folder. In Claude Code, a tool you told it to always allow in this folder stays allowed. `--allow-commands` also lets that one run, or that one schedule, run scripts without asking. Many jobs need it to read your inbox or calendar. Those bring in text from strangers, so add it only for a job you have read and watched run once. Jobs that are a script need both `--allow-commands` and `setup`. Times are in your own time zone (`owner.yaml`), even on a server set to another one.

Every schedule, ad spending limit and auto-publish permission starts off. You turn on each one yourself.

A clean exit only means the job ran. For a timed Discord post, add `delivery: "discord:123456"` with the actual destination ID to its schedule. Give the scheduler the bot token through `DISCORD_BOT_TOKEN`. Only custom authorized text senders support this check. Have the sender append `HARNESS_DELIVERY_REF` from the environment on its own final line. This setting grants no permission to send. The scheduler looks for that bot’s nonempty post among the latest 50 messages there. Missing proof fails the run without repeating it. Other destinations remain unverified. WhatsApp is read-only.

## One computer or many

One computer needs no setup. Add others when you want them: a laptop, a home server, four virtual servers, any mix of Mac and Linux.

They share your folder through one private git repository that you own. They never need to reach each other, so it does not matter whether they sit on one home network, on a private network such as Tailscale, or in different clouds.

```bash
# on the first computer, once
.harness/bin/harness network start git@github.com:you/my-company-private.git --name laptop

# on each new computer, each with its own name: server-1, server-2
git clone https://github.com/vp58/founder-harness.git && cd founder-harness
python3 -m founder_harness join git@github.com:you/my-company-private.git ~/my-company --name server-1
cd ~/my-company

# say where a job runs: the first computer runs it, the next ones are backups
.harness/bin/harness schedules --enable morning-pulse --on server-1,laptop
# then, on each other computer you named, after its next sync: a job runs there only after a yes given there
.harness/bin/harness schedules --enable morning-pulse
.harness/bin/harness network      # every computer, its jobs, and anything that needs you
```

- **You own the list.** `x_System/Assistant/network.json` names each computer and its jobs. Nothing in the package assumes how many there are or what they are called.
- **A job runs once.** Each run is claimed in your private repository first, so two computers can never both take it. If the first computer is off or cannot start the job, a backup takes that run 15 minutes later, or at its next hourly look when the first one lost its connection halfway. A new backup starts with the first run after you say yes there. A job that started and then failed is not run again by a backup, because it may have done half its work: you get a message instead. The same goes for a run that a shutdown cut off: you hear about it when that computer next looks, at its next sync or its next job. A run that is still going after 3 hours is stopped, and you get a message too. A line `limit_minutes: 300` in its schedule file changes that. A computer that cannot reach the repository skips the run instead of risking a second one. A job that never stops, such as a chat listener, ends on its old computer before it starts on a new one.
- **Each computer decides for itself.** A job starts only after a yes on the computer that will run it. Keys belong in each computer's own key store, and a sync stops when it finds one in a format it knows.
- **Code waits for your yes.** Notes and tasks sync on their own. A new computer shows you every script, skill and setting that differs from its own copy of the release (your notes are not in that list), and runs no job until you say yes. After that, when scripts, skills or settings changed on another computer, that computer's changes wait until you accept them with `harness network accept`. Until then, the files you write on the computer that holds them are not shared either, and you get a message. Short status notes still travel, such as how a job went or which file is stuck. So does a new address for one of your computers. Your profile (`USER.md`, `SOUL.md`, `EA.md`) waits too, because it can say what agents may do without asking. So when you take a permission back, accept that on every computer that runs jobs: until then its jobs follow the profile it has. `MEMORY.md` travels like a note: it records decisions and never gives a permission. If every computer is yours alone, join with `--trust-network` to skip this. A computer that should only read the folder can join with `--read-only`; it runs no jobs.
- **Text travels, heavy files do not.** Sync leaves out new pictures, PDFs and other files that are not text, and any new file over 10 MB, and names them. A file the others already have keeps travelling when it changes. Keep those in `x_System/Attachments/` and your own cloud drive.
- **The same lines changed on two computers.** Sync stops, says which file, and keeps both versions. Your agent shows you both, you choose, and `harness network resolve` finishes it. The day's log and the notifications are the exception: both versions of a line stay, so nothing is asked.

The full guide is `Atlas/Reference/Network and Fleet.md` in your folder.

## Get the latest

The system behind this keeps changing, and improvements land here.

```bash
cd founder-harness      # the folder you cloned
git pull
python3 -m founder_harness update ~/my-company
```

Files you changed stay yours. Files you did not change are brought up to date. When a file you changed has a newer version, it is set aside for your agent to merge. With several computers, update one and the rest receive it. Run `git pull` in the copy on each of the others too: until then, a settings change there stops and says so, so an old copy never undoes the update.

## Grow it with your company

New product, computer, app or migration? Tell your agent what changed and point it at `Atlas/Reference/Growing the System.md`. It lists what each kind of change touches, so the system keeps up with you.

## What to expect

- **What the safety hooks stop, and what they do not.** In Codex and Claude Code, a hook reads every shell command and every connected tool (MCP) call before it runs.
  - **Shell commands:** each command in a chain is judged on its own. Stopped: mail programs, the package's own sender scripts, web requests that write to an email, chat, text message, social, payment, ad or domain service, code on the command line that names such a service or uses one of its common code kits, deleting a main folder, and the git commands that throw away all your unsaved changes in this folder. Deleting or replacing a file or folder you name inside it is **not** stopped. The check knows the common services, kits and commands, not every one. It is there to catch a slip, and a command written in an unusual way can get past it, so keep a private repository or another backup as your way back. A program an agent writes to a file and then runs is **not** opened and checked.
  - **Connected tools:** reading, searching, saving a draft and saving to your own notes, files, calendar and records pass. Archiving, labelling, moving and marking mail pass too: only the written rule to ask you first covers those. Sending, posting, paying, booking, inviting and deleting stop. So does changing a calendar event, because its guests may be told, unless the call says nobody is notified. A tool whose name does not say what it does stops too, and the message shows the one line to add to `x_System/Assistant/allowed-tools.txt` if you trust it. Only you edit that file. A move to the trash counts as deleting when the call names the folder, not when it gives only a code for it. The check goes by the tool's name, so turn off the sending tools of a connection you do not trust.
  - **Cost:** a scheduled AI job uses the subscription of the login handling the work. The common pay-per-use AI keys in your terminal (Anthropic, OpenAI, Gemini, Google and xAI) are kept from it. If you do want jobs to use that key, add the line `pay_per_use: yes` to `x_System/Assistant/owner.yaml`.
  - **Codex** gets the same checks on shell commands, connected tools and file edits, once you trust this folder's hooks in Codex. Scheduled jobs trust them by themselves, which adds this folder to the trusted projects in your Codex settings. It does not get the hook that hides keys in command output, or the one that loads rules by task: it is told to read all the rules instead.
  - **Gemini CLI** gets the rules and skills and **no hooks**. Nothing but the written rules stops it, so check its work before anything goes out. Its scheduled jobs can read and write files, and a job that needs commands stops and says so. The harness starts it with the options its own help lists, and has not been tried on a real Google account yet.
  - These hooks catch mistakes. They are not a wall against a program that sets out to get round them. Give each account the smallest access that does the job.
- **Big files stay on one computer.** Images, PDFs and video go in `x_System/Attachments/`, which git leaves out, so they are not shared or backed up with your notes. To have them on every computer, link a synced folder (Dropbox, iCloud Drive, OneDrive, Google Drive) inside it on each one: `ln -s <your synced folder> x_System/Attachments/Synced`.
- **You bring the accounts.** Email, chat, calendar, CRM and ad accounts are yours to connect. A workflow that needs a tool you do not have will not run until you connect it or change that step.
- **It is a real system, not a polished product.** It was built for one founder who runs several brands. Placeholders such as `YourCompany` and `YourProduct` mark where your names go. The core (inbox, calls, tasks, writing, planning, coaching) fits any company. The skills under `marketing/websites/` and many schedules are worked examples to copy from.
- **Some pointers lead nowhere yet.** A few skills mention a file that stayed out because it was private. `x_System/Skills/_NOT_INCLUDED.md` lists them and tells your agent what to do.
- **Keep your copy private.** It will hold your notes. Put it in a private repository. `harness network start` refuses a public one, and asks you to check when it cannot tell.

## See your agents as a town

```bash
python3 -m founder_harness town
```

This opens a 3D page with made-up agents. Working agents stand on a stage that rises the longer they run. Failed, late and resting agents each have their own place. Click a character to read what it is doing.

There are six worlds, and the name at the top left switches between them:

| Name for `--theme` | World |
|---|---|
| `dogs` | Dog Town, twenty breeds and their kennels |
| `cats` | Purr Quay, a fishing harbour |
| `humans` | Tram Square, a city in autumn |
| `aliens` | Phase Basin, little green aliens |
| `crimps` | Crimp Yard, a loud workshop crew |
| `velts` | Loom Hollow, a small village of weavers in the woods |

To show your own agents, write them to a file and pass it:

```json
[
  {"id": "1", "name": "Inbox helper", "state": "working", "engine": "Codex", "function": "Email"},
  {"id": "2", "name": "Weekly report", "state": "resting", "engine": "Claude", "function": "Finance"}
]
```

```bash
python3 -m founder_harness town --agents my-agents.json --theme cats
```

`state` is one of `working`, `needs_you`, `failed`, `late`, `on`, `standby`, `resting` or `off`. Change the file and the town follows within about 20 seconds. The page runs on your computer only, and nothing is sent anywhere. To put it in your own site, read [its guide](../founder_harness/town_app/README.md).

## Also in this repository

- `agents/`: 15 short, readable summaries of the main workflows, a quick way to see what the system does.
- `founder_harness/`: a small Python package with the installer, a rules compiler, an approval gate, an offline demo (`python3 -m founder_harness demo`) and the town.
- [MISSION.md](../MISSION.md), [COVERAGE.md](../COVERAGE.md), [THIRD-PARTY.md](../THIRD-PARTY.md), [architecture.md](architecture.md)

The author also builds [Dash](https://dashpup.ai), an AI teammate for whole companies, and some skills here mention it or its tools.

[Contributing](../CONTRIBUTING.md) · [Security](../SECURITY.md) · [MIT license](../LICENSE)
