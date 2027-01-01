# Founder Harness

## An open-source, multi-model AI harness for running a company.

**The open-source AI harness I built to run my companies.**

**What it is.** Founder Harness gives you one AI chief of staff and a team of agents. You tell your chief of staff what needs doing. Agents handle recurring work on the schedules you choose.

The harness is the part you keep when you change AI models. Your company notes, rules, skills and schedules live in one folder on your computer. You can read and edit them yourself.

**If you're a two-person team, with Founder Harness, you can operate like a 200-person company.**

**What it solves.** You explain how your company works once. Your team of agents can then use the same priorities and decisions across projects. Set your AI subscriptions in order once, too. When one reaches its usage limit, Founder Harness automatically tries the next eligible login.

**[Set it up](#set-it-up)** · [Meet the team](#a-team-of-agents-works-under-it) · [Subscriptions](#subscriptions) · [How automatic switching works](#how-automatic-switching-works)

## How the parts work together

Your **company notes** tell the AI what matters and what you've already decided. Your **rules** set the boundaries for its work.

**Skills** describe how to do a job. Your chief of staff can use a skill when you ask, and a scheduled agent can use the same skill every week.

They save results and open tasks in the same folder. The next person or agent can see where the work stands and what still needs a decision.

## Why I made it

Running a company is hard. There is never enough time in the day, and you could always use extra help.

I'm Vinay Patankar, and I run several companies. For most of my career I have worked on one problem: how to get the routine work of a business done without a person doing every step by hand. I built software for that. It took a lot of work away, but it left the parts where somebody has to read the thread, find the facts and write the answer.

AI can do those parts now. But an AI chat only works while you sit there typing. I wanted what the founder of a big company has: a chief of staff who knows everything that is going on, and a team that moves the work forward without being asked. I also use more than one AI model, so I wanted one setup that knows how my companies work, whichever model is running it.

So I built it for myself, one job at a time, and I use it every day. This is the public copy. It is there so you can run your company as if you had 10, or even 100, times the people.

## Your chief of staff handles the one-off work

Say what you need in plain words. It finds the right skill, reads what your folder already knows and does the work.

| You say | You get |
|---|---|
| "What needs a decision before we can move forward?" | Open questions, the options and who needs to decide |
| "Interview me about my company, my team and my goals, and save it." | A company profile that every later chat starts from |
| "Triage my inbox and show me only what needs me." | A short list, with replies drafted for you to read and send |
| "Brain dump: here is everything in my head. File it." | Tasks, people and ideas, each saved where you will find it |
| "Coach me. What should I focus on this week?" | One to three things only you can do, and which of your goals each one serves |

The inbox one needs your mail connected. The others work from what you type. Connect your inbox and calendar when you want more: a morning briefing and notes before each meeting, on a schedule you turn on.

## It builds your second brain while it works

Your folder has a place for people, companies, projects, tasks, ideas and a journal. Connect your mail and calendar and it can write the first notes for you: who matters, when you last spoke and what you promised them. It shows you a few samples before it writes the rest.

The agents write down their work too. Each one adds what it did to one shared daily log, and the next one reads it, even in a different AI app. You don't have to carry news from one AI to another.

## Keep decisions connected to the work

Before a discussion, your chief of staff can pull together the goal, earlier decisions and unresolved questions from your project notes. Afterwards, it can record what changed, who owns the next step and when it's due.

You can check the record yourself. Open the project note to see what you agreed, then open the task list to see what still needs doing. A new chat can pick up from those files.

## A team of agents works under it

Your chief of staff waits for you to ask. These don't. Each agent has a role, instructions for doing it and a time to run.

| Role | What it does for you |
|---|---|
| **Morning brief** | One page before you start: the result that matters most today, and what is already prepared |
| **Meeting prep** | A note before each outside meeting: who they are, where you left off, what you owe them |
| **Task helper** | Takes one open task and moves it as far as it can go without you |
| **Night shift** | Up to three finished pieces by morning, such as a supplier comparison or a first draft |
| **Executive coach** | Follows up on what you said you would do, and asks about the thing you keep putting off |
| **CFO** | Finds the unpaid invoice nobody is chasing and the contract about to renew |
| **Partnerships** | Finds people worth partnering with, and who could introduce you |
| **Content manager** | Tracks what you publish on each channel, and what is working |
| **Agency manager** | Compares what you pay each agency with what you get back |

The first five come with the starter set. The rest are in packs you add when you want them. Every agent is off until you turn it on, so start with one.

Your company has jobs that are not on this list. Describe one, and your chief of staff helps you design an agent for it: what it looks for, when it runs and what it brings you. Do that one job at a time and you build out a role for each part of the company.

## Skills that build on each other

A skill is a set of instructions you can read and edit. A larger skill can call smaller ones, so different parts of your company can share a method.

```text
Project review
├─ Gather updates from the people and tasks involved
├─ Compare progress with the project goals
└─ Record decisions and assign next steps
```

If several teams use the same instructions for recording decisions, you can improve that step once for all of them.

Ads, sales, video and finance have skills of their own.

## The skill finder, voice guides, rules and hooks

| Part | What you notice |
|---|---|
| **Skill finder.** Matches what you say to the right skill | You never learn commands |
| **Voice guides.** Loads one guide for email, another for posts, another for articles | Drafts sound like you, wherever they go |
| **Rules.** You write a rule once and every AI app you use gets it | You stop repeating yourself |
| **Hooks.** Small checks that can stop an action, such as an email going out before you have read it | You can hand over more |
| **Corrections.** Tell it what was wrong, and it can update the skill | You teach it once, like a new hire |
| **Ads skills.** Read your Google Ads results and write new ads | You see where the money goes |
| **Shared folder.** Several computers can work from it | A computer at the office can keep going when your laptop is shut |

## How automatic switching works

You set one priority order for managed chats, background workers and scheduled AI jobs. The list can include several accounts with one provider or span providers.

When a login hits a usage limit, Founder Harness puts it on hold and tries the next eligible login. That can change which model is doing the work. You don't have to pick one mid-task.

```text
First login reaches its limit
  → Check the next login and its permissions
  → Pass along the task, recent context and recorded results
  → Continue from the last confirmed step
```

If a tool started but never confirmed the result, the harness pauses so you can check what happened. If all logins are unavailable, the job stops. [How to resume](docs/guide.md#subscriptions).

Your company folder also works across models you switch between yourself. [Read the original manual handoff test](docs/example.md).

## Set it up

You need a Mac or Linux computer with Git and Python 3.10 or newer, and one AI app that can work in a folder, such as Codex, Claude Code or Gemini CLI, signed in to your own subscription. If you are not sure about Git or Python, your AI can check.

**Let your AI do it.** Make an empty folder with no spaces in its path, for example `my-company`, open it in your AI app and paste this:

```text
Install Founder Harness into this folder from
https://github.com/vp58/founder-harness
Do every step yourself and keep the
download next to this folder. Show me the available logins and
help me set their priority for chats, workers and scheduled jobs.
Leave schedules off until I enable them.
```

**Or do it yourself:**

```bash
git clone https://github.com/vp58/founder-harness
cd founder-harness
# asks about your company and your preferences
python3 -m founder_harness init ~/my-company
cd ~/my-company
.harness/bin/harness setup
.harness/bin/harness chat
```

Open the same company folder in your desktop workspace, work in the terminal or connect a private Discord chat. [Continue a named conversation on this computer](docs/guide.md#subscriptions) from any of the three.

We recommend [T3 Code](https://t3.codes/) to work with your local AI agents in one desktop app, or [Disco Party](https://github.com/vp58/discoparty) to direct them from Discord on your phone. Both are optional.

**Your first win.** Paste three loose ends from your own list. Ask it to save a task for each, tell you what to do first and draft one reply. Then open `Efforts/Tasks/Active/` and check the notes. You send the reply.

Keep the `founder-harness` download on your computer, because the schedules and updates run from it. When you turn on an agent, the computer has to be on for it to run. The [full guide](docs/guide.md) covers schedules, several computers and every setting.

## Subscriptions

Set the [subscription order](docs/guide.md#subscriptions) on each computer. Only include accounts you trust with the same work. A replacement can receive recent messages, partial answers and tool results. Chats you start directly in an AI app use that app’s own login.

New folders try Claude Code, then Codex. Both providers can process your work. To use only one provider, add only its accounts before enabling schedules. The harness cannot see your remaining allowance. Existing single-app settings stay in effect until you add a subscription.

## Common questions

**Will it work with the next model?** It is built to. Your notes, rules and skills are plain text files that any AI can read, and you can add any AI that starts with one command.

**Where does my company data go?** Your files stay on your computer. What an AI reads to answer you goes to the company behind the app handling that job or chat, on the terms of your subscription. Nothing is sent to me.

**Can it send email or spend money on its own?** It is set up to draft. Sending and paying stay with you. [What the safety checks cover on each AI](docs/guide.md#what-to-expect).

**Do you really use this?** Yes, every day. This is the public copy of the setup I run my companies on, with the private parts taken out. The public copy is new, so tell me what breaks on the [issues page](https://github.com/vp58/founder-harness/issues).

**How do I remove it?** Turn off the schedules you turned on: `.harness/bin/harness schedules` lists them. Then delete the founder-harness download. If your company folder was new, move out what you want to keep and delete it. If you put Founder Harness into a folder you already had, do not delete that folder: your own files are in it.

## What is inside

<!-- counts -->
**In this release: 304 skills, 227 operating rules, 77 schedules and 1600 files in all.** 34 more files are still going through the privacy check and arrive with updates. [Full list, and what is left out and why](COVERAGE.md).<!-- /counts -->

You start with a small core: tasks, notes, inbox and calendar, meeting prep, coaching and research. Marketing, sales, ads, video, finance and more come as packs you turn on when you want them.

It also comes with a town: a 3D page where each of your AI agents is a character, and where it stands tells you what it is doing. Run `.harness/bin/harness town` to see it with made-up agents. [How to show your own](docs/guide.md#see-your-agents-as-a-town).

[Full guide](docs/guide.md) · [Manual handoff test](docs/example.md) · [Mission](MISSION.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

Built by Vinay Patankar, who also builds [Dash](https://dashpup.ai), a shared AI assistant for teams (some optional files here mention it). This is an independent open-source project, not affiliated with Harness Inc.
