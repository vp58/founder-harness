# Connect Outlook mail and calendar

For owners whose email runs on Microsoft 365, Exchange or Outlook.com. Inbox triage, call prep and the daily brief all start here.

## Quickest way: the connector

If this account holds patient, client or other protected information, first check that your privacy rules and your agreement with the AI provider allow it. If not, connect an account without that information.

1. Open https://claude.ai/settings/connectors and connect Microsoft 365 with the account you work from.
2. With a work account, your Microsoft admin has to approve the connector once for the whole company. On a Claude Team or Enterprise plan, a Claude owner also has to turn it on.
3. Look at the connector's tools. It may include tools that send email. Set those to **Blocked**, or to **Always ask** if you want to approve each one.
4. Start your agent again in your system folder and say: "List the subjects of my last five emails. Change nothing."

If you see your own subjects, you are connected.

## For scheduled jobs and the script

Jobs that run while you are away use the script in `x_System/Skills/utilities/api/microsoft-365/`. It needs a sign-in of your own, a Mac or Linux computer with Python 3.10 or newer, and about 15 minutes. You register a small app with Microsoft, so nobody else holds access to your mail.

### 1. Register your own app

1. Sign in at https://entra.microsoft.com with your work account. This is where Microsoft manages sign-ins. If it does not let you register an app, send this page to your Microsoft admin.
2. Go to **Entra ID**, **App registrations**, **New registration**. Give it a name you will recognise.
3. Under **Supported account types**, pick **Single tenant only** for a work account. A tenant is your company's own space at Microsoft. For a personal Outlook.com account pick **Any Entra ID Tenant + Personal Microsoft accounts**.
4. Select **Register**. On the **Overview** page, copy the **Application (client) ID** and the **Directory (tenant) ID**. Neither is a secret.
5. Open **Authentication** and find **Allow public client flows**. Set it to **Yes** and save. This lets you sign in with a short code. You do not need a client secret, so do not make one.

### 2. Sign in

This command is yours to run, in Terminal, in your system folder. It shows a web address and a short code. Open the address, enter the code and sign in.

Work account:

```bash
python3 x_System/Skills/utilities/api/microsoft-365/scripts/ms365.py signin --client-id <client ID> --tenant <tenant ID>
```

Personal Outlook.com account:

```bash
python3 x_System/Skills/utilities/api/microsoft-365/scripts/ms365.py signin --client-id <client ID>
```

That allows reading only. To let your agent save drafts in Outlook too, add `--allow drafts`. Signing in again without it takes that away.

Only enter a code that you just asked for yourself. A code that arrives by email or chat is a common trick to get into your account.

The sign-in is kept in the Keychain on a Mac, or in the key store on Linux, never in a file. It belongs to this folder on this computer, so sign in once on each computer that needs it. The script remembers both IDs, so next time `signin` alone is enough. Agents never run this command. They stop and tell you when a sign-in has ended.

### 3. Check it works

```bash
python3 x_System/Skills/utilities/api/microsoft-365/scripts/ms365.py status
```

Your own address in the answer, and nothing listed as missing, means it works. When a permission is missing the command ends with an error that names it.

## What you are allowing

| Microsoft calls it | Why it is needed |
|---|---|
| `User.Read` | To show which account is signed in |
| `Mail.Read` | To read mail |
| `Mail.ReadWrite` | Only with `--allow drafts`, in place of `Mail.Read`: to save drafts. Microsoft has no smaller permission that can save a draft. It also covers changing and deleting mail, which this script refuses to do |
| `Calendars.Read` | To read your calendar. It cannot change it |
| `offline_access` | To stay signed in, so you do not sign in every hour |

`Mail.Send`, the permission to send email, is left out on purpose. Agents write drafts, and you press Send in Outlook.

## If it fails

- **"Need admin approval"**: your company decides which apps may read mail. Send your admin the table above and the client ID.
- **Your company blocks sign-in with a code**: many do, because the same method is used in scams. Ask your admin for an exception for this app, or use the connector.
- **The error mentions public client flows**: go back to step 1, part 5.
- **The account is not found in the tenant**: check that `--tenant` is the Directory (tenant) ID of the company you sign in with.
- **It worked, then stopped**: Microsoft ends a sign-in after a long time without use, after a password change, or when an admin says so. Run `signin` again.
- **"There is no key store on this computer"**: a Mac always has one. On Linux install `libsecret-tools` (a desktop) or set up `pass` (a server), then sign in again. "A computer without a Keychain" in `Atlas/Reference/Secrets Management.md` gives the steps. Do not keep the sign-in in a file.
- **Government or China versions of Microsoft 365**: these use other addresses, and this script does not support them.

To cut off access, remove the lines that start with `microsoft-365-signin` from `.harness/secret-names.txt` on each computer where you signed in. To end it at Microsoft, delete the app you registered.
