# Founder Harness

## Paste your CEO task list into Claude. Get decisions, team handoffs, and draft emails in two minutes.

**Free setup files for founder CEOs of companies with fewer than 100 employees.**

Founder Harness is a free set of plain-text templates, step-by-step instructions, and safety check scripts that you download onto your computer and use inside the Claude desktop app. Instead of repeating your team roster and open work in every new chat, Claude saves your team, tasks, and drafts as readable files in one folder on your computer and is set up to read them first whenever you open a chat in that folder.

Nothing connects to your email, calendar, or bank accounts during setup, and built-in check scripts block known email-send, public-post, and payment actions in Claude until you approve them. I am Vinay Patankar, a founder CEO who runs my own companies on this setup every day. This public version is an anonymized copy, free to download and edit. It runs on Mac or Linux (Windows is not supported yet) with a paid Claude plan (starting at $20/month) and takes about two minutes to set up once the Claude app and Python are installed. No coding required.

**[Set it up in 2 minutes](#how-to-set-it-up-no-coding-about-2-minutes)** · [Read three unedited Claude runs](docs/example.md)

## Timed test 1: 10 unfinished items sorted in 97 seconds

To show unedited Claude output without exposing private company data, I installed Founder Harness in an empty folder on a Mac (no email or calendar connected) and pasted 10 unfinished items from a made-up 28-person furniture manufacturer.

Ninety-seven seconds later, Claude flagged 4 items for the CEO, suggested team handoffs for the rest, saved 11 task files in the folder (splitting two separate customer warranty claims into two files), and wrote 12 draft messages for review. Nothing was sent.

<picture><source media="(max-width: 600px)" srcset="docs/images/list-to-done-phone.svg"><img alt="Timed test of Founder Harness on a fictional 28-person furniture manufacturer. Left: 10 unfinished items pasted into Claude. Right: 97 seconds later, 4 recommended CEO decisions, suggested team handoffs, 12 draft messages for review, and 11 saved task files." src="docs/images/list-to-done.svg" width="100%"></picture>

*Fictional company (Harbor Pine), unedited Claude Sonnet run (December 25, 2026). The graphic uses roles in place of the made-up employee names from the transcript. [Read the exact prompt and all 12 drafts](docs/example.md#1-ten-unfinished-tasks-sorted-and-drafted).*

## Timed test 2: a new chat reads the saved task files

Because those 11 task files live in your folder, a new chat opened in the same folder starts with your earlier work.

In a second timed test, I opened a brand-new Claude chat in that folder and typed one update: the shop lead says the main cutting machine will not be fixed until January 20. I never mentioned the 140-chair hotel order. Thirty-eight seconds later, Claude read the saved files, flagged the delivery-date risk on the hotel quote, and drafted two updated emails for review. Nothing was sent.

<picture><source media="(max-width: 600px)" srcset="docs/images/it-remembers-phone.svg"><img alt="Second timed test in a brand-new Claude chat in the same folder. The CEO mentions only the broken cutting machine. Thirty-eight seconds later, Claude reads the saved task files, flags the delivery risk on the 140-chair hotel quote, and drafts two updated emails for review." src="docs/images/it-remembers.svg" width="100%"></picture>

*[Read the full 38-second transcript](docs/example.md#2-a-brand-new-chat-that-remembers-the-first-one).*

## Optional add-on packs for marketing, sales, and coaching

The starter install enables only the core instructions: task sorting, draft emails, meeting prep, weekly coaching reviews, and safety checks. Extra instruction sets (called packs) for marketing, sales, search traffic, ads, and finance stay off until you ask Claude to turn one on.

In a third timed test, I turned on the marketing pack and asked for a January outreach plan to reach hotel designers without hiring anyone. Sixty seconds later, Claude researched online and returned a 4-week outreach plan, a draft LinkedIn post, a draft pitch to a real hotel design podcast, and a draft email to a local hotel design studio. Nothing was sent. [Read the full 60-second output](docs/example.md#3-a-4-week-marketing-plan-and-outreach-drafts).

## Four prompts you can paste on day one

No email or calendar connection is needed for any of these.

| What you paste into Claude | What Claude creates in your folder |
|---|---|
| "Here are 10 unfinished items from my week [paste list]. Tell me what I should decide, who on my team should take the rest, and draft the messages." | A sorted list, saved task files, and draft messages for review |
| "Interview me for five minutes about my company, my team, and my 90-day goals, then save my profile." | Plain-text profile files that Claude reads first in future chats in this folder |
| "I have a call in 20 minutes with [Customer Name] about [deal or renewal]. Here are my notes [paste]. Help me prepare." | Questions to ask, negotiation points, and draft answers to likely objections |
| "Build a 4-week outreach plan for [target customer] using this proof [paste], plus a LinkedIn post and first outreach email." | A weekly plan and editable draft outreach (with the marketing pack on) |

Later, if you want Claude to work while you are away from your desk, you can optionally connect your email or calendar and enable scheduled routines on a computer that stays awake (such as a desktop Mac or server): morning briefings, pre-meeting notes, and morning draft replies. Every scheduled routine starts off. Note that real-account email and calendar sign-ins have not been tested by outside users yet.

## How to set it up (no coding, about 2 minutes)

**Requirements:** A Mac or Linux computer (Windows is not supported yet) and a paid Claude plan (starting at $20/month) with access to the Code tab in the Claude desktop app.

1. Open the [Claude desktop app](https://claude.com/download) and switch to the **Code** tab. This lets Claude read and save files inside one folder you choose on your computer.
2. Create a new empty folder on your computer (for example `my-company` inside your home folder) and select it in Claude.
3. Copy and paste this exact message into Claude:

```text
Install Founder Harness from https://github.com/vp58/founder-harness into this folder. I run a company and I'm not technical, so do every step yourself, keep the download next to this folder, and tell me in plain words when it's ready.
```

4. When Claude confirms setup is finished, start a new chat inside that same `my-company` folder and paste 5 to 10 unfinished items from your own to-do list.

**What the installer does:** Claude asks your permission before downloading files or running setup commands. It downloads Founder Harness into a second folder next to yours (`founder-harness`), sets up the starter folders inside `my-company`, and connects zero email, calendar, or payment accounts. On a Mac with Claude and Python (a free scripting tool used by the installer) already installed, setup finished in 48 seconds. If a free tool is missing, Claude stops and tells you what to install in plain English.

**Want IT or a technical teammate to review or install it?** Send them the [technical setup guide](docs/guide.md), which lists every command, file path, and safety check upfront.

## Common questions

**Why not just use regular Claude?** You are still using Claude. A standalone Claude chat does not save your work into an organized task folder on your computer, load ready-made CEO instructions, or run local safety scripts before Claude runs a command. Founder Harness adds those pieces to one folder you control.

**How does Claude know who is on my team?** You tell it once in plain English, or ask it to interview you for five minutes. It saves your company and team notes as plain text files inside `my-company`, and Claude is set up to read them when you open a chat in that folder.

**Can it email customers or spend money on its own?** Not during default setup, because no email, chat, or payment accounts are connected. If you connect tools later, built-in Claude Code check scripts block known send, public-post, and payment actions unless you approve first, and every scheduled routine starts off. See the [full safety limits](docs/guide.md#what-to-expect).

**Where does my company data go?** Your notes, tasks, and drafts are stored as normal files on your computer. The messages you type, plus the files Claude reads from your folder to answer you, are processed by Anthropic through Claude just like any normal Claude chat. Nothing is sent to me. Review data settings in your [Claude privacy controls](https://claude.ai/settings/data-privacy-controls).

**What should I keep out of it?** Anything you would not paste into a normal Claude chat: passwords, payment cards, patient or regulated records, employee HR files, or confidential client files restricted by contract. Start with your own to-do list and connect zero accounts.

**Is this proven or brand new?** I run my own companies every day on the private version of this setup. This public open-source version launched on December 25, 2026, and has been tested on my Mac and on fresh test machines. Real-account email and calendar sign-ins have not been tested by outside users yet, and Windows is not supported yet. If something breaks, report it on the [GitHub Issues page](https://github.com/vp58/founder-harness/issues).

**How do I uninstall it without losing my files?** First copy or move everything you want to keep out of `my-company` (your notes, tasks, team profiles, and drafts). Then turn off any scheduled routines you enabled and delete the `founder-harness` folder and the remaining `my-company` folder.

## What is inside the download

The download contains readable instruction files (plain text you can open in any editor) plus Python scripts for setup, safety checks, and optional automation. You start with a small core setup; optional packs stay disabled until you ask for them.

<!-- counts -->
**In this release: 297 skills, 217 operating rules, 79 schedules and 1551 files in all.** 24 more files are still going through the privacy check and arrive with updates. [Full list, and what is left out and why](COVERAGE.md).<!-- /counts -->

*In this package, "skills" are step-by-step instruction files, "operating rules" are written guardrails Claude follows, and "schedules" are optional background jobs that all start off.*

[Technical guide](docs/guide.md) · [Three full Claude runs](docs/example.md) · [Mission](MISSION.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

Built by Vinay Patankar, who also builds [Dash](https://dashpup.ai), a shared AI assistant for teams (some optional files here reference it). This is an independent open-source project, not affiliated with Harness Inc.
