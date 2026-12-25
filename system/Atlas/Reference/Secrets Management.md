---
type: reference
tags: [security, credentials]
---
# Secrets Management

How agents get keys and passwords without a person typing them or a file holding them.

## The rules

1. Keep secrets in the macOS Keychain, or your own secret store. Never in a note, script, chat, environment file or git.
2. Scripts read one named secret through `x_System/Scripts/get-secret.sh <name>`. They never list what is stored.
3. Never print a secret. To check one, test that it is not empty and make one real read-only call with it.
4. A background job never causes a sign-in, password or fingerprint prompt. If a secret cannot be read, the job stops and says which one.
5. Missing, denied and locked are three different problems. Report which one happened.
6. Your password manager is the backup. It is not something a job reads while it runs.
7. If a secret is exposed, replace it. Deleting the message is not enough.

## Each computer holds its own keys

If you use more than one computer, the shared folder carries your notes, your skills and the list of key names. It never carries a key.

- Store each key again on every computer that needs it, in that computer's own secret store: `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents <name>`. Run it yourself, at that computer.
- Give a computer only the keys its own jobs use. Where the service allows it, make a separate key for each computer, so you can cancel one without stopping the rest.
- `x_System/Scripts/secret-names.txt` is shared, so a name can be listed on a computer that does not hold the key. A job there stops and says the key is not stored.
- Never copy a key between computers through the shared folder, git, email or chat.

## A computer without a Keychain

On Linux the same two scripts, `get-secret.sh` and `keychain_login_write.py`, use the key store that is there:

1. **A desktop:** `secret-tool`, from the package `libsecret-tools`. Keys go in the desktop's own key store, which opens when you sign in.
2. **A server with nobody signed in:** `pass`, the standard password store. Set it up once with your GPG key: `pass init <key id>`. A job can read a key only while the GPG key is unlocked.

With neither, both scripts stop with exit code 69 and store nothing. Work that needs no key still runs. A locked store stops with code 75 and never asks for a password.

A plain file is not a secret store, even with tight permissions.

## Know the limit

`get-secret.sh` in this package is a simple reader. Any program running as you can ask the Keychain for an item it may access. Store only what agents need, give each key the smallest permissions that do the job, and keep your most sensitive passwords out of its reach.

## Your inventory (names only, never values)

| Name | What it is for | Where the backup is | Permissions | Last checked |
|---|---|---|---|---|

## When access fails

1. Read the exact error.
2. Look up its exit code in `x_System/Skills/security/credential-access/SKILL.md`. It tells you whether the key is missing, not on the list, or locked away.
3. Fix that one item with the owner present. Never widen access to everything to fix one key.
