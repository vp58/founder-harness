---
name: gws-auth
description: Check and explain Google sign-in problems for the scripts that read Gmail, Calendar and Drive. Use when a Google command fails, returns the wrong account, or says a permission is missing. It never signs in for the owner.
version: 3.0
allowed-tools: Read, Bash
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Google sign-in for the scripts

Only for owners who set up Google with `x_System/Skills/_setup_guides/google-workspace.md`. The connected Google tools in Claude or ChatGPT have their own sign-in, which the owner manages in that app.

## How it works

- Every script goes through `x_System/Scripts/gws-acct <work|personal> ...`. You always name the account. Nothing guesses it.
- Each slot belongs to one address, set in `owner.yaml`. A slot with no address is not set up, and that is not a fault.
- The sign-in is kept in the key store: the Keychain on a Mac. The wrapper checks that Google returns the expected address before it hands anything back.
- Only listed routes work. A route that is not listed fails with `route_not_reviewed`. That is a limit of the wrapper, not a missing permission.

## Check one account

```bash
x_System/Skills/utilities/gws-auth/scripts/preflight.sh --work
x_System/Skills/utilities/gws-auth/scripts/preflight.sh --personal
```

Check only the accounts the owner uses. Exit 0 means Google answered with the right address. Exit 78 means the check could not be completed.

| Status | Meaning | Next step |
|---|---|---|
| `OK` | Right account, Gmail answers | Go on. Other Google products are not proven by this |
| `CREDENTIAL_UNAVAILABLE` | The sign-in is missing, ended or cannot be read now | Owner signs in again |
| `PROVISIONING_HOLD` | This slot was never set up | Ask whether they want it. Do not call it broken |
| `SCOPE_UNVERIFIED` | The owner did not allow this | See below |
| `WRONG_USER` | Google returned a different address | Stop. Fix `owner.yaml` or sign in with the right account |
| `API_UNAVAILABLE` | Google did not do it. The word in brackets says why: `google_api_not_enabled` means the Gmail API is off in the owner's Google project | For that one, the owner turns it on at https://console.cloud.google.com/apis/library. Else try once more later |
| `UNKNOWN` | No clear answer, or it timed out | Try once more later, then report it as unknown |

A problem with one account never stops work on the other.

## Missing permission

`python3 x_System/Scripts/google_scope_preflight.py` shows what each account allows. The owner chose that when they signed in, and reading is the default. `owner_did_not_allow_this` is therefore a choice, not a fault. Say what the work needs in one line, and what allowing it means. Never press for more than the work in hand needs.

## Signing in again

Only the owner does this, in Terminal:

```bash
python3 x_System/Scripts/google-setup/setup.py work
```

Tell them which address to choose and that a browser opens. It asks for the same access as last time; `--allow drafts sort calendar files` adds to it, `--read-only` takes it back to reading. Never run it from an agent, a schedule or a retry.

If the sign-in ends every seven days, the Google app is still marked "Testing". The setup guide says how to change that.

## Report

Say which account, which step failed, the exact short reason, what has stopped because of it, and the one command the owner runs.
