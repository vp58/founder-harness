---
name: higgsfield-api
description: >
  Higgsfield AI video and image generation (Kling, Seedance, Veo, Sora and Higgsfield's own models,
  Marketing Studio product-to-ad, Soul ID characters) through the official Higgsfield MCP server or the
  official Higgsfield CLI. Default path is our own shared bridge on the subscription plan;
  backup is the developer-API helper `scripts/higgsfield_api.py`, one Keychain key for every agent. Use when a video recipe needs a Higgsfield model,
  when checking Higgsfield credits or plan, or when connecting or re-authenticating Higgsfield.
  Every generation is paid and goes through the video paid-generation preflight first.
version: 1.0
last_updated: 2026-12-20
---

> **Google AI Ultra.** If configured for a provider-flexible shot, check direct Flow/Veo before a new paid route or on confirmed Higgsfield shortage or outage. Follow [the independent fallback check](../../../marketing/create/video/_contracts/paid-generation-preflight.md#google-ai-ultra). This is not Veo via Higgsfield. Never switch a pinned model, bypass a pause, or resubmit an unresolved job.

# Higgsfield (video and image generation)

Higgsfield is a hosted AI video and image studio. One account gives access to many third-party video
models (Kling, Seedance, Veo, Sora, Wan and others) plus Higgsfield's own Marketing Studio
(product URL to ad) and Soul ID (consistent characters). Official pages: https://higgsfield.ai/mcp,
https://higgsfield.ai/cli, developer API docs https://docs.higgsfield.ai.

## Accounts

- **Work:** `you@company.example`. Check the plan and credits before use
  with included monthly credits.
  Run the bridge's free `balance` read to check
  the current plan tier and remaining credits.
- **Personal:** `you@personal.example` (if configured, keep separate from work video accounts).
- For company video work, use the work account designated by the owner.

## Default path: the vault bridge on the subscription plan

One vault-owned server, one sign-in, every agent. It proxies Higgsfield's official hosted MCP
(`https://mcp.higgsfield.ai/mcp`), so all 210 official tools work and spend the subscription plan's credits.

**What costs money:**
generating on the subscription plan's included credits adds no new dollar charge; it only uses up the monthly
credits. New money is spent only by (1) buying top-up credits, (2) upgrading the plan, or (3) funding the
developer API's separate prepaid balance. Agents never do any of those three; the owner does them themselves.
Tell the owner a run "uses N of your plan credits", never "spends $X", when it runs on the plan. The paid
generation preflight still covers credit-billed runs: show the credit
estimate and wait for their OK, until the owner explicitly exempts plan-credit runs.

- **Code:** `x_System/Scripts/higgsfield_bridge.py`. Three ways in, all running locally:
  - MCP over stdio: `x_System/Scripts/mcp-stdio-server.sh higgsfield` (any MCP client).
  - MCP over local HTTP: `higgsfield_bridge.py serve-http` serves `http://127.0.0.1:8766/mcp`. Loopback only,
    browser-origin requests get 403. For clients that speak HTTP but cannot launch a process.
  - Shell, no MCP needed: `higgsfield_bridge.py status`, `tools`, `call <tool> --json '{...}'`.
- **Optional user-scope registration as `higgsfield`:** Claude Code, Codex, Grok CLI
  (`~/.grok/config.toml`), Cursor agent (`~/.cursor/mcp.json`), LM Studio local models (`~/.lmstudio/mcp.json`).
  Any agent profile without MCP server support can
  use the shell path.
- **Verified (free `balance` read returning plan and credit balance):** Claude Code, Codex,
  the local HTTP endpoint with a generic client, and the shell. Grok `mcp doctor` and Cursor `mcp list-tools`
  reached the bridge (210 tools); their own model sign-ins were not tested.
- **Credential:** Keychain `harness-secret` / `higgsfield-oauth-bundle` (login keychain, named exception in
  `keychain_login_write.py`, `keychain_read_login.py`, `get-secret.sh`). JSON with the OAuth client id and the
  access and refresh tokens. The bridge refreshes under a file lock and writes the rotated token back. Missing or
  unreadable means exit 75 with a fixed message, never a prompt.
- **Sign-in (attended only, the owner, as `you@company.example`):** the agent runs
  `higgsfield_bridge.py login --url-file <scratch file>` in the background, opens that URL in ONE new Chrome tab on
  the local machine, and tells the owner to sign in there. The redirect lands on `127.0.0.1:8765` locally. Never from a cron,
  retry loop or diagnostic. Perform only during explicitly authorized setup.
- **Paid tools:** every `generate_*`, `execute_preset`, `ads_studio_generate`, `gpu_*` rental or job,
  `confirm_billing_purchase` and similar spends credits or money. Free reads: `balance`, `transactions`,
  `models_explore`, `job_status`, `show_generations` and other list or get tools. Generation follows the paid
  preflight below. `confirm_billing_purchase`, plan changes and TikTok publishing are never called by an agent.

## Backup path: developer API helper

We maintain a single shared connection so every agent can reach Higgsfield through one setup.
The default is the vault bridge `x_System/Scripts/higgsfield_bridge.py`
on the subscription plan credits, launched as `mcp-stdio-server.sh higgsfield` (`higgsfield-api` is an alias to it).
This section is the BACKUP: the official developer REST API on its own prepaid balance, for when the plan
login is down or a job needs the plain REST API. Any agent with a shell can run it.

- **Helper:** `scripts/higgsfield_api.py` (verify, models, estimate, status, cancel, generate, download).
  Calls the official REST API `https://api.higgsfield.ai` with `Authorization: Key KEY_ID:KEY_SECRET`.
- **MCP server:** `x_System/Scripts/higgsfield_mcp_server.py` (standalone stdio, launch it directly with the vault
  python; the launcher name `higgsfield-api` now routes to the plan bridge). Tools: `higgsfield_verify`, `higgsfield_list_models`,
  `higgsfield_estimate`, `higgsfield_status` (read-only), `higgsfield_cancel`, `higgsfield_generate` (paid),
  `higgsfield_download`.
- **Verification:** Calling `higgsfield_verify` through this
  server returns `credential_missing` until a key is provisioned. Agent profiles without MCP support
  can use the shell helper instead.
- **Key:** Keychain `harness-secret` / `higgsfield-api-key`, one value `KEY_ID:KEY_SECRET`, read only through
  `get-secret.sh` (named login-Keychain exception, allowlisted in `keychain_login_write.py`,
  `keychain_read_login.py`, `get-secret.sh`). The server reads it per call, so it starts and lists tools even
  with no key, and a missing key returns `credential_missing` with setup steps. No prompt ever.
- **Spend guard in code:** `generate` estimates first and refuses unless the estimate is at or under `max_usd`,
  `max_usd` is at most $10, and `approved` names the owner's explicit OK. The paid-generation preflight still applies.
- **Billing:** the developer API bills a prepaid pay-as-you-go balance in https://console.higgsfield.ai, separate
  from the web plan's credits. The public API has no balance endpoint, so `verify` proves auth with a free estimate.
  Topping up the balance is a payment: The owner does it themselves.

### Key setup (only if the backup is wanted, the owner)

1. Sign in to https://console.higgsfield.ai as `you@company.example`, open **API keys**, create a key named
   `harness`. The docs give no deeper link than the console home.
2. Save `KEY_ID:KEY_SECRET` in Terminal with `python3 x_System/Scripts/keychain_login_write.py --prompt higgsfield-api-key`. It asks for the value and shows nothing.
3. The agent runs `higgsfield_api.py verify` from Claude Code and Codex.

## Other access paths (optional, per-client sign-in)

| Path | Who uses it | Auth | State |
|---|---|---|---|
| Hosted MCP `https://mcp.higgsfield.ai/mcp` direct | Clients configured for direct access | OAuth per client | If switching to the vault bridge, remove obsolete per-client OAuth tokens only with the owner's approval |
| CLI `higgsfield` (Homebrew, v0.1.40) | Shell | Browser device login | Check the current sign-in status |

The bridge already covers the plan credits, Marketing Studio and Soul ID. Never add per-client Higgsfield sign-ins
again. CLI sign-in, if ever needed: `higgsfield auth login` as `you@company.example`.



## Verify (free reads only)

- Default: `python3 x_System/Scripts/higgsfield_bridge.py status` returns `signed_in: true` and the free
  `balance` read (credits and plan). From an MCP agent: call the `higgsfield` server's `balance` tool.
- Backup: `higgsfield_api.py verify` returns `authenticated: true` with an estimate.
- Never call a generate tool to test the connection.

## Using it

1. Pick the recipe in `x_System/Skills/marketing/create/video/SKILL.md`. Higgsfield clips are an add-on,
   never the base, for YourCompany studio work and regular explainer videos.
2. **Paid generation preflight (P0):** `marketing/create/video/_contracts/paid-generation-preflight.md`.
   Get the cost first with `higgsfield_estimate` (or `higgsfield_api.py estimate`), stay under the
   $10 default cap, and wait for the owner's explicit OK. Never buy credits, start or upgrade a plan, or
   connect an ad account.
3. Generate, wait, download to `x_System/Attachments/` (never git), then follow the Video Lab catalog
   contract for any finished video.

## Rules

- No credentials in files. The developer API key lives only in Keychain `higgsfield-api-key`
  (`security/credential-access/SKILL.md`). OAuth tokens for the optional hosted MCP stay in the client stores.
- Marketing Studio can push ads to ad platforms. Never connect an ad account, upload or launch from it.
- Brand voice and YourProduct copy rules apply to anything made here.

## History





- The API connection uses the helper, MCP server and Keychain slot `higgsfield-api-key`.
- The optional plan bridge `higgsfield_bridge.py` supports stdio, local HTTP and shell access with one sign-in in
  Keychain `higgsfield-oauth-bundle`, shared across configured clients,
  replacing the per-client hosted entries. Verified via free balance read.
