# Growing the system

The system stays useful only while it matches your company. When something changes, tell your agent and have it follow this page.

## The principle

Every change touches the same six things. Go through them each time, whatever the change is.

1. **Facts.** Write down what is now true, in one place under `Atlas/`. Remove what stopped being true.
2. **Access.** Decide who and what may reach it. Keep keys in your computer's keychain, never in a file.
3. **Skills.** Start from `x_System/Skills/_template.md`. Search for a skill to extend before you write a new one.
4. **Rules.** Add a rule only for something that must hold everywhere. Edit `x_System/Assistant/bootstrap/rules.yaml`, then run `build.py` beside it.
5. **Schedules.** Decide what now runs on its own, what stops, and who notices when it breaks.
6. **Proof.** Run it once and look at the real result.

## How it applies

| What changed | Look hardest at |
|---|---|
| New product or brand | Its facts and claims, who it is for, words you never use, which content, sales and support skills need to know it |
| Product launch | The date and what is public before it, one owner per channel, a check of every live page, a list of what to undo |
| New app or service | What it replaces, the narrowest access that works, a read test before any write, the skills that name the old tool |
| Moving from one tool to another | Export first, run both for a short time, compare counts, change every skill that names the old one, then close it |
| New computer or server | Give it its own access to the shared repository, run `join` on it, then choose its jobs with `.harness/bin/harness schedules --enable <job> --on <name>`. See `Atlas/Reference/Network and Fleet.md` |
| New person | What they own, what they may approve, which agents write to them |
| Something shut down | Its schedules first, then skills, rules and keys. Search for the name until nothing is left |

## Every week

Ask your agent: "What changed in the company this week that the system does not know yet?"
