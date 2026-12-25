# Veo model status (updated 2026-11-14)

The 404s on the API key were caused by dead model ids, not (or not only) a missing key.

## What we used

Vault scripts and skills still named the Gemini API **preview** ids:

- `veo-3.1-generate-preview`
- `veo-3.1-fast-generate-preview`
- `veo-3.1-lite-generate-preview` (default in `videos/biz-daily-shared/veo_shot.py`)

`marketing/create/video/production/remotion/product-pipeline/SKILL.md` still tells `animate_image.py` to use `veo-3.1-fast-generate-preview`.

## What Google published (checked 2026-11-14, no paid calls)

Source: the public Veo 3.1 Gemini API docs.

- Those three **preview** ids in the Gemini API were **shut down on October 22, 2026**.
- Google's migration note: use **Gemini Omni Flash** (`gemini-omni-1.2-flash`) on the Gemini API, or the generally available Veo 3.1 models on the **Gemini Enterprise Agent Platform** (Vertex-style), whose ids are:
  - `veo-3.1-generate-001`
  - `veo-3.1-fast-generate-001`
  - `veo-3.1-lite-generate-001`
- The same docs page is messy: code samples still show the preview ids, and a "Model versions" table still lists "Veo 3.1 Preview (Deprecated)". Trust the shutdown banner over the samples.

We did **not** call the paid generate endpoint, and we did **not** list models against the live `gemini-api-key` (the key is stored in a secure keychain). So we have not yet proved which, if any, of the new ids the current key can see.

## Checking model availability (list only)

A standard Gemini API key may see no Veo ids (preview or GA) and only expose Gemini Omni Flash models (`generateContent`, `countTokens`); in that case, Veo GA requires Gemini Enterprise / Vertex, and Omni Flash is the reachable option. Omni Flash pricing is not confirmed. Any Omni Flash run still needs an approved preflight.

## What to do next (original instructions)

After reading this file, run a **list-only** check. It must not generate a video:

```bash
# From the repo root. Prints model names only.
python3 x_System/Skills/marketing/create/video/_contracts/scripts/list_veo_models.py
```

Then tell the assistant which ids appeared (Veo GA, Omni Flash, or none). Until that list is in this task file:

- Do not run Veo or Omni Flash generation.
- Default `VEO_MODEL` in `veo_shot.py` is no longer a preview id; the script exits if you pass a shut-down preview id.
- Recipe `product-character-veo` stays Candidate. It still uses the anchoring rules in `product-character-anchoring.md`.
- If the consumer Gemini key cannot see Veo or Omni Flash, options are: enable those models on the Google account, use Gemini Enterprise / Vertex, or use the Seedance/Kling add-on recipe instead (`experimental/seedance-kling-addon`).

## Prices (still the last written vault figures, not re-verified)

Until a new price sheet is confirmed, use the figures in `product-character-anchoring.md` only as a planning estimate, and say so in the preflight. Omni Flash pricing was not confirmed in this pass.

## Continuity

YourProduct and any other generated-character work still follows `product-character-anchoring.md` and `ai-shot-continuity-checklist.md`, whatever model is used.
