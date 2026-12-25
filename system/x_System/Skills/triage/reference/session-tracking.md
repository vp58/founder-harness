# Session Tracking (Claim-Based Dedup)

Concurrent-safe triage session tracking. Each session gets its own JSON file so there are no write conflicts. Sessions read all files to build a "claimed" set, preventing duplicate work.

**Directory:** `x_System/Assistant/triage/sessions/`. Make it on the first run.

**In a preview:** read the session files, but do not create, change or delete any, and claim nothing.

## Session file: `sessions/{session-id}.json`

```json
{
  "id": "triage-2026-03-01-am-1",
  "started": "2026-03-01T09:15:00",
  "status": "active",
  "channels": ["email", "slack"],
  "claimed": {
    "19ca30bb": {
      "channel": "email-work",
      "from": "someone@example.com",
      "subject": "Re: Meeting",
      "claimed_at": "2026-03-01T09:16:00",
      "action": null
    }
  },
  "completed_at": null
}
```

## Flow

1. **Session start**: Create `sessions/{session-id}.json` with `status: "active"`, empty `claimed` map.
2. **Build skip set**: Read all `sessions/*.json` files. Collect every ID another `active` session has claimed, and from sessions `completed` within the last 24h only the IDs whose `action` is filled in. Exclude items from `abandoned` sessions (see stale detection). This union is the skip set. An item nobody acted on is shown again.
3. **Claim-on-sight**: When fetching items from any channel, immediately write them to own session file as claimed (`action: null`) BEFORE presenting to the user. This is the key: claim early, not at session close.
4. **After actioning**: Update the item's `action` field in own session file (e.g., `"archived"`, `"task-created"`, `"drafted"`, `"snoozed"`).
5. **Session close**: Take out every claimed item whose `action` is still `null`, so the next session shows it. Set `status: "completed"`, write `completed_at` timestamp. Generate/append to daily log `YYYY-MM-DD.md` from session data (human-readable summary, same format as before).
6. **Stale detection**: On session start, any session file with `status: "active"` and `started` older than 3 hours is treated as `abandoned`. Its claimed items are released (still visible in the file but other sessions can re-claim them).
7. **Cleanup**: On session start, delete any session files older than 48 hours.

## Claim-on-sight protocol

When fetching items from any channel (email, slack, etc.), immediately write each item to the session file's `claimed` map with `action: null` BEFORE presenting it to the user. This ensures concurrent sessions see the claim and skip the item. After actioning, update the `action` field. Format per item:

```json
"{item-id}": {
  "channel": "email-work",
  "from": "sender@example.com",
  "subject": "Subject line or summary",
  "claimed_at": "ISO timestamp",
  "action": null
}
```

Write the updated session file after each batch of claims (per channel fetch) and after each action.

## Verification layer

Session tracking is advisory. Channel skills still verify against real sources:
- **Email**: checks that the message is still in the inbox, and whether the owner already answered it
- **Slack**: checks full thread for the owner's replies
- **Tasks**: checks frontmatter status

Belt-and-suspenders: session tracking prevents ~90% of duplicate presentations, real-source checks catch the rest.

## Daily Log

The daily log `x_System/Assistant/triage/YYYY-MM-DD.md` is still generated but is now assembled from session JSON files at close rather than appended to during the session. It serves as a human-readable audit trail. The session files are the dedup mechanism.

## Session ID format

`triage-YYYY-MM-DD-{am|pm}-{N}` where am/pm is based on current time (before/after 2pm) and N is a counter (1, 2, 3...) to allow multiple sessions in the same half-day.

## Initialization steps

1. **Cleanup old sessions**: Read all files in `x_System/Assistant/triage/sessions/`. Delete any with `started` older than 48 hours.
2. **Stale detection**: Any remaining session file with `status: "active"` and `started` older than 3 hours: treat as `abandoned`. Its claimed items are released (other sessions can re-claim them).
3. **Build skip set**: Collect the item IDs claimed by other sessions that are `active` (and not abandoned), and from sessions `completed` within the last 24 hours only those whose `action` is filled in. This is the skip set. During processing, skip any item whose ID appears in this set.
4. **Create session file**: Write `sessions/{session-id}.json` with `status: "active"`, current timestamp, empty `claimed` map, and the channels being processed.
5. **Read daily log context**: If `x_System/Assistant/triage/YYYY-MM-DD.md` exists, read its Context Notes for session-specific decisions (e.g. "billing already done").
