---
name: seedance-kling-addon
description: "Experimental add-on: generate short Seedance or Kling motion clips, then finish the film in HyperFrames. Used when Veo is unavailable or the owner asks for these models. Behind the paid-generation preflight. Never spend without their OK."
lane: experimental
engine: seedance-or-kling+hyperframes
version: 1.1
last_updated: 2026-12-20
---

> **Google AI Ultra.** If the owner has access and the shot is provider-flexible, check direct Flow/Veo before a new paid route or on confirmed Higgsfield shortage or outage. Follow [the independent fallback check](../../_contracts/paid-generation-preflight.md#google-ai-ultra). This is not Veo via Higgsfield. Never switch a pinned model, bypass a pause, or resubmit an unresolved job.

# Seedance / Kling add-on (finishes in HyperFrames)

Paid video models are an **add-on**, never the base, for YourCompany studio work and Daily Business Explainers. This recipe exists so we can still generate a few motion clips when Veo is unavailable through the configured provider.

**Seedance** and **Kling** are paid AI models that turn a still (or a text prompt) into a short moving clip. **HyperFrames** is our usual code renderer: it can take those clips, add captions, and assemble a branded MP4.

## When to use it

- A job needs a few generated motion beats (a character moment, a product move) that the configured motion tools cannot draw in code.
- Veo or Omni Flash is unavailable through the owner's Gemini configuration, or the owner prefers Seedance / Kling for the shot.
- Not for a full talking-head UGC ad (use `experimental/varg-ugc-ad`).
- Not as a silent replacement for `hf-studio-cut` or `biz-explainer-motion-design`.

## Workflow (once a provider is funded)

1. Paid-generation preflight: provider, model, seconds, retakes, all-in estimate, cap, the owner's yes. (`../../_contracts/paid-generation-preflight.md`)
2. Start from approved stills (`marketing/create/image`, or an already approved keyframe). For YourProduct, follow `../../_contracts/product-character-anchoring.md`.
3. Generate one short clip per beat. Prefer image-to-video with a first frame (and a last frame when the API allows). Re-feed identity references every shot. Do not chain clip-to-clip from last frames.
4. Run the continuity checklist (`../../_contracts/ai-shot-continuity-checklist.md`) and any YourProduct drift gates.
5. Drop keepers into a HyperFrames composition for captions, typography, safe zones, and the native 16:9 / 9:16 / 4:5 rebuilds. Then the usual delivery gates and Video Lab.

## Provider options (subject to access and spend approval)

Pick one, and only after the preflight:

- **fal.ai** as a gateway (common for Kling and sometimes Seedance).
- **Pexo** (Experimental vault skill `vendor/pexo-agent`; verify the current plan and available credits before use).
- **Higgsfield** once its connector is live (`experimental/higgsfield`).
- Official Seedance or Kling APIs, if those keys exist later.

Verify an authorized access route for recipe `seedance-frame-remix` before use. This add-on does not establish one. If no key is available, stop and list the exact signup or key the owner would need.

## Cost planning figures (from earlier research, not a live quote)

Quote a live estimate before any run. Rough published numbers to start a preflight:

- Seedance 2.5, 5 seconds: about $0.64 at 480p to $3.42 at 1080p (varg published figures).
- Kling 4, 15 seconds at 720p: about $2.36.
- A 15-second UGC-style clip with retakes: often $1.20 to $6.

## Default spending restrictions

No fal, Seedance, Kling, Pexo, or Higgsfield spend is authorized by default. Do not sign up. Do not generate a test clip until the owner approves one preflight and names the provider.
