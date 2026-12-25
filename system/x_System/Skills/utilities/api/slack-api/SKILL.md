---
name: slack-api
description: Direct Slack API access, message formatting, and Slack triage patterns. Covers sending (as the owner), reading (with attachment workaround), Slack keyword search (search Slack, find a Slack message, workspace keyword sweep via slack_search.py), formatting (Slack mrkdwn), and triage flow for DMs/mentions/channels.
user-invocable: false
allowed-tools: Read, Bash
version: 1.4
last_updated: 2026-12-22
exportable: true
---

> **Credentials note:** Credentials use the reviewed System-only, no-UI `x_System/Scripts/get-secret.sh` path, captured privately by the consumer. No plaintext, login-Keychain or 1Password runtime fallback is permitted. Metadata presence does not establish readability or Slack authorization. See [[Secrets Management]] and the Credential Access skill. The standalone health check includes a Discord notifier; diagnostics must invoke only its scoped read/auth-test functions, not its notification-bearing main routine.

**For shared voice and outreach policy, see `x_System/Skills/comms/SKILL.md`.**
**For Slack-specific draft approval, correction, and channel send rules, see `x_System/Skills/comms/slack/SKILL.md`.**
**For Slack opener, structure, and send standards, see `x_System/Skills/comms/slack/SKILL.md`.**
**For contradiction prevention and intent lock, run `x_System/Skills/comms/outbound-consistency/SKILL.md` before outbound decision messages.**

## Enforced Send Path (Mandatory)

Agents never send. They stage the message as an Approve card (`request_approval.py --no-wait --send-operation slack_post`, or `slack_update` for a correction) and the marker-watcher daemon sends it after the owner's tap. Never call `chat.postMessage` directly. The daemon sends through:

`x_System/Skills/utilities/api/slack-api/scripts/post_with_gate.py`

This wrapper requires:
- `gate-json` (outbound consistency result)
- `approval-json` (explicit user approval contract with exact text hash)
- built-in duplicate suppression (same text + same thread/channel within dedupe window)
- single-root guard (blocks accidental second root post in same channel for a short window)
- post-send integrity check with in-place correction attempt if Slack mutates/truncates content

Send is blocked unless both pass.

For corrections/edits, do not post a second message. Stage `slack_update`; the daemon uses:

`x_System/Skills/utilities/api/slack-api/scripts/update_with_gate.py`

This wrapper enforces the same gate + approval checks for `chat.update`.

### Auto-Approve Allowlist (Skips Manual Approval Gate)

Some channels exist for automated routine status posts where the calling skill defines what gets sent (publish notifications, build/deploy alerts, scheduled reports). For those channels, the per-message manual approval-json gate is wasteful: the calling skill is the approver.

Use:

`x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py`

This wrapper:
- Verifies the channel is on the allowlist at `auto-approve-channels.json` in this skill folder. Hard-fails with a clear error and the list of allowed channels if not.
- Auto-generates the approval-json (`approved=true`, `text_sha256` of the actual outgoing text, `_auto_approved=true` and `_calling_skill` from `$CALLING_SKILL` env var for audit).
- Auto-generates a PASS gate-json if `--gate-json` is omitted (allowed because the calling skill is the source of truth for content).
- Hands off to `post_with_gate.py` so duplicate suppression, single-root guard, and post-send integrity check still run.
- Cleans up the temp approval/gate files after send.

The outbound consistency gate STILL RUNS unless `--gate-json` with PASS is auto-generated. Auto-approve only bypasses the per-message text-hash approval, never the consistency check.

Allowlist file: `x_System/Skills/utilities/api/slack-api/auto-approve-channels.json`. Each entry records `id`, `name`, `purpose` (which calling skill posts to it), `added` date, and `added-by`. Add a channel only when the calling skill is the source of truth for content. Do NOT add high-traffic decision channels here; that defeats the consistency gate.

Example:

```bash
CALLING_SKILL="marketing/websites/yourcompany/blog-refresh" \
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account slack-user-token \
  --channel C0EXANJ000 \
  --text "Blog refresh published: <https://...|...>"
```

For a thread reply:

```bash
CALLING_SKILL="marketing/websites/yourcompany/blog-refresh" \
python3 x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py \
  --token-keychain-account slack-user-token \
  --channel C0EXANJ000 \
  --thread-ts 1700000000.000100 \
  --text "Refresh manifest..."
```

Every other message, including DMs to teammates and any channel not on the allowlist, is staged as an Approve card.

## Normalize Auto-Linkable Tokens BEFORE Hashing (Mandatory)

Slack auto-links bare emails and bare URLs on insert, mutating the stored text
and tripping `post_with_gate.py`'s post-send integrity check. The gate FAILS
CLOSED on these ("bare_auto_linkable_tokens"), so a fully approved send dies at
the last step (e.g. sha 2e428bc5afb6: a draft with `person@example.com`
and `person@example.com` was approved via typed token but blocked at post).

Fix: normalize the draft through the wrap helper and use the SAME wrapped text
everywhere. The approval sha authority is you (the worker): `post_with_gate.py`
compares `sha256(sent text)` to the `text_sha256` in the approval JSON you write.
So the wrap MUST happen BEFORE you compute that hash, or the sent bytes will not
match the approved sha. Wrapping downstream (in `request_approval.py` or the
gate) cannot fix it without breaking the hash or weakening the integrity gate.

```
python3 x_System/Skills/utilities/api/slack-api/scripts/wrap_auto_linkable.py < draft.txt > draft.wrapped.txt
```

Then use `draft.wrapped.txt` for ALL of: the draft you show/stage, `text_sha256`
in the approval JSON, and `--slack-text`/`--text`. The helper wraps bare emails
and http/https/mailto URLs into mrkdwn (`<mailto:person@example.com|person@example.com>`), which renders
identically in Slack and is idempotent. It deliberately does NOT wrap bare
domains (ambiguous in prose); reword those or wrap by hand. If a token is
genuinely verified-safe and must stay bare, `post_with_gate.py --ack-link-risk`
skips only the pre-check, but the post-send integrity check still runs and will
delete-and-block on a real mutation, so prefer wrapping.

## Draft Approval Sequence (Mandatory)

Before any outbound Slack send:

0. Normalize the draft through `wrap_auto_linkable.py` (above) BEFORE hashing.
1. Present the draft ONLY as its staged Approve card (`request_approval.py --no-wait --send-operation ...`), never as plain text in Discord (rule drafts-always-staged-with-approve-button; send_message.py refuses a draft body with no live card).
2. The owner's Approve tap on that card is the approval; the daemon sends the exact bytes.
3. A typed `yes send`, `send` or `approved` never fires a send by itself.
4. If the card is no longer at the bottom of the thread, void it and restage the same draft.
5. Apply this rule to `chat.postMessage` and `chat.update`, including thread replies.
6. Pick the operation type when staging:
   - new message: `--send-operation slack_post`
   - correction to a live message: `--send-operation slack_update --slack-message-ts <ts>`

## Slack search (canonical, P0)

Every Slack keyword search, in every skill, cron and worker, runs one command:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/slack_search.py --terms "project,budget,partner" --hours 48 --json [--alert-errors --label "<job>"]
```

- It tries `search.messages` first. On `missing_scope` (when search scopes are not granted, see below) it falls back to `slack_sweep.py`, which scans every conversation the owner is in over the window. That fallback is normal.
- Exit 0 = complete coverage, so "no hits" is a valid finding. Exit 1 = partial: report the `PARTIAL: N conversations not scanned` line. Exit 2 = error: report the exact error. Crons pass `--alert-errors` so 1 and 2 also post to #errors.
- `slack_read.py` has NO search command (channel-id, history, scan, thread only). Never point a search step at it.
- The Slack MCP connector (`slack_search_public_and_private`) is fine in interactive sessions, but headless workers usually do not have it loaded. Its absence is not a reason to skip search: run `slack_search.py`.
- Never write "Slack keyword search unreadable", "could not search Slack" or "token is missing the search permission". `send_message.py` refuses those claims through `x_System/Scripts/slack_search_absence_gate.py`. A tool error is a missing capability on one path, never proof of absence.

## Slack API Access

### Account

| Workspace | Posts as | Keychain account | When to use |
|-----------|----------|-------------------|-------------|
| YourCompany | owner (<your_slack_user_id>), user OAuth | `slack-user-token` | **Default for all messages.** Any message not covered by a content cron skill. |
| YourCompany | Content-YourProduct (<bot_id>), bot OAuth | `slack-content-yourproduct-bot-token` | **Content cron runners ONLY.** Only use when a content skill (blog-refresh, demand-page, demand-page-refresh, bofu-page) explicitly specifies this token in its SKILL.md or runner script. |

**Token selection rule (P0):** `slack-user-token` is the default. Never use `slack-content-yourproduct-bot-token` unless the active skill or runner script explicitly names it. Content-YourProduct is not a general-purpose Slack bot. If you are composing a message outside of an automated content publishing cron, use `slack-user-token`.

User OAuth token via "Claude Code Direct Access" app.
Scopes: `chat:write`, `im:history`, `channels:history`, `groups:history`, `files:read`, `links:read`, `search:read.files`, `search:read.users`, `users.profile:read`, `users:read`, `channels:read`, `groups:read`, `im:read`, plus others.

**Reactions supported:** `reactions:write` scope enabled. Use `reactions.add` API to add emoji reactions to messages.

**If search scopes are omitted:** when `slack-user-token` does not have `search:read` / `search:read.public`, do not prompt to add them. `search.messages` and `assistant.search.*` calls on the raw token will keep returning `missing_scope`; that is expected and is not an error to escalate to `#errors` or a "needs you" item. Use instead `slack_search.py` (see "Slack search" above), or directly: (1) the Claude Slack connector's search tools (`mcp__claude_ai_Slack__slack_search_public`, `slack_search_public_and_private`) when running interactively with that connector available, or (2) `x_System/Skills/utilities/api/slack-api/scripts/slack_sweep.py` for unattended/cron use, which enumerates conversations and scans history/replies client-side without needing the search scope.

**slack_sweep.py coverage:** `conversations.history` is rate limited to about 90 calls a minute for this token, so a large workspace's conversations cannot all be read live inside the 480-second default deadline. The sweep reads conversations active in the last 14 days live every pass and covers dormant ones with a check made within the last 12 hours (`--cold-cache-hours`, 0 = strict live only). `incomplete=false` means every conversation was either read live this pass or proven dormant by a recent check; the JSON reports `conversations_live`, `conversations_cold_cached` and `cold_cache_max_age_seconds`. The first pass after a long gap can still be incomplete while the check cache warms; run it again. Do not read `resume` fields; they are unused. Details in the script docstring.

## Bot Identities (YourProduct Agents)

For posting **as a named bot identity** (Content-YourProduct, SDR-YourProduct, etc.) instead of as the owner, use `slack_bot_post.py`. Bot posts are NOT routed through `post_with_gate.py` because the outbound consistency + per-message approval gates apply to the owner's voice via their user OAuth token. Bot content is generated by agents and carries the bot's identity, so those gates are not the right boundary. Duplicate suppression, bare-URL pre-wrap, and post-send integrity checks ARE still enforced because Slack's auto-link behavior trips integrity equality regardless of sender.

### Registry

| Bot key | Display name | App name | Owner | Keychain account |
|---------|--------------|----------|-------|------------------|
| `content` | Content-YourProduct | Content-YourProduct | owner | `slack-content-yourproduct-bot-token` |
| `sdr` | SDR-YourProduct | AI-SDR | designated app administrator | `slack-sdr-yourproduct-bot-token` |

Naming convention for YourProduct bot Keychain accounts: `slack-<bot-display-name-kebab>-bot-token` (e.g. `slack-sales-yourproduct-bot-token`). Other Slack-app-level credentials for the same bot use the same prefix (e.g. `slack-content-yourproduct-app-id`, `slack-content-yourproduct-signing-secret`) so all related secrets cluster together. The bot-token account name is set per-bot via `keychain_account` in `bot-channels.json`.

Verify the app owner, bot display name and dependent integrations before making changes. Coordinate with the app administrator before scope changes or reinstalls that would invalidate an existing token.

Phase 2 (bidirectional Socket Mode listener: people @mention or DM the bot, a background listener routes to a Claude responder, bot replies) is **not implemented yet**. See the follow-up plan once it exists.

### Channel allowlist

`x_System/Skills/utilities/api/slack-api/bot-channels.json` is the **only** safety boundary on bot posting. Sending to a channel not on the named bot's allowlist is hard-rejected before any Slack API call. Adding a channel is a deliberate act: append to the bot's `channels` array with `id`, `name`, `purpose`, and confirm the bot user has been invited to that channel in Slack.

### Send command

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/slack_bot_post.py \
  --bot content \
  --channel <CHANNEL_ID_FROM_ALLOWLIST> \
  --text "Content-YourProduct phase 1 hello."
```

Optional flags: `--thread-ts` (reply to a thread root), `--dedupe-window-sec` (default 600), `--skip-dedupe`.

The script reads the bot token via `x_System/Scripts/get-secret.sh slack-bot-token-<bot>`, validates the channel against the per-bot allowlist, pre-wraps any bare URLs/emails/domains, posts via `chat.postMessage`, runs the post-send integrity check (auto-correcting via `chat.update` if Slack mutates content, deleting and erroring if correction fails), and appends a one-line audit record to `x_System/Skills/utilities/api/slack-api/logs/bot-posts-YYYY-MM.jsonl`.

### Adding a new bot

For first-time provisioning of Content-YourProduct and SDR-YourProduct, see `reference/bot-setup.md` for the human checklist (Slack app registration, scopes, Keychain commands, smoke tests).

To add another bot later (e.g. Sales-YourProduct, Product-YourProduct, or a primary YourProduct bot):

1. Register a new Slack app at https://api.slack.com/apps with the bot user display name set to the desired identity (e.g. `Sales-YourProduct`). Set scopes `chat:write`, `channels:read`, `groups:read`, `channels:history`, `groups:history`, `users:read`. Install to the YourCompany workspace and copy the Bot User OAuth Token.
2. Store the token in macOS Keychain on every machine that needs to post (account name = `slack-<bot-display-name-kebab>-bot-token`):
   `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents slack-<bot>-yourproduct-bot-token`
3. Add an entry to `bot-channels.json` under `bots.<bot>` with `display_name`, `app_name`, `owner`, `keychain_account`, and an initial `channels` array.
4. Invite the bot user to each allowed channel in Slack (`/invite @Bot-Name`).
5. Add the bot row to the registry table above.

## Location Context

Before composing any message that references location, travel, or "I'm in town," check the **"Travel" Apple Note** for the owner's current city. Read via: `osascript -e 'tell application "Notes" to return plaintext of (first note whose name contains "Travel")'`. See also `comms/SKILL.md` shared location rules.

## Setup

```python
import urllib.request, json, subprocess

def slack_token(account='slack-user-token'):
    return subprocess.check_output(
        ['__HARNESS_HOME__/x_System/Scripts/get-secret.sh', account],
        text=True,
    ).strip()

def slack_post(method, data):
    body = json.dumps(data).encode()
    req = urllib.request.Request(
        f'https://slack.com/api/{method}',
        data=body,
        headers={
            'Authorization': f'Bearer {slack_token()}',
            'Content-Type': 'application/json; charset=utf-8'
        }
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())

def slack_get(method, params=None):
    url = f'https://slack.com/api/{method}'
    if params:
        url += '?' + '&'.join(f'{k}={v}' for k, v in params.items())
    req = urllib.request.Request(url, headers={
        'Authorization': f'Bearer {slack_token()}'
    })
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())
```

---

## Videos to Slack: Always Upload the Raw File

When the owner asks to post a video to Slack, the post ALWAYS carries the raw video file, uploaded so it plays inline in Slack. A Drive link alone is never enough. The Drive link is welcome alongside the file, never instead of it.

- **How:** stage with `request_approval.py --send-operation slack_post ... --slack-file <master.mp4>` (repeat `--slack-file` for each cut, e.g. 16:9 and 9:16). The daemon runs `post_with_gate.py --file ...`, which posts the approved text, then uploads each file through `files.getUploadURLExternal` + `files.completeUploadExternal` into the same thread (the given thread, or the new message's own thread for a root post).
- **Security:** the approval binds the exact bytes. `request_approval.py` writes `files` (name, size, sha256 per file) and `payload_sha256` into the approval JSON, and the Discord token sha is that payload hash. At send time `post_with_gate.py` reads each file once, re-hashes it, blocks on any mismatch (`approval_files_mismatch`, `approval_payload_hash_mismatch`, no override), then uploads those same bytes. One Approve equals exactly that text plus exactly those files.
- **Limits:** Slack caps each file at 1 GB. The daemon send deadline is 300 seconds, so keep the total upload well inside that. If a master is too large for the deadline, upload a full-length, full-duration chat encode, never a clip.
- **Scopes:** `slack-user-token` requires the `files:write` scope.
- Tests: `slack-api/tests/test_post_with_gate_files.py`.

## Slack mrkdwn Formatting

Slack uses its own markup format called "mrkdwn", NOT standard Markdown. When drafting messages for Slack, always use these rules:

| Element | Slack mrkdwn | NOT this (standard MD) |
|---------|-------------|----------------------|
| Bold | `*bold*` | `**bold**` |
| Italic | `_italic_` | `*italic*` |
| Strikethrough | `~strike~` | `~~strike~~` |
| Code inline | `` `code` `` | same |
| Code block | ` ```code``` ` | same |
| Quote | `>` at line start | same |
| Link | `<https://url\|display text>` | `[text](url)` |
| User mention | `<@U0EXNZX000>` | @owner |
| Channel mention | `<#C0EXLFV000>` | #general |
| Bullet list | `- item` or `* item` | same |
| Numbered list | `1. item` | same |
| Headers | Not supported. Use `*bold text*` on its own line | `# Header` |
| Line break | `\n` in API, blank line in text | same |

**Drafting rules:**
- When showing the owner a draft, always present the raw Slack mrkdwn inside a code block so they can see exactly what will be sent (including special syntax like `<!channel>`, `<@U...>`, `<url|text>` links). The terminal may render these as invisible HTML tags if shown as plain text.
- When sending via API, use the mrkdwn syntax above.
- Never include `mail.google.com` links in Slack messages sent to team channels or teammates. Those links are mailbox-scoped and usually not accessible to others.
- For any outbound Slack message, open briefly with context before task details following `x_System/Skills/comms/slack/SKILL.md`. Then add concrete instructions, context, owners, and deadlines.

**URL auto-linking (post-send integrity):**
- Slack auto-wraps any URL or bare domain it detects in your text. Plain `https://company.example/x/` becomes stored as `<https://company.example/x/>`. Plain `example.io` becomes `<http://example.io|example.io>`. The post-send integrity check in `post_with_gate.py` will FAIL on this kind of mutation because the stored text no longer matches the SHA256 of the sent text.
- Fix: pre-wrap every URL and every bare domain (anything with a TLD like `.com`, `.io`, `.net`) in Slack mrkdwn before sending: `<https://full-url/>` or `<http://domain|domain>`. Or reword to avoid bare-domain references entirely.
- Path-only references like `/workflows/` or `/help/docs/...` are safe; Slack does not auto-link those.

## Shareable Link Rule (Slack)

When referencing an email in Slack:
- Do not paste Gmail thread links (`https://mail.google.com/...`), including the owner account links (`/u/0`, `/u/1`).
- Share the decision summary and required action in plain text.
- If a link is needed, use a shareable destination: Google Drive doc, YourCompany task, Notion/Confluence page, HubSpot record, or another team-accessible system.
- If no shareable link exists yet, say "source is in email" and assign an owner/action instead of posting a private Gmail URL.

When referencing another Slack conversation:
- Never link a private channel, group DM or DM unless every recipient of the message is a member of it. Check membership, do not assume. If anyone is missing, state the fact in plain text.
- Evidence links that help the owner in Discord do not carry over into the Slack draft. Strip them and re-check every link for the Slack audience.
- `post_with_gate.py` and `update_with_gate.py` enforce this through `slack_link_access.py`. Unverifiable links fail closed.

When referencing internal notes in Slack:
- Do not post Obsidian vault links, wikilinks (`[[...]]`), or local filesystem paths.
- If a document is necessary, publish to Google Docs (or equivalent shared system) and share that URL.
- Prefer self-contained Slack messages with the full context and decisions inline so teammates do not need to click through.

---

## Sending Messages

All use `slack_post(method, data)`. Required fields per method:

| Method | Fields |
|--------|--------|
| `chat.postMessage` | `channel`, `text` (add `thread_ts` for thread reply) |
| `chat.update` | `channel`, `ts`, `text` |
| `chat.delete` | `channel`, `ts` |
| `conversations.mark` | `channel`, `ts` (marks channel as read up to this ts) |
| `reactions.add` | `channel`, `timestamp`, `name` (emoji name without colons) |

Before `chat.postMessage` or `chat.update` on decision-bearing messages, run outbound consistency gate:

1. classify intent of message
2. check recent intent to same contact/topic
3. block send on FAIL unless explicit override is approved

Agents stage; they do not run the two commands below. Staging:

```bash
python3 x_System/Skills/utilities/api/discord-api/scripts/request_approval.py --no-wait \
  --send-operation slack_post --slack-channel C0EXLFV000 [--slack-thread-ts <ts>] \
  --channel-id <discord_thread_id> --action "Slack post" --target "#channel" --draft-file <file>
```

Reference: what the daemon runs after the tap:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/post_with_gate.py \
  --token-keychain-account slack-user-token \
  --channel C0EXLFV000 \
  --text "Draft text" \
  --gate-json /tmp/outbound_gate.json \
  --approval-json /tmp/slack_approval.json \
  --dedupe-window-sec 600 \
  --single-root-window-sec 300
```

Correction, also run by the daemon (stage it with `slack_update`):

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/update_with_gate.py \
  --token-keychain-account slack-user-token \
  --channel C0EXLFV000 \
  --message-ts 1700000000.000100 \
  --text "Revised approved text" \
  --gate-json /tmp/outbound_gate.json \
  --approval-json /tmp/slack_approval_update.json
```

When the target is a thread reply (not the thread root), pass the parent `thread_ts` as well. `conversations.history` does not return replies, so the script reads via `conversations.replies` instead:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/update_with_gate.py \
  --token-keychain-account slack-user-token \
  --channel D0EXCPT000 \
  --thread-ts 1700000000.000100 \
  --message-ts 1700000100.000200 \
  --text "Revised reply text" \
  --gate-json /tmp/outbound_gate.json \
  --approval-json /tmp/slack_approval_update.json
```

## Post-Send Verification + Discord Report-Back (Mandatory)

P0 standing rule from the owner: when they approve a Slack send, they must ALWAYS hear back whether the message is live, success OR error. An approved send may never complete silently. This closes the silent-failure hole that dropped an approved send when the marker-watcher built a gate call missing `--token-keychain-account`, the gate exited rc=2 at argparse, and the owner got no reply.

Two enforcement layers:

1. **Daemon path (Discord-approved sends via marker-watcher).** Automatic. After the daemon runs `post_with_gate.py` or `update_with_gate.py`, it spawns `verify_slack_message.py` for BOTH outcomes:
   - On success: waits ~60s, reads Slack (`conversations.history` for roots, `conversations.replies` for thread replies), confirms the message is live by ts, and posts "Verified live in Slack" with the channel, ts, and permalink to the originating Discord thread.
   - On failure (rc!=0, missing args, gate block, timeout): immediately posts "NOT live in Slack" with the exact error to the originating Discord thread.
   - On verify-not-found (send claimed success but read-back fails): posts "NOT live" with the not-found detail.
   The `request_approval.py --send-operation slack_post|slack_update` path now REQUIRES `--slack-token-keychain-account` (defaults to `slack-user-token`) so the daemon can never again build an argless gate call.

2. **Re-checking a post by hand.** Agents never run the send scripts in a turn. To re-check a message the daemon posted, run the verifier:

```bash
python3 x_System/Skills/utilities/api/slack-api/scripts/verify_slack_message.py \
  --discord-channel-id <originating_discord_thread_id> \
  --channel <slack_channel> [--thread-ts <parent_ts>] \
  --expect-ts <ts_returned_by_post_with_gate> \
  --expect-text-file <path_to_sent_text> \
  --token-keychain-account slack-user-token \
  --wait-sec 60
```

The verifier reads Slack and reports to Discord ONLY. It sends no new outbound Slack/third-party message, so it needs no approval gate. The Slack token is read from Keychain and only ever placed in the Authorization header.

## Duplicate and Integrity Guards (Mandatory)

- Never `chat.delete` a message that posted successfully because a check after the post found a mismatch. Leave it live and alert `#errors` with the difference.

- `post_with_gate.py` blocks duplicate posts when the same text already exists in the same thread/channel inside the dedupe window.
- `post_with_gate.py` blocks a second root post in the same channel inside the single-root window unless explicitly overridden with `--allow-multi-root`.
- `post_with_gate.py` verifies the stored Slack message after send and attempts an in-place `chat.update` correction if the stored text differs from approved text.
- `update_with_gate.py` performs a no-op if the target message already matches the requested text, preventing unnecessary update churn.
- `update_with_gate.py` re-reads the live target message before edit and requires `approval-json.current_text_sha256` to match that live text hash. If someone manually edited the message since review, update is blocked and must be re-approved.
- Both wrappers block text over 3500 characters to avoid oversized-message failures; use a concise root post plus thread replies for long content.
- Operational rule: if a sent message needs correction, update the same `message_ts`; do not send a second root message.
- Operator communication rule: tell the owner whether you are posting new or updating existing before running either wrapper.

## Approval File Contract (Mandatory)

`approval-json` must be created from the exact draft shown to the owner and approved in-thread. That draft text MUST already be run through `wrap_auto_linkable.py` (see "Normalize Auto-Linkable Tokens BEFORE Hashing"), because `text_sha256` is computed over the exact bytes the gate will send: an unwrapped bare email/URL here means the approved send is blocked at post.

For new messages (`post_with_gate.py`):

```json
{
  "approved": true,
  "operation": "post",
  "channel": "D0EXCPT000",
  "thread_ts": "",
  "text_sha256": "<sha256 of exact outgoing text>"
}
```

For corrections (`update_with_gate.py`):

```json
{
  "approved": true,
  "operation": "update",
  "channel": "D0EXCPT000",
  "message_ts": "1700000000.000100",
  "text_sha256": "<sha256 of exact outgoing text>",
  "current_text_sha256": "<sha256 of current live message text at review time>"
}
```

---

## Reading Messages (Direct API)

MCP Slack tools are the default for reading and searching. Use the direct API (`slack_get('conversations.history', {...})`) when MCP tools show empty content for forwarded/shared messages, or when you need reactions, attachments, or file metadata.

**MCP limitation:** MCP strips the `attachments` field. Forwarded messages live entirely in `attachments`, so they are invisible through MCP.

**Direct API params:** `channel`, `oldest`, `latest`, `limit`, `inclusive`.

**Forwarded message detection:** Check `attachments[].is_msg_unfurl` or `attachments[].is_share`. Key fields: `text` (original message), `from_url` (permalink), `author_name` (original sender), `channel_id` (source channel).

---

## Channel Lookup (Mandatory Pagination)

Large Slack workspaces can have 500+ channels. The `conversations.list` API returns at most 1000 per page with cursor-based pagination. **Always paginate through ALL pages** when looking up a channel by name. A single-page search will miss channels beyond page 1. Use this pattern:

```python
def find_channel(name_query):
    """Search all channels (paginated) for a name match."""
    cursor = None
    while True:
        params = {'types': 'public_channel,private_channel', 'limit': '1000', 'exclude_archived': 'false'}
        if cursor:
            params['cursor'] = cursor
        resp = slack_get('conversations.list', params)
        for ch in resp.get('channels', []):
            if name_query.lower() in ch.get('name', '').lower():
                return ch['id'], ch['name']
        cursor = resp.get('response_metadata', {}).get('next_cursor', '')
        if not cursor:
            break
    return None, None
```

## Key Channels

| Channel | ID | Purpose |
|---------|-----|---------|
| #<task-delegation-channel> | <channel_id> | Optional channel for delegating tasks to your assistant, if you have one. Configure your own channel name and ID here. |
| #<assistant-chat-channel> | <channel_id> | Optional channel for general check-ins, updates, and threads with your assistant, if you have one. |


## Key Users

| Name | ID | Role |
|------|-----|------|
| the owner | <your_slack_user_id> | CEO (this token) |

---

## Slack Triage Flow (Inbox / All Unreads)

Scans all DMs, private channels, and public channels for unread activity since `last_triage_ts`. Six-step flow: find active DMs (top 50 by priority), scan private channels, scan public channels, read full history, classify by P1-P4 priority, update state. Includes known bot list and workspace stats (DMs, private channels, and public channels).

**Key rules (inline):**
- Always check for already-replied before presenting items (text reply, thread reply, or emoji reaction by the owner's Slack user ID). Skip silently if handled.
- Filter out messages sent BY the owner. They already know what they sent.
- Present items oldest-first within each priority group.

See `reference/triage-flow.md` for all 6 steps with Python code, bot table, priority definitions, and workspace stats.

---

## When to Use What

| Action | Tool |
|--------|------|
| Search messages | MCP `slack_search_public_and_private` |
| Read channel history | MCP `slack_read_channel` |
| Read thread | MCP `slack_read_thread` |
| Read user profile | MCP `slack_read_user_profile` |
| Search channels | MCP `slack_search_channels` |
| See forwarded messages / attachments | Direct API `conversations.history` |
| Send message | Approve card, `request_approval.py --send-operation slack_post` |
| Delete message | Direct API `chat.delete` |
| Update message | Approve card, `request_approval.py --send-operation slack_update` |

MCP tools are fine for all reading/searching. **NEVER use MCP Slack tools for sending** (`slack_send_message`, `slack_send_message_draft`, `slack_schedule_message`). They bypass the approval gate and integrity checks. Stage a card so the daemon sends through the gated direct API.

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Token expired or revoked | "invalid_auth" or "token_revoked" in response | Re-generate user token from "Claude Code Direct Access" app, then `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents slack-user-token`. Repeat on mini System keychain. |
| Rate limited (Tier 3) | 429 with `Retry-After` header | Wait the specified seconds (usually 1.2s between batches of 20), then retry |
| Channel not found | "channel_not_found" error | Verify channel ID, check if archived or if user left the channel |
| Message not found | "message_not_found" on update/delete | Log warning, skip. Message may have been deleted by another user |
| Not in channel | "not_in_channel" on postMessage | Join channel first via conversations.join, then retry |
| Forwarded content invisible | MCP tool shows empty text for shared messages | Switch to direct API `conversations.history` to access attachments field |

[[Work]]
