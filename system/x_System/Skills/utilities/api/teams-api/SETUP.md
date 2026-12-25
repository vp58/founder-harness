# Connect Microsoft Teams

For owners whose team talks in Microsoft Teams. It needs a company Microsoft 365 account, a Mac or a Linux computer with a key store, and about 15 minutes. It costs nothing: reading as yourself has no charge per message.

If your chats hold patient, client or other protected information, first check that your privacy rules and your agreement with the AI provider allow an agent to read them.

## 1. Register your own app

You register a small app with Microsoft, so nobody else holds access to your chats. If you did this for Outlook, you can use the same app and go to part 5.

1. Sign in at https://entra.microsoft.com with your work account. If it does not let you register an app, send this page to your Microsoft admin.
2. Go to **Entra ID**, **App registrations**, **New registration**. Give it a name you will recognise and pick **Single tenant only**. A tenant is your company's own space at Microsoft.
3. Select **Register**. On the **Overview** page, copy the **Application (client) ID** and the **Directory (tenant) ID**. Neither is a secret.
4. Open **Authentication**, set **Allow public client flows** to **Yes** and save. Do not make a client secret: you do not need one.
5. Open **API permissions**, **Add a permission**, **Microsoft Graph**, **Delegated permissions**. Tick the ones in the table below. Delegated means the app sees only what you can see.
6. An admin then selects **Grant admin consent**. Reading channel messages always needs this.

| Microsoft calls it | Why it is needed |
|---|---|
| `User.Read` | To show which account is signed in |
| `Team.ReadBasic.All`, `Channel.ReadBasic.All` | To list your teams and channels |
| `ChannelMessage.Read.All` | To read channel messages in your teams |
| `Chat.Read` | To read your chats. It cannot write in them |
| `offline_access` | To stay signed in |
| `ChannelMessage.Send` | Only if you want posting. Leave it out otherwise |

## 2. Sign in

This command is yours to run, in Terminal, in your system folder. It shows a web address and a short code. Open the address, enter the code and sign in.

```bash
python3 x_System/Skills/utilities/api/teams-api/scripts/graph_auth.py signin --client-id <client ID> --tenant <tenant ID>
```

Add `--posting` if you want your agent to post after your yes. Without it, posting is not possible at all.

Only enter a code that you just asked for yourself. A code that arrives by email or chat is a common trick to get into your account.

The sign-in is kept in the Keychain on a Mac, or in the key store on Linux, never in a file, and apart from your Outlook sign-in. Sign in once on each computer that needs it. Next time `signin` alone is enough; add `--posting` again if you use it.

## 3. Check it works

```bash
python3 x_System/Skills/utilities/api/teams-api/scripts/graph_auth.py status
python3 x_System/Skills/utilities/api/teams-api/scripts/list_teams.py --channels
```

Your own address and your own teams in the answer mean it works.

## If it fails

- **"Need admin approval"**: send your admin the table above and the client ID.
- **Your company blocks sign-in with a code**: many do, because the same method is used in scams. Ask your admin for an exception for this app.
- **The error mentions public client flows**: go back to step 1, part 4.
- **It worked, then stopped**: Microsoft ends a sign-in after about 90 days without use, after a password change, or when an admin says so. Run `signin` again.
- **"There is no key store on this computer"**: on Linux install `libsecret-tools` (a desktop) or set up `pass` (a server). See "A computer without a Keychain" in `Atlas/Reference/Secrets Management.md`.

To cut off access, remove the lines that start with `microsoft-teams-signin` from `.harness/secret-names.txt` on each computer where you signed in. To end it at Microsoft, delete the app you registered.
