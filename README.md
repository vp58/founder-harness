# Founder Harness

## An open-source, multi-model AI harness for running a company.

**The open-source AI harness I built to run my companies.**

**What it is.** A harness is everything around an AI model that makes it useful at work: your company notes, your rules, step-by-step skills and scheduled jobs. Founder Harness keeps all of that in one folder on your computer. It is not another app: the AI app you already use opens the folder and works from it. Ask it to sort your week, prepare a call, write your replies or plan your marketing.

**Why I made it.** I'm Vinay Patankar. I run several companies, and I use more than one AI model to do it. I wanted one setup that knows how my companies work, whichever model is running it.

**What it solves.** An AI chat starts out knowing little about how your company runs, so you explain it again and again, and from zero when you change models. Here the knowledge stays in your folder. Every chat and every scheduled job starts from it, and you can change the model or the subscription at any time.

**[Set it up](#set-it-up)** · [Pick your model](#pick-your-model) · [See a real example](#change-the-model-and-keep-the-work)

## What you can ask it

Say it in plain words. None of these needs your email or calendar connected.

| You say | You get |
|---|---|
| "Here is everything on my plate. What should I decide, who can take the rest, and what do I say to them?" | A sorted list, a saved task for each item and the messages ready to send |
| "Interview me about my company, my team and my goals, and save it." | A company profile that every later chat starts from |
| "I have a call with this customer in 20 minutes. Here are my notes." | What to ask, what to offer and answers to likely objections |
| "Make us known to hotel designers in January without hiring anyone." | A four-week plan, a first post and a first email, with the marketing pack on |

Connect your inbox and calendar when you want more: a morning briefing, notes before each meeting and drafted replies, on a schedule you turn on.

## Pick your model

You choose which AI runs your harness and which of your subscriptions it uses. One command changes it, and your chats and scheduled jobs follow from the next time they start.

```bash
# see what is installed and picked
.harness/bin/harness model

# switch to another AI
.harness/bin/harness model codex

# use another subscription
.harness/bin/harness model codex \
  --login ~/.codex-work

# open the AI you picked
.harness/bin/harness chat
```

| Name | What runs it | Chats | Scheduled jobs |
|---|---|---|---|
| `codex` | OpenAI models, through Codex | Yes | Yes |
| `claude` | Anthropic models, through Claude Code | Yes | Yes |
| `gemini` | Google models, through Gemini CLI | Yes | Jobs that read and write files. New, and not yet tried on a real account |
| `custom` | Any other AI you can start with one command, local models too | In its own app | Yes, once you allow it to run commands |

Add `--model` and a name to pick an exact model. A few optional add-ons, such as the video checks, still use one fixed model.

## Change the model and keep the work

I gave the harness ten loose ends from a made-up furniture maker. One AI sorted them, wrote the replies and saved 11 tasks (two warranty complaints on one line became two). Then I switched to a different company's AI and typed one line: the cutting machine is down until January 20.

The second AI had never seen the list. It read the saved tasks, saw that the biggest order of the year was at risk, and wrote what to say to whom. Then I swapped the two AIs and ran it again. It worked both times.

<picture><source media="(max-width: 600px)" srcset="docs/images/switch-models-phone.svg"><img alt="One AI sorts ten loose ends and saves 11 tasks in the folder. The owner switches to a different AI and says only that the cutting machine is down until January 20. The second AI reads the saved tasks and warns that the 140-chair hotel order is at risk." src="docs/images/switch-models.svg" width="100%"></picture>

[Read both runs, word for word](docs/example.md)

## Set it up

You need a Mac or Linux computer and one AI app that can work in a folder, such as Codex, Claude Code or Gemini CLI, signed in to your own subscription.

**Let your AI do it.** Make an empty folder, for example `my-company`, open it in your AI app and paste this:

```text
Install Founder Harness into this folder from
https://github.com/vp58/founder-harness
Do every step yourself and keep the
download next to this folder. Then show me
which AI apps you found on this computer
and ask me which one, and which
subscription, I want to run it. Tell me in
plain words when it's ready.
```

**Or do it yourself:**

```bash
git clone https://github.com/vp58/founder-harness
cd founder-harness
# asks a few questions, and which AI runs it
python3 -m founder_harness init ~/my-company
cd ~/my-company
.harness/bin/harness setup
.harness/bin/harness chat
```

Then paste five or ten things from your own to-do list. The [full guide](docs/guide.md) covers schedules, several computers and every setting.

## Common questions

**Will it work with the next model?** It is built to. Your notes, rules and skills are plain text files that any AI can read, and you can add any AI that starts with one command.

**Where does my company data go?** Your files stay on your computer. What an AI reads to answer you goes to the company behind the model you picked, on the terms of your subscription. Nothing is sent to me.

**Can it send email or spend money on its own?** It is set up to draft. Sending and paying stay with you. [What the safety checks cover on each AI](docs/guide.md#what-to-expect).

**Do you really use this?** Yes, every day. This is the public copy of the setup I run my companies on, with the private parts taken out. The public copy is new, so tell me what breaks on the [issues page](https://github.com/vp58/founder-harness/issues).

**How do I remove it?** Turn off the schedules you turned on: `.harness/bin/harness schedules` lists them. Then delete the founder-harness download. If your company folder was new, move out what you want to keep and delete it. If you put Founder Harness into a folder you already had, do not delete that folder: your own files are in it.

## What is inside

<!-- counts -->
**In this release: 304 skills, 227 operating rules, 77 schedules and 1600 files in all.** 34 more files are still going through the privacy check and arrive with updates. [Full list, and what is left out and why](COVERAGE.md).<!-- /counts -->

You start with a small core: tasks, notes, inbox and calendar, meeting prep, coaching and research. Marketing, sales, ads, video, finance and more come as packs you turn on when you want them.

It also comes with a town: a 3D page where each of your AI agents is a character, and where it stands tells you what it is doing. Run `python3 -m founder_harness town` to see it with made-up agents. [How to show your own](docs/guide.md#see-your-agents-as-a-town).

[Full guide](docs/guide.md) · [Example](docs/example.md) · [Mission](MISSION.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

Built by Vinay Patankar, who also builds [Dash](https://dashpup.ai), a shared AI assistant for teams (some optional files here mention it). This is an independent open-source project, not affiliated with Harness Inc.
