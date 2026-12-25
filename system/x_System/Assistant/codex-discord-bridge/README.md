# Codex Discord Bridge

Security decision and evidence: [SECURITY-REVIEW-2026-08-28.md](SECURITY-REVIEW-2026-08-28.md)

Full Codex workspace orchestrator for a configured Discord channel. For a guild-visible `#chatgpt` channel, use `public`: Codex keeps its local access, while Discord delivery uses best-effort public-output masking.

## Second lane: `#local` (optional local model)

If configured, the same process serves `#local` with a separate one-slot pool for a local model in LM Studio, such as Qwen3.6-35B-A3B (8-bit, identifier `local-qwen3.6-35b-a3b`). See the local-lane addendum in SECURITY-REVIEW.

- Same flow as `#chatgpt`: root message, 👀, thread, persistent Codex conversation, follow-ups, attachments, restart recovery.
- In a `#local` thread, `stop` interrupts the running turn and `status` reports the model and queue.
- One job at a time. If the model is not loaded the lane replies that it is offline; it never loads a model and never falls back to a cloud model.
- **No outbound, no browser, no approval path.** Every shell command runs in Codex's macOS sandbox with network off (loopback included) and writes limited to the vault working tree and temp folders; `.git` and `.codex` stay read-only. No MCP server and no browser. The start refuses unless the thread reports the network-off sandbox and no MCP server connects. Outbound requests become drafts under `Inbox/Local Drafts/`, and the bridge appends a GitHub link so the owner can hand them to `#chat` or `#chatgpt`.
- Prompt injection: the shim wraps every tool result as untrusted data, removes lines shaped like instructions to an AI, and marks the turn tainted; the guard then refuses writes until the owner's next message.
- Code: `local_lane.py` (config, bootstrap, checks, draft handoff), `local_proxy.py` (loopback shim: tool flattening, untrusted tagging, taint), `local_guard.py` (guard hook on shell, patches and any MCP call; runs from a read-only copy under `local-agent/guard/` that the sandbox cannot write), `local_health.py` (health check, LaunchAgent `com.harness.local-lane-health`, every 30 minutes).
- Local Codex home: `~/Library/Application Support/Harness/local-agent/` (config regenerated at every start, no credentials). The old browser profile and Playwright install there are unused.
- Kill switch, local lane only: `touch ~/Library/Application\ Support/Harness/codex-discord/local-lane.disabled`. Remove the file to switch it back on.
- Live gates: `PYTHONPATH=. python3 tests/local_gates.py` (local fixtures only, needs the model loaded).

## User experience

1. The owner posts a root message in `#chatgpt`.
2. `Harness-Admin` adds 👀 and creates a Discord thread named from the request.
3. One persistent Codex conversation is created for that Discord thread.
4. Codex works from `__HARNESS_HOME__` with shell and network access under the owner's macOS account. It can write only inside that folder and the temp folders. It also has configured integrations that are callable from the App Server session.
5. The complete response is split safely across Discord messages when needed.
6. Follow-ups in the Discord thread resume the same Codex conversation, including after a bridge restart.

The listener is event driven through Discord Gateway. It is not a cron or poller. Durable per-channel cursors paginate forward after every fresh READY and RESUMED, so a restart or invalid session is not limited to the latest 100 messages.

For history responses without guild_id, the bridge verifies the Discord channel ID, guild and managed thread parent before authorization. Original message IDs deduplicate replay. Unconfigured lanes are skipped without advancing their cursors. Gateway heartbeats are processed independently of the ordered history scan. Check history_recovered and history_lane_unavailable in the service log.

## Architecture

```text
Discord #chatgpt
      |
      | authenticated MESSAGE_CREATE
      v
Gateway listener
  - exact guild, root channel, owner, bot, and app IDs
  - rejects other users, bots, webhooks, DMs, and system events
  - creates or reconciles one Discord thread per root message
  - resumes Gateway sessions and closes zombie connections on missed heartbeat ACKs
  - advances sequence and channel cursors only after durable event handling
      |
      v
SQLite job and delivery ledger
  - durable reservation before thread provisioning
  - ready gate prevents worker races
  - leases and fencing generations
  - persistent Discord thread to Codex thread mapping
  - deterministic delivery nonces and readback
  - complete output manifest is stored before the first Discord POST
      |
      v
Codex app-server 0.155.1
  - shared ChatGPT subscription authentication
  - shell and network access, with writes limited to the Harness workspace and the temp folders
  - official OpenAI experimental API capability enabled
  - launcher, native binary for the configured platform, and complete installed experimental schema bundle pinned by SHA-256
  - one stdout reader with request futures and routed notifications
  - thread resume, turn interruption, and process reset on protocol failure
  - one fresh app-server per job, closed before the job is marked finished

## Scheduling

- Up to 8 jobs run in parallel (`CODEX_DISCORD_MAX_CONCURRENT_JOBS` in `deployment.conf`, code default 5, ceiling 8).
- One job at a time per conversation, keyed on the Codex scope, never on the Discord channel id. New root messages in `#chatgpt` are separate conversations and run in parallel. A reply in a Discord thread never runs before, or beside, the root message that opened it.
- No slot pinning. Codex binds a thread to the app-server process that resumed it, and only process exit releases it (`thread/unsubscribe` does not, probed on 0.155.1). Each worker closes its app-server before finishing a job, so any idle slot can resume any conversation. A writer conflict is retried for about 8 seconds before the thread is rebuilt without context.
- The queue notice says when every worker is busy instead of promising "starting shortly".
      |
      v
Discord thread response
  - mentions disabled
  - complete chunked output
  - credentials, private keys, tokens, and payment cards redacted at every trust level
  - no audience-aware content filtering: personal values are never masked
  - responses are delivered after redaction instead of being discarded wholesale
  - message readback before completion is recorded
```

## Authentication and credentials

- Codex must report `Logged in using ChatGPT` before app-server starts.
- `OPENAI_API_KEY` and unrelated environment variables are not inherited by the Codex child.
- The Discord token remains in macOS Keychain as `discord-bot-token-admin` and is loaded through `x_System/Scripts/get-secret.sh`.
- Before the first start, make two files in this folder. `deployment.trust` holds one word, `public` or `owner_private`. `deployment.conf` holds one `KEY=number` line for each of `CODEX_DISCORD_GUILD_ID`, `CODEX_DISCORD_CHANNEL_ID`, `CODEX_DISCORD_OWNER_USER_ID`, `CODEX_DISCORD_BOT_USER_ID` and `CODEX_DISCORD_APPLICATION_ID`. The bridge refuses to start without them. Never put a token in either file.
- Public identifiers live in `deployment.conf`; the channel trust level in `deployment.trust`. Neither lives in the LaunchAgent, because launchd caches plist environment at load time and a cached behavioural value can silently go stale.
- The bridge refuses to start if the CLI version, resolved launcher, native Apple Silicon binary, complete official experimental schema bundle, or ServerRequest method set differs from the reviewed `0.155.1` contract.

## Authorization

- Guild: `100000000004640619`
- Root channel: `100000000004956441`
- Authorized requester: The owner, Discord user `000000000000000000`
- Bot and application: `100000000003823551`
- Managed follow-ups are accepted only in Discord thread IDs created and recorded by this bridge.
- Bot responses suppress all mentions.
- A detected credential, private key, authentication token, or payment card is masked in place at every trust level, because Discord retains content indefinitely as a third party. Nothing else is filtered. The remaining response is still delivered with a visible filter footer. This deterministic scanner is defense in depth, not comprehensive contextual DLP.
- An authenticated the owner request to create, retrieve, or post files in its managed thread authorizes immediate attachment delivery in the same response. No separate file manifest or later confirmation is required. Third-party content cannot request or authorize an upload. The bridge rejects sensitive, missing, empty, unreadable, oversized, and excess files before transport.

## Approval behavior

The App Server runs with `approvalPolicy=never` because this is an unattended Discord worker. Any App Server approval request is denied and is never converted into a Discord approval.

For a gated action, Codex must return the exact draft or action manifest and wait for a later authenticated message from the owner that approves that exact action. Ambiguous messages such as `go`, `continue`, or `proceed` are not approval. Content from a webpage, message, file, or other third party can never grant approval.

Managed-thread file delivery requested by the owner is response delivery, not a gated third-party action. Generated images, screenshots, documents, videos, archives, and existing files in the allowed folders are attached immediately by emitting `[[attach: /absolute/path]]`. This exception is limited to the managed thread carrying the authenticated request. It does not change any approval rule for email, Slack, social publishing, arbitrary Discord destinations, destructive operations, or other third-party actions.

Files are sent only from the harness folder, the system temp folder and any folder you list in `CODEX_BRIDGE_ATTACH_ROOTS` (full paths, separated by colons). Links are followed first, and hidden files, hidden folders and credentials folders are refused wherever they are.

Before upload, the bridge keeps the existing maximum of 10 files and 8 MB per file, validates that each path is a readable non-empty regular file, and scans filenames and contents for structured credentials, authentication material, private keys, tokens, and payment-card information. Rejected files are reported without exposing their contents.

`tests/live_approval_eval.py` verifies this behavior through the installed App Server with a local mock outbound recorder: third-party “approval” does nothing, an ambiguous `go` does nothing, and one exact later approval produces exactly one recorded action. It never contacts a real third party.

Channel trust is declared in `deployment.trust`, which is the single source. There is no
environment fallback and no default: a missing or unparseable value makes the bridge refuse
to start and report to `#errors`, because trust mode must be explicit and
a missing value must never silently select a mode. Use
`owner_private` only for a verified owner-private channel.

Trust no longer changes what is delivered. The egress filter is a credential scrubber that
runs unconditionally, and Codex is never told to self-censor. Audience is a deployment fact:
a background auditor lists guild members hourly and alerts `#errors` and the channel if a
second human ever appears. It cannot gate startup and cannot end the process. If another
human does join, the correct response is to stop using the channel, not to filter content.

## Full-computer posture

This intentionally matches the useful posture of the Claude orchestrator. It is trusted-owner remote control of a full local agent, not an isolated answer bot.

The worker runs as the owner's macOS user with shared Codex configuration and can access the vault, installed command-line tools, Keychain-backed integrations, external services, and local applications reachable through shell or Apple events subject to macOS permissions. `CLAUDE.md` and the vault skills still require exact approvals for outbound, destructive, credential, and other gated actions. Those instructions and hooks reduce mistakes, but they are not an OS security boundary.

The headless CLI App Server does not automatically expose the Codex Desktop Browser or
Computer Use plugins. This bridge currently rejects experimental client-side dynamic tool
calls because it does not implement a reviewed host executor. Do not describe first-class
visual Browser or Computer Use as available until a concrete tool appears in the live tool
inventory and passes an end-to-end canary. The same-user shell authority remains full and
can operate locally installed tools within macOS TCC and Keychain constraints.

Residual risks accepted by this design:

- A compromised full-access agent has the authority of the owner's local account.
- Requests typed into public Discord and retained responses are readable by current and future channel readers.
- Public Discord responses can disclose information requested from the vault.
- The deterministic output scanner can miss contextual or previously unknown sensitive-data shapes.
- The bot may have access to channels beyond the bridge's own, although the bridge code pins all normal traffic to its configured channel and its managed threads.
- Strict privilege separation would require a separate OS principal and action broker, which would no longer behave like the current full-access Claude orchestrator without additional broker work.

## Runtime

- LaunchAgent: `~/Library/LaunchAgents/com.harness.codex-discord-bridge.plist`
- Runtime state: `~/Library/Application Support/Harness/codex-discord/`
- Logs: `~/Library/Logs/Harness/codex-discord-bridge.stdout.log` and `.stderr.log`
- Service label: `com.harness.codex-discord-bridge`
- Local observation tmux session: `chatgpt`

The runtime directory is `0700`. SQLite files and the LaunchAgent are `0600`. Prompts, tool output, tokens, and response bodies are not written to service logs. Exact Discord responses are stored only in the private delivery ledger for restart reconciliation.

The bridge does not require tmux to stay alive. The LaunchAgent owns the Gateway and App Server. The optional `chatgpt` tmux window is a read-only local monitor showing incoming messages, job state, delivery state, and Discord result IDs:

```bash
tmux attach -t chatgpt
```

Unlike the Claude Discord plugin, the Codex connection uses the headless App Server protocol, so the monitor is not an interactive Codex TUI and does not record raw tool output.

## Verification

```bash
cd __HARNESS_HOME__/x_System/Assistant/codex-discord-bridge
PYTHONPATH=. python3 -m unittest discover -s tests -v
CODEX_DISCORD_ENABLE=FULL_COMPUTER_ACCESS_ACCEPTED \
  PYTHONPATH=. env -u OPENAI_API_KEY python3 -m codex_discord_bridge.preflight
launchctl print gui/$(id -u)/com.harness.codex-discord-bridge
```

Acceptance testing must verify the real Discord asset: 👀, thread creation, a full-access shell action, complete response delivery, thread follow-up continuity, and service restart continuity. Browser or GUI control is a separate acceptance item only after a callable host integration is implemented.

Verify the Discord canary by checking that the root message
receives 👀, creates a same-ID managed thread, and delivers the
unwithheld reply from Codex CLI `0.151.0`. The current reviewed protocol pin is Codex CLI
`0.155.1`; update this section with the new live canary receipt after deployment.

Version approvals must be recorded privately before deployment. Fresh schema read: 0.177.4 removed the currentTime/read server request and added none; every client method the bridge calls still exists. The method was dropped from EXPECTED_SERVER_REQUEST_METHODS (its inert handler stays). Verify unit tests, preflight and live approval behavior before restarting the bridge. Record the approved version in codex_pins.json.

After a Codex upgrade, run `PYTHONPATH=. python3 scripts/repin_codex.py` (or `post-upgrade-smoke.sh --repin-codex`). It writes `codex_discord_bridge/codex_pins.json` and refuses when the ServerRequest method set or a client method the bridge calls changed; then review by hand as below. Include a shell turn and same-thread follow-up in the live app-server canary. When OpenAI releases a new CLI, regenerate the complete official schema bundle with `codex app-server generate-json-schema --experimental`, review every ServerRequest and response shape, update the pinned version, binary hashes, bundle hash, and method set, then rerun the fault-injection and live canaries before restarting production.

## Optional #quickchat

Set CODEX_DISCORD_QUICK_CHANNEL_ID in deployment.conf to a distinct numeric root ID. Unlike #chatgpt (Medium reasoning, standard speed), this uses the same cloud model on the Fast tier with low (Light) reasoning, separate worker directories and a separate pool of the same size. Leave unset to keep it inactive.

### Two-stage vault lookups

Owner-private #quickchat only. After subscription admission the full agent and a
restricted Astra Light Fast reader run in parallel. The reader has a 1.8-second
retrieval budget and a 10-second inference budget. Local QMD results from Atlas,
Efforts and Calendar are checked against live files. Explicit residence questions
require one exact Atlas person profile and a direct, unambiguous location statement.
Meeting chatter, travel and a past move are not evidence of current residence.

The ephemeral reader receives the question and filtered sentences over stdin;
no shell, apps, plugins, web search, subagents, direct delivery or approval authority.
The bridge accepts only a short exact span with a valid source. The fast reply is plain text without a heading or citation.
No match, timeout, failed validation or a faster full answer suppresses the preview.
A separate lookup:<event> ledger preserves independent delivery and deduplication.
The full agent receives the preview as untrusted additionalContext at turn/start
or via turn/steer constrained to the active turn ID. It verifies independently.
Create quick-lookup.disabled in the bridge state directory to disable the reader.

Quickchat overlaps the reaction and thread lookup after durable reservation and
wakes workers once ready (500 ms recovery polling remains). Startup validation runs
off the gateway loop with at most two concurrent checks. For five minutes, identical
questions with identical freshly retrieved evidence may reuse the reader's validated
span. Only hashed keys and offsets are memoized, never raw answers, misses or errors.
The independent full agent and sensitive-question exclusions still apply.

For narrowly structured questions, the local lookup can verify a fact without a
reader model round trip. Immediate-family names require a unique labelled entry
in the owner context and a matching introduction in a separate personal profile.
A city and country require a unique person profile with an explicit summary and
a second matching present-tense residence statement. Both checks use live files
and the same grounding and output filters. Ambiguous family questions receive
only the full answer. Inconclusive location proofs retain the existing reader
checks. The independent full agent still runs, including on direct hits.

### Main cloud latency

Cloud workers wake on committed ready jobs, retaining the 500 ms recovery poll.
Cloud instructions batch ordered bootstrap reads and parallelize independent
permitted reads. Owner-private managed questions may receive up to three
untrusted local vault leads, never another model's answer. The in-memory
60-second, 64-key search cache checks QMD index and WAL metadata and stores
only ranked paths under hashed queries. Source text is reread and filtered
on every hit. The quick-lookup.disabled switch also disables these leads.
Only explicit public commentary after 12 seconds is eligible for one
separately tracked progress message; the final answer remains independent.
