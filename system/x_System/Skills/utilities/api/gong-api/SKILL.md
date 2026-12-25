---
name: gong-api
description: Direct Gong API reference for calls and transcripts, using API key auth. Includes call list, extensive call fetch, pagination, and recording extraction patterns.
user-invocable: false
allowed-tools: Read, Bash
version: 1.0
last_updated: 2026-03-02
exportable: true
---

> **Credentials note:** On macOS, use Keychain (service `harness-secret`) for this skill's credentials. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading `.txt` files directly. See [[Secrets Management]] for the canonical pattern. All new code must read credentials from the configured secure credential store rather than plaintext files.

# Gong API

Direct access to Gong call data. Use this skill when call-prep or research needs first-party Gong data instead of indirect warehouse mirrors.

> **Access failure fires the supercritical alert cascade (P0).** If a Gong call/transcript read fails for any reason (auth/401/403, API down, base URL wrong, expected recording absent), you MUST run `python3 x_System/Skills/utilities/call-recordings/scripts/recording_access_alert.py --source gong --reason "<error>" --endpoint "<exact endpoint -> status>"`. It flags CRITICAL, posts to #errors, logs today's morning brief, creates a P0 task, and stages an approval-gated escalation to your assistant, if configured (never auto-sent). Never downgrade a Gong recording failure to "checked, nothing found". Canonical recording source list: `utilities/call-recordings/CALL_SOURCES.md`.

## Credentials

Gong requires Technical Admin access to create API credentials.

Credential sources supported by the helper script:

1. Keychain accounts read through `x_System/Scripts/get-secret.sh`
- `gong-access-key`
- `gong-access-key-secret`

2. Environment variable override for local debugging only
- `GONG_BASE_URL`

The YourCompany Gong tenant host is a non-secret deployment constant,
`https://<your-tenant>.api.gong.io`, and is built into the helper as the fallback.
`gong-base-url` remains an optional Keychain override for tenant migrations.

Auth model: HTTP Basic Auth, where username is access key and password is access key secret.

## Quick Start

Use the helper script:

```bash
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py calls \
  --from 2026-02-01T00:00:00Z \
  --to 2026-03-03T00:00:00Z
```

Fetch rich call content:

```bash
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py extensive \
  --from 2026-02-01T00:00:00Z \
  --to 2026-03-03T00:00:00Z \
  --company acme
```

If pagination cursor is returned:

```bash
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py extensive \
  --from 2026-02-01T00:00:00Z \
  --to 2026-03-03T00:00:00Z \
  --cursor "<cursor-from-previous-response>"
```

## Verbatim transcripts (P0, use this, not `extensive`)

`extensive` returns topics, highlights and summaries. It does NOT return the words spoken.
For the actual verbatim transcript you must call `POST /v2/calls/transcript` with call ids.
Anything that needs quotes, verbatim wording, or a real transcript uses this and only this.

```bash
# 1. get the call ids for the window
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py calls \
  --from 2026-09-05T00:00:00Z --to 2026-09-07T23:59:59Z

# 2. pull the verbatim transcript for those ids (batch up to 100 ids)
python3 x_System/Skills/utilities/api/gong-api/scripts/gong_calls.py raw \
  --method POST --path /v2/calls/transcript \
  --body '{"filter":{"callIds":["100000000005934767"]}}'
```

Response shape: `callTranscripts[].transcript[]` is a list of monologues, each with a
`speakerId` and a `sentences[]` array of `{start, end, text}`. Join the `text` values in
order to reconstruct the transcript; map `speakerId` to names using the `parties` block
from `extensive` on the same call ids.

The filter also accepts `fromDateTime` / `toDateTime` instead of `callIds` if you want a
whole window in one request. Verified working against the Gong API.

Reporting "Gong returned summaries but no transcript" without having called
`/v2/calls/transcript` is a false negative, not an access failure. Do not fire the
recording-access alert cascade until this endpoint itself has failed.

## Direct Python Pattern

```python
import base64
import json
import urllib.parse
import urllib.request

base_url = "https://<your-tenant>.api.gong.io"
access_key = "..."
access_key_secret = "..."

token = base64.b64encode(f"{access_key}:{access_key_secret}".encode()).decode()
headers = {
    "Authorization": f"Basic {token}",
    "Content-Type": "application/json",
}

# List calls in a date range
params = urllib.parse.urlencode({
    "fromDateTime": "2026-02-01T00:00:00Z",
    "toDateTime": "2026-03-03T00:00:00Z",
})
req = urllib.request.Request(f"{base_url}/v2/calls?{params}", headers=headers)
with urllib.request.urlopen(req, timeout=30) as resp:
    calls = json.loads(resp.read())

# Extensive call payload (topics, highlights, structure, speakers)
body = {
    "filter": {
        "fromDateTime": "2026-02-01T00:00:00Z",
        "toDateTime": "2026-03-03T00:00:00Z",
    },
    "contentSelector": {
        "context": "Extended",
        "contextTiming": ["Now", "TimeOfCall"],
        "exposedFields": {
            "parties": True,
            "media": True,
            "interaction": {
                "speakers": True,
                "questions": True,
                "video": True,
                "personInteractionStats": True,
            },
            "content": {
                "structure": True,
                "topics": True,
                "trackers": True,
                "brief": True,
                "outline": True,
                "highlights": True,
                "keyPoints": True,
                "callOutcome": True,
            },
            "collaboration": {"publicComments": True},
        },
    },
}
data = json.dumps(body).encode()
req = urllib.request.Request(
    f"{base_url}/v2/calls/extensive",
    data=data,
    headers=headers,
    method="POST",
)
with urllib.request.urlopen(req, timeout=60) as resp:
    extensive = json.loads(resp.read())
```

## Call-Prep Guidance

For call-prep, do this sequence:

1. Query `/v2/calls` for date-bounded candidate calls.
2. Filter locally by attendee email, name, company domain, and title keywords.
3. Pull full context from `/v2/calls/extensive` for matching calls.
4. Extract:
- call datetime and duration
- internal and external participants
- summary, highlights, key points, and open next steps
- objections and risk signals
- direct quotes where useful

## Rate Limits

Default Gong limits are documented as:
- 3 requests per second
- 10,000 requests per day

On `429`, respect `Retry-After` before retrying.

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Missing credentials | missing Gong access-key accounts | add `gong-access-key` and `gong-access-key-secret` to Keychain |
| Auth failure | 401/403 | rotate key pair in Gong API settings and retry |
| Scope mismatch | 403 with scope error | ensure required scopes, e.g. `api:calls:read:basic` |
| Rate limit | 429 | wait `Retry-After`, retry with backoff |
| Empty call window | no calls returned | widen date range, verify timezone and filters |

## Sources

- https://help.gong.io/docs/receive-access-to-the-api
- https://help.gong.io/apidocs/retrieve-call-data-by-date-range-v2calls-2
- https://help.gong.io/docs/public-api-change-deprecating-call-action-items-in-the-extensive-endpoint

[[Work]]
