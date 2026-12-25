# Slack Triage Flow (Inbox / All Unreads)
<!-- Reference file for slack-api skill. Extracted from SKILL.md. -->

The primary job of Slack triage is to surface ALL unread activity across the workspace, not just DMs and mentions. This mirrors Slack's "All Unreads" / catch-up feature. Run the full inbox scan at the start of every triage session.

## API Constraint: No bulk unread endpoint

`conversations.list` does NOT return unread counts or last message timestamps. `users.counts` returns `not_allowed_token_type`. The workaround is:
- For DMs: use `priority` field to find recently active DMs
- For private + public channels: use parallel `conversations.history` calls with `oldest=<last_triage_ts>` and `limit=1` to check for activity cheaply

## Step 1: Find active DMs (1-on-1)

```python
# Get all DMs, sorted by priority (most recently active first)
all_ims = []
cursor = None
while True:
    params = {'types': 'im', 'exclude_archived': 'true', 'limit': '200'}
    if cursor:
        params['cursor'] = cursor
    r = slack_get('conversations.list', params)
    all_ims.extend(r.get('channels', []))
    cursor = r.get('response_metadata', {}).get('next_cursor', '')
    if not cursor:
        break

# Sort by priority descending (higher priority = more recently active)
all_ims.sort(key=lambda x: float(x.get('priority', 0)), reverse=True)
active_ims = all_ims[:50]  # check top 50 most recently active

# Parallel check which have messages since last_triage_ts
from concurrent.futures import ThreadPoolExecutor, as_completed

def check_channel_activity(channel_id):
    r = slack_get('conversations.history', {'channel': channel_id, 'oldest': last_triage_ts, 'limit': '1'})
    msgs = r.get('messages', [])
    return channel_id, msgs[0] if msgs else None

active_dm_ids = []
with ThreadPoolExecutor(max_workers=10) as executor:
    futures = {executor.submit(check_channel_activity, im['id']): im for im in active_ims}
    for future in as_completed(futures):
        ch_id, result = future.result()
        if result:
            active_dm_ids.append(ch_id)
```

A large workspace can have hundreds of DMs. The top 50 by priority usually covers all recently active ones.

## Step 2: Scan private channels

```python
# Get all private channels user is a member of
private_channels = []
cursor = None
while True:
    params = {'types': 'private_channel', 'exclude_archived': 'true', 'limit': '200'}
    if cursor:
        params['cursor'] = cursor
    r = slack_get('conversations.list', params)
    private_channels.extend([c for c in r.get('channels', []) if c.get('is_member')])
    cursor = r.get('response_metadata', {}).get('next_cursor', '')
    if not cursor:
        break

# Parallel scan in batches of 20, with 1.2s sleep between batches (Tier 3 rate limit)
import time

def check_channel(ch):
    r = slack_get('conversations.history', {'channel': ch['id'], 'oldest': last_triage_ts, 'limit': '1'})
    if r.get('error') or not r.get('messages'):
        return None
    return ch['id'], ch['name'], r['messages'][0].get('ts', '')

active_private = []
for i in range(0, len(private_channels), 20):
    batch = private_channels[i:i+20]
    with ThreadPoolExecutor(max_workers=20) as ex:
        for f in as_completed([ex.submit(check_channel, ch) for ch in batch]):
            result = f.result()
            if result:
                active_private.append(result)
    if i + 20 < len(private_channels):
        time.sleep(1.2)
```

Even with many private member channels, the batched scan completes in seconds.

## Step 3: Scan public channels (same pattern)

Same as Step 2 but with `types=public_channel`. This takes somewhat longer with batching.

## Step 4: Read active channels and DMs

For each active channel/DM, fetch full history since `last_triage_ts`:

```python
def read_channel_history(ch_id, limit=30):
    r = slack_get('conversations.history', {'channel': ch_id, 'oldest': last_triage_ts, 'limit': str(limit)})
    return list(reversed(r.get('messages', [])))  # oldest first
```

Read in parallel with ThreadPoolExecutor. For threads with replies, fetch with `conversations.replies`.

## Step 5: Classify and present

Group findings by priority:
- **P1 - Action required**: DMs with unanswered messages, direct @mentions, explicit questions for the owner
- **P2 - Needs awareness**: Executive channels, company alerts, account changes
- **P3 - FYI**: Team channels, product updates, automated notifications that may need a response
- **P4 - Automated/Bot**: billing and analytics bots, revenue alerts. Skim or skip.

Present items oldest-first within each priority group. Filter out messages sent BY the owner (<OWNER_USER_ID>). They already know what they sent.

**Check for already-replied (mandatory before presenting any Slack item):** Before presenting any DM or @mention as an action item, check ALL of the following. If any are true, the item is already handled. Skip it silently.
1. **Text reply in channel:** Fetch `conversations.history` after the message ts and check if the owner (<OWNER_USER_ID>) has posted any message.
2. **Thread reply:** Fetch `conversations.replies` on the message ts and check if the owner has posted in the thread.
3. **Emoji reaction:** Check the message's `reactions` field for any reaction where the owner's user ID (<OWNER_USER_ID>) appears in the `users` list. An emoji reaction counts as acknowledgement.

Never present a Slack item for action if the owner has already replied or reacted.

## Step 6: State update

After triage, update `_state.json` with new `last_triage` timestamp:

```python
import json, datetime
with open('x_System/Assistant/triage/_state.json') as f:
    state = json.load(f)
state['last_triage'] = datetime.datetime.now().isoformat()[:19]
with open('x_System/Assistant/triage/_state.json', 'w') as f:
    json.dump(state, f, indent=2)
```

## Known bot accounts

| Bot | User ID | Channel | Handling |
|-----|---------|---------|----------|
| ResearchBot | <BOT_USER_ID> | DM | Research links. Add to daily brief or R&D. |
| Card bot | <BOT_USER_ID> | DM | Charge notifications. Daily brief Payments & Billing or skip. |
| Revenue bot | bot | #revenue-feed | Daily revenue recap. P4. |
| Account-change bots | <BOT_ID> | #expansions, #contractions | ARR change alerts. P4. |
| YourCompany | <BOT_USER_ID> | DM | Task due reminders. P3. |

## Workspace stats (for planning API call budgets)

| Type | Count | Scan time |
|------|-------|-----------|
| DMs (is_im) | hundreds | Check top 50 by priority |
| Private channels | many | seconds with parallel batching |
| Public channels | many | tens of seconds with parallel batching |
