---
name: slack-file-download-workaround
description: Get a Slack file attachment that the Slack connector or API cannot open (file_not_found, files.info errors, empty slack_read_file), usually a Slack Connect or externally shared file. Runs Claude Code (and, if the owner turns it on and approves, Codex with computer control in parallel), asks the owner to sign in to Slack if needed, never bypasses any local security hook, verifies the local file, and uploads or shares it (for example to Google Drive, if you use it) only with the owner's approval.
user-invocable: true
allowed-tools: Read, Bash
argument-hint: "<Slack permalink or file ID>"
version: 1.1
last_updated: 2026-12-22
---

# Slack File Download Workaround

Use when a Slack attachment (CSV, PDF, sheet, image) is needed but the structured path fails: Slack MCP `slack_read_file` or `files.info` returns `file_not_found`, a permission error, or no content. Most often the file was posted by an external user in a Slack Connect channel, so our token cannot see it.

## Dependencies

- `x_System/Skills/utilities/api/slack-api/SKILL.md`: structured read path (try first).
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md`: Drive upload and sharing.
- `x_System/Skills/security/credential-access/SKILL.md`: credential rules (no token piping, no prompts).

## Steps

1. **Confirm the structured path failed.** Try Slack MCP `slack_read_file` and the direct API (`files.info`, `conversations.history` attachments) once each. Record the exact error text. If either works, stop here and use it.
2. **Launch enabled and approved fallbacks in parallel**, not one after the other:
   - **(a) Claude Code**: `claude -p` with the permalink, file ID, and a target path. Ask it to fetch the file through the Slack desktop app download folder or an approved Slack API helper.
   - **(b) Codex with computer control** (if you use Codex, and only with the owner's approval): open the message in the Slack app or browser and click download. Use the guarded runner: `x_System/Assistant/router/legacy_worker.py codex slack-file-download exec "<task>"` (exit 78 means the allowance is used up: stop, never bare `codex exec`). `codex exec` does NOT accept `--full-auto`; passing it fails with a flag error.
   Computer control is off until the owner turns it on (CLAUDE.md Computer Control rule); use it only with the owner's approval and only after the API path has been tried and failed.
3. **If Slack sign-in is needed**, ask the owner to sign in to Slack directly. Name the relevant Slack account and workspace (from USER.md or the message link). Never touch cookies or copy sessions.
4. **Never bypass any local security hook.** A security hook (such as `security-validator.sh`) may block piping Slack tokens into `curl`. If Claude Code is blocked by it, that route is closed: do not rename, encode, split, or rewrite the command to get past it. Report the block, and use the Codex route only if the owner has enabled and approved it.
5. **Verify the file** once local: exists, non-zero, expected size and type, opens (for CSV, read the header and row count).
6. **Upload to Google Drive** (work account), share with `assistant@product.example`, and report the Drive link with the source Slack permalink. Do not commit the file to git.
7. **Follow up** on every launched job (Task Follow-up rule), including the ones that failed.

## Reference case

Example: a fictional sample-inventory.csv attachment in a Slack Connect test channel. If the connector returns `file_not_found`, check authentication and use an authorized download path. Preserve all sandbox and approval controls.

## Failure modes

| Symptom | Cause | Action |
|---|---|---|
| `file_not_found` from connector | Slack Connect or external file | Steps 2 to 6 |
| `error: unexpected argument '--full-auto'` | `codex exec` flag | Remove the unsupported flag and preserve sandbox and approval controls |
| Hook block on `curl` with token | `security-validator.sh` | Stop that route, report it |
| Slack sign-in screen | Bot computer not signed in | Step 3 |
