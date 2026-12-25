# distribute module (v1-scaffold, NOT YET LIVE)

End-to-end publish/distribution. Two backends, one per destination class:

## YouTube (YourCompany main channel + Shorts)
- Channel id `<YOUR_YOUTUBE_CHANNEL_ID>`, NOT in Blotato.
- Publish via the existing orchestrator:
  `marketing/channels/youtube/publish/scripts/publish_video.py --channel yourco ...`
  which wraps `marketing/channels/youtube/api/scripts/yt_publish.py` (Keychain
  `youtube-refresh-token-yourco`). Master = landscape, Shorts = vertical derivative.
- DEFAULT PRIVACY: private/unlisted until the QA gate clears (never auto-public).

## Social (TikTok, LinkedIn YourCompany page, Facebook, Instagram, X)
- Via Blotato: `utilities/api/blotato-api/scripts/post.py` (start `--dry-run`).
- Per-platform draft copy is generated per channel and held for approval.
- Media must be a public URL (Drive `uc?export=download&id=...` form).

## Connection checklist before social goes live
- Instagram: connect in Blotato before enabling Reels distribution.
- Facebook: verify the YourCompany Facebook page is connected (not personal pages).
- TikTok / X: verify YourCompany-branded handles are connected (not personal handles).
- LinkedIn: verify the YourCompany company page is connected (page id <LINKEDIN_PAGE_ID>, account <ACCOUNT_ID>).
- YouTube: the YourCompany channel is published via yt_publish.py, NOT Blotato (keep any
  personal or secondary Blotato YouTube accounts separate from YourCompany).

## To HARD-SWAP
Build a new sibling `modules/distribute-v2/` and repoint
`production.json` -> `stages.distribution.production`.

## Publish gate
This module MUST NOT post to any public channel without the owner's chosen QA gate
(see SKILL.md "Daily loop + publish gates"). Default recommendation: auto-generate
+ auto-derive + hold all formats as drafts, request Discord approval, then distribute.
