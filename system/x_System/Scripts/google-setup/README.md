# Sign in to Google for the scripts

`setup.py` lets scheduled jobs read your Gmail, Calendar and Drive while you are away. You run it once per account, in Terminal. The full steps, including how to get the client file from Google, are in `x_System/Skills/_setup_guides/google-workspace.md`.

```bash
python3 x_System/Scripts/google-setup/setup.py work --client ~/Downloads/client_secret.json --check
python3 x_System/Scripts/google-setup/setup.py work --client ~/Downloads/client_secret.json
```

The first command only looks. The second opens Google's own sign-in page in your browser.

## You choose what it may do

Reading is the default. Name more only if you want it:

| Add | What it allows |
|---|---|
| `--allow drafts` | Write, change and permanently delete email drafts |
| `--allow sort` | Label, archive, trash and mark mail as read |
| `--allow calendar` | Add and change calendar events |
| `--allow files` | Create, change, share and bin files in Drive, Docs, Sheets and Slides |

You can name several at once. What you name is added to what you allowed before. `--read-only` takes it back to reading.

Google has no permission that covers drafts and nothing else. The one for drafts, and the one for sorting, also let an app send. The scripts here have no way to send: `gws-headless.py` holds the list of what the general Google command can ask for. `share_gate.py`, `drive_upload.py`, `export_file.py`, `gmail_upload.py` and `download_attachment.py` call Google directly, and `share_gate.py` can share a file with someone: it asks for your approval text, but cannot check that the yes was really yours. Sending is not on the list, and guests on an event and sharing notices are refused. One thing stays possible after `--allow calendar`: changing or deleting a meeting that already has guests. Google sends them no email, but they can see it in their own calendar, so an agent asks you first.

## Where it is kept

In the Keychain on a Mac, or the key store on Linux, under `google-work-oauth-bundle` or `google-personal-oauth-bundle`. The scripts read it through `get-secret.sh`, like every other key. Any program running as you could do the same, so treat this computer as holding that access.

After the first sign-in, delete the client file you downloaded. The key store has what it held.

## To end it

Remove the app at https://myaccount.google.com/connections. That stops every script at once.
