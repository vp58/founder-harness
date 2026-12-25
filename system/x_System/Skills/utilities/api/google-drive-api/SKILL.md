---
name: google-drive-api
description: Find, read, export, create and organize files in Google Drive through the owner's own Google sign-in, including shared drives. For schedules, and for anything the connected Drive tool cannot do.
user-invocable: false
allowed-tools: Read, Bash
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Google Drive

For owners who keep files in Google Drive. If theirs are in OneDrive, SharePoint, Dropbox or a folder on the computer, use that tool, and keep the rules below.

## Rules

1. **Open the file before you describe it.** A file name is not evidence. Read the document to its end and follow the links that carry the substance.
2. **Search before you create.** Look for the folder that already holds this kind of file. `routing.md` next to this page explains how to choose a place.
3. **Sharing is a one-way door.** Giving anyone access, or creating a link that works without sign-in, needs the owner's yes to the exact file, person and level.
4. **Never delete.** Move a file to the bin, or to an archive folder, only when the owner named it.
5. **"Not found" needs a complete search**: full text as well as the title, shared drives as well as My Drive, in every account the owner set up.

## Find

```bash
A=x_System/Scripts/gws-acct      # then the account: work or personal, whichever the owner set up
$A work drive files list --params '{
  "q": "(fullText contains '\''carrier contract'\'' or name contains '\''carrier contract'\'') and trashed = false",
  "corpora": "allDrives", "includeItemsFromAllDrives": true, "supportsAllDrives": true,
  "orderBy": "modifiedTime desc", "pageSize": 25,
  "fields": "nextPageToken,files(id,name,mimeType,modifiedTime,webViewLink,parents)"
}'
```

People describe a file by what is in it, so try several words. Without the three shared-drive settings, files in shared drives do not appear. If there is a `nextPageToken`, there are more results.

Files in one folder: `"q": "'\''FOLDER_ID'\'' in parents and trashed = false"` with the same settings.

## Read and export

```bash
D=x_System/Skills/utilities/api/google-drive-api/scripts
python3 $D/docs_to_md.py <doc link or id> --account work                     # Google Doc as text
python3 $D/export_file.py <link or id> out.pdf --account work                # Doc, Sheet or Slides as PDF
python3 $D/export_file.py <link or id> out.csv --mime text/csv --account work  # first sheet of a Sheet
python3 $D/export_file.py <file id> file.pdf --download --account work       # an uploaded file as it is
```

Save exports in `x_System/Attachments/<topic>/` or a temporary folder, never next to notes.

## Create and move

```bash
python3 $D/create_google_doc.py --title "Carrier comparison" --file note.md --profile work --folder FOLDER_ID
```

Read the text for leftover working notes first, such as "TBD" or a gap in brackets. The script looks for those only when the `operator-style` pack is on. Then it creates the document, reads it back, and prints the link and who can open it. Without `--folder` the file lands in the top level of My Drive, where nobody finds it. To give somebody else access, use `x_System/Scripts/share_gate.py --account work share` after the owner's yes, or `--account personal`: it looks for passwords and keys first. Opening a file to anyone with the link is something the owner does in Drive.

For a long list of moves, `apply_move_manifest.py --manifest list.json --dry-run` shows what would happen. Show the owner that list and ask before running it for real. After the yes, run it with `--approval "their words, and the date"` in place of `--dry-run`. It writes a log first, and `--undo LOG` moves everything back.

After an upload or move, check who can open the file: `$A work drive permissions list --params '{"fileId":"FILE_ID","supportsAllDrives":true}'`. Some companies give everyone access to new files automatically.

## When it fails

- `google_asset_not_found`: the file does not exist, or this account cannot see it. Google gives the same answer for both. Try the other account if there is one, then ask who owns it.
- `google_permission_denied`: name the account and the file, and ask the owner to have it shared with that address.
- `route_not_reviewed`: the wrapper does not allow that command. Use the scripts above.
- Sign-in trouble: `x_System/Skills/utilities/gws-auth/SKILL.md`.
