---
name: batch-content-publish
description: Cron-invoked auto-publisher for the content queue. Reads _queue.json, finds due slots, and publishes to LinkedIn, X, and owner-blog without manual intervention.
argument-hint: (no arguments - invoked by cron or manually as /batch-content-publish)
user-invocable: true
allowed-tools: Read, Write, Edit, Bash
deps:
  - utilities/api/blotato-api
  - utilities/api/discord-api
  - personal/daily-content-written
version: 1.2
last_updated: 2026-12-22
exportable: true
---

# Skill: Batch Content Publisher

Cron-invoked auto-publisher. Reads the content queue and publishes any slots that are due.

## When to Use

- Invoked automatically by cron at 8:55 AM daily
- Can be triggered manually: `/batch-content-publish`
- Also called as part of the batch approval flow in `daily-content-written`

## Queue File

`x_System/Skills/personal/daily-content-written/_queue.json`

## Execution Flow

### Step 1: Read queue

Load `_queue.json`. Find all slots where:
- `status: approved`
- `scheduled_at` is before (current UTC time + 10 minutes)

If no due slots: exit silently. Post to Discord `#content` only if explicitly invoked by the owner (not cron).

### Step 2: For each due slot (sequential, not parallel)

#### 2a. Pre-publish validation

Before posting, verify:
- LinkedIn working doc exists and has final post copy
- Tweet working doc exists
- AL post file exists in the repo
- The texts, picture, article, accounts and time are exactly the ones the owner approved (`approved_content`). The account and the picture are looked at once more right before each post. If not, the slot goes back to `pending_review` and the owner is told.

If any check fails: mark slot `status: failed`, post error to Discord `#errors` with a mention of the owner, continue to next slot.

#### 2b. Publish to LinkedIn

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --platform linkedin \
  --text "[post copy from working doc]"
```

LinkedIn is text only: never pass `--media`, even when an older slot still carries `linkedin_image_url`. `post.py` refuses it. X keeps its image.

Capture `publicUrl`. If it fails or no answer comes, do not send it again: it may be there already. The owner is told to look at the account first.

#### 2c. Publish to X/Twitter

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --platform twitter \
  --text "[tweet copy from working doc]" \
  --media "[tweet_image_url from queue slot]"
```

Capture `publicUrl`. If it fails or no answer comes, do not send it again: it may be there already. The owner is told to look at the account first.

#### 2d. Publish to owner-blog

```bash
cd <PATH_TO_BLOG_REPO>
git add src/content/posts/[slug].md public/images/posts/[slug].png
git commit -m "Scheduled post: [idea_title]"
git push origin main
npm run deploy:cf-workers
```

Verify live at `https://blog.example/posts/[slug]`. If fails, retry deploy once.

#### 2e. Update queue slot

```json
{
  "status": "published",
  "published_at": "[UTC timestamp]",
  "published_urls": {
    "linkedin": "[captured URL]",
    "twitter": "[captured URL]",
    "owner-blog": "https://blog.example/posts/[slug]"
  }
}
```

Write back to `_queue.json`.

#### 2f. Update content ideas master

For every verified live destination, call `x_System/Skills/content/scripts/record_publication.py`. The queue slot must contain `idea_id`. The recorder moves the idea to Published, preserves all destination URLs, validates the host, and reads the receipt back. A publish with failed ledger writeback is `partial_publish`, never full success.

#### 2g. Discord notifications

Post to `#review` (`<REVIEW_CHANNEL_CHANNEL_ID>`) with mention:

```bash
python3 x_System/Scripts/notify.py \
  --channel <REVIEW_CHANNEL_CHANNEL_ID> \
  --message "Published today's post: \"[idea_title]\"\nLinkedIn: [url]\nX: [url]\nowner-blog: [url]" \
  --mention-owner
```

Post to `#content` (`<CONTENT_CHANNEL_ID>`):

```bash
python3 x_System/Scripts/notify.py \
  --channel <CONTENT_CHANNEL_ID> \
  --message "PUBLISHED: \"[idea_title]\" - [date]\nLinkedIn: [url]\nX: [url]\nowner-blog: [url]"
```

### Step 3: Summary

After processing all due slots:

```
Batch publish complete. N/N slots published successfully.
```

If any failures: list them by slot_id and reason.

## Failure Handling

| Failure | Action |
|---------|--------|
| Pre-publish validation fails | Mark slot failed, post error to #errors, continue |
| LinkedIn publish fails | Mark slot failed, post error to #errors, continue |
| X publish fails | Mark slot status partial_publish (LinkedIn done), post error, continue |
| A post was stopped before it was sent (picture or account changed, or could not be read) | Mark partial_publish with `not_sent`. Put it right, show the slot again and record the new yes: only the missing post goes out |
| No answer after sending | Mark partial_publish. Nobody can tell whether it is live, so it is never sent again. Look at the account |
| AL deploy fails after retry | Mark slot status partial_publish, post error, continue |
| Queue file unreadable | STOP. Post critical error to #errors. |

## Cron Setup (primary server)

The job runs via launchd, not crontab: `com.harness.batch-content-publish` fires daily at 08:55 local on the primary server, running `run.py` with output to `/tmp/batch-content-publish.log`.

To inspect or reload:
```bash
plutil -p ~/Library/LaunchAgents/com.harness.batch-content-publish.plist
launchctl load -w ~/Library/LaunchAgents/com.harness.batch-content-publish.plist
```

## Safety

- NEVER publish without `status: approved` on the slot
- Approval belongs to the finished texts, picture, article, accounts and time: show them with `run.py --approve <slot_id> --dry-run`, which prints a mark. After the owner said yes to that in chat, run `run.py --approve <slot_id> --expect <mark>`. It refuses anything that changed since it was shown. Never run it without that yes, and never write `approved_content` by hand.
- `--dry-run` is byte-preserving: it never saves queue state, updates the ledger, sends notifications, deploys, or publishes.
- Always do pre-publish validation before posting
- Log all actions to `/tmp/batch-content-publish.log`
- Post every publish to Discord (never silent)

[[Work]]
