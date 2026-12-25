---
name: canva-api
description: Canva Connect API - template search with AI-ranked suggestions, image autofill, and PNG export. Covers brand template discovery, top-3 + auto-pick recommendation, element replacement, and download.
user-invocable: false
allowed-tools: Read, Bash
version: 1.0
last_updated: 2026-04-05
exportable: true
---

> **Credentials note:** Store credentials in macOS Keychain. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading `.txt` files directly. Follow the documented credential management pattern. Use Keychain for all credential access.

# Canva API Skill

Provides programmatic access to Canva's Connect API for brand template search, image replacement, and PNG export.

## Credential Setup

Retrieve the Canva access token through the secret helper using the configured secret name:

```
x_System/Scripts/get-secret.sh <canva-secret-name>
```

Store the raw access token in Keychain without quotes or trailing newlines. Canva uses OAuth 2.0; obtain the token from the Canva Developer Portal under your app's credentials.

**Required OAuth scopes:**
- `asset:read` - read brand templates
- `asset:write` - upload replacement images
- `design:content:read` - read template elements
- `design:content:write` - autofill / replace elements
- `design:meta:read` - read design metadata

## Main Script

All operations go through:

```
x_System/Skills/utilities/api/canva-api/scripts/canva.py
```

## Modes

### 1. Suggest (interactive: shows top 3, prompts for pick)

```bash
python3 x_System/Skills/utilities/api/canva-api/scripts/canva.py suggest \
  --query "LinkedIn post with product screenshot" \
  --image /path/to/image.png
```

Returns:
- Top 3 ranked templates with name, thumbnail URL, match score, and reason
- Highlighted #1 pick
- Prompts user to confirm or choose another

### 2. Auto-pick (non-interactive: picks #1 and proceeds)

```bash
python3 x_System/Skills/utilities/api/canva-api/scripts/canva.py suggest \
  --query "LinkedIn post with product screenshot" \
  --image /path/to/image.png \
  --auto
```

Picks the highest-ranked template, replaces the first image element, exports PNG without any prompts.

### 3. Fill a specific template

```bash
python3 x_System/Skills/utilities/api/canva-api/scripts/canva.py fill \
  --template-id <BRAND_TEMPLATE_ID> \
  --image /path/to/image.png \
  --output /path/to/output.png
```

### 4. List all brand templates

```bash
python3 x_System/Skills/utilities/api/canva-api/scripts/canva.py list
```

Dumps all available brand templates with IDs, names, and thumbnail URLs.

## Template Ranking Logic

Templates are ranked against the query using a hybrid score:

1. **Keyword match** (40%) - query terms matched against template title/tags
2. **Dimension heuristic** (30%) - aspect ratio matched to query context (LinkedIn = 1:1 or 1.91:1, Story = 9:16, etc.)
3. **Recency** (15%) - recently modified templates ranked higher
4. **Image slot count** (15%) - templates with exactly one image slot ranked higher for single-image use cases

The #1 pick is the highest composite score. The top 3 are always shown in suggest mode.

## Output

Exported PNG is saved to:
- `--output` path if specified
- Otherwise: `x_System/Attachments/canva-exports/<template-name>-<timestamp>.png`

## API Endpoints Used

| Operation | Endpoint |
|-----------|----------|
| List brand templates | `GET /v1/brand-templates` |
| Get template detail | `GET /v1/brand-templates/{templateId}` |
| Upload image asset | `POST /v1/asset-uploads` |
| Autofill (create design) | `POST /v1/autofills` |
| Poll autofill job | `GET /v1/autofills/{jobId}` |
| Export design | `POST /v1/exports` |
| Poll export job | `GET /v1/exports/{exportId}` |
| Download PNG | direct URL from export result |

Base URL: `https://api.canva.com/rest/v1`

## Error Handling

- `401` - token expired or missing scope. Re-authenticate via Canva Developer Portal.
- `403` - template not in your brand kit, or wrong account.
- `429` - rate limited. Script backs off with exponential retry (3 attempts).
- Autofill/export jobs are async. Script polls every 2s with a 60s timeout.

## Workflow (Agent Step-by-Step)

When a user asks to update a Canva template with an image:

1. Verify that the secret helper can retrieve the Canva token without displaying it. If unavailable, direct the user to developers.canva.com for OAuth setup.
2. Determine mode: if user specifies a template ID, use `fill` mode. Otherwise use `suggest`.
3. For `suggest`: run with `--query` describing the use case and `--image` path.
4. Present top 3 to user. Confirm #1 pick unless `--auto` was passed.
5. Run `fill` with confirmed template ID + image path.
6. Report output PNG path and open in Finder.
