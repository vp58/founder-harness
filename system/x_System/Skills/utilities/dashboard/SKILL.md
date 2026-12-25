---
name: dashboard
description: Refresh brain dashboard data and run the dashboard locally
invocable: true
command: /dashboard
category: utility
dependencies: []
exportable: true
---

# Dashboard

> **Run locally by default.** Cloud deployment is off unless the owner explicitly enables it. Without that approval, do not push to R2/D1 or open a cloud URL.

Refresh Harness Brain Dashboard data and view it locally.

## Usage

```
/dashboard          # Collect, start local Astro dev, open localhost:4321
/dashboard fast     # Vault-only collect (skip Gmail, Calendar, GitHub, system health)
```

## Cloud steps (reference only unless the owner enables cloud deployment)

1. **Run the data collector**
   ```bash
   cd __HOME__/Websites/brain-board
   python3 scripts/collect_data.py
   ```
   - If args include `fast`, append `--fast`
   - Verify zero errors in output

2. **Push the JSON to R2** (the Worker reads this on every request)
   ```bash
   bash scripts/push_to_r2.sh
   ```
   - Uploads `scripts/dashboard-data.json` to `r2://brain-board-data/dashboard-data.json`
   - Auth: Cloudflare Global API Key from Keychain (`cloudflare-global-api-key`)

3. **Push triage items to D1** (the `/command` tab reads from this)
   ```bash
   npx tsx src/scripts/push-to-d1.ts
   ```
   - Reads `Efforts/Tasks/Active/*.md`, upserts into the `items` table of the `triage-command-center` D1 database via `wrangler d1 execute`

4. **Open in browser**
   ```bash
   open https://command.blog.example/
   ```
   - Cloudflare Access OTP login (you@personal.example only)

5. **Report summary**, one line: collectors run, errors, R2 bytes, D1 rows, timestamp

## Steps (local mode)

For offline iteration on the dashboard UI without touching the cloud:

1. Run collector (same as Step 1 above)
2. Ensure the Astro development server is bound exclusively to loopback. Do not use the unrestricted `--host` option shown below.
   ```bash
   pgrep -f "astro dev" > /dev/null 2>&1 || (cd __HOME__/Websites/brain-board && npx astro dev --host &)
   ```
3. Open `http://localhost:4321`

In local mode the Worker R2 binding is undefined, so `loadData()` falls back to reading `scripts/dashboard-data.json` from disk.

## File Locations

- **Project**: `__HOME__/Websites/brain-board/`
- **Collector**: `scripts/collect_data.py`
- **Data output (local)**: `scripts/dashboard-data.json`
- **Cloud data (R2)**: `r2://brain-board-data/dashboard-data.json`
- **Cloud URL**: `https://command.blog.example/`
- **D1 push**: `src/scripts/push-to-d1.ts`
- **R2 push**: `scripts/push_to_r2.sh`

## Architecture

```
Local computer                        Cloudflare
  collect_data.py  ----------------->  R2 brain-board-data
       |                                     |
       |                                     v
       |                              Worker (command.blog.example)
       |                                     |
       |                              loads JSON on each request
       |                                     |
       v                                     v
  push-to-d1.ts  ------------------>  D1 triage-command-center
                                            |
                                            v
                                     /command page (Kanban)
```

The Worker fetches `dashboard-data.json` from R2 on every request and renders it via Astro SSR (`prerender = false` on every tab page). The `/command` Kanban reads vault tasks from D1.

## Collector Modules

New collectors are automatically picked up by the orchestrator. Add to `collect_data.py` `COLLECTORS` dict.

| Collector | Data Key | Speed | Tab |
|-----------|----------|-------|-----|
| vault_tasks | tasks | fast | Overview, Tasks |
| vault_inbox | inbox | fast | Overview |
| vault_content | content | fast | Overview |
| vault_sessions | sessions | fast | Overview, Activity |
| vault_automations | automations | fast | Overview, Automations |
| vault_memory | memory | fast | Overview, Knowledge |
| vault_knowledge | knowledge | fast (~3s) | Overview, Knowledge |
| vault_triage | triage | fast | Triage |
| vault_agent | agent | fast | Agent |
| vault_skills | skills_data | fast | Skills |
| vault_hooks | hooks_data | fast | Hooks |
| strategic | strategic | fast | Overview (incl. daily brief) |
| vault_insights | insights | slow | Insights |
| calendar | calendar | slow | Overview |
| gmail | email | slow | Overview |
| gmail_preview | gmailPreview | slow | Triage |
| github | github | slow | Overview |
| system_health | systemHealth | slow | Overview |

## Adding New Collectors

1. Create `scripts/collectors/<name>.py` with a `collect() -> dict` function
2. Add import + registry entry in `scripts/collect_data.py`
3. Data is automatically available via `loadData()` in Astro pages as `(data as any).<key>`
4. No need to update `data.ts` interface (extra keys are auto-copied through `mergeWithPlaceholder`)

## Daily refresh

The cloud copy changes only when someone runs `/dashboard` (collect, push to R2, push to D1). Nothing runs it on a schedule.
