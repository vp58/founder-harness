---
date: 2026-05-31
tags:
  - Ideas
---

# YouTube Data API Setup (YourCompany and optional second channel)

Setup guide for programmatic YouTube Data API v3 access so the thumbnail/video pipeline can run via the API, not only Blotato.

Channels:
- YourCompany: <CHANNEL_ID_1>
- Optional second channel (site-b): <CHANNEL_ID_2> (Blotato account <ACCOUNT_ID> if used)

Use one Google Cloud project, enable YouTube Data API v3 once, and create one OAuth client. Authorize each channel separately while signed into its owning Google account. Each authorization gives its own refresh token. Each channel that needs custom thumbnails must be phone-verified at youtube.com/verify or custom thumbnails fail (thumbnails.set returns 403 on unverified channels).

## PART A: One-time Cloud setup (the owner only)

1. console.cloud.google.com, log in with any Google account (project owner does NOT need to own either channel).
2. Create project, e.g. "yourco-youtube-api".
3. APIs & Services > Library > "YouTube Data API v3" > Enable.
4. APIs & Services > OAuth consent screen:
   - User type: External.
   - App name, support email, developer email.
   - Audience/Publishing: Testing mode is fine (avoids Google app-verification review) but refresh tokens can expire after 7 days in Testing. Add both channel-owner emails as Test users. For long-lived tokens, Publish app (Production); unverified app still works for your own accounts with a click-through warning.
5. APIs & Services > Credentials > Create credentials > OAuth client ID:
   - Application type: Desktop app.
   - Download the JSON (client_id + client_secret). Do NOT commit in plaintext. Import to Keychain.

## PART B: Per-channel authorization (run TWICE)

Scopes: `https://www.googleapis.com/auth/youtube.upload` (covers thumbnails.set and videos.insert) plus `https://www.googleapis.com/auth/youtube` (covers videos.update / metadata edits).

**Scope planning.** Check caption permissions separately from video upload permissions. Review the following scopes against the intended operations:

- `https://www.googleapis.com/auth/youtube`
- `https://www.googleapis.com/auth/youtube.upload`
- `https://www.googleapis.com/auth/youtube.force-ssl` (captions read/insert/update/delete, comments, playlist writes)
- `https://www.googleapis.com/auth/youtube.readonly`
- `https://www.googleapis.com/auth/yt-analytics.readonly`
- `https://www.googleapis.com/auth/yt-analytics-monetary.readonly`

Grant the approved scopes in one attended consent per channel. Canonical list in code: `x_System/Scripts/google_scopes.py` (`YOUTUBE_FULL`). 

Prereq per channel: complete youtube.com/verify (phone code) while logged into THAT channel's account.

B-1 YourCompany (<CHANNEL_ID_1>):
   a. Confirm which Google login owns this channel (check studio.youtube.com).
   b. Phone-verify at youtube.com/verify.
   c. Run token-exchange helper with Part A client JSON; it prints a consent URL.
   d. Open URL in browser logged into the YourCompany channel account, approve, paste code back.
   e. Helper exchanges code for a YourCompany-channel refresh token.

B-2 Optional second channel, site-b (<CHANNEL_ID_2>):
   Repeat a-e while signed into the Google account that owns the second channel. If you use Blotato, verify the channel mapping for account <ACCOUNT_ID>.

Result: two refresh tokens, one per channel, same OAuth client.

## PART C: Store in Keychain + verify

1. Keychain (harness-secret service), never plaintext:
   - youtube-oauth-client (client_id + client_secret JSON)
   - youtube-refresh-token-yourco
   - youtube-refresh-token-site-b
   Read via get-secret.sh. Delete downloaded client JSON after import.
2. Verify: channels.list?mine=true should return the correct channel id per token. Then a thumbnails.set on a test video to confirm write + phone-verification.

## Quota / limits

- 10,000 units/day per Cloud project, shared across both channels.
- thumbnails.set ~50 units, videos.insert ~1600 units, channels.list ~1 unit.
- Roughly 200 thumbnail sets/day or ~6 full uploads/day on free tier.
- Thumbnail file: max 2MB, image/jpeg or image/png.

## Tradeoff

A publishing integration may already handle uploads and new-video thumbnails. The YouTube Data API path only earns its keep for: (a) custom thumbnails on existing/old videos, (b) bulk back-catalog operations, (c) coverage for channels outside the publishing integration.

## Open items

- Which Google login owns the YourCompany channel?
- If you have a second channel, which Google login owns it?

Sources:
- [Thumbnails: set | YouTube Data API](https://developers.google.com/youtube/v3/docs/thumbnails/set)
- [OAuth 2.0 for Mobile & Desktop Apps | YouTube Data API](https://developers.google.com/youtube/v3/guides/auth/installed-apps)
