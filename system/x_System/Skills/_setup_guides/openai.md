# Setup: OpenAI API Key

**What it unlocks:** Image generation (GPT Image 1.5, gold standard quality), ChatGPT models as fallback

**Used by:** pitch-deck, two-pager, flyer, one-pager, instagram, meta-ad, diagram, and any skill that generates images

## Steps

1. Go to https://platform.openai.com/api-keys
2. Click "Create new secret key"
3. Name it something like "brain-vault"
4. Copy the key (starts with `sk-`)
5. Save it to macOS Keychain (canonical location, see [[Secrets Management]]):

```bash
# Interactive user session (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents openai-api-key
```

Or as environment variable for short-lived use:
```bash
export OPENAI_API_KEY="sk-your-key-here"
```

## Verify

```bash
KEY=$(x_System/Scripts/get-secret.sh openai-api-key)
curl -s https://api.openai.com/v1/models \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$KEY") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK' if 'data' in d else 'FAIL: '+str(d))"
```

## Cost

OpenAI charges per image generated. GPT Image 1.5 costs roughly $0.02-0.08 per image depending on size. A typical pitch deck with 10 slides costs ~$0.50.

## Without this

The image skill falls back to Gemini models (if configured). If neither OpenAI nor Gemini is set up, image generation will fail entirely and any skill that requires visuals (decks, two-pagers, social posts) will be blocked.
