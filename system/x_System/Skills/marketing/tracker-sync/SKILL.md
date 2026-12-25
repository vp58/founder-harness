# YourProduct Marketing Projects Tracker Sync

Keeps the shared Google Sheet "YourProduct Marketing Projects" (Tracker tab, id `GOOGLE_FILE_ID`) current from the vault, automatically.

## What it does

`scripts/sync_product_marketing_projects.py`, run daily by launchd (`com.harness.product-marketing-tracker-sync`, 05:37 local):

1. Scans `Efforts/Tasks/**` for task files whose `project:` frontmatter starts with `YourProduct Marketing Projects`.
2. For tracked rows (state-mapped file -> Sheet row): updates Next Action (F), Epic (J), and Status (D, only to "Done (vault)" when the task file leaves `Active/`). Every update is three-way guarded: a cell is written only if its current Sheet value equals what the script last saw/wrote. A team edit wins; the script flags the drift in column K ("Vault Sync") and the log instead of overwriting.
3. New task files with the project prefix get a new Sheet row appended automatically (fixed-range write, never append-flatten).
4. Row identity is verified before any write (Project cell must match state); on mismatch the row is skipped with an error log. Never deletes or reorders rows. Empty diff writes nothing.

## Safety guarantees (P0)

- Team manual edits in the Sheet are NEVER clobbered; drift is flagged, not overwritten.
- Quiet cron: no Discord/Slack sends; log only. Drift surfaces via column K and the log.
- One-way core (vault -> Sheet). Two-way sync (Sheet edits back into vault files) is deliberately NOT automated: ambiguity between "team fact" and "vault fact" makes silent vault writes unsafe. Drift flags are the human merge queue.

## Paths

- Script: `x_System/Skills/marketing/tracker-sync/scripts/sync_product_marketing_projects.py`
- Plist: `~/Library/LaunchAgents/com.harness.product-marketing-tracker-sync.plist`
- State: `~/Library/Application Support/harness/product-marketing-tracker-sync-state.json`
- Log: `~/Library/Logs/harness/product-marketing-tracker-sync.log`
- Auth: `x_System/Scripts/gws-acct work`, Sheet lives on the Marketing shared Drive.

## Manual run

```
python3 x_System/Skills/marketing/tracker-sync/scripts/sync_product_marketing_projects.py
```


