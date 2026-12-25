# Gmail Inbox Configuration

## Gmail - Personal (you@personal.example)

Access: `x_System/Scripts/gws-acct personal`
Skill reference: `x_System/Skills/utilities/api/gmail-api/SKILL.md`
Daily brief source label: `Gmail (personal)`

```bash
# Use personal account
x_System/Scripts/gws-acct personal gmail ...
```

## Gmail - YourCompany (you@company.example)

Access: `x_System/Scripts/gws-acct work`
Skill reference: `x_System/Skills/utilities/api/gmail-api/SKILL.md`
Daily brief source label: `Gmail (YourCompany)`

```bash
# Use work account
x_System/Scripts/gws-acct work gmail ...
```

## Fetch All Inbox Messages (inbox zero)

```bash
# List inbox messages (paginate with --page-all for full inbox)
x_System/Scripts/gws-acct work gmail users messages list --params '{"userId": "me", "q": "is:inbox", "maxResults": 100}' --page-all
```

## Get Message Details

```bash
x_System/Scripts/gws-acct work gmail users messages get --params '{"userId": "me", "id": "MESSAGE_ID", "format": "full"}'

# Metadata only (faster)
x_System/Scripts/gws-acct work gmail users messages get --params '{"userId": "me", "id": "MESSAGE_ID", "format": "metadata", "metadataHeaders": ["Subject", "From", "Date", "Message-ID"]}'
```

## Apply Labels

```bash
# Add label
x_System/Scripts/gws-acct work gmail users messages modify --params '{"userId": "me", "id": "MESSAGE_ID"}' --json '{"addLabelIds": ["LABEL_ID"]}'

# Archive: remove INBOX, UNREAD, and all CATEGORY labels
x_System/Scripts/gws-acct work gmail users messages modify --params '{"userId": "me", "id": "MESSAGE_ID"}' --json '{"removeLabelIds": ["INBOX", "UNREAD", "CATEGORY_UPDATES", "CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_FORUMS", "CATEGORY_PERSONAL"]}'

# Mark as read
x_System/Scripts/gws-acct work gmail users messages modify --params '{"userId": "me", "id": "MESSAGE_ID"}' --json '{"removeLabelIds": ["UNREAD"]}'

# Bulk archive: apply to every message in a thread atomically (preferred when triaging by thread)
x_System/Scripts/gws-acct work gmail users threads modify --params '{"userId": "me", "id": "THREAD_ID"}' --json '{"addLabelIds": ["LABEL_ID"], "removeLabelIds": ["INBOX","UNREAD","CATEGORY_PROMOTIONS","CATEGORY_SOCIAL","CATEGORY_UPDATES","CATEGORY_FORUMS","CATEGORY_PERSONAL"]}'
```

**Anti-pattern (will silently fail every call):** never put `addLabelIds` or `removeLabelIds` in `--params`. They are body fields and must go in `--json`; the `--params` JSON only carries path/query (`userId`, `id`). The Gmail API returns `Invalid label: ["Label_NNNN"]` when body fields leak into the URL.

## Drafts

```bash
# List drafts
x_System/Scripts/gws-acct work gmail users drafts list --params '{"userId": "me"}'

# Get a draft
x_System/Scripts/gws-acct work gmail users drafts get --params '{"userId": "me", "id": "DRAFT_ID", "format": "full"}'
```

## Reply

Write a draft in the same conversation. The owner reads it and sends it:

```bash
python3 x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py --account work --from you@company.example --to person@example.com \
  --subject "Re: ..." --body-file reply.txt --thread-id THREAD_ID --in-reply-to-message-id MESSAGE_ID
```

## Triage Labels

Create these on first run if they don't exist:
- `triage/reviewed` - seen, no action needed
- `triage/has-task` - Obsidian task created from this email
- `triage/snoozed` - deferred, will resurface
- `triage/quarantine` - flagged for archival (7-day staging)
- `triage/newsletter` - identified newsletter
- `triage/draft-pending` - draft reply created, awaiting send

## Label Setup

```bash
# List all labels to check existing
x_System/Scripts/gws-acct work gmail users labels list --params '{"userId": "me"}'

# Create a label
x_System/Scripts/gws-acct work gmail users labels create --params '{"userId": "me"}' --json '{"name": "triage/reviewed", "labelListVisibility": "labelShow", "messageListVisibility": "show"}'
```

[[Work]]
