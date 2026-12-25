# Connect Gmail, Calendar and Drive

Inbox triage, call prep and the daily brief all start here.

## Quickest way: about two minutes

If this account holds patient, client or other protected information, first check that your privacy rules and your agreement with the AI provider allow it. If not, connect an account without that information.

1. Open https://claude.ai/settings/connectors and connect Gmail, Google Calendar and Google Drive with the account you work from. Do the same in ChatGPT if you use Codex.
2. Start your agent again in your system folder.
3. Say: "List the subjects of my last five emails. Change nothing."

If you see your own subjects, you are connected. Then say: "Triage my inbox and show me only what needs me."

This covers reading, searching and drafting while you are at the computer.

## For scheduled jobs and the scripts

Jobs that run while you are away call Google through the scripts in `x_System/Skills/utilities/api/`. Such a job also needs `--allow-commands` when you turn it on, or the scripts are blocked. They need a Google sign-in of your own. It takes about 15 minutes, on a Mac or on Linux. Google lets a tool sign in only when it has an app identity, called an OAuth client. You make your own, so nobody else holds access to your mail.

### 1. Create your own OAuth client

1. Make a project at https://console.cloud.google.com/projectcreate.
2. In that project, turn on the Gmail, Calendar, Drive, Docs, Sheets and Slides APIs at https://console.cloud.google.com/apis/library.
3. Google asks about the app itself before it makes a client. At https://console.cloud.google.com/auth/overview choose **Get started**, give it any name and your own address, and choose the audience:
   - **A Google Workspace account** (your own company domain): choose **Internal**. Sign-ins last, and there is no warning page.
   - **A plain Gmail account**: only **External** is offered. Afterwards open https://console.cloud.google.com/auth/audience and choose **Publish app**. Left in "Testing", Google ends each sign-in after 7 days and your jobs stop every week. Publishing lists it nowhere: only someone who holds your client file could use it.
4. At https://console.cloud.google.com/auth/clients create a client of type **Desktop app** and download its JSON file.

Leave the file in Downloads. Keep it out of this folder and out of chat.

### 2. Check your address

Your address comes from `owner.yaml`. If you have not set it yet, run `.harness/bin/harness owner work_email=<your address>`, or `personal_email=` for the second account.

### 3. Sign in

The first command only looks. The second is yours to run, in Terminal. It opens Google in your browser. Agents never run it. They stop and tell you when a sign-in has ended. Put the name of your own downloaded file in both.

```bash
python3 x_System/Scripts/google-setup/setup.py work --client ~/Downloads/client_secret.json --check
python3 x_System/Scripts/google-setup/setup.py work --client ~/Downloads/client_secret.json
```

With a plain Gmail account Google shows "Google hasn't verified this app". The app is your own, so choose **Advanced**, then **Go to** the name you gave it.

For a second account write `personal` instead of `work`.

That allows reading only. To let the scripts do more, name it: `--allow drafts`, `sort`, `calendar` or `files`. `x_System/Scripts/google-setup/README.md` says what each one means. When it is done, delete the downloaded file: your key store now holds what was in it, and signing in again does not need it.

### 4. Check it works

```bash
x_System/Scripts/gws-acct work gmail users getProfile --params '{"userId":"me"}'
```

Your own address in the answer means it works.

### 5. Before you share a file with someone outside

A file you share through `share_gate.py`, or attach to a draft with `--attachment`, is searched for keys and passwords first. A file you attach by hand in Gmail or share by hand in Drive is not. The search needs two free programs: gitleaks, and poppler to read PDFs. On a Mac: `brew install gitleaks poppler`. On Linux: `sudo apt install poppler-utils`, and gitleaks from https://github.com/gitleaks/gitleaks/releases. Until they are there, a share stops and says so, and a draft is saved with a warning that its file was not fully searched. Scans, pictures, and any PDF, Office or Google file with a picture in it, such as a logo, can never be searched in full, so they stop too. Look at those yourself, and share them by hand.

## If it fails

- **"Access blocked"**: your Workspace admin has to allow the app, or, while the app is in "Testing", add yourself as a test user at https://console.cloud.google.com/auth/audience.
- **Works, then stops after a week**: an app left in "Testing" signs you out every 7 days. Change it at https://console.cloud.google.com/auth/audience: "Internal" for a Workspace account, **Publish app** for a plain Gmail one. Then sign in once more.
- **`google_api_not_enabled`**: one of the APIs in step 1.2 is still off. Turn it on and wait a few minutes.
- **Wrong inbox**: sign out of the connector and connect again with the right account.
