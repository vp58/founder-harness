---
name: launch-playbook
description: The Launch Playbook for every launch you run, any product, category or type (product, feature, relaunch, content, partnership, marketplace listing, fundraising, event). Picks the tier (small, medium, large) from the stakes, opens a per-launch project document and shared company folder, then runs the T-minus phases, the standard plays, the day-of runbook, the reinforce window, metrics and a retro. Keep the playbook in company-controlled shared storage, such as a Google Doc in the YourProduct Shared Drive. This skill provides the pointer and agent procedure. Use when the owner says "launch", "launch playbook", "we're launching X", "soft launch", "hard launch", "relaunch", "announce", "small/medium/large launch", or when any launch needs a plan, checklist, project file or retro.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
deps: [automations/launch-ticker, thinking/principle-first, utilities/api/google-drive-api]
version: 2.0
last_updated: 2026-12-04
exportable: false
---

# Launch Playbook (pointer)

## Where this lives, and why

The playbook, every launch project and every tracker are company work. The company must be able to find, edit and keep them if any one person's account, site or vault goes away, and teammates must reach them without asking the owner for a link. Keep the authoritative copies in company-controlled shared storage accessible to the appropriate teammates. This vault note is a pointer for agents only. Keep all launch content in the shared documents. Never publish launch material on a personal site or keep the only copy in a private vault or personal drive.

## Canonical Docs (YourProduct Shared Drive > 03 Launches)

- **Launch Playbook**: tiers, principles, phases, standard plays, day-of runbook, metrics, retro. Appendices hold launch types, the research base and review notes.
- **Launches Index**: every launch with tier, date, status, project Doc and Drive folder.
- **Launch Project Template**: copy it into a new launch's Drive folder.
- **Per-launch project Docs:** listed in the Launches Index. YourProduct launches sit in the YourProduct Shared Drive > 03 Launches. YourCompany launches sit in the Marketing Shared Drive > 03 Launches.

## Agent procedure

1. Read the current Playbook Doc before any launch work: `python3 x_System/Skills/utilities/api/google-drive-api/scripts/export_file.py` on the Playbook Doc id (text or markdown export). Never work from a cached copy.
2. Change the playbook by editing the Doc (Docs API through `x_System/Scripts/gws-acct work`), then add one dated line to its Change history section. Never fork content back into the vault.
3. New launch: copy the template Doc into a new folder in the owning product's Shared Drive, share it to company.example (domain reader, no notification), and add a row to the Launches Index Doc and to the machine table in `Efforts/Launches/Launches Index.md`.
4. Running log lines, decisions and tracker updates go into the launch's project Doc, not a vault note.
5. If the team uses a shared agent-skills repository, submit the shared version as a pull request with the designated reviewer. Never merge it.

