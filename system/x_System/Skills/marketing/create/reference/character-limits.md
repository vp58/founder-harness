# Character Limits: Single Source of Truth

This is the canonical, dated, sourced reference for current character limits across every channel we publish to. Channel skills (`marketing/create/{linkedin,tweet,twitter-thread,x-article,instagram,tiktok,youtube,meta-ad,video/*}`), the publish skill (`marketing/post`), and comms skills (`comms/slack`, `utilities/api/discord-api`) all reference this file rather than duplicating the numbers.

**Last verified:** 2026-05-01
**Verification source:** Web research run 2026-04-25 (see Sources section at bottom)
**Re-verify cadence:** Every 90 days, or when a skill update detects API rejection that contradicts a number here.

## Why this file exists

Enforce the 3,000-character LinkedIn post limit while composing, before approval and API submission. Any revision after approval must go through the standard re-approval cycle before resubmission.

This file plus the Compose-Time Enforcement Protocol below prevents that class of failure structurally.

---

## Compose-Time Enforcement Protocol (Mandatory)

Every channel skill MUST enforce this protocol during drafting. The compose-time check is the primary gate. The pre-publish check in `marketing/post` is the safety net.

### After every draft (initial AND every revision):

1. **Run exact byte count:** `echo -n "$DRAFT" | wc -c`
2. **Compare to platform cap below.**
3. **If count > cap:** redraft tighter. Do NOT present an over-cap draft to the owner. Do NOT present and propose to "trim later."
4. **If count > buffer (within 50 of cap):** present with explicit `char-count: N / cap: M` flag and propose specific cuts before user review.
5. **Record verified count** in working doc YAML frontmatter:
   ```yaml
   char-count: N
   char-cap: M
   char-cap-source: marketing/create/reference/character-limits.md (verified YYYY-MM-DD)
   ```

### Buffer rule

Compose to `cap - 50` characters. The 50-char buffer absorbs:
- Multi-byte emoji encoding (some platforms count bytes, some count grapheme clusters)
- Trailing whitespace from copy-paste
- URL auto-shortening that may add or subtract chars depending on platform
- Last-mile typo fixes during review

If the platform has a small cap (under 500), use a 5% buffer instead of fixed 50.

### Failure mode: over-cap draft

A draft that exceeds the cap is a **research note**, not a draft. Do not present it. Redraft. If repeated redrafts cannot land under the cap, the idea is wrong-sized for the channel and should either be cut or moved to a longer-form channel (e.g. LinkedIn to LinkedIn Article, X tweet to X Article).

---

## Hard Caps Table (Verified 2026-04-25)

### Social Posts

| Channel | Hard Cap | Recommended | Fold / Truncation | Skill |
|---|---|---|---|---|
| LinkedIn personal post (text) | **3,000** | 1,200-1,600 | ~210 desktop / ~140 mobile | `marketing/create/linkedin` |
| LinkedIn comment | 1,250 | n/a | n/a | `marketing/create/linkedin` |
| LinkedIn article (long-form) | 125,000 | 1,000-2,000 words | N/A | `marketing/create/linkedin` |
| LinkedIn connection request note | 300 | n/a | n/a | `marketing/create/linkedin` |
| LinkedIn InMail subject | 200 | n/a | n/a | (Premium/Sales Nav only) |
| LinkedIn InMail body | 1,900 | n/a | n/a | (Premium/Sales Nav only) |
| LinkedIn 1:1 message (1st-degree) | 8,000 | n/a | n/a | n/a |
| LinkedIn Sponsored Content intro text | 600 (some formats 255) | 150 | mobile truncates ~150 | `marketing/create/meta-ad` (cross-ref) |
| LinkedIn Sponsored Content headline | 70 | 50-60 | hard truncation, no "see more" | n/a |
| Tweet / X post (Premium) | **25,000** | brevity still wins on engagement; no hard target | first lines then "Show more" | `marketing/create/tweet` |
| X DM | 10,000 | n/a | n/a | n/a |
| X Article (Premium) | ~100,000 | 600-1,200 words for our use | N/A | `marketing/create/x-article` |
| Instagram caption (feed) | **2,200** | 138-150 | ~125 chars before "more" | `marketing/create/instagram` |
| Instagram Reels caption | 2,200 | n/a | ~55 chars before truncation | `marketing/create/instagram`, `marketing/create/video/formats/editing-router/reels` |
| Instagram comment | 2,200 | n/a | n/a | n/a |
| Instagram bio | 150 | n/a | n/a | n/a |
| TikTok caption | **4,000** (raised from 2,200 in 2026 SEO push) | n/a | ~80-100 chars before truncation | `marketing/create/tiktok`, `marketing/create/video/formats/editing-router/tiktok` |
| TikTok comment | 150 | n/a | n/a | n/a |
| TikTok bio | 80 (160 rolling out) | n/a | n/a | n/a |
| YouTube video title | **100** | 60-70 | ~60-70 in search results | `marketing/create/video/planning/youtube-script` |
| YouTube video description | **5,000** | n/a | ~157 desktop / ~100 mobile | `marketing/create/video/planning/youtube-script` |
| YouTube Shorts caption | **100** | n/a | n/a | `marketing/create/video/formats/editing-router/shorts` |
| YouTube community post | 1,400 | n/a | n/a | `marketing/create/video/planning/youtube-script` (cross-ref) |
| YouTube comment | 10,000 | n/a | n/a | n/a |
| Facebook post | 63,206 | 40-80 (66% higher engagement under 80) | ~477 desktop / 150-200 mobile | n/a |
| Facebook comment | 8,000 | n/a | n/a | n/a |
| Threads post | 500 standard / **10,000 with text attachment** | n/a | n/a | n/a |
| Bluesky post | 300 | n/a | n/a | n/a |
| Mastodon post (default) | 500 | n/a | n/a | per-instance configurable |

### Ads

| Channel | Hard Cap | Recommended | Notes | Skill |
|---|---|---|---|---|
| Meta Ad primary text (FB/IG) | **63,206** | **125 visible** | Above 125 hidden behind "See more" on mobile | `marketing/create/meta-ad` |
| Meta Ad headline | **255** (varies by placement) | 27-40 | Reels Overlay only 10 | `marketing/create/meta-ad` |
| Meta Ad description | 30 | 25 | Often hidden depending on placement | `marketing/create/meta-ad` |
| Google Ads RSA headline | 30 each | 30 | Up to 15 headlines per ad | (no skill yet) |
| Google Ads RSA description | 90 each | 90 | Up to 4 descriptions per ad | (no skill yet) |
| Google Ads path field | 15 each | n/a | 2 path fields | (no skill yet) |

### Comms

| Channel | Hard Cap | Practical | Notes | Skill |
|---|---|---|---|---|
| Email subject (RFC 5322) | 998 chars/line | 30-70 visible | Gmail mobile shows ~30, desktop ~70 | `comms/email` |
| Email body | no hard char limit | n/a | 25MB attachment cap, large payloads bounce | `comms/email` |
| Slack message (channel) | **40,000** | 4,000 recommended | DMs allow 8,000. Block section text capped at 3,000. | `comms/slack` |
| Discord message (free) | **2,000** | n/a | Auto-converts to .txt attachment if exceeded | `utilities/api/discord-api` |
| Discord message (Nitro) | **4,000** | n/a | Nitro premium tier only (not Nitro Classic) | `utilities/api/discord-api` |
| Discord embed description | 4,096 | n/a | n/a | `utilities/api/discord-api` |
| Discord embed total | 6,000 | n/a | Sum of title + description + fields + footer + author | `utilities/api/discord-api` |

### Other

| Channel | Hard Cap | Practical | Notes |
|---|---|---|---|
| Reddit post title | 300 | n/a | n/a |
| Reddit post self text | 40,000 | n/a | Markdown counts toward limit |
| Reddit comment | 10,000 | n/a | n/a |
| Pinterest pin title | 100 | First 40 visible in feed | n/a |
| Pinterest pin description | 500 | 220-232 (viral pin avg) | First 50-60 chars matter most |

---

## Key 2026 Changes

These are the deltas from prior years that channel skills must reflect:

1. **TikTok caption: 2,200 to 4,000** (SEO discovery push)
2. **X Articles opened to Basic Premium** ($3/mo) in Jan 2026 (was Premium+ only)
3. **Threads: 500 to 10,000** via text attachments (with rich formatting)
4. **TikTok bio: 80 to 160** rolling out (treat 80 as safe default until fully deployed)
5. **X DM: 280 to 10,000** (was tweet-cap-equivalent)
6. **LinkedIn personal post: 3,000**

---

## Working Doc Frontmatter Standard

Every working doc for a publish-bound asset MUST include:

```yaml
char-count: N             # exact byte count via `echo -n "$TEXT" | wc -c`
char-cap: M               # platform hard cap from this file
char-cap-source: marketing/create/reference/character-limits.md (verified YYYY-MM-DD)
```

The `char-cap` value is platform-specific. For LinkedIn personal post: 3000. For X post (Premium): 25000. Etc.

---

## Pre-Publish Verification (Belt-and-Suspenders)

Even if every channel skill enforces compose-time, `marketing/post/SKILL.md` runs a final pre-publish check before calling the post API. If the final char count exceeds cap, the publish skill refuses to call the API and returns to drafting. This is the safety net for cases where:

- A working doc was hand-edited after the compose-time check
- A new emoji or URL was added during final review pushing over the cap
- The platform cap changed between draft time and publish time

---

## How to Update This File

When a platform changes its limits:

1. Verify the new limit via the platform's official help/dev docs
2. Update the relevant row in this file with the new number, date checked, and source URL
3. Bump `Last verified` at the top
4. Add an entry to "Key 2026 Changes" (or current year)
5. Run `grep -rn "$OLD_NUMBER" x_System/Skills/marketing/ x_System/Skills/comms/ x_System/Skills/utilities/api/discord-api/` to find any skills with the stale number and update them
6. Bump `version` and `last_updated` on every skill modified

---

## Sources (verified 2026-04-25)

- LinkedIn Character Limits in 2026, AuthoredUp, https://authoredup.com/blog/linkedin-character-limit
- LinkedIn Character Limit Complete 2026 Guide, https://advancedcharactercounter.com/linkedin-character-limit-complete-2026-guide-for-posts-bio-headlines-and-more/
- LinkedIn Message Character Limit 2026, ConnectSafely, https://connectsafely.ai/articles/linkedin-message-character-limit-guide-2026
- LinkedIn Sponsored Content advertising specifications, LinkedIn Help, https://www.linkedin.com/help/lms/answer/a423663
- Twitter/X Character Limit 2026 Complete Guide, https://lettercounter.org/blog/twitter-x-character-limit-guide/
- X (Twitter) Limits in 2026, tendX, https://www.tendx.app/blog/x-twitter-limits-2026
- Instagram Character Limit Bio Caption DM 2026, Outfy, https://www.outfy.com/blog/instagram-character-limit/
- Instagram Reel caption length 2026, TrustyPost, https://trustypost.ai/blog/instagram-reel-caption-length-2026-best-practices-examples-that-get-watched/
- TikTok Character Limits 2026, Letter Counter, https://lettercounter.org/blog/tiktok-character-limit-guide/
- TikTok Caption Character Limit 2026, TypeCount, https://typecount.com/blog/tiktok-caption-character-limit
- YouTube Description Character Limit and Title Length Guide 2026, https://advancedcharactercounter.com/youtube-description-character-limit-and-title-length-guide-2026/
- YouTube Community Post Character Limit 2026, Letter Counter, https://lettercounter.org/blog/youtube-community-post-limit/
- Facebook Post Character Limit 2026, TypeCount, https://typecount.com/blog/facebook-post-character-limit-2026
- Threads expands post limit to 10,000 characters, MediaCat UK, https://mediacat.uk/threads-expands-post-limit-to-10000-characters/
- Threads Character Limit 2026, TypeCount, https://typecount.com/blog/threads-character-limit
- Bluesky Character Limit 2026, TypeCount, https://typecount.com/blog/bluesky-character-limit
- Mastodon Character Limit Guide, Letter Counter, https://lettercounter.org/blog/mastodon-character-limit/
- Meta Ad Copy Specs: Every Character Limit for 2026, adsuploader, https://adsuploader.com/blog/meta-ad-copy-specs
- About responsive search ads, Google Ads Help, https://support.google.com/google-ads/answer/7684791?hl=en
- Google Ads Character Limits 2026, Letter Counter, https://lettercounter.org/blog/google-ads-character-limits-guide/
- RFC 5322, Internet Message Format, https://www.ietf.org/rfc/rfc5322.html
- Gmail message header limits, Google Workspace Help, https://support.google.com/a/answer/14016360?hl=en
- Truncating really long messages, Slack Developer Docs, https://docs.slack.dev/changelog/2018-truncating-really-long-messages/
- Discord Character Limit Guide 2026, Letter Counter, https://lettercounter.org/blog/discord-character-limit/
- Reddit Post Character Limit 2026, TypeCount, https://typecount.com/blog/reddit-post-character-limit
- Pinterest Character Limits 2026, SocialRails, https://socialrails.com/blog/pinterest-character-limits-guide

---

## Incidents

Log every API rejection or content failure related to length here so future audits can see the failure pattern.

| Date | Channel | Drafted | Cap | Result | Skill at fault |
|---|---|---|---|---|---|


[[Work]]
