---
name: credential-access
description: The rules for reading, storing, replacing and fixing any password, API key, token or sign-in. One reader, one named list of credentials agents may read, no prompts, and no fallback to a password manager, a browser or a file. Read before touching a credential, setting up an integration, or reporting that one is missing.
user-invocable: false
allowed-tools: Read, Bash
version: 3.0
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Credential Access

A leaked key can be used by anyone, at once, and you often find out late. A surprise password prompt is nearly as bad: it teaches the owner to approve things they did not start. So there is one way in, and it never asks.

## The rules

1. **Read with one tool.** `x_System/Scripts/get-secret.sh <name>`. Never call `security`, a password manager or a browser directly.
2. **Only listed names.** Agents can read the names in `x_System/Scripts/secret-names.txt`. The owner decides what goes on that list. Removing a line cuts off access without deleting the credential.
3. **Never show a value.** Not in chat, a log, a note, a command line, an environment dump or an error message. Pipe it straight into the program that needs it.
4. **Never write a value to a file.** No `.env`, no temporary file, no script.
5. **Never cause a prompt.** No Keychain unlock, Touch ID, password-manager approval or browser sign-in from an agent, a schedule, a test or a retry. If one appears, stop the command that caused it and tell the owner.
6. **No quiet detours.** A failed read is reported. It is never a reason to try another account, another computer, a password manager or an old copy.
7. **Never lower protection for convenience.** Disk encryption, screen lock and access lists stay as they are. After a restart, jobs wait until the owner has unlocked the computer.

## Read a credential

```bash
x_System/Scripts/get-secret.sh <name> | some-program --token-stdin
```

| Exit code | Meaning | What to do |
|---|---|---|
| 0 | Found | Use it, do not print it |
| 1 | On the list, not stored | Ask the owner to store it (below) |
| 64 | The command was typed wrongly | Fix the command |
| 65 | Not on the list | Ask the owner whether agents may read it |
| 69 | This computer has no Keychain | See "A computer without a Keychain" in `Atlas/Reference/Secrets Management.md` |
| 75 | The key store is locked, refused, or did not answer. The key may well be there | Report which of these the message says. Wait until the owner has unlocked the computer or given access. Do not retry in a loop |

"Locked", "denied", "not listed" and "not stored" are four different answers. Report the one you got. Never turn an error into "it does not exist".

To check that a credential works without seeing it, make one small read-only call to the service and report only success or the service's error.

## Store or replace a credential

The owner does this, in Terminal. It asks for the value at a hidden prompt.

```bash
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents <name>
```

`--allow-agents` also puts the name on the list. Leave it out for something agents must not read.

Give the owner: the exact command, the exact name, the page where the key is made, the account to be signed in with, and the smallest set of permissions the job needs with a plain reason for each. Never ask them to paste a key into chat. If they do paste one, tell them to replace it, because chat history keeps it.

Afterwards, read it back through `get-secret.sh`, make one read-only call to the service, and say which of the two worked.

## When something stops working

1. Read the exact error and exit code.
2. Find out how it worked last time: which job, which computer, which name.
3. Test the credential with one read-only call. This separates "the key is gone" from "the service refused it" and "the network failed".
4. Ended or revoked: ask the owner to make a new one and store it under the same name.
5. Report in the conversation: what failed, what has stopped because of it, the one step the owner takes, and what you will do next.

## Sign-ins

- Name the exact account whenever the owner has to sign in. "Sign in" on its own is not an instruction.
- Google: `x_System/Skills/_setup_guides/google-workspace.md`. Microsoft 365: `x_System/Skills/_setup_guides/microsoft-365.md`. The owner runs the sign-in command, not the agent.
- Never copy cookies or session tokens out of a signed-in browser.
- Text-message codes are the owner's. Stop and ask them to enter the code.

## Several computers

Each computer keeps its own credentials. Store the value on each one that needs it. Never copy a Keychain, forward a credential over the network, or let a less trusted computer sign in to a more trusted one.

## Check yourself

`evals/cases.json` holds the situations this skill must get right and `evals/rubric.json` says how to judge an answer. Rerun them after changing this file.
