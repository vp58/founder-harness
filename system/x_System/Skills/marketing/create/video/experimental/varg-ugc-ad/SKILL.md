---
name: varg-ugc-ad
description: "Experimental trial of a talking-head AI UGC ad pack (varg ai-ugc-ad-video). Writes the vault recipe and workflow only. Never signs up, never spends, and never calls a paid API until the owner approves a preflight estimate for that specific run."
version: 1.0
last_updated: 2026-11-14
lane: experimental
engine: varg+hyperframes
---

# Talking-head UGC ad trial (varg)

This is an Experimental recipe. It is not a Production default. It does not replace the YourCompany Studio Kit or the Daily Business Explainer motion-design base.

**UGC** means an informal, phone-style ad where a person (here, an AI actor) talks to camera about a product.

## Why this pack (not Arcads or Pika)

## Approval and credential requirements

- **varg `ai-ugc-ad-video`** (picked): public MIT skill with a complete talking-head workflow, published credit estimates, Seedance 2.5 or Kling 4, and a finished 9:16 MP4. Upstream: https://github.com/vargHQ/skills (folder `ai-ugc-ad-video/`, 32 stars when researched). Typical published cost: about $1.20 to $6 per 15-second ad including retakes, or about 120 to 600 credits (the upstream file says 1 credit is often $0.01, but quote a live `estimate_cost` before any run).
- **Arcads Claude skill** (not picked for this first trial): most-starred ads API pack (1,681 stars), but cost claims on X were unverified, and we would still need an Arcads account and spend approval.
- **Pika official `ugc-ads` skill** (not picked): vendor-official, thinner public file, also needs a Pika account.

The vault does not vendor varg's scripts. Read the upstream `SKILL.md` when a trial is approved. Pin whatever commit you read, and do a security read before installing any third-party code (video router section 5).

## Hard rules

1. Run the paid-generation preflight first (`../../_contracts/paid-generation-preflight.md`). No VARG_API_KEY call, no MCP generate, no signup, and no spend until the owner says yes to that estimate.
2. Do not create a varg account or paste a key into a `.env` in the vault. If a key is later stored, store it in the operating system's secure credential store.
3. Finish the cut in HyperFrames when you need brand captions, a 16:9 rebuild, or YourCompany / YourProduct end cards. Generation itself should stay phone-real: no music and no burnt-in captions inside the model, per the upstream skill.
4. AI actors may demo and state facts. They must not deliver a first-person testimonial or a fake result ("I used this for two weeks and…"). Label the ad as AI-generated. TikTok Shop presenter use is out of scope.
5. Use a real product photo with a readable label. Follow the video router's script system and, for Meta ads, the Meta keyword checklist.
6. Test brief, when the owner funds a run: TB-AD (a 15-second 9:16 Meta ad for one YourCompany feature), then Video Lab.

## Access and approval requirements

- Do not create a `VARG_API_KEY` through this skill.
- Every paid test requires explicit approval.
- Before a real trial, the owner arranges authorized varg account access, stores the key in the System keychain, sets a spending cap and approves one preflight estimate for the campaign.
