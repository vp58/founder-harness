---
name: google-search-performance
description: Google Search Console and GA4 page-level performance helper for YourCompany SEO workflows. Uses read-only OAuth in macOS Keychain through get-secret.sh.
user-invocable: false
allowed-tools: Read, Bash
version: 1.1
last_updated: 2026-09-05
exportable: true
---

# Google Search Performance API Helper

Use this helper when a workflow needs real Google page-performance data for a URL:
- Google Search Console clicks, impressions, CTR, position, query deltas
- URL Inspection indexation status
- GA4 organic landing-page traffic trends

This helper is read-only. It does not mutate Google properties.

## P0: Multi-account enumeration before reporting access denial

Before declaring a GSC property or GA4 property inaccessible:

1. Enumerate every Google account configured for GSC / GA4 access (work + personal + any agency accounts).
2. Try the property lookup on each authorized account in the configured priority order:
   - The configured work account for YourCompany properties (e.g., `sc-domain:company.example`, GA4 `<GA4_PROPERTY_ID>`) 
   - The personal account, if configured, for properties it manages
   - any other configured account
3. The OAuth Keychain item `google-seo-token` is account-specific. If a property is missing from one token, regenerate the token under the account that owns the property rather than reporting the property as gone.
4. Only after ALL accounts return 403/no-such-property may you surface as a missing-property gap, with the exact remediation: which account should be granted GSC user access and at what permission level.

Default-one-account-only is wrong. Reference: memory rule `feedback_check_all_google_accounts`.

## Credentials

The owner signs in once, in Terminal. An agent never does:

```bash
python3 x_System/Scripts/google-setup/setup.py seo          # reading Search Console and Analytics
python3 x_System/Scripts/google-setup/setup.py seo-write    # only if sitemaps should be handed in too
```

It uses the same Google client as mail, from `x_System/Skills/_setup_guides/google-workspace.md`. Turn on the Search Console and Analytics Data APIs in that Google project first. The sign-ins are kept in the key store as `google-seo-token` and `google-seo-write-token`. A scheduled job can read them only while this computer is unlocked.

Default YourCompany properties:
- GA4: `properties/<GA4_PROPERTY_ID>`
- GSC: `sc-domain:company.example`

## Wrapper

Primary wrapper:

```bash
python3 x_System/Skills/utilities/api/google-search-performance/scripts/fetch_page_metrics.py \
  --url https://company.example/employee-onboarding-email-templates/
```

Optional flags:
- `--ga-property properties/<GA4_PROPERTY_ID>`
- `--gsc-site sc-domain:company.example`
- `--windows 7,14,30,90,365`
- `--pretty`

## Shared SEO gates built on this access

- `x_System/Scripts/seo_gsc_cannibalization.py --site site-b|company.example|yourproduct --keyword "<kw>"`: run before ANY new page. Returns `refresh <url>` when an existing page already earns impressions or clicks for the keyword or a close variant (90 days), else `new page OK`.
- `x_System/Scripts/seo_content_diff_gate.py`: run before any live edit (no GSC needed).

## Output Contract

The script returns JSON with:
- normalized URL/path
- GA4 window summaries with prior-window deltas
- GSC window summaries with prior-window deltas
- GSC query winners/losers for the 30-day window
- URL Inspection result when available
- derived `index_status`

If one source fails, the script returns partial data plus explicit errors.

## Notes

- GA4 is measured using organic landing-page sessions, which is the most useful SEO traffic view for page analysis.
- GSC query deltas compare the trailing 30 days against the immediately preceding 30 days.
- URL Inspection is attempted for the exact URL and reported separately from the heuristic `index_status`.

[[Work]]

## GA4 404 separation

GA4 CAN tell a 404 from a live page on company.example. The WordPress error template
sets a distinct page title ("Page not found - YourCompany ..."), which GA4
stores in the pageTitle dimension, so filtering pageTitle CONTAINS "Page not
found" isolates error traffic per URL. No property or site change is required.
Use scripts/ga4_404_report.py (--by-month for trend, --path to scope one URL).
Exclude intentionally retired URL prefixes (e.g., deliberate 410 culls) by default.

## YourProduct website traffic

product.example measures visitors with GA4 through Google Tag Manager `GTM-XXXXXXXX` (also Fullstory and the HubSpot tracking code). It does NOT load PostHog; PostHog only appears in an integrations list on the site.

- Use the configured GA4 property `properties/<PRODUCT_GA4_PROPERTY_ID>` and web stream. Interpret hourly dimensions in the property's time zone.
- Verify that `google-seo-token` has `analytics.readonly` access to the property.
- Run: `python3 x_System/Skills/utilities/api/google-search-performance/scripts/product_traffic.py` for users by day and hour, source/medium, pages, events and realtime.
- Signup funnel event: `yourproduct_signup_started` (signup button clicks). Completed signups live in HubSpot.
- Standard reports lag a few hours; use the realtime report for the last 30 minutes.
- GA4 is the primary traffic route; Cloudflare zone analytics require a Cloudflare API token with Zone > Analytics > Read.
