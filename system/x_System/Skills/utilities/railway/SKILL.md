---
name: railway
description: Access Railway projects from this machine. CLI install, token auth, log fetch, deploy. Covers the YourProduct bot service.
argument-hint: [action]
user-invocable: false
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
version: 1.0
last_updated: 2026-05-17
exportable: true
---

> **Status: ARCHIVED.** This Railway setup is no longer active. YourProduct production now runs at product.example. Do not deploy to Railway or treat this skill as a live path. Kept for history only.

> **Credentials note:** Railway access is via macOS Keychain (service `harness-secret`). Read via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files. See [[Secrets Management]].

# Sub-skill: Railway Access

Programmatic access to Railway projects (deploy, log fetch, env vars, project status) using the official CLI and an account-scoped API token.

## Account

- **Account:** `you@personal.example` (personal)
- **Token Keychain name:** `railway-owner-personal` (account-scoped token, see "Token storage" below)
- **Workspace:** the Railway workspace the owner names

## Install (per machine)

Install the CLI locally on each computer where you use Railway:

```bash
brew install railway
railway --version   # 4.58.0 or newer at time of writing
```

## Authentication

There are two valid token types Railway exposes; they are not interchangeable:

| Env var | Scope | Source |
|---|---|---|
| `RAILWAY_API_TOKEN` | Account-wide (all projects/services the user can see) | Created at https://railway.com/account/tokens |
| `RAILWAY_TOKEN` | Single project (deploy-only for that project) | Created in the project's Settings > Tokens |

For dev/log work, **use `RAILWAY_API_TOKEN`** with the `railway-owner-personal` account token.

`railway login` and `railway login --browserless` both require an interactive TTY. They do not work from Claude sessions, cron jobs, or `run_in_background` shells. Token env var is the only autonomous path.

### Token storage

The token lives in macOS Keychain on each machine that needs it:

```bash
# On a Mac where you need access:
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents railway-owner-personal
```

**Generic-password Keychain items do not sync over iCloud.** Each machine needs its own copy. If `get-secret.sh railway-owner-personal` fails on a host where you expected it, the token was probably only saved on a different box.

### Validating a token

Do NOT use `railway whoami` or the GraphQL `{ me { id email } }` query to validate a **workspace-scoped account token**: it is correctly rejected by user-scoped resolvers, so `whoami` returns `Unauthorized` even when the token is fully valid.

The correct probe is a resource-scoped query:

```bash
TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh railway-owner-personal)"
curl -s -X POST https://backboard.railway.com/graphql/v2 \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  -d '{"query":"{ projects { edges { node { id name } } } }"}'
```

- HTTP 200 with a `projects` list: token is valid.
- HTTP 200 with `errors: [{ message: "Not Authorized" }]` on the `projects` field: token is actually revoked or wrong account.

**CLI behavior with this token:**

- Works from inside a linked working directory (`.railway/` present): `railway status`, `railway logs --service bot`, `railway up`, `railway variables --service bot`, `railway run`. The CLI reads the project/service IDs from `.railway/` and queries resource-scoped resolvers that the token can answer.
- Fails everywhere: `railway whoami`, `railway list`. Both ask "which user/workspaces are you", a question a workspace token cannot answer. Do not use either as an auth check.

To use the CLI on a fresh machine: clone the target repo (e.g. `yourcompany/your-product`, needs the `owner` work GitHub account), `cd` in, run `railway link` once interactively, then all subsequent commands work with `RAILWAY_API_TOKEN` exported. The interactive `railway link` itself requires a TTY, so the workdir needs to be linked from a real terminal session before any headless work.

### What `railway link` actually persists (CRITICAL)

When `railway link` succeeds, the CLI writes two things to `~/.railway/config.json`:

1. A **per-workdir project map**:
   ```json
   "projects": {
     "__HOME__/Websites/your-product": {
       "projectPath": "...", "name": "your-product",
       "project": "<uuid>", "environment": "<uuid>",
       "environmentName": "production", "service": "<uuid>"
     }
   }
   ```
2. A **user OAuth bundle**:
   ```json
   "user": {
     "id": "...",
     "accessToken": "<jwt-like opaque token>",
     "refreshToken": "<opaque>",
     "tokenExpiresAt": <unix>
   }
   ```

**Inside a linked workdir, the CLI uses `user.accessToken` first.** It does NOT consult `RAILWAY_API_TOKEN` unless that env var is explicitly set. This means after one successful `railway link` on a machine, any subsequent shell (Claude, Codex, cron, anything) can run `railway status / logs / variables / run / up` from that workdir with zero auth env vars and it just works, as long as `~/.railway/config.json` exists and the OAuth tokens haven't been revoked.

Before configuring an environment variable, **always** `cd` into the target repo and try `railway status` first; if it returns project info, you're already authenticated via OAuth.

If the OAuth tokens expire or get revoked, `railway status` returns `Unauthorized` and you'll need to either re-run `railway link` interactively or fall through to the `RAILWAY_API_TOKEN` env-var path.

### Wiring it for a one-liner

```bash
cd __HOME__/Websites/your-product   # any linked workdir
RAILWAY_API_TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh railway-owner-personal)" \
  railway status
```

For repeated commands in the same shell, export it once:

```bash
export RAILWAY_API_TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh railway-owner-personal)"
cd __HOME__/Websites/your-product
railway status
railway logs --service bot
```

Never persist the token to a `.env`, shell rc file, or any tracked file. Always source it from Keychain at call time.

## Projects

| Project | Service(s) | Repo | Production URL |
|---|---|---|---|
| YourProduct | `bot` (web + worker) | `yourcompany/your-product` | `your-service.up.railway.app` |

(Add new projects here as they come online.)

## Linking the CLI to a project

Two ways:

**1. Inside the repo (interactive, persists `.railway/`):**
```bash
cd __HOME__/Websites/your-product
railway link    # picks workspace + project + service from menus
railway status  # confirms what you're linked to
```

**2. Stateless GraphQL (when no linked workdir is available):**

The `railway-owner-personal` token works against the GraphQL Public API at `https://backboard.railway.com/graphql/v2` with `Authorization: Bearer`. Useful when the repo is not cloned, or when scripting from a host that has no terminal for `railway link`. The MCP server (`mcp__railway__*`) and the GraphQL probe both use this path.

```bash
TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh railway-owner-personal)"
curl -s -X POST https://backboard.railway.com/graphql/v2 \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  -d '{"query":"{ projects { edges { node { id name } } } }"}'
```

`railway list` does NOT work as a project-ID lookup with this token (it hits the user resolver). Use the GraphQL `projects` query above, or read the project ID from the linked workdir's `.railway/` file.

## Common commands

All commands below assume `RAILWAY_API_TOKEN` is exported (see Authentication) and the working directory is linked (`.railway/` present). `railway whoami` and `railway list` are NOT included because they fail by design with the workspace token (see "Validating a token" above).

```bash
# Auth check (use this, not whoami)
railway status

# Tail prod logs for the YourProduct bot (streams forever, Ctrl+C to stop)
railway logs --service bot

# Fetch the last N lines without streaming (use this from headless sessions)
railway logs --service bot --lines 200

# HTTP access logs (404s, latency, traffic patterns)
railway logs --service bot --http --lines 100

# Tail build logs for the last deploy
railway logs --service bot --build

# Filter for errors in the recent deploy log window
railway logs --service bot --lines 500 --filter "error"

# Deploy current HEAD to the linked service (uses railway.json/nixpacks)
railway up --service bot --detach

# Print all env vars for the linked service
railway variables --service bot

# Print one var (e.g. DATABASE_URL)
railway variables --service bot --json | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('DATABASE_URL',''))"

# Run a one-off command with the linked service's env
railway run --service bot -- bun run scripts/some-script.ts
```

## YourProduct bot specifics

- Repo: use the configured repository, for example `yourcompany/your-product`. If a private repo returns 404, check that the active GitHub account has access and that the repo path is correct. Clone to the configured working directory if needed. If `origin` points to an outdated repository, use the correct remote URL, for example `git remote set-url origin https://github.com/yourcompany/your-product.git`.
- Service name: use the configured Railway service name, for example `bot`.
- Database: managed Postgres in the same project, service name `Postgres`. Pull `DATABASE_URL` via `railway variables --service Postgres --json | python3 ...` (useful for one-off database backfill scripts).
- Deploy command (canonical, per CLAUDE.md/YourProduct references): `railway up --service bot --detach` from inside the cloned repo. Never git stash (vault P0). Commit your own changes first; if other agents' uncommitted edits are in the checkout, deploy from a clean `git worktree add` of the target commit instead, so half-finished work does not ship. Vault pulls use `x_System/Scripts/safe-pull.sh`.
- Auto-deploy via GitHub App is intentionally not used. `railway up` is the gate.

## Failure modes

- `Unauthorized. Please login with railway login`: env var not set. Re-export via `get-secret.sh`.
- `Unauthorized. Please check that your RAILWAY_API_TOKEN is valid` from `railway whoami` or `railway list`: expected for the `railway-owner-personal` workspace token (user-scoped resolvers, see "Validating a token" above). Confirm via `railway status` in a linked workdir or the GraphQL `projects` probe. If those work, the token is fine and the whoami/list errors are red herrings.
- `Browserless login requires an interactive terminal`: you tried `railway login --browserless` from a non-TTY context (Claude session, cron). Use the API token path instead.
- `Project token not found` when running deploys: a `RAILWAY_TOKEN` is set instead of `RAILWAY_API_TOKEN`. Unset one or the other; do not export both.
- `Secret 'railway-owner-personal' not found`: token never made it onto this machine's Keychain. See "Token storage" above. Sometimes a previous session's "saved to Keychain" output came from a different host.

## Related

- [[Secrets Management]]
- [[YourProduct]] (example parent product)
- [[cloudflare/SKILL]] (sibling pattern for Pages/Workers access)
