# Google Ads Account Setup

## Working path (Explorer access live, real accounts readable)

Agents reach the Google Ads API directly, read only, with no MCP server and no developer token file:

```
python3 x_System/Skills/marketing/google-ads/scripts/gads.py probe       # health check
python3 x_System/Skills/marketing/google-ads/scripts/gads.py accounts    # every account, live names
python3 x_System/Skills/marketing/google-ads/scripts/gads.py campaigns --days 30
python3 x_System/Skills/marketing/google-ads/scripts/gads.py gaql --customer 5550100100 "SELECT ..."
python3 x_System/Skills/marketing/google-ads/scripts/gads_pulse.py --dry-run   # the daily pulse, posts nothing
```

| Piece | Value | Status |
|-------|-------|--------|
| Identity used for API calls | `you@company.example`, through the SEO Google token (Keychain `harness-secret` / `google-seo-token`) | Check that the `adwords` scope is granted |
| Cloud project | Number `<PROJECT_NUMBER>`, project id `<PROJECT_ID>` (the vault's shared OAuth project) | Google Ads API enabled |
| Who administers the project | **The Cloud project admin account** (may differ from the API token identity). OAuth clients and Explorer access are managed under that admin account | Note: access level belongs to the GCP project itself, so it does not matter which project admin submitted the Explorer request |
| Project access level | **Explorer** (real-account reads work shortly after approval) | 2,880 operations a day on real accounts, plenty for reporting |
| Developer token | Not needed. Proven live: production reads work with no developer token once the project left Test | n/a |
| Cost | Google Ads API is free. No metered spend | n/a |

Accounts (example structure):

| Customer ID | Name | State |
|-------------|------|-------|
| `555-010-0100` | YourCompany | Active. Brand, core, and competitor campaigns |
| `555-010-0100` | **YourProduct** | Active. Standalone search campaign landing on product.example with HubSpot tracking template enabled. Not under the YourCompany manager account |
| `555-010-0100` | YourCompany (manager account) | Manager only; skipped by the pulse |
| `555-010-0100` | OLD - YourCompany (legacy) | Deactivated (CUSTOMER_NOT_ENABLED) |

Console link for the access level, if it ever drops back to Test: [Google Ads API overview](https://console.cloud.google.com/apis/api/googleads.googleapis.com/overview?project=<PROJECT_NUMBER>), opened signed in to the project admin account. `gads.py probe` exits 3 when the project is at Test.

Known third-party report (unverified): some projects upgraded after Sep 9, 2026 still return AUTHORIZATION_ERROR on real accounts. Verify access with a read-only query against the configured account.

## Daily pulse

`scripts/gads_pulse.py`, LaunchAgent `com.harness.google-ads-pulse`, 7:35 AM on the scheduled host (five minutes after the Meta report), through `run-cron.sh` as an EXEC job, so no model and no subscription use. Posts to the Discord Paid Ads Reporting thread, the Meta report's home. Designed to mirror the daily Meta Ads pulse format.

- Covers every enabled, non-manager account with an enabled campaign or 30-day spend, one block each.
- Per campaign: daily budget, yesterday's spend, cost per signup over 7 and 30 days (both end yesterday, local time), Google's own conversion count, and one call: EARLY (under 7 days old or under $50 in 30 days), CHECK ($100 or more in 30 days with no signup and no Google conversion), KEEP. Calls are recommendations only.
- Signup = a new HubSpot contact whose first or last page URL carries that campaign's `hsa_cam=<campaign id>` click tag, re-parsed exactly; company.example staff and smoke tests excluded. This serves as the primary judge for any account where Google Ads conversion tracking is not yet configured.
- Watch line, most severe first: disapproved or limited ads, enabled campaigns with no impressions yesterday, campaigns losing 20% or more of searches to budget.
- Search terms: up to 3 "block?" (7-day spend $10 or more, no conversion, brand campaigns excluded) and 3 "add?" (converted, not yet a keyword).
- Pre-post check, fail closed: campaign rows must sum to the account totals for every window to the micro; no em dash. A failed check posts nothing and exits 2 (run-cron alerts #errors). Test access posts one plain line with the console link and exits 3.
- Verified via `launchctl kickstart` (exit 0), with 30-day campaign spend totals matching an independent `gads.py campaigns --days 30` read to the cent.

## Rules

- Read only. `gads.py` only calls `listAccessibleCustomers` and `googleAds:search`, and refuses any GAQL that does not start with SELECT.
- No campaign, budget, bid, conversion or billing change through this path. Changes stay in the Google Ads UI under the ads owner, and every spend rule in CLAUDE.md applies.
- Never write a token to disk.

## History

- Verify the customer ID and any manager account through the API.
- Check for a configured developer token before diagnosing API availability.
- Verify that the authorized Google identity has the `adwords` scope.
- Check token validity, API availability and project access level separately.
- Request Explorer access from the project administrator account only with the owner's approval. Enable the daily pulse only if the owner opts in.
