---
name: apple-mail-api
description: Apple Mail (Mail.app) multi-account access via AppleScript. Uses existing native account authorization and automation permissions; silent readiness must be verified.
user-invocable: false
allowed-tools: Read, Bash
version: 2.2
last_updated: 2026-12-22
exportable: true
---

**Uses AppleScript (`osascript`) for Mail.app operations.** Mail manages its own account credentials; this does not eliminate token expiry, revoked authorization, Keychain access checks or automation permissions.

**Headless requirement:** preserve Mail, Contacts, synchronization and this integration on all configured hosts. Never launch Mail or AppleScript as a diagnostic if it might request authorization. Use existing passive synchronization evidence first. A successful background sync does not by itself verify AppleScript permissions or every account. No app removal, automatic unlock, broad permission grant or migration of Apple-managed credentials is required by this skill. Follow `CLAUDE.md` and the Credential Access skill for the current no-popup boundary.

**For shared voice and outreach policy, see `x_System/Skills/comms/SKILL.md`.**
**For contradiction prevention, run `x_System/Skills/comms/outbound-consistency/SKILL.md` before any draft/send/reply.**

## Accounts

| Alias | Mail.app Name | Email | Use For |
|-------|--------------|-------|---------|
| `personal` | Google | you@personal.example | Personal and non-YourCompany business |
| `work` | you@company.example | you@company.example | YourCompany ops, customers, prospects |
| `icloud` | iCloud | you@personal.example | iCloud-specific (rarely used) |
| `all` | (unified inbox) | all accounts | Default for reading/searching |

## When to Use Apple Mail vs Gmail API

**Prefer Apple Mail** (this skill) as the primary email interface:
- Uses Mail's existing account authentication; the helper does not manage a separate API token
- Access to all 3 accounts through one interface
- May continue when a separate Gmail API token is unavailable, provided Mail's own authorization remains valid

**Fall back to Gmail API** (`gmail-api` skill) when:
- You need Gmail-specific features (labels, filters, Gmail search syntax)
- You need to send: stage an Approve card (`request_approval.py --no-wait --send-operation gmail_send`)
- AppleScript is too slow for large-scale search operations

**For sending**: agents stage an Approve card and the daemon sends it through the Gmail gate (contradiction gate, dedup, QA). Never send from Apple Mail.

## Helper Script

```bash
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py <command> [--account <alias>] [args]
```

Account flag: `--account` or `-a` with values: `personal`, `work`, `icloud`, `all` (default: `all`)

Commands: `accounts`, `mailboxes`, `inbox`, `unread`, `read`, `search`, `send`, `reply`, `mark-read`, `move`, `delete`

## Read

```bash
# List recent inbox - all accounts (unified)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py inbox --limit 10

# List recent inbox - work only
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py inbox -a work --limit 10

# List recent inbox - personal Gmail only
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py inbox -a personal --limit 10

# List unread messages - all accounts
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py unread

# Read full message by index (1-based)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py read --index 1 -a work

# Read message by message ID
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py read --id "<message-id>"
```

## Search

```bash
# Search by sender (across all accounts)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search --from "sender@example.com"

# Search work inbox by subject
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search -a work --subject "invoice"

# Search personal Gmail by content
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search -a personal --content "keyword"

# Search with date filter (YYYY-MM-DD)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search --from "someone" --after 2026-03-01

# Search in specific mailbox
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search -a work --subject "test" --mailbox "Archive"

# Combine filters (AND logic)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py search -a personal --from "someone" --subject "invoice" --after 2026-01-01
```

## Send

**All sends require the owner's explicit approval of the exact draft.**

```bash
# Send from work account
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py send \
  -a work --to "recipient@example.com" \
  --subject "Subject line" --body "Message body"

# Send from personal with CC
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py send \
  -a personal --to "recipient@example.com" --cc "cc@example.com" \
  --subject "Subject" --body "Body"

# Dry run (preview without sending)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py send \
  -a work --to "recipient@example.com" \
  --subject "Subject" --body "Body" --dry-run
```

## Reply

```bash
# Reply to message by inbox index
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py reply -a work --index 1 --body "Reply text"

# Reply all
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py reply -a personal --index 1 --body "Reply text" --reply-all
```

## Mailbox Management

```bash
# List accounts
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py accounts

# List all mailboxes (all accounts)
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py mailboxes

# List mailboxes for work account
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py mailboxes -a work

# Move message to mailbox
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py move -a work --index 1 --to "Archive"

# Mark as read
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py mark-read -a personal --index 1

# Delete message
python3 x_System/Skills/utilities/api/apple-mail-api/scripts/apple_mail.py delete -a icloud --index 1
```

## Raw AppleScript (Escape Hatch)

If the helper does not cover something, tell the owner. Never write your own Mail script, because it would skip the approval check that every message needs.

## Limitations

- AppleScript search is slower than Gmail API for large mailboxes (use Gmail API for bulk operations)
- No SQLite fast-search (terminal lacks Full Disk Access to Mail's envelope index)
- Attachments: can detect presence but downloading requires additional handling
- Mail.app must be running (auto-launched by AppleScript)

## Error Recovery

| Failure | Recovery |
|---------|----------|
| Mail.app not running | AppleScript auto-launches it |
| Automation permission denied | System Settings > Privacy > Automation > enable for Terminal/iTerm |
| Message not found | Verify index/ID and account, retry |
| Send fails | Check Mail.app outbox, verify network |
