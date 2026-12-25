---
name: zoom-api
description: Direct Zoom API reference for cloud recordings, meetings, participants, and users via Server-to-Server OAuth. Account-level read access for call tooling.
user-invocable: false
allowed-tools: Read, Bash
version: 1.0
last_updated: 2026-06-03
exportable: true
---

> **Credentials note:** All Zoom credentials live in macOS Keychain (service `harness-secret`). Read them via `x_System/Scripts/get-secret.sh <name>`. Never write secret values to disk. See [[Secrets Management]] for the canonical pattern.

# Zoom API

Server-side read access to the org's Zoom: cloud recordings, meetings, participants, and users. Built for call tooling and meeting-recording access.

## Integration mechanism: Server-to-Server OAuth

For programmatic, no-user-interaction read access to an account's data, Zoom's mechanism is a **Server-to-Server OAuth** app, created in the Zoom App Marketplace by an account admin. It yields three credentials:

- Account ID
- Client ID
- Client Secret

These are stored in Keychain under exactly these names:

- `zoom-account-id`
- `zoom-client-id`
- `zoom-client-secret`

## Token flow

POST to the token endpoint with HTTP Basic auth (`client_id:client_secret`), grant type `account_credentials`:

```
POST https://zoom.us/oauth/token?grant_type=account_credentials&account_id=<ACCOUNT_ID>
Authorization: Basic base64(client_id:client_secret)
```

The response is a short-lived (about one hour) bearer token. Use it against `https://api.zoom.us/v2`. The helper fetches a fresh token on every invocation, so there is no token cache to manage.

## Scopes to request in the app

Select these (or the closest current granular equivalents) in the app's Scopes tab. Zoom renamed scopes to a granular `resource:action:scope` form; the app UI shows the exact strings. Intent and the typical granular names:

- Read cloud recordings, org-wide: `cloud_recording:read:list_account_recordings:admin`
- Read cloud recordings, per user: `cloud_recording:read:list_user_recordings:admin`
- Read meetings: `meeting:read:list_meetings:admin`
- Read users (resolve emails to userIds): `user:read:list_users:admin`
- Read participant reports (optional, who attended): `report:read:list_meeting_participants:admin`

If a granular name does not match, pick the equivalent classic scope (`recording:read:admin`, `meeting:read:admin`, `user:read:admin`, `report:read:admin`). The intent is account-level read of recordings, meetings, users, and participation.

## Quick start

Once credentials are in Keychain:

```bash
# Sanity check: fetch a token (prints the bearer string; debug only)
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py token

# List org-wide cloud recordings in a date window (needs admin recording scope)
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py account-recordings \
  --from 2026-06-01 --to 2026-06-03

# Per-user cloud recordings
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py recordings \
  --user someone@example.com --from 2026-06-01 --to 2026-06-03

# List account users (resolve who has recordings)
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py users

# A user's meetings
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py meetings --user me --type previous_meetings

# Raw GET against any v2 path
python3 x_System/Skills/utilities/api/zoom/scripts/zoom_api.py raw --path /users/me
```

## Direct Python pattern

```python
import base64, json, urllib.parse, urllib.request

account_id = "..."; client_id = "..."; client_secret = "..."
params = urllib.parse.urlencode({"grant_type": "account_credentials", "account_id": account_id})
basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
req = urllib.request.Request(
    f"https://zoom.us/oauth/token?{params}", data=b"", method="POST",
    headers={"Authorization": f"Basic {basic}"},
)
token = json.loads(urllib.request.urlopen(req).read())["access_token"]

req = urllib.request.Request(
    "https://api.zoom.us/v2/accounts/me/recordings?from=2026-06-01&to=2026-06-03",
    headers={"Authorization": f"Bearer {token}"},
)
recordings = json.loads(urllib.request.urlopen(req).read())
```

## Notes on cloud recordings

- Recordings exist only if the meeting was recorded to the Zoom cloud (not local). Local recordings are not reachable by API.
- Each recording object has `recording_files[]` with `download_url`. To download a file, append `?access_token=<token>` to the `download_url` or send the bearer header.
- The org-wide `account-recordings` endpoint windows to about a month per call; page with `next_page_token` for larger ranges and loop per-user if needed.

## Rate limits

Zoom rate limits by plan tier and endpoint category. Recording and report endpoints are "Heavy" or "Resource-intensive" with lower per-day caps. On `429`, respect `Retry-After`.

## Error handling

| Failure | Detection | Recovery |
|---|---|---|
| Missing credentials | helper exits with named missing Keychain accounts | add `zoom-account-id`, `zoom-client-id`, `zoom-client-secret` to Keychain |
| Bad credentials | token fetch 400 `invalid_client` | verify the three values and that the app is Activated |
| Scope mismatch | 4xx with scope error | add the missing scope in the app, re-activate, retry |
| No recordings | empty `meetings`/`recording_files` | meeting was not cloud-recorded, or widen the date window |
| Rate limit | 429 | wait `Retry-After`, retry with backoff |

## Setup checklist (admin, one time)

1. Go to https://marketplace.zoom.us/ and sign in as account admin.
2. Develop > Build App > Server-to-Server OAuth.
3. Name the app (e.g. "Harness Read"), fill basic info.
4. Scopes tab: add the recording / meeting / user / report read scopes above.
5. Activate the app.
6. Copy Account ID, Client ID, Client Secret from the App Credentials tab.
7. Store them in Keychain under `zoom-account-id`, `zoom-client-id`, `zoom-client-secret`.

Docs: https://developers.zoom.us/docs/internal-apps/s2s-oauth/

[[Work]]
