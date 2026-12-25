# Setup: Gong (Call Recordings)

**What it unlocks:** Pull call recordings and transcripts, call prep with meeting context

**Used by:** call-recordings, gong-api, call-prep

## Steps

1. Log in to Gong as an admin
2. Go to Company Settings > API
3. Generate an API key pair (access key + secret)
4. Save all three to macOS Keychain (see [[Secrets Management]]):

```bash
# User-level storage (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents gong-access-key
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents gong-access-key-secret
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents gong-base-url
```

## Verify

```bash
ACCESS=$(x_System/Scripts/get-secret.sh gong-access-key)
SECRET=$(x_System/Scripts/get-secret.sh gong-access-key-secret)
BASE=$(x_System/Scripts/get-secret.sh gong-base-url)
curl -s "$BASE/v2/calls" -u "$ACCESS:$SECRET" -H "Content-Type: application/json" -d '{"filter":{"fromDateTime":"2026-01-01T00:00:00Z"}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK -', len(d.get('calls',[])), 'calls') if 'calls' in d else print('FAIL:', d)"
```

## Without this

Call prep won't include transcript context from previous meetings. The call-recordings skill won't be able to pull recent calls for the morning pulse.
