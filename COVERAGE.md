# What is in, what is out, and why

Written by the exporter on every build, counted from the files in `system/`.

**In:** 304 skills, 227 operating rules, 77 schedules, 79 hooks, 1600 files in all.

**Still to come:** 34 files have not passed the privacy check yet. Each update adds the ones that do.

## In

| Area | Files | Skills |
|---|---|---|
| Skills: RESOLVER.md | 1 |  |
| Skills: _NOT_INCLUDED.md | 1 |  |
| Skills: _drafts | 1 |  |
| Skills: _index.md | 1 |  |
| Skills: _setup_guides | 11 |  |
| Skills: _template.md | 1 |  |
| Skills: automations | 59 | 22 |
| Skills: comms | 77 | 27 |
| Skills: content | 17 | 8 |
| Skills: eli5 | 2 | 1 |
| Skills: integrate | 1 | 1 |
| Skills: log | 3 | 2 |
| Skills: marketing | 496 | 128 |
| Skills: personal | 40 | 19 |
| Skills: product-linear | 1 | 1 |
| Skills: second-brain | 4 | 2 |
| Skills: second-brain-populate | 1 | 1 |
| Skills: security | 6 | 3 |
| Skills: skill-doctor | 9 | 1 |
| Skills: skill-drafts | 1 | 1 |
| Skills: skill-finder | 2 | 1 |
| Skills: skill-update | 8 | 1 |
| Skills: skills.json | 1 |  |
| Skills: social | 2 | 1 |
| Skills: task-management | 12 | 2 |
| Skills: thinking | 6 | 5 |
| Skills: triage | 41 | 10 |
| Skills: twitter-image-gen-v2.py | 1 |  |
| Skills: utilities | 205 | 55 |
| Skills: vault-ace | 10 | 5 |
| Skills: yourcompany | 9 | 7 |
| System: Assistant | 8 |  |
| System: Assistant/agents | 13 |  |
| System: Assistant/bootstrap | 39 |  |
| System: Assistant/codex-discord-bridge | 28 |  |
| System: Assistant/codex-voice-orchestrator | 13 |  |
| System: Assistant/content | 2 |  |
| System: Assistant/conversations | 14 |  |
| System: Assistant/cx-chat-listener | 3 |  |
| System: Assistant/daily | 1 |  |
| System: Assistant/discord-gateway | 20 |  |
| System: Assistant/logs | 1 |  |
| System: Assistant/router | 15 |  |
| System: Assistant/schedules | 77 |  |
| System: Assistant/scripts | 127 |  |
| System: Assistant/state | 1 |  |
| System: Assistant/triage | 1 |  |
| System: Attachments | 1 |  |
| System: Screenshots | 1 |  |
| System: Scripts | 91 |  |
| System: Scripts/credential-reader | 2 |  |
| System: Scripts/google-setup | 3 |  |
| System: Scripts/tests | 7 |  |
| System: Templates | 6 |  |
| System: Templates/Triage Replies | 5 |  |
| Vault: .claude | 17 |  |
| Vault: .codex | 12 |  |
| Vault: .github | 4 |  |
| Vault: .obsidian | 8 |  |
| Vault: Atlas | 28 |  |
| Vault: Calendar | 1 |  |
| Vault: Efforts | 12 |  |
| Vault: Inbox | 3 |  |
| Vault: root files | 6 |  |

## Out

| Area | Why |
|---|---|
| Private records | Notes about people and companies, journals, inbox, tasks, call notes, client and company work. You get the same folders, empty. |
| Confidential matters | The author's own legal, financial, health and family matters. Skills that help you manage yours are included, with nothing filled in. |
| Credentials and accounts | Keys, tokens, sign-ins, account names. Scripts read secrets from your own keychain by name. |
| Methods that mislead people | Nothing here teaches hidden authorship, fake reviewers or ways around a platform's rules. |
| Other people's work | Linked in THIRD-PARTY.md so you get it from its author, under its license. |
| Website content and builds | The published sites themselves. The skills that plan, write and check them do ship. |
| Runtime output | Logs, drafts, ledgers, caches, results, images and video. |
| One-off files | Scripts nothing else in the system uses any more. |

## How it stays current

Each run walks the whole source system, every schedule, every computer and every code repository. Something new either ships, matches a reason above, or is flagged until someone decides.
